from django.db import models
from django.core.validators import MaxValueValidator, MinValueValidator


class Business(models.Model):
    name = models.CharField(max_length=200)
    trading_name = models.CharField(
        max_length=200,
        blank=True,
        null=True
    )

    phone = models.CharField(max_length=30)
    email = models.EmailField(
        blank=True,
        null=True
    )

    address = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    town = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    county = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    country = models.CharField(
        max_length=100,
        default="Kenya"
    )

    currency = models.CharField(
        max_length=10,
        default="KES"
    )

    kra_pin = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )
    logo_url = models.URLField(blank=True, null=True)

    BUSINESS_TYPES = [
        ("general_retail", "General retail shop"),
        ("supermarket", "Supermarket / minimart"),
        ("pharmacy", "Pharmacy / chemist"),
        ("restaurant", "Restaurant / cafe"),
        ("salon", "Salon / barber / services"),
        ("hardware", "Hardware / building supplies"),
        ("wholesale", "Wholesale / distribution"),
        ("fashion", "Fashion / boutique"),
        ("electronics", "Electronics / phones"),
        ("other", "Other"),
    ]
    business_type = models.CharField(
        max_length=30, choices=BUSINESS_TYPES, default="general_retail"
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name
class Branch(models.Model):
    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="branches"
    )

    name = models.CharField(max_length=200)

    phone = models.CharField(
        max_length=30,
        blank=True,
        null=True
    )

    address = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    town = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    is_main = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)

    mpesa_callback_token = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.business.name} - {self.name}"


class BusinessSettings(models.Model):
    business = models.OneToOneField(
        Business,
        on_delete=models.CASCADE,
        related_name="settings",
    )
    timezone = models.CharField(max_length=64, default="Africa/Nairobi")
    invoice_prefix = models.CharField(max_length=20, default="INV")
    receipt_prefix = models.CharField(max_length=20, default="RCP")
    next_invoice_number = models.PositiveBigIntegerField(default=1)
    next_receipt_number = models.PositiveBigIntegerField(default=1)
    onboarding_step = models.PositiveSmallIntegerField(default=1)
    onboarding_completed = models.BooleanField(default=False)

    # --------------------------------------------------
    # CUSTOMER LOYALTY PROGRAM
    # --------------------------------------------------
    # Example default:
    # KES 100 spent = 1 point.
    #
    # Monetary redemption is deliberately introduced in
    # Phase 9F-C after earning/idempotency has been proven.
    loyalty_enabled = models.BooleanField(default=False)

    loyalty_spend_per_point = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=100,
    )

    loyalty_minimum_sale_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )

    loyalty_points_expiry_days = models.PositiveIntegerField(
        default=0,
        help_text="0 means loyalty points do not expire.",
    )

    # Loyalty redemption is value redemption, not a
    # payment tender. The server remains authoritative
    # for the monetary value of redeemed points.
    loyalty_value_per_point = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=1,
    )

    loyalty_minimum_redemption_points = models.PositiveIntegerField(
        default=1,
    )

    loyalty_max_redemption_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=20,
        help_text=(
            "Maximum percentage of the sale value that "
            "loyalty redemption may cover."
        ),
    )

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.business} settings"


class ReceiptSettings(models.Model):
    PAPER_SIZE_CHOICES = [
        ("58mm", "58 mm"),
        ("80mm", "80 mm"),
        ("a4", "A4"),
    ]

    business = models.OneToOneField(
        Business,
        on_delete=models.CASCADE,
        related_name="receipt_settings",
    )
    show_business_name = models.BooleanField(default=True)
    receipt_header = models.CharField(max_length=255, blank=True, default="")
    receipt_footer = models.CharField(
        max_length=255,
        default="Thank you for shopping with us.",
        blank=True,
    )
    paper_size = models.CharField(
        max_length=10,
        choices=PAPER_SIZE_CHOICES,
        default="80mm",
    )
    show_phone = models.BooleanField(default=True)
    show_address = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.business} receipt settings"


class TaxSettings(models.Model):
    business = models.OneToOneField(
        Business,
        on_delete=models.CASCADE,
        related_name="tax_settings",
    )
    tax_enabled = models.BooleanField(default=False)
    default_tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    prices_include_tax = models.BooleanField(default=False)
    tax_name = models.CharField(max_length=50, default="VAT")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.business} tax settings"


class CashPOSSettings(models.Model):
    business = models.OneToOneField(
        Business,
        on_delete=models.CASCADE,
        related_name="cash_pos_settings",
    )
    require_open_shift = models.BooleanField(default=True)
    allow_multiple_shifts_per_day = models.BooleanField(default=False)
    allow_negative_stock = models.BooleanField(default=False)
    cash_out_approval_threshold = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=5000,
        validators=[MinValueValidator(0)],
    )
    require_cash_out_approval = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.business} cash/POS settings"
