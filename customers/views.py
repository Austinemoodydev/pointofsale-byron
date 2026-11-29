from decimal import Decimal
import csv
import io

from django.db import transaction
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.http import HttpResponse
from django.core.mail import send_mail
from django.conf import settings
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from sales.api.serializers import SaleSerializer
from sales.models import Sale
from .models import Customer, CustomerCreditOverride, CustomerCreditReminder, CustomerDebtTransaction
from .serializers import CreditOverrideRequestSerializer, CreditReminderSerializer, CreateCreditReminderSerializer, CustomerDebtTransactionSerializer, CustomerSerializer, DebtRepaymentSerializer, QuickCustomerSerializer
from accounting.services import post_customer_repayment_to_accounting


def customer_queryset(user):
    if not user.business_id:
        return Customer.objects.none()
    return Customer.objects.filter(business_id=user.business_id).prefetch_related("debt_transactions").annotate(
        sales_count=Count("sales", filter=Q(sales__status="completed"), distinct=True),
        total_spent=Coalesce(
            Sum("sales__total", filter=Q(sales__status="completed")),
            Value(0),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        ),
    )


class CustomerListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = customer_queryset(request.user)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(phone__icontains=search) | Q(email__icontains=search))
        active = request.query_params.get("active")
        if active == "true":
            queryset = queryset.filter(is_active=True)
        elif active == "false":
            queryset = queryset.filter(is_active=False)
        return Response(CustomerSerializer(queryset.order_by("name")[:100], many=True).data)

    def post(self, request):
        if not request.user.business_id:
            return Response({"detail": "Your account requires a business."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = CustomerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data.get("phone")
        if phone and Customer.objects.filter(business_id=request.user.business_id, phone=phone).exists():
            return Response({"detail": "A customer with this phone number already exists."}, status=status.HTTP_400_BAD_REQUEST)
        customer = serializer.save(business=request.user.business)
        customer = customer_queryset(request.user).get(id=customer.id)
        return Response(CustomerSerializer(customer).data, status=status.HTTP_201_CREATED)


class CustomerExportAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="dukaos-customers.csv"'
        writer = csv.writer(response)
        writer.writerow(["name", "phone", "email", "town", "notes", "is_active", "allow_credit", "credit_limit", "credit_days"])
        for customer in Customer.objects.filter(business=request.user.business).order_by("name"):
            writer.writerow([customer.name, customer.phone or "", customer.email or "", customer.town or "", customer.notes or "", customer.is_active, customer.allow_credit, customer.credit_limit, customer.credit_days])
        return response


class CustomerImportTemplateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="dukaos-customer-import.csv"'
        writer = csv.writer(response)
        writer.writerow(["name", "phone", "email", "town", "notes", "allow_credit", "credit_limit", "credit_days"])
        writer.writerow(["Example Customer", "0712345678", "customer@example.com", "Nairobi", "Wholesale account", "false", "0.00", "30"])
        return response


class CustomerImportAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        if request.user.role not in {"owner", "admin", "manager"}:
            return Response({"detail": "Manager permission required."}, status=status.HTTP_403_FORBIDDEN)
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "Choose a CSV file."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rows = list(csv.DictReader(io.StringIO(upload.read().decode("utf-8-sig"))))
        except (UnicodeDecodeError, csv.Error):
            return Response({"detail": "Upload a valid UTF-8 CSV file."}, status=status.HTTP_400_BAD_REQUEST)
        if len(rows) > 5000:
            return Response({"detail": "A maximum of 5,000 customers can be imported at once."}, status=status.HTTP_400_BAD_REQUEST)
        errors, prepared = [], []
        for number, row in enumerate(rows, start=2):
            name, phone, email = (row.get("name") or "").strip(), (row.get("phone") or "").strip(), (row.get("email") or "").strip()
            if not name:
                errors.append({"row": number, "detail": "Name is required."}); continue
            if not phone and not email:
                errors.append({"row": number, "detail": "Phone or email is required."}); continue
            prepared.append((number, row, name, phone or None, email or None))
        if errors:
            transaction.set_rollback(True)
            return Response({"imported": 0, "updated": 0, "errors": errors}, status=status.HTTP_400_BAD_REQUEST)
        imported = updated = 0
        for number, row, name, phone, email in prepared:
            existing = Customer.objects.filter(business=request.user.business).filter(Q(phone=phone) if phone else Q(email__iexact=email)).first()
            try:
                values = {
                    "name": name, "phone": phone, "email": email,
                    "town": (row.get("town") or "").strip() or None,
                    "notes": (row.get("notes") or "").strip() or None,
                    "allow_credit": str(row.get("allow_credit", "false")).lower() in {"1", "true", "yes"},
                    "credit_limit": Decimal(str(row.get("credit_limit") or "0")),
                    "credit_days": int(row.get("credit_days") or 30),
                }
                if existing:
                    for field, value in values.items(): setattr(existing, field, value)
                    existing.full_clean(); existing.save(); updated += 1
                else:
                    customer = Customer(business=request.user.business, **values); customer.full_clean(); customer.save(); imported += 1
            except Exception as exc:
                transaction.set_rollback(True)
                detail = getattr(exc, "message_dict", None) or str(exc)
                return Response({"imported": 0, "updated": 0, "errors": [{"row": number, "detail": detail}]}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"imported": imported, "updated": updated, "errors": []})


class CRMDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = request.user.business
        now = timezone.now()
        customers = Customer.objects.filter(business=business)
        debt = CustomerDebtTransaction.objects.filter(business=business)
        outstanding = (debt.filter(transaction_type="credit_sale").aggregate(v=Sum("amount"))["v"] or Decimal("0")) - (debt.filter(transaction_type__in=["repayment", "credit_reversal"]).aggregate(v=Sum("amount"))["v"] or Decimal("0"))
        return Response({
            "total_customers": customers.count(), "active_customers": customers.filter(is_active=True).count(),
            "loyalty_members": CustomerLoyaltyAccount.objects.filter(business=business, is_active=True).count(),
            "outstanding_credit": max(outstanding, Decimal("0")),
            "overdue_followups": CustomerActivity.objects.filter(business=business, completed=False, follow_up_at__lt=now).count(),
            "upcoming_followups": CustomerActivity.objects.filter(business=business, completed=False, follow_up_at__gte=now).count(),
            "open_quotations": CustomerQuotation.objects.filter(business=business, status__in=["draft", "sent", "accepted"]).count(),
            "segments": CustomerSegment.objects.filter(business=business, is_active=True).count(),
        })


class QuickCustomerCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not request.user.business_id:
            return Response({"detail": "Your account requires a business."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = QuickCustomerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        phone = (data.get("phone") or "").strip() or None
        if phone:
            existing = Customer.objects.filter(business_id=request.user.business_id, phone=phone).first()
            if existing:
                existing = customer_queryset(request.user).get(id=existing.id)
                return Response(CustomerSerializer(existing).data)
        customer = Customer.objects.create(
            business=request.user.business,
            name=data["name"].strip(),
            phone=phone,
            email=data.get("email") or None,
            town=data.get("town") or None,
        )
        customer = customer_queryset(request.user).get(id=customer.id)
        return Response(CustomerSerializer(customer).data, status=status.HTTP_201_CREATED)


class CustomerDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        customer = customer_queryset(request.user).filter(id=customer_id).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(CustomerSerializer(customer).data)

    def patch(self, request, customer_id):
        customer = Customer.objects.filter(id=customer_id, business_id=request.user.business_id).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = CustomerSerializer(customer, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data.get("phone", customer.phone)
        if phone and Customer.objects.filter(business_id=request.user.business_id, phone=phone).exclude(id=customer.id).exists():
            return Response({"detail": "Another customer already uses this phone number."}, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        refreshed = customer_queryset(request.user).get(id=customer.id)
        return Response(CustomerSerializer(refreshed).data)


class CustomerSalesHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        customer = Customer.objects.filter(id=customer_id, business_id=request.user.business_id).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        queryset = Sale.objects.filter(
            business_id=request.user.business_id,
            customer=customer,
            status="completed",
        ).select_related("branch", "cashier", "customer").prefetch_related(
            "items__product", "items__variant__values__variant_type", "payments",
        ).order_by("-created_at")
        return Response(SaleSerializer(queryset[:100], many=True).data)


class CustomerDebtRepaymentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, customer_id):
        branch = request.user.branch
        if not branch:
            return Response({"detail": "Select or assign a branch before recording repayment."}, status=status.HTTP_400_BAD_REQUEST)
        if branch.business_id != request.user.business_id:
            return Response({"detail": "Invalid repayment branch."}, status=status.HTTP_400_BAD_REQUEST)
        customer = Customer.objects.select_for_update().filter(
            id=customer_id,
            business_id=request.user.business_id,
            is_active=True,
        ).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = DebtRepaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        credit_total = sum(
            CustomerDebtTransaction.objects.filter(
                customer=customer,
                business_id=request.user.business_id,
                transaction_type="credit_sale",
            ).values_list("amount", flat=True),
            Decimal("0"),
        )
        repayment_total = sum(
            CustomerDebtTransaction.objects.filter(
                customer=customer,
                business_id=request.user.business_id,
                transaction_type="repayment",
            ).values_list("amount", flat=True),
            Decimal("0"),
        )
        reversal_total = sum(
            CustomerDebtTransaction.objects.filter(
                customer=customer,
                business_id=request.user.business_id,
                transaction_type="credit_reversal",
            ).values_list("amount", flat=True),
            Decimal("0"),
        )
        outstanding = max(credit_total - repayment_total - reversal_total, Decimal("0"))
        amount = serializer.validated_data["amount"]
        if outstanding <= 0:
            return Response({"detail": "This customer has no outstanding debt."}, status=status.HTTP_400_BAD_REQUEST)
        if amount > outstanding:
            return Response({"detail": f"Repayment cannot exceed outstanding balance of KES {outstanding}."}, status=status.HTTP_400_BAD_REQUEST)

        payment_method = serializer.validated_data["payment_method"]
        reference = (serializer.validated_data.get("reference") or "").strip()
        if payment_method in {"mpesa", "bank"} and not reference:
            return Response({"detail": f"{payment_method.upper()} reference is required."}, status=status.HTTP_400_BAD_REQUEST)

        repayment = CustomerDebtTransaction.objects.create(
            customer=customer,
            business=customer.business,
            branch=branch,
            transaction_type="repayment",
            amount=amount,
            payment_method=payment_method,
            reference=reference or payment_method.upper(),
        )
        post_customer_repayment_to_accounting(repayment=repayment, branch=branch, payment_method=payment_method, created_by=request.user)
        return Response({
            "detail": "Repayment recorded successfully.",
            "transaction_id": repayment.id,
            "amount": str(amount),
            "outstanding_balance": str(outstanding - amount),
        }, status=status.HTTP_201_CREATED)


class CustomerDebtHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        customer = Customer.objects.filter(id=customer_id, business_id=request.user.business_id).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        transactions = CustomerDebtTransaction.objects.filter(
            customer=customer,
            business_id=request.user.business_id,
        ).select_related("sale").order_by("-created_at")
        return Response(CustomerDebtTransactionSerializer(transactions, many=True).data)


class CustomerAgingSummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.business_id:
            return Response({"current": "0.00", "days_1_30": "0.00", "days_31_60": "0.00", "days_61_90": "0.00", "days_90_plus": "0.00", "total_outstanding": "0.00", "overdue_customers": 0})

        customers = Customer.objects.filter(business_id=request.user.business_id).prefetch_related("debt_transactions__sale")
        today = timezone.localdate()
        buckets = {"current": Decimal("0"), "days_1_30": Decimal("0"), "days_31_60": Decimal("0"), "days_61_90": Decimal("0"), "days_90_plus": Decimal("0")}
        overdue_customer_ids = set()

        for customer in customers:
            transactions = list(customer.debt_transactions.all())
            credits = sorted(
                (item for item in transactions if item.transaction_type == "credit_sale"),
                key=lambda item: item.created_at,
            )
            settled_amount = sum(
                (
                    item.amount
                    for item in transactions
                    if item.transaction_type in {"repayment", "credit_reversal"}
                ),
                Decimal("0"),
            )
            for credit in credits:
                if settled_amount >= credit.amount:
                    settled_amount -= credit.amount
                    continue
                remaining = credit.amount - settled_amount
                settled_amount = Decimal("0")
                if not credit.due_date or credit.due_date >= today:
                    buckets["current"] += remaining
                    continue
                overdue_customer_ids.add(customer.id)
                days = (today - credit.due_date).days
                if days <= 30:
                    buckets["days_1_30"] += remaining
                elif days <= 60:
                    buckets["days_31_60"] += remaining
                elif days <= 90:
                    buckets["days_61_90"] += remaining
                else:
                    buckets["days_90_plus"] += remaining

        total_outstanding = sum(buckets.values(), Decimal("0"))
        return Response({**{key: str(value) for key, value in buckets.items()}, "total_outstanding": str(total_outstanding), "overdue_customers": len(overdue_customer_ids)})


class CustomerCreditReminderAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        customer = Customer.objects.filter(id=customer_id, business_id=request.user.business_id).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        reminders = CustomerCreditReminder.objects.filter(
            customer=customer,
            business_id=request.user.business_id,
        ).select_related("sent_by").order_by("-created_at")
        return Response(CreditReminderSerializer(reminders, many=True).data)

    def post(self, request, customer_id):
        customer = Customer.objects.filter(id=customer_id, business_id=request.user.business_id).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = CreateCreditReminderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reminder = CustomerCreditReminder.objects.create(
            customer=customer,
            business=customer.business,
            channel=serializer.validated_data["channel"],
            message=serializer.validated_data["message"],
            sent_by=request.user,
        )
        return Response(CreditReminderSerializer(reminder).data, status=status.HTTP_201_CREATED)


class CustomerCreditOverrideAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, customer_id):
        customer = Customer.objects.filter(
            id=customer_id,
            business_id=request.user.business_id,
            is_active=True,
        ).first()
        if not customer:
            return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.role not in {"owner", "manager"}:
            return Response({"detail": "Manager approval is required."}, status=status.HTTP_403_FORBIDDEN)

        serializer = CreditOverrideRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        transactions = customer.debt_transactions.select_related("sale").all()
        credit_total = sum(
            (
                item.amount
                for item in transactions
                if item.transaction_type == "credit_sale"
            ),
            Decimal("0"),
        )
        repayments = sum(
            (item.amount for item in transactions if item.transaction_type == "repayment"),
            Decimal("0"),
        )
        reversals = sum(
            (item.amount for item in transactions if item.transaction_type == "credit_reversal"),
            Decimal("0"),
        )
        outstanding = max(credit_total - repayments - reversals, Decimal("0"))
        override = CustomerCreditOverride.objects.create(
            customer=customer,
            business=customer.business,
            requested_by=request.user,
            approved_by=request.user,
            reason=serializer.validated_data["reason"],
            outstanding_before=outstanding,
            requested_credit_amount=serializer.validated_data["amount"],
        )
        return Response(
            {"override_id": override.id, "detail": "Credit override approved."},
            status=status.HTTP_201_CREATED,
        )
from decimal import Decimal

from django.db import transaction


# === PHASE 9B CRM API ===

from django.db.models import Max
from django.shortcuts import get_object_or_404

from .models import (
    CustomerActivity,
    CustomerSegment,
    CustomerLoyaltyAccount,
    CustomerLoyaltyTransaction,
    LoyaltyCampaign,
    CustomerQuotation,
    CustomerQuotationItem,
)

from .serializers import (
    CustomerActivitySerializer,
    CustomerSegmentSerializer,
    CustomerLoyaltyAccountSerializer,
    CustomerLoyaltyTransactionSerializer,
    LoyaltyAdjustmentSerializer,
    LoyaltyCampaignSerializer,
    CustomerQuotationSerializer,
)


CRM_MANAGEMENT_ROLES = {
    "owner",
    "admin",
    "manager",
}

CRM_USER_ROLES = {
    "owner",
    "admin",
    "manager",
    "accountant",
    "cashier",
    "salesperson",
}


def crm_business_required(request):
    return bool(getattr(request.user, "business_id", None))


def crm_customer_for_user(request, customer_id):
    return get_object_or_404(
        Customer,
        id=customer_id,
        business_id=request.user.business_id,
    )


class CustomerActivityAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        if not crm_business_required(request):
            return Response(
                {"detail": "Your account requires a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        customer = crm_customer_for_user(request, customer_id)

        queryset = CustomerActivity.objects.filter(
            business_id=request.user.business_id,
            customer=customer,
        ).select_related(
            "branch",
            "created_by",
        )

        return Response(
            CustomerActivitySerializer(
                queryset[:200],
                many=True,
            ).data
        )

    def post(self, request, customer_id):
        if request.user.role not in CRM_USER_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not crm_business_required(request):
            return Response(
                {"detail": "Your account requires a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        customer = crm_customer_for_user(request, customer_id)

        serializer = CustomerActivitySerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        branch = serializer.validated_data.get("branch")

        if (
            branch
            and branch.business_id != request.user.business_id
        ):
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        activity = serializer.save(
            customer=customer,
            business_id=request.user.business_id,
            created_by=request.user,
        )

        return Response(
            CustomerActivitySerializer(activity).data,
            status=status.HTTP_201_CREATED,
        )


class CustomerActivityDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, customer_id, activity_id):
        if request.user.role not in CRM_USER_ROLES:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        activity = get_object_or_404(
            CustomerActivity, id=activity_id, customer_id=customer_id,
            business_id=request.user.business_id,
        )
        serializer = CustomerActivitySerializer(activity, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(CustomerActivitySerializer(updated).data)


class CustomerCommunicationAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, customer_id):
        if request.user.role not in CRM_USER_ROLES:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        customer = crm_customer_for_user(request, customer_id)
        channel = str(request.data.get("channel") or "").lower()
        subject = str(request.data.get("subject") or "").strip()
        message = str(request.data.get("message") or "").strip()
        if channel not in {"email", "sms", "whatsapp", "call"} or not message:
            return Response({"detail": "Choose a channel and enter a message."}, status=status.HTTP_400_BAD_REQUEST)
        delivery_status = "recorded"
        if channel == "email":
            if not customer.email:
                return Response({"detail": "This customer has no email address."}, status=status.HTTP_400_BAD_REQUEST)
            send_mail(subject or f"Message from {request.user.business.name}", message, getattr(settings, "DEFAULT_FROM_EMAIL", None), [customer.email], fail_silently=False)
            delivery_status = "sent"
        elif channel in {"sms", "whatsapp"} and not customer.phone:
            return Response({"detail": "This customer has no phone number."}, status=status.HTTP_400_BAD_REQUEST)
        activity = CustomerActivity.objects.create(
            customer=customer, business=request.user.business, branch=request.user.branch,
            activity_type=channel, subject=subject or f"{channel.title()} communication",
            description=message, completed=True, created_by=request.user,
        )
        return Response({"status": delivery_status, "activity": CustomerActivitySerializer(activity).data}, status=status.HTTP_201_CREATED)


class CustomerSegmentListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not crm_business_required(request):
            return Response([])

        queryset = CustomerSegment.objects.filter(
            business_id=request.user.business_id
        ).prefetch_related("customers")

        return Response(
            CustomerSegmentSerializer(
                queryset,
                many=True,
            ).data
        )

    def post(self, request):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = CustomerSegmentSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        customer_ids = [
            customer.id
            for customer in serializer.validated_data.get(
                "customers",
                [],
            )
        ]

        if customer_ids:
            valid_count = Customer.objects.filter(
                business_id=request.user.business_id,
                id__in=customer_ids,
            ).count()

            if valid_count != len(set(customer_ids)):
                return Response(
                    {
                        "detail":
                        "One or more customers belong to another business."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        segment = serializer.save(
            business_id=request.user.business_id,
            created_by=request.user,
        )

        return Response(
            CustomerSegmentSerializer(segment).data,
            status=status.HTTP_201_CREATED,
        )


class CustomerSegmentDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, segment_id):
        return get_object_or_404(
            CustomerSegment,
            id=segment_id,
            business_id=request.user.business_id,
        )

    def patch(self, request, segment_id):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        segment = self.get_object(request, segment_id)

        serializer = CustomerSegmentSerializer(
            segment,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        customer_ids = [
            customer.id
            for customer in serializer.validated_data.get(
                "customers",
                [],
            )
        ]

        if customer_ids:
            valid_count = Customer.objects.filter(
                business_id=request.user.business_id,
                id__in=customer_ids,
            ).count()

            if valid_count != len(set(customer_ids)):
                return Response(
                    {
                        "detail":
                        "One or more customers belong to another business."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer.save()

        return Response(serializer.data)

    def delete(self, request, segment_id):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        segment = self.get_object(request, segment_id)
        segment.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


class LoyaltyProgramSettingsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not crm_business_required(request):
            return Response(
                {
                    "detail":
                    "Your account requires a business."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        from .loyalty_services import (
            loyalty_rules_payload,
        )

        return Response(
            loyalty_rules_payload(
                request.user.business
            )
        )
    @transaction.atomic
    def patch(self, request):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not crm_business_required(request):
            return Response(
                {
                    "detail":
                    "Your account requires a business."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        from decimal import (
            Decimal,
            InvalidOperation,
        )

        from businesses.models import (
            BusinessSettings,
        )

        from .loyalty_services import (
            loyalty_rules_payload,
        )

        settings, _ = (
            BusinessSettings.objects
            .select_for_update()
            .get_or_create(
                business=request.user.business,
            )
        )

        if "enabled" in request.data:
            value = request.data.get(
                "enabled"
            )

            if not isinstance(value, bool):
                return Response(
                    {
                        "detail":
                        "enabled must be true or false."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_enabled = value

        if "spend_per_point" in request.data:
            try:
                value = Decimal(
                    str(
                        request.data.get(
                            "spend_per_point"
                        )
                    )
                )
            except (
                InvalidOperation,
                TypeError,
                ValueError,
            ):
                return Response(
                    {
                        "detail":
                        "spend_per_point must be "
                        "a valid amount."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if value <= Decimal("0"):
                return Response(
                    {
                        "detail":
                        "spend_per_point must be "
                        "greater than zero."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_spend_per_point = value

        if "minimum_sale_amount" in request.data:
            try:
                value = Decimal(
                    str(
                        request.data.get(
                            "minimum_sale_amount"
                        )
                    )
                )
            except (
                InvalidOperation,
                TypeError,
                ValueError,
            ):
                return Response(
                    {
                        "detail":
                        "minimum_sale_amount must "
                        "be a valid amount."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if value < Decimal("0"):
                return Response(
                    {
                        "detail":
                        "minimum_sale_amount cannot "
                        "be negative."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_minimum_sale_amount = (
                value
            )

        if "points_expiry_days" in request.data:
            try:
                value = int(
                    request.data.get(
                        "points_expiry_days"
                    )
                )
            except (
                TypeError,
                ValueError,
            ):
                return Response(
                    {
                        "detail":
                        "points_expiry_days must "
                        "be a whole number."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if value < 0:
                return Response(
                    {
                        "detail":
                        "points_expiry_days cannot "
                        "be negative."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_points_expiry_days = (
                value
            )

        if "value_per_point" in request.data:
            try:
                value = Decimal(
                    str(
                        request.data.get(
                            "value_per_point"
                        )
                    )
                )
            except (
                InvalidOperation,
                TypeError,
                ValueError,
            ):
                return Response(
                    {
                        "detail":
                        "value_per_point must be "
                        "a valid amount."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if value <= Decimal("0"):
                return Response(
                    {
                        "detail":
                        "value_per_point must be "
                        "greater than zero."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_value_per_point = value

        if "minimum_redemption_points" in request.data:
            try:
                value = int(
                    request.data.get(
                        "minimum_redemption_points"
                    )
                )
            except (
                TypeError,
                ValueError,
            ):
                return Response(
                    {
                        "detail":
                        "minimum_redemption_points "
                        "must be an integer."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if value < 1:
                return Response(
                    {
                        "detail":
                        "minimum_redemption_points "
                        "must be at least 1."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_minimum_redemption_points = value

        if "max_redemption_percent" in request.data:
            try:
                value = Decimal(
                    str(
                        request.data.get(
                            "max_redemption_percent"
                        )
                    )
                )
            except (
                InvalidOperation,
                TypeError,
                ValueError,
            ):
                return Response(
                    {
                        "detail":
                        "max_redemption_percent "
                        "must be a valid percentage."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if (
                value <= Decimal("0")
                or value > Decimal("100")
            ):
                return Response(
                    {
                        "detail":
                        "max_redemption_percent must "
                        "be greater than 0 and at most 100."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            settings.loyalty_max_redemption_percent = value

        settings.save()

        return Response(
            loyalty_rules_payload(
                request.user.business
            )
        )


class LoyaltyCampaignListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        campaigns = LoyaltyCampaign.objects.filter(business=request.user.business).select_related("branch")
        return Response(LoyaltyCampaignSerializer(campaigns, many=True).data)

    def post(self, request):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = LoyaltyCampaignSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        campaign = serializer.save(business=request.user.business)
        return Response(LoyaltyCampaignSerializer(campaign).data, status=status.HTTP_201_CREATED)


class LoyaltyCampaignDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, campaign_id):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        campaign = get_object_or_404(LoyaltyCampaign, id=campaign_id, business=request.user.business)
        serializer = LoyaltyCampaignSerializer(campaign, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return Response(LoyaltyCampaignSerializer(serializer.save()).data)

    def delete(self, request, campaign_id):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        get_object_or_404(LoyaltyCampaign, id=campaign_id, business=request.user.business).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerLoyaltyAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        if not crm_business_required(request):
            return Response(
                {"detail": "Your account requires a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        customer = crm_customer_for_user(request, customer_id)

        account, _ = CustomerLoyaltyAccount.objects.get_or_create(
            customer=customer,
            defaults={
                "business_id": request.user.business_id,
            },
        )

        return Response(
            CustomerLoyaltyAccountSerializer(account).data
        )


class CustomerLoyaltyAdjustmentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, customer_id):
        if request.user.role not in CRM_MANAGEMENT_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        customer = crm_customer_for_user(request, customer_id)

        serializer = LoyaltyAdjustmentSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        points = serializer.validated_data["points"]
        notes = serializer.validated_data.get("notes", "")

        account, _ = (
            CustomerLoyaltyAccount.objects
            .select_for_update()
            .get_or_create(
                customer=customer,
                defaults={
                    "business_id": request.user.business_id,
                },
            )
        )

        new_balance = account.points_balance + points

        if new_balance < 0:
            return Response(
                {
                    "detail":
                    "This adjustment would make the points balance negative."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        account.points_balance = new_balance

        if points > 0:
            account.lifetime_points_earned += points
        else:
            account.lifetime_points_redeemed += abs(points)

        account.save(
            update_fields=[
                "points_balance",
                "lifetime_points_earned",
                "lifetime_points_redeemed",
                "updated_at",
            ]
        )

        CustomerLoyaltyTransaction.objects.create(
            account=account,
            business_id=request.user.business_id,
            transaction_type="adjustment",
            points=points,
            balance_after=new_balance,
            notes=notes,
            created_by=request.user,
        )

        return Response(
            CustomerLoyaltyAccountSerializer(account).data
        )


class CustomerQuotationListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not crm_business_required(request):
            return Response([])

        queryset = (
            CustomerQuotation.objects
            .filter(
                business_id=request.user.business_id
            )
            .select_related(
                "customer",
                "branch",
                "converted_sale",
            )
            .prefetch_related(
                "items",
                "items__product",
            )
        )

        customer_id = request.query_params.get("customer")
        quote_status = request.query_params.get("status")

        if customer_id:
            queryset = queryset.filter(
                customer_id=customer_id
            )

        if quote_status:
            queryset = queryset.filter(
                status=quote_status
            )

        return Response(
            CustomerQuotationSerializer(
                queryset[:200],
                many=True,
            ).data
        )

    @transaction.atomic
    def post(self, request):
        if request.user.role not in CRM_USER_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not crm_business_required(request):
            return Response(
                {"detail": "Your account requires a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = CustomerQuotationSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        customer = serializer.validated_data["customer"]
        branch = serializer.validated_data["branch"]
        items_data = serializer.validated_data.pop(
            "items",
            [],
        )

        if customer.business_id != request.user.business_id:
            return Response(
                {"detail": "Invalid customer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if branch.business_id != request.user.business_id:
            return Response(
                {"detail": "Invalid branch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        latest_id = (
            CustomerQuotation.objects
            .filter(
                business_id=request.user.business_id
            )
            .aggregate(max_id=Max("id"))
            .get("max_id")
            or 0
        )

        quotation_number = (
            f"QT-{timezone.localdate():%Y%m%d}-{latest_id + 1:06d}"
        )

        quotation = serializer.save(
            business_id=request.user.business_id,
            quotation_number=quotation_number,
            created_by=request.user,
        )

        subtotal = Decimal("0")
        discount_total = Decimal("0")
        tax_total = Decimal("0")

        for item_data in items_data:
            product = item_data["product"]

            if product.business_id != request.user.business_id:
                raise serializers.ValidationError(
                    {
                        "items":
                        "A product belongs to another business."
                    }
                )

            quantity = item_data["quantity"]
            unit_price = item_data["unit_price"]
            discount = item_data.get(
                "discount_amount",
                Decimal("0"),
            )
            tax = item_data.get(
                "tax_amount",
                Decimal("0"),
            )

            base = quantity * unit_price

            if discount < 0 or tax < 0:
                raise serializers.ValidationError(
                    {
                        "items":
                        "Discount and tax cannot be negative."
                    }
                )

            if discount > base:
                raise serializers.ValidationError(
                    {
                        "items":
                        "Discount cannot exceed the line value."
                    }
                )

            line_total = base - discount + tax

            CustomerQuotationItem.objects.create(
                quotation=quotation,
                line_total=line_total,
                **item_data,
            )

            subtotal += base
            discount_total += discount
            tax_total += tax

        quotation.subtotal = subtotal
        quotation.discount_total = discount_total
        quotation.tax_total = tax_total
        quotation.total = (
            subtotal
            - discount_total
            + tax_total
        )

        quotation.save(
            update_fields=[
                "subtotal",
                "discount_total",
                "tax_total",
                "total",
                "updated_at",
            ]
        )

        return Response(
            CustomerQuotationSerializer(quotation).data,
            status=status.HTTP_201_CREATED,
        )


class CustomerQuotationDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, quotation_id):
        return get_object_or_404(
            CustomerQuotation.objects
            .select_related(
                "customer",
                "branch",
                "converted_sale",
            )
            .prefetch_related(
                "items",
                "items__product",
            ),
            id=quotation_id,
            business_id=request.user.business_id,
        )

    def get(self, request, quotation_id):
        quotation = self.get_object(
            request,
            quotation_id,
        )

        return Response(
            CustomerQuotationSerializer(
                quotation
            ).data
        )

    def patch(self, request, quotation_id):
        if request.user.role not in CRM_USER_ROLES:
            return Response(
                {"detail": "Permission denied."},
                status=status.HTTP_403_FORBIDDEN,
            )

        quotation = self.get_object(
            request,
            quotation_id,
        )

        if quotation.status in {
            "converted",
            "cancelled",
        }:
            return Response(
                {
                    "detail":
                    "Converted or cancelled quotations cannot be edited."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed_fields = {
            "status",
            "valid_until",
            "notes",
            "terms",
        }

        payload = {
            key: value
            for key, value in request.data.items()
            if key in allowed_fields
        }

        serializer = CustomerQuotationSerializer(
            quotation,
            data=payload,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data)


class CustomerQuotationConvertAPIView(APIView):
    """
    Link an accepted quotation to an already completed POS sale.

    Important:
    - This endpoint does NOT create or complete a sale.
    - The hardened POS flow remains responsible for stock, shifts,
      discounts, price overrides and payments.
    - A quotation is marked converted only after the sale is completed.
    """

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, quotation_id):
        if request.user.role not in {
            "owner",
            "manager",
            "cashier",
        }:
            return Response(
                {"detail": "Your role cannot convert quotations through POS."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not crm_business_required(request):
            return Response(
                {"detail": "Your account requires a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        quotation = (
            CustomerQuotation.objects
            .select_for_update()
            .select_related(
                "customer",
                "branch",
                "converted_sale",
            )
            .filter(
                id=quotation_id,
                business_id=request.user.business_id,
            )
            .first()
        )

        if not quotation:
            return Response(
                {"detail": "Quotation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        sale_id = request.data.get("sale_id")

        try:
            sale_id = int(sale_id)
        except (TypeError, ValueError):
            return Response(
                {"detail": "A valid completed sale is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Idempotent retry after a successful conversion.
        if quotation.status == "converted":
            if quotation.converted_sale_id == sale_id:
                return Response(
                    CustomerQuotationSerializer(quotation).data,
                    status=status.HTTP_200_OK,
                )

            return Response(
                {
                    "detail":
                    "This quotation has already been converted to another sale."
                },
                status=status.HTTP_409_CONFLICT,
            )

        if quotation.converted_sale_id:
            if quotation.converted_sale_id == sale_id:
                quotation.status = "converted"
                quotation.save(
                    update_fields=[
                        "status",
                        "updated_at",
                    ]
                )

                return Response(
                    CustomerQuotationSerializer(quotation).data
                )

            return Response(
                {
                    "detail":
                    "This quotation is already linked to another sale."
                },
                status=status.HTTP_409_CONFLICT,
            )

        if quotation.status != "accepted":
            return Response(
                {
                    "detail":
                    "Only accepted quotations can be converted to a sale."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            quotation.valid_until
            and quotation.valid_until < timezone.localdate()
        ):
            return Response(
                {
                    "detail":
                    "This quotation has expired and cannot be converted."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        sale = (
            Sale.objects
            .select_related(
                "business",
                "branch",
                "customer",
                "cashier",
            )
            .filter(
                id=sale_id,
                business_id=request.user.business_id,
            )
            .first()
        )

        if not sale:
            return Response(
                {"detail": "Sale not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if sale.status != "completed":
            return Response(
                {
                    "detail":
                    "The POS sale must be completed before converting the quotation."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if sale.branch_id != quotation.branch_id:
            return Response(
                {
                    "detail":
                    "Sale branch does not match the quotation branch."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if sale.customer_id != quotation.customer_id:
            return Response(
                {
                    "detail":
                    "Sale customer does not match the quotation customer."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Managers/cashiers may only operate inside their assigned branch.
        if request.user.role in {"manager", "cashier"}:
            if (
                not request.user.branch_id
                or request.user.branch_id != quotation.branch_id
            ):
                return Response(
                    {
                        "detail":
                        "You cannot convert a quotation from another branch."
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        # A cashier cannot attach another cashier's sale.
        if (
            request.user.role == "cashier"
            and sale.cashier_id != request.user.id
        ):
            return Response(
                {
                    "detail":
                    "Cashiers may only convert quotations using their own completed sales."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # Prevent one completed sale from being attached to multiple quotes.
        other_quote = (
            CustomerQuotation.objects
            .filter(
                business_id=request.user.business_id,
                converted_sale_id=sale.id,
            )
            .exclude(id=quotation.id)
            .first()
        )

        if other_quote:
            return Response(
                {
                    "detail":
                    "This sale has already been linked to another quotation."
                },
                status=status.HTTP_409_CONFLICT,
            )

        quotation.converted_sale = sale
        quotation.status = "converted"

        quotation.save(
            update_fields=[
                "converted_sale",
                "status",
                "updated_at",
            ]
        )

        CustomerActivity.objects.create(
            business_id=quotation.business_id,
            branch=quotation.branch,
            customer=quotation.customer,
            activity_type="note",
            subject="Quotation converted to sale",
            description=(
                f"{quotation.quotation_number} was converted "
                f"to completed sale {sale.sale_number}."
            ),
            activity_date=timezone.now(),
            created_by=request.user,
        )

        quotation.refresh_from_db()

        return Response(
            CustomerQuotationSerializer(quotation).data,
            status=status.HTTP_200_OK,
        )



class CustomerCRMOverviewAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        customer = crm_customer_for_user(
            request,
            customer_id,
        )

        activities = CustomerActivity.objects.filter(
            business_id=request.user.business_id,
            customer=customer,
        ).select_related(
            "branch",
            "created_by",
        )[:25]

        quotations = (
            CustomerQuotation.objects
            .filter(
                business_id=request.user.business_id,
                customer=customer,
            )
            .select_related(
                "customer",
                "branch",
            )
            .prefetch_related(
                "items",
                "items__product",
            )[:20]
        )

        loyalty, _ = (
            CustomerLoyaltyAccount.objects
            .get_or_create(
                customer=customer,
                defaults={
                    "business_id":
                    request.user.business_id,
                },
            )
        )

        segments = CustomerSegment.objects.filter(
            business_id=request.user.business_id,
            customers=customer,
            is_active=True,
        )

        return Response(
            {
                "customer_id": customer.id,
                "activities":
                    CustomerActivitySerializer(
                        activities,
                        many=True,
                    ).data,
                "segments":
                    CustomerSegmentSerializer(
                        segments,
                        many=True,
                    ).data,
                "loyalty":
                    CustomerLoyaltyAccountSerializer(
                        loyalty
                    ).data,
                "quotations":
                    CustomerQuotationSerializer(
                        quotations,
                        many=True,
                    ).data,
            }
        )
