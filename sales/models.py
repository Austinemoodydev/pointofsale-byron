import secrets
from decimal import Decimal

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def generate_mpesa_callback_token():
    return secrets.token_urlsafe(32)


def encrypt_secret(value):
    if not value:
        return value

    fernet = Fernet(settings.DUKAOS_ENCRYPTION_KEY.encode())
    return fernet.encrypt(value.encode()).decode()


def decrypt_secret(value):
    if not value:
        return value

    fernet = Fernet(settings.DUKAOS_ENCRYPTION_KEY.encode())
    return fernet.decrypt(value.encode()).decode()


class MpesaConfiguration(models.Model):
    ENVIRONMENT_CHOICES = [
        ("sandbox", "Sandbox"),
        ("production", "Production"),
    ]

    ACCOUNT_TYPE_CHOICES = [
        ("paybill", "PayBill"),
        ("till", "Till Number"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="mpesa_configurations",
    )
    # NULL means this configuration applies to the entire business.
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="mpesa_configurations",
    )
    name = models.CharField(max_length=100)
    environment = models.CharField(
        max_length=20,
        choices=ENVIRONMENT_CHOICES,
        default="sandbox",
    )
    account_type = models.CharField(
        max_length=20,
        choices=ACCOUNT_TYPE_CHOICES,
    )
    shortcode = models.CharField(max_length=20)
    _consumer_key = models.TextField(db_column="consumer_key")
    _consumer_secret = models.TextField(db_column="consumer_secret")
    _passkey = models.TextField(db_column="passkey", blank=True, null=True)
    callback_token = models.CharField(
        max_length=100,
        unique=True,
        default=generate_mpesa_callback_token,
        editable=False,
    )
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=True)
    # NULL for non-default rows; populated for defaults so MySQL can enforce
    # one default per business/branch/environment without partial indexes.
    default_scope_key = models.CharField(max_length=80, null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    connection_verified_at = models.DateTimeField(null=True, blank=True)
    production_activated_at = models.DateTimeField(null=True, blank=True)
    credentials_rotated_at = models.DateTimeField(null=True, blank=True)

    @property
    def consumer_key(self):
        return decrypt_secret(self._consumer_key)

    @consumer_key.setter
    def consumer_key(self, value):
        self._consumer_key = encrypt_secret(value)

    @property
    def consumer_secret(self):
        return decrypt_secret(self._consumer_secret)

    @consumer_secret.setter
    def consumer_secret(self, value):
        self._consumer_secret = encrypt_secret(value)

    @property
    def passkey(self):
        return decrypt_secret(self._passkey)

    @passkey.setter
    def passkey(self, value):
        self._passkey = encrypt_secret(value) if value else None

    def clean(self):
        super().clean()
        if self.branch_id and self.branch.business_id != self.business_id:
            raise ValidationError(
                {"branch": "This branch does not belong to the selected business."}
            )

    def save(self, *args, **kwargs):
        self.default_scope_key = (
            (f"branch:{self.branch_id}" if self.branch_id else "business")
            if self.is_default
            else None
        )
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        scope = self.branch.name if self.branch_id else "Business"
        return f"{self.business} - {scope} - {self.name}"

    class Meta:
        ordering = ["business_id", "branch_id", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "branch", "shortcode", "environment"],
                name="unique_mpesa_config_scope",
            ),
            models.UniqueConstraint(
                fields=["business", "environment", "default_scope_key"],
                name="unique_default_mpesa_scope",
            ),
        ]


class MpesaConfigurationAuditLog(models.Model):
    configuration = models.ForeignKey(MpesaConfiguration, on_delete=models.CASCADE, related_name="audit_logs")
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    actor = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=30, choices=[
        ("created", "Created"), ("updated", "Updated"),
        ("credentials_rotated", "Credentials Rotated"),
        ("connection_verified", "Connection Verified"),
        ("production_activated", "Production Activated"),
    ])
    changed_fields = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Sale(models.Model):

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("payment_pending", "Payment Pending"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="sales"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="sales"
    )

    cashier = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="sales"
    )

    salesperson = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_as_salesperson",
    )

    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
    )

    commission_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    customer = models.ForeignKey(
        "customers.Customer",
        on_delete=models.SET_NULL,
        related_name="sales",
        blank=True,
        null=True,
    )

    sale_number = models.CharField(
        max_length=100,
        unique=True
    )

    offline_id = models.UUIDField(null=True, blank=True, unique=True, db_index=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft"
    )

    is_held = models.BooleanField(default=False)
    hold_label = models.CharField(max_length=100, blank=True, null=True)
    hold_note = models.TextField(blank=True, null=True)

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    discount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    tax = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    # Loyalty is value redemption, not a payment tender.
    #
    # `total` remains the commercial value of the sale.
    # The amount external tenders must settle is:
    #
    # total - loyalty_redemption_value
    #
    # Both fields are snapshotted on the sale so later
    # changes to loyalty rules cannot rewrite history.
    loyalty_points_redeemed = models.PositiveBigIntegerField(
        default=0,
    )

    loyalty_redemption_value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.sale_number



