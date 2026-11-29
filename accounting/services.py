from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Account, AccountingPeriod, JournalEntry, JournalLine


DEFAULT_ACCOUNTS = [
    ("1000", "Cash", "asset"),
    ("1010", "Bank", "asset"),
    ("1020", "M-PESA", "asset"),
    ("1030", "Card Clearing", "asset"),
    ("1040", "Petty Cash", "asset"),
    ("1100", "Accounts Receivable", "asset"),
    ("1110", "Cheques Receivable", "asset"),
    ("1200", "Inventory", "asset"),
    ("1210", "Input VAT", "asset"),
    ("1300", "Fixed Assets", "asset"),
    ("1310", "Accumulated Depreciation", "asset"),
    ("2000", "Accounts Payable", "liability"),
    ("2010", "Customer Refunds Payable", "liability"),
    ("2100", "VAT Payable", "liability"),
    ("2200", "Payroll Payable", "liability"),
    ("2210", "PAYE Payable", "liability"),
    ("2220", "SHIF Payable", "liability"),
    ("2230", "NSSF Payable", "liability"),
    ("2240", "Affordable Housing Levy Payable", "liability"),
    ("2250", "Payroll Deductions Payable", "liability"),
    ("3000", "Owner Equity", "equity"),
    ("3100", "Retained Earnings", "equity"),
    ("4000", "Sales Revenue", "revenue"),
    ("4010", "Sales Returns", "revenue"),
    ("5000", "Cost of Goods Sold", "expense"),
    ("5100", "Operating Expenses", "expense"),
    ("5200", "Payroll Expense", "expense"),
    ("5300", "Depreciation Expense", "expense"),
    ("6105", "Card Processing Fees", "expense"),
]


@transaction.atomic
def create_default_chart_of_accounts(*, business):
    accounts = []
    for code, name, account_type in DEFAULT_ACCOUNTS:
        account, _ = Account.objects.get_or_create(
            business=business,
            code=code,
            defaults={
                "name": name,
                "account_type": account_type,
                "is_system": True,
            },
        )
        accounts.append(account)
    return accounts


def generate_journal_number():
    return f"JE-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


def validate_journal_balance(*, lines):
    if len(lines) < 2:
        raise ValidationError("A journal entry requires at least two lines.")
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    for line in lines:
        debit = Decimal(str(line.get("debit", "0") or "0"))
        credit = Decimal(str(line.get("credit", "0") or "0"))
        if debit < 0 or credit < 0:
            raise ValidationError("Debit and credit cannot be negative.")
        if debit > 0 and credit > 0:
            raise ValidationError("A journal line cannot contain both debit and credit.")
        if debit == 0 and credit == 0:
            raise ValidationError("Every journal line requires either a debit or a credit.")
        total_debit += debit
        total_credit += credit
    total_debit = total_debit.quantize(Decimal("0.01"))
    total_credit = total_credit.quantize(Decimal("0.01"))
    if total_debit != total_credit:
        raise ValidationError(f"Journal entry is not balanced. Debit: {total_debit}, Credit: {total_credit}.")
    if total_debit <= 0:
        raise ValidationError("Journal entry total must be greater than zero.")
    return {"total_debit": total_debit, "total_credit": total_credit}

def validate_accounting_period(*, business, entry_date):
    entry_date = entry_date or timezone.localdate()
    period = AccountingPeriod.objects.filter(business=business, start_date__lte=entry_date, end_date__gte=entry_date).select_related("financial_year").first()
    if not period:
        return None  # Backward compatible until the business enables period controls.
    if period.status != "open" or period.financial_year.status != "open":
        raise ValidationError(f"Accounting period {period.name} is {period.status}; postings are locked.")
    return period


@transaction.atomic
def create_journal_entry(*, business, branch, lines, created_by, entry_date=None, description=None, source_type="manual", source_reference=None, auto_post=False, reversed_from=None, reversal_reason=""):
    if not business:
        raise ValidationError("Business is required.")
    if not branch:
        raise ValidationError("Branch is required.")
    if branch.business_id != business.id:
        raise ValidationError("Branch does not belong to this business.")
    validate_journal_balance(lines=lines)
    validate_accounting_period(business=business, entry_date=entry_date or timezone.localdate())
    entry = JournalEntry.objects.create(
        business=business,
        branch=branch,
        entry_number=generate_journal_number(),
        entry_date=entry_date or timezone.localdate(),
        description=description,
        source_type=source_type,
        source_reference=source_reference,
        created_by=created_by,
        reversed_from=reversed_from,
        reversal_reason=reversal_reason,
    )
    for line in lines:
        try:
            account = Account.objects.get(id=line["account_id"], business=business, is_active=True)
        except (Account.DoesNotExist, KeyError):
            raise ValidationError("One of the selected accounts is invalid or inactive.")
        JournalLine.objects.create(
            journal_entry=entry,
            account=account,
            description=line.get("description") or description,
            debit=Decimal(str(line.get("debit", "0") or "0")).quantize(
                Decimal("0.01")
            ),
            credit=Decimal(str(line.get("credit", "0") or "0")).quantize(
                Decimal("0.01")
            ),
        )
    if auto_post:
        entry = post_journal_entry(entry=entry, posted_by=created_by)
    return entry


@transaction.atomic
def post_journal_entry(*, entry, posted_by):
    entry = JournalEntry.objects.select_for_update().prefetch_related("lines").get(pk=entry.pk)
    if entry.status != "draft":
        raise ValidationError("Only draft journal entries can be posted.")
    validate_accounting_period(business=entry.business, entry_date=entry.entry_date)
    lines = list(entry.lines.all())
    if len(lines) < 2:
        raise ValidationError("Journal entry requires at least two lines.")
    total_debit = sum((line.debit for line in lines), Decimal("0.00"))
    total_credit = sum((line.credit for line in lines), Decimal("0.00"))
    if total_debit.quantize(Decimal("0.01")) != total_credit.quantize(Decimal("0.01")):
        raise ValidationError("Journal entry is not balanced.")
    if total_debit <= 0:
        raise ValidationError("Journal entry total must be greater than zero.")
    entry.status = "posted"
    entry.posted_by = posted_by
    entry.posted_at = timezone.now()
    entry.save(update_fields=["status", "posted_by", "posted_at", "updated_at"])
    return entry


