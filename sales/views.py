from decimal import Decimal, InvalidOperation
import uuid

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.dateparse import parse_date

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from businesses.models import Business, Branch
from products.models import Product, ProductVariant

from .models import (
    CommissionSettlement,
    RefundPayment,
    Sale,
    SaleItem,
    SaleReturn,
    SaleReturnItem,
    SalesExchange,
    ReturnPolicy,
    CashierClosing,
    CashierShift,
    CashDrawerMovement,
    BranchBusinessDay,
    BranchBusinessDayAuditLog,
    MpesaReconciliation,
    MpesaCallbackLog,
    MpesaConfiguration,
    MpesaSTKRequest,
    MpesaConfigurationAuditLog,
)
from .serializers import (
    SaleSerializer,
    AddSaleItemSerializer,
    CheckoutSerializer,
    CommissionSettlementSerializer,
    SalesReturnSerializer,
    SalesReturnCreateSerializer,
    SalesRefundCreateSerializer,
    SalesExchangeCreateSerializer,
    RefundSerializer,
    ReturnPolicySerializer,
    CashierClosingSerializer,
    CashierClosingCreateSerializer,
    CashierShiftSerializer,
    OpenCashierShiftSerializer,
    CashDrawerMovementSerializer,
    CashDrawerMovementCreateSerializer,
    MpesaReconciliationSerializer,
    MpesaConfigurationSerializer,
    MpesaSTKRequestSerializer,
    MpesaConfigurationAuditLogSerializer,
    POSPaymentMethodSerializer,
)


class MpesaBranchListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branches = Branch.objects.filter(
            business_id=request.user.business_id,
            is_active=True,
        ).order_by("name")
        return Response([{"id": branch.id, "name": branch.name} for branch in branches])


class MpesaConfigurationAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        configs = MpesaConfiguration.objects.filter(
            business_id=request.user.business_id,
        ).select_related("branch")

        if request.user.branch_id and request.user.role not in ["owner", "manager"]:
            configs = configs.filter(
                Q(branch_id=request.user.branch_id) | Q(branch__isnull=True)
            )

        return Response(MpesaConfigurationSerializer(configs, many=True).data)

    def post(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = MpesaConfigurationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        branch = serializer.validated_data.get("branch")
        if branch and branch.business_id != request.user.business_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        config = serializer.save(business=request.user.business)
        MpesaConfigurationAuditLog.objects.create(
            configuration=config, business=request.user.business, actor=request.user,
            action="created", changed_fields=["configuration"],
        )
        return Response(
            MpesaConfigurationSerializer(config).data,
            status=status.HTTP_201_CREATED,
        )


class MpesaConfigurationDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        config = MpesaConfiguration.objects.filter(
            id=pk,
            business_id=request.user.business_id,
        ).first()
        if not config:
            return Response(
                {"detail": "Configuration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = MpesaConfigurationSerializer(
            config,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        branch = serializer.validated_data.get("branch", config.branch)
        if branch and branch.business_id != request.user.business_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        secret_fields = [name for name in ("consumer_key", "consumer_secret", "passkey") if request.data.get(name)]
        changed_fields = [name for name in request.data.keys() if name not in {"consumer_key", "consumer_secret", "passkey"}]
        config = serializer.save()
        if secret_fields:
            config.credentials_rotated_at = timezone.now()
            config.connection_verified_at = None
            config.production_activated_at = None
            config.save(update_fields=["credentials_rotated_at", "connection_verified_at", "production_activated_at", "updated_at"])
        MpesaConfigurationAuditLog.objects.create(
            configuration=config, business=request.user.business, actor=request.user,
            action="credentials_rotated" if secret_fields else "updated",
            changed_fields=changed_fields + (["credentials"] if secret_fields else []),
        )
        return Response(serializer.data)


class MpesaConfigurationTestAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        config = MpesaConfiguration.objects.filter(
            id=pk,
            business_id=request.user.business_id,
            is_active=True,
        ).first()
        if not config:
            return Response(
                {"detail": "M-PESA configuration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            result = test_mpesa_connection(config)
            config.connection_verified_at = timezone.now()
            config.save(update_fields=["connection_verified_at", "updated_at"])
            MpesaConfigurationAuditLog.objects.create(
                configuration=config, business=config.business, actor=request.user,
                action="connection_verified", changed_fields=[],
            )
            return Response({
                "success": True,
                "message": "M-PESA connection successful.",
                **result,
            })
        except Exception as exc:
            return Response(
                {"success": False, "message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )


class MpesaConfigurationActivateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if request.user.role != "owner":
            return Response({"detail": "Only the business owner can activate production M-PESA."}, status=status.HTTP_403_FORBIDDEN)
        config = MpesaConfiguration.objects.filter(pk=pk, business=request.user.business).first()
        if not config:
            return Response({"detail": "Configuration not found."}, status=status.HTTP_404_NOT_FOUND)
        if config.environment != "production":
            return Response({"detail": "Only production configurations can be activated."}, status=status.HTTP_400_BAD_REQUEST)
        if not config.connection_verified_at or not config.passkey or not config.shortcode:
            return Response({"detail": "Verify the credentials and provide a shortcode and STK passkey first."}, status=status.HTTP_400_BAD_REQUEST)
        config.production_activated_at = timezone.now()
        config.is_active = True
        config.save(update_fields=["production_activated_at", "is_active", "updated_at"])
        MpesaConfigurationAuditLog.objects.create(
            configuration=config, business=config.business, actor=request.user,
            action="production_activated", changed_fields=["production_activated_at"],
        )
        return Response(MpesaConfigurationSerializer(config).data)


class MpesaConfigurationAuditAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        if request.user.role not in ["owner", "manager"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        config = MpesaConfiguration.objects.filter(pk=pk, business=request.user.business).first()
        if not config:
            return Response({"detail": "Configuration not found."}, status=status.HTTP_404_NOT_FOUND)
        logs = config.audit_logs.select_related("actor").all()[:100]
        return Response(MpesaConfigurationAuditLogSerializer(logs, many=True).data)


class MpesaSandboxSTKTestAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        config = MpesaConfiguration.objects.filter(
            id=pk,
            business_id=request.user.business_id,
        ).first()
        if not config:
            return Response(
                {"detail": "Configuration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        phone = request.data.get("phone_number")
        if not phone:
            return Response(
                {"detail": "Phone number is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = send_mpesa_test_stk(config, phone, amount=1)
            return Response({
                "success": True,
                "message": "Sandbox STK Push initiated.",
                "checkout_request_id": result.get("CheckoutRequestID"),
                "merchant_request_id": result.get("MerchantRequestID"),
                "response_description": result.get("ResponseDescription"),
            })
        except Exception as exc:
            return Response(
                {"success": False, "detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

from .services import (
    create_sale,
    add_sale_item,
    complete_sale,
    refund_sale,
    get_sale_receipt_data,
    complete_sales_return,
    create_sales_refund,
    create_sales_exchange,
    complete_sales_exchange,
    cancel_sales_return,
    validate_return_policy,
    log_return_action,
    calculate_cashier_day_summary,
    close_cashier_shift,
    open_cashier_shift,
    create_cash_drawer_movement,
    create_shift_cash_movement,
    close_branch_business_day,
    reopen_branch_business_day,
    process_stk_callback,
    test_mpesa_connection,
    send_mpesa_test_stk,
    send_mpesa_stk_push,
    send_split_mpesa_stk_push,
    release_mpesa_reservation,
    get_effective_payment_methods,
)


class POSPaymentMethodListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.business_id:
            return Response(
                {"detail": "Your account has no business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        branch = getattr(request, "branch", None) or request.user.branch
        if branch is None:
            return Response(
                {"detail": "Your account has no branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        methods = [
            method
            for method in get_effective_payment_methods(
                business=request.user.business,
                branch=branch,
            )
            if method.is_active
        ]
        methods.sort(key=lambda method: (not method.is_default, method.name.lower()))
        return Response(POSPaymentMethodSerializer(methods, many=True).data)


def _requested_business_date(value):
    if not value:
        return timezone.localdate()
    parsed = parse_date(str(value))
    if not parsed:
        raise serializers.ValidationError({"date": "Use YYYY-MM-DD format."})
    return parsed


class BranchBusinessDayCloseAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        business_date = _requested_business_date(request.data.get("date"))
        day = close_branch_business_day(
            business=request.user.business,
            branch=request.user.branch,
            user=request.user,
            business_date=business_date,
            note=request.data.get("note", ""),
        )
        return Response({
            "id": day.id,
            "business_date": day.business_date,
            "status": day.status,
            "signed_off_at": day.signed_off_at,
            "note": day.note,
        })


class MpesaReconciliationListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = MpesaReconciliation.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
        ).select_related("sale", "payment")
        status_filter = request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        serializer = MpesaReconciliationSerializer(
            queryset.order_by("-created_at")[:200],
            many=True,
        )
        return Response(serializer.data)


class MpesaCallbackAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request, token):
        config = (
            MpesaConfiguration.objects.select_related("business", "branch")
            .filter(callback_token=token, is_active=True)
            .first()
        )
        if not config:
            return Response(
                {"detail": "Invalid callback."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            log = MpesaCallbackLog.objects.create(
                configuration=config,
                business=config.business,
                branch=config.branch,
                payload=request.data,
                processed=False,
            )
            process_stk_callback(config=config, payload=request.data)
            log.processed = True
            log.processing_error = None
            log.save(
                update_fields=["processed", "processing_error"],
            )
        except Exception as exc:
            if "log" in locals():
                log.processing_error = str(exc)
                log.save(update_fields=["processing_error"])

        return Response({"ResultCode": 0, "ResultDesc": "Accepted"})


class MpesaCallbackLogAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        logs = MpesaCallbackLog.objects.filter(business=request.user.business)
        if request.user.role == "manager":
            logs = logs.filter(Q(branch=request.user.branch) | Q(branch__isnull=True))
        return Response([{
            "id": log.id, "configuration": log.configuration_id,
            "processed": log.processed, "processing_error": log.processing_error,
            "created_at": log.created_at, "replayed_at": log.replayed_at,
        } for log in logs.order_by("-created_at")[:100]])


class MpesaCallbackReplayAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if request.user.role not in ["owner", "manager"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        log = MpesaCallbackLog.objects.select_related("configuration").filter(pk=pk, business=request.user.business).first()
        if not log or (request.user.role == "manager" and log.branch_id not in [None, request.user.branch_id]):
            return Response({"detail": "Callback log not found."}, status=status.HTTP_404_NOT_FOUND)
        if not log.configuration_id:
            return Response({"detail": "Legacy callback has no verified configuration and cannot be replayed."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            process_stk_callback(config=log.configuration, payload=log.payload)
            log.processed = True; log.processing_error = None
        except Exception as exc:
            log.processed = False; log.processing_error = str(exc)
        log.replayed_at = timezone.now(); log.replayed_by = request.user
        log.save(update_fields=["processed", "processing_error", "replayed_at", "replayed_by"])
        return Response({"id": log.id, "processed": log.processed, "processing_error": log.processing_error, "replayed_at": log.replayed_at})


class MpesaSTKStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, checkout_request_id):
        stk = MpesaSTKRequest.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            checkout_request_id=checkout_request_id,
        ).first()
        if not stk:
            return Response(
                {"detail": "STK request not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if stk.status == "pending" and stk.expires_at and stk.expires_at <= timezone.now():
            stk.status = "timed_out"
            stk.response_description = "M-PESA request timed out."
            stk.save(update_fields=["status", "response_description", "updated_at"])
            release_mpesa_reservation(stk)
            stk.refresh_from_db()
        return Response(MpesaSTKRequestSerializer(stk).data)


class MpesaSTKInitiateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role not in ["owner", "manager", "cashier"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        sale = Sale.objects.filter(
            id=request.data.get("sale_id"), business=request.user.business,
            branch=request.user.branch, cashier=request.user, status="draft",
        ).first()
        if not sale:
            return Response({"detail": "Draft sale not found."}, status=status.HTTP_404_NOT_FOUND)
        phone = request.data.get("phone_number")
        if not phone:
            return Response({"detail": "Phone number is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            from customers.loyalty_services import prepare_sale_loyalty_redemption, get_sale_payable_total
            prepare_sale_loyalty_redemption(sale=sale, requested_points=request.data.get("loyalty_points_to_redeem", 0))
            sale.refresh_from_db()
            # The server-calculated sale total is authoritative.
            result = send_mpesa_stk_push(sale=sale, phone_number=phone, amount=get_sale_payable_total(sale))
        except Exception as exc:
            from customers.loyalty_services import release_sale_loyalty_reservation
            release_sale_loyalty_reservation(sale)
            detail = exc.message if hasattr(exc, "message") else str(exc)
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            MpesaSTKRequestSerializer(result["stk_request"]).data,
            status=status.HTTP_201_CREATED,
        )


class MpesaSplitSTKInitiateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role not in ["owner", "manager", "cashier"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )
        sale = Sale.objects.filter(
            id=request.data.get("sale_id"),
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            status="draft",
        ).first()
        if not sale:
            return Response(
                {"detail": "Draft sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        phone = request.data.get("phone_number")
        amount = request.data.get("amount")
        if not phone:
            return Response(
                {"detail": "Phone number is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if amount in [None, ""]:
            return Response(
                {"detail": "M-PESA split amount is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            from customers.loyalty_services import prepare_sale_loyalty_redemption
            prepare_sale_loyalty_redemption(sale=sale, requested_points=request.data.get("loyalty_points_to_redeem", 0))
            result = send_split_mpesa_stk_push(
                sale=sale,
                phone_number=phone,
                amount=amount,
            )
        except Exception as exc:
            from customers.loyalty_services import release_sale_loyalty_reservation
            release_sale_loyalty_reservation(sale)
            detail = exc.message if hasattr(exc, "message") else str(exc)
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            MpesaSTKRequestSerializer(result["stk_request"]).data,
            status=status.HTTP_201_CREATED,
        )


class BranchBusinessDayStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business_date = _requested_business_date(request.query_params.get("date"))
        day = BranchBusinessDay.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            business_date=business_date,
        ).first()
        return Response({
            "date": business_date,
            "status": day.status if day else "open",
            "signed_off_at": day.signed_off_at if day else None,
        })


class BranchBusinessDayReopenAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not request.data.get("date"):
            return Response(
                {"detail": "Date is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        business_date = _requested_business_date(request.data.get("date"))
        day = reopen_branch_business_day(
            business=request.user.business,
            branch=request.user.branch,
            user=request.user,
            business_date=business_date,
            reason=request.data.get("reason"),
        )
        return Response({"date": day.business_date, "status": day.status})


class BranchBusinessDayAuditAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        logs = BranchBusinessDayAuditLog.objects.filter(
            business_day__business_id=request.user.business_id,
            business_day__branch_id=request.user.branch_id,
        ).select_related("performed_by", "business_day")
        date_value = request.query_params.get("date")
        if date_value:
            logs = logs.filter(
                business_day__business_date=_requested_business_date(date_value),
            )
        return Response([
            {
                "id": log.id,
                "date": log.business_day.business_date,
                "action": log.action,
                "performed_by": log.performed_by.get_full_name()
                or log.performed_by.username,
                "reason": log.reason,
                "created_at": log.created_at,
            }
            for log in logs.order_by("-created_at")
        ])


class BranchBusinessDayTimelineAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business_date = _requested_business_date(request.query_params.get("date"))
        logs = BranchBusinessDayAuditLog.objects.filter(
            business_day__business_id=request.user.business_id,
            business_day__branch_id=request.user.branch_id,
            business_day__business_date=business_date,
        ).select_related("performed_by", "business_day").order_by("created_at")
        closing_reviews = CashierClosing.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            closing_date=business_date,
            status="closed",
            reviewed_at__isnull=False,
        ).select_related("cashier", "reviewed_by")

        timeline = []
        for log in logs:
            timeline.append({
                "type": "business_day",
                "action": log.action,
                "performed_by": log.performed_by.get_full_name()
                or log.performed_by.username,
                "note": log.reason,
                "created_at": log.created_at,
            })
        for closing in closing_reviews:
            reviewer = "System"
            if closing.reviewed_by:
                reviewer = closing.reviewed_by.get_full_name() or closing.reviewed_by.username
            timeline.append({
                "type": "cashier_closing",
                "action": f"closing_{closing.approval_status}",
                "performed_by": reviewer,
                "note": closing.review_note,
                "created_at": closing.reviewed_at,
                "cashier": closing.cashier.get_full_name() or closing.cashier.username,
            })
        timeline.sort(key=lambda item: item["created_at"])
        return Response({"date": business_date, "timeline": timeline})


class CashDrawerMovementAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        movements = CashDrawerMovement.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            cashier=request.user,
            shift__shift_date=timezone.localdate(),
        ).select_related("created_by").order_by("-created_at")
        return Response(CashDrawerMovementSerializer(movements, many=True).data)

    def post(self, request):
        serializer = CashDrawerMovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movement = create_cash_drawer_movement(
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            user=request.user,
            **serializer.validated_data,
        )
        return Response(
            CashDrawerMovementSerializer(movement).data,
            status=status.HTTP_201_CREATED,
        )


class CashDrawerMovementReviewAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, movement_id):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Manager authorization required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        movement = CashDrawerMovement.objects.select_for_update().filter(
            id=movement_id,
            business_id=request.user.business_id,
            approval_status="pending",
        ).first()
        if not movement:
            return Response(
                {"detail": "Pending movement not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and movement.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        decision = request.data.get("decision")
        if decision not in ["approved", "rejected"]:
            return Response(
                {"detail": "Invalid decision."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        movement.approval_status = decision
        movement.approved_by = request.user
        movement.approved_at = timezone.now()
        movement.save(update_fields=[
            "approval_status",
            "approved_by",
            "approved_at",
        ])
        return Response(CashDrawerMovementSerializer(movement).data)


class OpenCashierShiftAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = OpenCashierShiftSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shift = open_cashier_shift(
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            opening_float=serializer.validated_data["opening_float"],
            opened_by=request.user,
            note=serializer.validated_data.get("note", ""),
        )
        return Response(
            CashierShiftSerializer(shift).data,
            status=status.HTTP_201_CREATED,
        )


class CurrentCashierShiftAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        shift = CashierShift.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            cashier=request.user,
            shift_date=timezone.localdate(),
        ).first()
        if not shift:
            return Response({"shift": None, "is_open": False})
        return Response({
            "shift": CashierShiftSerializer(shift).data,
            "is_open": shift.status == "open",
        })


class CashierDaySummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        closing_date = request.query_params.get("date") or timezone.localdate()
        summary = calculate_cashier_day_summary(
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            closing_date=closing_date,
        )
        return Response(summary)


class CloseCashierShiftAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CashierClosingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        closing = close_cashier_shift(
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            counted_cash=serializer.validated_data["counted_cash"],
            note=serializer.validated_data.get("note", ""),
        )
        return Response(
            CashierClosingSerializer(closing).data,
            status=status.HTTP_201_CREATED,
        )


class RegisterOpenAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not request.user.branch_id:
            return Response({"detail": "No branch is assigned."}, status=400)
        serializer = OpenCashierShiftSerializer(data={
            "opening_float": request.data.get("opening_float", "0"),
            "note": request.data.get("opening_note", request.data.get("note", "")),
        })
        serializer.is_valid(raise_exception=True)
        shift = open_cashier_shift(
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            opened_by=request.user,
            opening_float=serializer.validated_data["opening_float"],
            note=serializer.validated_data.get("note", ""),
        )
        return Response(CashierShiftSerializer(shift).data, status=201)


class RegisterCurrentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        shift = CashierShift.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            cashier=request.user,
            status="open",
        ).select_related("branch", "cashier", "closed_by").prefetch_related(
            "drawer_movements__created_by",
        ).first()
        return Response({
            "open": bool(shift),
            "shift": CashierShiftSerializer(shift).data if shift else None,
        })


class RegisterMovementAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, shift_id):
        shift = CashierShift.objects.filter(
            pk=shift_id,
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            cashier=request.user,
        ).first()
        if not shift:
            return Response({"detail": "Cash register shift not found."}, status=404)
        serializer = CashDrawerMovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data["movement_type"] == "petty_cash":
            raise serializers.ValidationError({"movement_type": "Use cash_out for register movements."})
        movement = create_shift_cash_movement(
            shift=shift,
            created_by=request.user,
            **serializer.validated_data,
        )
        return Response(CashDrawerMovementSerializer(movement).data, status=201)


class RegisterCloseAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, shift_id):
        shift = CashierShift.objects.filter(
            pk=shift_id,
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            cashier=request.user,
            status="open",
        ).first()
        if not shift:
            return Response({"detail": "Open cash register shift not found."}, status=404)
        serializer = CashierClosingCreateSerializer(data={
            "counted_cash": request.data.get("counted_cash"),
            "note": request.data.get("closing_note", request.data.get("note", "")),
        })
        serializer.is_valid(raise_exception=True)
        close_cashier_shift(
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            counted_cash=serializer.validated_data["counted_cash"],
            note=serializer.validated_data.get("note", ""),
            closed_by=request.user,
        )
        shift.refresh_from_db()
        return Response(CashierShiftSerializer(shift).data)


class RegisterHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        shifts = CashierShift.objects.filter(
            business_id=request.user.business_id,
            cashier=request.user,
        ).select_related("branch", "cashier", "closed_by").prefetch_related(
            "drawer_movements__created_by",
        ).order_by("-opened_at")[:100]
        return Response(CashierShiftSerializer(shifts, many=True).data)


class CashierClosingDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Manager authorization required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        closings = CashierClosing.objects.filter(
            business_id=request.user.business_id,
        )
        if request.user.branch_id:
            closings = closings.filter(branch_id=request.user.branch_id)

        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if date_from:
            closings = closings.filter(closing_date__gte=date_from)
        if date_to:
            closings = closings.filter(closing_date__lte=date_to)

        closings = closings.select_related(
            "cashier",
            "branch",
        ).prefetch_related(
            "cashier__cash_drawer_movements",
        ).order_by("-closing_date", "-closed_at")
        totals = closings.aggregate(
            total_sales=Sum("total_sales"),
            cash_sales=Sum("cash_sales"),
            cash_refunds=Sum("cash_refunds"),
            mpesa_sales=Sum("mpesa_sales"),
            bank_sales=Sum("bank_sales"),
            cash_difference=Sum("cash_difference"),
        )
        return Response({
            "summary": {
                "closing_count": closings.count(),
                "total_sales": totals["total_sales"] or Decimal("0.00"),
                "cash_sales": totals["cash_sales"] or Decimal("0.00"),
                "cash_refunds": totals["cash_refunds"] or Decimal("0.00"),
                "mpesa_sales": totals["mpesa_sales"] or Decimal("0.00"),
                "bank_sales": totals["bank_sales"] or Decimal("0.00"),
                "cash_difference": totals["cash_difference"] or Decimal("0.00"),
            },
            "closings": CashierClosingSerializer(closings, many=True).data,
        })


class CashierClosingReviewAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, closing_id):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Manager authorization required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        closing = CashierClosing.objects.select_for_update().filter(
            id=closing_id,
            business_id=request.user.business_id,
            status="closed",
        ).first()
        if not closing:
            return Response(
                {"detail": "Closing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and closing.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if closing.approval_status != "pending":
            return Response(
                {"detail": "Closing already reviewed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        decision = request.data.get("decision")
        note = str(request.data.get("note", "")).strip()
        if decision not in ["approved", "rejected"]:
            return Response(
                {"detail": "Invalid decision."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if decision == "rejected" and not note:
            return Response(
                {"detail": "Review note is required when rejecting."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        closing.approval_status = decision
        closing.reviewed_by = request.user
        closing.reviewed_at = timezone.now()
        closing.review_note = note
        closing.save(update_fields=[
            "approval_status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        ])
        return Response(CashierClosingSerializer(closing).data)


class BranchDailyClosingAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Manager authorization required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        closing_date = request.query_params.get("date") or timezone.localdate()
        closings = CashierClosing.objects.filter(
            business_id=request.user.business_id,
            closing_date=closing_date,
            status="closed",
        )
        if request.user.branch_id:
            closings = closings.filter(branch_id=request.user.branch_id)

        totals = closings.aggregate(
            total_sales=Sum("total_sales"),
            cash_sales=Sum("cash_sales"),
            cash_refunds=Sum("cash_refunds"),
            mpesa_sales=Sum("mpesa_sales"),
            bank_sales=Sum("bank_sales"),
            expected_cash=Sum("expected_cash"),
            counted_cash=Sum("counted_cash"),
            cash_difference=Sum("cash_difference"),
        )
        movements = CashDrawerMovement.objects.filter(
            business_id=request.user.business_id,
            shift__shift_date=closing_date,
        ).exclude(approval_status__in=["pending", "rejected"])
        if request.user.branch_id:
            movements = movements.filter(branch_id=request.user.branch_id)

        def movement_total(kind):
            return (
                movements.filter(movement_type=kind).aggregate(total=Sum("amount"))["total"]
                or Decimal("0.00")
            )

        return Response({
            "date": closing_date,
            "summary": {
                "cashier_count": closings.count(),
                "approved_closings": closings.filter(approval_status="approved").count(),
                "pending_closings": closings.filter(approval_status="pending").count(),
                "rejected_closings": closings.filter(approval_status="rejected").count(),
                "total_sales": totals["total_sales"] or Decimal("0.00"),
                "cash_sales": totals["cash_sales"] or Decimal("0.00"),
                "cash_refunds": totals["cash_refunds"] or Decimal("0.00"),
                "mpesa_sales": totals["mpesa_sales"] or Decimal("0.00"),
                "bank_sales": totals["bank_sales"] or Decimal("0.00"),
                "cash_in": movement_total("cash_in"),
                "cash_out": movement_total("cash_out"),
                "petty_cash": movement_total("petty_cash"),
                "expected_cash": totals["expected_cash"] or Decimal("0.00"),
                "counted_cash": totals["counted_cash"] or Decimal("0.00"),
                "cash_difference": totals["cash_difference"] or Decimal("0.00"),
            },
            "closings": CashierClosingSerializer(
                closings.select_related("cashier", "branch").order_by("cashier__username"),
                many=True,
            ).data,
        })


class ReturnPolicyAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        policy, _ = ReturnPolicy.objects.get_or_create(
            business_id=request.user.business_id,
        )
        return Response(ReturnPolicySerializer(policy).data)

    def patch(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Only owner or manager can update return policy."},
                status=status.HTTP_403_FORBIDDEN,
            )

        policy, _ = ReturnPolicy.objects.get_or_create(
            business_id=request.user.business_id,
        )
        serializer = ReturnPolicySerializer(
            policy,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ReturnsDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        returns = SaleReturn.objects.filter(
            business_id=request.user.business_id,
        )
        refunds = RefundPayment.objects.filter(
            sale_return__business_id=request.user.business_id,
        )

        if request.user.branch_id:
            returns = returns.filter(branch_id=request.user.branch_id)
            refunds = refunds.filter(sale_return__branch_id=request.user.branch_id)

        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if date_from:
            returns = returns.filter(created_at__date__gte=date_from)
            refunds = refunds.filter(created_at__date__gte=date_from)
        if date_to:
            returns = returns.filter(created_at__date__lte=date_to)
            refunds = refunds.filter(created_at__date__lte=date_to)

        completed_returns = returns.filter(status="completed")
        total_return_value = SaleReturnItem.objects.filter(
            sale_return__in=completed_returns,
        ).aggregate(total=Sum("refund_amount"))["total"] or Decimal("0.00")
        total_refunded = refunds.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        return Response({
            "total_returns": returns.count(),
            "completed_returns": completed_returns.count(),
            "pending_returns": returns.filter(status="pending").count(),
            "cancelled_returns": returns.filter(status="cancelled").count(),
            "total_return_value": total_return_value,
            "total_refunded": total_refunded,
            "cash_refunds": refunds.filter(payment_method="cash").aggregate(total=Sum("amount"))["total"] or Decimal("0.00"),
            "mpesa_refunds": refunds.filter(payment_method="mpesa").aggregate(total=Sum("amount"))["total"] or Decimal("0.00"),
            "exchange_count": SalesExchange.objects.filter(
                sales_return__in=returns,
                status="completed",
            ).count(),
        })


class SalesReturnApproveAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, return_id):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Manager authorization required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        sales_return = SaleReturn.objects.select_for_update().filter(
            id=return_id,
            business_id=request.user.business_id,
            status="pending",
        ).first()
        if not sales_return:
            return Response(
                {"detail": "Pending return not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if sales_return.approval_status != "pending":
            return Response(
                {"detail": "Return has already been reviewed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sales_return.approval_status = "approved"
        sales_return.approved_by = request.user
        sales_return.approved_at = timezone.now()
        sales_return.approval_note = request.data.get("note") or ""
        sales_return.save(update_fields=[
            "approval_status", "approved_by", "approved_at", "approval_note",
        ])
        log_return_action(
            sales_return=sales_return,
            action="approved",
            user=request.user,
            note=sales_return.approval_note or None,
        )
        return Response(SalesReturnSerializer(sales_return).data)


class SalesReturnRejectAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, return_id):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Manager authorization required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        sales_return = SaleReturn.objects.select_for_update().filter(
            id=return_id,
            business_id=request.user.business_id,
            status="pending",
        ).first()
        if not sales_return:
            return Response(
                {"detail": "Pending return not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            return Response(
                {"detail": "Rejection reason is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if sales_return.approval_status != "pending":
            return Response(
                {"detail": "Return has already been reviewed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sales_return.approval_status = "rejected"
        sales_return.rejected_by = request.user
        sales_return.rejected_at = timezone.now()
        sales_return.approval_note = reason
        sales_return.save(update_fields=[
            "approval_status", "rejected_by", "rejected_at", "approval_note",
        ])
        log_return_action(
            sales_return=sales_return,
            action="rejected",
            user=request.user,
            note=reason,
        )
        return Response(SalesReturnSerializer(sales_return).data)


class ReturnsAnalyticsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        returns = SaleReturn.objects.filter(
            business_id=request.user.business_id,
            status="completed",
        )
        if request.user.branch_id:
            returns = returns.filter(branch_id=request.user.branch_id)

        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if date_from:
            returns = returns.filter(created_at__date__gte=date_from)
        if date_to:
            returns = returns.filter(created_at__date__lte=date_to)

        reasons = returns.values("reason").annotate(
            count=Count("id"),
        ).order_by("-count")[:10]
        products = SaleReturnItem.objects.filter(
            sale_return__in=returns,
        ).values(
            "sale_item__product_id",
            "sale_item__product__name",
        ).annotate(
            returned_quantity=Sum("quantity"),
            returned_value=Sum("refund_amount"),
        ).order_by("-returned_quantity")[:10]

        return Response({
            "top_reasons": list(reasons),
            "top_products": list(products),
        })


class SalesReturnCancelAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, return_id):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        sales_return = SaleReturn.objects.filter(
            id=return_id,
            business_id=request.user.business_id,
        ).first()
        if not sales_return:
            return Response(
                {"detail": "Return not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            return Response(
                {"detail": "Cancellation reason is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sales_return = cancel_sales_return(
            sales_return=sales_return,
            user=request.user,
            reason=reason,
        )
        return Response(SalesReturnSerializer(sales_return).data)


class SalesExchangeCompleteAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, exchange_id):
        exchange = SalesExchange.objects.select_related(
            "sales_return",
            "sales_return__sale",
            "replacement_product",
            "replacement_variant",
        ).filter(
            id=exchange_id,
            sales_return__business_id=request.user.business_id,
        ).first()
        if not exchange:
            return Response(
                {"detail": "Exchange not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and exchange.sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        exchange = complete_sales_exchange(
            exchange=exchange,
            user=request.user,
            payment_method=request.data.get("payment_method"),
            reference=request.data.get("reference"),
        )
        return Response({
            "id": exchange.id,
            "status": exchange.status,
            "replacement_total": exchange.replacement_total,
            "price_difference": exchange.price_difference,
            "completed_at": exchange.completed_at,
        })


class SalesExchangeCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, return_id):
        sales_return = SaleReturn.objects.filter(
            id=return_id,
            business_id=request.user.business_id,
        ).first()
        if not sales_return:
            return Response(
                {"detail": "Return not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = SalesExchangeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = Product.objects.filter(
            id=serializer.validated_data["product_id"],
            business_id=request.user.business_id,
        ).first()
        if not product:
            return Response(
                {"detail": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        variant = None
        variant_id = serializer.validated_data.get("variant_id")
        if variant_id is not None:
            variant = ProductVariant.objects.filter(
                id=variant_id,
                product=product,
                business_id=request.user.business_id,
            ).first()
            if not variant:
                return Response(
                    {"detail": "Variant not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        exchange = create_sales_exchange(
            sales_return=sales_return,
            product=product,
            variant=variant,
            quantity=serializer.validated_data["quantity"],
            unit_price=serializer.validated_data["unit_price"],
            user=request.user,
        )
        return Response(
            {
                "id": exchange.id,
                "replacement_product": exchange.replacement_product_id,
                "replacement_variant": exchange.replacement_variant_id,
                "quantity": exchange.quantity,
                "replacement_total": exchange.replacement_total,
                "price_difference": exchange.price_difference,
                "status": exchange.status,
            },
            status=status.HTTP_201_CREATED,
        )


class SalesRefundCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, return_id):
        sales_return = SaleReturn.objects.filter(
            id=return_id,
            business_id=request.user.business_id,
        ).first()
        if not sales_return:
            return Response(
                {"detail": "Return not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if request.user.branch_id and sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = SalesRefundCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refund = create_sales_refund(
            sales_return=sales_return,
            amount=serializer.validated_data["amount"],
            payment_method=serializer.validated_data["payment_method"],
            reference=serializer.validated_data.get("reference"),
            user=request.user,
        )
        return Response(
            {
                "id": refund.id,
                "amount": refund.amount,
                "payment_method": refund.payment_method,
                "reference": refund.reference,
                "created_at": refund.created_at,
            },
            status=status.HTTP_201_CREATED,
        )


class SalesReturnCompleteAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, return_id):
        sales_return = SaleReturn.objects.filter(
            id=return_id,
            business_id=request.user.business_id,
        ).first()
        if not sales_return:
            return Response(
                {"detail": "Return not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if request.user.branch_id and sales_return.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Return belongs to another branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        sales_return = complete_sales_return(
            sales_return=sales_return,
            user=request.user,
        )
        return Response(SalesReturnSerializer(sales_return).data)


class SalesReturnCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = SalesReturnCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        sale = Sale.objects.filter(
            id=data["sale_id"],
            business_id=request.user.business_id,
            status="completed",
        ).first()
        if not sale:
            return Response(
                {"detail": "Completed sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if request.user.branch_id and sale.branch_id != request.user.branch_id:
            return Response(
                {"detail": "Sale belongs to another branch."},
                status=status.HTTP_403_FORBIDDEN,
            )

        policy = validate_return_policy(
            sale=sale,
            requested_items=data["items"],
            user=request.user,
        )
        approval_status = "pending"
        if not policy.manager_approval_required or request.user.role == "owner":
            approval_status = "approved"

        sales_return = SaleReturn.objects.create(
            business=sale.business,
            branch=sale.branch,
            sale=sale,
            return_number=(
                f"RET-{timezone.now():%Y%m%d}-"
                f"{uuid.uuid4().hex[:8].upper()}"
            ),
            reason=data["reason"],
            returned_by=request.user,
            approval_status=approval_status,
            approved_by=request.user if approval_status == "approved" else None,
            approved_at=timezone.now() if approval_status == "approved" else None,
        )
        log_return_action(
            sales_return=sales_return,
            action="created",
            user=request.user,
            note=data["reason"],
        )
        if approval_status == "approved":
            log_return_action(
                sales_return=sales_return,
                action="approved",
                user=request.user,
                note="Automatically approved by return policy.",
            )

        for item_data in data["items"]:
            sale_item = SaleItem.objects.select_for_update().filter(
                id=item_data["sale_item_id"],
                sale=sale,
            ).first()
            if not sale_item:
                raise serializers.ValidationError("Invalid sale item.")

            already_returned = SaleReturnItem.objects.filter(
                sale_item=sale_item,
                sale_return__status__in=["pending", "completed"],
            ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
            returnable_quantity = sale_item.quantity - already_returned
            requested_quantity = item_data["quantity"]

            if requested_quantity > returnable_quantity:
                raise serializers.ValidationError({
                    "detail": f"Only {returnable_quantity} units can still be returned.",
                })

            if sale_item.quantity <= 0:
                raise serializers.ValidationError("Original sale item quantity is invalid.")
            total = ((sale_item.line_total / sale_item.quantity) * requested_quantity).quantize(Decimal("0.01"))
            SaleReturnItem.objects.create(
                sale_return=sales_return,
                sale_item=sale_item,
                quantity=requested_quantity,
                refund_amount=total,
            )

        return Response(
            SalesReturnSerializer(sales_return).data,
            status=status.HTTP_201_CREATED,
        )


class SalesReturnListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = SaleReturn.objects.filter(
            business_id=request.user.business_id,
        )

        if request.user.branch_id:
            queryset = queryset.filter(branch_id=request.user.branch_id)

        queryset = queryset.select_related(
            "sale",
            "returned_by",
        ).prefetch_related(
            "items__sale_item__product",
            "payments__processed_by",
            "audit_logs__performed_by",
        )

        return Response(
            SalesReturnSerializer(
                queryset.order_by("-created_at"),
                many=True,
            ).data,
        )


class CommissionSettlementAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = CommissionSettlement.objects.filter(
            business_id=request.user.business_id,
        ).select_related("salesperson")
        if request.user.branch_id:
            queryset = queryset.filter(branch_id=request.user.branch_id)
        return Response(CommissionSettlementSerializer(queryset, many=True).data)

    def post(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not request.user.business_id or not request.user.branch_id:
            return Response(
                {"detail": "A business and branch are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        salesperson = User.objects.filter(
            id=request.data.get("salesperson_id"),
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            is_active=True,
        ).first()
        if not salesperson:
            return Response(
                {"detail": "Salesperson not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            amount = Decimal(str(request.data.get("amount", "0")))
        except (InvalidOperation, TypeError, ValueError):
            amount = Decimal("0")
        if amount <= 0:
            return Response(
                {"detail": "Enter a valid amount."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payment_method = request.data.get("payment_method")
        if payment_method not in ["cash", "mpesa", "bank"]:
            return Response(
                {"detail": "Select a valid payment method."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        total_commission = Sale.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            salesperson=salesperson,
            status="completed",
        ).aggregate(total=Sum("commission_amount"))["total"] or Decimal("0")
        total_paid = CommissionSettlement.objects.filter(
            business_id=request.user.business_id,
            branch_id=request.user.branch_id,
            salesperson=salesperson,
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

        unpaid = max(
            total_commission - total_paid,
            Decimal("0.00"),
        )

        if amount > unpaid:
            return Response(
                {"detail": "Settlement exceeds unpaid commission."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        settlement = CommissionSettlement.objects.create(
            salesperson=salesperson,
            business=request.user.business,
            branch=request.user.branch,
            amount=amount,
            payment_method=payment_method,
            reference=request.data.get("reference") or None,
            note=request.data.get("note") or None,
            paid_by=request.user,
        )
        return Response(
            CommissionSettlementSerializer(settlement).data,
            status=status.HTTP_201_CREATED,
        )


class SalespersonPerformanceAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        queryset = Sale.objects.filter(
            business_id=request.user.business_id,
            status="completed",
            salesperson__isnull=False,
        )

        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")

        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)

        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)

        if request.user.branch_id:
            queryset = queryset.filter(
                branch_id=request.user.branch_id,
            )

        rows = (
            queryset
            .values(
                "salesperson_id",
                "salesperson__first_name",
                "salesperson__last_name",
                "salesperson__username",
            )
            .annotate(
                sales_count=Count("id"),
                total_sales=Coalesce(
                    Sum("total"),
                    Decimal("0"),
                ),
                total_commission=Coalesce(
                    Sum("commission_amount"),
                    Decimal("0"),
                ),
            )
            .order_by("-total_sales")
        )

        return Response(rows)


class SaleCreateAPIView(APIView):

    def post(self, request):

        business_id = request.data.get("business_id")
        branch_id = request.data.get("branch_id")
        cashier_id = request.data.get("cashier_id")
        sale_number = request.data.get("sale_number")

        if not all([
            business_id,
            branch_id,
            cashier_id,
            sale_number,
        ]):
            return Response(
                {
                    "detail": (
                        "business_id, branch_id, "
                        "cashier_id and sale_number "
                        "are required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:

            business = Business.objects.get(
                id=business_id
            )

            branch = Branch.objects.get(
                id=branch_id,
                business=business,
            )

            cashier = User.objects.get(
                id=cashier_id
            )

            sale = create_sale(
                business=business,
                branch=branch,
                cashier=cashier,
                sale_number=sale_number,
            )

            return Response(
                SaleSerializer(sale).data,
                status=status.HTTP_201_CREATED,
            )

        except (
            Business.DoesNotExist,
            Branch.DoesNotExist,
            User.DoesNotExist,
        ):
            return Response(
                {"detail": "Invalid business, branch or cashier."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except DjangoValidationError as exc:

            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )


class SaleItemCreateAPIView(APIView):

    def post(self, request, sale_id):

        serializer = AddSaleItemSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        try:

            sale = Sale.objects.get(
                id=sale_id
            )

            if sale.status != "draft":

                return Response(
                    {
                        "detail": (
                            "Items can only be added "
                            "to draft sales."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            product = Product.objects.get(
                id=serializer.validated_data[
                    "product_id"
                ]
            )

            variant = None
            variant_id = serializer.validated_data.get(
                "variant_id"
            )

            if variant_id is not None:
                variant = ProductVariant.objects.filter(
                    id=variant_id,
                    product=product,
                    business=sale.business,
                ).first()

                if not variant:
                    return Response(
                        {
                            "detail": (
                                "Variant not found for this product."
                            )
                        },
                        status=status.HTTP_404_NOT_FOUND,
                    )

            item = add_sale_item(
                sale=sale,
                product=product,
                variant=variant,
                quantity=serializer.validated_data[
                    "quantity"
                ],
            )

            sale.refresh_from_db()

            return Response(
                {
                    "sale": SaleSerializer(
                        sale
                    ).data,
                    "item": {
                        "id": item.id,
                        "product_id": item.product_id,
                        "product_name": product.name,
                        "variant_id": item.variant_id,
                        "variant_sku": (
                            item.variant.sku
                            if item.variant_id
                            else None
                        ),
                        "quantity": item.quantity,
                        "unit_price": item.unit_price,
                        "line_total": item.line_total,
                    },
                },
                status=status.HTTP_201_CREATED,
            )

        except Sale.DoesNotExist:

            return Response(
                {"detail": "Sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Product.DoesNotExist:

            return Response(
                {"detail": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except DjangoValidationError as exc:

            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )


class SaleCheckoutAPIView(APIView):

    def post(self, request, sale_id):

        serializer = CheckoutSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        try:

            sale = Sale.objects.get(
                id=sale_id
            )

            sale = complete_sale(
                sale=sale,
                payments=serializer.validated_data[
                    "payments"
                ],
            )

            return Response(
                SaleSerializer(sale).data,
                status=status.HTTP_200_OK,
            )

        except Sale.DoesNotExist:

            return Response(
                {"detail": "Sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except DjangoValidationError as exc:

            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )


class SaleReceiptAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sale_id):
        queryset = Sale.objects.filter(id=sale_id, business=request.user.business, status="completed").select_related("business", "branch", "cashier")
        if request.user.role == "manager":
            queryset = queryset.filter(branch=request.user.branch)
        elif request.user.role != "owner":
            queryset = queryset.filter(branch=request.user.branch, cashier=request.user)
        sale = queryset.first()
        if not sale:
            return Response({"detail": "Sale not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(get_sale_receipt_data(sale), status=status.HTTP_200_OK)


class SaleRefundAPIView(APIView):

    def post(self, request, sale_id):

        serializer = RefundSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        try:

            sale = Sale.objects.get(
                id=sale_id
            )

            sale = refund_sale(
                sale=sale,
                reason=serializer.validated_data.get(
                    "reason",
                    ""
                ),
            )

            return Response(
                SaleSerializer(sale).data,
                status=status.HTTP_200_OK,
            )

        except Sale.DoesNotExist:

            return Response(
                {"detail": "Sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except DjangoValidationError as exc:

            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )
