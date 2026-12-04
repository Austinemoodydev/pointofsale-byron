import base64
import uuid
from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.db import models
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum, Count, Q

from accounting.services import (
    post_bounced_cheque,
    post_payment_settlement,
    post_customer_refund_to_accounting,
    post_sale_return_to_accounting,
    post_sale_to_accounting,
)

from .models import Sale, SaleItem, SalePayment, PaymentSettlement, PaymentAuditLog, SaleReturn, SaleReturnItem, RefundPayment, SalesExchange, ReturnPolicy, SalesReturnAuditLog, CashierClosing, CashierShift, CashDrawerMovement, BranchBusinessDay, BranchBusinessDayAuditLog, MpesaConfiguration, MpesaReconciliation, MpesaSTKRequest, OfflineSaleSyncReview, PaymentMethod, SaleDiscountApproval, SalePriceOverrideApproval, SalePaymentOverrideApproval, Promotion
from inventory.services import record_stock_transaction
from customers.models import CustomerCreditOverride, CustomerDebtTransaction
from rest_framework.exceptions import ValidationError as DRFValidationError


MONEY_PLACES = Decimal("0.01")
MAX_SPLIT_PAYMENTS = 10


def money(value):
    """Normalize all tender arithmetic to the currency's two decimal places."""
    return Decimal(str(value)).quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)


def get_effective_payment_methods(*, business, branch):
    """Resolve business defaults with branch-specific methods taking priority."""
    rows = (
        PaymentMethod.objects.filter(business=business)
        .filter(Q(branch__isnull=True) | Q(branch=branch))
        .order_by("method_type", "-branch_id")
    )
    resolved = {}
    for method in rows:
        existing = resolved.get(method.method_type)
        if existing is None or method.branch_id == branch.id:
            resolved[method.method_type] = method
    return list(resolved.values())


def get_enabled_payment_method_types(*, business, branch):
    return {
        method.method_type
        for method in get_effective_payment_methods(
            business=business,
            branch=branch,
        )
        if method.is_active
    }


def validate_payment_method_enabled(*, business, branch, payment_method):
    method = next((item for item in get_effective_payment_methods(business=business, branch=branch) if item.method_type == payment_method and item.is_active), None)
    if method is None:
        raise ValidationError(
            f"{payment_method.replace('_', ' ').title()} "
            "payment is disabled for this branch."
        )
    return method


def validate_payment_reference_unique(*, sale, payment_method, reference):
    reference = str(reference or "").strip()
    if not reference or payment_method not in {"mpesa", "bank", "card", "cheque"}:
        return
    if SalePayment.objects.filter(
        sale__business=sale.business,
        payment_method=payment_method,
        reference__iexact=reference,
    ).exclude(sale=sale).exists():
        raise ValidationError("This payment reference has already been used.")


def validate_duplicate_references(payments):
    seen = set()
    for payment in payments:
        method = str(payment.get("payment_method", "")).lower()
        reference = str(payment.get("reference", "") or "").strip().lower()
        if not reference:
            continue
        key = (method, reference)
        if key in seen:
            raise ValidationError("Duplicate payment reference in split payment.")
        seen.add(key)


def validate_manual_payment_permission(*, user, payment_method, payment_details):
    entry_mode = str((payment_details or {}).get("entry_mode", "")).strip().lower()
    if payment_method == "mpesa" and entry_mode == "manual" and getattr(user, "role", "") not in {"owner", "manager"}:
        raise ValidationError("Manager approval is required for manual M-PESA entry.")


def audit_sale_payment(*, payment, actor, manual_reference=False):
    safe_details = {
        "payment_method": payment.payment_method,
        "amount": str(payment.amount),
        "reference": payment.reference or "",
    }
    PaymentAuditLog.objects.get_or_create(
        payment=payment,
        action="payment_completed",
        defaults={"business": payment.sale.business, "branch": payment.sale.branch, "sale": payment.sale, "actor": actor, "details": safe_details},
    )
    if manual_reference:
        PaymentAuditLog.objects.get_or_create(
            payment=payment,
            action="manual_reference",
            defaults={"business": payment.sale.business, "branch": payment.sale.branch, "sale": payment.sale, "actor": actor, "details": safe_details},
        )


