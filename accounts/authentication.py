from datetime import timedelta

from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import UserSession


class SessionJWTAuthentication(JWTAuthentication):
    """Reject access tokens belonging to an administratively revoked session."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if not result:
            return None

        user, token = result
        if not user.business_id:
            return result

        from controlplane.models import TenantAccount

        account = TenantAccount.objects.filter(business_id=user.business_id).first()
        if not account or account.status == "suspended":
            return result

        now = timezone.now()
        expired_at = None
        if account.status == "trial" and account.trial_ends_at and account.trial_ends_at <= now:
            expired_at = account.trial_ends_at
        elif account.status == "active" and account.subscription_ends_at and account.subscription_ends_at <= now:
            expired_at = account.subscription_ends_at
        elif account.status == "past_due" and not account.grace_ends_at:
            account.grace_ends_at = now + timedelta(days=7)
            account.save(update_fields=["grace_ends_at", "updated_at"])

        if expired_at:
            account.status = "past_due"
            account.grace_ends_at = expired_at + timedelta(days=7)
            account.save(update_fields=["status", "grace_ends_at", "updated_at"])

        if (
            account.status == "past_due"
            and account.grace_ends_at
            and account.grace_ends_at <= now
            and request.method not in {"GET", "HEAD", "OPTIONS"}
            and request.path != "/api/v1/billing/stk/"
        ):
            raise PermissionDenied(
                "Your DukaOS trial or hosted-service period has ended. "
                "Renew service to resume sales; your records remain available."
            )

        return result

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        session_id = validated_token.get("sid")
        if session_id:
            session = UserSession.objects.filter(session_id=session_id, user=user).first()
            if not session or session.revoked_at:
                raise AuthenticationFailed("This session has been revoked.", code="session_revoked")
            UserSession.objects.filter(pk=session.pk).update(last_seen_at=timezone.now())
        if user.business_id and not user.business.is_active:
            raise AuthenticationFailed("This business account is suspended.", code="tenant_suspended")
        return user
