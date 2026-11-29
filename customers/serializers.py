from decimal import Decimal

from rest_framework import serializers
from django.utils import timezone
from .models import Customer, CustomerCreditReminder, CustomerDebtTransaction


class CustomerSerializer(serializers.ModelSerializer):
    sales_count = serializers.IntegerField(read_only=True, default=0)
    total_spent = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, default=0)
    outstanding_balance = serializers.SerializerMethodField()
    available_credit = serializers.SerializerMethodField()
    has_overdue_debt = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "email", "town", "notes", "is_active", "allow_credit", "credit_limit", "credit_days", "outstanding_balance", "available_credit", "has_overdue_debt", "sales_count", "total_spent", "created_at", "updated_at"]
        read_only_fields = ["id", "outstanding_balance", "available_credit", "sales_count", "total_spent", "created_at", "updated_at"]

    def get_outstanding_balance(self, obj):
        transactions = obj.debt_transactions.select_related("sale").all()
        credit = sum(
            (item.amount for item in transactions if item.transaction_type == "credit_sale"),
            Decimal("0"),
        )
        repayments = sum(
            (item.amount for item in transactions if item.transaction_type == "repayment"),
            Decimal("0"),
        )
        reversals = sum(
            (item.amount for item in transactions if item.transaction_type == "credit_reversal"),
            Decimal("0"),
        )
        return max(credit - repayments - reversals, Decimal("0"))

    def get_available_credit(self, obj):
        outstanding = self.get_outstanding_balance(obj)
        if not obj.allow_credit or obj.credit_limit <= 0:
            return Decimal("0")
        return max(obj.credit_limit - outstanding, Decimal("0"))

    def get_has_overdue_debt(self, obj):
        transactions = list(obj.debt_transactions.all())
        settled = sum((item.amount for item in transactions if item.transaction_type in {"repayment", "credit_reversal"}), Decimal("0"))
        credit_sales = sorted((item for item in transactions if item.transaction_type == "credit_sale"), key=lambda item: item.created_at)
        for item in credit_sales:
            remaining = max(item.amount - settled, Decimal("0"))
            settled = max(settled - item.amount, Decimal("0"))
            if remaining > 0 and item.due_date and item.due_date < timezone.localdate():
                return True
        return False

    def validate_phone(self, value):
        return value.strip() if value else None

    def validate_name(self, value):
        value = value.strip()
        if not value: raise serializers.ValidationError("Customer name is required.")
        return value


class QuickCustomerSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    town = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)


class DebtRepaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    payment_method = serializers.ChoiceField(choices=["cash", "mpesa", "bank"])
    reference = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class CustomerDebtTransactionSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(source="sale.sale_number", read_only=True, allow_null=True)

    class Meta:
        model = CustomerDebtTransaction
        fields = ["id", "transaction_type", "amount", "payment_method", "reference", "branch", "sale", "sale_number", "due_date", "is_overdue", "days_overdue", "created_at"]
        read_only_fields = ["is_overdue", "days_overdue"]


class CreditReminderSerializer(serializers.ModelSerializer):
    sent_by_name = serializers.CharField(source="sent_by.get_full_name", read_only=True)

    class Meta:
        model = CustomerCreditReminder
        fields = ["id", "channel", "message", "sent_by", "sent_by_name", "created_at"]
        read_only_fields = ["id", "sent_by", "sent_by_name", "created_at"]


class CreateCreditReminderSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=["sms", "whatsapp", "call", "manual"])
    message = serializers.CharField()


class CreditOverrideRequestSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    reason = serializers.CharField(min_length=3)

    def validate_reason(self, value):
        return value.strip()


# === PHASE 9B CRM SERIALIZERS ===

from .models import (
    CustomerActivity,
    CustomerSegment,
    CustomerLoyaltyAccount,
    CustomerLoyaltyTransaction,
    LoyaltyCampaign,
    CustomerQuotation,
    CustomerQuotationItem,
)


class CustomerActivitySerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = CustomerActivity
        fields = [
            "id",
            "customer",
            "branch",
            "activity_type",
            "subject",
            "description",
            "occurred_at",
            "follow_up_at",
            "completed",
            "created_by",
            "created_by_name",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "customer",
            "created_by",
            "created_by_name",
            "created_at",
        ]

    def get_created_by_name(self, obj):
        if not obj.created_by:
            return None
        return (
            obj.created_by.get_full_name()
            or getattr(obj.created_by, "email", "")
            or str(obj.created_by)
        )


