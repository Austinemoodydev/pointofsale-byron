from django.conf import settings
from django.db import models
from businesses.models import Business
from sales.models import decrypt_secret, encrypt_secret


class EtimsCredential(models.Model):
    business = models.OneToOneField(Business, on_delete=models.CASCADE, related_name="etims_credential")
    kra_pin = models.CharField(max_length=20)
    branch_id = models.CharField(max_length=10, default="00")
    device_serial = models.CharField(max_length=100, blank=True)
    environment = models.CharField(max_length=20, choices=[("sandbox", "Sandbox"), ("production", "Production")], default="sandbox")
    integration_type = models.CharField(max_length=10, choices=[("oscu", "OSCU"), ("vscu", "VSCU")], default="oscu")
    enabled = models.BooleanField(default=False)
    auto_submit = models.BooleanField(default=True)
    require_customer_pin = models.BooleanField(default=False)
    _cmc_key = models.TextField(db_column="cmc_key", blank=True)
    last_tested_at = models.DateTimeField(null=True, blank=True)
    last_test_successful = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def cmc_key(self): return decrypt_secret(self._cmc_key)
    @cmc_key.setter
    def cmc_key(self, value): self._cmc_key = encrypt_secret(value) if value else ""


class EtimsInvoice(models.Model):
    STATUS_CHOICES = [("pending", "Pending"), ("processing", "Processing"), ("failed", "Failed"), ("acknowledged", "Acknowledged"), ("cancelled", "Cancelled")]
    DOCUMENT_CHOICES = [("sale", "Tax invoice"), ("credit_note", "Credit note"), ("cancellation", "Cancellation")]
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="etims_documents")
    sale = models.ForeignKey("sales.Sale", on_delete=models.CASCADE, related_name="etims_documents")
    sale_return = models.ForeignKey("sales.SaleReturn", on_delete=models.CASCADE, null=True, blank=True, related_name="etims_documents")
    document_type = models.CharField(max_length=20, choices=DOCUMENT_CHOICES, default="sale")
    invoice_number = models.CharField(max_length=50, blank=True)
    qr_code_url = models.URLField(blank=True)
    kra_receipt_signature = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    payload_sent = models.JSONField(blank=True, null=True)
    response_received = models.JSONField(blank=True, null=True)
    error_message = models.TextField(blank=True)
    attempts = models.PositiveIntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sale", "sale_return", "document_type"], name="unique_etims_sale_document")]
        ordering = ["-created_at"]
