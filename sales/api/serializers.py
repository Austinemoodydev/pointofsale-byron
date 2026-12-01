from decimal import Decimal
from django.db.models import Sum

from rest_framework import serializers

from sales.models import Sale, SaleItem, SalePayment, PaymentSettlement, PaymentAuditLog, PaymentProviderConfiguration, SettlementImport, PaymentDispute, SaleDiscountApproval, SalePriceOverrideApproval, SalePaymentOverrideApproval, SaleReceiptPrintLog, OfflineSaleSyncReview, Promotion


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
            "id",
            "amount",
            "change_amount",
            "created_at",
        ]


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
    returned_quantity = serializers.SerializerMethodField()
    fully_returned = serializers.SerializerMethodField()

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
            "returned_quantity",
            "fully_returned",
        ]
        read_only_fields = [
            "id",
            "unit_price",
            "line_total",
        ]

    def get_variant_values(self, obj):
        if not obj.variant_id:
            return []
        return [{"type": value.variant_type.name, "value": value.name} for value in obj.variant.values.all()]

    def get_returned_quantity(self, obj):
        total = obj.returned_items.filter(sale_return__status="completed").aggregate(total=Sum("quantity"))["total"] or Decimal("0.00")
        return str(total.quantize(Decimal("0.01")))

    def get_fully_returned(self, obj):
        return Decimal(self.get_returned_quantity(obj)) >= Decimal(str(obj.quantity))


class PaymentSettlementSerializer(serializers.ModelSerializer):
    payment_method = serializers.CharField(source="payment.payment_method", read_only=True)
    sale_number = serializers.CharField(source="payment.sale.sale_number", read_only=True)
    payment_reference = serializers.CharField(source="payment.reference", read_only=True, allow_null=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True, allow_null=True)

    class Meta:
        model = PaymentSettlement
        fields = [
            "id", "payment", "payment_method", "sale_number", "payment_reference",
            "business", "branch", "status", "expected_amount", "settled_amount",
            "processing_fee", "net_settled_amount", "recovery_customer",
            "settlement_reference", "settlement_date", "failure_reason", "reviewed_by",
            "reviewed_by_name", "reviewed_at", "created_at", "updated_at",
        ]
        read_only_fields = fields


class SettlePaymentSerializer(serializers.Serializer):
    settled_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.00"))
    processing_fee = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.00"), required=False, default=Decimal("0.00"))
    settlement_reference = serializers.CharField(max_length=150)
    settlement_date = serializers.DateField()


class FailPaymentSettlementSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=500)
    recovery_customer_id = serializers.IntegerField(required=False, allow_null=True)


class PaymentAuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True, allow_null=True)
    sale_number = serializers.CharField(source="sale.sale_number", read_only=True, allow_null=True)

    class Meta:
        model = PaymentAuditLog
        fields = ["id", "sale", "sale_number", "payment", "action", "actor", "actor_name", "details", "created_at"]
        read_only_fields = fields

class PaymentProviderConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentProviderConfiguration
        fields = ["id","name","provider_type","settlement_format","reference_column","amount_column","fee_column","date_column","is_active","created_at"]
        read_only_fields = ["id","created_at"]

class SettlementImportSerializer(serializers.ModelSerializer):
    provider_name = serializers.CharField(source="provider.name", read_only=True)
    class Meta:
        model = SettlementImport
        fields = ["id","provider","provider_name","filename","status","row_count","matched_count","exception_count","created_at"]
        read_only_fields = fields

class PaymentDisputeSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(source="payment.sale.sale_number", read_only=True)
    payment_method = serializers.CharField(source="payment.payment_method", read_only=True)
    class Meta:
        model = PaymentDispute
        fields = ["id","payment","sale_number","payment_method","dispute_type","amount","reason","status","external_reference","created_by","resolved_by","resolved_at","created_at"]
        read_only_fields = ["id","sale_number","payment_method","created_by","resolved_by","resolved_at","created_at"]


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

    cashier_name = serializers.CharField(
        source="cashier.username",
        read_only=True
    )

    customer_name = serializers.CharField(
        source="customer.name",
        read_only=True,
        allow_null=True,
    )

    customer_phone = serializers.CharField(
        source="customer.phone",
        read_only=True,
        allow_null=True,
    )

    credit_amount = serializers.SerializerMethodField()
    received_amount = serializers.SerializerMethodField()
    outstanding_amount = serializers.SerializerMethodField()
    has_received_payment = serializers.SerializerMethodField()
    receipt_print_count = serializers.SerializerMethodField()
    refund_total = serializers.SerializerMethodField()
    returned_item_count = serializers.SerializerMethodField()
    outstanding_balance = serializers.SerializerMethodField()
    receipt_status = serializers.SerializerMethodField()
    amount_due_after_loyalty = serializers.SerializerMethodField()
    etims_document = serializers.SerializerMethodField()

    class Meta:
        model = Sale
        fields = [
            "id",
            "sale_number",
            "business",
            "branch",
            "cashier",
            "cashier_name",
            "salesperson",
            "salesperson_name",
            "commission_rate",
            "commission_amount",
            "customer",
            "customer_name",
            "customer_phone",
            "credit_amount",
            "received_amount",
            "outstanding_amount",
            "has_received_payment",
            "receipt_print_count",
            "refund_total",
            "returned_item_count",
            "outstanding_balance",
            "receipt_status",
            "status",
            "is_held",
            "hold_label",
            "hold_note",
            "subtotal",
            "discount",
            "tax",
            "total",
            "loyalty_points_redeemed",
            "loyalty_redemption_value",
            "amount_due_after_loyalty",
            "etims_document",
            "items",
            "payments",
            "created_at",
            "updated_at",
        ]

    def get_etims_document(self, obj):
        document = obj.etims_documents.order_by("-created_at").first() if hasattr(obj, "etims_documents") else None
        if not document: return None
        return {"id": document.id, "status": document.status, "document_type": document.document_type, "invoice_number": document.invoice_number, "qr_code_url": document.qr_code_url, "error_message": document.error_message}

        read_only_fields = [
            "id",
            "cashier_name",
            "salesperson",
            "salesperson_name",
            "commission_rate",
            "commission_amount",
            "customer",
            "customer_name",
            "customer_phone",
            "credit_amount",
            "received_amount",
            "outstanding_amount",
            "has_received_payment",
            "receipt_print_count",
            "refund_total",
            "returned_item_count",
            "outstanding_balance",
            "receipt_status",
            "status",
            "is_held",
            "hold_label",
            "hold_note",
            "subtotal",
            "discount",
            "tax",
            "total",
            "loyalty_points_redeemed",
            "loyalty_redemption_value",
            "amount_due_after_loyalty",
            "items",
            "payments",
            "created_at",
            "updated_at",
        ]

    def get_credit_amount(self, obj):
        transaction = obj.customer.debt_transactions.filter(
            sale=obj,
            business=obj.business,
            transaction_type="credit_sale",
        ).first() if obj.customer_id else None
        return str(transaction.amount) if transaction else "0.00"

    def get_received_amount(self, obj):
        amount = sum(
            (payment.amount for payment in obj.payments.all()),
            Decimal("0.00"),
        )
        return str(amount.quantize(Decimal("0.01")))

    def get_outstanding_amount(self, obj):
        received = sum(
            (payment.amount for payment in obj.payments.all()),
            Decimal("0.00"),
        )
        payable_total = max(
            Decimal(str(obj.total))
            - Decimal(
                str(
                    obj.loyalty_redemption_value
                    or "0.00"
                )
            ),
            Decimal("0.00"),
        )

        outstanding = max(
            payable_total - received,
            Decimal("0.00"),
        )
        return str(outstanding.quantize(Decimal("0.01")))

    def get_has_received_payment(self, obj):
        return bool(obj.payments.all())

    def get_receipt_print_count(self, obj):
        return obj.receipt_print_logs.count()

    def get_refund_total(self, obj):
        total = sum((sale_return.refund_total for sale_return in obj.returns.all() if sale_return.status == "completed"), Decimal("0.00"))
        return str(total.quantize(Decimal("0.01")))

    def get_returned_item_count(self, obj):
        return sum(sale_return.items.count() for sale_return in obj.returns.all() if sale_return.status == "completed")

    def get_outstanding_balance(self, obj):
        if not obj.customer_id or not obj.customer.debt_transactions.filter(sale=obj, transaction_type="credit_sale").exists(): return "0.00"
        transactions = obj.customer.debt_transactions.filter(business=obj.business)
        credits = transactions.filter(transaction_type="credit_sale").aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        repayments = transactions.filter(transaction_type="repayment").aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        reversals = transactions.filter(transaction_type="credit_reversal").aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        return str(max(credits - repayments - reversals, Decimal("0.00")).quantize(Decimal("0.01")))

    def get_receipt_status(self, obj):
        if obj.status == "cancelled": return "VOIDED"
        if Decimal(self.get_refund_total(obj)) > 0: return "REFUNDED"
        if self.get_returned_item_count(obj) > 0: return "PARTIALLY RETURNED"
        return "COMPLETED"

    def get_amount_due_after_loyalty(self, obj):
        from customers.loyalty_services import (
            get_sale_payable_total,
        )

        return str(
            get_sale_payable_total(obj)
        )

    def get_salesperson_name(self, obj):
        if not obj.salesperson:
            return None
        return obj.salesperson.get_full_name() or obj.salesperson.username


