from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Customer(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="customers")
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    town = models.CharField(max_length=100, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    allow_credit = models.BooleanField(default=False)
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit_days = models.PositiveIntegerField(default=30)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(
            fields=["business", "phone"],
            name="unique_customer_phone_per_business",
        )]

    def clean(self):
        super().clean()
        if self.phone: self.phone = self.phone.strip()
        if self.email: self.email = self.email.strip().lower()

    def __str__(self):
        return f"{self.name} - {self.phone}" if self.phone else self.name


class CustomerDebtTransaction(models.Model):
    TYPE_CHOICES = [
        ("credit_sale", "Credit Sale"),
        ("repayment", "Repayment"),
        ("credit_reversal", "Credit Reversal"),
        ("adjustment", "Adjustment"),
    ]
    PAYMENT_METHOD_CHOICES = [("cash", "Cash"), ("mpesa", "M-PESA"), ("bank", "Bank")]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="debt_transactions")
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, null=True, blank=True, related_name="customer_debt_transactions")
    sale = models.ForeignKey("sales.Sale", on_delete=models.SET_NULL, null=True, blank=True)
    transaction_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, null=True, blank=True)
    reference = models.CharField(max_length=100, blank=True, null=True)
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_overdue(self):
        return self.transaction_type == "credit_sale" and self.due_date is not None and self.due_date < timezone.localdate()

    @property
    def days_overdue(self):
        if not self.is_overdue:
            return 0
        return (timezone.localdate() - self.due_date).days


class CustomerCreditReminder(models.Model):
    CHANNEL_CHOICES = [
        ("sms", "SMS"),
        ("whatsapp", "WhatsApp"),
        ("call", "Phone Call"),
        ("manual", "Manual"),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="credit_reminders")
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    message = models.TextField()
    sent_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CustomerCreditOverride(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="credit_overrides")
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    sale = models.ForeignKey("sales.Sale", on_delete=models.SET_NULL, null=True, blank=True)
    requested_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="credit_override_requests",
    )
    approved_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="credit_override_approvals",
    )
    reason = models.TextField()
    outstanding_before = models.DecimalField(max_digits=14, decimal_places=2)
    requested_credit_amount = models.DecimalField(max_digits=14, decimal_places=2)
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


# === PHASE 9B CRM MODELS ===

class CustomerActivity(models.Model):
    ACTIVITY_TYPES = [
        ("note", "Note"),
        ("call", "Phone Call"),
        ("whatsapp", "WhatsApp"),
        ("sms", "SMS"),
        ("email", "Email"),
        ("visit", "Visit"),
        ("sale", "Sale"),
        ("quotation", "Quotation"),
        ("payment", "Payment"),
        ("follow_up", "Follow Up"),
        ("other", "Other"),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="crm_activities",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="customer_activities",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_activities",
    )
    activity_type = models.CharField(
        max_length=30,
        choices=ACTIVITY_TYPES,
        default="note",
    )
    subject = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    occurred_at = models.DateTimeField(default=timezone.now)
    follow_up_at = models.DateTimeField(null=True, blank=True)
    completed = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_activities_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-created_at"]
        indexes = [
            models.Index(
                fields=["business", "customer", "-occurred_at"],
                name="custact_biz_cust_date_idx",
            ),
            models.Index(
                fields=["business", "follow_up_at"],
                name="custact_biz_follow_idx",
            ),
        ]

    def clean(self):
        super().clean()

        if self.customer_id and self.business_id:
            if self.customer.business_id != self.business_id:
                raise ValidationError(
                    "Customer must belong to the same business."
                )

        if self.branch_id and self.business_id:
            if self.branch.business_id != self.business_id:
                raise ValidationError(
                    "Branch must belong to the same business."
                )

    def __str__(self):
        return f"{self.customer} - {self.subject}"


class CustomerSegment(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="customer_segments",
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default="")
    color = models.CharField(max_length=20, blank=True, default="")
    is_active = models.BooleanField(default=True)
    customers = models.ManyToManyField(
        Customer,
        blank=True,
        related_name="crm_segments",
    )
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_segments_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="unique_customer_segment_per_business",
            )
        ]

    def __str__(self):
        return self.name


class CustomerLoyaltyAccount(models.Model):
    customer = models.OneToOneField(
        Customer,
        on_delete=models.CASCADE,
        related_name="loyalty_account",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="customer_loyalty_accounts",
    )
    points_balance = models.IntegerField(default=0)
    lifetime_points_earned = models.PositiveBigIntegerField(default=0)
    lifetime_points_redeemed = models.PositiveBigIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["customer__name"]

    def clean(self):
        super().clean()

        if self.customer_id and self.business_id:
            if self.customer.business_id != self.business_id:
                raise ValidationError(
                    "Customer must belong to the same business."
                )

    def __str__(self):
        return f"{self.customer} loyalty - {self.points_balance} points"