def get_remaining_refundable_amount(*, sale):
    original_paid = sum((payment.amount for payment in sale.payments.all()), Decimal("0.00"))
    already_refunded = RefundPayment.objects.filter(
        sale_return__sale=sale,
        sale_return__status="completed",
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return money(original_paid - already_refunded)


def requires_refund_method_override(*, sale, refund_method):
    return refund_method not in set(sale.payments.values_list("payment_method", flat=True))


def validate_refund_security(*, sale, refund_total, refund_method, user):
    refund_total = money(refund_total)
    if refund_total <= Decimal("0.00"):
        raise ValidationError("Refund amount must be greater than zero.")
    if refund_total > get_remaining_refundable_amount(sale=sale):
        raise ValidationError("Refund exceeds the remaining refundable amount.")
    if requires_refund_method_override(sale=sale, refund_method=refund_method) and getattr(user, "role", "") not in {"owner", "manager"}:
        raise ValidationError("Manager approval is required to refund using a different payment method.")
    if refund_method == "cash":
        if sale.branch_id != getattr(user, "branch_id", None):
            raise ValidationError("Cash refund must be processed in the sale branch.")
        if not CashierShift.objects.filter(
            business=sale.business,
            branch=sale.branch,
            cashier=user,
            shift_date=timezone.localdate(),
            status="open",
        ).exists():
            raise ValidationError("Open your cashier shift before processing a cash refund.")


def get_sale_received_amount(sale):
    return (
        sale.payments.aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )


def get_sale_outstanding_amount(sale):
    outstanding = Decimal(str(sale.total)) - get_sale_received_amount(sale)
    return max(outstanding, Decimal("0.00"))


def ensure_sale_has_no_received_payment(sale, *, action):
    if sale.payments.exists():
        raise ValidationError(
            f"Cannot {action} a sale after payment has been received."
        )


def calculate_discount_request_summary(*, sale, discounts):
    items = {item.id: item for item in sale.items.all()}
    subtotal = Decimal("0.00")
    discount_total = Decimal("0.00")
    for data in discounts:
        item = items.get(data["item_id"])
        if not item:
            raise ValidationError("Sale item does not belong to this sale.")
        gross = (
            Decimal(str(item.quantity)) * Decimal(str(item.unit_price))
        ).quantize(Decimal("0.01"))
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        subtotal += gross
        discount_total += amount
    percentage = (
        Decimal("0.00")
        if subtotal <= 0
        else (discount_total / subtotal * Decimal("100")).quantize(Decimal("0.01"))
    )
    return {
        "subtotal": subtotal,
        "discount_amount": discount_total,
        "percentage": percentage,
    }


@transaction.atomic
def request_sale_discount_approval(*, sale, discounts, requested_by, reason):
    sale = Sale.objects.select_for_update().prefetch_related("items", "payments").get(pk=sale.pk)
    if sale.status != "draft":
        raise ValidationError("Discount approval is only available for draft sales.")
    if sale.is_held:
        raise ValidationError("Resume the held sale before requesting discount approval.")
    ensure_sale_has_no_received_payment(sale, action="change discounts on")
    if requested_by.business_id != sale.business_id or requested_by.branch_id != sale.branch_id:
        raise ValidationError("You do not have access to this sale.")
    reason = str(reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Enter a reason of at least 3 characters.")
    summary = calculate_discount_request_summary(sale=sale, discounts=discounts)
    from accounts.permissions import get_discount_policy
    policy = get_discount_policy(requested_by)
    if policy["unlimited"]:
        raise ValidationError("This account does not require discount approval.")
    if policy["allowed"] and summary["percentage"] <= policy["max_percentage"]:
        raise ValidationError("This discount is already within your allowed limit.")
    SaleDiscountApproval.objects.filter(
        sale=sale, requested_by=requested_by, status="pending",
    ).update(status="cancelled")
    return SaleDiscountApproval.objects.create(
        business=sale.business,
        branch=sale.branch,
        sale=sale,
        requested_by=requested_by,
        requested_percentage=summary["percentage"],
        requested_discount_amount=summary["discount_amount"],
        reason=reason,
    )


@transaction.atomic
def review_sale_discount_approval(*, approval, reviewed_by, decision, note=""):
    approval = SaleDiscountApproval.objects.select_for_update().select_related(
        "sale", "requested_by",
    ).get(pk=approval.pk)
    if reviewed_by.role not in {"owner", "manager"}:
        raise ValidationError("Only a manager or owner can review discount approvals.")
    if reviewed_by.business_id != approval.business_id:
        raise ValidationError("You do not have access to this approval.")
    if reviewed_by.role == "manager" and reviewed_by.branch_id != approval.branch_id:
        raise ValidationError("Managers can only approve discounts for their branch.")
    if approval.status != "pending":
        raise ValidationError("This discount approval has already been reviewed.")
    if decision not in {"approved", "rejected"}:
        raise ValidationError("Decision must be approved or rejected.")
    approval.status = decision
    approval.review_note = str(note or "").strip()
    if decision == "approved":
        approval.approved_by = reviewed_by
        approval.approved_at = timezone.now()
    approval.save(update_fields=[
        "status", "approved_by", "approved_at", "review_note", "updated_at",
    ])
    return approval


def get_mpesa_callback_url(config):
    if not settings.DUKAOS_PUBLIC_API_URL:
        raise ValidationError("DukaOS public API URL is not configured.")
    return (
        f"{settings.DUKAOS_PUBLIC_API_URL}"
        f"/api/v1/sales/mpesa/callback/{config.callback_token}/"
    )


def test_mpesa_connection(config):
    base_url = (
        "https://sandbox.safaricom.co.ke"
        if config.environment == "sandbox"
        else "https://api.safaricom.co.ke"
    )
    credentials = f"{config.consumer_key}:{config.consumer_secret}"
    encoded = base64.b64encode(credentials.encode()).decode()

    response = requests.get(
        f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
        headers={"Authorization": f"Basic {encoded}"},
        timeout=20,
    )
    if response.status_code != 200:
        raise ValidationError("M-PESA credentials could not be verified.")

    data = response.json()
    if not data.get("access_token"):
        raise ValidationError("Daraja did not return an access token.")

    return {
        "success": True,
        "environment": config.environment,
        "shortcode": config.shortcode,
        "account_type": config.account_type,
    }


def normalize_mpesa_phone(phone):
    phone = str(phone).strip().replace(" ", "")
    if phone.startswith("+254"):
        return phone[1:]
    if phone.startswith("0"):
        return "254" + phone[1:]
    if phone.startswith("254"):
        return phone
    raise ValidationError("Enter a valid Kenyan M-PESA phone number.")


def send_mpesa_test_stk(config, phone_number, amount=1):
    if config.environment != "sandbox":
        raise ValidationError(
            "Test STK Push is only allowed for sandbox configurations."
        )

    phone = normalize_mpesa_phone(phone_number)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{config.shortcode}{config.passkey}{timestamp}".encode()
    ).decode()
    base_url = "https://sandbox.safaricom.co.ke"
    credentials = f"{config.consumer_key}:{config.consumer_secret}"
    encoded = base64.b64encode(credentials.encode()).decode()

    token_response = requests.get(
        f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
        headers={"Authorization": f"Basic {encoded}"},
        timeout=20,
    )
    if token_response.status_code != 200:
        raise ValidationError("Could not authenticate with Daraja.")

    access_token = token_response.json().get("access_token")
    if not access_token:
        raise ValidationError("Daraja access token was not returned.")

    callback_url = get_mpesa_callback_url(config)
    payload = {
        "BusinessShortCode": config.shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": config.shortcode,
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": "DUKAOS-TEST",
        "TransactionDesc": "DukaOS STK Test",
    }
    response = requests.post(
        f"{base_url}/mpesa/stkpush/v1/processrequest",
        json=payload,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        timeout=30,
    )
    data = response.json()
    if response.status_code >= 400:
        raise ValidationError(data.get("errorMessage", "STK Push request failed."))
    return data


def get_mpesa_configuration(*, business, branch=None, environment=None):
    """
    Resolve an active default M-PESA configuration, preferring the branch
    configuration and falling back to the business-wide configuration.
    """
    if branch is not None and branch.business_id != business.id:
        raise ValidationError("Branch does not belong to this business.")

    filters = {
        "business": business,
        "is_active": True,
        "is_default": True,
    }
    if environment:
        filters["environment"] = environment

    if branch is not None:
        branch_config = MpesaConfiguration.objects.filter(
            **filters,
            branch=branch,
        ).first()
        if branch_config:
            return branch_config

    business_config = MpesaConfiguration.objects.filter(
        **filters,
        branch__isnull=True,
    ).first()
    if business_config:
        return business_config

    raise ValidationError("M-PESA is not configured for this business or branch.")


def get_stk_mpesa_configuration(*, business, branch=None):
    config = get_mpesa_configuration(business=business, branch=branch)

    if config.environment == "production" and not config.production_activated_at:
        raise ValidationError("Production M-PESA has not been activated by the business owner.")

    if not config.shortcode:
        raise ValidationError("M-PESA shortcode is missing.")
    if not config.consumer_key:
        raise ValidationError("M-PESA Consumer Key is missing.")
    if not config.consumer_secret:
        raise ValidationError("M-PESA Consumer Secret is missing.")
    if not config.passkey:
        raise ValidationError("M-PESA STK passkey is missing.")

    return config


def ensure_business_day_open(*, business, branch, business_date=None):
    business_date = business_date or timezone.localdate()
    if BranchBusinessDay.objects.filter(
        business=business,
        branch=branch,
        business_date=business_date,
        status="closed",
    ).exists():
        raise ValidationError("This business day has already been closed.")


@transaction.atomic
def close_branch_business_day(*, business, branch, user, business_date, note=""):
    if user.role not in ["owner", "manager"]:
        raise ValidationError("Manager authorization required.")

    closings = CashierClosing.objects.select_for_update().filter(
        business=business,
        branch=branch,
        closing_date=business_date,
        status="closed",
    )
    if not closings.exists():
        raise ValidationError("No cashier closings found for this date.")
    if closings.filter(approval_status="pending").exists():
        raise ValidationError("All cashier closings must be reviewed first.")
    if closings.filter(approval_status="rejected").exists():
        raise ValidationError("Rejected cashier closings must be resolved first.")
    if CashierShift.objects.select_for_update().filter(
        business=business,
        branch=branch,
        shift_date=business_date,
        status="open",
    ).exists():
        raise ValidationError("All cashier shifts must be closed first.")

    day, _ = BranchBusinessDay.objects.select_for_update().get_or_create(
        business=business,
        branch=branch,
        business_date=business_date,
    )
    if day.status == "closed":
        raise ValidationError("Business day already signed off.")
    day.status = "closed"
    day.signed_off_by = user
    day.signed_off_at = timezone.now()
    day.note = note
    day.save(update_fields=["status", "signed_off_by", "signed_off_at", "note"])
    BranchBusinessDayAuditLog.objects.create(
        business_day=day,
        action="closed",
        performed_by=user,
        reason=note,
    )
    return day


@transaction.atomic
def reopen_branch_business_day(*, business, branch, user, business_date, reason):
    if user.role != "owner":
        raise ValidationError("Only the business owner can reopen a closed day.")

    reason = str(reason or "").strip()
    if not reason:
        raise ValidationError("Reopen reason is required.")

    day = BranchBusinessDay.objects.select_for_update().filter(
        business=business,
        branch=branch,
        business_date=business_date,
    ).first()
    if not day:
        raise ValidationError("Business day not found.")
    if day.status != "closed":
        raise ValidationError("Business day is already open.")

    day.status = "open"
    day.signed_off_by = None
    day.signed_off_at = None
    day.save(update_fields=["status", "signed_off_by", "signed_off_at"])
    BranchBusinessDayAuditLog.objects.create(
        business_day=day,
        action="reopened",
        performed_by=user,
        reason=reason,
    )
    return day


def calculate_cashier_day_summary(*, business, branch, cashier, closing_date):
    sales = Sale.objects.filter(
        business=business,
        branch=branch,
        cashier=cashier,
        status="completed",
        created_at__date=closing_date,
    )
    payments = SalePayment.objects.filter(sale__in=sales)
    cash_refunds = RefundPayment.objects.filter(
        sale_return__business=business,
        sale_return__branch=branch,
        processed_by=cashier,
        payment_method="cash",
        created_at__date=closing_date,
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    movements = CashDrawerMovement.objects.filter(
        business=business,
        branch=branch,
        cashier=cashier,
        shift__shift_date=closing_date,
    ).exclude(approval_status__in=["pending", "rejected"])

    def payment_total(method):
        return (
            payments.filter(payment_method=method).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )

    cash_in = (
        movements.filter(movement_type="cash_in").aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )
    cash_out = (
        movements.filter(
            movement_type__in=["cash_out", "petty_cash"],
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    return {
        "transaction_count": sales.count(),
        "total_sales": sales.aggregate(total=Sum("total"))["total"] or Decimal("0.00"),
        "cash_sales": payment_total("cash"),
        "cash_refunds": cash_refunds,
        "mpesa_sales": payment_total("mpesa"),
        "bank_sales": payment_total("bank"),
        "cash_in": cash_in,
        "cash_out": cash_out,
    }


def calculate_cashier_shift_summary(shift):
    """Return live, shift-bounded cash totals for a cashier register."""
    payment_filters = {
        "sale__business": shift.business,
        "sale__branch": shift.branch,
        "sale__cashier": shift.cashier,
        "sale__status": "completed",
        "created_at__gte": shift.opened_at,
    }
    refund_filters = {
        "sale_return__business": shift.business,
        "sale_return__branch": shift.branch,
        "processed_by": shift.cashier,
        "payment_method": "cash",
        "created_at__gte": shift.opened_at,
    }
    movement_filters = {"created_at__gte": shift.opened_at}
    if shift.closed_at:
        payment_filters["created_at__lte"] = shift.closed_at
        refund_filters["created_at__lte"] = shift.closed_at
        movement_filters["created_at__lte"] = shift.closed_at

    payments = SalePayment.objects.filter(**payment_filters)
    cash_sales = payments.filter(payment_method="cash").aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")
    cash_refunds = RefundPayment.objects.filter(**refund_filters).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")
    movements = shift.drawer_movements.filter(**movement_filters).exclude(
        approval_status__in=["pending", "rejected"],
    )
    cash_in = movements.filter(movement_type="cash_in").aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")
    cash_out = movements.filter(
        movement_type__in=["cash_out", "petty_cash"],
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    expected_cash = shift.opening_float + cash_sales + cash_in - cash_refunds - cash_out
    sales = Sale.objects.filter(
        business=shift.business,
        branch=shift.branch,
        cashier=shift.cashier,
        status="completed",
        created_at__gte=shift.opened_at,
    )
    if shift.closed_at:
        sales = sales.filter(created_at__lte=shift.closed_at)

    def payment_total(method):
        return payments.filter(payment_method=method).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    return {
        "opening_float": shift.opening_float,
        "cash_sales": cash_sales,
        "cash_refunds": cash_refunds,
        "cash_in": cash_in,
        "cash_out": cash_out,
        "expected_cash": expected_cash,
        "mpesa_sales": payment_total("mpesa"),
        "bank_sales": payment_total("bank"),
        "total_sales": sales.aggregate(total=Sum("total"))["total"] or Decimal("0.00"),
        "transaction_count": sales.count(),
    }


@transaction.atomic
def reconcile_mpesa_transaction(
    *,
    business,
    branch,
    transaction_code,
    amount,
    phone_number=None,
    transaction_time=None,
):
    transaction_code = str(transaction_code or "").strip().upper()
    if not transaction_code:
        raise ValidationError("M-PESA transaction code is required.")

    try:
        amount = Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Invalid M-PESA transaction amount.")
    if amount <= 0:
        raise ValidationError("Invalid M-PESA transaction amount.")

    reconciliation, created = (
        MpesaReconciliation.objects.select_for_update().get_or_create(
            business=business,
            branch=branch,
            transaction_code=transaction_code,
            defaults={
                "amount": amount,
                "phone_number": phone_number,
                "transaction_time": transaction_time,
            },
        )
    )
    if not created:
        return reconciliation

    payment = SalePayment.objects.filter(
        sale__business=business,
        sale__branch=branch,
        payment_method="mpesa",
        reference__iexact=transaction_code,
    ).select_related("sale").first()

    if not payment:
        reconciliation.status = "unmatched"
    elif Decimal(str(payment.amount)) != amount:
        reconciliation.payment = payment
        reconciliation.sale = payment.sale
        reconciliation.status = "manual_review"
        reconciliation.note = "M-PESA amount does not match POS payment."
    else:
        reconciliation.payment = payment
        reconciliation.sale = payment.sale
        reconciliation.status = "matched"
        reconciliation.matched_at = timezone.now()
    reconciliation.save()
    return reconciliation


def parse_stk_callback(payload):
    callback = payload.get("Body", {}).get("stkCallback", {})
    if not callback:
        raise ValidationError("Invalid STK callback payload.")

    metadata = {}
    items = callback.get("CallbackMetadata", {}).get("Item", [])
    for item in items:
        name = item.get("Name")
        if name:
            metadata[name] = item.get("Value")

    return {
        "result_code": callback.get("ResultCode"),
        "result_description": callback.get("ResultDesc"),
        "checkout_request_id": callback.get("CheckoutRequestID"),
        "merchant_request_id": callback.get("MerchantRequestID"),
        "amount": metadata.get("Amount"),
        "transaction_code": metadata.get("MpesaReceiptNumber"),
        "phone_number": metadata.get("PhoneNumber"),
        "transaction_date": metadata.get("TransactionDate"),
    }


@transaction.atomic
def register_stk_request(
    *,
    sale,
    config,
    phone_number,
    amount,
    checkout_request_id,
    merchant_request_id=None,
    reservation_reference=None,
    purpose="full_sale",
):
    checkout_request_id = str(checkout_request_id or "").strip()
    if not checkout_request_id:
        raise ValidationError("CheckoutRequestID is required.")

    return MpesaSTKRequest.objects.create(
        business=sale.business,
        branch=sale.branch,
        sale=sale,
        mpesa_configuration=config,
        checkout_request_id=checkout_request_id,
        merchant_request_id=merchant_request_id,
        phone_number=phone_number,
        amount=amount,
        purpose=purpose,
        status="pending",
        expires_at=timezone.now() + timedelta(minutes=2),
        reservation_reference=reservation_reference,
    )


def send_daraja_stk_request(
    *, config, phone, amount, account_reference, description
):
    amount = Decimal(str(amount)).quantize(Decimal("0.01"))
    if amount <= 0:
        raise ValidationError("M-PESA amount must be greater than zero.")

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{config.shortcode}{config.passkey}{timestamp}".encode()
    ).decode()
    base_url = (
        "https://sandbox.safaricom.co.ke"
        if config.environment == "sandbox"
        else "https://api.safaricom.co.ke"
    )
    credentials = f"{config.consumer_key}:{config.consumer_secret}"
    encoded = base64.b64encode(credentials.encode()).decode()
    token_response = requests.get(
        f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
        headers={"Authorization": f"Basic {encoded}"},
        timeout=20,
    )
    if token_response.status_code != 200:
        raise ValidationError("Could not authenticate with Daraja.")
    access_token = token_response.json().get("access_token")
    if not access_token:
        raise ValidationError("Daraja access token was not returned.")

    payload = {
        "BusinessShortCode": config.shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": (
            "CustomerBuyGoodsOnline"
            if config.account_type == "till"
            else "CustomerPayBillOnline"
        ),
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": config.shortcode,
        "PhoneNumber": phone,
        "CallBackURL": get_mpesa_callback_url(config),
        "AccountReference": account_reference,
        "TransactionDesc": description,
    }
    response = requests.post(
        f"{base_url}/mpesa/stkpush/v1/processrequest",
        json=payload,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        timeout=30,
    )
    data = response.json()
    if response.status_code >= 400:
        raise ValidationError(data.get("errorMessage", "STK Push request failed."))
    if not data.get("CheckoutRequestID"):
        raise ValidationError("Daraja did not return a CheckoutRequestID.")
    return data


@transaction.atomic
def reserve_sale_for_mpesa(*, sale):
    """Validate a draft sale and reserve its stock before contacting Daraja."""
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    if sale.status != "draft":
        raise ValidationError("Only draft sales can start an M-PESA payment.")
    if not sale.items.exists():
        raise ValidationError("Cannot pay for a sale with no items.")
    if sale.mpesa_stk_requests.filter(status="pending").exists():
        raise ValidationError("This sale already has a pending M-PESA request.")

    ensure_business_day_open(
        business=sale.business,
        branch=sale.branch,
        business_date=timezone.localtime(sale.created_at).date(),
    )
    from businesses.models import CashPOSSettings
    from inventory.models import Stock, VariantStock

    cash_settings, _ = CashPOSSettings.objects.get_or_create(business=sale.business)
    if cash_settings.require_open_shift and not CashierShift.objects.filter(
        business=sale.business,
        branch=sale.branch,
        cashier=sale.cashier,
        shift_date=timezone.localdate(),
        status="open",
    ).exists():
        raise ValidationError("Open your cashier shift before completing sales.")

    calculate_sale_totals(sale)
    sale.refresh_from_db()
    reference = f"MPESA-RESERVE-{sale.pk}-{uuid.uuid4().hex}"
    items = list(sale.items.select_related("product", "variant"))

    # Lock and validate every stock row before writing any movement.
    for item in items:
        product, variant = item.product, item.variant
        if not product.is_active or product.business_id != sale.business_id:
            raise ValidationError(f"{product.name} is not available for this sale.")
        if variant and (
            variant.product_id != product.id
            or variant.business_id != sale.business_id
            or not variant.is_active
        ):
            raise ValidationError("Sale item variant is invalid or inactive.")
        if not product.track_stock:
            continue
        model = VariantStock if variant else Stock
        filters = {
            "business": sale.business,
            "branch": sale.branch,
            "warehouse__is_default": True,
            "product": product,
        }
        if variant:
            filters["variant"] = variant
        stock = model.objects.select_for_update().filter(**filters).first()
        if not stock or stock.quantity < item.quantity:
            available = stock.quantity if stock else Decimal("0")
            raise ValidationError(
                f"Insufficient stock for {product.name}. Available: {available}, "
                f"Requested: {item.quantity}."
            )

    for item in items:
        if item.product.track_stock:
            record_stock_transaction(
                business=sale.business,
                branch=sale.branch,
                product=item.product,
                variant=item.variant,
                transaction_type="reservation",
                quantity=-item.quantity,
                created_by=sale.cashier,
                reference=reference,
                notes=f"M-PESA reservation for {sale.sale_number}",
            )
    sale.status = "payment_pending"
    sale.save(update_fields=["status", "updated_at"])
    return reference


@transaction.atomic
def release_mpesa_reservation(stk_request):
    """Release a failed/expired reservation once, even under duplicate callbacks."""
    from inventory.models import StockTransaction

    stk_request = MpesaSTKRequest.objects.select_for_update().select_related("sale").get(
        pk=stk_request.pk
    )
    if stk_request.reservation_released:
        return stk_request
    reservations = StockTransaction.objects.filter(
        business=stk_request.business,
        branch=stk_request.branch,
        transaction_type="reservation",
        reference=stk_request.reservation_reference,
    ).select_related("product", "variant", "warehouse")
    for movement in reservations:
        record_stock_transaction(
            business=movement.business,
            branch=movement.branch,
            warehouse=movement.warehouse,
            product=movement.product,
            variant=movement.variant,
            transaction_type="reservation_release",
            quantity=-movement.quantity,
            created_by=stk_request.sale.cashier,
            reference=stk_request.reservation_reference,
            notes=f"Released M-PESA reservation for {stk_request.sale.sale_number}",
        )
    if stk_request.sale.status == "payment_pending":
        stk_request.sale.status = "draft"
        stk_request.sale.save(update_fields=["status", "updated_at"])
    from customers.loyalty_services import release_sale_loyalty_reservation
    release_sale_loyalty_reservation(stk_request.sale)
    stk_request.reservation_released = True
    stk_request.save(update_fields=["reservation_released", "updated_at"])
    return stk_request


@transaction.atomic
def send_split_mpesa_stk_push(*, sale, phone_number, amount):
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    if sale.status != "draft":
        raise ValidationError("Only draft sales can accept a split M-PESA tender.")
    if not sale.items.exists():
        raise ValidationError("Cannot pay for an empty sale.")

    ensure_business_day_open(
        business=sale.business,
        branch=sale.branch,
        business_date=timezone.localtime(sale.created_at).date(),
    )
    validate_payment_method_enabled(
        business=sale.business,
        branch=sale.branch,
        payment_method="mpesa",
    )
    calculate_sale_totals(sale)
    sale.refresh_from_db()
    amount = Decimal(str(amount)).quantize(Decimal("0.01"))
    if amount <= 0:
        raise ValidationError("M-PESA split amount must be greater than zero.")
    from customers.loyalty_services import get_sale_payable_total
    if amount >= get_sale_payable_total(sale):
        raise ValidationError(
            "Use normal M-PESA checkout when M-PESA pays the full sale."
        )
    if sale.mpesa_stk_requests.filter(status="pending").exists():
        raise ValidationError("This sale already has a pending M-PESA request.")

    config = get_stk_mpesa_configuration(
        business=sale.business,
        branch=sale.branch,
    )
    phone = normalize_mpesa_phone(phone_number)
    data = send_daraja_stk_request(
        config=config,
        phone=phone,
        amount=amount,
        account_reference=sale.sale_number,
        description=f"DukaOS split payment {sale.sale_number}",
    )
    stk_request = register_stk_request(
        sale=sale,
        config=config,
        phone_number=phone,
        amount=amount,
        checkout_request_id=data["CheckoutRequestID"],
        merchant_request_id=data.get("MerchantRequestID"),
        purpose="split_tender",
    )
    return {"stk_request": stk_request, "daraja_response": data}


def send_mpesa_stk_push(*, sale, phone_number, amount):
    validate_payment_method_enabled(
        business=sale.business,
        branch=sale.branch,
        payment_method="mpesa",
    )
    config = get_stk_mpesa_configuration(
        business=sale.business,
        branch=sale.branch,
    )
    calculate_sale_totals(sale)
    sale.refresh_from_db()
    amount = Decimal(str(amount)).quantize(Decimal("0.01"))
    from customers.loyalty_services import get_sale_payable_total
    if amount != get_sale_payable_total(sale):
        raise ValidationError("M-PESA amount must equal the amount due after loyalty.")
    phone = normalize_mpesa_phone(phone_number)
    reservation_reference = reserve_sale_for_mpesa(sale=sale)
    sale.refresh_from_db()
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{config.shortcode}{config.passkey}{timestamp}".encode()
    ).decode()
    base_url = (
        "https://sandbox.safaricom.co.ke"
        if config.environment == "sandbox"
        else "https://api.safaricom.co.ke"
    )
    credentials = f"{config.consumer_key}:{config.consumer_secret}"
    encoded = base64.b64encode(credentials.encode()).decode()
    payload = {
        "BusinessShortCode": config.shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": (
            "CustomerBuyGoodsOnline"
            if config.account_type == "till"
            else "CustomerPayBillOnline"
        ),
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": config.shortcode,
        "PhoneNumber": phone,
        "CallBackURL": get_mpesa_callback_url(config),
        "AccountReference": sale.sale_number,
        "TransactionDesc": f"DukaOS sale {sale.sale_number}",
    }
    try:
        token_response = requests.get(
            f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
            headers={"Authorization": f"Basic {encoded}"}, timeout=20,
        )
        if token_response.status_code != 200:
            raise ValidationError("Could not authenticate with Daraja.")
        access_token = token_response.json().get("access_token")
        if not access_token:
            raise ValidationError("Daraja access token was not returned.")
        response = requests.post(
            f"{base_url}/mpesa/stkpush/v1/processrequest", json=payload,
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            timeout=30,
        )
        data = response.json()
        if response.status_code >= 400:
            raise ValidationError(data.get("errorMessage", "STK Push request failed."))
        if not data.get("CheckoutRequestID"):
            raise ValidationError("Daraja did not return a CheckoutRequestID.")
    except Exception:
        # There is no STK row yet, so release directly from the deterministic reference.
        temporary = MpesaSTKRequest(
            business=sale.business, branch=sale.branch, sale=sale,
            reservation_reference=reservation_reference,
        )
        # release helper requires a persisted row; reverse the reservation inline.
        from inventory.models import StockTransaction
        with transaction.atomic():
            for movement in StockTransaction.objects.filter(
                business=sale.business, branch=sale.branch,
                transaction_type="reservation", reference=reservation_reference,
            ).select_related("product", "variant", "warehouse"):
                record_stock_transaction(
                    business=movement.business, branch=movement.branch,
                    warehouse=movement.warehouse, product=movement.product,
                    variant=movement.variant, transaction_type="reservation_release",
                    quantity=-movement.quantity, created_by=sale.cashier,
                    reference=reservation_reference, notes="Daraja initiation failed",
                )
            Sale.objects.filter(pk=sale.pk, status="payment_pending").update(status="draft")
            from customers.loyalty_services import release_sale_loyalty_reservation
            release_sale_loyalty_reservation(sale)
        raise

    stk_request = register_stk_request(
        sale=sale,
        config=config,
        phone_number=phone,
        amount=amount,
        checkout_request_id=data["CheckoutRequestID"],
        merchant_request_id=data.get("MerchantRequestID"),
        reservation_reference=reservation_reference,
    )
    return {"stk_request": stk_request, "daraja_response": data}


@transaction.atomic
def process_stk_callback(*, config, payload):
    parsed = parse_stk_callback(payload)
    checkout_request_id = parsed["checkout_request_id"]
    if not checkout_request_id:
        raise ValidationError("CheckoutRequestID is missing.")

    stk_request = (
        MpesaSTKRequest.objects.select_for_update()
        .select_related("sale", "business", "branch")
        .filter(
            checkout_request_id=checkout_request_id,
            business=config.business,
            mpesa_configuration=config,
        )
        .first()
    )
    if not stk_request:
        raise ValidationError(
            "No STK request matches this M-PESA configuration."
        )

    business = config.business
    branch = stk_request.branch

    result_code = parsed["result_code"]
    if stk_request.status == "success":
        return MpesaReconciliation.objects.filter(payment=stk_request.payment).first()
    if result_code != 0:
        stk_request.status = "cancelled" if str(result_code) == "1032" else "failed"
        stk_request.response_code = str(result_code)
        stk_request.response_description = parsed["result_description"]
        stk_request.save(
            update_fields=[
                "status",
                "response_code",
                "response_description",
                "updated_at",
            ],
        )
        release_mpesa_reservation(stk_request)
        return None

    transaction_code = parsed["transaction_code"]
    amount = parsed["amount"]
    if not transaction_code or amount is None:
        raise ValidationError(
            "Successful STK callback is missing payment metadata.",
        )

    sale = stk_request.sale
    callback_amount = Decimal(str(amount)).quantize(Decimal("0.01"))
    expected_amount = Decimal(str(stk_request.amount)).quantize(Decimal("0.01"))
    duplicate_payment = SalePayment.objects.filter(
        sale__business=business,
        sale__branch=branch,
        payment_method="mpesa",
        reference__iexact=transaction_code,
    ).exclude(sale=sale).first()
    if duplicate_payment:
        stk_request.status = "manual_review"
        stk_request.response_code = str(result_code)
        stk_request.response_description = "M-PESA receipt is already assigned to another sale."
        stk_request.save(update_fields=["status", "response_code", "response_description", "updated_at"])
        return None

    if stk_request.purpose == "split_tender":
        if callback_amount != expected_amount:
            reconciliation = reconcile_mpesa_transaction(
                business=business,
                branch=branch,
                transaction_code=transaction_code,
                amount=callback_amount,
                phone_number=parsed["phone_number"],
            )
            reconciliation.status = "manual_review"
            reconciliation.sale = sale
            reconciliation.checkout_request_id = checkout_request_id
            reconciliation.note = (
                "Split M-PESA callback amount does not match requested tender amount."
            )
            reconciliation.save()
            stk_request.status = "manual_review"
            stk_request.response_code = str(result_code)
            stk_request.response_description = parsed["result_description"]
            stk_request.save(
                update_fields=[
                    "status",
                    "response_code",
                    "response_description",
                    "updated_at",
                ]
            )
            return reconciliation

        payment = SalePayment.objects.filter(
            sale=sale,
            payment_method="mpesa",
            reference__iexact=transaction_code,
        ).first()
        if not payment:
            payment = SalePayment.objects.create(
                sale=sale,
                payment_method="mpesa",
                amount=callback_amount,
                amount_received=callback_amount,
                change_amount=Decimal("0.00"),
                reference=transaction_code,
            )
        audit_sale_payment(payment=payment, actor=sale.cashier)

        reconciliation = reconcile_mpesa_transaction(
            business=business,
            branch=branch,
            transaction_code=transaction_code,
            amount=callback_amount,
            phone_number=parsed["phone_number"],
        )
        reconciliation.checkout_request_id = checkout_request_id
        reconciliation.merchant_request_id = parsed["merchant_request_id"]
        reconciliation.result_code = result_code
        reconciliation.result_description = parsed["result_description"]
        reconciliation.sale = sale
        reconciliation.payment = payment
        reconciliation.status = "matched"
        reconciliation.matched_at = timezone.now()
        reconciliation.save()

        stk_request.payment = payment
        stk_request.status = "success"
        stk_request.response_code = str(result_code)
        stk_request.response_description = parsed["result_description"]
        stk_request.save(
            update_fields=[
                "payment",
                "status",
                "response_code",
                "response_description",
                "updated_at",
            ]
        )
        return reconciliation

    from customers.loyalty_services import get_sale_payable_total
    payable_total = Decimal(str(get_sale_payable_total(sale))).quantize(Decimal("0.01"))
    if (
        callback_amount != expected_amount
        or callback_amount != payable_total
        or stk_request.reservation_released
    ):
        reconciliation = reconcile_mpesa_transaction(
            business=business, branch=branch, transaction_code=transaction_code,
            amount=callback_amount, phone_number=parsed["phone_number"],
        )
        reconciliation.status = "manual_review"
        reconciliation.sale = sale
        reconciliation.checkout_request_id = checkout_request_id
        reconciliation.note = "Callback amount or reservation state requires manual review."
        reconciliation.save()
        stk_request.status = "manual_review"
        stk_request.response_code = str(result_code)
        stk_request.response_description = parsed["result_description"]
        stk_request.save(update_fields=["status", "response_code", "response_description", "updated_at"])
        return reconciliation
    payment = SalePayment.objects.filter(
        sale=sale,
        payment_method="mpesa",
    ).first()
    if not payment:
        payment = SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount=callback_amount,
            amount_received=callback_amount,
            change_amount=Decimal("0.00"),
            reference=transaction_code,
        )
    elif not payment.reference:
        payment.reference = transaction_code
        payment.save(update_fields=["reference"])
    audit_sale_payment(payment=payment, actor=sale.cashier)

    reconciliation = reconcile_mpesa_transaction(
        business=business,
        branch=branch,
        transaction_code=transaction_code,
        amount=callback_amount,
        phone_number=parsed["phone_number"],
    )
    reconciliation.checkout_request_id = checkout_request_id
    reconciliation.merchant_request_id = parsed["merchant_request_id"]
    reconciliation.result_code = result_code
    reconciliation.result_description = parsed["result_description"]
    reconciliation.sale = sale
    reconciliation.payment = payment
    reconciliation.save(
        update_fields=[
            "checkout_request_id",
            "merchant_request_id",
            "result_code",
            "result_description",
            "sale",
            "payment",
        ],
    )
    stk_request.payment = payment
    stk_request.status = "success"
    stk_request.save(update_fields=["payment", "status", "updated_at"])
    from inventory.models import StockTransaction
    StockTransaction.objects.filter(
        business=business, branch=branch,
        transaction_type="reservation", reference=stk_request.reservation_reference,
    ).update(transaction_type="sale", reference=sale.sale_number)
    if sale.salesperson:
        rate = Decimal(str(getattr(sale.salesperson, "commission_rate", 0)))
        sale.commission_rate = rate
        sale.commission_amount = (sale.total * rate / Decimal("100")).quantize(Decimal("0.01"))
    sale.status = "completed"
    sale.save(update_fields=["status", "commission_rate", "commission_amount", "updated_at"])
    post_sale_to_accounting(sale=sale)

    from customers.loyalty_services import (
        award_sale_loyalty_points,
        commit_sale_loyalty_redemption,
    )

    commit_sale_loyalty_redemption(sale=sale, created_by=sale.cashier)

    award_sale_loyalty_points(
        sale=sale,
        created_by=sale.cashier,
    )

    return reconciliation