class CommissionSettlement(models.Model):

    salesperson = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="commission_settlements",
    )
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    payment_method = models.CharField(
        max_length=20,
        choices=[("cash", "Cash"), ("mpesa", "M-PESA"), ("bank", "Bank")],
    )
    reference = models.CharField(max_length=100, blank=True, null=True)
    note = models.TextField(blank=True, null=True)
    paid_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="commission_payments_made",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    included_in_payroll = models.BooleanField(default=False)
    payroll_reference = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    class Meta:
        ordering = ["-created_at"]


class SaleItem(models.Model):

    sale = models.ForeignKey(
        Sale,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="sale_items"
    )

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        related_name="sale_items",
        blank=True,
        null=True,
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    discount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    tax = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    line_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    def __str__(self):
        item_name = self.product.name

        if self.variant_id:
            item_name = (
                f"{self.product.name} "
                f"({self.variant.sku})"
            )

        return f"{item_name} - {self.quantity}"


class SaleDiscountApproval(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("used", "Used"),
        ("cancelled", "Cancelled"),
    ]
    business = models.ForeignKey(
        "businesses.Business", on_delete=models.CASCADE,
        related_name="sale_discount_approvals",
    )
    branch = models.ForeignKey(
        "businesses.Branch", on_delete=models.CASCADE,
        related_name="sale_discount_approvals",
    )
    sale = models.ForeignKey(
        Sale, on_delete=models.CASCADE, related_name="discount_approvals",
    )
    requested_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT,
        related_name="discount_approvals_requested",
    )
    requested_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    requested_discount_amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    approved_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="discount_approvals_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=255, blank=True, default="")
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(
            fields=["business", "branch", "status"],
            name="sale_disc_appr_status_idx",
        )]

    def __str__(self):
        return f"{self.sale.sale_number} - {self.requested_percentage}%"


class SalePriceOverrideApproval(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"), ("approved", "Approved"),
        ("rejected", "Rejected"), ("used", "Used"),
        ("cancelled", "Cancelled"),
    ]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="sale_price_override_approvals")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE, related_name="sale_price_override_approvals")
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="price_override_approvals")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT)
    variant = models.ForeignKey("products.ProductVariant", on_delete=models.PROTECT, null=True, blank=True)
    requested_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="price_overrides_requested")
    original_price = models.DecimalField(max_digits=12, decimal_places=2)
    requested_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    approved_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="price_overrides_approved")
    approved_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=255, blank=True, default="")
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.sale.sale_number} - {self.product.name}: {self.original_price} → {self.requested_price}"


class SaleReceiptPrintLog(models.Model):
    PRINT_TYPE_CHOICES = [("original", "Original"), ("reprint", "Reprint")]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="sale_receipt_print_logs")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE, related_name="sale_receipt_print_logs")
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="receipt_print_logs")
    printed_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="sale_receipts_printed")
    print_type = models.CharField(max_length=20, choices=PRINT_TYPE_CHOICES, default="reprint")
    printed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-printed_at"]
        indexes = [models.Index(fields=["business", "branch", "printed_at"], name="sale_receipt_print_idx")]

    def __str__(self):
        return f"{self.sale.sale_number} {self.print_type}"