@transaction.atomic
def post_sale_to_accounting(*, sale):
    """Create one posted double-entry journal for a completed POS sale."""
    if sale.status != "completed":
        raise ValidationError("Only completed sales can be posted to accounting.")

    existing = JournalEntry.objects.filter(
        business=sale.business,
        source_type="sale",
        source_reference=sale.sale_number,
    ).first()
    if existing:
        return existing

    account_codes = {
        "cash": "1000",
        "bank": "1010",
        "mpesa": "1020",
        "card": "1030",
        "cheque": "1110",
        "receivable": "1100",
        "inventory": "1200",
        "vat": "2100",
        "sales": "4000",
        "cogs": "5000",
    }
    accounts = {}
    for key, code in account_codes.items():
        account = Account.objects.filter(
            business=sale.business,
            code=code,
            is_active=True,
        ).first()
        if not account:
            raise ValidationError(f"Accounting account {code} is missing.")
        accounts[key] = account

    lines = []
    total_payments = Decimal("0.00")
    for payment in sale.payments.all():
        amount = Decimal(str(payment.amount))
        total_payments += amount
        try:
            account = accounts[payment.payment_method]
        except KeyError:
            raise ValidationError(
                f"Unsupported sale payment method: {payment.payment_method}."
            )
        lines.append({
            "account_id": account.id,
            "debit": amount,
            "credit": Decimal("0.00"),
            "description": f"{payment.payment_method.upper()} payment for {sale.sale_number}",
        })

    gross_total = Decimal(str(sale.total))

    loyalty_redemption = Decimal(
        str(
            getattr(
                sale,
                "loyalty_redemption_value",
                "0.00",
            )
            or "0.00"
        )
    ).quantize(Decimal("0.01"))

    if (
        loyalty_redemption < Decimal("0.00")
        or loyalty_redemption > gross_total
    ):
        raise ValidationError(
            "Sale loyalty redemption value is invalid."
        )

    # Loyalty redemption is not a tender and must not become
    # customer receivable. Sale.total remains the commercial
    # total. We record the redeemed value as contra-revenue
    # against the existing sales account so the journal balances.
    if loyalty_redemption > Decimal("0.00"):
        lines.append({
            "account_id": accounts["sales"].id,
            "debit": loyalty_redemption,
            "credit": Decimal("0.00"),
            "description": (
                f"Loyalty redemption {sale.sale_number}"
            ),
        })

    payable_total = (
        gross_total - loyalty_redemption
    ).quantize(Decimal("0.01"))

    credit_amount = (
        payable_total - total_payments
    ).quantize(Decimal("0.01"))

    if credit_amount < 0:
        raise ValidationError(
            "Sale payments exceed the amount due after loyalty."
        )

    if credit_amount > 0:
        if not sale.customer_id:
            raise ValidationError(
                "Credit sale requires a customer."
            )

        lines.append({
            "account_id": accounts["receivable"].id,
            "debit": credit_amount,
            "credit": Decimal("0.00"),
            "description": (
                f"Customer credit {sale.sale_number}"
            ),
        })

    tax_amount = Decimal(str(sale.tax or "0.00"))
    revenue_amount = gross_total - tax_amount
    if revenue_amount < 0:
        raise ValidationError("Sale tax cannot exceed the sale total.")
    if revenue_amount > 0:
        lines.append({
            "account_id": accounts["sales"].id,
            "debit": Decimal("0.00"),
            "credit": revenue_amount,
            "description": f"Sales revenue {sale.sale_number}",
        })
    if tax_amount > 0:
        lines.append({
            "account_id": accounts["vat"].id,
            "debit": Decimal("0.00"),
            "credit": tax_amount,
            "description": f"VAT payable {sale.sale_number}",
        })

    cogs_amount = Decimal("0.00")
    for item in sale.items.select_related("product").all():
        if item.product.track_stock:
            cogs_amount += Decimal(str(item.product.cost_price or "0.00")) * Decimal(str(item.quantity))
    cogs_amount = cogs_amount.quantize(Decimal("0.01"))
    if cogs_amount > 0:
        lines.extend([
            {"account_id": accounts["cogs"].id, "debit": cogs_amount, "credit": Decimal("0.00"), "description": f"Cost of goods sold {sale.sale_number}"},
            {"account_id": accounts["inventory"].id, "debit": Decimal("0.00"), "credit": cogs_amount, "description": f"Inventory issued {sale.sale_number}"},
        ])

    # A fully discounted zero-value sale with zero COGS has no accounting
    # movement. Completing it must not require a fabricated payment or journal.
    if not lines:
        return None

    return create_journal_entry(
        business=sale.business,
        branch=sale.branch,
        created_by=sale.cashier,
        entry_date=sale.created_at.date(),
        source_type="sale",
        source_reference=sale.sale_number,
        description=f"POS Sale {sale.sale_number}",
        lines=lines,
        auto_post=True,
    )


