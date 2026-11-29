from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class User(AbstractUser):
    phone = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True
    )

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="users"
    )

    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users"
    )

    ROLE_CHOICES = [
        ("owner", "Owner"),
        ("admin", "Admin"),
        ("manager", "Manager"),
        ("accountant", "Accountant"),
        ("cashier", "Cashier"),
        ("stock_keeper", "Stock Keeper"),
        ("salesperson", "Salesperson"),
    ]

    role = models.CharField(
        max_length=30,
        choices=ROLE_CHOICES,
        default="cashier"
    )

    can_apply_discount = models.BooleanField(default=False)
    max_discount_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    pin = models.CharField(
        max_length=128,
        null=True,
        blank=True
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    terms_version = models.CharField(max_length=20, blank=True)
    privacy_version = models.CharField(max_length=20, blank=True)

    def clean(self):
        super().clean()

        if self.branch and self.business:
            if self.branch.business_id != self.business_id:
                raise ValidationError(
                    {
                        "branch": (
                            "The selected branch does not belong "
                            "to the selected business."
                        )
                    }
                )

        if self.branch and not self.business:
            raise ValidationError(
                {
                    "business": (
                        "A business must be selected when "
                        "assigning a branch."
                    )
                }
            )

        if self.max_discount_percentage < 0 or self.max_discount_percentage > 100:
            raise ValidationError({
                "max_discount_percentage": "Discount percentage must be between 0 and 100."
            })

        if self.role == "stock_keeper":
            self.can_apply_discount = False
            self.max_discount_percentage = Decimal("0.00")

    def __str__(self):
        return self.username

# ============================================================
# PHONE LOGIN OTP
# ============================================================

class PhoneLoginOTP(models.Model):
    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="login_otps",
    )

    code_hash = models.CharField(max_length=128)

    expires_at = models.DateTimeField()

    attempts = models.PositiveSmallIntegerField(default=0)

    is_used = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    used_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    requested_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "is_used", "expires_at"],
                name="accounts_otp_lookup_idx",
            )
        ]

    def __str__(self):
        return f"OTP {self.user_id} - {self.created_at}"


class UserAccessProfile(models.Model):
    """Per-user access overrides layered on top of role defaults."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="access_profile")
    permissions = models.JSONField(default=dict, blank=True)
    updated_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="access_profiles_updated"
    )
    updated_at = models.DateTimeField(auto_now=True)


class UserSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="security_sessions")
    session_id = models.CharField(max_length=64, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="sessions_revoked"
    )

    class Meta:
        ordering = ["-last_seen_at"]


class UserAuditLog(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="user_audit_logs")
    target_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="audit_logs")
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="user_actions")
    action = models.CharField(max_length=60)
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["business", "target_user", "created_at"], name="acct_user_audit_idx")]

# ============================================================
# PHONE LOGIN OTP
