from rest_framework import serializers
from .models import EtimsCredential, EtimsInvoice

class EtimsCredentialSerializer(serializers.ModelSerializer):
    cmc_key = serializers.CharField(write_only=True, required=False, allow_blank=True)
    credentials_configured = serializers.SerializerMethodField()
    class Meta:
        model = EtimsCredential
        fields = ["kra_pin","branch_id","device_serial","environment","integration_type","enabled","auto_submit","require_customer_pin","cmc_key","credentials_configured","last_tested_at","last_test_successful","updated_at"]
        read_only_fields = ["credentials_configured","last_tested_at","last_test_successful","updated_at"]
    def get_credentials_configured(self, obj): return bool(obj._cmc_key and obj.device_serial)
    def update(self, instance, validated_data):
        key = validated_data.pop("cmc_key", None)
        for field, value in validated_data.items(): setattr(instance, field, value)
        if key: instance.cmc_key = key
        instance.save(); return instance
    def create(self, validated_data):
        key = validated_data.pop("cmc_key", ""); instance = EtimsCredential(**validated_data); instance.cmc_key = key; instance.save(); return instance

class EtimsInvoiceSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(source="sale.sale_number", read_only=True)
    return_number = serializers.CharField(source="sale_return.return_number", read_only=True, allow_null=True)
    class Meta:
        model = EtimsInvoice
        fields = ["id","sale","sale_number","sale_return","return_number","document_type","invoice_number","qr_code_url","kra_receipt_signature","status","error_message","attempts","last_attempt_at","created_at"]
        read_only_fields = fields