@transaction.atomic
def create_cash_drawer_movement(
    *,
    business,
    branch,
    cashier,
    user,
    movement_type,
    amount,
    reason,
    reference="",
):
    shift = CashierShift.objects.select_for_update().filter(
        business=business,
        branch=branch,
        cashier=cashier,
        shift_date=timezone.localdate(),
        status="open",
    ).first()
    if not shift:
        raise DRFValidationError("Open cashier shift required.")

    amount = Decimal(str(amount))
    from businesses.models import CashPOSSettings

    cash_settings, _ = CashPOSSettings.objects.get_or_create(business=business)
    approval_status = "not_required"
    if (
        movement_type in ["cash_out", "petty_cash"]
        and cash_settings.require_cash_out_approval
        and amount > cash_settings.cash_out_approval_threshold
        and user.role not in ["owner", "manager"]
    ):
        approval_status = "pending"

    return CashDrawerMovement.objects.create(
        business=business,
        branch=branch,
        cashier=cashier,
        shift=shift,
        movement_type=movement_type,
        amount=amount,
        reason=reason,
        reference=reference or None,
        created_by=user,
        approval_status=approval_status,
    )


@transaction.atomic
def open_cashier_shift(
    *,
    business,
    branch,
    cashier,
    opening_float,
    opened_by,
    note="",
):
    today = timezone.localdate()
    branch.__class__.objects.select_for_update().get(pk=branch.pk)
    existing = CashierShift.objects.filter(
        business=business,
        branch=branch,
        cashier=cashier,
        status="open",
    ).first()
    if existing:
        raise DRFValidationError("Cashier shift is already open.")

    from businesses.models import CashPOSSettings
    cash_settings, _ = CashPOSSettings.objects.get_or_create(business=business)
    if not cash_settings.allow_multiple_shifts_per_day and CashierShift.objects.filter(
        business=business, branch=branch, cashier=cashier, shift_date=today,
    ).exists():
        raise DRFValidationError("Cashier shift for today has already been closed.")

    return CashierShift.objects.create(
        business=business,
        branch=branch,
        cashier=cashier,
        shift_date=today,
        opening_float=opening_float,
        expected_cash=opening_float,
        opened_by=opened_by,
        note=note,
    )


@transaction.atomic
def close_cashier_shift(
    *,
    business,
    branch,
    cashier,
    counted_cash,
    note="",
    closed_by=None,
):
    closing_date = timezone.localdate()
    shift = CashierShift.objects.select_for_update().filter(
        business=business,
        branch=branch,
        cashier=cashier,
        shift_date=closing_date,
        status="open",
    ).first()
    if not shift:
        raise DRFValidationError("No open cashier shift found.")

    pending_offline_reviews = OfflineSaleSyncReview.objects.select_for_update().filter(
        business=business, branch=branch, cashier=cashier, status="pending",
    )
    if pending_offline_reviews.exists():
        raise DRFValidationError("This cashier shift has offline cash sales awaiting manager review. Resolve them before closing the register.")

    summary = calculate_cashier_shift_summary(shift)
    opening_cash = shift.opening_float
    counted_cash = Decimal(str(counted_cash))
    expected_cash = (
        opening_cash
        + summary["cash_sales"]
        + summary["cash_in"]
        - summary["cash_refunds"]
        - summary["cash_out"]
    )
    difference = counted_cash - expected_cash

    closing, _ = CashierClosing.objects.update_or_create(
        shift=shift,
        defaults={
            "business": business,
            "branch": branch,
            "cashier": cashier,
            "closing_date": closing_date,
            "opening_cash": opening_cash,
            "expected_cash": expected_cash,
            "counted_cash": counted_cash,
            "cash_difference": difference,
            "cash_sales": summary["cash_sales"],
            "cash_refunds": summary["cash_refunds"],
            "mpesa_sales": summary["mpesa_sales"],
            "bank_sales": summary["bank_sales"],
            "total_sales": summary["total_sales"],
            "transaction_count": summary["transaction_count"],
            "note": note,
            "status": "closed",
            "closed_by": cashier,
            "closed_at": timezone.now(),
        },
    )
    shift.status = "closed"
    shift.closed_at = timezone.now()
    shift.expected_cash = expected_cash
    shift.counted_cash = counted_cash
    shift.variance = difference
    shift.closing_note = note
    shift.closed_by = closed_by or cashier
    shift.save(update_fields=[
        "status", "closed_at", "expected_cash", "counted_cash", "variance",
        "closing_note", "closed_by",
    ])
    return closing


@transaction.atomic
def create_shift_cash_movement(*, shift, movement_type, amount, reason, created_by, reference=""):
    shift = CashierShift.objects.select_for_update().get(pk=shift.pk)
    if shift.status != "open":
        raise DRFValidationError("Cash movements cannot be added to a closed shift.")
    if movement_type not in ["cash_in", "cash_out"]:
        raise DRFValidationError("Invalid cash movement type.")
    amount = Decimal(str(amount))
    if amount <= 0:
        raise DRFValidationError("Amount must be greater than zero.")
    movement = CashDrawerMovement.objects.create(
        business=shift.business,
        branch=shift.branch,
        cashier=shift.cashier,
        shift=shift,
        movement_type=movement_type,
        amount=amount,
        reason=reason,
        reference=reference or None,
        created_by=created_by,
    )
    shift.expected_cash = calculate_cashier_shift_summary(shift)["expected_cash"]
    shift.save(update_fields=["expected_cash"])
    return movement


def log_return_action(*, sales_return, action, user, note=None):
    return SalesReturnAuditLog.objects.create(
        sales_return=sales_return,
        business=sales_return.business,
        action=action,
        performed_by=user,
        note=note,
    )


def validate_return_policy(*, sale, requested_items, user):
    policy, _ = ReturnPolicy.objects.get_or_create(business=sale.business)
    sale_date = timezone.localtime(sale.created_at).date()
    today = timezone.localdate()
    deadline = sale_date + timedelta(days=policy.return_window_days)

    if today > deadline:
        manager_override = (
            user.role in ["owner", "manager"]
            and policy.allow_return_after_window_for_manager
        )
        if not manager_override:
            raise DRFValidationError(f"Return window expired on {deadline}.")

    if policy.require_receipt and not sale.sale_number:
        raise DRFValidationError("Original receipt is required.")

    requested_total = Decimal("0.00")
    for item in requested_items:
        sale_item = SaleItem.objects.filter(
            id=item["sale_item_id"],
            sale=sale,
        ).first()
        if not sale_item:
            raise DRFValidationError("Invalid sale item.")
        requested_total += item["quantity"] * sale_item.unit_price

    if user.role == "cashier":
        limit = policy.cashier_max_return_amount
        if limit > Decimal("0.00") and requested_total > limit:
            raise DRFValidationError("Return exceeds cashier authorization limit.")

    return policy


