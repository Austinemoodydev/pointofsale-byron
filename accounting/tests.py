from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import onboard_business
from customers.models import Customer
from products.models import Category, Product, Unit
from sales.models import RefundPayment, Sale, SaleItem, SalePayment, SaleReturn, SaleReturnItem

from accounting.models import Account, JournalEntry
from accounting.services import (
    DEFAULT_ACCOUNTS,
    create_default_chart_of_accounts,
    create_journal_entry,
    get_balance_sheet,
    get_trial_balance,
    get_profit_and_loss,
    post_customer_refund_to_accounting,
    post_sale_return_to_accounting,
    post_journal_entry,
    post_sale_to_accounting,
    reverse_journal_entry,
)


class ChartOfAccountsAPITests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Accounts Test Shop",
            owner_first_name="Owner",
            owner_last_name="Test",
            phone="0792000001",
            password="TestPass123",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.tenant["owner"])

    def test_defaults_are_created_idempotently_and_scoped(self):
        created = self.client.post("/api/v1/accounting/accounts/create-defaults/")
        self.assertEqual(created.status_code, 200)
        self.assertEqual(len(created.data), len(DEFAULT_ACCOUNTS))
        self.assertEqual(Account.objects.filter(business=self.tenant["business"]).count(), len(DEFAULT_ACCOUNTS))

        repeated = self.client.post("/api/v1/accounting/accounts/create-defaults/")
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(Account.objects.filter(business=self.tenant["business"]).count(), len(DEFAULT_ACCOUNTS))

        accounts = self.client.get("/api/v1/accounting/accounts/")
        self.assertEqual(accounts.status_code, 200)
        self.assertEqual([account["code"] for account in accounts.data], [item[0] for item in DEFAULT_ACCOUNTS])

    def test_balanced_journal_posts_and_unbalanced_journal_is_rejected(self):
        self.client.post("/api/v1/accounting/accounts/create-defaults/")
        cash = Account.objects.get(business=self.tenant["business"], code="1000")
        revenue = Account.objects.get(business=self.tenant["business"], code="4000")
        balanced = self.client.post("/api/v1/accounting/journals/", {
            "description": "Manual cash sale test",
            "source_reference": "TEST-001",
            "lines": [
                {"account_id": cash.id, "debit": "1000.00", "credit": "0.00"},
                {"account_id": revenue.id, "debit": "0.00", "credit": "1000.00"},
            ],
        }, format="json")
        self.assertEqual(balanced.status_code, 201)
        self.assertEqual(balanced.data["status"], "draft")
        self.assertEqual(balanced.data["total_debit"], "1000.00")
        self.assertEqual(balanced.data["total_credit"], "1000.00")

        posted = self.client.post(f"/api/v1/accounting/journals/{balanced.data['id']}/post/", format="json")
        self.assertEqual(posted.status_code, 200)
        self.assertEqual(posted.data["status"], "posted")
        repeated = self.client.post(f"/api/v1/accounting/journals/{balanced.data['id']}/post/", format="json")
        self.assertEqual(repeated.status_code, 400)
        self.assertEqual(repeated.data["detail"], "Only draft journal entries can be posted.")

        unbalanced = self.client.post("/api/v1/accounting/journals/", {
            "lines": [
                {"account_id": cash.id, "debit": "1000.00", "credit": "0.00"},
                {"account_id": revenue.id, "debit": "0.00", "credit": "900.00"},
            ],
        }, format="json")
        self.assertEqual(unbalanced.status_code, 400)
        self.assertEqual(unbalanced.data["detail"], "Journal entry is not balanced. Debit: 1000.00, Credit: 900.00.")
        self.assertEqual(JournalEntry.objects.filter(business=self.tenant["business"]).count(), 1)


class SaleAccountingTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Sale Accounting Test",
            owner_first_name="Owner",
            owner_last_name="Test",
            phone="0792000002",
            password="TestPass123",
        )
        create_default_chart_of_accounts(business=self.tenant["business"])
        category = Category.objects.create(business=self.tenant["business"], name="General")
        unit = Unit.objects.create(business=self.tenant["business"], name="Piece", abbreviation="pc")
        self.product = Product.objects.create(
            business=self.tenant["business"],
            category=category,
            unit=unit,
            name="Accounting Product",
            sku="ACCOUNTING-1",
            cost_price=Decimal("500.00"),
            selling_price=Decimal("1160.00"),
            tax_rate=Decimal("16.00"),
        )

    def completed_sale(self, number, *, customer=None):
        sale = Sale.objects.create(
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            cashier=self.tenant["owner"],
            customer=customer,
            sale_number=number,
            status="completed",
            subtotal=Decimal("1000.00"),
            tax=Decimal("160.00"),
            total=Decimal("1160.00"),
        )
        SaleItem.objects.create(
            sale=sale,
            product=self.product,
            quantity=Decimal("1.00"),
            unit_price=Decimal("1000.00"),
            tax=Decimal("160.00"),
            line_total=Decimal("1160.00"),
        )
        return sale

    def test_mpesa_and_credit_sales_post_balanced_idempotent_journals(self):
        mpesa_sale = self.completed_sale("ACCOUNTING-MPESA")
        SalePayment.objects.create(
            sale=mpesa_sale,
            amount=Decimal("1160.00"),
            amount_received=Decimal("1160.00"),
            payment_method="mpesa",
            reference="MPE123",
        )
        mpesa_journal = post_sale_to_accounting(sale=mpesa_sale)
        self.assertEqual(mpesa_journal.status, "posted")
        self.assertEqual(mpesa_journal.total_debit, Decimal("1660.00"))
        self.assertEqual(mpesa_journal.total_credit, Decimal("1660.00"))
        self.assertTrue(mpesa_journal.lines.filter(account__code="1020", debit=Decimal("1160.00")).exists())
        self.assertTrue(mpesa_journal.lines.filter(account__code="5000", debit=Decimal("500.00")).exists())
        self.assertEqual(post_sale_to_accounting(sale=mpesa_sale).id, mpesa_journal.id)
        self.assertEqual(JournalEntry.objects.filter(source_type="sale", source_reference=mpesa_sale.sale_number).count(), 1)

        customer = Customer.objects.create(
            business=self.tenant["business"],
            name="Credit Customer",
            allow_credit=True,
            credit_limit=Decimal("2000.00"),
        )
        credit_sale = self.completed_sale("ACCOUNTING-CREDIT", customer=customer)
        credit_journal = post_sale_to_accounting(sale=credit_sale)
        self.assertEqual(credit_journal.status, "posted")
        self.assertTrue(credit_journal.lines.filter(account__code="1100", debit=Decimal("1160.00")).exists())


class AccountingReportTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Reporting Test Shop",
            owner_first_name="Owner",
            owner_last_name="Test",
            phone="0792000003",
            password="TestPass123",
        )
        create_default_chart_of_accounts(business=self.tenant["business"])
        self.client = APIClient()
        self.client.force_authenticate(self.tenant["owner"])
        self.cash = Account.objects.get(business=self.tenant["business"], code="1000")
        self.revenue = Account.objects.get(business=self.tenant["business"], code="4000")

    def create_entry(self, entry_date, amount, posted=True):
        entry = create_journal_entry(
            business=self.tenant["business"], branch=self.tenant["branch"], created_by=self.tenant["owner"], entry_date=entry_date,
            lines=[{"account_id": self.cash.id, "debit": amount}, {"account_id": self.revenue.id, "credit": amount}],
        )
        return post_journal_entry(entry=entry, posted_by=self.tenant["owner"]) if posted else entry

    def test_ledger_and_trial_balance_use_posted_entries_with_opening_columns(self):
        self.create_entry("2026-08-31", "100.00")
        self.create_entry("2026-09-02", "50.00")
        self.create_entry("2026-09-03", "999.00", posted=False)
        trial = self.client.get("/api/v1/accounting/reports/trial-balance/?date_from=2026-09-01&date_to=2026-09-30")
        self.assertEqual(trial.status_code, 200)
        self.assertEqual(trial.data["totals"]["period_debit"], trial.data["totals"]["period_credit"])
        self.assertEqual(trial.data["totals"]["closing_debit"], trial.data["totals"]["closing_credit"])
        cash_row = next(row for row in trial.data["rows"] if row["code"] == "1000")
        self.assertEqual(cash_row["opening_debit"], "100.00")
        self.assertEqual(cash_row["period_debit"], "50.00")
        ledger = self.client.get(f"/api/v1/accounting/reports/general-ledger/{self.cash.id}/?date_from=2026-09-01&date_to=2026-09-30")
        self.assertEqual(ledger.status_code, 200)
        self.assertEqual(ledger.data["opening"]["balance"], "100.00")
        self.assertEqual(ledger.data["closing_balance"], "150.00")
        self.assertEqual(len(ledger.data["transactions"]), 1)

    def test_profit_and_loss_and_balance_sheet_reconcile(self):
        self.create_entry("2026-09-02", "1000.00")
        cogs = Account.objects.get(business=self.tenant["business"], code="5000")
        inventory = Account.objects.get(business=self.tenant["business"], code="1200")
        expense_entry = create_journal_entry(
            business=self.tenant["business"], branch=self.tenant["branch"], created_by=self.tenant["owner"], entry_date="2026-09-02",
            lines=[{"account_id": cogs.id, "debit": "400.00"}, {"account_id": inventory.id, "credit": "400.00"}],
        )
        post_journal_entry(entry=expense_entry, posted_by=self.tenant["owner"])
        profit_loss = get_profit_and_loss(business=self.tenant["business"], date_from="2026-09-01", date_to="2026-09-30")
        self.assertEqual(profit_loss["revenue"]["total"], "1000.00")
        self.assertEqual(profit_loss["expenses"]["total"], "400.00")
        self.assertEqual(profit_loss["net_profit"], "600.00")
        balance_sheet = get_balance_sheet(business=self.tenant["business"], as_of_date="2026-09-30")
        self.assertEqual(balance_sheet["difference"], "0.00")
        self.assertTrue(balance_sheet["is_balanced"])

    def test_posted_journal_is_immutable_and_reversal_is_idempotent(self):
        original = self.create_entry("2026-09-02", "100.00")
        original.description = "HACKED"
        with self.assertRaisesMessage(ValidationError, "Posted journal entries cannot be edited"):
            original.save()
        with self.assertRaisesMessage(ValidationError, "Posted journal entries cannot be deleted"):
            original.delete()
        with self.assertRaisesMessage(ValidationError, "Posted journal entries cannot be deleted"):
            with transaction.atomic():
                JournalEntry.objects.filter(pk=original.pk).delete()
        original_line = original.lines.first()
        original_line.description = "HACKED"
        with self.assertRaisesMessage(ValidationError, "Lines of a posted journal cannot be edited"):
            original_line.save()
        reversal = reverse_journal_entry(entry=original, reversed_by=self.tenant["owner"], reason="Correction")
        self.assertEqual(reversal.status, "posted")
        self.assertEqual(reversal.reversed_from_id, original.id)
        self.assertEqual(reversal.reversal_reason, "Correction")
        self.assertEqual(reversal.total_debit, original.total_credit)
        self.assertEqual(reversal.total_credit, original.total_debit)
        self.assertEqual(reverse_journal_entry(entry=original, reversed_by=self.tenant["owner"], reason="Retry").id, reversal.id)

    def test_receivable_and_payable_endpoints_enforce_branch_scope(self):
        ar = self.client.get("/api/v1/accounting/reports/accounts-receivable/")
        ap = self.client.get("/api/v1/accounting/reports/accounts-payable/")
        self.assertEqual(ar.status_code, 200)
        self.assertEqual(ap.status_code, 200)
        self.assertEqual(ar.data["summary"]["total_outstanding"], "0.00")
        self.assertEqual(ap.data["summary"]["total_outstanding"], "0.00")
        other = onboard_business(business_name="Other Reports", owner_first_name="Other", owner_last_name="Owner", phone="0792999999", password="TestPass123")
        invalid = self.client.get(f"/api/v1/accounting/reports/accounts-receivable/?branch_id={other['branch'].id}")
        self.assertEqual(invalid.status_code, 400)

    def test_cash_flow_and_vat_reports_reconcile_to_posted_ledger(self):
        bank = Account.objects.get(business=self.tenant["business"], code="1010")
        output_vat = Account.objects.get(business=self.tenant["business"], code="2100")
        input_vat = Account.objects.get(business=self.tenant["business"], code="1210")
        inventory = Account.objects.get(business=self.tenant["business"], code="1200")
        create_journal_entry(business=self.tenant["business"], branch=self.tenant["branch"], created_by=self.tenant["owner"], entry_date="2026-09-04", source_type="sale", lines=[{"account_id": self.cash.id, "debit": "116"}, {"account_id": self.revenue.id, "credit": "100"}, {"account_id": output_vat.id, "credit": "16"}], auto_post=True)
        create_journal_entry(business=self.tenant["business"], branch=self.tenant["branch"], created_by=self.tenant["owner"], entry_date="2026-09-04", source_type="purchase", lines=[{"account_id": inventory.id, "debit": "100"}, {"account_id": input_vat.id, "debit": "16"}, {"account_id": bank.id, "credit": "116"}], auto_post=True)
        cash = self.client.get("/api/v1/accounting/reports/cash-flow/?date_from=2026-09-04&date_to=2026-09-04")
        vat = self.client.get("/api/v1/accounting/reports/vat/?date_from=2026-09-04&date_to=2026-09-04")
        self.assertEqual(cash.status_code, 200); self.assertEqual(vat.status_code, 200)
        self.assertEqual(cash.data["net_cash_change"], "0.00")
        self.assertEqual(vat.data["summary"], {"output_vat": "16.00", "input_vat": "16.00", "net_vat_payable": "0.00", "position": "nil"})
        self.assertEqual(get_trial_balance(business=self.tenant["business"])["totals"]["period_debit"], get_trial_balance(business=self.tenant["business"])["totals"]["period_credit"])
        self.assertEqual(get_balance_sheet(business=self.tenant["business"])["difference"], "0.00")


class SalesReturnAccountingTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Return Accounting Test", owner_first_name="Owner", owner_last_name="Test", phone="0792000004", password="TestPass123")
        create_default_chart_of_accounts(business=self.tenant["business"])
        category = Category.objects.create(business=self.tenant["business"], name="General")
        unit = Unit.objects.create(business=self.tenant["business"], name="Piece", abbreviation="pc")
        self.product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Return Product", sku="RETURN-1", cost_price="500.00", selling_price="1160.00", tax_rate="16.00")
        self.sale = Sale.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.tenant["owner"], sale_number="RETURN-SALE", status="completed", subtotal="1000.00", tax="160.00", total="1160.00")
        self.sale_item = SaleItem.objects.create(sale=self.sale, product=self.product, quantity="2.00", unit_price="500.00", tax="160.00", line_total="1160.00")

    def test_partial_return_and_cash_refund_post_balanced_idempotent_journals(self):
        sales_return = SaleReturn.objects.create(sale=self.sale, business=self.tenant["business"], branch=self.tenant["branch"], returned_by=self.tenant["owner"], return_number="RETURN-1", status="completed")
        SaleReturnItem.objects.create(sale_return=sales_return, sale_item=self.sale_item, quantity="1.00", refund_amount="580.00")
        return_journal = post_sale_return_to_accounting(sales_return=sales_return)
        self.assertEqual(return_journal.status, "posted")
        self.assertTrue(return_journal.lines.filter(account__code="4010", debit=Decimal("500.00")).exists())
        self.assertTrue(return_journal.lines.filter(account__code="2100", debit=Decimal("80.00")).exists())
        self.assertTrue(return_journal.lines.filter(account__code="2010", credit=Decimal("580.00")).exists())
        self.assertTrue(return_journal.lines.filter(account__code="1200", debit=Decimal("500.00")).exists())
        self.assertTrue(return_journal.lines.filter(account__code="5000", credit=Decimal("500.00")).exists())
        self.assertEqual(post_sale_return_to_accounting(sales_return=sales_return).id, return_journal.id)

        refund = RefundPayment.objects.create(sale_return=sales_return, amount="580.00", payment_method="cash", processed_by=self.tenant["owner"])
        refund_journal = post_customer_refund_to_accounting(refund=refund)
        self.assertTrue(refund_journal.lines.filter(account__code="2010", debit=Decimal("580.00")).exists())
        self.assertTrue(refund_journal.lines.filter(account__code="1000", credit=Decimal("580.00")).exists())
        self.assertEqual(post_customer_refund_to_accounting(refund=refund).id, refund_journal.id)
        trial = get_trial_balance(business=self.tenant["business"])
        self.assertEqual(trial["totals"]["period_debit"], trial["totals"]["period_credit"])
