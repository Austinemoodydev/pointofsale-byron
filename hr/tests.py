from datetime import date
from decimal import Decimal

from django.test import TestCase

from accounts.models import User
from businesses.models import Branch, Business

from .models import Employee, LeaveBalance, LeaveType, PayrollPeriod, PayrollStatutoryConfiguration
from .services import (
    DEFAULT_PAYE_BANDS,
    accrue_leave_balances,
    calculate_paye,
    calculate_payroll_period,
    get_statutory_configuration,
    lock_payroll_period,
)


class KenyanPayrollTests(TestCase):
    def setUp(self):
        self.business = Business.objects.create(name="Payroll Test", phone="0700000000")
        self.branch = Branch.objects.create(business=self.business, name="Main", is_main=True)
        self.owner = User.objects.create_user(username="payroll-owner", password="pass", business=self.business, branch=self.branch, role="owner")
        self.employee = Employee.objects.create(
            business=self.business, branch=self.branch, employee_number="EMP-1",
            first_name="Amina", last_name="Kamau", hire_date=date(2025, 1, 1),
            basic_salary=Decimal("100000.00"), kra_pin="A000000001P",
        )
        self.config = PayrollStatutoryConfiguration.objects.create(
            business=self.business, name="2026 rates", effective_from=date(2026, 2, 1),
            paye_bands=DEFAULT_PAYE_BANDS,
        )

    def test_paye_bands_and_relief(self):
        self.assertEqual(calculate_paye(Decimal("89750"), self.config), Decimal("19308.35"))

    def test_calculation_applies_all_statutory_deductions_and_snapshot(self):
        payroll = PayrollPeriod.objects.create(
            business=self.business, branch=self.branch, name="September 2026",
            start_date=date(2026, 9, 1), end_date=date(2026, 9, 30), created_by=self.owner,
        )
        calculate_payroll_period(payroll=payroll)
        entry = payroll.entries.get(employee=self.employee)
        self.assertEqual(entry.nssf_employee, Decimal("6000.00"))
        self.assertEqual(entry.nssf_tier_i_employee, Decimal("540.00"))
        self.assertEqual(entry.nssf_tier_ii_employee, Decimal("5460.00"))
        self.assertEqual(entry.shif, Decimal("2750.00"))
        self.assertEqual(entry.housing_levy_employee, Decimal("1500.00"))
        self.assertEqual(entry.paye, Decimal("19308.35"))
        self.assertEqual(entry.net_pay, Decimal("70441.65"))
        self.assertEqual(entry.statutory_snapshot["configuration_id"], self.config.id)

    def test_only_paid_payroll_can_be_locked(self):
        payroll = PayrollPeriod.objects.create(
            business=self.business, branch=self.branch, name="Lock test",
            start_date=date(2026, 8, 1), end_date=date(2026, 8, 31), created_by=self.owner, status="paid",
        )
        lock_payroll_period(payroll=payroll, user=self.owner)
        self.assertEqual(payroll.status, "locked")
        self.assertIsNotNone(payroll.locked_at)

    def calculate_entry(self, name="Additional test"):
        payroll = PayrollPeriod.objects.create(
            business=self.business,
            branch=self.branch,
            name=name,
            start_date=date(2026, 7, 1),
            end_date=date(2026, 7, 31),
            created_by=self.owner,
        )
        calculate_payroll_period(payroll=payroll)
        return payroll.entries.get(employee=self.employee)

    def test_employee_reliefs_and_allowable_deduction_caps(self):
        self.employee.insurance_premium = Decimal("30000")
        self.employee.mortgage_interest = Decimal("50000")
        self.employee.pension_contribution = Decimal("10000")
        self.employee.post_retirement_medical_contribution = Decimal("20000")
        self.employee.save()
        entry = self.calculate_entry("Reliefs")
        self.assertEqual(entry.allowable_deductions, Decimal("65250.00"))
        self.assertEqual(entry.insurance_relief, Decimal("4500.00"))
        self.assertEqual(entry.taxable_pay, Decimal("34750.00"))
        self.assertEqual(entry.paye, Decimal("0.00"))

    def test_non_resident_does_not_receive_personal_relief(self):
        self.employee.is_tax_resident = False
        self.employee.save(update_fields=["is_tax_resident"])
        entry = self.calculate_entry("Nonresident")
        self.assertEqual(entry.personal_relief, Decimal("0.00"))
        self.assertEqual(entry.paye, Decimal("21708.35"))

    def test_disability_exemption_reduces_taxable_pay(self):
        self.employee.has_disability_exemption = True
        self.employee.save(update_fields=["has_disability_exemption"])
        entry = self.calculate_entry("Disability")
        self.assertEqual(entry.taxable_pay, Decimal("0.00"))
        self.assertEqual(entry.paye, Decimal("0.00"))

    def test_statutory_configuration_is_effective_dated(self):
        later = PayrollStatutoryConfiguration.objects.create(
            business=self.business,
            name="Later rates",
            effective_from=date(2027, 1, 1),
            paye_bands=DEFAULT_PAYE_BANDS,
        )
        selected = get_statutory_configuration(
            business=self.business,
            effective_date=date(2026, 12, 31),
        )
        self.assertEqual(selected, self.config)
        selected = get_statutory_configuration(
            business=self.business,
            effective_date=date(2027, 1, 1),
        )
        self.assertEqual(selected, later)

    def test_leave_accrual_is_prorated_and_idempotent(self):
        leave_type = LeaveType.objects.create(
            business=self.business,
            name="Annual",
            days_per_year=21,
        )
        accrue_leave_balances(
            business=self.business,
            as_of=date(2026, 9, 30),
        )
        accrue_leave_balances(
            business=self.business,
            as_of=date(2026, 9, 30),
        )
        balance = LeaveBalance.objects.get(employee=self.employee, leave_type=leave_type, year=2026)
        self.assertEqual(balance.accrued, Decimal("15.75"))
        self.assertEqual(LeaveBalance.objects.filter(employee=self.employee, leave_type=leave_type, year=2026).count(), 1)