@transaction.atomic
def complete_sales_return(*, sales_return: SaleReturn, user):
    ensure_business_day_open(
        business=sales_return.business,
        branch=sales_return.branch,
        business_date=timezone.localtime(sales_return.created_at).date(),
    )
    sales_return = SaleReturn.objects.select_for_update().get(
        pk=sales_return.pk,
    )

    if sales_return.status != "pending":
        raise DRFValidationError("Only pending returns can be completed.")
    if sales_return.approval_status != "approved":
        raise DRFValidationError("Return must be approved before completion.")

    for return_item in sales_return.items.select_related(
        "sale_item",
        "sale_item__product",
        "sale_item__variant",
    ):
        sale_item = return_item.sale_item
        quantity = return_item.quantity

        if quantity <= Decimal("0"):
            raise DRFValidationError("Invalid return quantity.")

        if sale_item.product.track_stock:
            record_stock_transaction(
                business=sales_return.business,
                branch=sales_return.branch,
                product=sale_item.product,
                variant=sale_item.variant,
                transaction_type="sale_return",
                quantity=quantity,
                reference=sales_return.return_number,
                created_by=user,
                notes=f"Completion of return {sales_return.return_number}",
            )

    sales_return.status = "completed"
    sales_return.completed_at = timezone.now()
    sales_return.save(update_fields=["status", "completed_at"])

    post_sale_return_to_accounting(
        sales_return=sales_return,
        created_by=user,
    )

    # Loyalty reversal is part of the same atomic return
    # completion transaction. If it fails unexpectedly,
    # the return completion is rolled back rather than
    # leaving inventory/accounting/loyalty inconsistent.
    from customers.loyalty_services import (
        reverse_returned_sale_loyalty_points,
        restore_returned_redemption_points,
    )

    reverse_returned_sale_loyalty_points(
        sales_return=sales_return,
        created_by=user,
    )
    restore_returned_redemption_points(
        sales_return=sales_return,
        created_by=user,
    )

    log_return_action(
        sales_return=sales_return,
        action="completed",
        user=user,
    )

    return sales_return


@transaction.atomic
def create_sales_refund(
    *,
    sales_return,
    amount,
    payment_method,
    user,
    reference=None,
):
    ensure_business_day_open(
        business=sales_return.business,
        branch=sales_return.branch,
        business_date=timezone.localtime(sales_return.created_at).date(),
    )
    sales_return = SaleReturn.objects.select_for_update().get(
        pk=sales_return.pk,
    )
    if sales_return.status == "cancelled":
        raise DRFValidationError("Cancelled returns cannot be modified.")
    if sales_return.status != "completed":
        raise DRFValidationError("Only completed returns can be refunded.")
    if hasattr(sales_return, "exchange"):
        raise DRFValidationError("A return with an exchange cannot also be refunded.")

    amount = Decimal(str(amount))
    reference = (reference or "").strip() or None
    return_total = sum(
        (item.refund_amount for item in sales_return.items.all()),
        Decimal("0.00"),
    )
    already_refunded = sales_return.payments.aggregate(
        total=Sum("amount"),
    )["total"] or Decimal("0.00")
    refundable = max(return_total - already_refunded, Decimal("0.00"))

    validate_refund_security(
        sale=sales_return.sale,
        refund_total=amount,
        refund_method=payment_method,
        user=user,
    )

    if amount > refundable:
        raise DRFValidationError(
            f"Maximum refundable amount is {refundable}.",
        )
    if payment_method == "mpesa" and not reference:
        raise DRFValidationError("M-PESA refund reference is required.")

    refund = RefundPayment.objects.create(
        sale_return=sales_return,
        amount=amount,
        payment_method=payment_method,
        reference=reference,
        processed_by=user,
    )
    PaymentAuditLog.objects.create(
        business=sales_return.business,
        branch=sales_return.branch,
        sale=sales_return.sale,
        action="refund_created",
        actor=user,
        details={"payment_method": payment_method, "amount": str(money(amount)), "reference": reference or ""},
    )
    post_customer_refund_to_accounting(refund=refund)
    log_return_action(
        sales_return=sales_return,
        action="refunded",
        user=user,
        note=f"{payment_method.upper()} refund: {amount}",
    )
    return refund


@transaction.atomic
def create_sales_exchange(
    *,
    sales_return,
    product,
    variant,
    quantity,
    unit_price,
    user,
):
    sales_return = SaleReturn.objects.select_for_update().get(pk=sales_return.pk)
    if sales_return.status == "cancelled":
        raise DRFValidationError("Cancelled returns cannot be modified.")
    if sales_return.status != "completed":
        raise DRFValidationError("Only completed returns can be exchanged.")
    if hasattr(sales_return, "exchange"):
        raise DRFValidationError("This return already has an exchange.")
    if sales_return.payments.exists():
        raise DRFValidationError("A refunded return cannot also be exchanged.")

    return_total = sum(
        (item.refund_amount for item in sales_return.items.all()),
        Decimal("0.00"),
    )
    replacement_total = (quantity * unit_price).quantize(Decimal("0.01"))
    price_difference = (replacement_total - return_total).quantize(Decimal("0.01"))

    exchange = SalesExchange.objects.create(
        sales_return=sales_return,
        replacement_product=product,
        replacement_variant=variant,
        quantity=quantity,
        replacement_unit_price=unit_price,
        replacement_total=replacement_total,
        price_difference=price_difference,
        created_by=user,
    )
    log_return_action(
        sales_return=sales_return,
        action="exchange_created",
        user=user,
    )
    return exchange


@transaction.atomic
def complete_sales_exchange(
    *,
    exchange,
    user,
    payment_method=None,
    reference=None,
):
    ensure_business_day_open(
        business=exchange.sales_return.business,
        branch=exchange.sales_return.branch,
        business_date=timezone.localtime(exchange.sales_return.created_at).date(),
    )
    exchange = SalesExchange.objects.select_for_update().select_related(
        "sales_return__sale",
        "replacement_product",
        "replacement_variant",
    ).get(pk=exchange.pk)

    if exchange.sales_return.status == "cancelled":
        raise DRFValidationError("Cancelled returns cannot be modified.")
    if exchange.status != "pending":
        raise DRFValidationError("Only pending exchanges can be completed.")
    if not exchange.replacement_product.is_active:
        raise DRFValidationError("Replacement product is inactive.")
    if exchange.replacement_variant and not exchange.replacement_variant.is_active:
        raise DRFValidationError("Replacement variant is inactive.")

    difference = exchange.price_difference
    reference = (reference or "").strip() or None
    if difference != Decimal("0.00"):
        if payment_method not in ["cash", "mpesa"]:
            message = "Payment method is required." if difference > 0 else "Refund method is required."
            raise DRFValidationError(message)
        if payment_method == "mpesa" and not reference:
            message = "M-PESA reference is required." if difference > 0 else "M-PESA refund reference is required."
            raise DRFValidationError(message)

    if exchange.replacement_product.track_stock:
        try:
            record_stock_transaction(
                business=exchange.sales_return.business,
                branch=exchange.sales_return.branch,
                product=exchange.replacement_product,
                variant=exchange.replacement_variant,
                transaction_type="sale",
                quantity=-exchange.quantity,
                reference=f"EXCHANGE-{exchange.id}",
                created_by=user,
                notes=f"Replacement issued for {exchange.sales_return.return_number}",
            )
        except ValidationError as exc:
            raise DRFValidationError(exc.messages) from exc

    if difference > Decimal("0.00"):
        SalePayment.objects.create(
            sale=exchange.sales_return.sale,
            payment_method=payment_method,
            amount=difference,
            amount_received=difference,
            change_amount=Decimal("0.00"),
            reference=reference,
        )
    elif difference < Decimal("0.00"):
        RefundPayment.objects.create(
            sale_return=exchange.sales_return,
            amount=abs(difference),
            payment_method=payment_method,
            reference=reference,
            processed_by=user,
        )

    exchange.status = "completed"
    exchange.completed_at = timezone.now()
    exchange.save(update_fields=["status", "completed_at"])
    log_return_action(
        sales_return=exchange.sales_return,
        action="exchange_completed",
        user=user,
    )
    return exchange


@transaction.atomic
def cancel_sales_return(*, sales_return, user, reason):
    sales_return = SaleReturn.objects.select_for_update().get(pk=sales_return.pk)
    if sales_return.status == "cancelled":
        raise DRFValidationError("Return is already cancelled.")
    if sales_return.payments.exists():
        raise DRFValidationError(
            "A return with refund transactions cannot be cancelled.",
        )

    if hasattr(sales_return, "exchange"):
        if sales_return.exchange.status == "completed":
            raise DRFValidationError(
                "A completed exchange prevents return cancellation.",
            )
        if sales_return.exchange.status == "pending":
            sales_return.exchange.status = "cancelled"
            sales_return.exchange.save(update_fields=["status"])

    if sales_return.status == "completed":
        for return_item in sales_return.items.select_related(
            "sale_item__product",
            "sale_item__variant",
        ):
            sale_item = return_item.sale_item
            if not sale_item.product.track_stock:
                continue
            try:
                record_stock_transaction(
                    business=sales_return.business,
                    branch=sales_return.branch,
                    product=sale_item.product,
                    variant=sale_item.variant,
                    transaction_type="adjustment",
                    quantity=-return_item.quantity,
                    reference=f"CANCEL-{sales_return.return_number}",
                    created_by=user,
                    notes=f"Cancellation of return {sales_return.return_number}",
                )
            except ValidationError as exc:
                raise DRFValidationError(
                    "Cannot cancel return because restored stock is no longer available.",
                ) from exc

    sales_return.status = "cancelled"
    sales_return.cancelled_at = timezone.now()
    sales_return.cancelled_by = user
    sales_return.cancellation_reason = reason
    sales_return.save(update_fields=[
        "status",
        "cancelled_at",
        "cancelled_by",
        "cancellation_reason",
    ])
    log_return_action(
        sales_return=sales_return,
        action="cancelled",
        user=user,
        note=reason,
    )
    return sales_return


def validate_customer_credit(
    *,
    customer,
    amount,
    override_id=None,
    consume_override=False,
    sale=None,
):
    amount = Decimal(str(amount))
    if amount <= 0:
        return Decimal("0")
    if not customer:
        raise ValidationError("A customer is required for a credit sale.")
    if not customer.is_active:
        raise ValidationError("This customer is inactive.")
    if not customer.allow_credit:
        raise ValidationError("Credit purchases are disabled for this customer.")

    transactions = CustomerDebtTransaction.objects.filter(
        customer=customer,
        business=customer.business,
    )
    credit_total = sum(
        transactions.filter(transaction_type="credit_sale").values_list("amount", flat=True),
        Decimal("0"),
    )
    repayment_total = sum(
        transactions.filter(transaction_type="repayment").values_list("amount", flat=True),
        Decimal("0"),
    )
    reversal_total = sum(
        transactions.filter(transaction_type="credit_reversal").values_list("amount", flat=True),
        Decimal("0"),
    )
    outstanding = max(credit_total - repayment_total - reversal_total, Decimal("0"))

    override = None
    if override_id:
        override = CustomerCreditOverride.objects.select_for_update().filter(
            id=override_id,
            customer=customer,
            business=customer.business,
            used=False,
        ).first()
        if not override:
            raise ValidationError("Credit override is invalid or has already been used.")
        if amount > override.requested_credit_amount:
            raise ValidationError("Credit amount exceeds the approved override.")

    if customer.credit_limit > 0 and outstanding + amount > customer.credit_limit and not override:
        raise ValidationError("Customer credit limit would be exceeded.")

    overdue_credit = transactions.filter(
        transaction_type="credit_sale",
        sale__status="completed",
        due_date__lt=timezone.localdate(),
    ).exists()
    if overdue_credit and outstanding > 0 and not override:
        raise ValidationError(
            "Customer has overdue debt and requires manager approval."
        )

    if override and consume_override:
        override.used = True
        override.used_at = timezone.now()
        override.sale = sale
        override.save(update_fields=["used", "used_at", "sale"])

    return outstanding


def create_credit_debt(*, sale, amount, override_id=None):
    amount = Decimal(str(amount))
    if amount <= 0:
        return None
    validate_customer_credit(
        customer=sale.customer,
        amount=amount,
        override_id=override_id,
    )

    return CustomerDebtTransaction.objects.create(
        customer=sale.customer,
        business=sale.business,
        branch=sale.branch,
        sale=sale,
        transaction_type="credit_sale",
        amount=amount,
        reference=sale.sale_number,
        due_date=timezone.localdate() + timedelta(days=sale.customer.credit_days),
    )


def reverse_credit_debt(*, sale):
    credit_transactions = CustomerDebtTransaction.objects.filter(
        sale=sale,
        business=sale.business,
        transaction_type="credit_sale",
    )
    credit_amount = sum(
        (transaction.amount for transaction in credit_transactions),
        Decimal("0"),
    )
    if credit_amount <= 0:
        return None

    already_reversed = sum(
        CustomerDebtTransaction.objects.filter(
            sale=sale,
            business=sale.business,
            transaction_type="credit_reversal",
        ).values_list("amount", flat=True),
        Decimal("0"),
    )
    remaining = credit_amount - already_reversed
    if remaining <= 0:
        return None

    return CustomerDebtTransaction.objects.create(
        customer=sale.customer,
        business=sale.business,
        branch=sale.branch,
        sale=sale,
        transaction_type="credit_reversal",
        amount=remaining,
        reference=f"CANCEL-{sale.sale_number}",
    )


def calculate_sale_totals(sale):
    """
    Calculate sale subtotal, discount, tax and total
    from the sale items.
    """

    subtotal = Decimal("0.00")
    discount = Decimal("0.00")
    tax = Decimal("0.00")

    for item in sale.items.all():

        line_subtotal = (
            item.quantity * item.unit_price
        )

        subtotal += line_subtotal
        discount += item.discount
        tax += item.tax

        item.line_total = (
            line_subtotal
            - item.discount
            + item.tax
        )

        item.save(
            update_fields=[
                "line_total"
            ]
        )

    total = subtotal - discount + tax

    sale.subtotal = subtotal
    sale.discount = discount
    sale.tax = tax
    sale.total = total

    sale.save(
        update_fields=[
            "subtotal",
            "discount",
            "tax",
            "total",
            "updated_at",
        ]
    )

    return sale


def create_sale(
    *,
    business,
    branch,
    cashier,
    sale_number,
    customer=None,
    salesperson=None,
):
    """
    Create a new draft sale.
    """
    ensure_business_day_open(business=business, branch=branch)

    if customer is not None:
        if customer.business_id != business.id:
            raise ValidationError("Customer does not belong to this business.")
        if not customer.is_active:
            raise ValidationError("This customer is inactive.")

    if salesperson:
        if salesperson.business_id != business.id:
            raise ValidationError("Salesperson does not belong to this business.")
        if salesperson.branch_id and salesperson.branch_id != branch.id:
            raise ValidationError("Salesperson does not belong to this branch.")

    sale = Sale.objects.create(
        business=business,
        branch=branch,
        cashier=cashier,
        customer=customer,
        salesperson=salesperson,
        sale_number=sale_number,
        status="draft",
    )

    return sale


def get_sale_item_standard_price(*, product, variant=None):
    price = variant.selling_price if variant is not None and variant.selling_price is not None else product.selling_price
    return Decimal(str(price)).quantize(Decimal("0.01"))


class OfflineSyncConflict(ValidationError):
    def __init__(self, message, *, conflict_type="other"):
        self.conflict_type = conflict_type
        super().__init__(message)


def get_validation_error_message(exc):
    messages = getattr(exc, "messages", None)
    return str(messages[0]) if messages else str(exc)


