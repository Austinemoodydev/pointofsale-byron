from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone

from sales.models import CommissionSettlement, Sale

from .models import (
    Attendance,
    EmployeeLoan,
    LeaveBalance,
    LeaveType,
    LoanRepayment,
    PayrollEntry,
    PayrollStatutoryConfiguration,
    SalaryComponent,
)

MONEY = Decimal("0.01")
DEFAULT_PAYE_BANDS = [
    {"limit": "24000", "rate": "0.10"}, {"limit": "8333", "rate": "0.25"},
    {"limit": "467667", "rate": "0.30"}, {"limit": "300000", "rate": "0.325"},
    {"limit": None, "rate": "0.35"},
]


def money(value):
    return Decimal(str(value or 0)).quantize(MONEY, rounding=ROUND_HALF_UP)


def get_statutory_configuration(*, business, effective_date):
    config = PayrollStatutoryConfiguration.objects.filter(
        business=business, is_active=True, effective_from__lte=effective_date,
    ).filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=effective_date)).order_by("-effective_from").first()
    if config:
        return config
    return PayrollStatutoryConfiguration.objects.create(
        business=business, name="Kenya statutory baseline 2026",
        effective_from=date(2026, 2, 1), paye_bands=DEFAULT_PAYE_BANDS,
    )


def calculate_paye(taxable_pay, config, *, personal_relief=None, other_relief=Decimal("0.00")):
    remaining = max(money(taxable_pay), Decimal("0.00"))
    tax = Decimal("0.00")
    for band in config.paye_bands:
        rate = Decimal(str(band["rate"]))
        limit = band.get("limit")
        portion = remaining if limit is None else min(remaining, Decimal(str(limit)))
        tax += portion * rate
        remaining -= portion
        if remaining <= 0:
            break
    relief = config.personal_relief if personal_relief is None else Decimal(str(personal_relief))
    return money(max(tax - relief - Decimal(str(other_relief)), Decimal("0.00")))


def get_employee_commission_payable(*, employee, business, branch, date_from=None, date_to=None):
    if not employee.user:
        return Decimal("0.00")
    sales = Sale.objects.filter(business=business, branch=branch, salesperson=employee.user, status="completed")
    if date_from:
        sales = sales.filter(created_at__date__gte=date_from)
    if date_to:
        sales = sales.filter(created_at__date__lte=date_to)
    earned = sum((sale.commission_amount for sale in sales), Decimal("0.00"))
    paid = sum((item.amount for item in CommissionSettlement.objects.filter(business=business, branch=branch, salesperson=employee.user)), Decimal("0.00"))
    return max(earned - paid, Decimal("0.00"))


@transaction.atomic
def accrue_leave_balances(*, business, as_of=None):
    """Accrue annual leave monthly and idempotently for active employees."""
    as_of = as_of or timezone.localdate()
    leave_types = LeaveType.objects.filter(business=business, is_active=True)
    employees = business.employees.filter(status="active", hire_date__lte=as_of)
    updated = 0
    for employee in employees:
        employed_from = max(employee.hire_date, date(as_of.year, 1, 1))
        months = max((as_of.year - employed_from.year) * 12 + as_of.month - employed_from.month + 1, 0)
        months = min(months, 12)
        for leave_type in leave_types:
            entitlement = Decimal(str(leave_type.days_per_year))
            accrued = money(entitlement * Decimal(months) / Decimal("12"))
            balance, _ = LeaveBalance.objects.select_for_update().get_or_create(
                employee=employee,
                leave_type=leave_type,
                year=as_of.year,
                defaults={"entitled": entitlement},
            )
            changed = []
            if balance.entitled != entitlement:
                balance.entitled = entitlement
                changed.append("entitled")
            if balance.accrued != accrued:
                balance.accrued = accrued
                changed.append("accrued")
            if changed:
                balance.save(update_fields=changed)
                updated += 1
    return updated


