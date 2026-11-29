from rest_framework import serializers

from .models import Account, AccountingAuditLog, AccountingDocument, AccountingPeriod, BankAccount, BankStatementTransaction, Budget, CostCentre, FinancialYear, FixedAsset, InventoryValuationPolicy, JournalEntry, JournalLine


class AccountSerializer(serializers.ModelSerializer):
    parent_name = serializers.CharField(source="parent.name", read_only=True)

    class Meta:
        model = Account
        fields = [
            "id",
            "code",
            "name",
            "account_type",
            "parent",
            "parent_name",
            "is_active",
            "is_system",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "is_system",
            "created_at",
            "updated_at",
        ]


class JournalLineSerializer(serializers.ModelSerializer):
    account_code = serializers.CharField(source="account.code", read_only=True)
    account_name = serializers.CharField(source="account.name", read_only=True)

    class Meta:
        model = JournalLine
        fields = ["id", "account", "account_code", "account_name", "description", "debit", "credit"]
        read_only_fields = ["id", "account_code", "account_name"]


class JournalEntrySerializer(serializers.ModelSerializer):
    lines = JournalLineSerializer(many=True, read_only=True)
    total_debit = serializers.SerializerMethodField()
    total_credit = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    posted_by_name = serializers.SerializerMethodField()
    reversed_from_number = serializers.CharField(source="reversed_from.entry_number", read_only=True, allow_null=True)
    is_reversed = serializers.SerializerMethodField()

    class Meta:
        model = JournalEntry
        fields = ["id", "entry_number", "entry_date", "source_type", "source_reference", "description", "status", "total_debit", "total_credit", "created_by_name", "posted_by_name", "posted_at", "reversed_from", "reversed_from_number", "reversal_reason", "is_reversed", "created_at", "lines"]
        read_only_fields = ["id", "entry_number", "status", "posted_by", "posted_at", "reversed_from", "reversal_reason"]

    def get_total_debit(self, obj):
        return str(obj.total_debit)

    def get_total_credit(self, obj):
        return str(obj.total_credit)

    def _user_name(self, user):
        if not user:
            return None
        return f"{user.first_name} {user.last_name}".strip() or user.username

    def get_created_by_name(self, obj):
        return self._user_name(obj.created_by)

    def get_posted_by_name(self, obj):
        return self._user_name(obj.posted_by)

    def get_is_reversed(self, obj):
        return hasattr(obj, "reversal_entry")

class FinancialYearSerializer(serializers.ModelSerializer):
    class Meta: model=FinancialYear; fields="__all__"; read_only_fields=["business"]
class AccountingPeriodSerializer(serializers.ModelSerializer):
    class Meta: model=AccountingPeriod; fields="__all__"; read_only_fields=["business","locked_by","locked_at","closed_at"]
class CostCentreSerializer(serializers.ModelSerializer):
    class Meta: model=CostCentre; fields="__all__"; read_only_fields=["business"]
class BankAccountSerializer(serializers.ModelSerializer):
    class Meta: model=BankAccount; fields="__all__"; read_only_fields=["business"]
class BankStatementTransactionSerializer(serializers.ModelSerializer):
    class Meta: model=BankStatementTransaction; fields="__all__"; read_only_fields=["status","matched_journal","imported_at"]
class BudgetSerializer(serializers.ModelSerializer):
    class Meta: model=Budget; fields="__all__"; read_only_fields=["business"]
class FixedAssetSerializer(serializers.ModelSerializer):
    class Meta: model=FixedAsset; fields="__all__"; read_only_fields=["business","accumulated_depreciation"]
class AccountingDocumentSerializer(serializers.ModelSerializer):
    class Meta: model=AccountingDocument; fields="__all__"; read_only_fields=["business","branch","created_by","journal_entry","created_at"]
class InventoryValuationPolicySerializer(serializers.ModelSerializer):
    class Meta: model=InventoryValuationPolicy; fields="__all__"; read_only_fields=["business","updated_at"]
class AccountingAuditLogSerializer(serializers.ModelSerializer):
    actor_name=serializers.CharField(source="actor.username",read_only=True,allow_null=True)
    class Meta: model=AccountingAuditLog; fields="__all__"; read_only_fields=fields