@transaction.atomic
def sync_offline_cash_sale(*, user, validated_data):
    offline_id = validated_data["offline_id"]
    existing = Sale.objects.select_for_update().filter(offline_id=offline_id).first()
    if existing: return {"sale": existing, "created": False}
    if user.business_id != validated_data["business_id"]: raise ValidationError("Offline sale business does not match the logged-in user.")
    if user.branch_id != validated_data["branch_id"]: raise ValidationError("Offline sale branch does not match the logged-in user.")
    if user.id != validated_data["cashier_id"]: raise ValidationError("Offline sale cashier does not match the logged-in user.")
    source_shift = CashierShift.objects.filter(id=validated_data["shift_id"], business=user.business, branch=user.branch, cashier=user).first()
    if not source_shift: raise ValidationError("Offline sale cashier shift is invalid.")
    if source_shift.status != "open":
        raise OfflineSyncConflict("The cashier shift that created this offline sale has already been closed.", conflict_type="shift_closed")
    offline_local_date = timezone.localtime(validated_data["created_at"]).date()
    if offline_local_date != source_shift.shift_date: raise ValidationError("Offline sale date does not match its cashier shift.")

    from customers.models import Customer
    from products.models import Product, ProductVariant
    from accounts.models import User
    customer = None
    if validated_data.get("customer_id"):
        customer = Customer.objects.filter(id=validated_data["customer_id"], business=user.business, is_active=True).first()
        if not customer: raise OfflineSyncConflict("The customer selected while offline is no longer available.", conflict_type="customer_missing")
    salesperson = None
    if validated_data.get("salesperson_id"):
        salesperson = User.objects.filter(id=validated_data["salesperson_id"], business=user.business, branch=user.branch, is_active=True).first()
        if not salesperson: raise OfflineSyncConflict("The salesperson selected while offline is no longer available.", conflict_type="salesperson_missing")

    # Validate catalog identity and the captured price before creating a draft.
    # Besides avoiding unnecessary writes, this keeps repeated unresolved syncs
    # safe even on installations whose legacy sales tables are non-transactional.
    resolved_items = []
    for item_data in validated_data["items"]:
        product = Product.objects.filter(id=item_data["product_id"], business=user.business, is_active=True).first()
        if not product:
            raise OfflineSyncConflict("A product in this offline sale is no longer available.", conflict_type="product_missing")
        variant = None
        if item_data.get("variant_id"):
            variant = ProductVariant.objects.filter(id=item_data["variant_id"], product=product, business=user.business, is_active=True).first()
            if not variant:
                raise OfflineSyncConflict("A product variant in this offline sale is no longer available.", conflict_type="variant_missing")
        if get_sale_item_standard_price(product=product, variant=variant) != item_data["expected_unit_price"]:
            raise OfflineSyncConflict("Product price changed while this sale was offline.", conflict_type="price_changed")
        resolved_items.append((item_data, product, variant))
    try:
        sale = create_sale(business=user.business, branch=user.branch, cashier=user, customer=customer, salesperson=salesperson, sale_number=validated_data["sale_number"])
    except ValidationError as exc:
        message = get_validation_error_message(exc)
        if "business day" in message.lower(): raise OfflineSyncConflict(message, conflict_type="business_day_closed") from exc
        raise
    for item_data, product, variant in resolved_items:
        try: add_sale_item(sale=sale, product=product, variant=variant, quantity=item_data["quantity"])
        except ValidationError as exc:
            message = get_validation_error_message(exc)
            raise OfflineSyncConflict(message, conflict_type="business_day_closed" if "business day" in message.lower() else "other") from exc
    calculate_sale_totals(sale); sale.refresh_from_db()
    if sale.total != validated_data["expected_total"]:
        raise OfflineSyncConflict("Offline sale total no longer matches the server total.", conflict_type="total_mismatch")
    loyalty_points = validated_data.get("loyalty_points_to_redeem", 0)
    if loyalty_points:
        from customers.loyalty_services import prepare_sale_loyalty_redemption
        try:
            redemption = prepare_sale_loyalty_redemption(sale=sale, requested_points=loyalty_points)
        except ValidationError as exc:
            raise OfflineSyncConflict(get_validation_error_message(exc), conflict_type="loyalty_changed") from exc
        if redemption["value"] != validated_data.get("expected_loyalty_value", Decimal("0.00")):
            raise OfflineSyncConflict("Loyalty value or rules changed while this sale was offline.", conflict_type="loyalty_changed")
    try:
        completed = complete_sale(
            sale=sale,
            payments=[{"payment_method": "cash", "amount_received": validated_data["cash_received"]}],
            loyalty_points_to_redeem=loyalty_points,
        )
    except ValidationError as exc:
        message = get_validation_error_message(exc); normalized = message.lower()
        conflict_type = "stock_shortage" if "stock" in normalized or "insufficient" in normalized else "shift_closed" if "shift" in normalized else "business_day_closed" if "business day" in normalized else "other"
        raise OfflineSyncConflict(message, conflict_type=conflict_type) from exc
    # Assign the idempotency key only after every validation and completion step
    # succeeds. This also prevents a failed draft from impersonating a synced sale
    # on database engines/configurations where transactional DDL/table semantics
    # cannot provide the expected rollback behavior.
    completed.offline_id = offline_id
    completed.save(update_fields=["offline_id"])
    return {"sale": completed, "created": True}


@transaction.atomic
def resolve_offline_sale_review(*, review, reviewed_by, action, validated_data, note=""):
    review = OfflineSaleSyncReview.objects.select_for_update().select_related("business", "branch", "cashier", "server_sale").get(pk=review.pk)
    if reviewed_by.role not in {"owner", "manager"}:
        raise ValidationError("Manager or owner authorization is required.")
    if reviewed_by.business_id != review.business_id:
        raise ValidationError("You do not have access to this review.")
    if reviewed_by.role == "manager" and reviewed_by.branch_id != review.branch_id:
        raise ValidationError("Managers can only resolve their branch conflicts.")
    if review.status != "pending":
        raise ValidationError("This offline sale review has already been handled.")
    note = str(note or "").strip()
    if action == "reject":
        review.status = "rejected"; review.reviewed_by = reviewed_by; review.reviewed_at = timezone.now(); review.review_note = note
        review.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
        return {"review": review, "sale": None}
    if action == "retry":
        result = sync_offline_cash_sale(user=review.cashier, validated_data=validated_data)
        sale = result["sale"]
        review.status = "resolved"; review.reviewed_by = reviewed_by; review.reviewed_at = timezone.now(); review.review_note = note or "Offline sale successfully retried."; review.server_sale = sale
        review.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "server_sale", "updated_at"])
        return {"review": review, "sale": sale}
    if action == "honor_offline_price":
        sale = sync_offline_sale_with_approved_prices(review=review, reviewed_by=reviewed_by, validated_data=validated_data)
        review.status = "resolved"; review.reviewed_by = reviewed_by; review.reviewed_at = timezone.now(); review.review_note = note or "Offline selling price honored by manager."; review.server_sale = sale
        review.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "server_sale", "updated_at"])
        return {"review": review, "sale": sale}
    raise ValidationError("Invalid offline review action.")


@transaction.atomic
def sync_offline_sale_with_approved_prices(*, review, reviewed_by, validated_data):
    if review.conflict_type != "price_changed":
        raise ValidationError("Honor Offline Price is only available for price-change conflicts.")
    existing = Sale.objects.select_for_update().filter(offline_id=review.offline_id).first()
    if existing:
        if existing.status == "completed": return existing
        raise ValidationError("An incomplete server sale already exists for this offline transaction.")
    if validated_data["business_id"] != review.business_id: raise ValidationError("Offline sale business mismatch.")
    if validated_data["branch_id"] != review.branch_id: raise ValidationError("Offline sale branch mismatch.")
    if validated_data["cashier_id"] != review.cashier_id: raise ValidationError("Offline sale cashier mismatch.")
    source_shift = CashierShift.objects.filter(id=validated_data["shift_id"], business=review.business, branch=review.branch, cashier=review.cashier).first()
    if not source_shift: raise ValidationError("Offline sale cashier shift is invalid.")
    if source_shift.status != "open": raise ValidationError("The original cashier shift is already closed.")
    if timezone.localtime(validated_data["created_at"]).date() != source_shift.shift_date: raise ValidationError("Offline sale date does not match its cashier shift.")
    from customers.models import Customer
    from products.models import Product, ProductVariant
    from accounts.models import User
    customer = None
    if validated_data.get("customer_id"):
        customer = Customer.objects.filter(id=validated_data["customer_id"], business=review.business, is_active=True).first()
        if not customer: raise ValidationError("The offline customer is no longer available.")
    salesperson = None
    if validated_data.get("salesperson_id"):
        salesperson = User.objects.filter(id=validated_data["salesperson_id"], business=review.business, branch=review.branch, is_active=True).first()
        if not salesperson: raise ValidationError("The offline salesperson is no longer available.")
    sale = create_sale(business=review.business, branch=review.branch, cashier=review.cashier, customer=customer, salesperson=salesperson, sale_number=validated_data["sale_number"])
    for item_data in validated_data["items"]:
        product = Product.objects.filter(id=item_data["product_id"], business=review.business, is_active=True).first()
        if not product: raise ValidationError("A product in this offline sale is no longer available.")
        variant = None
        if item_data.get("variant_id"):
            variant = ProductVariant.objects.filter(id=item_data["variant_id"], product=product, business=review.business, is_active=True).first()
            if not variant: raise ValidationError("A product variant in this offline sale is no longer available.")
        quantity = Decimal(str(item_data["quantity"])); offline_price = Decimal(str(item_data["expected_unit_price"])).quantize(Decimal("0.01"))
        current_price = get_sale_item_standard_price(product=product, variant=variant); approval_id = None
        if offline_price != current_price:
            approval = request_sale_price_override(sale=sale, product=product, variant=variant, quantity=quantity, requested_price=offline_price, requested_by=review.cashier, reason="Offline sale price submitted for manager conflict resolution.")
            if approval.status == "pending":
                approval = review_sale_price_override(approval=approval, reviewed_by=reviewed_by, decision="approved", note="Offline selling price honored.")
            approval_id = approval.id
        add_sale_item(sale=sale, product=product, variant=variant, quantity=quantity, unit_price=offline_price, applied_by=review.cashier, price_override_approval_id=approval_id)
    calculate_sale_totals(sale); sale.refresh_from_db()
    expected_total = Decimal(str(validated_data["expected_total"])).quantize(Decimal("0.01"))
    if sale.total != expected_total: raise ValidationError("The reconstructed sale still does not match the amount recorded offline.")
    loyalty_points = validated_data.get("loyalty_points_to_redeem", 0)
    if loyalty_points:
        from customers.loyalty_services import prepare_sale_loyalty_redemption
        redemption = prepare_sale_loyalty_redemption(sale=sale, requested_points=loyalty_points)
        if redemption["value"] != validated_data.get("expected_loyalty_value", Decimal("0.00")):
            raise ValidationError("Loyalty value or rules changed while this sale was offline.")
    cash_received = Decimal(str(validated_data["cash_received"])).quantize(Decimal("0.01"))
    amount_due = sale.total - sale.loyalty_redemption_value
    if cash_received < amount_due: raise ValidationError("Recorded offline cash does not cover the amount due.")
    completed = complete_sale(
        sale=sale,
        payments=[{"payment_method": "cash", "amount_received": cash_received}],
        loyalty_points_to_redeem=loyalty_points,
    )
    completed.offline_id = review.offline_id
    completed.save(update_fields=["offline_id"])
    return completed
@transaction.atomic
def request_sale_payment_override(
    *,
    sale,
    requested_by,
    action,
    payment_method="",
    amount=None,
    reference="",
    reason="",
):
    sale = (
        Sale.objects
        .select_for_update()
        .prefetch_related("payments")
        .get(pk=sale.pk)
    )

    if sale.status != "draft":
        raise ValidationError(
            "Payment override is only available for draft sales."
        )

    if sale.is_held:
        raise ValidationError(
            "Resume the held sale before requesting payment authorization."
        )

    if (
        requested_by.business_id != sale.business_id
        or requested_by.branch_id != sale.branch_id
    ):
        raise ValidationError(
            "You do not have access to this sale."
        )

    if action not in dict(
        SalePaymentOverrideApproval.ACTION_CHOICES
    ):
        raise ValidationError(
            "Invalid payment override action."
        )

    payment_method = str(payment_method or "").strip().lower()
    reference = str(reference or "").strip()
    reason = str(reason or "").strip()

    if len(reason) < 3:
        raise ValidationError(
            "Enter a reason of at least 3 characters."
        )

    normalized_amount = None

    if amount not in (None, ""):
        try:
            normalized_amount = money(amount)
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError(
                "Enter a valid payment amount."
            )

        if normalized_amount <= Decimal("0.00"):
            raise ValidationError(
                "Payment amount must be greater than zero."
            )

    if action in {
        "manual_mpesa",
        "restricted_payment_method",
        "manual_bank_reference",
    } and not payment_method:
        raise ValidationError(
            "Payment method is required for this authorization."
        )

    if payment_method:
        validate_payment_method_enabled(
            business=sale.business,
            branch=sale.branch,
            payment_method=payment_method,
        )

    SalePaymentOverrideApproval.objects.filter(
        sale=sale,
        requested_by=requested_by,
        action=action,
        payment_method=payment_method,
        status="pending",
    ).update(status="cancelled")

    return SalePaymentOverrideApproval.objects.create(
        business=sale.business,
        branch=sale.branch,
        sale=sale,
        requested_by=requested_by,
        action=action,
        payment_method=payment_method,
        amount=normalized_amount,
        reference=reference,
        reason=reason,
    )

@transaction.atomic
def review_sale_payment_override(
    *,
    approval,
    reviewed_by,
    decision,
    note="",
):
    approval = (
        SalePaymentOverrideApproval.objects
        .select_for_update()
        .select_related("sale", "requested_by")
        .get(pk=approval.pk)
    )

    if reviewed_by.role not in {"owner", "manager"}:
        raise ValidationError(
            "Only a manager or owner can review payment overrides."
        )

    if reviewed_by.business_id != approval.business_id:
        raise ValidationError(
            "You do not have access to this payment override."
        )

    if (
        reviewed_by.role == "manager"
        and reviewed_by.branch_id != approval.branch_id
    ):
        raise ValidationError(
            "Managers can only review payment overrides for their branch."
        )

    if approval.status != "pending":
        raise ValidationError(
            "This payment override has already been reviewed."
        )

    if decision not in {"approved", "rejected"}:
        raise ValidationError(
            "Decision must be approved or rejected."
        )

    # Managers must never approve their own request.
    if (
        reviewed_by.role == "manager"
        and reviewed_by.id == approval.requested_by_id
    ):
        raise ValidationError(
            "Managers cannot approve their own payment override request."
        )

    now = timezone.now()

    approval.status = decision
    approval.reviewed_by = reviewed_by
    approval.review_note = str(note or "").strip()
    approval.reviewed_at = now

    if decision == "approved":
        approval.expires_at = now + timedelta(minutes=15)
    else:
        approval.expires_at = None

    approval.save(
        update_fields=[
            "status",
            "reviewed_by",
            "review_note",
            "reviewed_at",
            "expires_at",
            "updated_at",
        ]
    )

    return approval