class OfflineSaleSyncReview(models.Model):
    STATUS_CHOICES = [("pending", "Pending"), ("resolved", "Resolved"), ("rejected", "Rejected")]
    CONFLICT_TYPE_CHOICES = [
        ("price_changed", "Price Changed"), ("stock_shortage", "Stock Shortage"),
        ("product_missing", "Product Missing"), ("variant_missing", "Variant Missing"),
        ("customer_missing", "Customer Missing"), ("salesperson_missing", "Salesperson Missing"),
        ("total_mismatch", "Total Mismatch"), ("shift_closed", "Shift Closed"),
        ("business_day_closed", "Business Day Closed"), ("other", "Other"),
    ]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="offline_sale_sync_reviews")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE, related_name="offline_sale_sync_reviews")
    cashier = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="offline_sale_sync_reviews")
    offline_id = models.UUIDField(unique=True, db_index=True)
    sale_number = models.CharField(max_length=100)
    payload = models.JSONField()
    conflict_type = models.CharField(max_length=40, choices=CONFLICT_TYPE_CHOICES, default="other")
    conflict_message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    reviewed_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="offline_sale_sync_reviews_handled")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True, default="")
    server_sale = models.ForeignKey(Sale, on_delete=models.SET_NULL, null=True, blank=True, related_name="offline_sync_reviews")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["business", "branch", "status"], name="offline_review_status_idx")]

    def __str__(self):
        return f"{self.sale_number} - {self.conflict_type} - {self.status}"

class SalePayment(models.Model):

    PAYMENT_METHOD_CHOICES = [
        ("cash", "Cash"),
        ("mpesa", "M-Pesa"),
        ("bank", "Bank"),
        ("card", "Card"),
        ("cheque", "Cheque"),
        ("credit", "Credit"),
    ]

    sale = models.ForeignKey(
        Sale,
        on_delete=models.CASCADE,
        related_name="payments"
    )

    # Amount actually applied to the sale
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    # Amount physically received from customer
    amount_received = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    # Change returned to customer
    change_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES
    )

    reference = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    payment_details = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return f"{self.payment_method} - {self.amount}"


class PaymentSettlement(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("settled", "Settled"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
    ]

    payment = models.OneToOneField(SalePayment, on_delete=models.PROTECT, related_name="settlement")
    business = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="payment_settlements")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, related_name="payment_settlements")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    expected_amount = models.DecimalField(max_digits=14, decimal_places=2)
    settled_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    processing_fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    net_settled_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    settlement_reference = models.CharField(max_length=150, blank=True, default="")
    settlement_date = models.DateField(null=True, blank=True)
    failure_reason = models.TextField(blank=True, default="")
    recovery_customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, null=True, blank=True, related_name="failed_payment_settlements")
    reviewed_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_payment_settlements")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["business", "branch", "status"], name="payment_settlement_scope_idx")]

    def __str__(self):
        return f"{self.payment.payment_method} {self.payment.amount} {self.status}"


class PaymentProviderConfiguration(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="payment_provider_configurations")
    name = models.CharField(max_length=100)
    provider_type = models.CharField(max_length=20, choices=[("card", "Card processor"), ("bank", "Bank feed"), ("gateway", "Payment gateway")])
    settlement_format = models.CharField(max_length=20, choices=[("csv", "CSV"), ("api", "API")], default="csv")
    reference_column = models.CharField(max_length=100, default="reference")
    amount_column = models.CharField(max_length=100, default="amount")
    fee_column = models.CharField(max_length=100, default="fee")
    date_column = models.CharField(max_length=100, default="date")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["business", "name"], name="unique_payment_provider_business")]


class SettlementImport(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="settlement_imports")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.SET_NULL, null=True, blank=True)
    provider = models.ForeignKey(PaymentProviderConfiguration, on_delete=models.PROTECT, related_name="imports")
    filename = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=[("processing","Processing"),("completed","Completed"),("failed","Failed")], default="processing")
    row_count = models.PositiveIntegerField(default=0); matched_count = models.PositiveIntegerField(default=0); exception_count = models.PositiveIntegerField(default=0)
    imported_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class SettlementImportRow(models.Model):
    batch = models.ForeignKey(SettlementImport, on_delete=models.CASCADE, related_name="rows")
    row_number = models.PositiveIntegerField(); reference = models.CharField(max_length=150); amount = models.DecimalField(max_digits=14, decimal_places=2); fee = models.DecimalField(max_digits=14, decimal_places=2, default=0); settlement_date = models.DateField()
    status = models.CharField(max_length=20, choices=[("matched","Matched"),("unmatched","Unmatched"),("duplicate","Duplicate"),("mismatch","Mismatch")])
    settlement = models.ForeignKey(PaymentSettlement, on_delete=models.SET_NULL, null=True, blank=True, related_name="import_rows")
    note = models.CharField(max_length=500, blank=True)


