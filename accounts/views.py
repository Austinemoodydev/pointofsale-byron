from rest_framework import status
from django.db import transaction
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .permissions import get_discount_policy

from .serializers import RegisterSerializer, SalespersonSerializer
from .models import UserAccessProfile, UserAuditLog, UserSession
from .services import onboard_business
from .serializers import LEGAL_VERSION
from businesses.models import Branch
from inventory.models import Warehouse
from products.models import Product
from sales.models import MpesaConfiguration, PaymentMethod


class BusinessOnboardingView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        required = ["business_name", "first_name", "phone", "password"]
        for field in required:
            value = request.data.get(field)
            if not value or (isinstance(value, str) and not value.strip()):
                return Response(
                    {"detail": f"{field} is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if request.data.get("accept_terms") is not True:
            return Response(
                {"accept_terms": ["You must accept the Terms of Service and Privacy Policy."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = onboard_business(
                business_name=request.data["business_name"].strip(),
                owner_first_name=request.data["first_name"].strip(),
                owner_last_name=request.data.get("last_name", "").strip(),
                phone=request.data["phone"].strip(),
                password=request.data["password"],
                branch_name=(
                    request.data.get("branch_name", "Main Branch").strip()
                    or "Main Branch"
                ),
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        owner = result["owner"]
        owner.terms_accepted_at = timezone.now()
        owner.terms_version = LEGAL_VERSION
        owner.privacy_version = LEGAL_VERSION
        owner.save(update_fields=["terms_accepted_at", "terms_version", "privacy_version"])

        return Response(
            {
                "success": True,
                "business": {
                    "id": result["business"].id,
                    "name": result["business"].name,
                },
                "branch": {
                    "id": result["branch"].id,
                    "name": result["branch"].name,
                },
                "owner": {
                    "id": result["owner"].id,
                    "username": result["owner"].username,
                    "role": result["owner"].role,
                },
                "next_step": "login",
            },
            status=status.HTTP_201_CREATED,
        )


class SalespersonListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.business_id or not request.user.branch_id:
            return Response([])
        users = request.user.__class__.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            is_active=True,
        ).order_by("first_name", "last_name", "username")
        return Response(SalespersonSerializer(users, many=True).data)


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        policy = get_discount_policy(user)
        access_profile = UserAccessProfile.objects.filter(user=user).only("permissions").first()

        return Response({
            "id": user.id,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "role": user.role,
            "is_superuser": user.is_superuser,
            "business_id": user.business_id,
            "branch_id": user.branch_id,
            "can_apply_discount": policy["allowed"],
            "discount_unlimited": policy["unlimited"],
            "max_discount_percentage": str(policy["max_percentage"]),
            "permissions": access_profile.permissions if access_profile else {},
            "onboarding_completed": (
                getattr(getattr(user, "business", None), "settings", None).onboarding_completed
                if user.business_id and hasattr(user.business, "settings")
                else True
            ),
        })


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):

        serializer = RegisterSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        user = serializer.save()

        return Response(
            {
                "message": "Account created successfully.",
                "user_id": user.id,
                "phone": user.phone,
                "role": user.role,
                "business_id": user.business_id,
                "branch_id": user.branch_id,
            },
            status=201
        )


class OnboardingReadinessAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.business_id:
            return Response({"detail": "Business not found."}, status=404)
        business_id = request.user.business_id
        return Response({
            "warehouses": Warehouse.objects.filter(business_id=business_id, is_active=True).count(),
            "products": Product.objects.filter(business_id=business_id, is_active=True).count(),
            "staff": request.user.__class__.objects.filter(business_id=business_id, is_active=True).exclude(role="owner").count(),
            "payment_methods": PaymentMethod.objects.filter(business_id=business_id, is_active=True).count(),
            "mpesa_configurations": MpesaConfiguration.objects.filter(business_id=business_id, is_active=True).count(),
        })


class StaffListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    allowed_roles = {"admin", "manager", "accountant", "cashier", "stock_keeper", "salesperson"}

    def get(self, request):
        if request.user.role not in ["owner", "admin", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        users = (
            request.user.__class__.objects
            .filter(business_id=request.user.business_id)
            .exclude(role="owner")
            .order_by("first_name", "last_name")
        )

        return Response(
            SalespersonSerializer(
                users,
                many=True,
            ).data
        )

    def post(self, request):
        if request.user.role not in ["owner", "admin", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )
        required = ["first_name", "phone", "role", "branch"]
        if any(not request.data.get(field) for field in required):
            return Response(
                {"detail": "First name, phone, role and branch are required."},
                status=400,
            )
        role = request.data["role"]
        if role not in self.allowed_roles:
            return Response({"role": ["Select a valid staff role."]}, status=400)
        if role in {"admin", "accountant"} and request.user.role not in {"owner", "admin"}:
            return Response({"role": ["Only an owner or administrator can assign this role."]}, status=403)
        password = str(request.data.get("password") or "").strip()

        if password and len(password) < 8:
            return Response(
                {"password": ["Password must contain at least 8 characters when provided."]},
                status=400,
            )
        branch = Branch.objects.filter(id=request.data["branch"], business_id=request.user.business_id, is_active=True).first()
        if not branch:
            return Response({"branch": ["Select an active branch in your business."]}, status=400)
        phone = _normalise_kenyan_phone(request.data["phone"])

        if not phone:
            return Response(
                {"phone": ["Enter a valid phone number."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        local_phone = (
            "0" + phone[4:]
            if phone.startswith("+254")
            else phone
        )

        if request.user.__class__.objects.filter(
            username__in=[phone, local_phone]
        ).exists() or request.user.__class__.objects.filter(
            phone__in=[phone, local_phone]
        ).exists():
            return Response(
                {"phone": ["An account with this phone number already exists."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = request.user.__class__(
            username=phone,
            phone=phone,
            first_name=request.data["first_name"].strip(),
            last_name=request.data.get("last_name", "").strip(),
            business=request.user.business,
            branch=branch,
            role=role,
            commission_rate=request.data.get("commission_rate") or 0,
        )

        if password:
            user.set_password(password)
        else:
            # OTP-first staff account. No shared/default password is created.
            user.set_unusable_password()

        user.full_clean(exclude=["password"])
        user.save()
        UserAuditLog.objects.create(
            business=request.user.business, target_user=user, actor=request.user,
            action="staff_created", changes={"role": user.role, "branch": user.branch_id},
            ip_address=_client_ip(request),
        )
        return Response(SalespersonSerializer(user).data, status=status.HTTP_201_CREATED)


PERMISSION_CATALOGUE = [
    {"key": "pos.sell", "label": "Process sales", "group": "Sales"},
    {"key": "pos.discount", "label": "Apply discounts", "group": "Sales"},
    {"key": "offers.manage", "label": "Create and manage promotions", "group": "Sales"},
    {"key": "sales.refund", "label": "Approve returns and refunds", "group": "Sales"},
    {"key": "inventory.view", "label": "View inventory", "group": "Inventory"},
    {"key": "inventory.adjust", "label": "Adjust stock", "group": "Inventory"},
    {"key": "accounting.view", "label": "View accounting", "group": "Finance"},
    {"key": "reports.view", "label": "View reports", "group": "Reporting"},
    {"key": "staff.manage", "label": "Manage staff", "group": "Administration"},
    {"key": "settings.manage", "label": "Manage business settings", "group": "Administration"},
]


def _can_manage_staff(actor, target=None):
    if actor.role not in {"owner", "admin", "manager"} or not actor.business_id:
        return False
    if target and (target.business_id != actor.business_id or target.role == "owner"):
        return False
    if target and actor.role == "manager" and target.role in {"admin", "manager", "accountant"}:
        return False
    return True


class PermissionCatalogueAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _can_manage_staff(request.user):
            return Response({"detail": "Permission denied."}, status=403)
        return Response(PERMISSION_CATALOGUE)


class StaffDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def _target(self, request, pk):
        return request.user.__class__.objects.filter(pk=pk, business_id=request.user.business_id).first()

    @transaction.atomic
    def patch(self, request, pk):
        target = self._target(request, pk)
        if not target:
            return Response({"detail": "Staff member not found."}, status=404)
        if not _can_manage_staff(request.user, target):
            return Response({"detail": "Permission denied."}, status=403)

        changes = {}
        for field in ("first_name", "last_name"):
            if field in request.data:
                value = str(request.data[field] or "").strip()
                if field == "first_name" and not value:
                    return Response({field: ["This field may not be blank."]}, status=400)
                changes[field] = {"from": getattr(target, field), "to": value}
                setattr(target, field, value)
        if "role" in request.data:
            role = request.data["role"]
            if role not in StaffListCreateAPIView.allowed_roles:
                return Response({"role": ["Select a valid staff role."]}, status=400)
            if role in {"admin", "accountant"} and request.user.role not in {"owner", "admin"}:
                return Response({"role": ["You cannot assign this role."]}, status=403)
            changes["role"] = {"from": target.role, "to": role}
            target.role = role
        if "branch" in request.data:
            branch = Branch.objects.filter(pk=request.data["branch"], business_id=request.user.business_id, is_active=True).first()
            if not branch:
                return Response({"branch": ["Select an active branch in your business."]}, status=400)
            changes["branch"] = {"from": target.branch_id, "to": branch.id}
            target.branch = branch
        for field in ("can_apply_discount", "max_discount_percentage", "commission_rate", "is_active"):
            if field in request.data:
                changes[field] = {"from": str(getattr(target, field)), "to": str(request.data[field])}
                setattr(target, field, request.data[field])
        target.full_clean(exclude=["password"])
        target.save()

        if "permissions" in request.data:
            permissions = request.data["permissions"]
            valid_keys = {item["key"] for item in PERMISSION_CATALOGUE}
            if not isinstance(permissions, dict) or any(k not in valid_keys or not isinstance(v, bool) for k, v in permissions.items()):
                return Response({"permissions": ["Use boolean values for supported permission keys."]}, status=400)
            profile, _ = UserAccessProfile.objects.get_or_create(user=target)
            changes["permissions"] = {"from": profile.permissions, "to": permissions}
            profile.permissions = permissions
            profile.updated_by = request.user
            profile.save()

        if "is_active" in request.data and not target.is_active:
            UserSession.objects.filter(user=target, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=request.user)
        UserAuditLog.objects.create(
            business=request.user.business, target_user=target, actor=request.user,
            action="staff_updated", changes=changes, ip_address=_client_ip(request),
        )
        return Response(SalespersonSerializer(target).data)


class StaffPasswordResetAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        target = request.user.__class__.objects.filter(pk=pk, business_id=request.user.business_id).first()
        if not target:
            return Response({"detail": "Staff member not found."}, status=404)
        if not _can_manage_staff(request.user, target):
            return Response({"detail": "Permission denied."}, status=403)
        password = str(request.data.get("password") or "")
        if len(password) < 8:
            return Response({"password": ["Password must contain at least 8 characters."]}, status=400)
        target.set_password(password)
        target.save(update_fields=["password"])
        UserSession.objects.filter(user=target, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=request.user)
        UserAuditLog.objects.create(business=request.user.business, target_user=target, actor=request.user, action="password_reset", ip_address=_client_ip(request))
        return Response({"detail": "Password reset and active sessions revoked."})


class StaffSessionsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        target = request.user.__class__.objects.filter(pk=pk, business_id=request.user.business_id).first()
        if not target or not _can_manage_staff(request.user, target):
            return Response({"detail": "Staff member not found or permission denied."}, status=404)
        return Response([{
            "id": s.id, "ip_address": s.ip_address, "user_agent": s.user_agent,
            "created_at": s.created_at, "last_seen_at": s.last_seen_at,
            "revoked_at": s.revoked_at,
        } for s in target.security_sessions.all()[:50]])

    def delete(self, request, pk):
        target = request.user.__class__.objects.filter(pk=pk, business_id=request.user.business_id).first()
        if not target or not _can_manage_staff(request.user, target):
            return Response({"detail": "Staff member not found or permission denied."}, status=404)
        count = UserSession.objects.filter(user=target, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=request.user)
        UserAuditLog.objects.create(business=request.user.business, target_user=target, actor=request.user, action="sessions_revoked", changes={"count": count}, ip_address=_client_ip(request))
        return Response({"detail": f"{count} active session(s) revoked."})


class StaffAuditAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        target = request.user.__class__.objects.filter(pk=pk, business_id=request.user.business_id).first()
        if not target or not _can_manage_staff(request.user, target):
            return Response({"detail": "Staff member not found or permission denied."}, status=404)
        logs = target.audit_logs.select_related("actor")[:100]
        return Response([{
            "id": log.id, "action": log.action, "changes": log.changes,
            "actor": log.actor.get_full_name() or log.actor.username if log.actor else "System",
            "ip_address": log.ip_address, "created_at": log.created_at,
        } for log in logs])

# ============================================================
# PHONE / OTP AUTHENTICATION
# ============================================================

import re
import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from rest_framework_simplejwt.tokens import RefreshToken

from .models import PhoneLoginOTP


def _normalise_kenyan_phone(value):
    value = re.sub(r"\s+", "", str(value or ""))

    if value.startswith("+254"):
        return value

    if value.startswith("254"):
        return "+" + value

    if value.startswith("0") and len(value) == 10:
        return "+254" + value[1:]

    return value


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")

    if forwarded:
        return forwarded.split(",")[0].strip()

    return request.META.get("REMOTE_ADDR")


def _jwt_for_user(user, request=None):
    from .tokens import issue_user_tokens
    return issue_user_tokens(user, request)


def _landing_page(user):
    routes = {
        "cashier": "/pos",
        "stock_keeper": "/inventory",
        "accountant": "/accounting",
        "manager": "/",
        "owner": "/",
        "admin": "/",
        "salesperson": "/pos",
    }

    return routes.get(user.role, "/")


class PhoneOTPRequestAPIView(APIView):
    """
    Starts staff phone login.

    Development mode returns the OTP in the response because no real
    SMS provider is configured in the current DukaOS project.

    Production must connect this point to the configured SMS provider
    and must not expose the OTP in the HTTP response.
    """

    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        phone = _normalise_kenyan_phone(
            request.data.get("phone")
        )

        if not phone:
            return Response(
                {"phone": ["Phone number is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        User = get_user_model()

        user = User.objects.filter(
            phone__in=[
                phone,
                phone.replace("+254", "0", 1)
                if phone.startswith("+254")
                else phone,
            ],
            is_active=True,
        ).select_related(
            "business",
            "branch",
        ).first()

        # Do not expose whether an arbitrary phone exists.
        if not user:
            return Response(
                {
                    "detail": (
                        "If this phone belongs to an active "
                        "DukaOS staff account, a login code "
                        "will be issued."
                    )
                }
            )

        if user.role not in {
            "cashier",
            "stock_keeper",
            "salesperson",
            "manager",
            "accountant",
            "owner",
            "admin",
        }:
            return Response(
                {"detail": "This account cannot use phone login."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not user.business_id:
            return Response(
                {"detail": "This account is not attached to a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Simple abuse protection:
        # one active code every 60 seconds.
        recent = PhoneLoginOTP.objects.filter(
            user=user,
            created_at__gte=timezone.now() - timedelta(seconds=60),
        ).first()

        if recent:
            return Response(
                {
                    "detail": (
                        "A login code was already requested. "
                        "Please wait before requesting another."
                    ),
                    "retry_after": 60,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        PhoneLoginOTP.objects.filter(
            user=user,
            is_used=False,
        ).update(
            is_used=True,
        )

        code = f"{secrets.randbelow(1000000):06d}"

        otp = PhoneLoginOTP.objects.create(
            user=user,
            code_hash=make_password(code),
            expires_at=timezone.now() + timedelta(minutes=5),
            requested_ip=_client_ip(request),
        )

        payload = {
            "success": True,
            "detail": "Login code created.",
            "expires_in": 300,
            "phone": phone,
        }

        from django.conf import settings

        if settings.DEBUG:
            payload["development_otp"] = code
            payload["development_notice"] = (
                "Development only. Connect an SMS provider "
                "before production."
            )

        return Response(payload)


class PhoneOTPVerifyAPIView(APIView):
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        phone = _normalise_kenyan_phone(
            request.data.get("phone")
        )
        code = str(
            request.data.get("code")
            or request.data.get("otp")
            or ""
        ).strip()

        if not phone or not code:
            return Response(
                {
                    "detail": (
                        "Phone number and verification code "
                        "are required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not re.fullmatch(r"\d{6}", code):
            return Response(
                {"code": ["Enter the 6-digit login code."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        User = get_user_model()

        user = User.objects.filter(
            phone__in=[
                phone,
                phone.replace("+254", "0", 1)
                if phone.startswith("+254")
                else phone,
            ],
            is_active=True,
        ).select_related(
            "business",
            "branch",
        ).first()

        if not user:
            return Response(
                {"detail": "Invalid or expired login code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        otp = PhoneLoginOTP.objects.select_for_update().filter(
            user=user,
            is_used=False,
        ).order_by(
            "-created_at"
        ).first()

        if not otp:
            return Response(
                {"detail": "Invalid or expired login code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if otp.expires_at <= timezone.now():
            otp.is_used = True
            otp.save(update_fields=["is_used"])

            return Response(
                {"detail": "Login code has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if otp.attempts >= 5:
            otp.is_used = True
            otp.save(update_fields=["is_used"])

            return Response(
                {
                    "detail": (
                        "Too many incorrect attempts. "
                        "Request a new code."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not check_password(code, otp.code_hash):
            otp.attempts += 1

            if otp.attempts >= 5:
                otp.is_used = True

            otp.save(
                update_fields=[
                    "attempts",
                    "is_used",
                ]
            )

            return Response(
                {"detail": "Invalid or expired login code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        otp.is_used = True
        otp.used_at = timezone.now()

        otp.save(
            update_fields=[
                "is_used",
                "used_at",
            ]
        )

        tokens = _jwt_for_user(user, request)

        return Response(
            {
                **tokens,
                "user": {
                    "id": user.id,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "phone": user.phone,
                    "role": user.role,
                    "business_id": user.business_id,
                    "branch_id": user.branch_id,
                },
                "landing_page": _landing_page(user),
            }
        )


class PhoneLoginLookupAPIView(APIView):
    """
    Lets the login UI determine whether phone login is available
    without exposing sensitive account information.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        phone = _normalise_kenyan_phone(
            request.data.get("phone")
        )

        if not phone:
            return Response(
                {"phone": ["Phone number is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        User = get_user_model()

        exists = User.objects.filter(
            phone__in=[
                phone,
                phone.replace("+254", "0", 1)
                if phone.startswith("+254")
                else phone,
            ],
            is_active=True,
        ).exists()

        return Response(
            {
                "phone_login_available": exists,
            }
        )