def validate_sale_payment_override(
    *,
    approval_id,
    sale,
    requested_by,
    action,
    payment_method="",
    amount=None,
    reference="",
):
    if not approval_id:
        raise ValidationError(
            "Manager approval is required for this payment."
        )

    payment_method = str(payment_method or "").strip().lower()
    reference = str(reference or "").strip()

    normalized_amount = None
    if amount not in (None, ""):
        try:
            normalized_amount = money(amount)
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError(
                "Enter a valid payment amount."
            )

    approval = (
        SalePaymentOverrideApproval.objects
        .select_for_update()
        .filter(
            id=approval_id,
            sale=sale,
            business=sale.business,
            branch=sale.branch,
            requested_by=requested_by,
            action=action,
        )
        .first()
    )

    if not approval:
        raise ValidationError(
            "This payment authorization does not match the sale or cashier."
        )

    if approval.status != "approved":
        raise ValidationError(
            "This payment authorization is not approved."
        )

    now = timezone.now()

    if approval.expires_at and approval.expires_at <= now:
        approval.status = "expired"
        approval.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )
        raise ValidationError(
            "This payment authorization has expired. Request a new approval."
        )

    if approval.payment_method != payment_method:
        raise ValidationError(
            "The payment method does not match the approved request."
        )

    if approval.amount != normalized_amount:
        raise ValidationError(
            "The payment amount does not match the approved request."
        )

    if approval.reference and approval.reference != reference:
        raise ValidationError(
            "The payment reference does not match the approved request."
        )

    return approval

@transaction.atomic
def consume_sale_payment_override(*, approval):
    approval = (
        SalePaymentOverrideApproval.objects
        .select_for_update()
        .get(pk=approval.pk)
    )

    if approval.status != "approved":
        raise ValidationError(
            "This payment authorization cannot be used."
        )

    now = timezone.now()

    if approval.expires_at and approval.expires_at <= now:
        approval.status = "expired"
        approval.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )
        raise ValidationError(
            "This payment authorization has expired."
        )

    approval.status = "used"
    approval.used_at = now

    approval.save(
        update_fields=[
            "status",
            "used_at",
            "updated_at",
        ]
    )

    return approval


@transaction.atomic
def request_sale_price_override(*, sale, product, variant, quantity, requested_price, requested_by, reason):
    sale = Sale.objects.select_for_update().prefetch_related("payments").get(pk=sale.pk)
    if sale.status != "draft": raise ValidationError("Price override is only available for draft sales.")
    if sale.is_held: raise ValidationError("Resume the held sale before changing prices.")
    ensure_sale_has_no_received_payment(sale, action="change prices on")
    if requested_by.business_id != sale.business_id or requested_by.branch_id != sale.branch_id:
        raise ValidationError("You do not have access to this sale.")
    if sale.business_id != product.business_id: raise ValidationError("Product does not belong to this sale.")
    if variant is not None and (variant.product_id != product.id or variant.business_id != sale.business_id):
        raise ValidationError("Variant does not belong to this product.")
    requested_price = Decimal(str(requested_price)).quantize(Decimal("0.01"))
    quantity = Decimal(str(quantity)).quantize(Decimal("0.01"))
    if requested_price <= 0: raise ValidationError("Selling price must be greater than zero.")
    if quantity <= 0: raise ValidationError("Quantity must be greater than zero.")
    standard_price = get_sale_item_standard_price(product=product, variant=variant)
    if requested_price == standard_price: raise ValidationError("This is already the normal selling price.")
    reason = str(reason or "").strip()
    if len(reason) < 3: raise ValidationError("Enter a reason for the price override.")
    SalePriceOverrideApproval.objects.filter(
        sale=sale, product=product, variant=variant, requested_by=requested_by, status="pending",
    ).update(status="cancelled")
    approval = SalePriceOverrideApproval.objects.create(
        business=sale.business, branch=sale.branch, sale=sale, product=product, variant=variant,
        requested_by=requested_by, original_price=standard_price, requested_price=requested_price,
        quantity=quantity, reason=reason,
    )
    if requested_by.role in {"owner", "manager"}:
        approval.status = "approved"; approval.approved_by = requested_by; approval.approved_at = timezone.now()
        approval.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return approval


@transaction.atomic
def review_sale_price_override(*, approval, reviewed_by, decision, note=""):
    approval = SalePriceOverrideApproval.objects.select_for_update().get(pk=approval.pk)
    if reviewed_by.role not in {"owner", "manager"}: raise ValidationError("Manager or owner authorization is required.")
    if reviewed_by.business_id != approval.business_id: raise ValidationError("You do not have access to this request.")
    if reviewed_by.role == "manager" and reviewed_by.branch_id != approval.branch_id:
        raise ValidationError("Managers can only approve their branch requests.")
    if approval.status != "pending": raise ValidationError("This request has already been reviewed.")
    if decision not in {"approved", "rejected"}: raise ValidationError("Invalid review decision.")
    approval.status = decision; approval.review_note = str(note or "").strip()
    if decision == "approved": approval.approved_by = reviewed_by; approval.approved_at = timezone.now()
    approval.save()
    return approval


@transaction.atomic
def add_sale_item(
    *,
    sale,
    product,
    quantity,
    variant=None,
    unit_price=None,
    discount=Decimal("0.00"),
    tax=Decimal("0.00"),
    applied_by=None,
    price_override_approval_id=None,
):
    """
    Add a product or product variant to a draft sale.
    """
    sale = Sale.objects.select_for_update().prefetch_related("payments").get(pk=sale.pk)
    ensure_business_day_open(
        business=sale.business,
        branch=sale.branch,
        business_date=timezone.localtime(sale.created_at).date(),
    )

    if sale.status != "draft":
        raise ValidationError(
            "Items can only be added to a draft sale."
        )

    ensure_sale_has_no_received_payment(sale, action="change items on")

    if sale.business_id != product.business_id:
        raise ValidationError(
            "Product does not belong to this business."
        )

    if not product.is_active:
        raise ValidationError(
            "This product is inactive."
        )

    if quantity <= 0:
        raise ValidationError(
            "Quantity must be greater than zero."
        )

    if variant is not None:

        if variant.business_id != sale.business_id:
            raise ValidationError(
                "Variant does not belong to this business."
            )

        if variant.product_id != product.id:
            raise ValidationError(
                "Variant does not belong to this product."
            )

        if not variant.is_active:
            raise ValidationError(
                "This product variant is inactive."
            )

    standard_price = get_sale_item_standard_price(product=product, variant=variant)
    approval = None
    if unit_price is None:
        unit_price = standard_price
    else:
        unit_price = Decimal(str(unit_price)).quantize(Decimal("0.01"))
        if unit_price <= 0: raise ValidationError("Selling price must be greater than zero.")
        if unit_price != standard_price:
            if not applied_by: raise ValidationError("Price override authorization is required.")
            approval = SalePriceOverrideApproval.objects.select_for_update().filter(
                id=price_override_approval_id, sale=sale, product=product, variant=variant,
                requested_by=applied_by, requested_price=unit_price, quantity=quantity, status="approved",
            ).first()
            if not approval: raise ValidationError("A valid approved price override is required.")
            if approval.original_price != standard_price:
                raise ValidationError("The product price changed after approval. Request a new override.")

    item = SaleItem.objects.create(
        sale=sale,
        product=product,
        variant=variant,
        quantity=quantity,
        unit_price=unit_price,
        discount=discount,
        tax=tax,
    )

    if approval:
        approval.status = "used"; approval.used_at = timezone.now()
        approval.save(update_fields=["status", "used_at", "updated_at"])

    calculate_sale_totals(sale)

    return item


@transaction.atomic
def apply_sale_discounts(*, sale, discounts, applied_by, approval_id=None):
    sale = Sale.objects.select_for_update().prefetch_related("payments").get(pk=sale.pk)
    ensure_business_day_open(
        business=sale.business,
        branch=sale.branch,
        business_date=timezone.localtime(sale.created_at).date(),
    )
    if sale.status != "draft":
        raise ValidationError("Discounts can only be applied to draft sales.")
    ensure_sale_has_no_received_payment(sale, action="change discounts on")
    if applied_by.business_id != sale.business_id:
        raise ValidationError("You do not have access to this sale.")
    if applied_by.branch_id != sale.branch_id:
        raise ValidationError("You do not have access to this branch.")
    from accounts.permissions import validate_sale_discount_permission
    approval = None
    manual_discounts = []
    now = timezone.now()
    sale_items = {item.id: item for item in sale.items.select_for_update().all()}
    for data in discounts:
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        promotion_id = data.get("promotion_id")
        if promotion_id is None:
            if amount > 0:
                manual_discounts.append({"item_id": data["item_id"], "amount": amount})
            continue
        item = sale_items.get(data["item_id"])
        promotion = Promotion.objects.filter(
            pk=promotion_id,
            business_id=sale.business_id,
            product_id=item.product_id if item else None,
            is_active=True,
        ).filter(Q(branch__isnull=True) | Q(branch_id=sale.branch_id)).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now)
        ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).first()
        if not item or not promotion:
            raise ValidationError("This promotion is no longer valid for the sale item.")
        gross = (item.quantity * item.unit_price).quantize(Decimal("0.01"))
        expected = money(
            gross * promotion.discount_value / Decimal("100")
            if promotion.discount_type == "percentage"
            else item.quantity * promotion.discount_value
        )
        expected = min(expected, gross)
        if amount < expected:
            raise ValidationError("The promotion discount does not match the configured offer.")
        remainder = amount - expected
        if remainder > 0:
            manual_discounts.append({"item_id": item.id, "amount": remainder})
    try:
        if manual_discounts:
            validate_sale_discount_permission(user=applied_by, sale=sale, discounts=manual_discounts)
    except ValidationError:
        if not approval_id:
            raise
        approval = SaleDiscountApproval.objects.select_for_update().filter(
            id=approval_id,
            sale=sale,
            business=sale.business,
            branch=sale.branch,
            requested_by=applied_by,
            status="approved",
        ).first()
        if not approval:
            raise ValidationError("A valid approved discount authorization is required.")
        requested_summary = calculate_discount_request_summary(sale=sale, discounts=discounts)
        if requested_summary["discount_amount"] != approval.requested_discount_amount:
            raise ValidationError("The discount amount no longer matches the approved request.")
        if requested_summary["percentage"] != approval.requested_percentage:
            raise ValidationError("The discount percentage no longer matches the approved request.")
    if sale.is_held:
        raise ValidationError("Resume the held sale before applying discounts.")
    supplied_ids = set()
    for data in discounts:
        item_id = data["item_id"]
        if item_id in supplied_ids:
            raise ValidationError("Duplicate sale item discount.")
        supplied_ids.add(item_id)
        item = sale_items.get(item_id)
        if not item:
            raise ValidationError("Sale item does not belong to this sale.")
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        line_subtotal = (item.quantity * item.unit_price).quantize(Decimal("0.01"))
        if amount < 0:
            raise ValidationError("Discount cannot be negative.")
        if amount > line_subtotal:
            raise ValidationError(f"Discount for {item.product.name} cannot exceed {line_subtotal}.")
        item.discount = amount
        item.save(update_fields=["discount"])
    for item_id, item in sale_items.items():
        if item_id not in supplied_ids and item.discount != Decimal("0.00"):
            item.discount = Decimal("0.00")
            item.save(update_fields=["discount"])
    calculate_sale_totals(sale)
    sale.refresh_from_db()
    if approval:
        approval.status = "used"
        approval.used_at = timezone.now()
        approval.save(update_fields=["status", "used_at", "updated_at"])
    return sale