@transaction.atomic
def post_purchase_to_accounting(*, purchase, created_by=None):
    """Post a received purchase as inventory/input VAT against payables."""
    if purchase.status != "received":
        raise ValidationError("Only received purchases can be posted to accounting.")
    existing = JournalEntry.objects.filter(
        business=purchase.business,
        source_type="purchase",
        source_reference=purchase.purchase_number,
    ).first()
    if existing:
        return existing

    accounts = {}
    for key, code, label in [
        ("inventory", "1200", "Inventory"),
        ("input_vat", "1210", "Input VAT"),
        ("payable", "2000", "Accounts Payable"),
    ]:
        account = Account.objects.filter(
            business=purchase.business,
            code=code,
            is_active=True,
        ).first()
        if not account:
            raise ValidationError(f"Accounting account {code} {label} is missing.")
        accounts[key] = account

    subtotal = Decimal(str(purchase.subtotal or "0.00"))
    tax_amount = Decimal(str(purchase.tax_amount or "0.00"))
    total_amount = Decimal(str(purchase.total_amount or "0.00"))
    if total_amount <= 0:
        raise ValidationError("Purchase total must be greater than zero.")

    lines = []
    if subtotal > 0:
        lines.append({"account_id": accounts["inventory"].id, "debit": subtotal, "credit": Decimal("0.00"), "description": f"Inventory received {purchase.purchase_number}"})
    if tax_amount > 0:
        lines.append({"account_id": accounts["input_vat"].id, "debit": tax_amount, "credit": Decimal("0.00"), "description": f"Input VAT {purchase.purchase_number}"})
    lines.append({"account_id": accounts["payable"].id, "debit": Decimal("0.00"), "credit": total_amount, "description": f"Supplier payable {purchase.supplier.name}"})

    return create_journal_entry(
        business=purchase.business,
        branch=purchase.branch,
        created_by=created_by or purchase.created_by,
        entry_date=purchase.purchase_date.date() if hasattr(purchase.purchase_date, "date") else purchase.purchase_date,
        source_type="purchase",
        source_reference=purchase.purchase_number,
        description=f"Purchase {purchase.purchase_number} from {purchase.supplier.name}",
        lines=lines,
        auto_post=True,
    )


@transaction.atomic
def post_supplier_payment_to_accounting(*, payment):
    """Post a supplier payment as a payable reduction against its tender."""
    source_reference = f"SUPPAY-{payment.id}"
    existing = JournalEntry.objects.filter(
        business=payment.business,
        source_type="payment",
        source_reference=source_reference,
    ).first()
    if existing:
        return existing

    payable = Account.objects.filter(
        business=payment.business,
        code="2000",
        is_active=True,
    ).first()
    if not payable:
        raise ValidationError("Accounting account 2000 Accounts Payable is missing.")
    account_code = {"cash": "1000", "bank": "1010", "mpesa": "1020"}.get(payment.payment_method)
    if not account_code:
        raise ValidationError(f"Unsupported supplier payment method: {payment.payment_method}.")
    tender = Account.objects.filter(
        business=payment.business,
        code=account_code,
        is_active=True,
    ).first()
    if not tender:
        raise ValidationError(f"Accounting account {account_code} is missing.")
    amount = Decimal(str(payment.amount))
    if amount <= 0:
        raise ValidationError("Supplier payment must be greater than zero.")

    return create_journal_entry(
        business=payment.business,
        branch=payment.branch,
        created_by=payment.created_by,
        entry_date=payment.payment_date.date() if hasattr(payment.payment_date, "date") else payment.payment_date,
        source_type="payment",
        source_reference=source_reference,
        description=f"Supplier payment to {payment.supplier.name}",
        lines=[
            {"account_id": payable.id, "debit": amount, "credit": Decimal("0.00"), "description": f"Reduce payable {payment.supplier.name}"},
            {"account_id": tender.id, "debit": Decimal("0.00"), "credit": amount, "description": f"{payment.payment_method.upper()} supplier payment"},
        ],
        auto_post=True,
    )


def _decimal(value):
    return Decimal(str(value or "0.00"))


def get_account_normal_balance(account_type):
    return "debit" if account_type in {"asset", "expense"} else "credit"


def calculate_account_balance(*, account, debit, credit):
    debit = _decimal(debit)
    credit = _decimal(credit)
    return debit - credit if get_account_normal_balance(account.account_type) == "debit" else credit - debit


def get_general_ledger(*, business, account, branch=None, date_from=None, date_to=None):
    """Return opening, period movement, and running balance for a posted account ledger."""
    queryset = JournalLine.objects.filter(
        account=account,
        journal_entry__business=business,
        journal_entry__status="posted",
    ).select_related("journal_entry")
    if branch:
        queryset = queryset.filter(journal_entry__branch=branch)

    opening_queryset = queryset.filter(journal_entry__entry_date__lt=date_from) if date_from else queryset.none()
    opening = opening_queryset.aggregate(debit=Sum("debit"), credit=Sum("credit"))
    opening_debit = _decimal(opening["debit"])
    opening_credit = _decimal(opening["credit"])
    opening_balance = calculate_account_balance(account=account, debit=opening_debit, credit=opening_credit)

    period_queryset = queryset
    if date_from:
        period_queryset = period_queryset.filter(journal_entry__entry_date__gte=date_from)
    if date_to:
        period_queryset = period_queryset.filter(journal_entry__entry_date__lte=date_to)
    period_queryset = period_queryset.order_by("journal_entry__entry_date", "journal_entry__id", "id")

    normal_balance = get_account_normal_balance(account.account_type)
    running_balance = opening_balance
    period_debit = Decimal("0.00")
    period_credit = Decimal("0.00")
    transactions = []
    for line in period_queryset:
        debit = _decimal(line.debit)
        credit = _decimal(line.credit)
        period_debit += debit
        period_credit += credit
        running_balance += debit - credit if normal_balance == "debit" else credit - debit
        entry = line.journal_entry
        transactions.append({
            "journal_id": entry.id,
            "entry_number": entry.entry_number,
            "entry_date": str(entry.entry_date),
            "source_type": entry.source_type,
            "source_reference": entry.source_reference,
            "description": line.description or entry.description or "",
            "debit": str(debit.quantize(Decimal("0.01"))),
            "credit": str(credit.quantize(Decimal("0.01"))),
            "running_balance": str(running_balance.quantize(Decimal("0.01"))),
        })

    return {
        "account": {"id": account.id, "code": account.code, "name": account.name, "account_type": account.account_type, "normal_balance": normal_balance},
        "opening": {"debit": str(opening_debit.quantize(Decimal("0.01"))), "credit": str(opening_credit.quantize(Decimal("0.01"))), "balance": str(opening_balance.quantize(Decimal("0.01")))},
        "period": {"debit": str(period_debit.quantize(Decimal("0.01"))), "credit": str(period_credit.quantize(Decimal("0.01")))},
        "closing_balance": str(running_balance.quantize(Decimal("0.01"))),
        "transactions": transactions,
    }


