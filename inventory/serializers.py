# create serializers here
from rest_framework import serializers

from .models import Stock, StockTransaction, VariantStock, Warehouse, StockBatch, StockTransfer, StockTransferItem, StockCount, StockCountItem, StockSerialNumber, StockReservation, StockDisposition


class WarehouseSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = Warehouse
        fields = ["id", "branch", "branch_name", "name", "code", "address", "is_default", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "branch_name", "created_at", "updated_at"]


class StockSerializer(serializers.ModelSerializer):

    product_name = serializers.CharField(
        source="product.name",
        read_only=True,
    )

    class Meta:
        model = Stock

        fields = [
            "id",
            "warehouse",
            "product",
            "product_name",
            "quantity",
            "minimum_quantity",
            "maximum_quantity",
            "updated_at",
        ]


class VariantStockSerializer(serializers.ModelSerializer):

    product_name = serializers.CharField(
        source="product.name",
        read_only=True,
    )

    variant_sku = serializers.CharField(
        source="variant.sku",
        read_only=True,
    )

    class Meta:
        model = VariantStock

        fields = [
            "id",
            "warehouse",
            "product",
            "product_name",
            "variant",
            "variant_sku",
            "quantity",
            "minimum_quantity",
            "maximum_quantity",
            "updated_at",
        ]


class StockBatchSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    variant_sku = serializers.CharField(source="variant.sku", read_only=True, allow_null=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    expiry_status = serializers.SerializerMethodField()

    class Meta:
        model = StockBatch
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "variant", "variant_sku", "batch_number", "quantity", "manufactured_at", "expires_at", "received_at", "cost_price", "notes", "expiry_status"]
        read_only_fields = ["id", "warehouse_name", "product_name", "variant_sku", "received_at", "expiry_status"]

    def get_expiry_status(self, obj):
        from datetime import timedelta
        from django.utils import timezone
        if not obj.expires_at:
            return "no_expiry"
        if obj.expires_at < timezone.localdate():
            return "expired"
        if obj.expires_at <= timezone.localdate() + timedelta(days=30):
            return "expiring_soon"
        return "valid"


class StockTransferItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    class Meta:
        model = StockTransferItem
        fields = ["id", "product", "product_name", "variant", "quantity_requested", "quantity_dispatched", "quantity_received"]
        read_only_fields = ["id", "product_name", "quantity_dispatched", "quantity_received"]


class StockTransferSerializer(serializers.ModelSerializer):
    items = StockTransferItemSerializer(many=True)
    source_name = serializers.CharField(source="source.name", read_only=True)
    destination_name = serializers.CharField(source="destination.name", read_only=True)
    requested_by_name = serializers.CharField(source="requested_by.get_full_name", read_only=True)
    class Meta:
        model = StockTransfer
        fields = ["id", "reference", "source", "source_name", "destination", "destination_name", "status", "notes", "requested_by_name", "created_at", "approved_at", "dispatched_at", "received_at", "items"]
        read_only_fields = ["id", "reference", "status", "requested_by_name", "created_at", "approved_at", "dispatched_at", "received_at"]


class StockCountItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    class Meta:
        model = StockCountItem
        fields = ["id", "product", "product_name", "expected_quantity", "counted_quantity", "variance"]
        read_only_fields = ["id", "product_name", "expected_quantity", "variance"]


class StockCountSerializer(serializers.ModelSerializer):
    items = StockCountItemSerializer(many=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    class Meta:
        model = StockCount
        fields = ["id", "reference", "warehouse", "warehouse_name", "status", "is_cycle_count", "notes", "created_at", "submitted_at", "approved_at", "items"]
        read_only_fields = ["id", "reference", "warehouse_name", "status", "created_at", "submitted_at", "approved_at"]


class StockSerialSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    class Meta:
        model = StockSerialNumber
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "batch", "serial_number", "status", "notes", "created_at"]
        read_only_fields = ["id", "warehouse_name", "product_name", "created_at"]


class StockReservationSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    class Meta:
        model = StockReservation
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "quantity", "reference", "status", "expires_at", "created_at"]
        read_only_fields = ["id", "warehouse_name", "product_name", "created_at"]


class StockDispositionSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    class Meta:
        model = StockDisposition
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "batch", "quantity", "reason", "status", "notes", "created_at", "approved_at"]
        read_only_fields = ["id", "warehouse_name", "product_name", "status", "created_at", "approved_at"]
