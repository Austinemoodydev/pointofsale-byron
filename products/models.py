from django.db import models


class Category(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="categories"
    )

    name = models.CharField(max_length=100)

    description = models.TextField(
        blank=True,
        null=True
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="unique_category_per_business"
            )
        ]

    def __str__(self):
        return self.name


class Brand(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="brands"
    )

    name = models.CharField(max_length=100)

    description = models.TextField(
        blank=True,
        null=True
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="unique_brand_per_business"
            )
        ]

    def __str__(self):
        return self.name


class Unit(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="units"
    )

    name = models.CharField(max_length=50)

    abbreviation = models.CharField(max_length=10)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="unique_unit_per_business"
            ),
            models.UniqueConstraint(
                fields=["business", "abbreviation"],
                name="unique_unit_abbreviation_per_business"
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.abbreviation})"


class Product(models.Model):

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="products"
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products"
    )

    brand = models.ForeignKey(
        Brand,
        on_delete=models.PROTECT,
        related_name="products",
        blank=True,
        null=True
    )

    unit = models.ForeignKey(
        Unit,
        on_delete=models.PROTECT,
        related_name="products"
    )

    name = models.CharField(max_length=200)

    sku = models.CharField(max_length=100)

    barcode = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    description = models.TextField(
        blank=True,
        null=True
    )

    cost_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    wholesale_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True
    )

    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0
    )

    tax_classification = models.ForeignKey(
        "TaxClassification", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="products"
    )

    track_stock = models.BooleanField(
        default=True
    )

    reorder_level = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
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
                fields=["business", "sku"],
                name="unique_product_sku_per_business"
            ),
            models.UniqueConstraint(
                fields=["business", "barcode"],
                name="unique_product_barcode_per_business"
            ),
        ]

    def __str__(self):
        return self.name


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images",
    )

    image = models.ImageField(
        upload_to="products/%Y/%m/",
    )

    is_primary = models.BooleanField(
        default=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = [
            "-is_primary",
            "created_at",
        ]

    def __str__(self):
        return f"{self.product.name} image"


class VariantType(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="variant_types",
    )

    name = models.CharField(
        max_length=100,
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="unique_variant_type_per_business",
            ),
        ]

    def __str__(self):
        return self.name


class VariantValue(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="variant_values",
    )

    variant_type = models.ForeignKey(
        VariantType,
        on_delete=models.CASCADE,
        related_name="values",
    )

    name = models.CharField(
        max_length=100,
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = [
            "variant_type__name",
            "name",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "variant_type",
                    "name",
                ],
                name="unique_value_per_variant_type",
            ),
        ]

    def __str__(self):
        return f"{self.variant_type.name}: {self.name}"


class ProductVariant(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="product_variants",
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
    )

    values = models.ManyToManyField(
        VariantValue,
        related_name="product_variants",
    )

    sku = models.CharField(
        max_length=100,
    )

    barcode = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    cost_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
    )

    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
    )

    wholesale_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
    )

    signature = models.CharField(
        max_length=255,
        db_collation="ascii_general_ci",
    )

    is_active = models.BooleanField(
        default=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = [
            "product__name",
            "sku",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "business",
                    "sku",
                ],
                name="unique_variant_sku_per_business",
            ),
            models.UniqueConstraint(
                fields=[
                    "business",
                    "barcode",
                ],
                name="unique_variant_barcode_per_business",
            ),
            models.UniqueConstraint(
                fields=[
                    "product",
                    "signature",
                ],
                name="unique_variant_combination_per_product",
            ),
        ]

    def __str__(self):
        return f"{self.product.name} - {self.sku}"


class TaxClassification(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="product_tax_classes")
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=40)
    rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["business", "code"], name="unique_tax_class_code_per_business")]


class ProductPriceTier(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="product_price_tiers")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="price_tiers")
    name = models.CharField(max_length=100, default="Wholesale")
    minimum_quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["product__name", "minimum_quantity"]
        constraints = [models.UniqueConstraint(fields=["product", "name", "minimum_quantity"], name="unique_product_price_tier")]


class SupplierProduct(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="supplier_products")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="supplier_mappings")
    supplier = models.ForeignKey("suppliers.Supplier", on_delete=models.CASCADE, related_name="product_mappings")
    supplier_sku = models.CharField(max_length=100, blank=True)
    supplier_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    lead_time_days = models.PositiveIntegerField(default=0)
    minimum_order_quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    is_preferred = models.BooleanField(default=False)

    class Meta:
        ordering = ["product__name", "supplier__name"]
        constraints = [models.UniqueConstraint(fields=["product", "supplier"], name="unique_supplier_product_mapping")]


class ProductBundleItem(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="product_bundle_items")
    bundle = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="bundle_items")
    component = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="included_in_bundles")
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)

    class Meta:
        ordering = ["bundle__name", "component__name"]
        constraints = [models.UniqueConstraint(fields=["bundle", "component"], name="unique_bundle_component")]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.bundle_id == self.component_id:
            raise ValidationError("A product cannot contain itself as a bundle component.")
        if self.bundle_id and self.component_id and self.bundle.business_id != self.component.business_id:
            raise ValidationError("Bundle components must belong to the same business.")