def get_trial_balance(*, business, branch=None, date_from=None, date_to=None):
    """Return debit/credit trial-balance columns sourced only from posted journals."""
    accounts = Account.objects.filter(business=business, is_active=True).order_by("code")
    rows = []
    totals = {key: Decimal("0.00") for key in ["opening_debit", "opening_credit", "period_debit", "period_credit", "closing_debit", "closing_credit"]}
    for account in accounts:
        queryset = JournalLine.objects.filter(account=account, journal_entry__business=business, journal_entry__status="posted")
        if branch:
            queryset = queryset.filter(journal_entry__branch=branch)
        opening_queryset = queryset.filter(journal_entry__entry_date__lt=date_from) if date_from else queryset.none()
        opening = opening_queryset.aggregate(debit=Sum("debit"), credit=Sum("credit"))
        opening_debit = _decimal(opening["debit"])
        opening_credit = _decimal(opening["credit"])
        period_queryset = queryset
        if date_from:
            period_queryset = period_queryset.filter(journal_entry__entry_date__gte=date_from)
        if date_to:
            period_queryset = period_queryset.filter(journal_entry__entry_date__lte=date_to)
        period = period_queryset.aggregate(debit=Sum("debit"), credit=Sum("credit"))
        period_debit = _decimal(period["debit"])
        period_credit = _decimal(period["credit"])
        raw_closing = opening_debit + period_debit - opening_credit - period_credit
        closing_debit = raw_closing if raw_closing >= 0 else Decimal("0.00")
        closing_credit = abs(raw_closing) if raw_closing < 0 else Decimal("0.00")
        if not any([opening_debit, opening_credit, period_debit, period_credit, closing_debit, closing_credit]):
            continue
        values = {"opening_debit": opening_debit, "opening_credit": opening_credit, "period_debit": period_debit, "period_credit": period_credit, "closing_debit": closing_debit, "closing_credit": closing_credit}
        rows.append({"account_id": account.id, "code": account.code, "name": account.name, "account_type": account.account_type, **{key: str(value.quantize(Decimal("0.01"))) for key, value in values.items()}})
        for key, value in values.items():
            totals[key] += value
    return {"rows": rows, "totals": {key: str(value.quantize(Decimal("0.01"))) for key, value in totals.items()}}