@transaction.atomic
def complete_sale(
    *,
    sale,
    payments,
    credit_override_id=None,
    include_existing_payments=False,
    loyalty_points_to_redeem=0,
):
    """
    Complete a sale.

    Supports:
    - Cash
    - M-Pesa
    - Bank
    - Credit
    - Split payments
    - Cash overpayment and change
    - Payment references
    - Stock deduction
    - Inventory transactions
    """
    sale = (
        Sale.objects.select_for_update()
        .select_related(
            "business",
            "branch",
            "cashier",
            "customer",
            "salesperson",
        )
        .get(pk=sale.pk)
    )

    if sale.status == "completed":
        return sale

    ensure_business_day_open(
        business=sale.business,
        branch=sale.branch,
        business_date=timezone.localtime(sale.created_at).date(),
    )

    from businesses.models import CashPOSSettings
    cash_settings, _ = CashPOSSettings.objects.get_or_create(business=sale.business)
    shift = CashierShift.objects.filter(
        business=sale.business,
        branch=sale.branch,
        cashier=sale.cashier,
        shift_date=timezone.localdate(),
        status="open",
    ).first()
    if cash_settings.require_open_shift and not shift:
        raise ValidationError(
            "Open your cashier shift before completing sales."
        )

    if sale.status != "draft":
        raise ValidationError(
            "Only draft sales can be completed."
        )

    if not sale.items.exists():
        raise ValidationError(
            "Cannot complete a sale with no items."
        )

    # Recalculate the commercial sale total first.
    calculate_sale_totals(sale)

    sale_total = money(sale.total)

    if sale_total < Decimal("0.00"):
        raise ValidationError("Sale total cannot be negative.")

    # Loyalty is not a SalePayment and does not rewrite Sale.total.
    # Validate and snapshot the requested points before any payment,
    # stock or accounting mutation.
    from customers.loyalty_services import (
        get_sale_payable_total,
        prepare_sale_loyalty_redemption,
    )

    requested_loyalty_points = int(
        loyalty_points_to_redeem or 0
    )

    if requested_loyalty_points < 0:
        raise ValidationError(
            "Loyalty redemption points cannot be negative."
        )

    prepare_sale_loyalty_redemption(
        sale=sale,
        requested_points=requested_loyalty_points,
    )

    sale.refresh_from_db(
        fields=[
            "loyalty_points_redeemed",
            "loyalty_redemption_value",
            "updated_at",
        ]
    )

    payable_total = money(
        get_sale_payable_total(sale)
    )

    if payable_total == Decimal("0.00") and payments:
        raise ValidationError(
            "A fully loyalty-funded sale must not contain "
            "an external payment."
        )

    if not payments:
        existing_received = (
            get_sale_received_amount(sale)
            if include_existing_payments
            else Decimal("0.00")
        )
        if existing_received != payable_total:
            raise ValidationError("At least one payment is required.")

    existing_received = (
        get_sale_received_amount(sale)
        if include_existing_payments
        else Decimal("0.00")
    )
    if existing_received > payable_total:
        raise ValidationError(
            "Received payments exceed the amount due after loyalty. "
            "This sale requires manager review."
        )

    total_applied = money(existing_received)

    validated_payments = []

    if len(payments) > MAX_SPLIT_PAYMENTS:
        raise ValidationError("Too many payment allocations.")
    validate_duplicate_references(payments)

    payment_methods = [payment.get("payment_method") for payment in payments]

    if len(payment_methods) != len(set(payment_methods)):
        raise ValidationError(
            "Each payment method may only be included once in a split payment."
        )

    # Fix non-cash allocations first. Cash is physical tender and may exceed only
    # the balance left after the exact bank/M-PESA/credit allocations.
    ordered_payments = sorted(
        payments,
        key=lambda payment: payment.get("payment_method") == "cash",
    )

    for payment in ordered_payments:

        payment_method = payment.get("payment_method")

        if payment_method not in {
            "cash",
            "mpesa",
            "bank",
            "card",
            "cheque",
            "credit",
        }:
            raise ValidationError(
                f"Invalid payment method: "
                f"{payment_method}"
            )

        payment_method_obj = validate_payment_method_enabled(
            business=sale.business,
            branch=sale.branch,
            payment_method=payment_method,
        )
        
        # Cash uses amount_received.
        # M-Pesa/Bank normally use amount.
        payment_override = None
        if payment_method == "cash":

            amount_received = money(
                payment.get(
                    "amount_received",
                    payment.get("amount", "0.00"),
                )
            )

            if amount_received <= 0:
                raise ValidationError(
                    "Cash amount received must be greater than zero."
                )

            # Cash applied to the sale cannot exceed
            # the remaining balance.
            remaining = money(payable_total - total_applied)

            if remaining <= Decimal("0.00"):
                raise ValidationError(
                    "Cash payment is not required because the sale is already fully allocated."
                )

            amount_applied = money(min(amount_received, remaining))

            change_amount = money(amount_received - amount_applied)

        else:

            if "amount" not in payment:
                raise ValidationError(
                    f"Amount is required for "
                    f"{payment_method} payment."
                )

            amount_applied = money(payment["amount"])

            if amount_applied <= 0:
                raise ValidationError(
                    "Payment amount must be greater than zero."
                )

            amount_received = amount_applied
            change_amount = Decimal("0.00")

            remaining = money(payable_total - total_applied)
            if amount_applied > remaining:
                raise ValidationError(
                    f"{payment_method.replace('_', ' ').title()} payment "
                    "cannot exceed the remaining amount due."
                )

        reference = str(payment.get("reference") or "").strip() or None
        supplied_details = payment.get("payment_details") or {}
        if not isinstance(supplied_details, dict):
            raise ValidationError("Payment details must be an object.")
        payment_details = {}

        entry_mode = str(supplied_details.get("entry_mode", "")).strip().lower()
        if payment_method in {"mpesa", "bank"} and entry_mode in {"manual", "stk", "provider"}:
            payment_details["entry_mode"] = entry_mode

        if payment_method == "card":
            if not reference:
                raise ValidationError("Card transaction reference is required.")
            last4 = str(supplied_details.get("card_last4", "")).strip()
            if last4 and (len(last4) != 4 or not last4.isdigit()):
                raise ValidationError(
                    "Card last four digits must contain exactly 4 digits."
                )
            payment_details = {
                key: str(supplied_details[key]).strip()[:100]
                for key in ("card_last4", "authorization_code", "terminal_reference")
                if supplied_details.get(key) not in (None, "")
            }

        if payment_method == "cheque":
            cheque_number = str(supplied_details.get("cheque_number", "")).strip()
            bank_name = str(supplied_details.get("bank_name", "")).strip()
            cheque_date = str(supplied_details.get("cheque_date", "")).strip()
            if not cheque_number:
                raise ValidationError("Cheque number is required.")
            if not bank_name:
                raise ValidationError("Cheque bank is required.")
            if not cheque_date:
                raise ValidationError("Cheque date is required.")
            try:
                datetime.strptime(cheque_date, "%Y-%m-%d")
            except ValueError as exc:
                raise ValidationError("Cheque date must be a valid date.") from exc
            reference = reference or cheque_number
            payment_details = {
                "cheque_number": cheque_number[:100],
                "bank_name": bank_name[:100],
                "cheque_date": cheque_date,
            }
            if SalePayment.objects.filter(
                sale__business=sale.business,
                payment_method="cheque",
                payment_details__bank_name__iexact=bank_name,
                payment_details__cheque_number__iexact=cheque_number,
            ).exclude(sale=sale).exists():
                raise ValidationError("This cheque bank and cheque number have already been used.")

        # Externally confirmed electronic payments must carry their terminal reference.
        if payment_method in {"mpesa", "bank", "card"}:
            if not reference:
                raise ValidationError(
                    f"Reference is required for "
                    f"{payment_method} payment."
                )

        validate_payment_reference_unique(
            sale=sale,
            payment_method=payment_method,
            reference=reference,
        )

        required_override_action = None
        if getattr(sale.cashier, "role", "") not in {"owner", "manager"}:
            if payment_method == "mpesa" and entry_mode == "manual":
                required_override_action = "manual_mpesa"
            elif payment_method_obj.requires_manager:
                required_override_action = "restricted_payment_method"

        if required_override_action:
            if (
                required_override_action == "restricted_payment_method"
                and not payment.get("override_approval_id")
            ):
                raise ValidationError(
                    f"{payment_method.replace('_', ' ').title()} payment requires manager authorization."
                )
            payment_override = validate_sale_payment_override(
                approval_id=payment.get("override_approval_id"),
                sale=sale,
                requested_by=sale.cashier,
                action=required_override_action,
                payment_method=payment_method,
                amount=amount_applied,
                reference=reference,
            )
        elif payment.get("override_approval_id"):
            raise ValidationError(
                "A payment authorization was supplied for a payment that does not require it."
            )

        total_applied = money(total_applied + amount_applied)

        validated_payments.append({
            "amount": amount_applied,
            "amount_received": amount_received,
            "change_amount": change_amount,
            "payment_method": payment_method,
            "reference": reference,
            "payment_details": payment_details,
            "payment_override": payment_override,
        })

    approval_ids = [
        payment["payment_override"].id
        for payment in validated_payments
        if payment.get("payment_override") is not None
    ]
    if len(approval_ids) != len(set(approval_ids)):
        raise ValidationError(
            "Each manager payment authorization may only be used once."
        )

    # External tenders settle the amount remaining after
    # the separately recorded loyalty redemption.
    if total_applied != payable_total:
        raise ValidationError(
            "Payment total must equal the amount due after loyalty. "
            f"Commercial total: {sale_total}, "
            f"Loyalty redemption: "
            f"{money(sale.loyalty_redemption_value)}, "
            f"Amount due: {payable_total}, "
            f"Paid: {total_applied}."
        )

    # A split M-PESA tender must already be confirmed before stock changes.
    for payment in validated_payments:
        if payment["payment_method"] != "mpesa":
            continue
        if payment.get("payment_details", {}).get("entry_mode") == "manual":
            continue
        reference = str(payment.get("reference") or "").strip().upper()
        verified_payment = SalePayment.objects.filter(
            sale=sale,
            payment_method="mpesa",
            reference__iexact=reference,
        ).first()
        if not verified_payment:
            raise ValidationError("M-PESA payment is not verified.")
        verified_stk = MpesaSTKRequest.objects.filter(
            sale=sale,
            payment=verified_payment,
            purpose="split_tender",
            status="success",
        ).exists()
        if not verified_stk:
            raise ValidationError(
                "M-PESA tender has not been confirmed by Safaricom."
            )
        if Decimal(str(verified_payment.amount)) != payment["amount"]:
            raise ValidationError(
                "M-PESA tender amount does not match the verified payment."
            )

    # Credit authorization and limits must pass before any stock is mutated.
    for payment in validated_payments:
        if payment["payment_method"] == "credit":
            validate_customer_credit(
                customer=sale.customer,
                amount=payment["amount"],
                override_id=credit_override_id,
            )

    # Validate products and stock before changing anything.
    from inventory.models import Stock, StockBatch, VariantStock

    batch_remaining = {}
    sale_items = list(sale.items.select_related(
        "product",
        "variant",
    ))
    for item in sale_items:

        product = item.product
        variant = item.variant

        if not product.is_active:
            raise ValidationError(
                f"{product.name} is inactive."
            )

        if product.business_id != sale.business_id:
            raise ValidationError(
                f"{product.name} does not belong "
                "to this business."
            )

        if variant is not None:

            if variant.product_id != product.id:
                raise ValidationError(
                    "Sale item variant does not belong to its product."
                )

            if variant.business_id != sale.business_id:
                raise ValidationError(
                    "Sale item variant does not belong to this business."
                )

            if not variant.is_active:
                raise ValidationError(
                    f"{product.name} variant {variant.sku} is inactive."
                )

        if not product.track_stock:
            continue

        if variant is not None:
            stock = (
                VariantStock.objects
                .select_for_update()
                .filter(
                    business=sale.business,
                    branch=sale.branch,
                    warehouse__is_default=True,
                    product=product,
                    variant=variant,
                )
                .first()
            )
            item_name = f"{product.name} ({variant.sku})"
        else:
            stock = (
                Stock.objects
                .select_for_update()
                .filter(
                    business=sale.business,
                    branch=sale.branch,
                    warehouse__is_default=True,
                    product=product,
                )
                .first()
            )
            item_name = product.name

        if not stock:
            raise ValidationError(
                f"No stock record exists for {item_name}."
            )

        if stock.quantity < item.quantity:
            raise ValidationError(
                f"Insufficient stock for {item_name}. "
                f"Available: {stock.quantity}, "
                f"Requested: {item.quantity}."
            )

        batches = sorted(
            list(
                StockBatch.objects.select_for_update()
                .filter(
                    business=sale.business,
                    warehouse=stock.warehouse,
                    product=product,
                    variant=variant,
                )
                .order_by("received_at", "id")
            ),
            key=lambda batch: (
                batch.expires_at is None,
                batch.expires_at or timezone.localdate(),
                batch.received_at,
                batch.id,
            ),
        )
        if batches:
            eligible = [
                batch for batch in batches
                if not batch.expires_at or batch.expires_at >= timezone.localdate()
            ]
            available = sum(
                (batch_remaining.get(batch.id, batch.quantity) for batch in eligible),
                Decimal("0"),
            )
            if available < item.quantity:
                raise ValidationError(
                    f"Insufficient unexpired batch stock for {item_name}. "
                    f"Available: {available}, requested: {item.quantity}. "
                    "Remove expired stock or register an unexpired batch."
                )

            remaining_to_allocate = item.quantity
            for batch in eligible:
                remaining = batch_remaining.setdefault(batch.id, batch.quantity)
                quantity = min(remaining, remaining_to_allocate)
                if quantity > 0:
                    batch_remaining[batch.id] = remaining - quantity
                    remaining_to_allocate -= quantity
                if remaining_to_allocate <= 0:
                    break

    # Deduct stock only after ALL validation passes.
    for item in sale_items:
        product = item.product
        if product.track_stock:
            record_stock_transaction(
                business=sale.business,
                branch=sale.branch,
                product=product,
                variant=item.variant,
                transaction_type="sale",
                quantity=-item.quantity,
                created_by=sale.cashier,
                reference=sale.sale_number,
                notes=f"Sale {sale.sale_number}",
            )

    for batch_id, quantity in batch_remaining.items():
        StockBatch.objects.filter(pk=batch_id).update(quantity=quantity)

    # Create received-payment records and post unpaid credit to the debt ledger.
    for payment in validated_payments:

        if payment["payment_method"] == "credit":
            create_credit_debt(
                sale=sale,
                amount=payment["amount"],
                override_id=credit_override_id,
            )
            continue

        if (
            payment["payment_method"] == "mpesa"
            and payment.get("payment_details", {}).get("entry_mode") != "manual"
        ):
            existing_mpesa = SalePayment.objects.select_for_update().filter(
                sale=sale,
                payment_method="mpesa",
                reference__iexact=payment["reference"],
            ).first()
            if not existing_mpesa:
                raise ValidationError("M-PESA payment has not been verified.")
            if existing_mpesa.amount != payment["amount"]:
                raise ValidationError(
                    "Verified M-PESA amount does not match the split tender."
                )
            continue

        sale_payment = SalePayment.objects.create(
            sale=sale,
            amount=payment["amount"],
            amount_received=payment["amount_received"],
            change_amount=payment["change_amount"],
            payment_method=payment["payment_method"],
            reference=payment["reference"],
            payment_details=payment.get("payment_details", {}),
        )
        audit_sale_payment(
            payment=sale_payment,
            actor=sale.cashier,
            manual_reference=(
                payment["payment_method"] == "bank"
                or payment.get("payment_details", {}).get("entry_mode") == "manual"
            ),
        )
        payment["created_payment"] = sale_payment
        if payment["payment_method"] in {"card", "cheque"}:
            PaymentSettlement.objects.get_or_create(
                payment=sale_payment,
                defaults={
                    "business": sale.business,
                    "branch": sale.branch,
                    "expected_amount": sale_payment.amount,
                    "status": "pending",
                },
            )

    if sale.salesperson:
        rate = Decimal(str(getattr(sale.salesperson, "commission_rate", 0)))
        sale.commission_rate = rate
        sale.commission_amount = (sale.total * rate / Decimal("100")).quantize(Decimal("0.01"))
        sale.save(update_fields=["commission_rate", "commission_amount"])

    sale.status = "completed"

    sale.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    try:
        # Debit the customer's points only after the sale has
        # reached completed status. The outer transaction means
        # accounting/completion failure rolls the debit back.
        from customers.loyalty_services import (
            commit_sale_loyalty_redemption,
        )

        commit_sale_loyalty_redemption(
            sale=sale,
            created_by=sale.cashier,
        )

        post_sale_to_accounting(sale=sale)

        # Loyalty is awarded only after the sale has
        # completed and accounting posting succeeds.
        # The loyalty service is idempotent.
        from customers.loyalty_services import (
            award_sale_loyalty_points,
        )

        award_sale_loyalty_points(
            sale=sale,
            created_by=sale.cashier,
        )

    except Exception:
        # Keep the operational status truthful even on database setups where
        # the sale table is not using a transactional storage engine.
        sale.status = "draft"
        sale.save(update_fields=["status", "updated_at"])
        raise

    # Consume payment authorizations only after stock, payment creation and
    # accounting have all succeeded. The surrounding transaction rolls every
    # change back if any later operation fails.
    for payment in validated_payments:
        approval = payment.get("payment_override")
        if approval is None:
            continue
        approval = consume_sale_payment_override(approval=approval)
        sale_payment = payment.get("created_payment")
        PaymentAuditLog.objects.create(
            business=sale.business,
            branch=sale.branch,
            sale=sale,
            payment=sale_payment,
            action="manager_override",
            actor=sale.cashier,
            details={
                "approval_id": approval.id,
                "action": approval.action,
                "payment_method": payment["payment_method"],
                "amount": str(payment["amount"]),
                "reference": payment.get("reference") or "",
                "approved_by_id": approval.reviewed_by_id,
            },
        )

    # Consume an approval only after every sale operation has succeeded.
    if credit_override_id and any(
        payment["payment_method"] == "credit"
        for payment in validated_payments
    ):
        override = CustomerCreditOverride.objects.select_for_update().filter(
            id=credit_override_id,
            customer=sale.customer,
            business=sale.business,
            used=False,
        ).first()
        if not override:
            raise ValidationError("Credit override is invalid or has already been used.")
        override.used = True
        override.used_at = timezone.now()
        override.sale = sale
        override.save(update_fields=["used", "used_at", "sale"])

    return sale


@transaction.atomic
def settle_payment(*, settlement, reviewed_by, settled_amount, settlement_reference, settlement_date, processing_fee=Decimal("0.00")):
    settlement = PaymentSettlement.objects.select_for_update().select_related("payment", "business", "branch").get(pk=settlement.pk)
    if settlement.status != "pending":
        raise ValidationError("Only pending settlements can be settled.")
    if reviewed_by.business_id != settlement.business_id:
        raise ValidationError("You do not have access to this settlement.")
    if reviewed_by.role == "manager" and reviewed_by.branch_id != settlement.branch_id:
        raise ValidationError("You do not have access to this settlement.")
    expected = money(settlement.expected_amount)
    amount = money(settled_amount)
    fee = money(processing_fee)
    if amount < Decimal("0.00") or fee < Decimal("0.00"):
        raise ValidationError("Settlement amount and processing fee cannot be negative.")
    if settlement.payment.payment_method == "card":
        if money(amount + fee) != expected:
            raise ValidationError("Bank settlement plus processing fee must equal the original card payment.")
    elif settlement.payment.payment_method == "cheque":
        if fee != Decimal("0.00"):
            raise ValidationError("Cheque clearance cannot contain a card processing fee.")
        if amount != expected:
            raise ValidationError("Cleared cheque amount must equal the cheque payment amount.")
    else:
        raise ValidationError("This payment does not require settlement tracking.")
    reference = str(settlement_reference or "").strip()
    if not reference:
        raise ValidationError("Settlement reference is required.")
    settlement.status = "settled"
    settlement.settled_amount = expected
    settlement.processing_fee = fee
    settlement.net_settled_amount = amount
    settlement.settlement_reference = reference
    settlement.settlement_date = settlement_date
    settlement.failure_reason = ""
    settlement.reviewed_by = reviewed_by
    settlement.reviewed_at = timezone.now()
    settlement.save(update_fields=["status", "settled_amount", "processing_fee", "net_settled_amount", "settlement_reference", "settlement_date", "failure_reason", "reviewed_by", "reviewed_at", "updated_at"])
    post_payment_settlement(settlement=settlement, created_by=reviewed_by)
    return settlement


