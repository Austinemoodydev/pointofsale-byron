from decimal import Decimal

from django.db.models import Sum

from rest_framework import serializers

from .models import (
    CommissionSettlement,
    Sale,
    SaleItem,
    SalePayment,
    SaleReturn,
    SaleReturnItem,
    RefundPayment,
    ReturnPolicy,
    SalesReturnAuditLog,
    CashierClosing,
    CashierShift,
    CashDrawerMovement,
    MpesaConfiguration,
    MpesaReconciliation,
    MpesaSTKRequest,
    MpesaConfigurationAuditLog,
    PaymentMethod,
)


class POSPaymentMethodSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = PaymentMethod
        fields = [
            "id",
            "name",
            "method_type",
            "branch",
            "branch_name",
            "is_active",
            "is_default",
            "requires_manager",
        ]
        read_only_fields = fields


class MpesaConfigurationSerializer(serializers.ModelSerializer):
    consumer_key = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
    )
    consumer_secret = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
    )
    passkey = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
    )
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = MpesaConfiguration
        fields = [
            "id",
            "name",
            "branch",
            "branch_name",
            "environment",
            "account_type",
            "shortcode",
            "consumer_key",
            "consumer_secret",
            "passkey",
            "is_active",
            "is_default",
            "connection_verified_at",
            "production_activated_at",
            "credentials_rotated_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["connection_verified_at", "production_activated_at", "credentials_rotated_at", "created_at", "updated_at"]

    def validate(self, attrs):
        if self.instance is None:
            errors = {}
            if not attrs.get("consumer_key"):
                errors["consumer_key"] = "Consumer Key is required."
            if not attrs.get("consumer_secret"):
                errors["consumer_secret"] = "Consumer Secret is required."
            if errors:
                raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        consumer_key = validated_data.pop("consumer_key", None)
        consumer_secret = validated_data.pop("consumer_secret", None)
        passkey = validated_data.pop("passkey", None)

        config = MpesaConfiguration(**validated_data)
        if consumer_key:
            config.consumer_key = consumer_key
        if consumer_secret:
            config.consumer_secret = consumer_secret
        if passkey:
            config.passkey = passkey
        config.save()
        return config

    def update(self, instance, validated_data):
        for secret_name in ["consumer_key", "consumer_secret", "passkey"]:
            value = validated_data.pop(secret_name, None)
            if value:
                setattr(instance, secret_name, value)

        for key, value in validated_data.items():
            setattr(instance, key, value)

        instance.save()
        return instance


class MpesaConfigurationAuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = MpesaConfigurationAuditLog
        fields = ["id", "configuration", "action", "changed_fields", "actor_name", "created_at"]

    def get_actor_name(self, obj):
        if not obj.actor:
            return "System"
        return obj.actor.get_full_name() or obj.actor.username


class MpesaReconciliationSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(source="sale.sale_number", read_only=True)

    class Meta:
        model = MpesaReconciliation
        fields = [
            "id",
            "transaction_code",
            "phone_number",
            "amount",
            "status",
            "transaction_time",
            "sale",
            "sale_number",
            "payment",
            "matched_at",
            "note",
            "created_at",
        ]


class MpesaSTKRequestSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(source="sale.sale_number", read_only=True)
    sale_status = serializers.CharField(source="sale.status", read_only=True)
    payment_reference = serializers.CharField(
        source="payment.reference",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = MpesaSTKRequest
        fields = [
            "id",
            "sale",
            "sale_number",
            "sale_status",
            "payment",
            "payment_reference",
            "purpose",
            "checkout_request_id",
            "merchant_request_id",
            "phone_number",
            "amount",
            "status",
            "response_code",
            "response_description",
            "created_at",
            "updated_at",
        ]


class CashDrawerMovementSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = CashDrawerMovement
        fields = [
            "id",
            "movement_type",
            "amount",
            "reason",
            "reference",
            "created_by",
            "created_by_name",
            "created_at",
            "approval_status",
            "approved_by",
            "approved_at",
        ]

    def get_created_by_name(self, obj):
        return obj.created_by.get_full_name() or obj.created_by.username


class CashDrawerMovementCreateSerializer(serializers.Serializer):
    movement_type = serializers.ChoiceField(
        choices=["cash_in", "cash_out", "petty_cash"],
    )
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    reason = serializers.CharField()
    reference = serializers.CharField(required=False, allow_blank=True)


class CashierShiftSerializer(serializers.ModelSerializer):
    cashier_name = serializers.SerializerMethodField()
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    closed_by_name = serializers.SerializerMethodField()
    movements = CashDrawerMovementSerializer(source="drawer_movements", many=True, read_only=True)
    cash_sales = serializers.SerializerMethodField()
    cash_refunds = serializers.SerializerMethodField()
    cash_in = serializers.SerializerMethodField()
    cash_out = serializers.SerializerMethodField()
    live_expected_cash = serializers.SerializerMethodField()

    class Meta:
        model = CashierShift
        fields = [
            "id",
            "cashier",
            "cashier_name",
            "branch",
            "branch_name",
            "shift_date",
            "opening_float",
            "cash_sales",
            "cash_refunds",
            "cash_in",
            "cash_out",
            "expected_cash",
            "live_expected_cash",
            "counted_cash",
            "variance",
            "status",
            "note",
            "closing_note",
            "opened_at",
            "closed_at",
            "closed_by",
            "closed_by_name",
            "movements",
        ]

    def get_cashier_name(self, obj):
        return obj.cashier.get_full_name() or obj.cashier.username

    def get_closed_by_name(self, obj):
        if not obj.closed_by:
            return None
        return obj.closed_by.get_full_name() or obj.closed_by.username

    def _totals(self, obj):
        from .services import calculate_cashier_shift_summary
        return calculate_cashier_shift_summary(obj)

    def get_cash_sales(self, obj):
        return self._totals(obj)["cash_sales"]

    def get_cash_refunds(self, obj):
        return self._totals(obj)["cash_refunds"]

    def get_cash_in(self, obj):
        return self._totals(obj)["cash_in"]

    def get_cash_out(self, obj):
        return self._totals(obj)["cash_out"]

    def get_live_expected_cash(self, obj):
        return self._totals(obj)["expected_cash"]


class OpenCashierShiftSerializer(serializers.Serializer):
    opening_float = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )
    note = serializers.CharField(required=False, allow_blank=True)


class CashierClosingSerializer(serializers.ModelSerializer):
    cashier_name = serializers.SerializerMethodField()
    cash_in_total = serializers.SerializerMethodField()
    cash_out_total = serializers.SerializerMethodField()
    petty_cash_total = serializers.SerializerMethodField()

    class Meta:
        model = CashierClosing
        fields = [
            "id",
            "shift",
            "cashier",
            "cashier_name",
            "closing_date",
            "opening_cash",
            "expected_cash",
            "counted_cash",
            "cash_difference",
            "cash_sales",
            "cash_refunds",
            "cash_in_total",
            "cash_out_total",
            "petty_cash_total",
            "mpesa_sales",
            "bank_sales",
            "total_sales",
            "transaction_count",
            "note",
            "status",
            "approval_status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
            "closed_at",
            "created_at",
        ]

    def get_cashier_name(self, obj):
        return obj.cashier.get_full_name() or obj.cashier.username

    def get_cash_in_total(self, obj):
        return self._movement_total(obj, "cash_in")

    def get_cash_out_total(self, obj):
        return self._movement_total(obj, "cash_out")

    def get_petty_cash_total(self, obj):
        return self._movement_total(obj, "petty_cash")

    def _movement_total(self, obj, movement_type):
        if obj.shift_id:
            queryset = obj.shift.drawer_movements.all()
        else:
            queryset = obj.cashier.cash_drawer_movements.filter(
                shift__shift_date=obj.closing_date,
                branch=obj.branch,
            )
        return (
            queryset.filter(
                movement_type=movement_type,
            ).exclude(
                approval_status__in=["pending", "rejected"],
            ).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )


class CashierClosingCreateSerializer(serializers.Serializer):
    counted_cash = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )
    note = serializers.CharField(required=False, allow_blank=True)


class ReturnPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnPolicy
        fields = [
            "return_window_days",
            "require_receipt",
            "cashier_max_return_amount",
            "manager_approval_required",
            "allow_return_after_window_for_manager",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]


class SaleItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(
        source="product.name",
        read_only=True,
    )

    variant_sku = serializers.CharField(
        source="variant.sku",
        read_only=True,
        allow_null=True,
    )

    variant_values = serializers.SerializerMethodField()

    class Meta:
        model = SaleItem
        fields = [
            "id",
            "product",
            "product_name",
            "variant",
            "variant_sku",
            "variant_values",
            "quantity",
            "unit_price",
            "discount",
            "tax",
            "line_total",
        ]

    def get_variant_values(self, obj):
        if not obj.variant_id:
            return []

        return [
            {
                "type": value.variant_type.name,
                "value": value.name,
            }
            for value in obj.variant.values.all()
        ]


class CommissionSettlementSerializer(serializers.ModelSerializer):
    salesperson_name = serializers.SerializerMethodField()

    class Meta:
        model = CommissionSettlement
        fields = [
            "id", "salesperson", "salesperson_name", "amount",
            "payment_method", "reference", "note", "created_at",
        ]
        read_only_fields = fields

    def get_salesperson_name(self, obj):
        return obj.salesperson.get_full_name() or obj.salesperson.username


class SalesReturnItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(
        source="sale_item.product.name",
        read_only=True,
    )
    unit_price = serializers.DecimalField(
        source="sale_item.unit_price",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )
    total = serializers.DecimalField(
        source="refund_amount",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = SaleReturnItem
        fields = [
            "id",
            "sale_item",
            "product_name",
            "quantity",
            "unit_price",
            "total",
        ]
        read_only_fields = fields


class SalesRefundSerializer(serializers.ModelSerializer):
    processed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = RefundPayment
        fields = [
            "id",
            "amount",
            "payment_method",
            "reference",
            "processed_by",
            "processed_by_name",
            "created_at",
        ]
        read_only_fields = fields

    def get_processed_by_name(self, obj):
        if not obj.processed_by:
            return "Unknown"
        return obj.processed_by.get_full_name() or obj.processed_by.username


class SalesReturnAuditLogSerializer(serializers.ModelSerializer):
    performed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SalesReturnAuditLog
        fields = [
            "id",
            "action",
            "performed_by",
            "performed_by_name",
            "note",
            "created_at",
        ]
        read_only_fields = fields

    def get_performed_by_name(self, obj):
        if not obj.performed_by:
            return None
        return obj.performed_by.get_full_name() or obj.performed_by.username


class SalesReturnSerializer(serializers.ModelSerializer):
    items = SalesReturnItemSerializer(many=True, read_only=True)
    refunds = SalesRefundSerializer(
        source="payments",
        many=True,
        read_only=True,
    )
    return_total = serializers.SerializerMethodField()
    refunded_total = serializers.SerializerMethodField()
    remaining_refundable = serializers.SerializerMethodField()
    refund_status = serializers.SerializerMethodField()
    audit_logs = SalesReturnAuditLogSerializer(many=True, read_only=True)

    class Meta:
        model = SaleReturn
        fields = [
            "id",
            "return_number",
            "sale",
            "reason",
            "status",
            "approval_status",
            "approved_by",
            "approved_at",
            "rejected_by",
            "rejected_at",
            "approval_note",
            "items",
            "return_total",
            "refunded_total",
            "remaining_refundable",
            "refund_status",
            "refunds",
            "audit_logs",
            "created_at",
            "completed_at",
        ]
        read_only_fields = fields

    def get_return_total(self, obj):
        return sum(
            (item.refund_amount for item in obj.items.all()),
            Decimal("0.00"),
        )

    def get_refunded_total(self, obj):
        return sum(
            (refund.amount for refund in obj.payments.all()),
            Decimal("0.00"),
        )

    def get_remaining_refundable(self, obj):
        return max(
            self.get_return_total(obj) - self.get_refunded_total(obj),
            Decimal("0.00"),
        )

    def get_refund_status(self, obj):
        total = self.get_return_total(obj)
        refunded = self.get_refunded_total(obj)
        if refunded <= 0:
            return "not_refunded"
        if refunded < total:
            return "partially_refunded"
        return "fully_refunded"


class SalesReturnCreateItemSerializer(serializers.Serializer):
    sale_item_id = serializers.IntegerField()
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class SalesReturnCreateSerializer(serializers.Serializer):
    sale_id = serializers.IntegerField()
    reason = serializers.CharField()
    items = SalesReturnCreateItemSerializer(
        many=True,
        allow_empty=False,
    )


class SalesRefundCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    payment_method = serializers.ChoiceField(
        choices=["cash", "mpesa"],
    )
    reference = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class SalesExchangeCreateSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True)
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    unit_price = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class SalePaymentSerializer(serializers.ModelSerializer):

    class Meta:
        model = SalePayment
        fields = [
            "id",
            "amount",
            "amount_received",
            "change_amount",
            "payment_method",
            "reference",
            "payment_details",
            "created_at",
        ]
        read_only_fields = [
            "amount",
            "change_amount",
            "created_at",
        ]


class SaleSerializer(serializers.ModelSerializer):

    salesperson_name = serializers.SerializerMethodField()

    items = SaleItemSerializer(
        many=True,
        read_only=True
    )

    payments = SalePaymentSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = Sale
        fields = [
            "id",
            "sale_number",
            "business",
            "branch",
            "cashier",
            "salesperson",
            "salesperson_name",
            "commission_rate",
            "commission_amount",
            "status",
            "subtotal",
            "discount",
            "tax",
            "total",
            "items",
            "payments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "salesperson_name",
            "commission_rate",
            "commission_amount",
            "subtotal",
            "discount",
            "tax",
            "total",
            "items",
            "payments",
            "created_at",
            "updated_at",
        ]

    def get_salesperson_name(self, obj):
        if not obj.salesperson:
            return None
        return obj.salesperson.get_full_name() or obj.salesperson.username


class AddSaleItemSerializer(serializers.Serializer):

    product_id = serializers.IntegerField()

    variant_id = serializers.IntegerField(
        required=False,
        allow_null=True,
    )

    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01")
    )

    unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False,
    )

    price_override_approval_id = serializers.IntegerField(required=False, allow_null=True)


class PaymentInputSerializer(serializers.Serializer):

    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False
    )

    amount_received = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False
    )

    payment_method = serializers.ChoiceField(
        choices=[
            ("cash", "Cash"),
            ("mpesa", "M-Pesa"),
            ("bank", "Bank"),
            ("card", "Card"),
            ("cheque", "Cheque"),
            ("credit", "Credit"),
        ]
    )

    payment_details = serializers.JSONField(required=False, default=dict)

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True
    )


class CheckoutSerializer(serializers.Serializer):

    payments = PaymentInputSerializer(
        many=True,
        allow_empty=False
    )


class RefundSerializer(serializers.Serializer):

    reason = serializers.CharField(
        required=False,
        allow_blank=True
    )
