from django.db import models


class Warehouse(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="warehouses")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.CASCADE, related_name="warehouses")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30)
    address = models.CharField(max_length=255, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["business", "code"], name="unique_warehouse_code_per_business")]
        ordering = ["branch__name", "name"]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.branch_id and self.business_id and self.branch.business_id != self.business_id:
            raise ValidationError("Warehouse branch must belong to the same business.")

    def __str__(self):
        return f"{self.branch.name} - {self.name}"


class Stock(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="stock_records"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        related_name="stock_records"
    )

    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_records")

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="stock_records"
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    minimum_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    maximum_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["product__name"]

        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "product"],
                name="unique_stock_per_warehouse_product"
            )
        ]

    def __str__(self):
        return f"{self.product.name} - {self.branch.name}"


class VariantStock(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="variant_stock_records",
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        related_name="variant_stock_records",
    )

    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="variant_stock_records")

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="variant_stock_records",
    )

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        related_name="stock_records",
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )

    minimum_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )

    maximum_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = [
            "product__name",
            "variant__sku",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "variant"],
                name="unique_stock_per_warehouse_variant",
            )
        ]

    def __str__(self):
        return (
            f"{self.product.name} - "
            f"{self.variant.sku} - "
            f"{self.branch.name}"
        )


class StockTransaction(models.Model):

    TRANSACTION_TYPES = [
        ("opening", "Opening Stock"),
        ("purchase", "Purchase"),
        ("sale", "Sale"),
        ("sale_return", "Sale Return"),
        ("purchase_return", "Purchase Return"),
        ("damage", "Damage"),
        ("adjustment", "Adjustment"),
        ("transfer_in", "Transfer In"),
        ("transfer_out", "Transfer Out"),
        ("reservation", "Payment Reservation"),
        ("reservation_release", "Reservation Release"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="stock_transactions"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        related_name="stock_transactions"
    )

    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_transactions")

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="stock_transactions"
    )

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.PROTECT,
        related_name="stock_transactions",
        blank=True,
        null=True,
    )

    transaction_type = models.CharField(
        max_length=30,
        choices=TRANSACTION_TYPES
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2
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
        related_name="stock_transactions_created"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        item_name = self.product.name

        if self.variant_id:
            item_name = (
                f"{self.product.name} "
                f"({self.variant.sku})"
            )

        return (
            f"{item_name} - "
            f"{self.get_transaction_type_display()} - "
            f"{self.quantity}"
        )


class StockBatch(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="stock_batches")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="batches")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="stock_batches")
    variant = models.ForeignKey("products.ProductVariant", on_delete=models.PROTECT, null=True, blank=True, related_name="stock_batches")
    batch_number = models.CharField(max_length=100)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    manufactured_at = models.DateField(null=True, blank=True)
    expires_at = models.DateField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["expires_at", "product__name"]
        constraints = [models.UniqueConstraint(fields=["warehouse", "product", "variant", "batch_number"], name="unique_stock_batch")]


class StockTransfer(models.Model):
    STATUS_CHOICES = [(value, value.replace("_", " ").title()) for value in ["requested", "approved", "dispatched", "in_transit", "received", "cancelled"]]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="stock_transfers")
    reference = models.CharField(max_length=50)
    source = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="outgoing_transfers")
    destination = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="incoming_transfers")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="requested")
    notes = models.TextField(blank=True)
    requested_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="stock_transfers_requested")
    approved_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_transfers_approved")
    dispatched_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_transfers_dispatched")
    received_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_transfers_received")
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["business", "reference"], name="unique_transfer_reference")]


class StockTransferItem(models.Model):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="transfer_items")
    variant = models.ForeignKey("products.ProductVariant", on_delete=models.PROTECT, null=True, blank=True, related_name="transfer_items")
    quantity_requested = models.DecimalField(max_digits=12, decimal_places=2)
    quantity_dispatched = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    quantity_received = models.DecimalField(max_digits=12, decimal_places=2, default=0)


class StockCount(models.Model):
    STATUS_CHOICES = [("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved"), ("rejected", "Rejected")]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="stock_counts")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_counts")
    reference = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    is_cycle_count = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="stock_counts_created")
    approved_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_counts_approved")
    created_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["business", "reference"], name="unique_stock_count_reference")]


class StockCountItem(models.Model):
    count = models.ForeignKey(StockCount, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="count_items")
    expected_quantity = models.DecimalField(max_digits=12, decimal_places=2)
    counted_quantity = models.DecimalField(max_digits=12, decimal_places=2)
    variance = models.DecimalField(max_digits=12, decimal_places=2)


class StockSerialNumber(models.Model):
    STATUS_CHOICES = [("in_stock", "In stock"), ("reserved", "Reserved"), ("sold", "Sold"), ("damaged", "Damaged"), ("transferred", "Transferred")]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="stock_serials")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="serial_numbers")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="serial_numbers")
    batch = models.ForeignKey(StockBatch, on_delete=models.SET_NULL, null=True, blank=True, related_name="serial_numbers")
    serial_number = models.CharField(max_length=150)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="in_stock")
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["product__name", "serial_number"]
        constraints = [models.UniqueConstraint(fields=["business", "serial_number"], name="unique_serial_per_business")]


class StockReservation(models.Model):
    STATUS_CHOICES = [("active", "Active"), ("fulfilled", "Fulfilled"), ("released", "Released"), ("expired", "Expired")]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="inventory_reservations")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="reservations")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="inventory_reservations")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, related_name="inventory_reservations_created")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at"]


class StockDisposition(models.Model):
    REASONS = [("damaged", "Damaged"), ("expired", "Expired"), ("lost", "Lost"), ("recalled", "Recalled")]
    STATUS_CHOICES = [("quarantined", "Quarantined"), ("approved", "Approved"), ("disposed", "Disposed"), ("rejected", "Rejected")]
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="stock_dispositions")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="dispositions")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="stock_dispositions")
    batch = models.ForeignKey(StockBatch, on_delete=models.SET_NULL, null=True, blank=True, related_name="dispositions")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=20, choices=REASONS)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="quarantined")
    notes = models.TextField(blank=True)
    reported_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="stock_dispositions_reported")
    approved_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_dispositions_approved")
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["-created_at"]