class CreateSaleSerializer(serializers.Serializer):

    business = serializers.IntegerField()
    branch = serializers.IntegerField()
    sale_number = serializers.CharField(max_length=100)
    customer_id = serializers.IntegerField(
        required=False,
        allow_null=True,
    )
    salesperson_id = serializers.IntegerField(
        required=False,
        allow_null=True,
    )

    def validate_sale_number(self, value):
        value = str(value).strip()
        if not value:
            raise serializers.ValidationError("Sale number is required.")
        return value


class CompleteSalePaymentSerializer(serializers.Serializer):

    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
    )

    amount_received = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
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

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    payment_details = serializers.JSONField(required=False, default=dict)
    override_approval_id = serializers.IntegerField(
    required=False,
    allow_null=True,
    min_value=1,
)

    def validate(self, attrs):

        payment_method = attrs["payment_method"]

        amount = attrs.get("amount")
        amount_received = attrs.get("amount_received")

        if payment_method == "cash":

            if amount_received is None:
                raise serializers.ValidationError(
                    {
                        "amount_received":
                            "Cash payment requires amount_received."
                    }
                )

        else:

            if amount is None:
                raise serializers.ValidationError(
                    {
                        "amount":
                            "Non-cash payment requires amount."
                    }
                )

        return attrs

    
class CompleteSaleSerializer(serializers.Serializer):
    etims_requested = serializers.BooleanField(required=False, default=False)
    buyer_kra_pin = serializers.CharField(required=False, allow_blank=True, max_length=20)
    buyer_name = serializers.CharField(required=False, allow_blank=True, max_length=200)
    loyalty_points_to_redeem = serializers.IntegerField(
        required=False,
        default=0,
        min_value=0,
    )

    payments = CompleteSalePaymentSerializer(
        many=True,
        allow_empty=True
    )

    credit_override_id = serializers.IntegerField(
        required=False,
        allow_null=True,
    )

class CancelSaleSerializer(serializers.Serializer):

    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=500,
    )


class HoldSaleItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True)
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class HoldSaleSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(
        required=False,
        allow_null=True,
    )
    label = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    note = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    items = HoldSaleItemSerializer(many=True, allow_empty=False)


class ApplySaleDiscountSerializer(serializers.Serializer):
    discounts = serializers.ListField(child=serializers.DictField(), allow_empty=False)
    approval_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_discounts(self, discounts):
        cleaned = []
        field = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
        for discount in discounts:
            if discount.get("item_id") is None:
                raise serializers.ValidationError("Every discount requires item_id.")
            try:
                item_id = int(discount["item_id"])
            except (TypeError, ValueError):
                raise serializers.ValidationError("Invalid sale item ID.")
            try:
                amount = field.to_internal_value(discount.get("amount"))
            except serializers.ValidationError:
                raise serializers.ValidationError("Invalid discount amount.")
            promotion_id = discount.get("promotion_id")
            try:
                promotion_id = int(promotion_id) if promotion_id is not None else None
            except (TypeError, ValueError):
                raise serializers.ValidationError("Invalid promotion ID.")
            cleaned.append({"item_id": item_id, "amount": amount, "promotion_id": promotion_id})
        return cleaned


class PromotionSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True, allow_null=True)

    class Meta:
        model = Promotion
        fields = ["id", "name", "business", "branch", "branch_name", "product", "product_name", "discount_type", "discount_value", "starts_at", "ends_at", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "business", "branch_name", "product_name", "created_at", "updated_at"]


class SaleDiscountApprovalRequestSerializer(serializers.Serializer):
    discounts = serializers.ListField(child=serializers.DictField(), allow_empty=False)
    reason = serializers.CharField(min_length=3, max_length=255)

    def validate_discounts(self, discounts):
        validator = ApplySaleDiscountSerializer(data={"discounts": discounts})
        validator.is_valid(raise_exception=True)
        return validator.validated_data["discounts"]


class SaleDiscountApprovalSerializer(serializers.ModelSerializer):
    requested_by_name = serializers.CharField(source="requested_by.username", read_only=True)
    approved_by_name = serializers.CharField(
        source="approved_by.username", read_only=True, allow_null=True,
    )
    sale_number = serializers.CharField(source="sale.sale_number", read_only=True)

    class Meta:
        model = SaleDiscountApproval
        fields = [
            "id", "sale", "sale_number", "requested_by", "requested_by_name",
            "requested_percentage", "requested_discount_amount", "reason", "status",
            "approved_by", "approved_by_name", "approved_at", "review_note",
            "used_at", "created_at",
        ]
        read_only_fields = fields


class SaleDiscountApprovalReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    note = serializers.CharField(required=False, allow_blank=True, max_length=255)


class SalePaymentOverrideRequestSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=[
            "manual_mpesa",
            "restricted_payment_method",
            "refund_method_change",
            "manual_bank_reference",
            "other",
        ]
    )
    payment_method = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=30,
    )
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        min_value=Decimal("0.01"),
    )
    reference = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    reason = serializers.CharField(
        min_length=3,
        max_length=500,
    )



class SalePaymentOverrideApprovalSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(
        source="sale.sale_number",
        read_only=True,
    )

    requested_by_name = serializers.CharField(
        source="requested_by.username",
        read_only=True,
    )

    reviewed_by_name = serializers.CharField(
        source="reviewed_by.username",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = SalePaymentOverrideApproval
        fields = [
            "id",
            "sale",
            "sale_number",
            "requested_by",
            "requested_by_name",
            "action",
            "payment_method",
            "amount",
            "reference",
            "reason",
            "status",
            "reviewed_by",
            "reviewed_by_name",
            "review_note",
            "reviewed_at",
            "used_at",
            "expires_at",
            "created_at",
        ]
        read_only_fields = fields

class SalePaymentOverrideReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=["approved", "rejected"]
    )

    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
    )

class SalePriceOverrideApprovalSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    variant_sku = serializers.CharField(source="variant.sku", read_only=True, allow_null=True)
    requested_by_name = serializers.CharField(source="requested_by.username", read_only=True)
    approved_by_name = serializers.CharField(source="approved_by.username", read_only=True, allow_null=True)

    class Meta:
        model = SalePriceOverrideApproval
        fields = [
            "id", "sale", "product", "product_name", "variant", "variant_sku",
            "original_price", "requested_price", "quantity", "reason", "status",
            "requested_by", "requested_by_name", "approved_by", "approved_by_name",
            "approved_at", "review_note", "used_at", "created_at",
        ]
        read_only_fields = fields


class SalePriceOverrideRequestSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    requested_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    reason = serializers.CharField(min_length=3, max_length=255)


class SalePriceOverrideReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    note = serializers.CharField(required=False, allow_blank=True, max_length=255)


class SaleReceiptPrintLogSerializer(serializers.ModelSerializer):
    printed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SaleReceiptPrintLog
        fields = ["id", "sale", "printed_by", "printed_by_name", "print_type", "printed_at"]
        read_only_fields = fields

    def get_printed_by_name(self, obj):
        return obj.printed_by.get_full_name() or obj.printed_by.username


class OfflinePOSItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    expected_unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))


class OfflinePOSSyncSerializer(serializers.Serializer):
    offline_id = serializers.UUIDField()
    sale_number = serializers.CharField(max_length=100)
    business_id = serializers.IntegerField()
    branch_id = serializers.IntegerField()
    cashier_id = serializers.IntegerField()
    shift_id = serializers.IntegerField()
    customer_id = serializers.IntegerField(required=False, allow_null=True)
    salesperson_id = serializers.IntegerField(required=False, allow_null=True)
    items = OfflinePOSItemSerializer(many=True, allow_empty=False)
    expected_total = serializers.DecimalField(max_digits=12, decimal_places=2)
    cash_received = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    loyalty_points_to_redeem = serializers.IntegerField(required=False, default=0, min_value=0)
    expected_loyalty_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False,
        default=Decimal("0.00"), min_value=Decimal("0.00"),
    )
    created_at = serializers.DateTimeField()


class OfflineSaleSyncReviewSerializer(serializers.ModelSerializer):
    cashier_name = serializers.SerializerMethodField()
    branch_name = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = OfflineSaleSyncReview
        fields = ["id", "offline_id", "sale_number", "business", "branch", "branch_name", "cashier", "cashier_name", "payload", "conflict_type", "conflict_message", "status", "reviewed_by", "reviewed_by_name", "reviewed_at", "review_note", "server_sale", "created_at", "updated_at"]
        read_only_fields = fields

    def get_cashier_name(self, obj): return obj.cashier.get_full_name() or obj.cashier.username
    def get_branch_name(self, obj): return obj.branch.name
    def get_reviewed_by_name(self, obj):
        if not obj.reviewed_by:
            return None
        return obj.reviewed_by.get_full_name() or obj.reviewed_by.username


class OfflineSaleSyncReviewActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["retry", "honor_offline_price", "reject"])
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)
