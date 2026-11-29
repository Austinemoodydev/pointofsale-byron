import uuid

from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import UserAuditLog, UserSession


def issue_user_tokens(user, request=None):
    from rest_framework_simplejwt.tokens import RefreshToken

    session_id = uuid.uuid4().hex
    UserSession.objects.create(
        user=user,
        session_id=session_id,
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:500] if request else ""),
    )
    refresh = RefreshToken.for_user(user)
    refresh["sid"] = session_id
    if user.business_id:
        UserAuditLog.objects.create(
            business_id=user.business_id, target_user=user, actor=user,
            action="login", ip_address=_client_ip(request),
        )
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


def _client_ip(request):
    if not request:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")


class SessionTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        super().validate(attrs)
        return issue_user_tokens(self.user, self.context.get("request"))