class CustomerSegmentSerializer(serializers.ModelSerializer):
    customer_count = serializers.SerializerMethodField()

    class Meta:
        model = CustomerSegment
        fields = [
            "id",
            "name",
            "description",
            "color",
            "is_active",
            "customers",
            "customer_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "customer_count",
            "created_at",
            "updated_at",
        ]

    def get_customer_count(self, obj):
        return obj.customers.count()


class CustomerLoyaltyTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerLoyaltyTransaction
        fields = [
            "id",
            "transaction_type",
            "points",
            "balance_after",
            "branch",
            "sale",
            "reference",
            "notes",
            "created_by",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "balance_after",
            "created_by",
            "created_at",
        ]


class CustomerLoyaltyAccountSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source="customer.name",
        read_only=True,
    )
    transactions = CustomerLoyaltyTransactionSerializer(
        many=True,
        read_only=True,
    )
    expiring_points = serializers.SerializerMethodField()
    next_expiry_at = serializers.SerializerMethodField()

    class Meta:
        model = CustomerLoyaltyAccount
        fields = [
            "id",
            "customer",
            "customer_name",
            "points_balance",
            "lifetime_points_earned",
            "lifetime_points_redeemed",
            "is_active",
            "joined_at",
            "updated_at",
            "transactions",
            "expiring_points",
            "next_expiry_at",
        ]
        read_only_fields = [
            "id",
            "customer",
            "customer_name",
            "points_balance",
            "lifetime_points_earned",
            "lifetime_points_redeemed",
            "joined_at",
            "updated_at",
            "transactions",
            "expiring_points",
            "next_expiry_at",
        ]

    def _expiry_preview(self, obj):
        if not hasattr(self, "_loyalty_expiry_preview"):
            from .loyalty_services import get_loyalty_expiry_preview
            self._loyalty_expiry_preview = get_loyalty_expiry_preview(obj)
        return self._loyalty_expiry_preview

    def get_expiring_points(self, obj):
        return self._expiry_preview(obj)["points"]

    def get_next_expiry_at(self, obj):
        return self._expiry_preview(obj)["expires_at"]


class LoyaltyAdjustmentSerializer(serializers.Serializer):
    points = serializers.IntegerField()
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    def validate_points(self, value):
        if value == 0:
            raise serializers.ValidationError(
                "Points cannot be zero."
            )
        return value


class LoyaltyCampaignSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = LoyaltyCampaign
        fields = ["id", "branch", "branch_name", "name", "points_multiplier", "starts_at", "ends_at", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "branch_name", "created_at", "updated_at"]

    def validate(self, attrs):
        request = self.context["request"]
        branch = attrs.get("branch", getattr(self.instance, "branch", None))
        if branch and branch.business_id != request.user.business_id:
            raise serializers.ValidationError("Campaign branch must belong to your business.")
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and ends <= starts:
            raise serializers.ValidationError("Campaign end must be after its start.")
        return attrs


class CustomerQuotationItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(
        source="product.name",
        read_only=True,
    )

    class Meta:
        model = CustomerQuotationItem
        fields = [
            "id",
            "product",
            "product_name",
            "description",
            "quantity",
            "unit_price",
            "discount_amount",
            "tax_amount",
            "line_total",
        ]
        read_only_fields = [
            "id",
            "product_name",
            "line_total",
        ]


class CustomerQuotationSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source="customer.name",
        read_only=True,
    )
    branch_name = serializers.CharField(
        source="branch.name",
        read_only=True,
    )
    items = CustomerQuotationItemSerializer(
        many=True,
        required=False,
    )

    class Meta:
        model = CustomerQuotation
        fields = [
            "id",
            "quotation_number",
            "customer",
            "customer_name",
            "branch",
            "branch_name",
            "status",
            "quotation_date",
            "valid_until",
            "subtotal",
            "discount_total",
            "tax_total",
            "total",
            "notes",
            "terms",
            "converted_sale",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "quotation_number",
            "subtotal",
            "discount_total",
            "tax_total",
            "total",
            "converted_sale",
            "created_at",
            "updated_at",
        ]