@transaction.atomic
def calculate_payroll_period(*, payroll):
    if payroll.status not in {"draft", "calculated"}:
        raise ValidationError("Only draft or calculated payroll can be recalculated.")
    config = get_statutory_configuration(business=payroll.business, effective_date=payroll.end_date)
    employees = payroll.business.employees.filter(status="active").select_related("branch", "user")
    if payroll.branch_id:
        employees = employees.filter(branch=payroll.branch)
    payroll.entries.all().delete()
    for employee in employees:
        components = SalaryComponent.objects.filter(employee=employee, business=payroll.business, is_active=True, is_recurring=True)
        allowances = money(components.filter(component_type="allowance").aggregate(total=Sum("amount"))["total"])
        benefits = money(components.filter(component_type="benefit").aggregate(total=Sum("amount"))["total"])
        deductions = money(components.filter(component_type="deduction").aggregate(total=Sum("amount"))["total"])
        taxable_components = money(components.filter(component_type__in=["allowance", "benefit"], is_taxable=True).aggregate(total=Sum("amount"))["total"])
        commission = money(get_employee_commission_payable(employee=employee, business=payroll.business, branch=employee.branch, date_from=payroll.start_date, date_to=payroll.end_date))
        overtime_hours = money(Attendance.objects.filter(employee=employee, date__range=(payroll.start_date, payroll.end_date)).aggregate(total=Sum("overtime_hours"))["total"])
        overtime = money((employee.basic_salary / config.monthly_hours) * overtime_hours * config.overtime_multiplier) if config.monthly_hours else Decimal("0.00")
        gross = money(employee.basic_salary + allowances + benefits + commission + overtime)
        tier_i_pay = min(gross, config.nssf_lower_earnings_limit)
        tier_ii_pay = max(
            min(gross, config.nssf_upper_earnings_limit)
            - config.nssf_lower_earnings_limit,
            Decimal("0.00"),
        )
        nssf_tier_i_employee = money(tier_i_pay * config.nssf_employee_rate)
        nssf_tier_ii_employee = money(tier_ii_pay * config.nssf_employee_rate)
        nssf_tier_i_employer = money(tier_i_pay * config.nssf_employer_rate)
        nssf_tier_ii_employer = money(tier_ii_pay * config.nssf_employer_rate)
        nssf_employee = money(nssf_tier_i_employee + nssf_tier_ii_employee)
        nssf_employer = money(nssf_tier_i_employer + nssf_tier_ii_employer)
        shif = money(max(gross * config.shif_rate, config.shif_minimum)) if gross else Decimal("0.00")
        housing_employee = money(gross * config.housing_levy_employee_rate)
        housing_employer = money(gross * config.housing_levy_employer_rate)
        pension_deduction = min(
            nssf_employee + money(employee.pension_contribution),
            Decimal("30000.00"),
        )
        mortgage_deduction = min(money(employee.mortgage_interest), Decimal("30000.00"))
        medical_fund_deduction = min(
            money(employee.post_retirement_medical_contribution),
            Decimal("15000.00"),
        )
        allowable_deductions = money(
            pension_deduction
            + mortgage_deduction
            + medical_fund_deduction
            + shif
            + housing_employee
        )
        taxable_before_exemption = max(
            employee.basic_salary + taxable_components + commission + overtime
            - allowable_deductions,
            Decimal("0.00"),
        )
        disability_exemption = Decimal("0.00")
        if employee.has_disability_exemption:
            configured_exemption = money(employee.disability_exemption_amount)
            disability_exemption = configured_exemption or Decimal("150000.00")
        taxable_pay = money(max(taxable_before_exemption - disability_exemption, Decimal("0.00")))
        insurance_relief = money(
            min(employee.insurance_premium * Decimal("0.15"), Decimal("5000.00"))
        )
        personal_relief = config.personal_relief if employee.is_tax_resident else Decimal("0.00")
        paye = calculate_paye(
            taxable_pay,
            config,
            personal_relief=personal_relief,
            other_relief=insurance_relief if employee.is_tax_resident else Decimal("0.00"),
        )
        loan_deduction = sum((min(loan.monthly_installment, loan.balance) for loan in EmployeeLoan.objects.filter(employee=employee, status="active")), Decimal("0.00"))
        deductions = money(deductions + loan_deduction)
        net = money(max(gross - deductions - paye - shif - nssf_employee - housing_employee, Decimal("0.00")))
        PayrollEntry.objects.create(
            payroll=payroll, employee=employee, basic_salary=employee.basic_salary,
            allowances=allowances + benefits, deductions=deductions, commission=commission, overtime=overtime,
            gross_pay=gross, taxable_pay=taxable_pay, paye=paye, shif=shif,
            nssf_employee=nssf_employee, nssf_employer=nssf_employer,
            nssf_tier_i_employee=nssf_tier_i_employee,
            nssf_tier_ii_employee=nssf_tier_ii_employee,
            nssf_tier_i_employer=nssf_tier_i_employer,
            nssf_tier_ii_employer=nssf_tier_ii_employer,
            housing_levy_employee=housing_employee, housing_levy_employer=housing_employer,
            allowable_deductions=allowable_deductions,
            personal_relief=personal_relief,
            insurance_relief=insurance_relief,
            employer_cost=money(gross + nssf_employer + housing_employer), net_pay=net,
            statutory_snapshot={
                "configuration_id": config.id,
                "configuration": config.name,
                "effective_from": str(config.effective_from),
                "paye_bands": config.paye_bands,
                "personal_relief": str(config.personal_relief if employee.is_tax_resident else Decimal("0.00")),
                "insurance_relief": str(insurance_relief),
                "pension_deduction": str(money(pension_deduction)),
                "mortgage_interest": str(money(mortgage_deduction)),
                "post_retirement_medical": str(money(medical_fund_deduction)),
                "disability_exemption": str(money(disability_exemption)),
                "loan_deduction": str(money(loan_deduction)),
            },
        )
    payroll.status = "calculated"
    payroll.save(update_fields=["status", "updated_at"])
    return payroll