class CustomerLoyaltyTransaction(models.Model):
    TRANSACTION_TYPES = [
        ("earn", "Earn"),
        ("redeem", "Redeem"),
        ("adjustment", "Adjustment"),
        ("reversal", "Reversal"),
        ("redemption_restore", "Redemption restore"),
        ("expiry", "Expiry"),
    ]

    account = models.ForeignKey(
        CustomerLoyaltyAccount,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="customer_loyalty_transactions",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_loyalty_transactions",
    )
    sale = models.ForeignKey(
        "sales.Sale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="loyalty_transactions",
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=TRANSACTION_TYPES,
    )
    points = models.IntegerField()
    balance_after = models.IntegerField()
    reference = models.CharField(max_length=100, blank=True, default="")

    # MySQL-safe idempotency strategy:
    # multiple NULL values are allowed, while every
    # non-NULL operation key must be globally unique.
    #
    # Examples:
    # loyalty:earn:sale:123
    # loyalty:redeem:sale:123
    # loyalty:return-reversal:return:456
    idempotency_key = models.CharField(
        max_length=160,
        null=True,
        blank=True,
        unique=True,
    )

    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="loyalty_transactions_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["business", "account", "-created_at"],
                name="loytxn_biz_acct_date_idx",
            )
        ]

    def clean(self):
        super().clean()

        if self.account_id and self.business_id:
            if self.account.business_id != self.business_id:
                raise ValidationError(
                    "Loyalty account must belong to the same business."
                )

        if self.branch_id and self.business_id:
            if self.branch.business_id != self.business_id:
                raise ValidationError(
                    "Branch must belong to the same business."
                )


class CustomerLoyaltyReservation(models.Model):
    STATUS_CHOICES = [("active", "Active"), ("committed", "Committed"), ("released", "Released"), ("expired", "Expired")]
    account = models.ForeignKey(CustomerLoyaltyAccount, on_delete=models.CASCADE, related_name="reservations")
    sale = models.OneToOneField("sales.Sale", on_delete=models.CASCADE, related_name="loyalty_reservation")
    points = models.PositiveIntegerField()
    value = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.account.customer} - {self.points} points ({self.status})"


class LoyaltyCampaign(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="loyalty_campaigns")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE, null=True, blank=True, related_name="loyalty_campaigns")
    name = models.CharField(max_length=120)
    points_multiplier = models.DecimalField(max_digits=5, decimal_places=2, default=2)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-starts_at", "name"]

    def clean(self):
        super().clean()
        if self.branch_id and self.branch.business_id != self.business_id:
            raise ValidationError("Campaign branch must belong to the same business.")
        if self.ends_at <= self.starts_at:
            raise ValidationError("Campaign end must be after its start.")
        if self.points_multiplier <= 0:
            raise ValidationError("Points multiplier must be greater than zero.")


class CustomerQuotation(models.Model):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("sent", "Sent"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
        ("expired", "Expired"),
        ("converted", "Converted"),
        ("cancelled", "Cancelled"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="customer_quotations",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="customer_quotations",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    quotation_number = models.CharField(max_length=50)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft",
    )
    quotation_date = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    discount_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    tax_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    notes = models.TextField(blank=True, default="")
    terms = models.TextField(blank=True, default="")
    converted_sale = models.ForeignKey(
        "sales.Sale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_quotations",
    )
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_quotations_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "quotation_number"],
                name="unique_quotation_number_per_business",
            )
        ]
        indexes = [
            models.Index(
                fields=["business", "status", "-created_at"],
                name="quote_biz_status_date_idx",
            ),
            models.Index(
                fields=["business", "customer", "-created_at"],
                name="quote_biz_cust_date_idx",
            ),
        ]

    def clean(self):
        super().clean()

        if self.customer_id and self.business_id:
            if self.customer.business_id != self.business_id:
                raise ValidationError(
                    "Customer must belong to the same business."
                )

        if self.branch_id and self.business_id:
            if self.branch.business_id != self.business_id:
                raise ValidationError(
                    "Branch must belong to the same business."
                )

        if (
            self.valid_until
            and self.quotation_date
            and self.valid_until < self.quotation_date
        ):
            raise ValidationError(
                "Valid until cannot be before quotation date."
            )

    def __str__(self):
        return self.quotation_number


class CustomerQuotationItem(models.Model):
    quotation = models.ForeignKey(
        CustomerQuotation,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="quotation_items",
    )
    description = models.CharField(max_length=255, blank=True, default="")
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=1,
    )
    unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )
    discount_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    tax_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    line_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    class Meta:
        ordering = ["id"]

    def clean(self):
        super().clean()

        if self.product_id and self.quotation_id:
            if self.product.business_id != self.quotation.business_id:
                raise ValidationError(
                    "Product must belong to the quotation business."
                )

        if self.quantity <= 0:
            raise ValidationError("Quantity must be greater than zero.")

        if self.unit_price < 0:
            raise ValidationError("Unit price cannot be negative.")

    def __str__(self):
        return f"{self.quotation.quotation_number} - {self.product}"
