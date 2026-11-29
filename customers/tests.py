from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Branch, Business, BusinessSettings
from products.models import Brand, Category, Product, Unit
from sales.models import CashierShift, PaymentMethod, Sale, SalePayment
from sales.services import add_sale_item, complete_sale, reverse_credit_debt, validate_customer_credit

from customers.models import (
    Customer, CustomerCreditOverride, CustomerDebtTransaction,
    CustomerLoyaltyAccount, CustomerLoyaltyReservation,
    CustomerLoyaltyTransaction,
    CustomerActivity,
)
from customers.serializers import CustomerSerializer
from accounting.models import Account, JournalEntry
from accounting.services import create_default_chart_of_accounts, create_journal_entry, get_accounts_receivable_report, get_balance_sheet, get_trial_balance, post_customer_repayment_to_accounting


class CreditControlTests(TestCase):
    def setUp(self):
        self.business = Business.objects.create(name="Credit Test", phone="0700000000")
        self.branch = Branch.objects.create(business=self.business, name="Main", is_main=True)
        self.owner = User.objects.create_user(username="owner", password="pass", business=self.business, branch=self.branch, role="owner")
        self.manager = User.objects.create_user(username="manager", password="pass", business=self.business, branch=self.branch, role="manager")
        self.cashier = User.objects.create_user(username="cashier", password="pass", business=self.business, branch=self.branch, role="cashier")
        CashierShift.objects.create(business=self.business, branch=self.branch, cashier=self.cashier, opened_by=self.owner, shift_date=timezone.localdate())
        PaymentMethod.objects.create(
            business=self.business,
            name="Credit",
            method_type="credit",
            is_active=True,
        )
        PaymentMethod.objects.create(
            business=self.business,
            name="Cash",
            method_type="cash",
            is_active=True,
        )
        self.customer = Customer.objects.create(business=self.business, name="Credit Customer", allow_credit=True, credit_limit=Decimal("1000.00"), credit_days=30)
        category = Category.objects.create(business=self.business, name="General")
        unit = Unit.objects.create(business=self.business, name="Piece", abbreviation="pc")
        brand = Brand.objects.create(business=self.business, name="Test")
        self.product = Product.objects.create(business=self.business, category=category, brand=brand, unit=unit, name="Service Product", sku="SERVICE-1", selling_price=Decimal("100.00"), track_stock=False)
        self.client = APIClient()
        create_default_chart_of_accounts(business=self.business)

    def make_sale(self, number, status="draft", customer=None):
        return Sale.objects.create(business=self.business, branch=self.branch, cashier=self.cashier, customer=self.customer if customer is None else customer, sale_number=number, status=status)

    def add_item(self, sale):
        return add_sale_item(sale=sale, product=self.product, quantity=Decimal("1"))

    def test_customer_credit_rules_and_due_date(self):
        disabled = Customer.objects.create(business=self.business, name="Disabled", allow_credit=False)
        with self.assertRaisesMessage(ValidationError, "disabled"):
            validate_customer_credit(customer=disabled, amount=10)
        inactive = Customer.objects.create(business=self.business, name="Inactive", allow_credit=True, is_active=False)
        with self.assertRaisesMessage(ValidationError, "inactive"):
            validate_customer_credit(customer=inactive, amount=10)
        self.customer.credit_limit = Decimal("50.00")
        self.customer.save(update_fields=["credit_limit"])
        with self.assertRaisesMessage(ValidationError, "limit"):
            validate_customer_credit(customer=self.customer, amount=60)
        self.customer.credit_limit = Decimal("1000.00")
        self.customer.save(update_fields=["credit_limit"])
        sale = self.make_sale("FULL-CREDIT")
        self.add_item(sale)
        complete_sale(sale=sale, payments=[{"payment_method": "credit", "amount": "100.00"}])
        debt = CustomerDebtTransaction.objects.get(sale=sale, transaction_type="credit_sale")
        self.assertEqual(debt.due_date, timezone.localdate() + timedelta(days=30))

    def test_full_and_split_credit_checkout(self):
        full = self.make_sale("FULL")
        self.add_item(full)
        complete_sale(sale=full, payments=[{"payment_method": "credit", "amount": "100.00"}])
        full.refresh_from_db()
        self.assertEqual(full.status, "completed")
        self.assertEqual(CustomerDebtTransaction.objects.get(sale=full).amount, Decimal("100.00"))
        split = self.make_sale("SPLIT")
        self.add_item(split)
        complete_sale(sale=split, payments=[{"payment_method": "cash", "amount_received": "40.00"}, {"payment_method": "credit", "amount": "60.00"}])
        self.assertEqual(SalePayment.objects.get(sale=split).amount, Decimal("40.00"))
        self.assertEqual(CustomerDebtTransaction.objects.get(sale=split).amount, Decimal("60.00"))

    def test_loyalty_redemption_reduces_payment_and_commits_reservation(self):
        settings, _ = BusinessSettings.objects.get_or_create(business=self.business)
        settings.loyalty_enabled = True
        settings.loyalty_value_per_point = Decimal("2.00")
        settings.loyalty_minimum_redemption_points = 10
        settings.loyalty_max_redemption_percent = Decimal("50.00")
        settings.save()
        account = CustomerLoyaltyAccount.objects.create(
            customer=self.customer, business=self.business, points_balance=100,
        )
        sale = self.make_sale("LOYALTY-CASH")
        self.add_item(sale)

        complete_sale(
            sale=sale,
            payments=[{"payment_method": "cash", "amount_received": "60.00"}],
            loyalty_points_to_redeem=20,
        )

        sale.refresh_from_db()
        account.refresh_from_db()
        payment = SalePayment.objects.get(sale=sale)
        self.assertEqual(sale.loyalty_points_redeemed, 20)
        self.assertEqual(sale.loyalty_redemption_value, Decimal("40.00"))
        self.assertEqual(payment.amount, Decimal("60.00"))
        self.assertEqual(account.points_balance, 80)
        self.assertEqual(
            CustomerLoyaltyReservation.objects.get(sale=sale).status,
            "committed",
        )
        self.assertEqual(
            CustomerLoyaltyTransaction.objects.get(
                sale=sale, transaction_type="redeem"
            ).points,
            -20,
        )

    def test_crm_import_dashboard_and_follow_up_completion(self):
        self.client.force_authenticate(self.owner)
        upload = SimpleUploadedFile(
            "customers.csv",
            b"name,phone,email,town,allow_credit,credit_limit,credit_days\nImported CRM,0799000111,crm@example.com,Nairobi,true,500,14\n",
            content_type="text/csv",
        )
        imported = self.client.post(reverse("customer-import"), {"file": upload}, format="multipart")
        self.assertEqual(imported.status_code, 200, imported.data)
        self.assertEqual(imported.data["imported"], 1)
        customer = Customer.objects.get(phone="0799000111", business=self.business)
        activity = CustomerActivity.objects.create(
            customer=customer, business=self.business, branch=self.branch,
            activity_type="follow_up", subject="Call customer",
            follow_up_at=timezone.now() - timedelta(hours=1), completed=False,
            created_by=self.owner,
        )
        dashboard = self.client.get(reverse("crm-dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.data["overdue_followups"], 1)
        completed = self.client.patch(
            reverse("customer-activity-detail", kwargs={"customer_id": customer.id, "activity_id": activity.id}),
            {"completed": True}, format="json",
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        activity.refresh_from_db()
        self.assertTrue(activity.completed)
        communicated = self.client.post(
            reverse("customer-communicate", kwargs={"customer_id": customer.id}),
            {"channel": "email", "subject": "Account update", "message": "Your account is up to date."},
            format="json",
        )
        self.assertEqual(communicated.status_code, 201, communicated.data)
        self.assertEqual(communicated.data["status"], "sent")
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(CustomerActivity.objects.filter(customer=customer, activity_type="email").exists())
        exported = self.client.get(reverse("customer-export"))
        self.assertEqual(exported.status_code, 200)
        self.assertIn(b"Imported CRM", exported.content)

    def test_overdue_block_and_override_security(self):
        old_sale = self.make_sale("OLD", status="completed")
        CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, sale=old_sale, transaction_type="credit_sale", amount=Decimal("100.00"), due_date=timezone.localdate() - timedelta(days=1))
        with self.assertRaisesMessage(ValidationError, "manager approval"):
            validate_customer_credit(customer=self.customer, amount=10)
        url = reverse("customer-credit-override", kwargs={"customer_id": self.customer.id})
        self.client.force_authenticate(self.cashier)
        self.assertEqual(self.client.post(url, {"amount": "10.00", "reason": "Cashier request"}).status_code, 403)
        self.client.force_authenticate(self.manager)
        response = self.client.post(url, {"amount": "10.00", "reason": "Approved exception"}, format="json")
        self.assertEqual(response.status_code, 201)
        override_id = response.data["override_id"]
        validate_customer_credit(customer=self.customer, amount=10, override_id=override_id, consume_override=True, sale=old_sale)
        with self.assertRaisesMessage(ValidationError, "already been used"):
            validate_customer_credit(customer=self.customer, amount=10, override_id=override_id)

    def test_override_rolls_back_when_sale_completion_fails(self):
        override = CustomerCreditOverride.objects.create(customer=self.customer, business=self.business, requested_by=self.manager, approved_by=self.manager, reason="Rollback test", outstanding_before=0, requested_credit_amount=Decimal("100.00"))
        sale = self.make_sale("ROLLBACK")
        self.add_item(sale)
        with patch("sales.services.CustomerDebtTransaction.objects.create", side_effect=RuntimeError("forced failure")):
            with self.assertRaisesMessage(RuntimeError, "forced failure"):
                complete_sale(sale=sale, payments=[{"payment_method": "credit", "amount": "100.00"}], credit_override_id=override.id)
        override.refresh_from_db()
        sale.refresh_from_db()
        self.assertFalse(override.used)
        self.assertEqual(sale.status, "draft")
        self.assertFalse(CustomerDebtTransaction.objects.filter(sale=sale).exists())
        complete_sale(sale=sale, payments=[{"payment_method": "credit", "amount": "100.00"}], credit_override_id=override.id)
        override.refresh_from_db()
        self.assertTrue(override.used)
        self.assertEqual(override.sale_id, sale.id)

    def test_reversal_clears_balance_and_is_idempotent(self):
        sale = self.make_sale("CANCELLED-CREDIT", status="completed")
        credit = CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, sale=sale, transaction_type="credit_sale", amount=Decimal("250.00"))
        reversal = reverse_credit_debt(sale=sale)
        self.assertEqual(reversal.amount, credit.amount)
        self.assertIsNone(reverse_credit_debt(sale=sale))
        data = CustomerSerializer(self.customer).data
        self.assertEqual(Decimal(data["outstanding_balance"]), Decimal("0.00"))
        self.assertEqual(Decimal(data["available_credit"]), Decimal("1000.00"))

    def test_repayment_rejects_reversed_debt(self):
        sale = self.make_sale("REPAID-CANCEL", status="completed")
        CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, sale=sale, transaction_type="credit_sale", amount=100)
        reverse_credit_debt(sale=sale)
        self.client.force_authenticate(self.cashier)
        response = self.client.post(reverse("customer-debt-repayment", kwargs={"customer_id": self.customer.id}), {"amount": "10.00", "payment_method": "cash"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("no outstanding debt", response.data["detail"].lower())

    def test_aging_fifo_and_cancelled_reversal(self):
        oldest = self.make_sale("AGING-OLD", status="completed")
        newer = self.make_sale("AGING-NEW", status="completed")
        CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, sale=oldest, transaction_type="credit_sale", amount=100, due_date=timezone.localdate() - timedelta(days=100))
        CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, sale=newer, transaction_type="credit_sale", amount=80, due_date=timezone.localdate() - timedelta(days=20))
        CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, transaction_type="repayment", amount=60)
        self.client.force_authenticate(self.owner)
        data = self.client.get(reverse("customer-aging-summary")).data
        self.assertEqual(Decimal(data["days_90_plus"]), Decimal("40"))
        self.assertEqual(Decimal(data["days_1_30"]), Decimal("80"))
        reverse_credit_debt(sale=newer)
        data = self.client.get(reverse("customer-aging-summary")).data
        self.assertEqual(Decimal(data["total_outstanding"]), Decimal("40"))

    def test_override_tenant_isolation(self):
        other_business = Business.objects.create(name="Other", phone="0711111111")
        other_owner = User.objects.create_user(username="other", password="pass", business=other_business, role="owner")
        self.client.force_authenticate(other_owner)
        response = self.client.post(reverse("customer-credit-override", kwargs={"customer_id": self.customer.id}), {"amount": "10.00", "reason": "Wrong tenant"}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_cash_mpesa_bank_repayments_post_to_gl_and_reconcile_ar(self):
        create_default_chart_of_accounts(business=self.business)
        receivable = Account.objects.get(business=self.business, code="1100")
        revenue = Account.objects.get(business=self.business, code="4000")
        create_journal_entry(
            business=self.business, branch=self.branch, created_by=self.owner,
            source_type="sale", source_reference="CREDIT-OPEN", auto_post=True,
            lines=[{"account_id": receivable.id, "debit": "100.00"}, {"account_id": revenue.id, "credit": "100.00"}],
        )
        sale = self.make_sale("CREDIT-OPEN", status="completed")
        CustomerDebtTransaction.objects.create(customer=self.customer, business=self.business, branch=self.branch, sale=sale, transaction_type="credit_sale", amount="100.00")
        self.client.force_authenticate(self.cashier)
        for method, amount, reference in [("cash", "20.00", None), ("mpesa", "30.00", "MPESA-1"), ("bank", "10.00", "BANK-1")]:
            response = self.client.post(reverse("customer-debt-repayment", kwargs={"customer_id": self.customer.id}), {"amount": amount, "payment_method": method, "reference": reference}, format="json")
            self.assertEqual(response.status_code, 201, response.data)
        repayments = CustomerDebtTransaction.objects.filter(customer=self.customer, transaction_type="repayment")
        self.assertEqual(set(repayments.values_list("payment_method", flat=True)), {"cash", "mpesa", "bank"})
        self.assertTrue(all(item.branch_id == self.branch.id for item in repayments))
        self.assertEqual(sum((item.amount for item in repayments), Decimal("0")), Decimal("60.00"))
        self.assertEqual(JournalEntry.objects.filter(business=self.business, source_reference__startswith="CUSTPAY-").count(), 3)
        ar_credit = sum((line.credit for entry in JournalEntry.objects.filter(business=self.business) for line in entry.lines.filter(account=receivable)), Decimal("0"))
        self.assertEqual(Decimal("100.00") - ar_credit, Decimal("40.00"))
        self.assertEqual(Decimal(CustomerSerializer(self.customer).data["outstanding_balance"]), Decimal("40.00"))
        self.assertEqual(Decimal(get_accounts_receivable_report(business=self.business, branch=self.branch)["summary"]["total_outstanding"]), Decimal("40.00"))
        trial = get_trial_balance(business=self.business)
        self.assertEqual(trial["totals"]["period_debit"], trial["totals"]["period_credit"])
        self.assertEqual(get_balance_sheet(business=self.business)["difference"], "0.00")
        repayment = repayments.first()
        self.assertEqual(post_customer_repayment_to_accounting(repayment=repayment, branch=self.branch, payment_method=repayment.payment_method, created_by=self.owner).source_reference, f"CUSTPAY-{repayment.id}")
