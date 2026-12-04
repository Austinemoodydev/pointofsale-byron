from uuid import uuid4

from rest_framework import serializers

from .models import (
    Brand,
    Category,
    Product,
    ProductImage,
    ProductVariant,
    Unit,
    VariantType,
    VariantValue,
    TaxClassification,
    ProductPriceTier,
    SupplierProduct,
    ProductBundleItem,
)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = [
            "id",
            "name",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class UnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = [
            "id",
            "name",
            "abbreviation",
            "is_active",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
        ]


class ProductImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = [
            "id",
            "image",
            "image_url",
            "is_primary",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "image_url",
            "created_at",
        ]

    def get_image_url(self, obj):
        request = self.context.get("request")

        if not obj.image:
            return None

        if request:
            return request.build_absolute_uri(
                obj.image.url
            )

        return obj.image.url


class BusinessValidationMixin:
    def get_business(self):
        request = self.context.get("request")

        if not request:
            return None

        user = request.user

        if user.business_id:
            return user.business

        if user.branch_id:
            return user.branch.business

        return None


class VariantTypeSerializer(
    BusinessValidationMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = VariantType
        fields = [
            "id",
            "name",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class VariantValueSerializer(
    BusinessValidationMixin,
    serializers.ModelSerializer,
):
    variant_type_name = serializers.CharField(
        source="variant_type.name",
        read_only=True,
    )

    class Meta:
        model = VariantValue
        fields = [
            "id",
            "variant_type",
            "variant_type_name",
            "name",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "variant_type_name",
            "created_at",
            "updated_at",
        ]

    def validate_variant_type(self, variant_type):
        business = self.get_business()

        if not business:
            raise serializers.ValidationError(
                "Your account is not assigned to a business."
            )

        if variant_type.business_id != business.id:
            raise serializers.ValidationError(
                "This variant type does not belong to your business."
            )

        if not variant_type.is_active:
            raise serializers.ValidationError(
                "Inactive variant types cannot be used."
            )

        return variant_type


class ProductVariantSerializer(
    BusinessValidationMixin,
    serializers.ModelSerializer,
):
    values = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=VariantValue.objects.all(),
    )
    value_details = serializers.SerializerMethodField()
    product_name = serializers.CharField(
        source="product.name",
        read_only=True,
    )
    effective_cost_price = serializers.SerializerMethodField()
    effective_selling_price = serializers.SerializerMethodField()
    effective_wholesale_price = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "product",
            "product_name",
            "values",
            "value_details",
            "sku",
            "barcode",
            "cost_price",
            "selling_price",
            "wholesale_price",
            "effective_cost_price",
            "effective_selling_price",
            "effective_wholesale_price",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "product_name",
            "value_details",
            "effective_cost_price",
            "effective_selling_price",
            "effective_wholesale_price",
            "created_at",
            "updated_at",
        ]

    def get_value_details(self, obj):
        return [
            {
                "id": value.id,
                "type_id": value.variant_type_id,
                "type": value.variant_type.name,
                "value": value.name,
            }
            for value in obj.values.all()
        ]

    def get_effective_cost_price(self, obj):
        value = (
            obj.cost_price
            if obj.cost_price is not None
            else obj.product.cost_price
        )
        return str(value)

    def get_effective_selling_price(self, obj):
        value = (
            obj.selling_price
            if obj.selling_price is not None
            else obj.product.selling_price
        )
        return str(value)

    def get_effective_wholesale_price(self, obj):
        value = (
            obj.wholesale_price
            if obj.wholesale_price is not None
            else obj.product.wholesale_price
        )

        if value is None:
            return None

        return str(value)

    def validate_product(self, product):
        business = self.get_business()

        if not business:
            raise serializers.ValidationError(
                "Your account is not assigned to a business."
            )

        if product.business_id != business.id:
            raise serializers.ValidationError(
                "This product does not belong to your business."
            )

        return product

    def validate_values(self, values):
        business = self.get_business()

        if not business:
            raise serializers.ValidationError(
                "Your account is not assigned to a business."
            )

        if not values:
            raise serializers.ValidationError(
                "Select at least one variant value."
            )

        type_ids = set()

        for value in values:
            if value.business_id != business.id:
                raise serializers.ValidationError(
                    "One or more variant values do not belong to your business."
                )

            if not value.is_active:
                raise serializers.ValidationError(
                    f"{value.name} is inactive."
                )

            if not value.variant_type.is_active:
                raise serializers.ValidationError(
                    f"{value.variant_type.name} is inactive."
                )

            if value.variant_type_id in type_ids:
                raise serializers.ValidationError(
                    (
                        "A product variant cannot contain "
                        "multiple values from the same variant type."
                    )
                )

            type_ids.add(value.variant_type_id)

        return values

    def validate_barcode(self, barcode):
        if barcode == "":
            return None

        return barcode

    def build_signature(self, values):
        return "-".join(
            str(value.id)
            for value in sorted(
                values,
                key=lambda item: item.id,
            )
        )

    def create(self, validated_data):
        values = validated_data.pop("values")
        validated_data["signature"] = self.build_signature(values)
        variant = ProductVariant.objects.create(**validated_data)
        variant.values.set(values)
        return variant

    def update(self, instance, validated_data):
        values = validated_data.pop("values", None)

        if values is not None:
            instance.signature = self.build_signature(values)

        for key, value in validated_data.items():
            setattr(instance, key, value)

        instance.save()

        if values is not None:
            instance.values.set(values)

        return instance


class ProductSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(required=False, allow_blank=True, max_length=100)
    barcode = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=100,
    )
    tax_classification_name = serializers.CharField(source="tax_classification.name", read_only=True)
    category_name = serializers.CharField(
        source="category.name",
        read_only=True,
    )

    brand_name = serializers.CharField(
        source="brand.name",
        read_only=True,
        allow_null=True,
    )

    unit_name = serializers.CharField(
        source="unit.name",
        read_only=True,
    )

    unit_abbreviation = serializers.CharField(
        source="unit.abbreviation",
        read_only=True,
    )

    images = ProductImageSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Product
        fields = [
            "id",
            "category",
            "category_name",
            "brand",
            "brand_name",
            "unit",
            "unit_name",
            "unit_abbreviation",
            "images",
            "name",
            "sku",
            "barcode",
            "description",
            "cost_price",
            "selling_price",
            "wholesale_price",
            "tax_rate",
            "tax_classification",
            "tax_classification_name",
            "track_stock",
            "reorder_level",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def get_business(self):
        request = self.context.get("request")

        if not request:
            return None

        user = request.user

        if user.business_id:
            return user.business

        if user.branch_id:
            return user.branch.business

        return None

    def validate_category(self, category):
        business = self.get_business()

        if not business:
            raise serializers.ValidationError(
                "Your account is not assigned to a business."
            )

        if category.business_id != business.id:
            raise serializers.ValidationError(
                "This category does not belong to your business."
            )

        if not category.is_active:
            raise serializers.ValidationError(
                "Inactive categories cannot be assigned to products."
            )

        return category

    def validate_brand(self, brand):
        if brand is None:
            return brand

        business = self.get_business()

        if not business:
            raise serializers.ValidationError(
                "Your account is not assigned to a business."
            )

        if brand.business_id != business.id:
            raise serializers.ValidationError(
                "This brand does not belong to your business."
            )

        if not brand.is_active:
            raise serializers.ValidationError(
                "Inactive brands cannot be assigned to products."
            )

        return brand

    def validate_unit(self, unit):
        business = self.get_business()

        if not business:
            raise serializers.ValidationError(
                "Your account is not assigned to a business."
            )

        if unit.business_id != business.id:
            raise serializers.ValidationError(
                "This unit does not belong to your business."
            )

        if not unit.is_active:
            raise serializers.ValidationError(
                "Inactive units cannot be assigned to products."
            )

        return unit

    def validate_tax_classification(self, tax_classification):
        if tax_classification and tax_classification.business_id != self.get_business().id:
            raise serializers.ValidationError("This tax classification does not belong to your business.")
        return tax_classification

    def create(self, validated_data):
        business = validated_data.get("business") or self.get_business()
        if not business:
            raise serializers.ValidationError(
                {"business": "Your account is not assigned to a business."}
            )

        if not validated_data.get("sku", "").strip():
            validated_data["sku"] = self.generate_identifier(
                business,
                "sku",
                "DUK-SKU",
            )

        if not (validated_data.get("barcode") or "").strip():
            validated_data["barcode"] = self.generate_identifier(
                business,
                "barcode",
                "DUK-BC",
            )

        return super().create(validated_data)

    @staticmethod
    def generate_identifier(business, field, prefix):
        while True:
            identifier = f"{prefix}-{uuid4().hex[:16].upper()}"
            if not Product.objects.filter(
                business=business,
                **{field: identifier},
            ).exists():
                return identifier


class TaxClassificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxClassification
        fields = ["id", "name", "code", "rate", "description", "is_active"]
        read_only_fields = ["id"]


class ProductPriceTierSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    class Meta:
        model = ProductPriceTier
        fields = ["id", "product", "product_name", "name", "minimum_quantity", "unit_price", "valid_from", "valid_until", "is_active"]
        read_only_fields = ["id", "product_name"]
    def validate_product(self, product):
        if product.business_id != self.context["request"].user.business_id:
            raise serializers.ValidationError("Product does not belong to your business.")
        return product


class SupplierProductSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    class Meta:
        model = SupplierProduct
        fields = ["id", "product", "product_name", "supplier", "supplier_name", "supplier_sku", "supplier_price", "lead_time_days", "minimum_order_quantity", "is_preferred"]
        read_only_fields = ["id", "product_name", "supplier_name"]
    def validate(self, attrs):
        business_id = self.context["request"].user.business_id
        product = attrs.get("product", getattr(self.instance, "product", None))
        supplier = attrs.get("supplier", getattr(self.instance, "supplier", None))
        if product.business_id != business_id or supplier.business_id != business_id:
            raise serializers.ValidationError("Product and supplier must belong to your business.")
        return attrs


class ProductBundleItemSerializer(serializers.ModelSerializer):
    bundle_name = serializers.CharField(source="bundle.name", read_only=True)
    component_name = serializers.CharField(source="component.name", read_only=True)
    class Meta:
        model = ProductBundleItem
        fields = ["id", "bundle", "bundle_name", "component", "component_name", "quantity"]
        read_only_fields = ["id", "bundle_name", "component_name"]

    def validate(self, attrs):
        business = self.context["request"].user.business
        bundle = attrs.get("bundle", getattr(self.instance, "bundle", None))
        component = attrs.get("component", getattr(self.instance, "component", None))
        if bundle.business_id != business.id or component.business_id != business.id:
            raise serializers.ValidationError("Products must belong to your business.")
        if bundle.id == component.id:
            raise serializers.ValidationError("A product cannot contain itself.")
        return attrs
