from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class TenantAccount(models.Model):
    STATUS_CHOICES = [("trial", "Trial"), ("active", "Active"), ("past_due", "Past Due"), ("suspended", "Suspended")]
    business = models.OneToOneField("businesses.Business", on_delete=models.CASCADE, related_name="tenant_account")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="trial", db_index=True)
    plan_name = models.CharField(max_length=80, default="Starter")
    trial_started_at = models.DateTimeField(null=True, blank=True)
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    subscription_ends_at = models.DateTimeField(null=True, blank=True)
    grace_ends_at = models.DateTimeField(null=True, blank=True)
    setup_fee_paid_at = models.DateTimeField(null=True, blank=True)
    internal_note = models.TextField(blank=True)
    suspension_reason = models.TextField(blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="tenant_suspensions")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["business__name"]


class TenantPayment(models.Model):
    PURPOSE_CHOICES = [
        ("activation", "Setup and first service month"),
        ("renewal", "Monthly hosted service"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]

    account = models.ForeignKey(TenantAccount, on_delete=models.CASCADE, related_name="payments")
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    phone_number = models.CharField(max_length=20)
    checkout_request_id = models.CharField(max_length=120, unique=True, null=True, blank=True)
    merchant_request_id = models.CharField(max_length=120, blank=True)
    mpesa_receipt = models.CharField(max_length=32, unique=True, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    result_description = models.TextField(blank=True)
    callback_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class PlatformAuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="platform_actions")
    business = models.ForeignKey("businesses.Business", on_delete=models.SET_NULL, null=True, blank=True)
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="platform_audit_events")
    action = models.CharField(max_length=80, db_index=True)
    reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["business", "created_at"], name="platform_tenant_audit_idx")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Platform audit records are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Platform audit records cannot be deleted.")