class PaymentDispute(models.Model):
    payment = models.ForeignKey(SalePayment, on_delete=models.PROTECT, related_name="disputes")
    business = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="payment_disputes")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT)
    dispute_type = models.CharField(max_length=20, choices=[("chargeback","Chargeback"),("reversal","Reversal")])
    amount = models.DecimalField(max_digits=14, decimal_places=2); reason = models.TextField(); status = models.CharField(max_length=20, choices=[("open","Open"),("won","Won"),("lost","Lost"),("completed","Completed")], default="open")
    external_reference = models.CharField(max_length=150, blank=True); created_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="created_payment_disputes"); resolved_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="resolved_payment_disputes"); resolved_at = models.DateTimeField(null=True, blank=True); created_at = models.DateTimeField(auto_now_add=True)
class SalePaymentOverrideApproval(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("used", "Used"),
        ("expired", "Expired"),
        ("cancelled", "Cancelled"),
    ]

    ACTION_CHOICES = [
        ("manual_mpesa", "Manual M-PESA"),
        ("restricted_payment_method", "Restricted Payment Method"),
        ("refund_method_change", "Refund Method Change"),
        ("manual_bank_reference", "Manual Bank Reference"),
        ("other", "Other"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="sale_payment_override_approvals",
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        related_name="sale_payment_override_approvals",
    )

    sale = models.ForeignKey(
        Sale,
        on_delete=models.CASCADE,
        related_name="payment_override_approvals",
    )

    requested_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="payment_overrides_requested",
    )

    action = models.CharField(
        max_length=40,
        choices=ACTION_CHOICES,
    )

    payment_method = models.CharField(
        max_length=30,
        blank=True,
        default="",
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
    )

    reference = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )

    reason = models.CharField(
        max_length=500,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        db_index=True,
    )

    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payment_overrides_reviewed",
    )

    review_note = models.CharField(
        max_length=500,
        blank=True,
        default="",
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    used_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    expires_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["business", "branch", "status"],
                name="sale_pay_override_status_idx",
            ),
            models.Index(
                fields=["sale", "status"],
                name="sale_pay_override_sale_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.sale.sale_number} - "
            f"{self.action} - "
            f"{self.status}"
        )

