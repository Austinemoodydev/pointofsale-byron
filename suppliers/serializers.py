from decimal import Decimal
from django.db.models import Sum
from rest_framework import serializers

from products.models import Product

from .models import (
    GoodsReceipt, GoodsReceiptItem, Purchase, PurchaseItem, PurchaseLandedCost,
    PurchaseRequest, PurchaseRequestItem, PurchaseReturn, PurchaseReturnItem,
    Supplier, SupplierCreditNote, SupplierInvoice, SupplierPayment,
    SupplierPaymentAllocation, SupplierRefund,
)
from .services import get_supplier_balance


class SupplierSerializer(serializers.ModelSerializer):
    total_purchases = serializers.SerializerMethodField()
    total_payments = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()

    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "phone",
            "email",
            "address",
            "tax_number",
            "notes",
            "is_active",
            "total_purchases",
            "total_payments",
            "balance",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "total_purchases",
            "total_payments",
            "balance",
            "created_at",
            "updated_at",
        ]

    def validate_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Supplier name is required."
            )

        return value

    def _balance(self, obj):
        cache = getattr(self, "_balance_cache", None)

        if cache is None:
            cache = self._balance_cache = {}

        if obj.pk not in cache:
            cache[obj.pk] = get_supplier_balance(
                business=obj.business,
                supplier=obj,
            )

        return cache[obj.pk]

    def get_total_purchases(self, obj):
        return str(self._balance(obj)["total_purchases"])

    def get_total_payments(self, obj):
        return str(self._balance(obj)["total_payments"])

    def get_balance(self, obj):
        return str(self._balance(obj)["balance"])


class PurchaseItemSerializer(serializers.ModelSerializer):
    product_id = serializers.PrimaryKeyRelatedField(
        source="product",
        queryset=Product.objects.none(),
        write_only=True,
    )
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)

    class Meta:
        model = PurchaseItem
        fields = [
            "id",
            "product_id",
            "product_name",
            "product_sku",
            "quantity",
            "quantity_received",
            "cost_price",
            "tax_rate",
            "tax_amount",
            "total_amount",
        ]
        read_only_fields = ["id", "quantity_received", "tax_amount", "total_amount"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")

        if request and request.user.is_authenticated and request.user.business_id:
            self.fields["product_id"].queryset = Product.objects.filter(
                business_id=request.user.business_id,
                is_active=True,
            )

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value

    def validate_cost_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Cost price cannot be negative.")
        return value


class PurchaseSerializer(serializers.ModelSerializer):
    supplier_id = serializers.IntegerField(write_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    items = PurchaseItemSerializer(many=True)

    class Meta:
        model = Purchase
        fields = [
            "id",
            "purchase_number",
            "supplier_id",
            "supplier_name",
            "branch_name",
            "status",
            "payment_status",
            "payment_method",
            "subtotal",
            "tax_amount",
            "total_amount",
            "notes",
            "purchase_date",
            "updated_at",
            "approved_by",
            "approved_at",
            "sent_at",
            "expected_delivery_date",
            "items",
        ]
        read_only_fields = [
            "id",
            "purchase_number",
            "supplier_name",
            "branch_name",
            "status",
            "payment_status",
            "subtotal",
            "tax_amount",
            "total_amount",
            "purchase_date",
            "updated_at",
            "approved_by",
            "approved_at",
            "sent_at",
        ]


class GoodsReceiptItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="purchase_item.product.name", read_only=True)
    class Meta:
        model = GoodsReceiptItem
        fields = ["id", "purchase_item", "product_name", "quantity"]


class GoodsReceiptSerializer(serializers.ModelSerializer):
    items = GoodsReceiptItemSerializer(many=True, read_only=True)
    class Meta:
        model = GoodsReceipt
        fields = ["id", "purchase", "grn_number", "status", "delivery_note_number", "notes", "received_by", "received_at", "posted_at", "items"]
        read_only_fields = fields


class SupplierInvoiceSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    purchase_number = serializers.CharField(source="purchase.purchase_number", read_only=True)
    amount_paid = serializers.SerializerMethodField()
    class Meta:
        model = SupplierInvoice
        fields = ["id", "business", "branch", "supplier", "supplier_name", "purchase", "purchase_number", "invoice_number", "invoice_date", "due_date", "subtotal", "tax_amount", "total_amount", "status", "attachment", "amount_paid", "created_at"]
        read_only_fields = ["id", "business", "branch", "supplier", "supplier_name", "purchase_number", "status", "amount_paid", "created_at"]
    def get_amount_paid(self, obj):
        return str(obj.allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00"))


class SupplierPaymentAllocationSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.invoice_number", read_only=True)
    class Meta:
        model = SupplierPaymentAllocation
        fields = ["id", "payment", "invoice", "invoice_number", "amount", "created_at"]


class PurchaseRequestItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    class Meta:
        model = PurchaseRequestItem
        fields = ["id", "product", "product_name", "quantity", "estimated_cost"]


class PurchaseRequestSerializer(serializers.ModelSerializer):
    items = PurchaseRequestItemSerializer(many=True)
    class Meta:
        model = PurchaseRequest
        fields = ["id", "branch", "request_number", "status", "reason", "requested_by", "approved_by", "converted_purchase", "created_at", "items"]
        read_only_fields = ["id", "request_number", "status", "requested_by", "approved_by", "converted_purchase", "created_at"]


class SupplierCreditNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = SupplierCreditNote
        fields = "__all__"


class PurchaseLandedCostSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseLandedCost
        fields = "__all__"


class SupplierPaymentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    purchase_number = serializers.CharField(
        source="purchase.purchase_number",
        read_only=True,
        allow_null=True,
    )
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SupplierPayment
        fields = [
            "id",
            "supplier",
            "supplier_name",
            "purchase",
            "purchase_number",
            "amount",
            "payment_method",
            "reference",
            "notes",
            "created_by_name",
            "payment_date",
        ]
        read_only_fields = [
            "id",
            "supplier",
            "supplier_name",
            "purchase",
            "purchase_number",
            "created_by_name",
            "payment_date",
        ]

    def get_created_by_name(self, obj):
        if not obj.created_by:
            return None
        full_name = f"{obj.created_by.first_name} {obj.created_by.last_name}".strip()
        return full_name or obj.created_by.username


class PurchaseReturnItemSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(source="purchase_item.product_id", read_only=True)
    product_name = serializers.CharField(source="purchase_item.product.name", read_only=True)

    class Meta:
        model = PurchaseReturnItem
        fields = ["id", "purchase_item", "product_id", "product_name", "quantity", "cost_price", "tax_rate", "subtotal", "tax_amount", "total_amount"]
        read_only_fields = fields


class SupplierRefundSerializer(serializers.ModelSerializer):
    received_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SupplierRefund
        fields = ["id", "purchase_return", "amount", "payment_method", "reference", "received_by_name", "created_at"]
        read_only_fields = fields

    def get_received_by_name(self, obj):
        return obj.received_by.get_full_name() or obj.received_by.username


class PurchaseReturnSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    purchase_number = serializers.CharField(source="purchase.purchase_number", read_only=True)
    items = PurchaseReturnItemSerializer(many=True, read_only=True)
    refunds = SupplierRefundSerializer(many=True, read_only=True)

    class Meta:
        model = PurchaseReturn
        fields = ["id", "return_number", "purchase", "purchase_number", "supplier", "supplier_name", "status", "subtotal", "tax_amount", "total_amount", "reason", "items", "refunds", "created_at", "completed_at"]
        read_only_fields = fields