@transaction.atomic
def approve_payroll_period(*, payroll, user):
    if user.role not in {"owner", "manager", "admin"}:
        raise ValidationError("Only an owner, admin or manager can approve payroll.")
    if payroll.status != "calculated":
        raise ValidationError("Payroll must be calculated before approval.")
    if user.business_id != payroll.business_id:
        raise ValidationError("You do not have access to this payroll.")
    if user.role == "manager" and payroll.branch_id and user.branch_id != payroll.branch_id:
        raise ValidationError("Managers can only approve payroll for their branch.")
    payroll.status, payroll.approved_by, payroll.approved_at = "approved", user, timezone.now()
    payroll.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return payroll


def _post_payroll_journal(payroll, user):
    from accounting.models import Account
    from accounting.services import create_default_chart_of_accounts, create_journal_entry
    if payroll.journal_entry_id or not payroll.branch_id:
        return payroll.journal_entry
    create_default_chart_of_accounts(business=payroll.business)
    codes = ["1010", "5200", "2210", "2220", "2230", "2240", "2250"]
    accounts = {a.code: a for a in Account.objects.filter(business=payroll.business, code__in=codes)}
    totals = {field: money(payroll.entries.aggregate(v=Sum(field))["v"]) for field in ["gross_pay", "net_pay", "paye", "shif", "nssf_employee", "nssf_employer", "housing_levy_employee", "housing_levy_employer", "deductions"]}
    employer_cost = money(totals["gross_pay"] + totals["nssf_employer"] + totals["housing_levy_employer"])
    lines = [{"account_id": accounts["5200"].id, "debit": employer_cost, "credit": 0, "description": payroll.name}]
    for code, amount, label in [
        ("1010", totals["net_pay"], "Net payroll paid"), ("2210", totals["paye"], "PAYE payable"),
        ("2220", totals["shif"], "SHIF payable"), ("2230", totals["nssf_employee"] + totals["nssf_employer"], "NSSF payable"),
        ("2240", totals["housing_levy_employee"] + totals["housing_levy_employer"], "Housing Levy payable"),
        ("2250", totals["deductions"], "Other payroll deductions"),
    ]:
        if amount:
            lines.append({"account_id": accounts[code].id, "debit": 0, "credit": amount, "description": label})
    entry = create_journal_entry(business=payroll.business, branch=payroll.branch, lines=lines, created_by=user, entry_date=payroll.end_date, description=f"Payroll {payroll.name}", source_type="payroll", source_reference=f"PAYROLL-{payroll.id}", auto_post=True)
    payroll.journal_entry = entry
    return entry


@transaction.atomic
def mark_payroll_paid(*, payroll, user):
    if user.role not in {"owner", "manager", "admin", "accountant"}:
        raise ValidationError("You cannot mark payroll as paid.")
    if payroll.status != "approved":
        raise ValidationError("Payroll must be approved before payment.")
    _post_payroll_journal(payroll, user)
    for entry in payroll.entries.select_related("employee"):
        remaining = money(entry.statutory_snapshot.get("loan_deduction", "0"))
        for loan in EmployeeLoan.objects.select_for_update().filter(employee=entry.employee, status="active").order_by("issued_on", "id"):
            if remaining <= 0:
                break
            amount = min(remaining, loan.monthly_installment, loan.balance)
            LoanRepayment.objects.get_or_create(loan=loan, payroll_entry=entry, defaults={"amount": amount})
            loan.balance = money(loan.balance - amount)
            if loan.balance <= 0:
                loan.balance, loan.status = Decimal("0.00"), "paid"
            loan.save(update_fields=["balance", "status"])
            remaining -= amount
    payroll.entries.update(is_paid=True)
    payroll.status, payroll.paid_at = "paid", timezone.now()
    payroll.save(update_fields=["status", "paid_at", "journal_entry", "updated_at"])
    return payroll


@transaction.atomic
def lock_payroll_period(*, payroll, user):
    if user.role not in {"owner", "admin"} or payroll.status != "paid":
        raise ValidationError("Only an owner or admin can lock a paid payroll.")
    payroll.status, payroll.locked_by, payroll.locked_at = "locked", user, timezone.now()
    payroll.save(update_fields=["status", "locked_by", "locked_at", "updated_at"])
    return payroll


@transaction.atomic
def reverse_payroll_period(*, payroll, user, reason):
    if user.role not in {"owner", "admin"} or payroll.status not in {"paid", "locked"}:
        raise ValidationError("Only an owner or admin can reverse paid payroll.")
    if not reason.strip():
        raise ValidationError("A reversal reason is required.")
    if payroll.journal_entry_id:
        from accounting.services import reverse_journal_entry
        reverse_journal_entry(entry=payroll.journal_entry, reversed_by=user, reason=reason)
    for repayment in LoanRepayment.objects.select_related("loan").filter(payroll_entry__payroll=payroll):
        loan = repayment.loan
        loan.balance = money(loan.balance + repayment.amount)
        loan.status = "active"
        loan.save(update_fields=["balance", "status"])
    LoanRepayment.objects.filter(payroll_entry__payroll=payroll).delete()
    payroll.entries.update(is_paid=False)
    payroll.status, payroll.reversed_by, payroll.reversed_at, payroll.reversal_reason = "reversed", user, timezone.now(), reason
    payroll.save(update_fields=["status", "reversed_by", "reversed_at", "reversal_reason", "updated_at"])
    return payroll