class PaymentAuditLog(models.Model):
    ACTION_CHOICES = [
        ("payment_completed", "Payment Completed"),
        ("manual_reference", "Manual Reference"),
        ("manager_override", "Manager Override"),
        ("duplicate_blocked", "Duplicate Blocked"),
        ("refund_created", "Refund Created"),
        ("settlement_failed", "Settlement Failed"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.PROTECT, related_name="payment_audit_logs")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, related_name="payment_audit_logs")
    sale = models.ForeignKey(Sale, on_delete=models.SET_NULL, null=True, blank=True, related_name="payment_audit_logs")
    payment = models.ForeignKey(SalePayment, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs")
    action = models.CharField(max_length=40, choices=ACTION_CHOICES, db_index=True)
    actor = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="payment_audit_actions")
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class MpesaReconciliation(models.Model):
    STATUS_CHOICES = [
        ("matched", "Matched"),
        ("unmatched", "Unmatched"),
        ("manual_review", "Manual Review"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    sale = models.ForeignKey(Sale, on_delete=models.SET_NULL, null=True, blank=True)
    payment = models.ForeignKey(
        SalePayment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    transaction_code = models.CharField(
        max_length=100,
        db_index=True,
        blank=True,
        null=True,
    )
    phone_number = models.CharField(max_length=30, blank=True, null=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="unmatched",
    )
    transaction_time = models.DateTimeField(null=True, blank=True)
    matched_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    checkout_request_id = models.CharField(
        max_length=120,
        blank=True,
        null=True,
        db_index=True,
    )
    merchant_request_id = models.CharField(max_length=120, blank=True, null=True)
    result_code = models.IntegerField(null=True, blank=True)
    result_description = models.TextField(blank=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "branch", "transaction_code"],
                name="unique_mpesa_reconciliation_code_per_branch",
            ),
            models.UniqueConstraint(
                fields=["business", "branch", "checkout_request_id"],
                name="unique_mpesa_checkout_request_branch",
            ),
        ]


class MpesaCallbackLog(models.Model):
    configuration = models.ForeignKey(
        MpesaConfiguration, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="callback_logs",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    transaction_code = models.CharField(max_length=100, blank=True, null=True)
    payload = models.JSONField()
    processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    replayed_at = models.DateTimeField(null=True, blank=True)
    replayed_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="replayed_mpesa_callbacks",
    )


class MpesaSTKRequest(models.Model):
    PURPOSE_CHOICES = [
        ("full_sale", "Full Sale"),
        ("split_tender", "Split Tender"),
    ]

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("success", "Success"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
        ("timed_out", "Timed Out"),
        ("manual_review", "Manual Review"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    sale = models.ForeignKey(
        Sale,
        on_delete=models.CASCADE,
        related_name="mpesa_stk_requests",
    )
    payment = models.ForeignKey(
        SalePayment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    mpesa_configuration = models.ForeignKey(
        "MpesaConfiguration",
        on_delete=models.PROTECT,
        related_name="stk_requests",
        null=True,
        blank=True,
    )
    checkout_request_id = models.CharField(max_length=120, unique=True, db_index=True)
    merchant_request_id = models.CharField(max_length=120, blank=True, null=True)
    phone_number = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    purpose = models.CharField(
        max_length=20,
        choices=PURPOSE_CHOICES,
        default="full_sale",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    response_code = models.CharField(max_length=50, blank=True, null=True)
    response_description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    reservation_reference = models.CharField(max_length=120, blank=True, null=True)
    reservation_released = models.BooleanField(default=False)

class SaleReturn(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    sale = models.ForeignKey(
        Sale,
        on_delete=models.CASCADE,
        related_name="returns"
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="sale_returns"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        related_name="sale_returns"
    )

    returned_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="processed_returns"
    )

    return_number = models.CharField(
        max_length=100,
        unique=True
    )

    reason = models.TextField(
        blank=True,
        null=True
    )

    refund_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    completed_at = models.DateTimeField(
        blank=True,
        null=True
    )

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_returns_cancelled",
    )
    cancellation_reason = models.TextField(blank=True, null=True)
    approval_status = models.CharField(
        max_length=20,
        choices=[
            ("pending", "Pending Approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        default="pending",
    )
    approved_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_returns_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_returns_rejected",
    )
    rejected_at = models.DateTimeField(null=True, blank=True)
    approval_note = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.return_number

class SaleReturnItem(models.Model):

    sale_return = models.ForeignKey(
        SaleReturn,
        on_delete=models.CASCADE,
        related_name="items"
    )

    sale_item = models.ForeignKey(
        SaleItem,
        on_delete=models.PROTECT,
        related_name="returned_items"
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    refund_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    def __str__(self):
        return self.sale_item.product.name

class RefundPayment(models.Model):

    PAYMENT_METHODS = [
        ("cash", "Cash"),
        ("mpesa", "M-Pesa"),
        ("bank", "Bank"),
    ]

    sale_return = models.ForeignKey(
        SaleReturn,
        on_delete=models.CASCADE,
        related_name="payments"
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHODS
    )

    reference = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    processed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="return_refunds_processed",
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return f"{self.amount} refund"


class SalesExchange(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    sales_return = models.OneToOneField(
        SaleReturn,
        on_delete=models.PROTECT,
        related_name="exchange",
    )
    replacement_product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
    )
    replacement_variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    replacement_unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    replacement_total = models.DecimalField(max_digits=14, decimal_places=2)
    price_difference = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    created_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)


class ReturnPolicy(models.Model):
    business = models.OneToOneField(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="return_policy",
    )
    return_window_days = models.PositiveIntegerField(default=14)
    require_receipt = models.BooleanField(default=True)
    cashier_max_return_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    manager_approval_required = models.BooleanField(default=True)
    allow_return_after_window_for_manager = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)


class SalesReturnAuditLog(models.Model):
    ACTION_CHOICES = [
        ("created", "Created"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("completed", "Completed"),
        ("refunded", "Refunded"),
        ("exchange_created", "Exchange Created"),
        ("exchange_completed", "Exchange Completed"),
        ("cancelled", "Cancelled"),
    ]

    sales_return = models.ForeignKey(
        SaleReturn,
        on_delete=models.CASCADE,
        related_name="audit_logs",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
    )
    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    performed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
    )
    note = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class CashierClosing(models.Model):
    STATUS_CHOICES = [
        ("open", "Open"),
        ("closed", "Closed"),
    ]
    APPROVAL_CHOICES = [
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    cashier = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="cashier_closings",
    )
    shift = models.OneToOneField(
        "sales.CashierShift",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="closing_record",
    )
    closing_date = models.DateField()
    opening_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    expected_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    counted_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cash_difference = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cash_sales = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cash_refunds = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    mpesa_sales = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    bank_sales = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_sales = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    transaction_count = models.PositiveIntegerField(default=0)
    note = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    closed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cashier_closings_completed",
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    approval_status = models.CharField(
        max_length=20,
        choices=APPROVAL_CHOICES,
        default="pending",
    )
    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cashier_closings_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["-closed_at", "-id"]


class CashierShift(models.Model):
    STATUS_CHOICES = [
        ("open", "Open"),
        ("closed", "Closed"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    cashier = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="cashier_shifts",
    )
    shift_date = models.DateField()
    opening_float = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    expected_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    counted_cash = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
    )
    variance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    opened_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="cashier_shifts_opened",
    )
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    note = models.TextField(blank=True, null=True)
    closing_note = models.TextField(blank=True, default="")
    closed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cashier_shifts_closed",
    )

    class Meta:
        ordering = ["-opened_at"]
        indexes = [
            models.Index(fields=["business", "branch", "cashier", "status"]),
            models.Index(fields=["business", "branch", "shift_date"]),
        ]


class CashDrawerMovement(models.Model):
    TYPE_CHOICES = [
        ("cash_in", "Cash In"),
        ("cash_out", "Cash Out"),
        ("petty_cash", "Petty Cash"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    cashier = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="cash_drawer_movements",
    )
    shift = models.ForeignKey(
        "sales.CashierShift",
        on_delete=models.PROTECT,
        related_name="drawer_movements",
    )
    movement_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.CharField(max_length=255)
    reference = models.CharField(max_length=100, blank=True, null=True)
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="cash_drawer_movements_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approval_status = models.CharField(
        max_length=20,
        choices=[
            ("not_required", "Not Required"),
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        default="not_required",
    )
    approved_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cash_movements_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)


class BranchBusinessDay(models.Model):
    STATUS_CHOICES = [
        ("open", "Open"),
        ("closed", "Closed"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE)
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE)
    business_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    signed_off_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="business_days_signed_off",
    )
    signed_off_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "branch", "business_date"],
                name="unique_branch_business_day",
            ),
        ]


