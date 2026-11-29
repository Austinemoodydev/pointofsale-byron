from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers

from .models import Branch, Business, BusinessSettings, CashPOSSettings, ReceiptSettings, TaxSettings


class BusinessSerializer(serializers.ModelSerializer):
    class Meta:
        model = Business
        fields = [
            "name",
            "trading_name",
            "phone",
            "email",
            "address",
            "town",
            "county",
            "country",
            "currency",
            "kra_pin",
            "logo_url",
            "business_type",
        ]


class BusinessSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessSettings
        fields = [
            "timezone",
            "invoice_prefix",
            "receipt_prefix",
            "next_invoice_number",
            "next_receipt_number",
            "onboarding_step",
            "onboarding_completed",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate_onboarding_step(self, value):
        if value < 1 or value > 9:
            raise serializers.ValidationError("Onboarding step must be between 1 and 9.")
        return value

    def validate_timezone(self, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise serializers.ValidationError("Enter a valid IANA timezone.")
        return value

    def validate_invoice_prefix(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("Invoice prefix is required.")
        return value

    def validate_receipt_prefix(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("Receipt prefix is required.")
        return value


class ReceiptSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReceiptSettings
        fields = [
            "show_business_name",
            "receipt_header",
            "receipt_footer",
            "paper_size",
            "show_phone",
            "show_address",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]


class TaxSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxSettings
        fields = [
            "tax_enabled",
            "default_tax_rate",
            "prices_include_tax",
            "tax_name",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate_tax_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Tax name is required.")
        return value


class BranchOnboardingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "name", "phone", "address", "town"]
        read_only_fields = ["id"]


class CashPOSSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CashPOSSettings
        fields = [
            "require_open_shift",
            "allow_multiple_shifts_per_day",
            "allow_negative_stock",
            "cash_out_approval_threshold",
            "require_cash_out_approval",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate_allow_negative_stock(self, value):
        if value:
            raise serializers.ValidationError("Negative stock is not permitted by DukaOS POS.")
        return value