@transaction.atomic
def fail_payment_settlement(*, settlement, reviewed_by, reason, recovery_customer=None):
    settlement = PaymentSettlement.objects.select_for_update().select_related("payment", "payment__sale").get(pk=settlement.pk)
    if settlement.status != "pending":
        raise ValidationError("Only pending settlements can be marked failed.")
    if reviewed_by.business_id != settlement.business_id:
        raise ValidationError("You do not have access to this settlement.")
    if reviewed_by.role == "manager" and reviewed_by.branch_id != settlement.branch_id:
        raise ValidationError("You do not have access to this settlement.")
    cleaned_reason = str(reason or "").strip()
    if len(cleaned_reason) < 3:
        raise ValidationError("Failure reason is required.")
    if settlement.payment.payment_method == "cheque":
        if recovery_customer is None:
            raise ValidationError("A customer is required for bounced cheque recovery.")
        if recovery_customer.business_id != settlement.business_id:
            raise ValidationError("Recovery customer belongs to another business.")
        if not recovery_customer.is_active:
            raise ValidationError("Recovery customer is inactive.")
        settlement.recovery_customer = recovery_customer
    settlement.status = "failed"
    settlement.failure_reason = cleaned_reason
    settlement.reviewed_by = reviewed_by
    settlement.reviewed_at = timezone.now()
    settlement.save(update_fields=["status", "failure_reason", "recovery_customer", "reviewed_by", "reviewed_at", "updated_at"])
    PaymentAuditLog.objects.create(
        business=settlement.business,
        branch=settlement.branch,
        sale=settlement.payment.sale,
        payment=settlement.payment,
        action="settlement_failed",
        actor=reviewed_by,
        details={"reason": cleaned_reason, "payment_method": settlement.payment.payment_method},
    )
    if settlement.payment.payment_method == "cheque":
        reference = f"BOUNCED-SETTLEMENT-{settlement.id}"
        CustomerDebtTransaction.objects.get_or_create(
            customer=recovery_customer,
            business=settlement.business,
            branch=settlement.branch,
            sale=settlement.payment.sale,
            transaction_type="credit_sale",
            reference=reference,
            defaults={"amount": money(settlement.expected_amount), "due_date": timezone.localdate() + timedelta(days=recovery_customer.credit_days)},
        )
        post_bounced_cheque(settlement=settlement, created_by=reviewed_by)
    return settlement


@transaction.atomic
def complete_paid_draft_sale(*, sale, payments, credit_override_id=None):
    sale = (
        Sale.objects.select_for_update()
        .prefetch_related("payments", "items")
        .get(pk=sale.pk)
    )
    if sale.status != "draft":
        raise ValidationError("Only draft sales can be recovered.")
    if sale.is_held:
        raise ValidationError("Held sales must use the normal hold/resume workflow.")

    calculate_sale_totals(sale)
    sale.refresh_from_db()
    received = get_sale_received_amount(sale)
    if received <= 0:
        raise ValidationError("This sale has no received payments to recover.")
    if received > sale.total:
        raise ValidationError(
            "Payments exceed the sale total. Manager review is required."
        )
    return complete_sale(
        sale=sale,
        payments=payments,
        credit_override_id=credit_override_id,
        include_existing_payments=True,
    )


@transaction.atomic
def cancel_sale(*, sale, cancelled_by=None, reason=None):
    """Cancel a draft sale or reverse an eligible completed sale."""
    sale = (
        Sale.objects.select_for_update()
        .select_related("business", "branch", "cashier")
        .get(pk=sale.pk)
    )
    ensure_business_day_open(
        business=sale.business,
        branch=sale.branch,
        business_date=timezone.localtime(sale.created_at).date(),
    )

    if sale.status == "draft":
        ensure_sale_has_no_received_payment(sale, action="cancel")

    if sale.status == "cancelled":
        raise ValidationError(
            "Sale is already cancelled."
        )

    if sale.status not in ["draft", "completed"]:
        raise ValidationError(
            f"Cannot cancel sale with status '{sale.status}'."
        )

    # --------------------------------------------------
    # DRAFT SALE
    # --------------------------------------------------

    if sale.status == "draft":

        sale.status = "cancelled"

        sale.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        return sale

    # --------------------------------------------------
    # COMPLETED SALE
    # --------------------------------------------------

    reverse_credit_debt(sale=sale)

    for item in sale.items.select_related(
        "product",
        "variant",
    ):

        product = item.product

        if not product.track_stock:
            continue

        record_stock_transaction(
            business=sale.business,
            branch=sale.branch,
            product=product,
            variant=item.variant,
            transaction_type="sale_return",
            quantity=item.quantity,
            created_by=cancelled_by or sale.cashier,
            reference=f"CANCEL-{sale.sale_number}",
            notes=(
                f"Cancellation of sale "
                f"{sale.sale_number}"
            ),
        )

    sale.status = "cancelled"
    sale.commission_amount = Decimal("0.00")

    sale.save(
        update_fields=[
            "status",
            "commission_amount",
            "updated_at",
        ]
    )

    return sale


@transaction.atomic
def refund_sale(
    *,
    sale,
    created_by=None,
    reason="",
):
    """
    Refund a completed sale.

    Restores stock and creates reverse
    inventory transactions.
    """

    if sale.status != "completed":
        raise ValidationError(
            "Only completed sales can be refunded."
        )

    if not sale.items.exists():
        raise ValidationError(
            "Cannot refund a sale with no items."
        )

    # Restore stock to the exact product/variant originally sold.
    for item in sale.items.select_related(
        "product",
        "variant",
    ):

        product = item.product

        if product.track_stock:

            record_stock_transaction(
                business=sale.business,
                branch=sale.branch,
                product=product,
                variant=item.variant,
                transaction_type="sale_return",
                quantity=item.quantity,
                created_by=created_by,
                reference=f"REFUND-{sale.sale_number}",
                notes=(
                    f"Refund for sale "
                    f"{sale.sale_number}. "
                    f"{reason}"
                ),
            )

    sale.status = "cancelled"

    sale.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    return sale


@transaction.atomic
def create_sale_return(
    *,
    sale,
    returned_by,
    items,
    return_number,
    reason=None,
    refund_payments=None,
):
    """
    Create and complete a return for a completed sale.

    items format:

    [
        {
            "sale_item": sale_item,
            "quantity": "1",
        }
    ]

    refund_payments format:

    [
        {
            "amount": "60.00",
            "payment_method": "cash",
        }
    ]
    """

    # --------------------------------------------------
    # VALIDATE SALE
    # --------------------------------------------------

    if sale.status != "completed":
        raise ValidationError(
            "Only completed sales can be returned."
        )

    if not items:
        raise ValidationError(
            "At least one item must be returned."
        )

    # --------------------------------------------------
    # PREVENT DUPLICATE RETURN NUMBER
    # --------------------------------------------------

    if SaleReturn.objects.filter(
        return_number=return_number
    ).exists():

        raise ValidationError(
            f"Return number '{return_number}' already exists."
        )

    # --------------------------------------------------
    # CREATE RETURN
    # --------------------------------------------------

    sale_return = SaleReturn.objects.create(
        sale=sale,
        business=sale.business,
        branch=sale.branch,
        returned_by=returned_by,
        return_number=return_number,
        reason=reason,
        status="pending",
    )

    refund_total = Decimal("0.00")

    # --------------------------------------------------
    # PROCESS RETURN ITEMS
    # --------------------------------------------------

    for item_data in items:

        sale_item = item_data["sale_item"]

        quantity = Decimal(
            str(item_data["quantity"])
        )

        # ----------------------------------------------
        # BASIC VALIDATION
        # ----------------------------------------------

        if quantity <= 0:
            raise ValidationError(
                "Return quantity must be greater than zero."
            )

        if sale_item.sale_id != sale.id:
            raise ValidationError(
                "Sale item does not belong to this sale."
            )

        # ----------------------------------------------
        # CALCULATE ALREADY RETURNED
        # ----------------------------------------------

        already_returned = (
            SaleReturnItem.objects
            .filter(
                sale_item=sale_item,
                sale_return__status="completed",
            )
            .aggregate(
                total=models.Sum("quantity")
            )["total"]
            or Decimal("0.00")
        )

        remaining_quantity = (
            sale_item.quantity - already_returned
        )

        if quantity > remaining_quantity:
            raise ValidationError(
                f"Cannot return {quantity} of "
                f"{sale_item.product.name}. "
                f"Only {remaining_quantity} remaining."
            )

        # ----------------------------------------------
        # CALCULATE REFUND
        # ----------------------------------------------

        if sale_item.quantity <= 0:
            raise ValidationError("Original sale item quantity is invalid.")
        refund_amount = ((sale_item.line_total / sale_item.quantity) * quantity).quantize(Decimal("0.01"))

        # ----------------------------------------------
        # CREATE RETURN ITEM
        # ----------------------------------------------

        SaleReturnItem.objects.create(
            sale_return=sale_return,
            sale_item=sale_item,
            quantity=quantity,
            refund_amount=refund_amount,
        )

        refund_total += refund_amount

        # ----------------------------------------------
        # RESTORE STOCK
        # ----------------------------------------------

        product = sale_item.product

        if product.track_stock:

            record_stock_transaction(
                business=sale.business,
                branch=sale.branch,
                product=product,
                variant=sale_item.variant,
                transaction_type="sale_return",
                quantity=quantity,
                created_by=returned_by,
                reference=return_number,
                notes=(
                    f"Return {return_number} "
                    f"from sale {sale.sale_number}"
                ),
            )

    # --------------------------------------------------
    # SAVE REFUND TOTAL
    # --------------------------------------------------

    sale_return.refund_total = refund_total
    sale_return.save(
        update_fields=["refund_total"]
    )

    # --------------------------------------------------
    # VALIDATE REFUND PAYMENTS
    # --------------------------------------------------

    if not refund_payments:
        raise ValidationError(
            "Refund payment is required."
        )

    total_refunded = sum(
        (
            Decimal(str(payment["amount"]))
            for payment in refund_payments
        ),
        Decimal("0.00"),
    )

    total_refunded = total_refunded.quantize(
        Decimal("0.01")
    )

    if total_refunded != refund_total:
        raise ValidationError(
            f"Refund payment total must equal "
            f"refund total. "
            f"Refund total: {refund_total}, "
            f"Paid: {total_refunded}."
        )

    if refund_total > get_remaining_refundable_amount(sale=sale):
        raise ValidationError("Refund exceeds the remaining refundable amount.")

    for payment in refund_payments:
        validate_refund_security(
            sale=sale,
            refund_total=payment["amount"],
            refund_method=payment["payment_method"],
            user=returned_by,
        )

    # --------------------------------------------------
    # CREATE REFUND PAYMENTS
    # --------------------------------------------------

    for payment in refund_payments:

        amount = Decimal(
            str(payment["amount"])
        )

        if amount <= 0:
            raise ValidationError(
                "Refund payment amount must be greater than zero."
            )

        refund = RefundPayment.objects.create(
            sale_return=sale_return,
            amount=amount,
            payment_method=payment["payment_method"],
            reference=payment.get("reference"),
        )
        PaymentAuditLog.objects.create(
            business=sale.business,
            branch=sale.branch,
            sale=sale,
            action="refund_created",
            actor=returned_by,
            details={
                "payment_method": payment["payment_method"],
                "amount": str(money(amount)),
                "reference": refund.reference or "",
            },
        )

    # --------------------------------------------------
    # COMPLETE RETURN
    # --------------------------------------------------
    sale_return.status = "completed"
    sale_return.completed_at = timezone.now()

    sale_return.save(update_fields=["status", "completed_at"])
    post_sale_return_to_accounting(sales_return=sale_return, created_by=returned_by)
    for refund in sale_return.payments.all():
        post_customer_refund_to_accounting(refund=refund)

    try:
        from compliance.services import queue_credit_note
        from compliance.tasks import send_etims_invoice_task
        document = queue_credit_note(sale_return, submitted_by=returned_by)
        if document:
            transaction.on_commit(lambda: send_etims_invoice_task.delay(document.id), robust=True)
    except Exception:
        # Returns stay operational even if KRA is temporarily unavailable;
        # the fiscal document remains retryable from compliance operations.
        pass

    return sale_return


def get_sale_receipt_data(sale):
    """
    Return complete receipt-ready data for a sale.
    """

    if not sale:
        raise ValidationError(
            "Sale is required."
        )

    items = []

    for item in sale.items.select_related(
        "product",
        "variant",
    ).prefetch_related(
        "variant__values__variant_type",
    ):

        variant_values = []

        if item.variant_id:
            variant_values = [
                {
                    "type": value.variant_type.name,
                    "value": value.name,
                }
                for value in item.variant.values.all()
            ]

        items.append({
            "product": item.product.name,
            "sku": (
                item.variant.sku
                if item.variant_id
                else item.product.sku
            ),
            "variant_id": item.variant_id,
            "variant": variant_values,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "discount": item.discount,
            "tax": item.tax,
            "line_total": item.line_total,
        })

    payments = []

    for payment in sale.payments.all():

        payments.append({
            "payment_method": payment.payment_method,
            "amount": payment.amount,
            "amount_received": payment.amount_received,
            "change_amount": payment.change_amount,
            "reference": payment.reference,
            "created_at": payment.created_at,
        })

    total_paid = sum(
        (
            payment["amount"]
            for payment in payments
        ),
        Decimal("0.00"),
    )

    total_received = sum(
        (
            payment["amount_received"]
            for payment in payments
        ),
        Decimal("0.00"),
    )

    total_change = sum(
        (
            payment["change_amount"]
            for payment in payments
        ),
        Decimal("0.00"),
    )

    return {
        "sale_number": sale.sale_number,
        "status": sale.status,

        "business": sale.business.name,
        "branch": sale.branch.name,

        "cashier": sale.cashier.get_full_name()
        or sale.cashier.username,

        "created_at": sale.created_at,

        "items": items,

        "subtotal": sale.subtotal,
        "discount": sale.discount,
        "tax": sale.tax,
        "total": sale.total,

        "payments": payments,

        "total_paid": total_paid,
        "total_received": total_received,
        "total_change": total_change,
    }

def get_sale_return_summary(*, sale_return):
    """
    Return a complete summary of a return.
    """

    items = sale_return.items.select_related(
        "sale_item__product"
    )

    payments = sale_return.payments.all()

    return {
        "return_number": sale_return.return_number,
        "sale_number": sale_return.sale.sale_number,
        "status": sale_return.status,
        "reason": sale_return.reason,
        "refund_total": sale_return.refund_total,
        "returned_by": sale_return.returned_by.username,
        "created_at": sale_return.created_at,
        "completed_at": sale_return.completed_at,
        "items": [
            {
                "product": item.sale_item.product.name,
                "quantity": item.quantity,
                "refund_amount": item.refund_amount,
            }
            for item in items
        ],
        "payments": [
            {
                "amount": payment.amount,
                "payment_method": payment.payment_method,
                "reference": payment.reference,
            }
            for payment in payments
        ],
    }

def get_return_report(
    *,
    business,
    branch=None,
):
    """
    Return aggregated return information
    for a business or branch.
    """

    queryset = SaleReturn.objects.filter(
        business=business,
        status="completed",
    )

    if branch is not None:
        queryset = queryset.filter(
            branch=branch
        )

    summary = queryset.aggregate(
        total_returns=Count("id"),
        total_refunded=Sum("refund_total"),
    )

    return {
        "total_returns": summary["total_returns"] or 0,
        "total_refunded": (
            summary["total_refunded"]
            or Decimal("0.00")
        ),
    }

def get_refund_payment_report(
    *,
    business,
    branch=None,
):
    """
    Summarize refunds by payment method.
    """

    queryset = RefundPayment.objects.filter(
        sale_return__business=business,
        sale_return__status="completed",
    )

    if branch is not None:
        queryset = queryset.filter(
            sale_return__branch=branch
        )

    return queryset.values(
        "payment_method"
    ).annotate(
        total=Sum("amount"),
        count=Count("id"),
    ).order_by(
        "payment_method"
    )