class BranchBusinessDayAuditLog(models.Model):
    ACTION_CHOICES = [
        ("closed", "Closed"),
        ("reopened", "Reopened"),
    ]

    business_day = models.ForeignKey(
        BranchBusinessDay,
        on_delete=models.CASCADE,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    performed_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    reason = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PaymentMethod(models.Model):
    TYPE_CHOICES = [
        ("cash", "Cash"),
        ("mpesa", "M-PESA"),
        ("bank", "Bank"),
        ("card", "Card"),
        ("cheque", "Cheque"),
        ("credit", "Credit"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="payment_methods",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="payment_methods",
    )
    name = models.CharField(max_length=100)
    method_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    requires_manager = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "branch", "method_type"],
                name="unique_payment_method_scope",
            ),
        ]


class Promotion(models.Model):
    """A scheduled discount offer for one product, optionally limited to a branch."""

    DISCOUNT_TYPES = [("percentage", "Percentage"), ("fixed", "Amount per item")]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="promotions")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE, null=True, blank=True, related_name="promotions")
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="promotions")
    name = models.CharField(max_length=120)
    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPES)
    discount_value = models.DecimalField(max_digits=12, decimal_places=2)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="created_promotions")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        indexes = [models.Index(fields=["business", "is_active", "starts_at", "ends_at"], name="sales_promo_active_idx")]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.branch_id and self.business_id and self.branch.business_id != self.business_id:
            raise ValidationError({"branch": "The branch must belong to the same business."})
        if self.product_id and self.business_id and self.product.business_id != self.business_id:
            raise ValidationError({"product": "The product must belong to the same business."})
        if self.discount_value <= 0:
            raise ValidationError({"discount_value": "Discount must be greater than zero."})
        if self.discount_type == "percentage" and self.discount_value > 100:
            raise ValidationError({"discount_value": "Percentage discount cannot exceed 100%."})
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The end time must be after the start time."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