def get_profit_and_loss(*, business, branch=None, date_from=None, date_to=None):
    """Return revenue, expenses, and net profit from posted journal lines."""
    revenue_rows = []
    expense_rows = []
    total_revenue = Decimal("0.00")
    total_expenses = Decimal("0.00")
    accounts = Account.objects.filter(
        business=business,
        is_active=True,
        account_type__in=["revenue", "expense"],
    ).order_by("code")
    for account in accounts:
        queryset = JournalLine.objects.filter(
            account=account,
            journal_entry__business=business,
            journal_entry__status="posted",
        )
        if branch:
            queryset = queryset.filter(journal_entry__branch=branch)
        if date_from:
            queryset = queryset.filter(journal_entry__entry_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(journal_entry__entry_date__lte=date_to)
        totals = queryset.aggregate(debit=Sum("debit"), credit=Sum("credit"))
        debit = _decimal(totals["debit"])
        credit = _decimal(totals["credit"])
        balance = (credit - debit if account.account_type == "revenue" else debit - credit).quantize(Decimal("0.01"))
        if balance == 0:
            continue
        row = {"account_id": account.id, "code": account.code, "name": account.name, "amount": str(balance)}
        if account.account_type == "revenue":
            revenue_rows.append(row)
            total_revenue += balance
        else:
            expense_rows.append(row)
            total_expenses += balance
    return {
        "revenue": {"accounts": revenue_rows, "total": str(total_revenue.quantize(Decimal("0.01")))},
        "expenses": {"accounts": expense_rows, "total": str(total_expenses.quantize(Decimal("0.01")))},
        "net_profit": str((total_revenue - total_expenses).quantize(Decimal("0.01"))),
    }


def get_balance_sheet(*, business, branch=None, as_of_date=None):
    """Return assets, liabilities, equity, and current earnings from posted journals."""
    groups = {"asset": [], "liability": [], "equity": []}
    totals = {"asset": Decimal("0.00"), "liability": Decimal("0.00"), "equity": Decimal("0.00")}
    accounts = Account.objects.filter(
        business=business,
        is_active=True,
        account_type__in=["asset", "liability", "equity"],
    ).order_by("code")
    for account in accounts:
        queryset = JournalLine.objects.filter(account=account, journal_entry__business=business, journal_entry__status="posted")
        if branch:
            queryset = queryset.filter(journal_entry__branch=branch)
        if as_of_date:
            queryset = queryset.filter(journal_entry__entry_date__lte=as_of_date)
        values = queryset.aggregate(debit=Sum("debit"), credit=Sum("credit"))
        debit = _decimal(values["debit"])
        credit = _decimal(values["credit"])
        balance = (debit - credit if account.account_type == "asset" else credit - debit).quantize(Decimal("0.01"))
        if balance == 0:
            continue
        groups[account.account_type].append({"account_id": account.id, "code": account.code, "name": account.name, "amount": str(balance)})
        totals[account.account_type] += balance

    earnings = get_profit_and_loss(business=business, branch=branch, date_to=as_of_date)
    current_earnings = _decimal(earnings["net_profit"])
    equity_total = totals["equity"] + current_earnings
    liabilities_and_equity = totals["liability"] + equity_total
    difference = totals["asset"] - liabilities_and_equity
    return {
        "assets": {"accounts": groups["asset"], "total": str(totals["asset"].quantize(Decimal("0.01")))},
        "liabilities": {"accounts": groups["liability"], "total": str(totals["liability"].quantize(Decimal("0.01")))},
        "equity": {"accounts": groups["equity"], "base_total": str(totals["equity"].quantize(Decimal("0.01"))), "current_earnings": str(current_earnings.quantize(Decimal("0.01"))), "total": str(equity_total.quantize(Decimal("0.01")))},
        "total_liabilities_and_equity": str(liabilities_and_equity.quantize(Decimal("0.01"))),
        "difference": str(difference.quantize(Decimal("0.01"))),
        "is_balanced": difference.quantize(Decimal("0.01")) == Decimal("0.00"),
    }


@transaction.atomic
def post_purchase_return_to_accounting(*, purchase_return, created_by=None):
    if purchase_return.status != "completed":
        raise ValidationError("Only completed purchase returns can be posted.")
    existing = JournalEntry.objects.filter(business=purchase_return.business, source_type="return", source_reference=purchase_return.return_number).first()
    if existing:
        return existing
    accounts = {}
    for key, code, name in [("inventory", "1200", "Inventory"), ("input_vat", "1210", "Input VAT"), ("payable", "2000", "Accounts Payable")]:
        account = Account.objects.filter(business=purchase_return.business, code=code, is_active=True).first()
        if not account:
            raise ValidationError(f"Accounting account {code} {name} is missing.")
        accounts[key] = account
    subtotal = Decimal(str(purchase_return.subtotal or "0.00"))
    tax_amount = Decimal(str(purchase_return.tax_amount or "0.00"))
    total = Decimal(str(purchase_return.total_amount or "0.00"))
    if total <= 0:
        raise ValidationError("Purchase return total must be greater than zero.")
    lines = [{"account_id": accounts["payable"].id, "debit": total, "credit": Decimal("0.00"), "description": f"Supplier credit {purchase_return.return_number}"}]
    if subtotal > 0:
        lines.append({"account_id": accounts["inventory"].id, "debit": Decimal("0.00"), "credit": subtotal, "description": f"Inventory returned {purchase_return.return_number}"})
    if tax_amount > 0:
        lines.append({"account_id": accounts["input_vat"].id, "debit": Decimal("0.00"), "credit": tax_amount, "description": f"Input VAT reversal {purchase_return.return_number}"})
    return create_journal_entry(business=purchase_return.business, branch=purchase_return.branch, created_by=created_by or purchase_return.completed_by or purchase_return.created_by, entry_date=purchase_return.completed_at.date() if purchase_return.completed_at else timezone.localdate(), source_type="return", source_reference=purchase_return.return_number, description=f"Purchase Return {purchase_return.return_number}", lines=lines, auto_post=True)


@transaction.atomic
def post_supplier_refund_to_accounting(*, supplier_refund):
    purchase_return = supplier_refund.purchase_return
    source_reference = f"SUPREF-{supplier_refund.id}"
    existing = JournalEntry.objects.filter(business=purchase_return.business, source_type="payment", source_reference=source_reference).first()
    if existing:
        return existing
    asset_code = {"cash": "1000", "bank": "1010", "mpesa": "1020"}.get(supplier_refund.payment_method)
    if not asset_code:
        raise ValidationError("Unsupported supplier refund payment method.")
    payable = Account.objects.filter(business=purchase_return.business, code="2000", is_active=True).first()
    asset = Account.objects.filter(business=purchase_return.business, code=asset_code, is_active=True).first()
    if not payable:
        raise ValidationError("Accounting account 2000 is missing.")
    if not asset:
        raise ValidationError(f"Accounting account {asset_code} is missing.")
    amount = Decimal(str(supplier_refund.amount))
    if amount <= 0:
        raise ValidationError("Supplier refund must be greater than zero.")
    return create_journal_entry(business=purchase_return.business, branch=purchase_return.branch, created_by=supplier_refund.received_by, entry_date=supplier_refund.created_at.date(), source_type="payment", source_reference=source_reference, description=f"Supplier Refund {purchase_return.return_number}", lines=[{"account_id": asset.id, "debit": amount, "credit": Decimal("0.00"), "description": f"{supplier_refund.payment_method.upper()} received from supplier"}, {"account_id": payable.id, "debit": Decimal("0.00"), "credit": amount, "description": "Clear supplier return credit"}], auto_post=True)


@transaction.atomic
def post_sale_return_to_accounting(*, sales_return, created_by=None):
    """Post a completed return as sales/VAT/COGS reversals and a refund payable."""
    if sales_return.status != "completed":
        raise ValidationError("Only completed sales returns can be posted.")
    existing = JournalEntry.objects.filter(business=sales_return.business, source_type="return", source_reference=sales_return.return_number).first()
    if existing:
        return existing
    accounts = {}
    for key, code in {"refunds_payable": "2010", "vat": "2100", "sales_returns": "4010", "inventory": "1200", "cogs": "5000"}.items():
        account = Account.objects.filter(business=sales_return.business, code=code, is_active=True).first()
        if not account:
            raise ValidationError(f"Accounting account {code} is missing.")
        accounts[key] = account
    items = sales_return.items.select_related("sale_item", "sale_item__product").all()
    if not items:
        raise ValidationError("Return has no items.")
    refund_total = Decimal("0.00")
    vat_reversal = Decimal("0.00")
    cogs_reversal = Decimal("0.00")
    for return_item in items:
        sale_item = return_item.sale_item
        quantity = Decimal(str(return_item.quantity))
        if quantity <= 0:
            raise ValidationError("Return quantity must be greater than zero.")
        if sale_item.quantity <= 0:
            raise ValidationError("Original sale item quantity is invalid.")
        refund_total += Decimal(str(return_item.refund_amount))
        vat_reversal += (Decimal(str(sale_item.tax)) / Decimal(str(sale_item.quantity)) * quantity).quantize(Decimal("0.01"))
        if sale_item.product.track_stock:
            cogs_reversal += Decimal(str(sale_item.product.cost_price or "0.00")) * quantity
    refund_total = refund_total.quantize(Decimal("0.01"))
    vat_reversal = vat_reversal.quantize(Decimal("0.01"))
    cogs_reversal = cogs_reversal.quantize(Decimal("0.01"))
    net_return = refund_total - vat_reversal
    if refund_total <= 0:
        raise ValidationError("Return value must be greater than zero.")
    if net_return < 0:
        raise ValidationError("Return VAT exceeds refund total.")
    lines = []
    if net_return > 0:
        lines.append({"account_id": accounts["sales_returns"].id, "debit": net_return, "credit": Decimal("0.00"), "description": f"Sales return {sales_return.return_number}"})
    if vat_reversal > 0:
        lines.append({"account_id": accounts["vat"].id, "debit": vat_reversal, "credit": Decimal("0.00"), "description": f"VAT reversal {sales_return.return_number}"})
    lines.append({"account_id": accounts["refunds_payable"].id, "debit": Decimal("0.00"), "credit": refund_total, "description": f"Customer refund payable {sales_return.return_number}"})
    if cogs_reversal > 0:
        lines.extend([{"account_id": accounts["inventory"].id, "debit": cogs_reversal, "credit": Decimal("0.00"), "description": f"Returned inventory {sales_return.return_number}"}, {"account_id": accounts["cogs"].id, "debit": Decimal("0.00"), "credit": cogs_reversal, "description": f"COGS reversal {sales_return.return_number}"}])
    return create_journal_entry(
        business=sales_return.business, branch=sales_return.branch, created_by=created_by or sales_return.returned_by,
        entry_date=sales_return.completed_at.date() if sales_return.completed_at else timezone.localdate(), source_type="return", source_reference=sales_return.return_number,
        description=f"Sales Return {sales_return.return_number}", lines=lines, auto_post=True,
    )


@transaction.atomic
def post_customer_refund_to_accounting(*, refund):
    """Clear the customer refund payable when a refund tender is paid."""
    source_reference = f"REFUND-{refund.id}"
    sales_return = refund.sale_return
    existing = JournalEntry.objects.filter(business=sales_return.business, source_type="payment", source_reference=source_reference).first()
    if existing:
        return existing
    payment_code = {"cash": "1000", "bank": "1010", "mpesa": "1020"}.get(refund.payment_method)
    if not payment_code:
        raise ValidationError("Unsupported refund payment method.")
    payable = Account.objects.filter(business=sales_return.business, code="2010", is_active=True).first()
    tender = Account.objects.filter(business=sales_return.business, code=payment_code, is_active=True).first()
    if not payable:
        raise ValidationError("Accounting account 2010 is missing.")
    if not tender:
        raise ValidationError(f"Accounting account {payment_code} is missing.")
    amount = Decimal(str(refund.amount))
    if amount <= 0:
        raise ValidationError("Refund amount must be greater than zero.")
    return create_journal_entry(
        business=sales_return.business, branch=sales_return.branch, created_by=refund.processed_by or sales_return.returned_by,
        entry_date=refund.created_at.date(), source_type="payment", source_reference=source_reference, description=f"Customer Refund {sales_return.return_number}",
        lines=[{"account_id": payable.id, "debit": amount, "credit": Decimal("0.00"), "description": "Clear customer refund payable"}, {"account_id": tender.id, "debit": Decimal("0.00"), "credit": amount, "description": f"{refund.payment_method.upper()} refund"}], auto_post=True,
    )


@transaction.atomic
def reverse_journal_entry(*, entry, reversed_by, reason, reversal_date=None):
    """Create one posted journal with every original debit and credit swapped."""
    entry = JournalEntry.objects.select_for_update().prefetch_related("lines__account").get(pk=entry.pk)
    if entry.status != "posted":
        raise ValidationError("Only posted journals can be reversed.")
    existing = JournalEntry.objects.filter(reversed_from=entry).first()
    if existing:
        return existing
    if entry.source_type == "reversal":
        raise ValidationError("A reversal journal cannot be reversed automatically.")
    if not reason or not reason.strip():
        raise ValidationError("A reversal reason is required.")
    lines = [{"account_id": line.account_id, "debit": Decimal(str(line.credit)), "credit": Decimal(str(line.debit)), "description": f"Reversal of {entry.entry_number}: {line.description or entry.description or ''}"} for line in entry.lines.all()]
    if not lines:
        raise ValidationError("Journal has no lines to reverse.")
    return create_journal_entry(
        business=entry.business,
        branch=entry.branch,
        created_by=reversed_by,
        entry_date=reversal_date or timezone.localdate(),
        source_type="reversal",
        source_reference=f"REV-{entry.entry_number}",
        description=f"Reversal of {entry.entry_number}",
        reversed_from=entry,
        reversal_reason=reason.strip(),
        lines=lines,
        auto_post=True,
    )


@transaction.atomic
def post_payment_settlement(*, settlement, created_by):
    if settlement.status != "settled":
        raise ValidationError("Only settled payments can be posted.")
    method = settlement.payment.payment_method
    if method not in {"card", "cheque"}:
        raise ValidationError("This payment does not require settlement accounting.")
    source_reference = f"SETTLEMENT-{settlement.id}"
    existing = JournalEntry.objects.filter(business=settlement.business, source_type="payment_settlement", source_reference=source_reference).first()
    if existing:
        return existing
    codes = ["1010", "1030" if method == "card" else "1110"]
    if method == "card" and Decimal(str(settlement.processing_fee or 0)) > 0:
        codes.append("6105")
    accounts = {account.code: account for account in Account.objects.filter(business=settlement.business, code__in=codes, is_active=True)}
    missing = [code for code in codes if code not in accounts]
    if missing:
        raise ValidationError(f"Accounting account {missing[0]} is missing.")
    expected = Decimal(str(settlement.expected_amount)).quantize(Decimal("0.01"))
    bank_amount = Decimal(str(settlement.net_settled_amount)).quantize(Decimal("0.01"))
    fee = Decimal(str(settlement.processing_fee or 0)).quantize(Decimal("0.01"))
    clearing_code = "1030" if method == "card" else "1110"
    lines = [{"account_id": accounts["1010"].id, "debit": bank_amount, "credit": 0, "description": f"{method.title()} settlement to bank"}]
    if fee > 0:
        lines.append({"account_id": accounts["6105"].id, "debit": fee, "credit": 0, "description": "Card processing fee"})
    lines.append({"account_id": accounts[clearing_code].id, "debit": 0, "credit": expected, "description": f"Clear {method} receivable"})
    return create_journal_entry(business=settlement.business, branch=settlement.branch, created_by=created_by, entry_date=settlement.settlement_date, source_type="payment_settlement", source_reference=source_reference, description=f"Payment settlement {settlement.id}", lines=lines, auto_post=True)


@transaction.atomic
def post_bounced_cheque(*, settlement, created_by):
    if settlement.status != "failed":
        raise ValidationError("Settlement must be failed.")
    if settlement.payment.payment_method != "cheque":
        raise ValidationError("Only cheque settlements use bounced-cheque accounting.")
    if not settlement.recovery_customer_id:
        raise ValidationError("Recovery customer is required.")
    source_reference = f"BOUNCED-CHEQUE-{settlement.id}"
    existing = JournalEntry.objects.filter(business=settlement.business, source_type="bounced_cheque", source_reference=source_reference).first()
    if existing:
        return existing
    accounts = {account.code: account for account in Account.objects.filter(business=settlement.business, code__in=["1100", "1110"], is_active=True)}
    if "1100" not in accounts or "1110" not in accounts:
        raise ValidationError("Bounced-cheque accounting accounts are missing.")
    amount = Decimal(str(settlement.expected_amount)).quantize(Decimal("0.01"))
    return create_journal_entry(
        business=settlement.business, branch=settlement.branch, created_by=created_by,
        source_type="bounced_cheque", source_reference=source_reference,
        description=f"Bounced cheque recovery for {settlement.payment.sale.sale_number}", auto_post=True,
        lines=[
            {"account_id": accounts["1100"].id, "debit": amount, "credit": 0, "description": f"Receivable from {settlement.recovery_customer.name}"},
            {"account_id": accounts["1110"].id, "debit": 0, "credit": amount, "description": "Reverse bounced cheque receivable"},
        ],
    )


@transaction.atomic
def post_customer_repayment_to_accounting(*, repayment, branch, payment_method, created_by):
    if repayment.transaction_type != "repayment":
        raise ValidationError("Only customer repayments can be posted.")
    if repayment.business_id != branch.business_id:
        raise ValidationError("Repayment branch does not belong to this business.")
    source_reference = f"CUSTPAY-{repayment.id}"
    existing = JournalEntry.objects.filter(business=repayment.business, source_type="payment", source_reference=source_reference).first()
    if existing:
        return existing
    payment_code = {"cash": "1000", "bank": "1010", "mpesa": "1020"}.get(payment_method)
    if not payment_code:
        raise ValidationError("Unsupported customer repayment method.")
    payment_account = Account.objects.filter(business=repayment.business, code=payment_code, is_active=True).first()
    receivable = Account.objects.filter(business=repayment.business, code="1100", is_active=True).first()
    if not payment_account:
        raise ValidationError(f"Accounting account {payment_code} is missing.")
    if not receivable:
        raise ValidationError("Accounting account 1100 Accounts Receivable is missing.")
    amount = Decimal(str(repayment.amount))
    if amount <= 0:
        raise ValidationError("Repayment amount must be greater than zero.")
    return create_journal_entry(
        business=repayment.business, branch=branch, created_by=created_by,
        entry_date=repayment.created_at.date(), source_type="payment",
        source_reference=source_reference, description=f"Customer repayment - {repayment.customer.name}",
        lines=[
            {"account_id": payment_account.id, "debit": amount, "credit": Decimal("0.00"), "description": f"{payment_method.upper()} customer repayment"},
            {"account_id": receivable.id, "debit": Decimal("0.00"), "credit": amount, "description": f"Accounts receivable settlement - {repayment.customer.name}"},
        ], auto_post=True,
    )


def get_accounts_receivable_report(*, business, branch=None, as_of_date=None):
    from customers.models import Customer, CustomerDebtTransaction
    report_date = as_of_date or timezone.localdate()
    rows, total, overdue_total = [], Decimal("0"), Decimal("0")
    aging = {key: Decimal("0") for key in ("current", "1_30", "31_60", "61_90", "90_plus")}
    for customer in Customer.objects.filter(business=business, is_active=True).order_by("name"):
        qs = CustomerDebtTransaction.objects.filter(business=business, customer=customer)
        if branch: qs = qs.filter(branch=branch)
        if as_of_date: qs = qs.filter(created_at__date__lte=as_of_date)
        credits = list(qs.filter(transaction_type="credit_sale").order_by("due_date", "created_at"))
        offsets = qs.filter(transaction_type__in=["repayment", "credit_reversal"]).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        adjustments = qs.filter(transaction_type="adjustment").aggregate(total=Sum("amount"))["total"] or Decimal("0")
        buckets = {key: Decimal("0") for key in aging}
        oldest = None
        for credit in credits:
            remaining = Decimal(str(credit.amount))
            applied = min(offsets, remaining); offsets -= applied; remaining -= applied
            if remaining <= 0: continue
            days = (report_date - credit.due_date).days if credit.due_date else 0
            key = "current" if days <= 0 else "1_30" if days <= 30 else "31_60" if days <= 60 else "61_90" if days <= 90 else "90_plus"
            buckets[key] += remaining
            if days > 0 and (oldest is None or credit.due_date < oldest): oldest = credit.due_date
        buckets["current"] += adjustments
        outstanding = sum(buckets.values(), Decimal("0")).quantize(Decimal("0.01"))
        if outstanding <= 0: continue
        overdue = sum((value for key, value in buckets.items() if key != "current"), Decimal("0")).quantize(Decimal("0.01"))
        for key in aging: aging[key] += buckets[key]
        total += outstanding; overdue_total += overdue
        rows.append({"customer_id": customer.id, "customer_name": customer.name, "phone": customer.phone, "outstanding": str(outstanding), "overdue": str(overdue), "oldest_due_date": oldest.isoformat() if oldest else None, "days_overdue": (report_date-oldest).days if oldest else 0})
    return {"summary": {"total_outstanding": str(total.quantize(Decimal("0.01"))), "total_overdue": str(overdue_total.quantize(Decimal("0.01"))), "customer_count": len(rows)}, "aging": {key: str(value.quantize(Decimal("0.01"))) for key, value in aging.items()}, "rows": rows}


def get_accounts_payable_report(*, business, branch=None, as_of_date=None):
    from suppliers.models import Supplier, Purchase, SupplierPayment, PurchaseReturn
    rows, total = [], Decimal("0")
    for supplier in Supplier.objects.filter(business=business, is_active=True).order_by("name"):
        purchases = Purchase.objects.filter(business=business, supplier=supplier, status__in=["received", "invoiced", "closed"])
        payments = SupplierPayment.objects.filter(business=business, supplier=supplier)
        returns = PurchaseReturn.objects.filter(business=business, supplier=supplier, status="completed")
        if branch: purchases, payments, returns = purchases.filter(branch=branch), payments.filter(branch=branch), returns.filter(branch=branch)
        if as_of_date:
            purchases, payments, returns = purchases.filter(purchase_date__date__lte=as_of_date), payments.filter(payment_date__date__lte=as_of_date), returns.filter(completed_at__date__lte=as_of_date)
        p = purchases.aggregate(total=Sum("total_amount"))["total"] or Decimal("0"); paid = payments.aggregate(total=Sum("amount"))["total"] or Decimal("0"); returned = returns.aggregate(total=Sum("total_amount"))["total"] or Decimal("0")
        outstanding = (p-paid-returned).quantize(Decimal("0.01"))
        if outstanding <= 0: continue
        total += outstanding; rows.append({"supplier_id": supplier.id, "supplier_name": supplier.name, "phone": supplier.phone, "purchase_total": str(p.quantize(Decimal("0.01"))), "payments": str(paid.quantize(Decimal("0.01"))), "returns": str(returned.quantize(Decimal("0.01"))), "outstanding": str(outstanding)})
    return {"summary": {"total_outstanding": str(total.quantize(Decimal("0.01"))), "supplier_count": len(rows)}, "rows": rows}


def get_cash_flow_statement(*, business, branch=None, date_from=None, date_to=None):
    lines = JournalLine.objects.filter(journal_entry__business=business, journal_entry__status="posted", account__code__in=["1000", "1010", "1020"]).select_related("journal_entry", "account").order_by("journal_entry__entry_date", "journal_entry__id")
    if branch: lines = lines.filter(journal_entry__branch=branch)
    if date_from: lines = lines.filter(journal_entry__entry_date__gte=date_from)
    if date_to: lines = lines.filter(journal_entry__entry_date__lte=date_to)
    totals = {category: {"inflow": Decimal("0"), "outflow": Decimal("0")} for category in ["operating", "investing", "financing"]}
    transactions = []
    for line in lines:
        amount = (Decimal(str(line.debit)) - Decimal(str(line.credit))).quantize(Decimal("0.01"))
        if not amount: continue
        source = line.journal_entry.source_type
        category = "investing" if source == "adjustment" else "financing" if source == "manual" else "operating"
        direction = "inflow" if amount > 0 else "outflow"; totals[category][direction] += abs(amount)
        transactions.append({"date": line.journal_entry.entry_date.isoformat(), "journal_number": line.journal_entry.entry_number, "account_code": line.account.code, "account_name": line.account.name, "source_type": source, "category": category, "description": line.description or line.journal_entry.description or "", "inflow": str(amount if amount > 0 else Decimal("0.00")), "outflow": str(abs(amount) if amount < 0 else Decimal("0.00"))})
    result = {}
    net = Decimal("0")
    for category, values in totals.items():
        category_net = values["inflow"] - values["outflow"]; net += category_net
        result[category] = {"inflow": str(values["inflow"].quantize(Decimal("0.01"))), "outflow": str(values["outflow"].quantize(Decimal("0.01"))), "net": str(category_net.quantize(Decimal("0.01")))}
    result.update({"net_cash_change": str(net.quantize(Decimal("0.01"))), "transactions": transactions})
    return result


def get_vat_report(*, business, branch=None, date_from=None, date_to=None):
    accounts = {a.code: a for a in Account.objects.filter(business=business, code__in=["2100", "1210"], is_active=True)}
    if "2100" not in accounts: raise ValidationError("VAT Payable account 2100 is missing.")
    if "1210" not in accounts: raise ValidationError("Input VAT account 1210 is missing.")
    def filtered(account):
        qs = JournalLine.objects.filter(journal_entry__business=business, journal_entry__status="posted", account=account).select_related("journal_entry").order_by("journal_entry__entry_date")
        if branch: qs = qs.filter(journal_entry__branch=branch)
        if date_from: qs = qs.filter(journal_entry__entry_date__gte=date_from)
        if date_to: qs = qs.filter(journal_entry__entry_date__lte=date_to)
        return qs
    output, input_lines = filtered(accounts["2100"]), filtered(accounts["1210"])
    def sums(qs):
        values = qs.aggregate(debit=Sum("debit"), credit=Sum("credit")); return values["debit"] or Decimal("0"), values["credit"] or Decimal("0")
    out_debit, out_credit = sums(output); in_debit, in_credit = sums(input_lines)
    output_vat = (out_credit-out_debit).quantize(Decimal("0.01")); input_vat = (in_debit-in_credit).quantize(Decimal("0.01")); net = output_vat-input_vat
    def rows(qs): return [{"date": l.journal_entry.entry_date.isoformat(), "journal_number": l.journal_entry.entry_number, "source_reference": l.journal_entry.source_reference, "description": l.description or l.journal_entry.description or "", "debit": str(l.debit), "credit": str(l.credit)} for l in qs]
    return {"summary": {"output_vat": str(output_vat), "input_vat": str(input_vat), "net_vat_payable": str(net.quantize(Decimal("0.01"))), "position": "payable" if net > 0 else "credit" if net < 0 else "nil"}, "output_transactions": rows(output), "input_transactions": rows(input_lines)}
