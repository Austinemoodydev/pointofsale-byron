from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class TenantAccount(models.Model):
    STATUS_CHOICES = [("trial", "Trial"), ("active", "Active"), ("past_due", "Past Due"), ("suspended", "Suspended")]
    business = models.OneToOneField("businesses.Business", on_delete=models.CASCADE, related_name="tenant_account")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="trial", db_index=True)
    plan_name = models.CharField(max_length=80, default="Starter")
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    subscription_ends_at = models.DateTimeField(null=True, blank=True)
    internal_note = models.TextField(blank=True)
    suspension_reason = models.TextField(blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="tenant_suspensions")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["business__name"]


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
