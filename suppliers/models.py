from django.conf import settings
from django.db import models


class Supplier(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="suppliers"
    )

    name = models.CharField(
        max_length=200
    )

    phone = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    email = models.EmailField(
        blank=True,
        null=True
    )

    address = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    tax_number = models.CharField(
        max_length=50,
        blank=True,
        null=True
    )

    notes = models.TextField(
        blank=True,
        null=True
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="unique_supplier_per_business"
            )
        ]

    def __str__(self):
        return self.name


class Purchase(models.Model):

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("pending_approval", "Pending Approval"),
        ("approved", "Approved"),
        ("partially_received", "Partially Received"),
        ("received", "Received"),
        ("invoiced", "Invoiced"),
        ("closed", "Closed"),
        ("cancelled", "Cancelled"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("unpaid", "Unpaid"),
        ("partial", "Partially Paid"),
        ("paid", "Paid"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("cash", "Cash"),
        ("mpesa", "M-Pesa"),
        ("bank", "Bank"),
        ("credit", "Credit"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="purchases"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="purchases"
    )

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="purchases"
    )

    purchase_number = models.CharField(
        max_length=50
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft"
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default="unpaid"
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        blank=True,
        null=True
    )

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    notes = models.TextField(
        blank=True,
        null=True
    )

    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchases_created"
    )

    purchase_date = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )
    approved_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="purchases_approved")
    approved_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    expected_delivery_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-purchase_date"]

        constraints = [
            models.UniqueConstraint(
                fields=["business", "purchase_number"],
                name="unique_purchase_number_per_business"
            )
        ]

    def __str__(self):
        return self.purchase_number

class PurchaseItem(models.Model):

    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="purchase_items"
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    cost_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0
    )

    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )
    quantity_received = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    def calculate_total(self):
        self.total_amount = self.quantity * self.cost_price
        return self.total_amount
    def __str__(self):
          return f"{self.product.name} - {self.quantity}"
    
class SupplierPayment(models.Model):

    PAYMENT_METHOD_CHOICES = [
        ("cash", "Cash"),
        ("mpesa", "M-Pesa"),
        ("bank", "Bank"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="supplier_payments"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="supplier_payments"
    )

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="payments"
    )

    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.PROTECT,
        related_name="payments",
        blank=True,
        null=True
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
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

    notes = models.TextField(
        blank=True,
        null=True
    )

    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="supplier_payments_created"
    )

    payment_date = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-payment_date"]

    def __str__(self):
        return (
            f"{self.supplier.name} - "
            f"{self.amount}"
        )


class PurchaseReturn(models.Model):
    STATUS_CHOICES = [("draft", "Draft"), ("completed", "Completed"), ("cancelled", "Cancelled")]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="purchase_returns")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, related_name="purchase_returns")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_returns")
    purchase = models.ForeignKey(Purchase, on_delete=models.PROTECT, related_name="returns")
    return_number = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_purchase_returns")
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="completed_purchase_returns", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["business", "return_number"], name="unique_purchase_return_number_per_business")]

    def __str__(self):
        return self.return_number


class PurchaseReturnItem(models.Model):
    purchase_return = models.ForeignKey(PurchaseReturn, on_delete=models.CASCADE, related_name="items")
    purchase_item = models.ForeignKey(PurchaseItem, on_delete=models.PROTECT, related_name="return_items")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    cost_price = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.purchase_return.return_number} - {self.purchase_item.product.name}"


class SupplierRefund(models.Model):
    PAYMENT_METHOD_CHOICES = [("cash", "Cash"), ("mpesa", "M-PESA"), ("bank", "Bank")]
    purchase_return = models.ForeignKey(PurchaseReturn, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    reference = models.CharField(max_length=150, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supplier_refunds_received")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Supplier Refund {self.id} - {self.purchase_return.return_number}"


class PurchaseRequest(models.Model):
    STATUS_CHOICES = [(v, v.replace("_", " ").title()) for v in ["draft", "submitted", "approved", "rejected", "converted", "cancelled"]]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="purchase_requests")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, related_name="purchase_requests")
    request_number = models.CharField(max_length=50)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="draft")
    reason = models.TextField(blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_requests_created")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="purchase_requests_approved")
    converted_purchase = models.OneToOneField(Purchase, on_delete=models.SET_NULL, null=True, blank=True, related_name="source_request")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["business", "request_number"], name="unique_purchase_request_number")]


class PurchaseRequestItem(models.Model):
    purchase_request = models.ForeignKey(PurchaseRequest, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    estimated_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)


class GoodsReceipt(models.Model):
    STATUS_CHOICES = [("draft", "Draft"), ("posted", "Posted"), ("cancelled", "Cancelled")]
    purchase = models.ForeignKey(Purchase, on_delete=models.PROTECT, related_name="goods_receipts")
    grn_number = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    delivery_note_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="goods_receipts")
    received_at = models.DateTimeField(auto_now_add=True)
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]
        constraints = [models.UniqueConstraint(fields=["purchase", "grn_number"], name="unique_grn_per_purchase")]


class GoodsReceiptItem(models.Model):
    goods_receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="items")
    purchase_item = models.ForeignKey(PurchaseItem, on_delete=models.PROTECT, related_name="receipt_items")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)


class SupplierInvoice(models.Model):
    STATUS_CHOICES = [(v, v.replace("_", " ").title()) for v in ["draft", "approved", "partially_paid", "paid", "cancelled"]]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="supplier_invoices")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, related_name="supplier_invoices")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="invoices")
    purchase = models.ForeignKey(Purchase, on_delete=models.PROTECT, related_name="invoices")
    invoice_number = models.CharField(max_length=100)
    invoice_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="draft")
    attachment = models.FileField(upload_to="supplier_invoices/%Y/%m/", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supplier_invoices_created")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="supplier_invoices_approved")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-invoice_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["business", "supplier", "invoice_number"], name="unique_supplier_invoice_number")]


class SupplierPaymentAllocation(models.Model):
    payment = models.ForeignKey(SupplierPayment, on_delete=models.CASCADE, related_name="allocations")
    invoice = models.ForeignKey(SupplierInvoice, on_delete=models.PROTECT, related_name="allocations")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["payment", "invoice"], name="unique_payment_invoice_allocation")]


class SupplierCreditNote(models.Model):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="credit_notes")
    purchase_return = models.OneToOneField(PurchaseReturn, on_delete=models.PROTECT, related_name="credit_note", null=True, blank=True)
    credit_number = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PurchaseLandedCost(models.Model):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="landed_costs")
    cost_type = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    allocation_method = models.CharField(max_length=20, choices=[("value", "By Value"), ("quantity", "By Quantity")], default="value")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
