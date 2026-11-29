from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import UserSession


class SessionJWTAuthentication(JWTAuthentication):
    """Reject access tokens belonging to an administratively revoked session."""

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
