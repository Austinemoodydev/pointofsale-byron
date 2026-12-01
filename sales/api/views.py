from uuid import uuid4
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from io import TextIOWrapper

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from sales.models import Sale, SalePayment, PaymentSettlement, PaymentAuditLog, PaymentProviderConfiguration, SettlementImport, SettlementImportRow, PaymentDispute, SaleDiscountApproval, SalePriceOverrideApproval, SalePaymentOverrideApproval, SaleReceiptPrintLog, OfflineSaleSyncReview, Promotion
from accounts.models import User, UserAccessProfile
from businesses.models import Business, Branch
from products.models import Product, ProductVariant
from customers.models import Customer
from sales.services import create_sale, add_sale_item, complete_sale, cancel_sale, apply_sale_discounts, complete_paid_draft_sale, request_sale_discount_approval, review_sale_discount_approval, request_sale_price_override, review_sale_price_override,  request_sale_payment_override, review_sale_payment_override,sync_offline_cash_sale, resolve_offline_sale_review, settle_payment, fail_payment_settlement, OfflineSyncConflict, get_validation_error_message
from sales.serializers import AddSaleItemSerializer

from .serializers import (
    SaleSerializer,
    CreateSaleSerializer,
    CompleteSaleSerializer,
    CancelSaleSerializer,
    HoldSaleSerializer,
    ApplySaleDiscountSerializer,
    SaleDiscountApprovalRequestSerializer,
    SaleDiscountApprovalSerializer,
    SaleDiscountApprovalReviewSerializer,
    SalePriceOverrideApprovalSerializer,
    SalePriceOverrideRequestSerializer,
    SalePriceOverrideReviewSerializer,
    SalePaymentOverrideRequestSerializer,
    SalePaymentOverrideApprovalSerializer,
    SalePaymentOverrideReviewSerializer,
    SaleReceiptPrintLogSerializer,
    OfflinePOSSyncSerializer,
    OfflineSaleSyncReviewSerializer,
    OfflineSaleSyncReviewActionSerializer,
    PaymentSettlementSerializer,
    SettlePaymentSerializer,
    FailPaymentSettlementSerializer,
    PaymentAuditLogSerializer,
    PaymentProviderConfigurationSerializer, SettlementImportSerializer, PaymentDisputeSerializer,
    PromotionSerializer,
)

class PaymentProviderListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request): return Response(PaymentProviderConfigurationSerializer(PaymentProviderConfiguration.objects.filter(business=request.user.business), many=True).data)
    def post(self, request):
        if request.user.role not in {"owner","manager"}: return Response({"detail":"Manager permission required."}, status=403)
        serializer=PaymentProviderConfigurationSerializer(data=request.data); serializer.is_valid(raise_exception=True); serializer.save(business=request.user.business); return Response(serializer.data,status=201)

class SettlementImportAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request): return Response(SettlementImportSerializer(SettlementImport.objects.filter(business=request.user.business).select_related("provider")[:100], many=True).data)
    @transaction.atomic
    def post(self, request):
        if request.user.role not in {"owner","manager"}: return Response({"detail":"Manager permission required."}, status=403)
        provider=PaymentProviderConfiguration.objects.filter(id=request.data.get("provider"),business=request.user.business,is_active=True).first(); uploaded=request.FILES.get("file")
        if not provider or not uploaded: return Response({"detail":"Active provider and CSV file are required."},status=400)
        batch=SettlementImport.objects.create(business=request.user.business,branch=request.user.branch,provider=provider,filename=uploaded.name,imported_by=request.user)
        matched=exceptions=rows=0
        try:
            reader=csv.DictReader(TextIOWrapper(uploaded.file,encoding="utf-8-sig"))
            for number,row in enumerate(reader,2):
                rows+=1; reference=str(row.get(provider.reference_column,"")).strip()
                try: amount=Decimal(str(row.get(provider.amount_column,"0"))); fee=Decimal(str(row.get(provider.fee_column,"0") or "0")); settled_on=datetime.strptime(str(row.get(provider.date_column)),"%Y-%m-%d").date()
                except (InvalidOperation,ValueError,TypeError):
                    SettlementImportRow.objects.create(batch=batch,row_number=number,reference=reference,amount=0,settlement_date=timezone.localdate(),status="mismatch",note="Invalid amount or date"); exceptions+=1; continue
                settlement_scope=PaymentSettlement.objects.select_for_update().filter(business=request.user.business,status="pending",payment__reference__iexact=reference)
                if request.user.role == "manager": settlement_scope=settlement_scope.filter(branch=request.user.branch)
                settlement=settlement_scope.first()
                state="unmatched"; note="No pending POS payment matches this reference."
                if settlement:
                    if amount + fee == settlement.expected_amount:
                        try: settlement=settle_payment(settlement=settlement,reviewed_by=request.user,settled_amount=amount,processing_fee=fee,settlement_reference=reference,settlement_date=settled_on); state="matched"; note="Automatically reconciled."; matched+=1
                        except ValidationError as exc: state="mismatch"; note=get_validation_error_message(exc); exceptions+=1
                    else: state="mismatch"; note="Imported amount plus fee differs from the POS payment."; exceptions+=1
                else: exceptions+=1
                SettlementImportRow.objects.create(batch=batch,row_number=number,reference=reference,amount=amount,fee=fee,settlement_date=settled_on,status=state,settlement=settlement,note=note)
            batch.status="completed"; batch.row_count=rows; batch.matched_count=matched; batch.exception_count=exceptions; batch.save()
        except Exception as exc: batch.status="failed"; batch.save(update_fields=["status"]); return Response({"detail":str(exc)},status=400)
        return Response(SettlementImportSerializer(batch).data,status=201)

class PaymentOperationsAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        qs=PaymentSettlement.objects.filter(business=request.user.business); disputes=PaymentDispute.objects.filter(business=request.user.business)
        if request.user.role == "manager": qs=qs.filter(branch=request.user.branch); disputes=disputes.filter(branch=request.user.branch)
        from django.db.models import Sum, Count
        return Response({"settlements":{row["status"]:{"count":row["count"],"amount":str(row["amount"] or 0)} for row in qs.values("status").annotate(count=Count("id"),amount=Sum("expected_amount"))},"open_disputes":disputes.filter(status="open").count(),"imports":SettlementImportSerializer(SettlementImport.objects.filter(business=request.user.business).select_related("provider")[:20],many=True).data,"disputes":PaymentDisputeSerializer(disputes.select_related("payment__sale")[:100],many=True).data})
    def post(self,request):
        if request.user.role not in {"owner","manager"}: return Response({"detail":"Manager permission required."},status=403)
        payment_scope=SalePayment.objects.filter(id=request.data.get("payment"),sale__business=request.user.business)
        if request.user.role == "manager": payment_scope=payment_scope.filter(sale__branch=request.user.branch)
        payment=payment_scope.first()
        if not payment: return Response({"detail":"Payment not found."},status=404)
        amount=Decimal(str(request.data.get("amount",payment.amount)))
        if amount<=0 or amount>payment.amount: return Response({"detail":"Dispute amount must be within the original payment amount."},status=400)
        dispute=PaymentDispute.objects.create(payment=payment,business=request.user.business,branch=payment.sale.branch,dispute_type=request.data.get("dispute_type","chargeback"),amount=amount,reason=request.data.get("reason","").strip(),external_reference=request.data.get("external_reference","").strip(),created_by=request.user)
        PaymentAuditLog.objects.create(business=request.user.business,branch=payment.sale.branch,sale=payment.sale,payment=payment,action=dispute.dispute_type,actor=request.user,details={"amount":str(amount),"reason":dispute.reason,"external_reference":dispute.external_reference})
        return Response(PaymentDisputeSerializer(dispute).data,status=201)


POS_ROLES = {"owner", "manager", "cashier"}


class PaymentAuditLogListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager permission required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = PaymentAuditLog.objects.filter(business=request.user.business).select_related("sale", "payment", "actor")
        if request.user.role == "manager":
            queryset = queryset.filter(branch=request.user.branch)
        return Response(PaymentAuditLogSerializer(queryset[:500], many=True).data)


def settlement_for_user(user, settlement_id):
    queryset = PaymentSettlement.objects.filter(id=settlement_id, business=user.business)
    if user.role == "manager":
        queryset = queryset.filter(branch=user.branch)
    return queryset.first()


class PaymentSettlementListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager permission required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = PaymentSettlement.objects.select_related("payment", "payment__sale", "business", "branch", "reviewed_by").filter(business=request.user.business)
        if request.user.role == "manager":
            queryset = queryset.filter(branch=request.user.branch)
        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter not in dict(PaymentSettlement.STATUS_CHOICES):
                return Response({"detail": "Invalid settlement status."}, status=status.HTTP_400_BAD_REQUEST)
            queryset = queryset.filter(status=status_filter)
        return Response(PaymentSettlementSerializer(queryset, many=True).data)


class PaymentSettlementSettleAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, settlement_id):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager permission required."}, status=status.HTTP_403_FORBIDDEN)
        settlement = settlement_for_user(request.user, settlement_id)
        if not settlement:
            return Response({"detail": "Settlement not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = SettlePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            settlement = settle_payment(settlement=settlement, reviewed_by=request.user, **serializer.validated_data)
        except ValidationError as exc:
            return Response({"detail": get_validation_error_message(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentSettlementSerializer(settlement).data)


class PaymentSettlementFailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, settlement_id):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager permission required."}, status=status.HTTP_403_FORBIDDEN)
        settlement = settlement_for_user(request.user, settlement_id)
        if not settlement:
            return Response({"detail": "Settlement not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = FailPaymentSettlementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recovery_customer = None
        if settlement.payment.payment_method == "cheque":
            customer_id = serializer.validated_data.get("recovery_customer_id")
            if customer_id:
                recovery_customer = Customer.objects.filter(id=customer_id, business=request.user.business, is_active=True).first()
            if recovery_customer is None and not customer_id:
                recovery_customer = settlement.payment.sale.customer
            if recovery_customer is None:
                return Response({"detail": "Select the customer responsible for the bounced cheque."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            settlement = fail_payment_settlement(settlement=settlement, reviewed_by=request.user, reason=serializer.validated_data["reason"], recovery_customer=recovery_customer)
        except ValidationError as exc:
            return Response({"detail": get_validation_error_message(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentSettlementSerializer(settlement).data)


def deny_non_pos_user(request):
    if request.user.role not in POS_ROLES:
        return Response({"detail": "Your role cannot operate POS."}, status=status.HTTP_403_FORBIDDEN)
    if not request.user.business_id or not request.user.branch_id:
        return Response({"detail": "Your account requires a business and branch."}, status=status.HTTP_400_BAD_REQUEST)
    return None


def get_receipt_sale_for_user(*, user, sale_id):
    queryset = Sale.objects.filter(id=sale_id, business=user.business, status="completed").select_related(
        "business", "branch", "cashier", "customer", "salesperson",
    ).prefetch_related("items__product", "items__variant__values__variant_type", "items__returned_items__sale_return", "payments", "receipt_print_logs", "returns__items", "returns__payments", "customer__debt_transactions")
    if user.role == "manager": queryset = queryset.filter(branch=user.branch)
    elif user.role != "owner": queryset = queryset.filter(branch=user.branch, cashier=user)
    return queryset.first()


class SaleListAPIView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def get(self, request):

        queryset = Sale.objects.filter(
            business=request.user.business
        ).select_related(
            "branch",
            "cashier",
            "customer",
        ).prefetch_related(
            "items__product",
            "payments",
        )

        if request.user.role not in ["owner", "manager"]:
            queryset = queryset.filter(branch=request.user.branch, cashier=request.user)

        # -----------------------------------------
        # FILTER BY STATUS
        # -----------------------------------------

        status_param = request.query_params.get("status")

        if status_param:
            queryset = queryset.filter(
                status=status_param
            )

        # -----------------------------------------
        # FILTER BY BRANCH
        # -----------------------------------------

        branch_id = request.query_params.get("branch")

        if branch_id:
            queryset = queryset.filter(
                branch_id=branch_id
            )

        # -----------------------------------------
        # SEARCH SALE NUMBER
        # -----------------------------------------

        search = request.query_params.get("search")

        if search:
            queryset = queryset.filter(
                sale_number__icontains=search
            )

        # -----------------------------------------
        # NEWEST FIRST
        # -----------------------------------------

        queryset = queryset.order_by("-created_at")

        serializer = SaleSerializer(
            queryset,
            many=True
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )


class CreateSaleAPIView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request):

        denied = deny_non_pos_user(request)
        if denied:
            return denied

        serializer = CreateSaleSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        business_id = serializer.validated_data["business"]
        branch_id = serializer.validated_data["branch"]

        if business_id != request.user.business_id or branch_id != request.user.branch_id:
            return Response({"detail": "POS sales must use your assigned business and branch."}, status=status.HTTP_403_FORBIDDEN)

        business = Business.objects.filter(
            id=business_id
        ).first()

        if not business:
            return Response(
                {
                    "detail": "Business not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Ensure authenticated user belongs to this business
        if not hasattr(request.user, "business") or request.user.business_id != business.id:
            return Response(
                {
                    "detail": "You do not have access to this business."
                },
                status=status.HTTP_403_FORBIDDEN
            )

        branch = Branch.objects.filter(
            id=branch_id,
            business=business
        ).first()

        if not branch:
            return Response(
                {
                    "detail": "Branch not found for this business."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        customer = None
        customer_id = serializer.validated_data.get("customer_id")
        if customer_id is not None:
            customer = Customer.objects.filter(
                id=customer_id,
                business=business,
                is_active=True,
            ).first()
            if not customer:
                return Response(
                    {"detail": "Customer not found for this business."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        salesperson = None
        salesperson_id = serializer.validated_data.get("salesperson_id")
        if salesperson_id is not None:
            salesperson = User.objects.filter(
                id=salesperson_id,
                business=business,
                branch=branch,
                is_active=True,
            ).first()
            if not salesperson:
                return Response(
                    {"detail": "Salesperson not found for this business and branch."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        sale_number = serializer.validated_data["sale_number"]
        existing_sale = Sale.objects.filter(
            sale_number=sale_number,
            business=business,
            branch=branch,
            cashier=request.user,
        ).first()
        if existing_sale:
            return Response(
                SaleSerializer(existing_sale).data,
                status=status.HTTP_200_OK,
            )

        try:
            with transaction.atomic():
                sale = create_sale(
                    business=business,
                    branch=branch,
                    cashier=request.user,
                    customer=customer,
                    salesperson=salesperson,
                    sale_number=sale_number,
                )
        except IntegrityError:
            sale = Sale.objects.filter(
                sale_number=sale_number,
                business=business,
                branch=branch,
                cashier=request.user,
            ).first()
            if not sale:
                return Response(
                    {"detail": "Sale number is already in use."},
                    status=status.HTTP_409_CONFLICT,
                )

        return Response(
            SaleSerializer(sale).data,
            status=status.HTTP_201_CREATED
        )


class AddSaleItemAPIView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request, sale_id):

        denied = deny_non_pos_user(request)
        if denied:
            return denied

        serializer = AddSaleItemSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
        ).first()

        if not sale:
            return Response(
                {
                    "detail": "Sale not found."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        if sale.status != "draft":
            return Response(
                {
                    "detail": (
                        "Only draft sales can "
                        "have items added."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        product = Product.objects.filter(
            id=serializer.validated_data["product_id"],
            business=sale.business,
        ).first()

        if not product:
            return Response(
                {"detail": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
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

        try:
            add_sale_item(
                sale=sale,
                product=product,
                variant=variant,
                quantity=serializer.validated_data["quantity"],
                unit_price=serializer.validated_data.get("unit_price"),
                applied_by=request.user,
                price_override_approval_id=serializer.validated_data.get("price_override_approval_id"),
            )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.message) if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sale.refresh_from_db()

        try:
            from compliance.services import queue_sale_document
            from compliance.tasks import send_etims_invoice_task
            document = queue_sale_document(
                sale,
                requested=serializer.validated_data.get("etims_requested", False),
                buyer_pin=serializer.validated_data.get("buyer_kra_pin", ""),
                buyer_name=serializer.validated_data.get("buyer_name", ""),
                submitted_by=request.user,
            )
            if document: send_etims_invoice_task.delay(document.id)
        except Exception:
            # Fiscal submission is recoverable and must never double-charge or
            # roll back an otherwise valid completed retail sale.
            pass

        return Response(
            SaleSerializer(sale).data,
            status=status.HTTP_201_CREATED
        )


class SaleDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
        ).first()
        if not sale:
            return Response({"detail": "Sale not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(SaleSerializer(sale).data)


class CompleteSaleAPIView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request, sale_id):

        denied = deny_non_pos_user(request)
        if denied:
            return denied

        serializer = CompleteSaleSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
        ).first()

        if not sale:
            return Response(
                {
                    "detail": "Sale not found."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            sale = complete_sale(
                sale=sale,
                payments=[
                    {
                        "amount": payment.get("amount"),
                        "amount_received": payment.get("amount_received"),
                        "payment_method": payment["payment_method"],
                        "reference": payment.get("reference"),
                        "payment_details": payment.get("payment_details", {}),
                        "override_approval_id": payment.get("override_approval_id"),
                    }
                    for payment in serializer.validated_data["payments"]
                ],
                credit_override_id=serializer.validated_data.get("credit_override_id"),
                loyalty_points_to_redeem=serializer.validated_data.get(
                    "loyalty_points_to_redeem",
                    0,
                ),
            )

        except ValidationError as exc:
            return Response(
                {
                    "detail": str(exc.message)
                    if hasattr(exc, "message")
                    else str(exc)
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        sale.refresh_from_db()

        return Response(
            SaleSerializer(sale).data,
            status=status.HTTP_200_OK
        )


class CancelSaleAPIView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request, sale_id):

        denied = deny_non_pos_user(request)
        if denied:
            return denied

        serializer = CancelSaleSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
        ).first()

        if not sale:
            return Response(
                {
                    "detail": "Sale not found."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        if sale.status == "completed":
            return Response(
                {"detail": "Completed sales cannot be cancelled directly. Use the Sales Return / Refund workflow."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            sale = cancel_sale(
                sale=sale,
                cancelled_by=request.user,
                reason=serializer.validated_data.get("reason"),
            )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.message) if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sale.refresh_from_db()

        return Response(
            SaleSerializer(sale).data,
            status=status.HTTP_200_OK
        )


class RecoverableSaleListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        queryset = (
            Sale.objects.filter(
                business=request.user.business,
                branch=request.user.branch,
                cashier=request.user,
                status="draft",
                is_held=False,
                payments__isnull=False,
            )
            .select_related("branch", "cashier", "customer", "salesperson")
            .prefetch_related(
                "items__product",
                "items__variant__values__variant_type",
                "payments",
            )
            .distinct()
            .order_by("-updated_at")
        )
        return Response(SaleSerializer(queryset, many=True).data)


class RecoverableSaleDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        sale = (
            Sale.objects.filter(
                id=sale_id,
                business=request.user.business,
                branch=request.user.branch,
                cashier=request.user,
                status="draft",
                is_held=False,
                payments__isnull=False,
            )
            .select_related("customer", "salesperson")
            .prefetch_related(
                "items__product",
                "items__variant__values__variant_type",
                "payments",
            )
            .distinct()
            .first()
        )
        if not sale:
            return Response(
                {"detail": "Recoverable sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(SaleSerializer(sale).data)


class CompleteRecoveredSaleAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        serializer = CompleteSaleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            status="draft",
            is_held=False,
            payments__isnull=False,
        ).distinct().first()
        if not sale:
            return Response(
                {"detail": "Recoverable sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            sale = complete_paid_draft_sale(
                sale=sale,
                payments=[
                    {
                        "amount": payment.get("amount"),
                        "amount_received": payment.get("amount_received"),
                        "payment_method": payment["payment_method"],
                        "reference": payment.get("reference"),
                        "payment_details": payment.get("payment_details", {}),
                    }
                    for payment in serializer.validated_data["payments"]
                ],
                credit_override_id=serializer.validated_data.get("credit_override_id"),
            )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.message) if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        sale.refresh_from_db()
        return Response(SaleSerializer(sale).data)


class HeldSaleListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        user = request.user
        if not user.business_id or not user.branch_id:
            return Response(
                {"detail": "Your account requires a business and branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        queryset = Sale.objects.filter(
            business_id=user.business_id,
            branch_id=user.branch_id,
            cashier=user,
            status="draft",
            is_held=True,
            payments__isnull=True,
        ).select_related("branch", "cashier", "customer").prefetch_related(
            "items__product",
            "items__variant__values__variant_type",
            "payments",
        ).distinct().order_by("-updated_at")
        return Response(SaleSerializer(queryset, many=True).data)


class HoldSaleAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):

        denied = deny_non_pos_user(request)
        if denied:
            return denied
        serializer = HoldSaleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.business_id or not user.branch_id:
            return Response(
                {"detail": "Your account requires a business and branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        customer = None
        customer_id = serializer.validated_data.get("customer_id")
        if customer_id is not None:
            customer = Customer.objects.filter(
                id=customer_id,
                business=user.business,
                is_active=True,
            ).first()
            if not customer:
                return Response(
                    {"detail": "Customer not found for this business."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        sale = create_sale(
            business=user.business,
            branch=user.branch,
            cashier=user,
            customer=customer,
            sale_number=f"HOLD-{uuid4().hex[:16].upper()}",
        )
        try:
            for item_data in serializer.validated_data["items"]:
                product = Product.objects.filter(
                    id=item_data["product_id"],
                    business=user.business,
                    is_active=True,
                ).first()
                if not product:
                    raise ValidationError("One of the products could not be found.")
                variant = None
                variant_id = item_data.get("variant_id")
                if variant_id is not None:
                    variant = ProductVariant.objects.filter(
                        id=variant_id,
                        business=user.business,
                        product=product,
                        is_active=True,
                    ).first()
                    if not variant:
                        raise ValidationError(
                            "One of the product variants could not be found."
                        )
                add_sale_item(
                    sale=sale,
                    product=product,
                    variant=variant,
                    quantity=item_data["quantity"],
                )
        except ValidationError as exc:
            transaction.set_rollback(True)
            return Response(
                {"detail": exc.message if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sale.is_held = True
        sale.hold_label = serializer.validated_data.get("label") or None
        sale.hold_note = serializer.validated_data.get("note") or None
        sale.save(update_fields=["is_held", "hold_label", "hold_note", "updated_at"])
        sale.refresh_from_db()
        return Response(SaleSerializer(sale).data, status=status.HTTP_201_CREATED)


class ResumeHeldSaleAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, sale_id):

        denied = deny_non_pos_user(request)
        if denied:
            return denied
        user = request.user
        sale = Sale.objects.select_for_update().filter(
            id=sale_id,
            business_id=user.business_id,
            branch_id=user.branch_id,
            cashier=user,
            status="draft",
            is_held=True,
            payments__isnull=True,
        ).distinct().first()
        if not sale:
            return Response(
                {"detail": "Held sale not found or already resumed."},
                status=status.HTTP_404_NOT_FOUND,
            )
        sale.delete()
        return Response({"detail": "Held sale resumed successfully."})


class CancelHeldSaleAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        user = request.user
        sale = Sale.objects.select_for_update().filter(
            id=sale_id,
            business_id=user.business_id,
            branch_id=user.branch_id,
            cashier=user,
            status="draft",
            is_held=True,
            payments__isnull=True,
        ).distinct().first()
        if not sale:
            return Response(
                {"detail": "Held sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        sale = cancel_sale(
            sale=sale,
            cancelled_by=user,
            reason="Held sale cancelled",
        )
        sale.is_held = False
        sale.save(update_fields=["is_held", "updated_at"])
        return Response({"detail": "Held sale cancelled."})


class ApplySaleDiscountAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, sale_id):
        serializer = ApplySaleDiscountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            status="draft",
        ).first()
        if not sale:
            return Response({"detail": "Draft sale not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            sale = apply_sale_discounts(
                sale=sale,
                discounts=serializer.validated_data["discounts"],
                applied_by=request.user,
                approval_id=serializer.validated_data.get("approval_id"),
            )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.message) if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(SaleSerializer(sale).data)


def _has_promotion_management_access(user):
    if user.role in {"owner", "admin"}:
        return True
    profile = UserAccessProfile.objects.filter(user=user).only("permissions").first()
    return bool(profile and profile.permissions.get("offers.manage"))


class PromotionListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = Promotion.objects.filter(business_id=request.user.business_id).select_related("product", "branch")
        if not _has_promotion_management_access(request.user) or request.query_params.get("active") == "true":
            now = timezone.now()
            rows = rows.filter(is_active=True).filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now)).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).filter(Q(branch__isnull=True) | Q(branch_id=request.user.branch_id))
        return Response(PromotionSerializer(rows, many=True).data)

    def post(self, request):
        if not _has_promotion_management_access(request.user):
            return Response({"detail": "You do not have permission to manage promotions."}, status=403)
        serializer = PromotionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data["product"]
        branch = serializer.validated_data.get("branch")
        if product.business_id != request.user.business_id or (branch and branch.business_id != request.user.business_id):
            return Response({"detail": "Choose a product and branch from your business."}, status=400)
        try:
            promotion = serializer.save(business=request.user.business, created_by=request.user)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(PromotionSerializer(promotion).data, status=201)


class PromotionDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, promotion_id):
        if not _has_promotion_management_access(request.user):
            return Response({"detail": "You do not have permission to manage promotions."}, status=403)
        promotion = Promotion.objects.filter(pk=promotion_id, business_id=request.user.business_id).first()
        if not promotion:
            return Response({"detail": "Promotion not found."}, status=404)
        serializer = PromotionSerializer(promotion, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data.get("product", promotion.product)
        branch = serializer.validated_data.get("branch", promotion.branch)
        if product.business_id != request.user.business_id or (branch and branch.business_id != request.user.business_id):
            return Response({"detail": "Choose a product and branch from your business."}, status=400)
        try:
            promotion = serializer.save()
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=400)
        return Response(PromotionSerializer(promotion).data)

    def delete(self, request, promotion_id):
        if not _has_promotion_management_access(request.user):
            return Response({"detail": "You do not have permission to manage promotions."}, status=403)
        promotion = Promotion.objects.filter(pk=promotion_id, business_id=request.user.business_id).first()
        if not promotion:
            return Response({"detail": "Promotion not found."}, status=404)
        promotion.delete()
        return Response(status=204)


class RequestSaleDiscountApprovalAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied:
            return denied
        serializer = SaleDiscountApprovalRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = Sale.objects.filter(
            id=sale_id,
            business=request.user.business,
            branch=request.user.branch,
            cashier=request.user,
            status="draft",
        ).first()
        if not sale:
            return Response({"detail": "Draft sale not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            approval = request_sale_discount_approval(
                sale=sale,
                discounts=serializer.validated_data["discounts"],
                requested_by=request.user,
                reason=serializer.validated_data["reason"],
            )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.message) if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(SaleDiscountApprovalSerializer(approval).data, status=status.HTTP_201_CREATED)


class PendingSaleDiscountApprovalListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager access required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = SaleDiscountApproval.objects.filter(
            business=request.user.business,
            status="pending",
        ).select_related("sale", "requested_by", "approved_by")
        if request.user.role == "manager":
            queryset = queryset.filter(branch=request.user.branch)
        return Response(SaleDiscountApprovalSerializer(queryset, many=True).data)


class SaleDiscountApprovalDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, approval_id):
        approval = SaleDiscountApproval.objects.filter(
            id=approval_id,
            business=request.user.business,
        ).select_related("sale", "requested_by", "approved_by").first()
        if not approval:
            return Response({"detail": "Discount approval not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.role not in {"owner", "manager"} and approval.requested_by_id != request.user.id:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        if request.user.role == "manager" and request.user.branch_id != approval.branch_id:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response(SaleDiscountApprovalSerializer(approval).data)


class ReviewSaleDiscountApprovalAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, approval_id):
        serializer = SaleDiscountApprovalReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approval = SaleDiscountApproval.objects.filter(
            id=approval_id,
            business=request.user.business,
        ).first()
        if not approval:
            return Response({"detail": "Discount approval not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            approval = review_sale_discount_approval(
                approval=approval,
                reviewed_by=request.user,
                decision=serializer.validated_data["decision"],
                note=serializer.validated_data.get("note", ""),
            )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.message) if hasattr(exc, "message") else str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(SaleDiscountApprovalSerializer(approval).data)
class RequestSalePaymentOverrideAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied:
            return denied

        serializer = SalePaymentOverrideRequestSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        sale = Sale.objects.filter(
            id=sale_id,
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

        try:
            approval = request_sale_payment_override(
                sale=sale,
                requested_by=request.user,
                action=serializer.validated_data["action"],
                payment_method=serializer.validated_data.get(
                    "payment_method", ""
                ),
                amount=serializer.validated_data.get("amount"),
                reference=serializer.validated_data.get(
                    "reference", ""
                ),
                reason=serializer.validated_data["reason"],
            )
        except ValidationError as exc:
            return Response(
                {
                    "detail": (
                        str(exc.message)
                        if hasattr(exc, "message")
                        else str(exc)
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            SalePaymentOverrideApprovalSerializer(approval).data,
            status=status.HTTP_201_CREATED,
        )

class PendingSalePaymentOverrideListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"owner", "manager"}:
            return Response(
                {"detail": "Manager access required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        queryset = (
            SalePaymentOverrideApproval.objects
            .filter(
                business=request.user.business,
                status="pending",
            )
            .select_related(
                "sale",
                "requested_by",
                "reviewed_by",
            )
        )

        if request.user.role == "manager":
            queryset = queryset.filter(
                branch=request.user.branch
            )

        return Response(
            SalePaymentOverrideApprovalSerializer(
                queryset,
                many=True,
            ).data
        )

class SalePaymentOverrideDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, approval_id):
        approval = (
            SalePaymentOverrideApproval.objects
            .filter(
                id=approval_id,
                business=request.user.business,
            )
            .select_related(
                "sale",
                "requested_by",
                "reviewed_by",
            )
            .first()
        )

        if not approval:
            return Response(
                {"detail": "Payment override not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if (
            request.user.role not in {"owner", "manager"}
            and approval.requested_by_id != request.user.id
        ):
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if (
            request.user.role == "manager"
            and request.user.branch_id != approval.branch_id
        ):
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(
            SalePaymentOverrideApprovalSerializer(approval).data
        )


class ReviewSalePaymentOverrideAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, approval_id):
        serializer = SalePaymentOverrideReviewSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        approval = SalePaymentOverrideApproval.objects.filter(
            id=approval_id,
            business=request.user.business,
        ).first()

        if not approval:
            return Response(
                {"detail": "Payment override request not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            approval = review_sale_payment_override(
                approval=approval,
                reviewed_by=request.user,
                decision=serializer.validated_data["decision"],
                note=serializer.validated_data.get("note", ""),
            )
        except ValidationError as exc:
            return Response(
                {
                    "detail": (
                        str(exc.message)
                        if hasattr(exc, "message")
                        else str(exc)
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            SalePaymentOverrideApprovalSerializer(approval).data
        )

class RequestSalePriceOverrideAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied: return denied
        serializer = SalePriceOverrideRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = Sale.objects.filter(id=sale_id, business=request.user.business, branch=request.user.branch, cashier=request.user, status="draft").first()
        if not sale: return Response({"detail": "Draft sale not found."}, status=status.HTTP_404_NOT_FOUND)
        product = Product.objects.filter(id=serializer.validated_data["product_id"], business=sale.business, is_active=True).first()
        if not product: return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
        variant = None
        variant_id = serializer.validated_data.get("variant_id")
        if variant_id is not None:
            variant = ProductVariant.objects.filter(id=variant_id, product=product, business=sale.business, is_active=True).first()
            if not variant: return Response({"detail": "Variant not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            approval = request_sale_price_override(
                sale=sale, product=product, variant=variant,
                quantity=serializer.validated_data["quantity"], requested_price=serializer.validated_data["requested_price"],
                requested_by=request.user, reason=serializer.validated_data["reason"],
            )
        except ValidationError as exc:
            return Response({"detail": str(exc.message) if hasattr(exc, "message") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SalePriceOverrideApprovalSerializer(approval).data, status=status.HTTP_201_CREATED)


class PendingSalePriceOverrideListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager access required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = SalePriceOverrideApproval.objects.filter(business=request.user.business, status="pending").select_related("sale", "product", "variant", "requested_by", "approved_by")
        if request.user.role == "manager": queryset = queryset.filter(branch=request.user.branch)
        return Response(SalePriceOverrideApprovalSerializer(queryset, many=True).data)


class SalePriceOverrideDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, approval_id):
        approval = SalePriceOverrideApproval.objects.filter(id=approval_id, business=request.user.business).select_related("sale", "product", "variant", "requested_by", "approved_by").first()
        if not approval: return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.role not in {"owner", "manager"} and approval.requested_by_id != request.user.id:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        if request.user.role == "manager" and request.user.branch_id != approval.branch_id:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response(SalePriceOverrideApprovalSerializer(approval).data)


class ReviewSalePriceOverrideAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, approval_id):
        serializer = SalePriceOverrideReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approval = SalePriceOverrideApproval.objects.filter(id=approval_id, business=request.user.business).first()
        if not approval: return Response({"detail": "Price override request not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            approval = review_sale_price_override(approval=approval, reviewed_by=request.user, decision=serializer.validated_data["decision"], note=serializer.validated_data.get("note", ""))
        except ValidationError as exc:
            return Response({"detail": str(exc.message) if hasattr(exc, "message") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SalePriceOverrideApprovalSerializer(approval).data)


class POSReceiptAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied: return denied
        sale = get_receipt_sale_for_user(user=request.user, sale_id=sale_id)
        if not sale: return Response({"detail": "Receipt not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(SaleSerializer(sale).data)


class POSReceiptPrintAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, sale_id):
        denied = deny_non_pos_user(request)
        if denied: return denied
        sale = get_receipt_sale_for_user(user=request.user, sale_id=sale_id)
        if not sale: return Response({"detail": "Receipt not found."}, status=status.HTTP_404_NOT_FOUND)
        sale = Sale.objects.select_for_update().get(pk=sale.pk)
        has_previous = SaleReceiptPrintLog.objects.filter(sale=sale).exists()
        print_log = SaleReceiptPrintLog.objects.create(
            business=sale.business, branch=sale.branch, sale=sale, printed_by=request.user,
            print_type="reprint" if has_previous else "original",
        )
        sale.refresh_from_db()
        return Response({"receipt": SaleSerializer(sale).data, "print_log": SaleReceiptPrintLogSerializer(print_log).data}, status=status.HTTP_201_CREATED)


class POSRecentReceiptListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = deny_non_pos_user(request)
        if denied: return denied
        user = request.user
        queryset = Sale.objects.filter(business=user.business, status="completed").select_related("branch", "cashier", "customer").prefetch_related("items__product", "items__returned_items__sale_return", "payments", "receipt_print_logs", "returns__items", "returns__payments", "customer__debt_transactions")
        if user.role == "manager": queryset = queryset.filter(branch=user.branch)
        elif user.role != "owner": queryset = queryset.filter(branch=user.branch, cashier=user)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(sale_number__icontains=search) | Q(customer__name__icontains=search) | Q(customer__phone__icontains=search) | Q(payments__reference__icontains=search)).distinct()
        return Response(SaleSerializer(queryset.order_by("-created_at")[:100], many=True).data)


class POSReceiptPrintHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sale_id):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager access required."}, status=status.HTTP_403_FORBIDDEN)
        sale = get_receipt_sale_for_user(user=request.user, sale_id=sale_id)
        if not sale: return Response({"detail": "Receipt not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(SaleReceiptPrintLogSerializer(sale.receipt_print_logs.select_related("printed_by"), many=True).data)


class POSHealthAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = deny_non_pos_user(request)
        if denied: return denied
        return Response({"online": True, "business_id": request.user.business_id, "branch_id": request.user.branch_id})


class POSOfflineCatalogAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        denied = deny_non_pos_user(request)
        if denied: return denied
        products = Product.objects.filter(business=request.user.business, is_active=True).prefetch_related("variants").order_by("name")
        catalog = [{
            "id": product.id, "name": product.name, "sku": product.sku, "barcode": product.barcode,
            "selling_price": str(product.selling_price), "tax_rate": str(product.tax_rate), "category_id": product.category_id,
            "variants": [{"id": variant.id, "sku": variant.sku, "barcode": variant.barcode, "selling_price": str(variant.selling_price) if variant.selling_price is not None else None, "is_active": variant.is_active} for variant in product.variants.all() if variant.is_active],
        } for product in products]
        return Response({"business_id": request.user.business_id, "branch_id": request.user.branch_id, "generated_at": timezone.now(), "products": catalog})


class POSOfflineSaleSyncAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        denied = deny_non_pos_user(request)
        if denied: return denied
        serializer = OfflinePOSSyncSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = sync_offline_cash_sale(user=request.user, validated_data=serializer.validated_data)
        except OfflineSyncConflict as exc:
            review, _ = OfflineSaleSyncReview.objects.update_or_create(
                offline_id=serializer.validated_data["offline_id"],
                defaults={"business": request.user.business, "branch": request.user.branch, "cashier": request.user,
                    "sale_number": serializer.validated_data["sale_number"], "payload": request.data,
                    "conflict_type": exc.conflict_type, "conflict_message": get_validation_error_message(exc),
                    "status": "pending", "reviewed_by": None, "reviewed_at": None, "review_note": "", "server_sale": None},
            )
            return Response({"detail": review.conflict_message, "requires_review": True, "review_id": review.id, "conflict_type": review.conflict_type}, status=status.HTTP_409_CONFLICT)
        except ValidationError as exc:
            return Response({"detail": get_validation_error_message(exc), "requires_review": False}, status=status.HTTP_400_BAD_REQUEST)
        review = OfflineSaleSyncReview.objects.filter(offline_id=serializer.validated_data["offline_id"], status="pending").first()
        if review:
            review.status = "resolved"; review.server_sale = result["sale"]; review.reviewed_at = timezone.now(); review.review_note = "Automatically resolved after successful retry."
            review.save(update_fields=["status", "server_sale", "reviewed_at", "review_note", "updated_at"])
        return Response({"created": result["created"], "sale": SaleSerializer(result["sale"]).data})


class OfflineSaleSyncReviewListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"owner", "manager"}: return Response({"detail": "Manager access required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = OfflineSaleSyncReview.objects.filter(business=request.user.business).select_related("branch", "cashier", "reviewed_by", "server_sale")
        if request.user.role == "manager": queryset = queryset.filter(branch=request.user.branch)
        review_status = request.query_params.get("status", "pending").strip()
        if review_status in {"pending", "resolved", "rejected"}: queryset = queryset.filter(status=review_status)
        return Response(OfflineSaleSyncReviewSerializer(queryset[:100], many=True).data)


class OfflineSaleSyncReviewDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, review_id):
        if request.user.role not in {"owner", "manager"}: return Response({"detail": "Manager access required."}, status=status.HTTP_403_FORBIDDEN)
        queryset = OfflineSaleSyncReview.objects.filter(id=review_id, business=request.user.business).select_related("branch", "cashier", "reviewed_by", "server_sale")
        if request.user.role == "manager": queryset = queryset.filter(branch=request.user.branch)
        review = queryset.first()
        if not review: return Response({"detail": "Offline review not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(OfflineSaleSyncReviewSerializer(review).data)


class OfflineSaleSyncReviewResolveAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, review_id):
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager access required."}, status=status.HTTP_403_FORBIDDEN)
        action_serializer = OfflineSaleSyncReviewActionSerializer(data=request.data)
        action_serializer.is_valid(raise_exception=True)
        queryset = OfflineSaleSyncReview.objects.filter(id=review_id, business=request.user.business)
        if request.user.role == "manager": queryset = queryset.filter(branch=request.user.branch)
        review = queryset.first()
        if not review:
            return Response({"detail": "Offline review not found."}, status=status.HTTP_404_NOT_FOUND)
        payload_serializer = OfflinePOSSyncSerializer(data=review.payload)
        payload_serializer.is_valid(raise_exception=True)
        try:
            result = resolve_offline_sale_review(review=review, reviewed_by=request.user, action=action_serializer.validated_data["action"], validated_data=payload_serializer.validated_data, note=action_serializer.validated_data.get("note", ""))
        except OfflineSyncConflict as exc:
            review.refresh_from_db(); review.conflict_type = exc.conflict_type; review.conflict_message = get_validation_error_message(exc)
            review.save(update_fields=["conflict_type", "conflict_message", "updated_at"])
            return Response({"detail": review.conflict_message, "requires_review": True, "review_id": review.id, "conflict_type": review.conflict_type}, status=status.HTTP_409_CONFLICT)
        except ValidationError as exc:
            return Response({"detail": get_validation_error_message(exc)}, status=status.HTTP_409_CONFLICT)
        response_data = {"review": OfflineSaleSyncReviewSerializer(result["review"]).data, "sale": None}
        if result["sale"]: response_data["sale"] = SaleSerializer(result["sale"]).data
        return Response(response_data)
