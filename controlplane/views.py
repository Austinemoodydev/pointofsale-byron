from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
import hmac
from decimal import InvalidOperation
from django.conf import settings
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User, UserSession
from businesses.models import Business
from .models import PlatformAuditLog, TenantAccount, TenantPayment
from .permissions import IsPlatformAdministrator
from .payments import initiate_platform_stk, normalize_phone


class CreateTenantSerializer(serializers.Serializer):
    business_name = serializers.CharField(max_length=200)
    owner_first_name = serializers.CharField(max_length=150)
    owner_last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True)
    temporary_password = serializers.CharField(min_length=8, write_only=True)
    town = serializers.CharField(max_length=100, required=False, allow_blank=True)
    plan_name = serializers.CharField(max_length=80, required=False, default="Starter")

    def validate_phone(self, value):
        if User.objects.filter(Q(username=value) | Q(phone=value)).exists():
            raise serializers.ValidationError("An account with this phone number already exists.")
        return value


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None


def audit(request, action, business=None, target_user=None, reason="", metadata=None):
    return PlatformAuditLog.objects.create(actor=request.user, business=business, target_user=target_user, action=action, reason=reason, metadata=metadata or {}, ip_address=client_ip(request), user_agent=request.META.get("HTTP_USER_AGENT", "")[:500])


def billing_data(account):
    pending = account.payments.filter(status="pending").first()
    return {
        "status": account.status,
        "trial_started_at": account.trial_started_at,
        "trial_ends_at": account.trial_ends_at,
        "setup_fee_paid_at": account.setup_fee_paid_at,
        "subscription_ends_at": account.subscription_ends_at,
        "grace_ends_at": account.grace_ends_at,
        "setup_fee": "30000.00",
        "monthly_service_fee": "3000.00",
        "activation_fee_due": not bool(account.setup_fee_paid_at),
        "pending_payment": (
            {
                "id": pending.id,
                "purpose": pending.purpose,
                "amount": str(pending.amount),
                "status": pending.status,
                "created_at": pending.created_at,
            }
            if pending
            else None
        ),
    }


class TenantBillingStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != "owner" or not request.user.business_id:
            return Response({"detail": "Only the business owner can view billing."}, status=403)
        account, _ = TenantAccount.objects.get_or_create(business=request.user.business)
        if (
            account.status == "trial"
            and not account.trial_started_at
            and getattr(getattr(request.user.business, "settings", None), "onboarding_completed", False)
        ):
            from .services import start_tenant_trial

            account = start_tenant_trial(business=request.user.business)
        account.payments.filter(
            status="pending",
            created_at__lt=timezone.now() - timedelta(minutes=5),
        ).update(status="failed", result_description="M-PESA request timed out.")
        return Response(billing_data(account))


class TenantBillingSTKAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != "owner" or not request.user.business_id:
            return Response({"detail": "Only the business owner can make a billing payment."}, status=403)
        account, _ = TenantAccount.objects.get_or_create(business=request.user.business)
        if account.status == "suspended":
            return Response({"detail": "Contact DukaOS support to resolve this account suspension."}, status=403)

        purpose = request.data.get("purpose")
        if purpose == "activation":
            if account.setup_fee_paid_at:
                return Response({"detail": "The setup fee has already been paid."}, status=400)
            amount = Decimal("33000.00")
            description = "DukaOS setup plus first month"
        elif purpose == "renewal":
            if not account.setup_fee_paid_at:
                return Response({"detail": "Pay the activation fee before renewing service."}, status=400)
            amount = Decimal("3000.00")
            description = "DukaOS monthly service"
        else:
            return Response({"detail": "Choose activation or renewal."}, status=400)

        active_branches = request.user.business.branches.filter(is_active=True).count()
        if active_branches > 1:
            return Response({"detail": "The KSh 30,000 license covers one active branch. Contact DukaOS for additional branches."}, status=400)
        account.payments.filter(
            status="pending",
            created_at__lt=timezone.now() - timedelta(minutes=5),
        ).update(status="failed", result_description="M-PESA request timed out.")
        pending = account.payments.filter(status="pending").first()
        if pending:
            return Response({"detail": "A payment request is already pending. Complete it or wait for it to expire."}, status=409)

        phone_number = normalize_phone(request.data.get("phone_number"))
        payment = TenantPayment.objects.create(
            account=account,
            purpose=purpose,
            amount=amount,
            phone_number=phone_number,
        )
        try:
            result = initiate_platform_stk(
                phone_number=phone_number,
                amount=amount,
                reference=f"DUKAOS{request.user.business_id}",
                description=description,
            )
        except serializers.ValidationError as exc:
            payment.status = "failed"
            payment.result_description = str(exc.detail)[:1000]
            payment.save(update_fields=["status", "result_description"])
            raise

        payment.checkout_request_id = result["CheckoutRequestID"]
        payment.merchant_request_id = result.get("MerchantRequestID", "")
        payment.save(update_fields=["checkout_request_id", "merchant_request_id"])
        return Response(
            {
                "id": payment.id,
                "purpose": payment.purpose,
                "amount": str(payment.amount),
                "status": payment.status,
                "customer_message": result.get("CustomerMessage", "Check your phone to complete M-PESA payment."),
            },
            status=status.HTTP_201_CREATED,
        )


class TenantBillingCallbackAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request, token):
        expected = settings.PLATFORM_MPESA_CALLBACK_TOKEN
        if not expected or not hmac.compare_digest(token, expected):
            return Response({"ResultCode": 1, "ResultDesc": "Invalid callback token."}, status=403)

        body = request.data.get("Body")
        callback = body.get("stkCallback", {}) if isinstance(body, dict) else {}
        if not isinstance(callback, dict):
            return Response({"ResultCode": 0, "ResultDesc": "Invalid callback body."})
        checkout_id = callback.get("CheckoutRequestID")
        if not checkout_id:
            return Response({"ResultCode": 0, "ResultDesc": "No checkout request identifier."})
        payment = TenantPayment.objects.select_for_update().filter(
            checkout_request_id=checkout_id,
        ).first()
        if not payment:
            return Response({"ResultCode": 0, "ResultDesc": "Payment not found."})
        if payment.status != "pending":
            return Response({"ResultCode": 0, "ResultDesc": "Callback already processed."})
        merchant_id = callback.get("MerchantRequestID")
        if merchant_id and payment.merchant_request_id and merchant_id != payment.merchant_request_id:
            return Response({"ResultCode": 0, "ResultDesc": "Merchant request did not match."})

        payment.callback_payload = request.data
        if str(callback.get("ResultCode")) != "0":
            payment.status = "failed"
            payment.result_description = str(callback.get("ResultDesc", "M-PESA payment failed."))[:1000]
            payment.save(update_fields=["status", "result_description", "callback_payload"])
            return Response({"ResultCode": 0, "ResultDesc": "Callback recorded."})

        metadata_items = callback.get("CallbackMetadata", {}).get("Item", [])
        metadata = {
            item.get("Name"): item.get("Value")
            for item in metadata_items
            if isinstance(item, dict)
        }
        receipt = str(metadata.get("MpesaReceiptNumber", "")).strip()
        try:
            amount = Decimal(str(metadata.get("Amount", "0")))
        except InvalidOperation:
            amount = Decimal("0")
        if not receipt or amount != payment.amount:
            payment.status = "failed"
            payment.result_description = "M-PESA confirmation amount or receipt did not match."
            payment.save(update_fields=["status", "result_description", "callback_payload"])
            return Response({"ResultCode": 0, "ResultDesc": "Payment requires review."})

        if TenantPayment.objects.filter(mpesa_receipt=receipt).exclude(pk=payment.pk).exists():
            payment.status = "failed"
            payment.result_description = "M-PESA receipt was already used."
            payment.save(update_fields=["status", "result_description", "callback_payload"])
            return Response({"ResultCode": 0, "ResultDesc": "Duplicate receipt rejected."})

        now = timezone.now()
        payment.status = "completed"
        payment.mpesa_receipt = receipt
        payment.completed_at = now
        payment.result_description = "Payment confirmed."
        payment.save(update_fields=["status", "mpesa_receipt", "completed_at", "result_description", "callback_payload"])
        account = TenantAccount.objects.select_for_update().get(pk=payment.account_id)
        if account.status == "suspended":
            return Response({"ResultCode": 0, "ResultDesc": "Payment recorded; account remains suspended."})

        if payment.purpose == "activation":
            account.setup_fee_paid_at = now
            base_time = now
        else:
            base_time = max(account.subscription_ends_at or now, now)
        account.subscription_ends_at = base_time + timedelta(days=30)
        account.grace_ends_at = account.subscription_ends_at + timedelta(days=7)
        account.status = "active"
        account.suspension_reason = ""
        account.save(update_fields=["setup_fee_paid_at", "subscription_ends_at", "grace_ends_at", "status", "suspension_reason", "updated_at"])
        PlatformAuditLog.objects.create(
            business=payment.account.business,
            action="tenant_payment_completed",
            metadata={"payment_id": payment.id, "amount": str(payment.amount), "purpose": payment.purpose, "mpesa_receipt": receipt},
        )
        return Response({"ResultCode": 0, "ResultDesc": "Payment confirmed."})


def tenant_data(business):
    account, _ = TenantAccount.objects.get_or_create(business=business)
    return {"id": business.id, "name": business.name, "trading_name": business.trading_name, "email": business.email, "phone": business.phone, "is_active": business.is_active, "created_at": business.created_at, "branches": getattr(business, "branch_count", business.branches.count()), "users": getattr(business, "user_count", business.users.count()), "active_users": getattr(business, "active_user_count", business.users.filter(is_active=True).count()), "status": account.status, "plan_name": account.plan_name, "trial_ends_at": account.trial_ends_at, "subscription_ends_at": account.subscription_ends_at, "suspension_reason": account.suspension_reason, "internal_note": account.internal_note}


class DashboardAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    def get(self, request):
        statuses = {row["status"]: row["count"] for row in TenantAccount.objects.values("status").annotate(count=Count("id"))}
        return Response({"businesses": Business.objects.count(), "active_businesses": Business.objects.filter(is_active=True).count(), "users": User.objects.filter(business__isnull=False).count(), "active_users": User.objects.filter(business__isnull=False, is_active=True).count(), "active_sessions": UserSession.objects.filter(revoked_at__isnull=True).count(), "subscriptions": statuses, "recent_audit": audit_rows(PlatformAuditLog.objects.select_related("actor", "business", "target_user")[:10])})


class TenantListAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    def get(self, request):
        qs = Business.objects.annotate(branch_count=Count("branches", distinct=True), user_count=Count("users", distinct=True), active_user_count=Count("users", filter=Q(users__is_active=True), distinct=True)).order_by("name")
        search = request.query_params.get("search", "").strip()
        if search: qs = qs.filter(Q(name__icontains=search) | Q(trading_name__icontains=search) | Q(phone__icontains=search) | Q(email__icontains=search))
        return Response([tenant_data(item) for item in qs[:200]])

    @transaction.atomic
    def post(self, request):
        serializer = CreateTenantSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        from accounts.services import onboard_business

        try:
            created = onboard_business(
                business_name=data["business_name"].strip(),
                owner_first_name=data["owner_first_name"].strip(),
                owner_last_name=data.get("owner_last_name", "").strip(),
                phone=data["phone"].strip(),
                password=data["temporary_password"],
                branch_name="Main Shop",
            )
        except ValueError as exc:
            raise serializers.ValidationError({"phone": str(exc)}) from exc
        business = created["business"]
        business.email = data.get("email", "").strip() or None
        business.town = data.get("town", "").strip()
        business.save(update_fields=["email", "town", "updated_at"])
        owner = created["owner"]
        owner.email = business.email or ""
        owner.save(update_fields=["email", "updated_at"])
        account = TenantAccount.objects.create(
            business=business,
            status="trial",
            plan_name=data.get("plan_name", "Starter").strip() or "Starter",
        )
        audit(request, "tenant_created", business=business, target_user=owner,
              metadata={"plan_name": account.plan_name, "trial_days": 14})
        return Response({**tenant_data(business), "owner": user_rows([owner])[0]}, status=status.HTTP_201_CREATED)


class TenantDetailAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    def get(self, request, pk):
        business = Business.objects.filter(pk=pk).first()
        if not business: return Response({"detail": "Tenant not found."}, status=404)
        data = tenant_data(business)
        data["users_detail"] = user_rows(business.users.select_related("branch").order_by("first_name", "username"))
        return Response(data)

    @transaction.atomic
    def patch(self, request, pk):
        business = Business.objects.select_for_update().filter(pk=pk).first()
        if not business: return Response({"detail": "Tenant not found."}, status=404)
        account, _ = TenantAccount.objects.select_for_update().get_or_create(business=business)
        for field in ["plan_name", "trial_ends_at", "subscription_ends_at", "internal_note"]:
            if field in request.data: setattr(account, field, request.data[field] or None if field.endswith("_at") else request.data[field])
        account.save()
        audit(request, "tenant_updated", business=business, metadata={"fields": list(request.data.keys())})
        return Response(tenant_data(business))


class TenantStatusAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    @transaction.atomic
    def post(self, request, pk):
        business = Business.objects.select_for_update().filter(pk=pk).first()
        if not business: return Response({"detail": "Tenant not found."}, status=404)
        action = request.data.get("action")
        reason = str(request.data.get("reason", "")).strip()
        if action not in ["activate", "suspend", "mark_past_due"]: return Response({"detail": "Invalid tenant action."}, status=400)
        if action in ["suspend", "mark_past_due"] and not reason: return Response({"detail": "A reason is required."}, status=400)
        account, _ = TenantAccount.objects.select_for_update().get_or_create(business=business)
        if action == "activate":
            business.is_active = True; account.status = "active"; account.suspension_reason = ""; account.suspended_at = None; account.suspended_by = None
        elif action == "suspend":
            business.is_active = False; account.status = "suspended"; account.suspension_reason = reason; account.suspended_at = timezone.now(); account.suspended_by = request.user
        else:
            account.status = "past_due"; account.suspension_reason = reason
            account.grace_ends_at = timezone.now() + timedelta(days=7)
        business.save(update_fields=["is_active", "updated_at"]); account.save()
        if action == "suspend": UserSession.objects.filter(user__business=business, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=request.user)
        audit(request, f"tenant_{action}", business=business, reason=reason)
        return Response(tenant_data(business))


def user_rows(users):
    return [{"id": u.id, "name": u.get_full_name() or u.username, "username": u.username, "phone": u.phone, "role": u.role, "business_id": u.business_id, "business_name": u.business.name if u.business_id else None, "branch_name": u.branch.name if u.branch_id else None, "is_active": u.is_active, "last_login": u.last_login, "created_at": u.created_at} for u in users]


class PlatformUserListAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    def get(self, request):
        qs = User.objects.filter(business__isnull=False).select_related("business", "branch").order_by("-created_at")
        if request.query_params.get("business_id"): qs = qs.filter(business_id=request.query_params["business_id"])
        search = request.query_params.get("search", "").strip()
        if search: qs = qs.filter(Q(username__icontains=search) | Q(phone__icontains=search) | Q(first_name__icontains=search) | Q(last_name__icontains=search))
        return Response(user_rows(qs[:300]))


class PlatformUserActionAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    @transaction.atomic
    def post(self, request, pk):
        target = User.objects.select_for_update().select_related("business").filter(pk=pk, business__isnull=False).first()
        if not target: return Response({"detail": "User not found."}, status=404)
        action = request.data.get("action"); reason = str(request.data.get("reason", "")).strip()
        if action not in ["activate", "deactivate", "revoke_sessions"]: return Response({"detail": "Invalid user action."}, status=400)
        if action == "deactivate" and not reason: return Response({"detail": "A reason is required."}, status=400)
        if action in ["activate", "deactivate"]:
            target.is_active = action == "activate"; target.save(update_fields=["is_active", "updated_at"])
        revoked = 0
        if action in ["deactivate", "revoke_sessions"]:
            revoked = UserSession.objects.filter(user=target, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoked_by=request.user)
        audit(request, f"user_{action}", business=target.business, target_user=target, reason=reason, metadata={"sessions_revoked": revoked})
        return Response(user_rows([target])[0])


def audit_rows(qs):
    return [{"id": row.id, "action": row.action, "actor": row.actor.get_full_name() or row.actor.username if row.actor else "System", "business_id": row.business_id, "business_name": row.business.name if row.business else None, "target_user": (row.target_user.get_full_name() or row.target_user.username) if row.target_user else None, "reason": row.reason, "metadata": row.metadata, "ip_address": row.ip_address, "created_at": row.created_at} for row in qs]


class PlatformAuditAPIView(APIView):
    permission_classes = [IsPlatformAdministrator]
    def get(self, request):
        qs = PlatformAuditLog.objects.select_related("actor", "business", "target_user")
        if request.query_params.get("business_id"): qs = qs.filter(business_id=request.query_params["business_id"])
        if request.query_params.get("action"): qs = qs.filter(action=request.query_params["action"])
        return Response(audit_rows(qs[:300]))
