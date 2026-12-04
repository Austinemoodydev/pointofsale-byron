from django.contrib.auth import get_user_model
from decimal import Decimal
from datetime import timedelta
from django.test import TestCase
from django.test import override_settings
from django.db.models import Sum
from django.utils import timezone
from unittest.mock import Mock, patch
from uuid import uuid4

from accounts.services import onboard_business
from accounts.models import UserAccessProfile
from accounting.models import JournalEntry
from accounting.services import create_default_chart_of_accounts
from businesses.models import CashPOSSettings
from sales.models import BranchBusinessDay, CashierShift, MpesaCallbackLog, MpesaConfiguration, MpesaConfigurationAuditLog, MpesaSTKRequest, OfflineSaleSyncReview, PaymentAuditLog, PaymentMethod, PaymentSettlement, RefundPayment, Sale, SaleDiscountApproval, SalePaymentOverrideApproval, SalePriceOverrideApproval, SaleReceiptPrintLog, SalePayment, SaleReturn, SaleReturnItem
from sales.services import complete_sale, create_cash_drawer_movement, process_stk_callback, calculate_cashier_shift_summary
from businesses.models import Branch
from customers.models import Customer, CustomerDebtTransaction
from inventory.models import Stock, StockBatch
from inventory.services import record_stock_transaction
from products.models import Category, Product, ProductVariant, Unit
from rest_framework.test import APIClient


class CashPOSSettingsWorkflowTests(TestCase):
    def test_cash_out_uses_business_threshold_and_manager_bypasses_approval(self):
        tenant = onboard_business(
            business_name="Cash Settings Shop",
            owner_first_name="Owner",
            owner_last_name="Test",
            phone="0711111199",
            password="TestPass123",
        )
        settings = CashPOSSettings.objects.get(business=tenant["business"])
        settings.cash_out_approval_threshold = 100
        settings.save()
        CashierShift.objects.create(
            business=tenant["business"],
            branch=tenant["branch"],
            cashier=tenant["owner"],
            opened_by=tenant["owner"],
            shift_date=timezone.localdate(),
        )

        cashier = get_user_model().objects.create_user(
            username="0711111188",
            phone="0711111188",
            password="TestPass123",
            business=tenant["business"],
            branch=tenant["branch"],
            role="cashier",
        )
        CashierShift.objects.create(
            business=tenant["business"],
            branch=tenant["branch"],
            cashier=cashier,
            opened_by=tenant["owner"],
            shift_date=timezone.localdate(),
        )

        pending = create_cash_drawer_movement(
            business=tenant["business"],
            branch=tenant["branch"],
            cashier=cashier,
            user=cashier,
            movement_type="cash_out",
            amount="500.00",
            reason="Cash purchase",
        )
        self.assertEqual(pending.approval_status, "pending")

        movement = create_cash_drawer_movement(
            business=tenant["business"],
            branch=tenant["branch"],
            cashier=tenant["owner"],
            user=tenant["owner"],
            movement_type="cash_out",
            amount="500.00",
            reason="Supplier change",
        )
        self.assertEqual(movement.approval_status, "not_required")


class CashRegisterShiftAPITests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Register Shop",
            owner_first_name="Till",
            owner_last_name="Owner",
            phone="0712000001",
            password="TestPass123",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.tenant["owner"])

    def test_open_movements_close_variance_and_history(self):
        opened = self.client.post(
            "/api/v1/sales/register/open/",
            {"opening_float": "2000.00", "opening_note": "Morning"},
            format="json",
        )
        self.assertEqual(opened.status_code, 201)
        self.assertEqual(opened.data["expected_cash"], "2000.00")
        shift_id = opened.data["id"]

        duplicate = self.client.post(
            "/api/v1/sales/register/open/", {"opening_float": "0"}, format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

        for movement_type, amount in [("cash_in", "500.00"), ("cash_out", "300.00")]:
            response = self.client.post(
                f"/api/v1/sales/register/{shift_id}/movement/",
                {"movement_type": movement_type, "amount": amount, "reason": "Test"},
                format="json",
            )
            self.assertEqual(response.status_code, 201)

        current = self.client.get("/api/v1/sales/register/current/")
        self.assertTrue(current.data["open"])
        self.assertEqual(current.data["shift"]["live_expected_cash"], Decimal("2200.00"))

        closed = self.client.post(
            f"/api/v1/sales/register/{shift_id}/close/",
            {"counted_cash": "2150.00", "closing_note": "KES 50 short"},
            format="json",
        )
        self.assertEqual(closed.status_code, 200)
        self.assertEqual(closed.data["variance"], "-50.00")
        self.assertEqual(closed.data["status"], "closed")

        blocked = self.client.post(
            f"/api/v1/sales/register/{shift_id}/movement/",
            {"movement_type": "cash_in", "amount": "1.00", "reason": "Late"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)
        history = self.client.get("/api/v1/sales/register/history/")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.data[0]["id"], shift_id)

    def test_cross_business_shift_access_is_blocked(self):
        other = onboard_business(
            business_name="Other Register Shop",
            owner_first_name="Other",
            owner_last_name="Owner",
            phone="0712000002",
            password="TestPass123",
        )
        foreign_shift = CashierShift.objects.create(
            business=other["business"], branch=other["branch"], cashier=other["owner"],
            opened_by=other["owner"], shift_date=timezone.localdate(),
        )
        response = self.client.post(
            f"/api/v1/sales/register/{foreign_shift.id}/movement/",
            {"movement_type": "cash_in", "amount": "1.00", "reason": "Invalid"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_multiple_daily_shifts_follow_business_setting(self):
        settings = CashPOSSettings.objects.get(business=self.tenant["business"])
        settings.allow_multiple_shifts_per_day = True
        settings.save(update_fields=["allow_multiple_shifts_per_day"])

        first = self.client.post(
            "/api/v1/sales/register/open/", {"opening_float": "100.00"}, format="json",
        )
        self.assertEqual(first.status_code, 201)
        first_close = self.client.post(
            f"/api/v1/sales/register/{first.data['id']}/close/",
            {"counted_cash": "100.00"}, format="json",
        )
        self.assertEqual(first_close.status_code, 200)

        second = self.client.post(
            "/api/v1/sales/register/open/", {"opening_float": "50.00"}, format="json",
        )
        self.assertEqual(second.status_code, 201)
        second_close = self.client.post(
            f"/api/v1/sales/register/{second.data['id']}/close/",
            {"counted_cash": "50.00"}, format="json",
        )
        self.assertEqual(second_close.status_code, 200)
        self.assertEqual(
            CashierShift.objects.filter(
                business=self.tenant["business"], cashier=self.tenant["owner"],
            ).count(),
            2,
        )


class POSAuthorityAndPaymentWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="POS Shop", owner_first_name="Owner", owner_last_name="POS", phone="0755000001", password="TestPass123")
        create_default_chart_of_accounts(business=self.tenant["business"])
        self.cashier = get_user_model().objects.create_user(username="0755000002", phone="0755000002", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        self.shift = CashierShift.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, opened_by=self.tenant["owner"], shift_date=timezone.localdate())
        category = Category.objects.create(business=self.tenant["business"], name="General")
        unit = Unit.objects.create(business=self.tenant["business"], name="Piece", abbreviation="pc")
        self.product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Milk", sku="MILK-1", selling_price=100)
        record_stock_transaction(business=self.tenant["business"], branch=self.tenant["branch"], warehouse=self.tenant["warehouse"], product=self.product, transaction_type="opening", quantity=10, created_by=self.tenant["owner"])
        self.client = APIClient(); self.client.force_authenticate(self.cashier)
        PaymentMethod.objects.filter(business=self.tenant["business"], method_type="cheque").update(requires_manager=False)

    def create_sale_with_item(self, number):
        created = self.client.post("/api/v1/pos-sales/create/", {"business": self.tenant["business"].id, "branch": self.tenant["branch"].id, "sale_number": number}, format="json")
        self.assertEqual(created.status_code, 201)
        added = self.client.post(f"/api/v1/pos-sales/{created.data['id']}/add-item/", {"product_id": self.product.id, "quantity": "2"}, format="json")
        self.assertEqual(added.status_code, 201)
        return created.data["id"]

    def test_cross_branch_create_is_forbidden(self):
        other_branch = Branch.objects.create(business=self.tenant["business"], name="Other", is_active=True)
        response = self.client.post("/api/v1/pos-sales/create/", {"business": self.tenant["business"].id, "branch": other_branch.id, "sale_number": "POS-X"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_invalid_payment_total_rolls_back_then_cash_sale_completes(self):
        sale_id = self.create_sale_with_item("POS-1")
        invalid = self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "cash", "amount_received": "150"}]}, format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 10)
        completed = self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "cash", "amount_received": "250"}]}, format="json")
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.data["status"], "completed")
        self.assertEqual(completed.data["payments"][0]["change_amount"], "50.00")
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 8)

    def test_mixed_cash_and_bank_payment_records_both_tenders(self):
        sale_id = self.create_sale_with_item("POS-2")
        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "50.00"},
                {"payment_method": "bank", "amount": "150.00", "reference": "BANK-123"},
            ]}, format="json",
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual({payment["payment_method"] for payment in completed.data["payments"]}, {"cash", "bank"})

    def test_split_cash_overpayment_applies_only_remaining_balance(self):
        sale_id = self.create_sale_with_item("POS-SPLIT-CHANGE")
        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "100.00"},
                {"payment_method": "bank", "amount": "150.00", "reference": "BANK-SPLIT"},
            ]},
            format="json",
        )
        self.assertEqual(completed.status_code, 200)
        cash = next(payment for payment in completed.data["payments"] if payment["payment_method"] == "cash")
        self.assertEqual(cash["amount"], "50.00")
        self.assertEqual(cash["amount_received"], "100.00")
        self.assertEqual(cash["change_amount"], "50.00")
        self.assertEqual(
            sum((Decimal(payment["amount"]) for payment in completed.data["payments"]), Decimal("0.00")),
            Decimal("200.00"),
        )

    def test_non_cash_overpayment_is_rejected_without_stock_mutation(self):
        sale_id = self.create_sale_with_item("POS-BANK-OVERPAY")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{"payment_method": "bank", "amount": "250.00", "reference": "BANK-OVER"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("cannot exceed", str(response.data["detail"]))

    def test_completed_sale_consumes_oldest_unexpired_batch_first(self):
        today = timezone.localdate()
        expired = StockBatch.objects.create(
            business=self.tenant["business"], warehouse=self.tenant["warehouse"],
            product=self.product, batch_number="EXPIRED-1", quantity=5,
            expires_at=today - timedelta(days=1),
        )
        earlier_valid = StockBatch.objects.create(
            business=self.tenant["business"], warehouse=self.tenant["warehouse"],
            product=self.product, batch_number="VALID-1", quantity=5,
            expires_at=today + timedelta(days=5),
        )
        sale_id = self.create_sale_with_item("POS-EXPIRY-FEFO")

        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{"payment_method": "cash", "amount_received": "200.00"}]},
            format="json",
        )

        self.assertEqual(completed.status_code, 200, completed.data)
        expired.refresh_from_db()
        earlier_valid.refresh_from_db()
        self.assertEqual(expired.quantity, 5)
        self.assertEqual(earlier_valid.quantity, 3)

    def test_sale_is_rejected_when_only_expired_batch_stock_remains(self):
        expired = StockBatch.objects.create(
            business=self.tenant["business"], warehouse=self.tenant["warehouse"],
            product=self.product, batch_number="EXPIRED-ONLY", quantity=10,
            expires_at=timezone.localdate() - timedelta(days=1),
        )
        sale_id = self.create_sale_with_item("POS-EXPIRED-ONLY")

        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{"payment_method": "cash", "amount_received": "200.00"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("unexpired batch stock", str(response.data["detail"]))
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 10)
        expired.refresh_from_db()
        self.assertEqual(expired.quantity, 10)
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 10)

    def test_duplicate_split_payment_method_is_rejected(self):
        sale_id = self.create_sale_with_item("POS-DUPLICATE-TENDER")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "bank", "amount": "100.00", "reference": "BANK-A"},
                {"payment_method": "bank", "amount": "100.00", "reference": "BANK-B"},
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("only be included once", str(response.data["detail"]))

    def test_zero_total_sale_completes_without_fake_payment(self):
        sale_id = self.create_sale_with_item("POS-ZERO-TOTAL")
        item = Sale.objects.get(pk=sale_id).items.get()
        item.discount = Decimal("200.00")
        item.save(update_fields=["discount"])
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": []},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["total"], "0.00")
        self.assertEqual(response.data["payments"], [])

    def test_negative_total_sale_is_rejected(self):
        sale_id = self.create_sale_with_item("POS-NEGATIVE-TOTAL")
        item = Sale.objects.get(pk=sale_id).items.get()
        item.discount = Decimal("201.00")
        item.save(update_fields=["discount"])
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("cannot be negative", str(response.data["detail"]))

    def test_card_payment_saves_safe_metadata_and_posts_to_card_clearing(self):
        sale_id = self.create_sale_with_item("POS-CARD")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{
                "payment_method": "card", "amount": "200.00", "reference": "TERM-998812",
                "payment_details": {"card_last4": "1234", "full_card_number": "4111111111111111", "cvv": "999"},
            }]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        payment = SalePayment.objects.get(sale_id=sale_id)
        self.assertEqual(payment.amount, Decimal("200.00"))
        self.assertEqual(payment.change_amount, Decimal("0.00"))
        self.assertEqual(payment.payment_details, {"card_last4": "1234"})
        self.assertEqual(payment.settlement.status, "pending")
        self.assertEqual(payment.settlement.expected_amount, Decimal("200.00"))
        journal = JournalEntry.objects.get(source_reference="POS-CARD")
        self.assertTrue(journal.lines.filter(account__code="1030", debit=Decimal("200.00")).exists())
        self.assertFalse(journal.lines.filter(account__code="1000", debit__gt=0).exists())

    def test_card_reference_last4_and_overpayment_are_validated(self):
        cases = [
            ("POS-CARD-NOREF", {"payment_method": "card", "amount": "200.00"}, "reference"),
            ("POS-CARD-LAST4", {"payment_method": "card", "amount": "200.00", "reference": "TERM-1", "payment_details": {"card_last4": "123"}}, "exactly 4"),
            ("POS-CARD-OVER", {"payment_method": "card", "amount": "250.00", "reference": "TERM-2"}, "cannot exceed"),
        ]
        for number, payment, message in cases:
            with self.subTest(number=number):
                sale_id = self.create_sale_with_item(number)
                response = self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [payment]}, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, str(response.data["detail"]).lower())

    def test_cheque_payment_requires_metadata_and_posts_to_cheques_receivable(self):
        sale_id = self.create_sale_with_item("POS-CHEQUE")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{
                "payment_method": "cheque", "amount": "200.00",
                "payment_details": {"cheque_number": "001288", "bank_name": "KCB", "cheque_date": "2026-09-09"},
            }]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        payment = SalePayment.objects.get(sale_id=sale_id)
        self.assertEqual(payment.reference, "001288")
        self.assertEqual(payment.payment_details["bank_name"], "KCB")
        self.assertEqual(payment.settlement.status, "pending")
        journal = JournalEntry.objects.get(source_reference="POS-CHEQUE")
        self.assertTrue(journal.lines.filter(account__code="1110", debit=Decimal("200.00")).exists())
        self.assertFalse(journal.lines.filter(account__code="1000", debit__gt=0).exists())

    def test_cheque_missing_details_are_rejected(self):
        valid = {"cheque_number": "001288", "bank_name": "KCB", "cheque_date": "2026-09-09"}
        for index, missing in enumerate(valid):
            with self.subTest(missing=missing):
                sale_id = self.create_sale_with_item(f"POS-CHEQUE-MISSING-{index}")
                details = {key: value for key, value in valid.items() if key != missing}
                response = self.client.post(
                    f"/api/v1/pos-sales/{sale_id}/complete/",
                    {"payments": [{"payment_method": "cheque", "amount": "200.00", "payment_details": details}]},
                    format="json",
                )
                self.assertEqual(response.status_code, 400)

    def test_split_cash_and_card_keep_separate_allocations(self):
        sale_id = self.create_sale_with_item("POS-CASH-CARD")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "50.00"},
                {"payment_method": "card", "amount": "150.00", "reference": "TERM-SPLIT", "payment_details": {"card_last4": "7788"}},
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual({row["payment_method"] for row in response.data["payments"]}, {"cash", "card"})

    def test_owner_can_settle_exact_amount_once(self):
        sale_id = self.create_sale_with_item("POS-CARD-SETTLE")
        completed = self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "card", "amount": "200.00", "reference": "TERM-SETTLE"}]}, format="json")
        settlement = PaymentSettlement.objects.get(payment__sale_id=sale_id)
        self.client.force_authenticate(self.tenant["owner"])
        wrong = self.client.post(f"/api/v1/pos-sales/settlements/{settlement.id}/settle/", {"settled_amount": "199.00", "settlement_reference": "BANK-WRONG", "settlement_date": "2026-09-09"}, format="json")
        self.assertEqual(wrong.status_code, 400)
        settled = self.client.post(f"/api/v1/pos-sales/settlements/{settlement.id}/settle/", {"settled_amount": "200.00", "settlement_reference": "BANK-OK", "settlement_date": "2026-09-09"}, format="json")
        self.assertEqual(settled.status_code, 200, settled.data)
        self.assertEqual(settled.data["status"], "settled")
        self.assertEqual(settled.data["reviewed_by"], self.tenant["owner"].id)
        duplicate = self.client.post(f"/api/v1/pos-sales/settlements/{settlement.id}/settle/", {"settled_amount": "200.00", "settlement_reference": "BANK-TWICE", "settlement_date": "2026-09-09"}, format="json")
        self.assertEqual(duplicate.status_code, 400)

    def test_bounced_cheque_preserves_completed_sale_and_payment(self):
        sale_id = self.create_sale_with_item("POS-CHEQUE-BOUNCE")
        customer = Customer.objects.create(business=self.tenant["business"], name="Cheque Customer", phone="0700000099", allow_credit=True)
        Sale.objects.filter(pk=sale_id).update(customer=customer)
        completed = self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "cheque", "amount": "200.00", "payment_details": {"cheque_number": "BOUNCE-1", "bank_name": "KCB", "cheque_date": "2026-09-09"}}]}, format="json")
        self.assertEqual(completed.status_code, 200, completed.data)
        payment = SalePayment.objects.get(sale_id=sale_id)
        self.client.force_authenticate(self.tenant["owner"])
        failed = self.client.post(f"/api/v1/pos-sales/settlements/{payment.settlement.id}/fail/", {"reason": "Insufficient funds", "recovery_customer_id": customer.id}, format="json")
        self.assertEqual(failed.status_code, 200, failed.data)
        self.assertEqual(failed.data["status"], "failed")
        self.assertEqual(failed.data["failure_reason"], "Insufficient funds")
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "completed")
        self.assertTrue(SalePayment.objects.filter(pk=payment.id).exists())
        self.assertEqual(CustomerDebtTransaction.objects.get(reference=f"BOUNCED-SETTLEMENT-{payment.settlement.id}").amount, Decimal("200.00"))
        bounced_journal = JournalEntry.objects.get(source_type="bounced_cheque", source_reference=f"BOUNCED-CHEQUE-{payment.settlement.id}")
        self.assertTrue(bounced_journal.lines.filter(account__code="1100", debit=Decimal("200.00")).exists())
        self.assertTrue(bounced_journal.lines.filter(account__code="1110", credit=Decimal("200.00")).exists())
        settle_after_failure = self.client.post(f"/api/v1/pos-sales/settlements/{payment.settlement.id}/settle/", {"settled_amount": "200.00", "settlement_reference": "NO", "settlement_date": "2026-09-09"}, format="json")
        self.assertEqual(settle_after_failure.status_code, 400)

    def test_card_settlement_with_fee_posts_net_bank_and_fee_once(self):
        sale_id = self.create_sale_with_item("POS-CARD-FEE")
        self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "card", "amount": "200.00", "reference": "TERM-FEE"}]}, format="json")
        settlement = PaymentSettlement.objects.get(payment__sale_id=sale_id)
        self.client.force_authenticate(self.tenant["owner"])
        response = self.client.post(f"/api/v1/pos-sales/settlements/{settlement.id}/settle/", {"settled_amount": "197.00", "processing_fee": "3.00", "settlement_reference": "BANK-FEE", "settlement_date": "2026-09-09"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        journal = JournalEntry.objects.get(source_type="payment_settlement", source_reference=f"SETTLEMENT-{settlement.id}")
        self.assertTrue(journal.lines.filter(account__code="1010", debit=Decimal("197.00")).exists())
        self.assertTrue(journal.lines.filter(account__code="6105", debit=Decimal("3.00")).exists())
        self.assertTrue(journal.lines.filter(account__code="1030", credit=Decimal("200.00")).exists())
        self.assertEqual(JournalEntry.objects.filter(source_type="payment_settlement", source_reference=f"SETTLEMENT-{settlement.id}").count(), 1)

    def test_bounced_cheque_without_customer_is_blocked(self):
        sale_id = self.create_sale_with_item("POS-CHEQUE-NO-CUSTOMER")
        self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "cheque", "amount": "200.00", "payment_details": {"cheque_number": "NO-CUSTOMER", "bank_name": "KCB", "cheque_date": "2026-09-09"}}]}, format="json")
        settlement = PaymentSettlement.objects.get(payment__sale_id=sale_id)
        self.client.force_authenticate(self.tenant["owner"])
        response = self.client.post(f"/api/v1/pos-sales/settlements/{settlement.id}/fail/", {"reason": "Insufficient funds"}, format="json")
        self.assertEqual(response.status_code, 400)
        settlement.refresh_from_db()
        self.assertEqual(settlement.status, "pending")

    def test_cashier_cannot_list_or_review_settlements(self):
        sale_id = self.create_sale_with_item("POS-CARD-PERMISSION")
        self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "card", "amount": "200.00", "reference": "TERM-PERM"}]}, format="json")
        settlement = PaymentSettlement.objects.get(payment__sale_id=sale_id)
        self.assertEqual(self.client.get("/api/v1/pos-sales/settlements/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/pos-sales/settlements/{settlement.id}/fail/", {"reason": "Not allowed"}, format="json").status_code, 403)

    def test_manager_is_limited_to_own_branch_settlements(self):
        sale_id = self.create_sale_with_item("POS-CARD-MANAGER")
        self.client.post(f"/api/v1/pos-sales/{sale_id}/complete/", {"payments": [{"payment_method": "card", "amount": "200.00", "reference": "TERM-MANAGER"}]}, format="json")
        own = PaymentSettlement.objects.get(payment__sale_id=sale_id)
        other_branch = Branch.objects.create(business=self.tenant["business"], name="Settlement Other Branch", is_active=True)
        foreign_sale = Sale.objects.create(business=self.tenant["business"], branch=other_branch, cashier=self.cashier, sale_number="POS-FOREIGN-SETTLEMENT", status="completed", total=Decimal("10.00"))
        foreign_payment = SalePayment.objects.create(sale=foreign_sale, amount=Decimal("10.00"), amount_received=Decimal("10.00"), payment_method="card", reference="TERM-FOREIGN")
        foreign = PaymentSettlement.objects.create(payment=foreign_payment, business=self.tenant["business"], branch=other_branch, expected_amount=Decimal("10.00"))
        manager = get_user_model().objects.create_user(username="0755000003", phone="0755000003", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="manager")
        self.client.force_authenticate(manager)
        listing = self.client.get("/api/v1/pos-sales/settlements/?status=pending")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual({row["id"] for row in listing.data}, {own.id})
        blocked = self.client.post(f"/api/v1/pos-sales/settlements/{foreign.id}/fail/", {"reason": "Wrong branch"}, format="json")
        self.assertEqual(blocked.status_code, 404)

    def test_duplicate_card_and_bank_references_are_blocked_per_business(self):
        for method, reference in (("card", "TERM-DUP-1"), ("bank", "BANK-DUP-1")):
            first_id = self.create_sale_with_item(f"POS-{method}-DUP-1")
            first = self.client.post(
                f"/api/v1/pos-sales/{first_id}/complete/",
                {"payments": [{"payment_method": method, "amount": "200.00", "reference": reference}]},
                format="json",
            )
            self.assertEqual(first.status_code, 200, first.data)
            second_id = self.create_sale_with_item(f"POS-{method}-DUP-2")
            second = self.client.post(
                f"/api/v1/pos-sales/{second_id}/complete/",
                {"payments": [{"payment_method": method, "amount": "200.00", "reference": reference.lower()}]},
                format="json",
            )
            self.assertEqual(second.status_code, 400)
            self.assertIn("already been used", str(second.data["detail"]))
            self.assertFalse(SalePayment.objects.filter(sale_id=second_id).exists())

    def test_duplicate_split_reference_and_excess_allocations_are_blocked(self):
        sale_id = self.create_sale_with_item("POS-SPLIT-REFERENCE-DUP")
        duplicate = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "bank", "amount": "100.00", "reference": "SAME-REF"},
                {"payment_method": "bank", "amount": "100.00", "reference": "same-ref"},
            ]},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("Duplicate payment reference", str(duplicate.data["detail"]))
        excessive = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{"payment_method": "cash", "amount_received": "20.00"} for _ in range(11)]},
            format="json",
        )
        self.assertEqual(excessive.status_code, 400)
        self.assertIn("Too many payment allocations", str(excessive.data["detail"]))

    def test_manual_mpesa_and_manager_required_cheque_are_server_enforced(self):
        manual_id = self.create_sale_with_item("POS-MANUAL-MPESA")
        manual = self.client.post(
            f"/api/v1/pos-sales/{manual_id}/complete/",
            {"payments": [{"payment_method": "mpesa", "amount": "200.00", "reference": "MANUAL-1", "payment_details": {"entry_mode": "manual"}}]},
            format="json",
        )
        self.assertEqual(manual.status_code, 400)
        self.assertIn("Manager approval", str(manual.data["detail"]))
        PaymentMethod.objects.filter(business=self.tenant["business"], method_type="cheque").update(requires_manager=True)
        cheque_id = self.create_sale_with_item("POS-MANAGER-CHEQUE")
        cheque = self.client.post(
            f"/api/v1/pos-sales/{cheque_id}/complete/",
            {"payments": [{"payment_method": "cheque", "amount": "200.00", "payment_details": {"cheque_number": "MGR-1", "bank_name": "KCB", "cheque_date": "2026-09-09"}}]},
            format="json",
        )
        self.assertEqual(cheque.status_code, 400)
        self.assertIn("requires manager", str(cheque.data["detail"]).lower())

    def request_payment_override(self, sale_id, **overrides):
        payload = {
            "action": "restricted_payment_method",
            "payment_method": "cheque",
            "amount": "200.00",
            "reference": "MGR-APPROVED-1",
            "reason": "Customer cheque approved by supervisor",
        }
        payload.update(overrides)
        return self.client.post(
            f"/api/v1/pos-sales/{sale_id}/payment-override/",
            payload,
            format="json",
        )

    def approve_payment_override(self, approval_id):
        self.client.force_authenticate(self.tenant["owner"])
        response = self.client.post(
            f"/api/v1/pos-sales/payment-overrides/{approval_id}/review/",
            {"decision": "approved", "note": "Verified supporting evidence"},
            format="json",
        )
        self.client.force_authenticate(self.cashier)
        return response

    def test_restricted_payment_uses_approved_override_once_and_is_audited(self):
        PaymentMethod.objects.filter(
            business=self.tenant["business"], method_type="cheque"
        ).update(requires_manager=True)
        sale_id = self.create_sale_with_item("POS-PAYMENT-OVERRIDE")
        requested = self.request_payment_override(sale_id)
        self.assertEqual(requested.status_code, 201, requested.data)
        self.assertEqual(self.approve_payment_override(requested.data["id"]).status_code, 200)
        payment = {
            "payment_method": "cheque",
            "amount": "200.00",
            "reference": "MGR-APPROVED-1",
            "payment_details": {
                "cheque_number": "MGR-APPROVED-1",
                "bank_name": "KCB",
                "cheque_date": "2026-09-15",
            },
            "override_approval_id": requested.data["id"],
        }
        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [payment]},
            format="json",
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        approval = SalePaymentOverrideApproval.objects.get(pk=requested.data["id"])
        self.assertEqual(approval.status, "used")
        self.assertIsNotNone(approval.used_at)
        audit = PaymentAuditLog.objects.get(
            payment__sale_id=sale_id, action="manager_override"
        )
        self.assertEqual(audit.details["approval_id"], approval.id)
        self.assertEqual(audit.details["approved_by_id"], self.tenant["owner"].id)

    def test_split_payment_only_requires_override_for_restricted_tender(self):
        PaymentMethod.objects.filter(
            business=self.tenant["business"], method_type="cheque"
        ).update(requires_manager=True)
        sale_id = self.create_sale_with_item("POS-PAYMENT-OVERRIDE-SPLIT")
        requested = self.request_payment_override(
            sale_id, amount="150.00", reference="MGR-SPLIT-1"
        )
        self.approve_payment_override(requested.data["id"])
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "50.00"},
                {
                    "payment_method": "cheque", "amount": "150.00",
                    "reference": "MGR-SPLIT-1",
                    "payment_details": {
                        "cheque_number": "MGR-SPLIT-1", "bank_name": "KCB",
                        "cheque_date": "2026-09-15",
                    },
                    "override_approval_id": requested.data["id"],
                },
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            PaymentAuditLog.objects.filter(
                sale_id=sale_id, action="manager_override"
            ).count(),
            1,
        )

    def test_manual_mpesa_approval_is_exact_and_single_use(self):
        sale_id = self.create_sale_with_item("POS-MANUAL-MPESA-APPROVED")
        requested = self.request_payment_override(
            sale_id,
            action="manual_mpesa",
            payment_method="mpesa",
            reference="MANUAL-MPESA-OK",
        )
        self.assertEqual(requested.status_code, 201, requested.data)
        self.approve_payment_override(requested.data["id"])
        wrong = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{
                "payment_method": "mpesa", "amount": "200.00",
                "reference": "MANUAL-MPESA-WRONG",
                "payment_details": {"entry_mode": "manual"},
                "override_approval_id": requested.data["id"],
            }]},
            format="json",
        )
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(
            SalePaymentOverrideApproval.objects.get(pk=requested.data["id"]).status,
            "approved",
        )
        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{
                "payment_method": "mpesa", "amount": "200.00",
                "reference": "MANUAL-MPESA-OK",
                "payment_details": {"entry_mode": "manual"},
                "override_approval_id": requested.data["id"],
            }]},
            format="json",
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        approval = SalePaymentOverrideApproval.objects.get(pk=requested.data["id"])
        self.assertEqual(approval.status, "used")
        self.assertTrue(PaymentAuditLog.objects.filter(
            sale_id=sale_id, action="manager_override"
        ).exists())

    def test_failed_checkout_does_not_consume_payment_override(self):
        PaymentMethod.objects.filter(
            business=self.tenant["business"], method_type="cheque"
        ).update(requires_manager=True)
        sale_id = self.create_sale_with_item("POS-PAYMENT-OVERRIDE-ROLLBACK")
        requested = self.request_payment_override(
            sale_id, reference="MGR-ROLLBACK-1"
        )
        self.approve_payment_override(requested.data["id"])
        sale = Sale.objects.get(pk=sale_id)
        payment = {
            "payment_method": "cheque", "amount": "200.00",
            "reference": "MGR-ROLLBACK-1",
            "payment_details": {
                "cheque_number": "MGR-ROLLBACK-1", "bank_name": "KCB",
                "cheque_date": "2026-09-15",
            },
            "override_approval_id": requested.data["id"],
        }
        with patch(
            "sales.services.post_sale_to_accounting",
            side_effect=RuntimeError("forced accounting failure"),
        ):
            with self.assertRaises(RuntimeError):
                complete_sale(sale=sale, payments=[payment])
        approval = SalePaymentOverrideApproval.objects.get(pk=requested.data["id"])
        self.assertEqual(approval.status, "approved")
        self.assertIsNone(approval.used_at)
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "draft")

    def test_payment_success_is_audited_and_cashier_cannot_read_audit(self):
        sale_id = self.create_sale_with_item("POS-AUDIT-BANK")
        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{"payment_method": "bank", "amount": "200.00", "reference": "BANK-AUDIT-1"}]},
            format="json",
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        payment = SalePayment.objects.get(sale_id=sale_id)
        completed_log = PaymentAuditLog.objects.get(payment=payment, action="payment_completed")
        self.assertEqual(completed_log.actor, self.cashier)
        self.assertEqual(completed_log.details["reference"], "BANK-AUDIT-1")
        self.assertTrue(PaymentAuditLog.objects.filter(payment=payment, action="manual_reference").exists())
        self.assertEqual(self.client.get("/api/v1/pos-sales/payment-audit/").status_code, 403)
        self.client.force_authenticate(self.tenant["owner"])
        listing = self.client.get("/api/v1/pos-sales/payment-audit/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual({row["action"] for row in listing.data}, {"payment_completed", "manual_reference"})

    def test_disabled_payment_method_is_rejected(self):
        PaymentMethod.objects.filter(
            business=self.tenant["business"],
            method_type="bank",
        ).update(is_active=False)
        sale_id = self.create_sale_with_item("POS-DISABLED-BANK")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {
                "payments": [{
                    "payment_method": "bank",
                    "amount": "200.00",
                    "reference": "BANK-001",
                }],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Stock.objects.get(
                product=self.product,
                warehouse=self.tenant["warehouse"],
            ).quantity,
            10,
        )

    def test_pos_payment_methods_are_business_scoped(self):
        response = self.client.get("/api/v1/sales/payment-methods/")
        self.assertEqual(response.status_code, 200)
        types = {row["method_type"] for row in response.data}
        self.assertIn("cash", types)

    def test_branch_payment_method_overrides_global(self):
        PaymentMethod.objects.create(
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            name="Cash",
            method_type="cash",
            is_active=False,
        )
        response = self.client.get("/api/v1/sales/payment-methods/")
        self.assertEqual(response.status_code, 200)
        types = {row["method_type"] for row in response.data}
        self.assertNotIn("cash", types)

    def test_split_mpesa_requires_verified_stk_payment(self):
        sale_id = self.create_sale_with_item("POS-SPLIT-FAKE-MPESA")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "100.00"},
                {"payment_method": "mpesa", "amount": "100.00", "reference": "FAKE12345"},
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            10,
        )

    def test_verified_split_mpesa_is_reused_without_duplication(self):
        sale_id = self.create_sale_with_item("POS-SPLIT-VERIFIED")
        sale = Sale.objects.get(pk=sale_id)
        payment = SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount="100.00",
            amount_received="100.00",
            change_amount="0.00",
            reference="VERIFIED123",
        )
        MpesaSTKRequest.objects.create(
            business=sale.business,
            branch=sale.branch,
            sale=sale,
            payment=payment,
            checkout_request_id="split-verified-1",
            phone_number="254712345678",
            amount="100.00",
            purpose="split_tender",
            status="success",
        )
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "100.00"},
                {"payment_method": "mpesa", "amount": "100.00", "reference": "VERIFIED123"},
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(SalePayment.objects.filter(sale=sale, payment_method="mpesa").count(), 1)
        self.assertEqual(SalePayment.objects.filter(sale=sale, payment_method="cash").count(), 1)
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            8,
        )

    def test_verified_split_mpesa_wrong_amount_is_rejected(self):
        sale_id = self.create_sale_with_item("POS-SPLIT-WRONG-AMOUNT")
        sale = Sale.objects.get(pk=sale_id)
        payment = SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount="80.00",
            amount_received="80.00",
            change_amount="0.00",
            reference="AMOUNT123",
        )
        MpesaSTKRequest.objects.create(
            business=sale.business,
            branch=sale.branch,
            sale=sale,
            payment=payment,
            checkout_request_id="split-wrong-amount-1",
            phone_number="254712345678",
            amount="80.00",
            purpose="split_tender",
            status="success",
        )
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "100.00"},
                {"payment_method": "mpesa", "amount": "100.00", "reference": "AMOUNT123"},
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            10,
        )

    def test_verified_split_mpesa_receipt_cannot_be_reused_on_another_sale(self):
        first_id = self.create_sale_with_item("POS-SPLIT-RECEIPT-ONE")
        first_sale = Sale.objects.get(pk=first_id)
        payment = SalePayment.objects.create(
            sale=first_sale,
            payment_method="mpesa",
            amount="100.00",
            amount_received="100.00",
            change_amount="0.00",
            reference="ONE-RECEIPT",
        )
        MpesaSTKRequest.objects.create(
            business=first_sale.business,
            branch=first_sale.branch,
            sale=first_sale,
            payment=payment,
            checkout_request_id="split-receipt-one",
            phone_number="254712345678",
            amount="100.00",
            purpose="split_tender",
            status="success",
        )
        second_id = self.create_sale_with_item("POS-SPLIT-RECEIPT-TWO")
        response = self.client.post(
            f"/api/v1/pos-sales/{second_id}/complete/",
            {"payments": [
                {"payment_method": "cash", "amount_received": "100.00"},
                {"payment_method": "mpesa", "amount": "100.00", "reference": "ONE-RECEIPT"},
            ]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_paid_draft_recovery_completes_with_remaining_cash(self):
        sale_id = self.create_sale_with_item("POS-RECOVER-CASH")
        sale = Sale.objects.get(pk=sale_id)
        SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount=Decimal("80.00"),
            amount_received=Decimal("80.00"),
            change_amount=Decimal("0.00"),
            reference="RECOVER-MPESA-1",
        )
        listed = self.client.get("/api/v1/pos-sales/recoverable/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data[0]["received_amount"], "80.00")
        self.assertEqual(listed.data[0]["outstanding_amount"], "120.00")
        response = self.client.post(
            f"/api/v1/pos-sales/recoverable/{sale_id}/complete/",
            {"payments": [{"payment_method": "cash", "amount_received": "120.00"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        sale.refresh_from_db()
        self.assertEqual(sale.status, "completed")
        self.assertEqual(sale.payments.aggregate(total=Sum("amount"))["total"], Decimal("200.00"))
        self.assertEqual(sale.payments.filter(payment_method="mpesa").count(), 1)
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            8,
        )

    def test_fully_paid_draft_can_finalize_without_new_payment(self):
        sale_id = self.create_sale_with_item("POS-RECOVER-FULL")
        sale = Sale.objects.get(pk=sale_id)
        SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount=Decimal("200.00"),
            amount_received=Decimal("200.00"),
            change_amount=Decimal("0.00"),
            reference="RECOVER-FULL-1",
        )
        response = self.client.post(
            f"/api/v1/pos-sales/recoverable/{sale_id}/complete/",
            {"payments": []},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "completed")

    def test_paid_draft_cannot_be_cancelled_or_edited(self):
        sale_id = self.create_sale_with_item("POS-PAID-DRAFT-LOCK")
        sale = Sale.objects.get(pk=sale_id)
        SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount=Decimal("50.00"),
            amount_received=Decimal("50.00"),
            change_amount=Decimal("0.00"),
            reference="TEST-MPESA-LOCK",
        )
        cancelled = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/cancel/",
            {"reason": "Checkout failed"},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 400)
        added = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/add-item/",
            {"product_id": self.product.id, "quantity": "1"},
            format="json",
        )
        self.assertEqual(added.status_code, 400)
        item = sale.items.first()
        discounted = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/discounts/",
            {"discounts": [{"item_id": item.id, "amount": "1.00"}]},
            format="json",
        )
        self.assertEqual(discounted.status_code, 400)
        sale.refresh_from_db()
        self.assertEqual(sale.status, "draft")

    def test_other_cashier_cannot_see_or_complete_recoverable_sale(self):
        sale_id = self.create_sale_with_item("POS-RECOVERY-PRIVATE")
        sale = Sale.objects.get(pk=sale_id)
        SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount=Decimal("80.00"),
            amount_received=Decimal("80.00"),
            change_amount=Decimal("0.00"),
            reference="PRIVATE-MPESA-1",
        )
        other_cashier = get_user_model().objects.create_user(
            username="0755000003",
            phone="0755000003",
            password="TestPass123",
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            role="cashier",
        )
        self.client.force_authenticate(other_cashier)
        listed = self.client.get("/api/v1/pos-sales/recoverable/")
        self.assertEqual(listed.status_code, 200)
        self.assertFalse(any(row["id"] == sale_id for row in listed.data))
        completed = self.client.post(
            f"/api/v1/pos-sales/recoverable/{sale_id}/complete/",
            {"payments": [{"payment_method": "cash", "amount_received": "120.00"}]},
            format="json",
        )
        self.assertEqual(completed.status_code, 404)

    def test_complete_sale_retry_does_not_duplicate_side_effects(self):
        sale_id = self.create_sale_with_item("POS-IDEMPOTENT-COMPLETE")
        payload = {"payments": [{"payment_method": "cash", "amount_received": "200.00"}]}
        first = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            payload,
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)
        stock_after_first = Stock.objects.get(
            product=self.product,
            warehouse=self.tenant["warehouse"],
        ).quantity
        payment_count = SalePayment.objects.filter(sale_id=sale_id).count()
        journal_count = JournalEntry.objects.filter(
            business=self.tenant["business"],
            source_type="sale",
            source_reference="POS-IDEMPOTENT-COMPLETE",
        ).count()
        shift = CashierShift.objects.get(cashier=self.cashier, status="open")
        cash_sales = calculate_cashier_shift_summary(shift)["cash_sales"]

        second = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            payload,
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data["status"], "completed")
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            stock_after_first,
        )
        self.assertEqual(SalePayment.objects.filter(sale_id=sale_id).count(), payment_count)
        self.assertEqual(
            JournalEntry.objects.filter(
                business=self.tenant["business"],
                source_type="sale",
                source_reference="POS-IDEMPOTENT-COMPLETE",
            ).count(),
            journal_count,
        )
        self.assertEqual(calculate_cashier_shift_summary(shift)["cash_sales"], cash_sales)

    def test_create_sale_retry_returns_same_sale(self):
        payload = {
            "business": self.tenant["business"].id,
            "branch": self.tenant["branch"].id,
            "sale_number": "POS-IDEMPOTENT-CREATE",
        }
        first = self.client.post("/api/v1/pos-sales/create/", payload, format="json")
        self.assertIn(first.status_code, [200, 201])
        second = self.client.post("/api/v1/pos-sales/create/", payload, format="json")
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Sale.objects.filter(sale_number="POS-IDEMPOTENT-CREATE").count(), 1)

    def test_sale_number_retry_is_cashier_scoped(self):
        other_cashier = get_user_model().objects.create_user(
            username="0755000004",
            phone="0755000004",
            password="TestPass123",
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            role="cashier",
        )
        sale = Sale.objects.create(
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            cashier=other_cashier,
            sale_number="POS-OTHER-CASHIER-IDEMPOTENCY",
        )
        response = self.client.post(
            "/api/v1/pos-sales/create/",
            {
                "business": self.tenant["business"].id,
                "branch": self.tenant["branch"].id,
                "sale_number": sale.sale_number,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_credit_completion_retry_creates_one_debt(self):
        customer = Customer.objects.create(
            business=self.tenant["business"],
            name="Credit Customer",
            allow_credit=True,
            credit_limit=Decimal("1000.00"),
        )
        sale_id = self.create_sale_with_item("POS-IDEMPOTENT-CREDIT")
        Sale.objects.filter(pk=sale_id).update(customer=customer)
        payload = {"payments": [{"payment_method": "credit", "amount": "200.00"}]}
        first = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            payload,
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)
        second = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            payload,
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(
            CustomerDebtTransaction.objects.filter(
                sale_id=sale_id,
                transaction_type="credit_sale",
            ).count(),
            1,
        )

    def test_paid_held_sale_is_hidden_and_cannot_resume_or_cancel(self):
        sale = Sale.objects.create(
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            cashier=self.cashier,
            sale_number="HOLD-PAID-001",
            is_held=True,
            status="draft",
        )
        SalePayment.objects.create(
            sale=sale,
            payment_method="mpesa",
            amount=Decimal("50.00"),
            amount_received=Decimal("50.00"),
            change_amount=Decimal("0.00"),
            reference="MPESA-HOLD-001",
        )
        listed = self.client.get("/api/v1/pos-sales/held/")
        self.assertEqual(listed.status_code, 200)
        self.assertNotIn(sale.id, {row["id"] for row in listed.data})
        resumed = self.client.post(f"/api/v1/pos-sales/held/{sale.id}/resume/", {}, format="json")
        self.assertEqual(resumed.status_code, 404)
        cancelled = self.client.post(f"/api/v1/pos-sales/held/{sale.id}/cancel/", {}, format="json")
        self.assertIn(cancelled.status_code, [400, 404])
        sale.refresh_from_db()
        self.assertEqual(sale.status, "draft")

    def test_unpaid_held_sale_is_listed_and_resumed_by_deleting_parked_copy(self):
        sale = Sale.objects.create(
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            cashier=self.cashier,
            sale_number="HOLD-UNPAID-001",
            is_held=True,
            status="draft",
        )
        listed = self.client.get("/api/v1/pos-sales/held/")
        self.assertEqual(listed.status_code, 200)
        self.assertIn(sale.id, {row["id"] for row in listed.data})
        resumed = self.client.post(f"/api/v1/pos-sales/held/{sale.id}/resume/", {}, format="json")
        self.assertEqual(resumed.status_code, 200)
        self.assertFalse(Sale.objects.filter(pk=sale.pk).exists())

    def test_unpaid_held_sale_can_be_cancelled(self):
        sale = Sale.objects.create(
            business=self.tenant["business"],
            branch=self.tenant["branch"],
            cashier=self.cashier,
            sale_number="HOLD-UNPAID-CANCEL",
            is_held=True,
            status="draft",
        )
        response = self.client.post(f"/api/v1/pos-sales/held/{sale.id}/cancel/", {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        sale.refresh_from_db()
        self.assertEqual(sale.status, "cancelled")
        self.assertFalse(sale.is_held)

    def test_completed_sale_uses_return_workflow_not_direct_cancel(self):
        sale_id = self.create_sale_with_item("POS-NO-DIRECT-CANCEL")
        completed = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/complete/",
            {"payments": [{"payment_method": "cash", "amount_received": "200.00"}]},
            format="json",
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        cancelled = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/cancel/",
            {"reason": "Changed mind"},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 400)
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "completed")


@override_settings(DUKAOS_PUBLIC_API_URL="https://api.example.test")
class SaleDiscountApprovalWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Discount Approval Shop",
            owner_first_name="Owner",
            owner_last_name="Discount",
            phone="0755111101",
            password="TestPass123",
        )
        create_default_chart_of_accounts(business=self.tenant["business"])
        self.cashier = get_user_model().objects.create_user(
            username="0755111102", phone="0755111102", password="TestPass123",
            business=self.tenant["business"], branch=self.tenant["branch"], role="cashier",
            can_apply_discount=True, max_discount_percentage=Decimal("5.00"),
        )
        CashierShift.objects.create(
            business=self.tenant["business"], branch=self.tenant["branch"],
            cashier=self.cashier, opened_by=self.tenant["owner"],
            shift_date=timezone.localdate(),
        )
        category = Category.objects.create(business=self.tenant["business"], name="Discounted")
        unit = Unit.objects.create(business=self.tenant["business"], name="Each", abbreviation="ea")
        self.product = Product.objects.create(
            business=self.tenant["business"], category=category, unit=unit,
            name="Approval Item", sku="APPROVAL-1", selling_price=100,
        )
        record_stock_transaction(
            business=self.tenant["business"], branch=self.tenant["branch"],
            warehouse=self.tenant["warehouse"], product=self.product,
            transaction_type="opening", quantity=20, created_by=self.tenant["owner"],
        )
        self.client = APIClient()
        self.client.force_authenticate(self.cashier)

    def create_sale(self, number):
        created = self.client.post(
            "/api/v1/pos-sales/create/",
            {"business": self.tenant["business"].id, "branch": self.tenant["branch"].id, "sale_number": number},
            format="json",
        )
        added = self.client.post(
            f"/api/v1/pos-sales/{created.data['id']}/add-item/",
            {"product_id": self.product.id, "quantity": "2"}, format="json",
        )
        self.assertEqual(added.status_code, 201, added.data)
        return created.data["id"], added.data["items"][0]["id"]

    def request_approval(self, sale_id, item_id, amount="20.00"):
        return self.client.post(
            f"/api/v1/pos-sales/{sale_id}/discount-approval/",
            {"discounts": [{"item_id": item_id, "amount": amount}], "reason": "Customer retention"},
            format="json",
        )

    def test_within_limit_discount_does_not_require_approval(self):
        sale_id, item_id = self.create_sale("DISC-WITHIN")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/discounts/",
            {"discounts": [{"item_id": item_id, "amount": "10.00"}]}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_above_limit_discount_is_rejected_without_approval(self):
        sale_id, item_id = self.create_sale("DISC-NO-APPROVAL")
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/discounts/",
            {"discounts": [{"item_id": item_id, "amount": "20.00"}]}, format="json",
        )
        self.assertEqual(response.status_code, 400)


    def test_manager_approval_can_be_consumed_exactly_once(self):
        sale_id, item_id = self.create_sale("DISC-APPROVED")
        requested = self.request_approval(sale_id, item_id)
        self.assertEqual(requested.status_code, 201, requested.data)
        self.client.force_authenticate(self.tenant["owner"])
        reviewed = self.client.post(
            f"/api/v1/pos-sales/discount-approvals/{requested.data['id']}/review/",
            {"decision": "approved", "note": "Approved for retention"}, format="json",
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.client.force_authenticate(self.cashier)
        payload = {"discounts": [{"item_id": item_id, "amount": "20.00"}], "approval_id": requested.data["id"]}
        applied = self.client.post(f"/api/v1/pos-sales/{sale_id}/discounts/", payload, format="json")
        self.assertEqual(applied.status_code, 200, applied.data)
        approval = SaleDiscountApproval.objects.get(pk=requested.data["id"])
        self.assertEqual(approval.status, "used")
        self.assertIsNotNone(approval.used_at)
        reused = self.client.post(f"/api/v1/pos-sales/{sale_id}/discounts/", payload, format="json")
        self.assertEqual(reused.status_code, 400)

    def test_altered_discount_cannot_use_approval(self):
        sale_id, item_id = self.create_sale("DISC-ALTERED")
        requested = self.request_approval(sale_id, item_id)
        self.client.force_authenticate(self.tenant["owner"])
        self.client.post(
            f"/api/v1/pos-sales/discount-approvals/{requested.data['id']}/review/",
            {"decision": "approved"}, format="json",
        )
        self.client.force_authenticate(self.cashier)
        response = self.client.post(
            f"/api/v1/pos-sales/{sale_id}/discounts/",
            {"discounts": [{"item_id": item_id, "amount": "25.00"}], "approval_id": requested.data["id"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_cross_branch_manager_cannot_review_approval(self):
        sale_id, item_id = self.create_sale("DISC-CROSS-BRANCH")
        requested = self.request_approval(sale_id, item_id)
        other_branch = Branch.objects.create(business=self.tenant["business"], name="Other Approval Branch")
        manager = get_user_model().objects.create_user(
            username="0755111103", phone="0755111103", password="TestPass123",
            business=self.tenant["business"], branch=other_branch, role="manager",
        )
        self.client.force_authenticate(manager)
        response = self.client.post(
            f"/api/v1/pos-sales/discount-approvals/{requested.data['id']}/review/",
            {"decision": "approved"}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_paid_draft_cannot_request_discount_approval(self):
        sale_id, item_id = self.create_sale("DISC-PAID-DRAFT")
        SalePayment.objects.create(
            sale_id=sale_id, payment_method="mpesa", amount=Decimal("20.00"),
            amount_received=Decimal("20.00"), change_amount=Decimal("0.00"), reference="DISC-PAID-1",
        )
        response = self.request_approval(sale_id, item_id)
        self.assertEqual(response.status_code, 400)


class PromotionWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(
            business_name="Promotion Shop", owner_first_name="Owner",
            owner_last_name="Offers", phone="0755222201", password="TestPass123",
        )
        self.cashier = get_user_model().objects.create_user(
            username="0755222202", phone="0755222202", password="TestPass123",
            business=self.tenant["business"], branch=self.tenant["branch"], role="cashier",
            can_apply_discount=False,
        )
        UserAccessProfile.objects.create(user=self.cashier, permissions={"offers.manage": True})
        CashierShift.objects.create(
            business=self.tenant["business"], branch=self.tenant["branch"],
            cashier=self.cashier, opened_by=self.tenant["owner"], shift_date=timezone.localdate(),
        )
        category = Category.objects.create(business=self.tenant["business"], name="Offers")
        unit = Unit.objects.create(business=self.tenant["business"], name="Each", abbreviation="ea")
        self.product = Product.objects.create(
            business=self.tenant["business"], category=category, unit=unit,
            name="Promotion Product", sku="PROMO-1", selling_price=100,
        )
        record_stock_transaction(
            business=self.tenant["business"], branch=self.tenant["branch"],
            warehouse=self.tenant["warehouse"], product=self.product,
            transaction_type="opening", quantity=10, created_by=self.tenant["owner"],
        )
        self.client = APIClient()
        self.client.force_authenticate(self.cashier)

    def test_granted_cashier_can_create_and_apply_valid_promotion_only(self):
        created = self.client.post("/api/v1/pos-sales/promotions/", {
            "name": "Ten percent off", "product": self.product.id,
            "branch": None, "discount_type": "percentage", "discount_value": "10.00",
            "is_active": True,
        }, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        promotion_id = created.data["id"]

        sale = self.client.post("/api/v1/pos-sales/create/", {
            "business": self.tenant["business"].id, "branch": self.tenant["branch"].id,
            "sale_number": "PROMOTION-VALID",
        }, format="json")
        item_response = self.client.post(
            f"/api/v1/pos-sales/{sale.data['id']}/add-item/",
            {"product_id": self.product.id, "quantity": "2"}, format="json",
        )
        item_id = item_response.data["items"][0]["id"]
        applied = self.client.post(
            f"/api/v1/pos-sales/{sale.data['id']}/discounts/",
            {"discounts": [{"item_id": item_id, "amount": "20.00", "promotion_id": promotion_id}]},
            format="json",
        )
        self.assertEqual(applied.status_code, 200, applied.data)
        self.assertEqual(applied.data["discount"], "20.00", applied.data)

        forged = self.client.post(
            f"/api/v1/pos-sales/{sale.data['id']}/discounts/",
            {"discounts": [{"item_id": item_id, "amount": "25.00", "promotion_id": promotion_id}]},
            format="json",
        )
        self.assertEqual(forged.status_code, 400)


class SaleReceiptSecurityWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Receipt Shop", owner_first_name="Receipt", owner_last_name="Owner", phone="0755333301", password="TestPass123")
        create_default_chart_of_accounts(business=self.tenant["business"])
        self.cashier = get_user_model().objects.create_user(username="0755333302", phone="0755333302", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        CashierShift.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, opened_by=self.tenant["owner"], shift_date=timezone.localdate())
        category = Category.objects.create(business=self.tenant["business"], name="Receipts")
        unit = Unit.objects.create(business=self.tenant["business"], name="Each", abbreviation="ea")
        self.product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Receipt Item", sku="RCP-ITEM", selling_price=Decimal("100.00"))
        record_stock_transaction(business=self.tenant["business"], branch=self.tenant["branch"], warehouse=self.tenant["warehouse"], product=self.product, transaction_type="opening", quantity=30, created_by=self.tenant["owner"])
        self.client = APIClient(); self.client.force_authenticate(self.cashier)

    def sale(self, number, complete=True, reference=None):
        created = self.client.post("/api/v1/pos-sales/create/", {"business": self.tenant["business"].id, "branch": self.tenant["branch"].id, "sale_number": number}, format="json")
        self.client.post(f"/api/v1/pos-sales/{created.data['id']}/add-item/", {"product_id": self.product.id, "quantity": "1.00"}, format="json")
        if complete:
            payments = [{"payment_method": "bank", "amount": "100.00", "reference": reference}] if reference else [{"payment_method": "cash", "amount_received": "100.00"}]
            response = self.client.post(f"/api/v1/pos-sales/{created.data['id']}/complete/", {"payments": payments}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
        return created.data["id"]

    def test_first_print_is_original_and_second_is_reprint(self):
        sale_id = self.sale("RECEIPT-PRINT")
        first = self.client.post(f"/api/v1/pos-sales/receipts/{sale_id}/print/", {}, format="json")
        second = self.client.post(f"/api/v1/pos-sales/receipts/{sale_id}/print/", {}, format="json")
        self.assertEqual(first.status_code, 201); self.assertEqual(first.data["print_log"]["print_type"], "original")
        self.assertEqual(second.data["print_log"]["print_type"], "reprint")
        self.assertEqual(second.data["receipt"]["receipt_print_count"], 2)
        self.client.force_authenticate(self.tenant["owner"])
        history = self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/print-history/")
        self.assertEqual(history.status_code, 200); self.assertEqual(len(history.data), 2)
        self.assertEqual(SaleReceiptPrintLog.objects.filter(sale_id=sale_id, printed_by=self.cashier).count(), 2)

    def test_draft_and_cancelled_sales_cannot_print(self):
        draft_id = self.sale("RECEIPT-DRAFT", complete=False)
        self.assertEqual(self.client.post(f"/api/v1/pos-sales/receipts/{draft_id}/print/", {}, format="json").status_code, 404)
        self.client.post(f"/api/v1/pos-sales/{draft_id}/cancel/", {"reason": "test"}, format="json")
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/receipts/{draft_id}/").status_code, 404)

    def test_cashier_cannot_access_another_cashiers_receipt(self):
        sale_id = self.sale("RECEIPT-CASHIER")
        other = get_user_model().objects.create_user(username="0755333303", phone="0755333303", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/").status_code, 404)

    def test_cross_branch_manager_blocked_and_owner_allowed(self):
        sale_id = self.sale("RECEIPT-BRANCH")
        branch = Branch.objects.create(business=self.tenant["business"], name="Other Receipt Branch")
        manager = get_user_model().objects.create_user(username="0755333304", phone="0755333304", password="TestPass123", business=self.tenant["business"], branch=branch, role="manager")
        self.client.force_authenticate(manager)
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/").status_code, 404)
        self.client.force_authenticate(self.tenant["owner"])
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/").status_code, 200)

    def test_cross_business_and_old_receipt_endpoint_are_scoped(self):
        sale_id = self.sale("RECEIPT-TENANT")
        other = onboard_business(business_name="Other Receipt Shop", owner_first_name="Other", owner_last_name="Owner", phone="0755333399", password="TestPass123")
        self.client.force_authenticate(other["owner"])
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/sales/{sale_id}/receipt/").status_code, 404)

    def test_receipt_searches_payment_reference(self):
        sale_id = self.sale("RECEIPT-SEARCH", reference="BANK-SEARCH-987")
        response = self.client.get("/api/v1/pos-sales/receipts/?search=BANK-SEARCH-987")
        self.assertEqual(response.status_code, 200); self.assertEqual([row["id"] for row in response.data], [sale_id])

    def test_receipt_status_partial_return_and_fully_returned_item(self):
        sale_id = self.sale("RECEIPT-PARTIAL-RETURN")
        sale = Sale.objects.get(pk=sale_id); item = sale.items.first()
        sale_return = SaleReturn.objects.create(sale=sale, business=sale.business, branch=sale.branch, returned_by=self.cashier, return_number="RET-RECEIPT-1", refund_total=Decimal("0.00"), status="completed", approval_status="approved", completed_at=timezone.now())
        SaleReturnItem.objects.create(sale_return=sale_return, sale_item=item, quantity=item.quantity, refund_amount=Decimal("0.00"))
        response = self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/")
        self.assertEqual(response.data["receipt_status"], "PARTIALLY RETURNED"); self.assertEqual(response.data["returned_item_count"], 1)
        self.assertEqual(response.data["items"][0]["returned_quantity"], "1.00"); self.assertTrue(response.data["items"][0]["fully_returned"])

    def test_refunded_receipt_reports_total(self):
        sale_id = self.sale("RECEIPT-REFUNDED"); sale = Sale.objects.get(pk=sale_id)
        sale_return = SaleReturn.objects.create(sale=sale, business=sale.business, branch=sale.branch, returned_by=self.cashier, return_number="RET-RECEIPT-2", refund_total=Decimal("100.00"), status="completed", approval_status="approved", completed_at=timezone.now())
        RefundPayment.objects.create(sale_return=sale_return, amount=Decimal("100.00"), payment_method="cash", processed_by=self.cashier)
        response = self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/")
        self.assertEqual(response.data["receipt_status"], "REFUNDED"); self.assertEqual(response.data["refund_total"], "100.00")

    def test_three_prints_report_count_and_latest_reprint(self):
        sale_id = self.sale("RECEIPT-COUNT")
        for _ in range(3): response = self.client.post(f"/api/v1/pos-sales/receipts/{sale_id}/print/", {}, format="json")
        self.assertEqual(response.data["receipt"]["receipt_print_count"], 3); self.assertEqual(response.data["print_log"]["print_type"], "reprint")

    def test_credit_outstanding_tracks_repayment(self):
        sale_id = self.sale("RECEIPT-CREDIT-BALANCE"); sale = Sale.objects.get(pk=sale_id)
        from customers.models import Customer
        customer = Customer.objects.create(business=sale.business, name="Credit Receipt", phone="0755333388", allow_credit=True, credit_limit=Decimal("1000.00"))
        sale.customer = customer; sale.save(update_fields=["customer"])
        CustomerDebtTransaction.objects.create(customer=customer, business=sale.business, branch=sale.branch, sale=sale, transaction_type="credit_sale", amount=Decimal("500.00"))
        first = self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/"); self.assertEqual(first.data["outstanding_balance"], "500.00")
        CustomerDebtTransaction.objects.create(customer=customer, business=sale.business, branch=sale.branch, transaction_type="repayment", amount=Decimal("300.00"), payment_method="cash")
        second = self.client.get(f"/api/v1/pos-sales/receipts/{sale_id}/"); self.assertEqual(second.data["outstanding_balance"], "200.00")


class SalePriceOverrideWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Price Override Shop", owner_first_name="Price", owner_last_name="Owner", phone="0755222201", password="TestPass123")
        create_default_chart_of_accounts(business=self.tenant["business"])
        self.cashier = get_user_model().objects.create_user(username="0755222202", phone="0755222202", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        CashierShift.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, opened_by=self.tenant["owner"], shift_date=timezone.localdate())
        category = Category.objects.create(business=self.tenant["business"], name="Prices")
        unit = Unit.objects.create(business=self.tenant["business"], name="Unit", abbreviation="u")
        self.product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Priced Item", sku="PRICE-1", selling_price=Decimal("100.00"))
        self.other_product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Other Item", sku="PRICE-2", selling_price=Decimal("100.00"))
        for product in (self.product, self.other_product):
            record_stock_transaction(business=self.tenant["business"], branch=self.tenant["branch"], warehouse=self.tenant["warehouse"], product=product, transaction_type="opening", quantity=20, created_by=self.tenant["owner"])
        self.client = APIClient(); self.client.force_authenticate(self.cashier)

    def draft(self, number):
        response = self.client.post("/api/v1/pos-sales/create/", {"business": self.tenant["business"].id, "branch": self.tenant["branch"].id, "sale_number": number}, format="json")
        self.assertEqual(response.status_code, 201, response.data); return response.data["id"]

    def request(self, sale_id, quantity="1.00", price="90.00", product=None):
        return self.client.post(f"/api/v1/pos-sales/{sale_id}/price-override/", {"product_id": (product or self.product).id, "quantity": quantity, "requested_price": price, "reason": "Competitive price"}, format="json")

    def approve(self, approval_id):
        self.client.force_authenticate(self.tenant["owner"])
        response = self.client.post(f"/api/v1/pos-sales/price-overrides/{approval_id}/review/", {"decision": "approved"}, format="json")
        self.client.force_authenticate(self.cashier); return response

    def test_normal_price_needs_no_approval(self):
        sale_id = self.draft("PRICE-NORMAL")
        response = self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", {"product_id": self.product.id, "quantity": "1.00"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Sale.objects.get(pk=sale_id).items.first().unit_price, Decimal("100.00"))

    def test_manual_price_without_approval_fails(self):
        sale_id = self.draft("PRICE-NO-AUTH")
        response = self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", {"product_id": self.product.id, "quantity": "1.00", "unit_price": "90.00"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_approved_override_succeeds_and_is_single_use(self):
        sale_id = self.draft("PRICE-APPROVED"); requested = self.request(sale_id)
        self.assertEqual(requested.status_code, 201); self.assertEqual(requested.data["status"], "pending")
        self.assertEqual(self.approve(requested.data["id"]).status_code, 200)
        payload = {"product_id": self.product.id, "quantity": "1.00", "unit_price": "90.00", "price_override_approval_id": requested.data["id"]}
        added = self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", payload, format="json")
        self.assertEqual(added.status_code, 201, added.data)
        self.assertEqual(Sale.objects.get(pk=sale_id).items.first().unit_price, Decimal("90.00"))
        self.assertEqual(SalePriceOverrideApproval.objects.get(pk=requested.data["id"]).status, "used")
        self.assertEqual(self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", payload, format="json").status_code, 400)

    def test_altered_price_quantity_and_product_fail(self):
        cases = [
            ("PRICE-ALTER", {"product_id": self.product.id, "quantity": "1.00", "unit_price": "85.00"}),
            ("PRICE-QTY", {"product_id": self.product.id, "quantity": "5.00", "unit_price": "90.00"}),
            ("PRICE-PRODUCT", {"product_id": self.other_product.id, "quantity": "1.00", "unit_price": "90.00"}),
        ]
        for number, payload in cases:
            sale_id = self.draft(number); requested = self.request(sale_id); self.approve(requested.data["id"])
            payload["price_override_approval_id"] = requested.data["id"]
            self.assertEqual(self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", payload, format="json").status_code, 400)

    def test_changed_base_price_invalidates_approval(self):
        sale_id = self.draft("PRICE-BASE-CHANGED"); requested = self.request(sale_id); self.approve(requested.data["id"])
        self.product.selling_price = Decimal("120.00"); self.product.save(update_fields=["selling_price"])
        response = self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", {"product_id": self.product.id, "quantity": "1.00", "unit_price": "90.00", "price_override_approval_id": requested.data["id"]}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_paid_draft_cannot_request_override(self):
        sale_id = self.draft("PRICE-PAID")
        SalePayment.objects.create(sale_id=sale_id, payment_method="mpesa", amount=Decimal("10.00"), amount_received=Decimal("10.00"), change_amount=0, reference="PRICE-PAID")
        self.assertEqual(self.request(sale_id).status_code, 400)

    def test_variant_price_overrides_product_price_normally(self):
        variant = ProductVariant.objects.create(business=self.tenant["business"], product=self.product, sku="PRICE-V1", signature="price-v1", selling_price=Decimal("125.00"))
        sale_id = self.draft("PRICE-VARIANT")
        response = self.client.post(f"/api/v1/pos-sales/{sale_id}/add-item/", {"product_id": self.product.id, "variant_id": variant.id, "quantity": "1.00"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Sale.objects.get(pk=sale_id).items.first().unit_price, Decimal("125.00"))

    def test_cross_branch_manager_cannot_review_override(self):
        sale_id = self.draft("PRICE-CROSS-BRANCH"); requested = self.request(sale_id)
        branch = Branch.objects.create(business=self.tenant["business"], name="Other Price Branch")
        manager = get_user_model().objects.create_user(username="0755222204", phone="0755222204", password="TestPass123", business=self.tenant["business"], branch=branch, role="manager")
        self.client.force_authenticate(manager)
        response = self.client.post(f"/api/v1/pos-sales/price-overrides/{requested.data['id']}/review/", {"decision": "approved"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_manager_auto_approves_own_branch_override(self):
        manager = get_user_model().objects.create_user(username="0755222203", phone="0755222203", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="manager")
        self.client.force_authenticate(manager)
        sale_id = self.draft("PRICE-MANAGER")
        response = self.request(sale_id)
        self.assertEqual(response.status_code, 201, response.data); self.assertEqual(response.data["status"], "approved")


class OfflinePOSSynchronizationTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Offline Shop", owner_first_name="Offline", owner_last_name="Owner", phone="0755444401", password="TestPass123")
        create_default_chart_of_accounts(business=self.tenant["business"])
        self.cashier = get_user_model().objects.create_user(username="0755444402", phone="0755444402", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        self.shift = CashierShift.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, opened_by=self.tenant["owner"], shift_date=timezone.localdate())
        category = Category.objects.create(business=self.tenant["business"], name="Offline")
        unit = Unit.objects.create(business=self.tenant["business"], name="Each", abbreviation="ea")
        self.product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Offline Item", sku="OFF-ITEM", barcode="OFF-BAR", selling_price=Decimal("100.00"))
        record_stock_transaction(business=self.tenant["business"], branch=self.tenant["branch"], warehouse=self.tenant["warehouse"], product=self.product, transaction_type="opening", quantity=10, created_by=self.tenant["owner"])
        self.client = APIClient(); self.client.force_authenticate(self.cashier)

    def payload(self, offline_id=None, **changes):
        data = {
            "offline_id": str(offline_id or uuid4()), "sale_number": f"OFF-TEST-{uuid4().hex[:10]}",
            "business_id": self.tenant["business"].id, "branch_id": self.tenant["branch"].id, "cashier_id": self.cashier.id, "shift_id": self.shift.id,
            "customer_id": None, "salesperson_id": None,
            "items": [{"product_id": self.product.id, "variant_id": None, "quantity": "2.00", "expected_unit_price": "100.00"}],
            "expected_total": "200.00", "cash_received": "250.00", "created_at": timezone.now().isoformat(),
        }
        data.update(changes); return data

    def test_health_and_full_catalog_are_scoped(self):
        health = self.client.get("/api/v1/pos-sales/health/")
        catalog = self.client.get("/api/v1/pos-sales/offline/catalog/")
        self.assertEqual(health.status_code, 200); self.assertEqual(health.data["business_id"], self.tenant["business"].id)
        self.assertEqual(catalog.status_code, 200); self.assertEqual(catalog.data["products"][0]["barcode"], "OFF-BAR")

    def test_same_offline_id_is_idempotent(self):
        offline_id = uuid4(); payload = self.payload(offline_id)
        first = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(first.status_code, 200, first.data); self.assertTrue(first.data["created"])
        stock_after = Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity
        payment_count = SalePayment.objects.filter(sale_id=first.data["sale"]["id"]).count()
        journal_count = JournalEntry.objects.count()
        second = self.client.post("/api/v1/pos-sales/offline/sync/", {**payload, "sale_number": "OFF-DIFFERENT-RETRY"}, format="json")
        self.assertEqual(second.status_code, 200, second.data); self.assertFalse(second.data["created"])
        self.assertEqual(second.data["sale"]["id"], first.data["sale"]["id"])
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, stock_after)
        self.assertEqual(SalePayment.objects.filter(sale_id=first.data["sale"]["id"]).count(), payment_count)
        self.assertEqual(JournalEntry.objects.count(), journal_count)

    def test_wrong_business_branch_and_cashier_are_rejected(self):
        cases = [{"business_id": 999999}, {"branch_id": 999999}, {"cashier_id": self.tenant["owner"].id}]
        for changes in cases:
            response = self.client.post("/api/v1/pos-sales/offline/sync/", self.payload(**changes), format="json")
            self.assertEqual(response.status_code, 400); self.assertFalse(response.data["requires_review"])
        self.assertEqual(OfflineSaleSyncReview.objects.count(), 0)

    def test_price_change_requires_review_without_creating_sale(self):
        self.product.selling_price = Decimal("110.00"); self.product.save(update_fields=["selling_price"])
        payload = self.payload(); response = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(response.status_code, 409); self.assertEqual(response.data["conflict_type"], "price_changed")
        self.assertFalse(Sale.objects.filter(offline_id=payload["offline_id"]).exists())
        review = OfflineSaleSyncReview.objects.get(offline_id=payload["offline_id"])
        self.assertEqual(review.id, response.data["review_id"]); self.assertEqual(review.status, "pending")
        retry = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(retry.data["review_id"], review.id); self.assertEqual(OfflineSaleSyncReview.objects.count(), 1)

    def test_stock_shortage_requires_review_and_rolls_back(self):
        payload = self.payload(items=[{"product_id": self.product.id, "variant_id": None, "quantity": "20.00", "expected_unit_price": "100.00"}], expected_total="2000.00", cash_received="2000.00")
        response = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(response.status_code, 409); self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, Decimal("10"))
        self.assertEqual(response.data["conflict_type"], "stock_shortage")
        self.assertFalse(Sale.objects.filter(offline_id=payload["offline_id"]).exists())

    def test_closed_shift_requires_review(self):
        CashierShift.objects.filter(cashier=self.cashier).update(status="closed", closed_at=timezone.now())
        payload = self.payload(); response = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(response.status_code, 409); self.assertEqual(response.data["conflict_type"], "shift_closed")
        self.assertFalse(Sale.objects.filter(offline_id=payload["offline_id"]).exists())

    def test_wrong_or_mismatched_shift_is_invalid_without_review(self):
        other = get_user_model().objects.create_user(username="0755444498", phone="0755444498", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        other_shift = CashierShift.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=other, opened_by=self.tenant["owner"], shift_date=timezone.localdate())
        payload = self.payload(shift_id=other_shift.id)
        response = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(response.status_code, 400); self.assertFalse(response.data["requires_review"])
        self.assertFalse(OfflineSaleSyncReview.objects.filter(offline_id=payload["offline_id"]).exists())
        payload = self.payload(created_at=(timezone.now() - timedelta(days=1)).isoformat())
        response = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(response.status_code, 400); self.assertFalse(OfflineSaleSyncReview.objects.filter(offline_id=payload["offline_id"]).exists())

    def test_pending_server_review_blocks_shift_close(self):
        OfflineSaleSyncReview.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, offline_id=uuid4(), sale_number="OFF-BLOCK-001", payload={}, conflict_type="price_changed", conflict_message="Price changed.", status="pending")
        response = self.client.post(f"/api/v1/sales/register/{self.shift.id}/close/", {"counted_cash": "0.00", "closing_note": "Closing"}, format="json")
        self.assertEqual(response.status_code, 400); self.shift.refresh_from_db(); self.assertEqual(self.shift.status, "open")

    def test_finalized_and_unrelated_reviews_do_not_block_shift_close(self):
        for status_value in ("resolved", "rejected"):
            OfflineSaleSyncReview.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, offline_id=uuid4(), sale_number=f"OFF-{status_value}", payload={}, conflict_type="other", conflict_message="Handled", status=status_value)
        other = get_user_model().objects.create_user(username="0755444497", phone="0755444497", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="cashier")
        OfflineSaleSyncReview.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=other, offline_id=uuid4(), sale_number="OFF-OTHER-CASHIER", payload={}, conflict_type="other", conflict_message="Pending", status="pending")
        other_branch = Branch.objects.create(business=self.tenant["business"], name="Shift Safety Other")
        OfflineSaleSyncReview.objects.create(business=self.tenant["business"], branch=other_branch, cashier=self.cashier, offline_id=uuid4(), sale_number="OFF-OTHER-BRANCH", payload={}, conflict_type="other", conflict_message="Pending", status="pending")
        response = self.client.post(f"/api/v1/sales/register/{self.shift.id}/close/", {"counted_cash": "0.00", "closing_note": "Safe close"}, format="json")
        self.assertEqual(response.status_code, 200, response.data); self.shift.refresh_from_db(); self.assertEqual(self.shift.status, "closed")

    def test_missing_entities_and_total_mismatch_are_classified(self):
        cases = [
            ({"items": [{"product_id": 999999, "variant_id": None, "quantity": "1.00", "expected_unit_price": "100.00"}], "expected_total": "100.00"}, "product_missing"),
            ({"items": [{"product_id": self.product.id, "variant_id": 999999, "quantity": "1.00", "expected_unit_price": "100.00"}], "expected_total": "100.00"}, "variant_missing"),
            ({"customer_id": 999999}, "customer_missing"),
            ({"salesperson_id": 999999}, "salesperson_missing"),
            ({"expected_total": "199.00"}, "total_mismatch"),
        ]
        for changes, conflict_type in cases:
            response = self.client.post("/api/v1/pos-sales/offline/sync/", self.payload(**changes), format="json")
            self.assertEqual(response.status_code, 409, response.data)
            self.assertEqual(response.data["conflict_type"], conflict_type)

    def test_closed_business_day_is_classified(self):
        BranchBusinessDay.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], business_date=timezone.localdate(), status="closed")
        response = self.client.post("/api/v1/pos-sales/offline/sync/", self.payload(), format="json")
        self.assertEqual(response.status_code, 409); self.assertEqual(response.data["conflict_type"], "business_day_closed")

    def test_review_list_and_detail_are_role_and_branch_scoped(self):
        payload = self.payload(); self.product.selling_price = Decimal("110.00"); self.product.save(update_fields=["selling_price"])
        conflict = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        review_id = conflict.data["review_id"]
        self.assertEqual(self.client.get("/api/v1/pos-sales/offline/reviews/").status_code, 403)
        manager = get_user_model().objects.create_user(username="0755444403", phone="0755444403", password="TestPass123", business=self.tenant["business"], branch=self.tenant["branch"], role="manager")
        self.client.force_authenticate(manager)
        listing = self.client.get("/api/v1/pos-sales/offline/reviews/")
        self.assertEqual(listing.status_code, 200); self.assertEqual(len(listing.data), 1)
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/offline/reviews/{review_id}/").status_code, 200)
        other_branch = Branch.objects.create(business=self.tenant["business"], name="Offline Other")
        other_review = OfflineSaleSyncReview.objects.create(business=self.tenant["business"], branch=other_branch, cashier=self.cashier, offline_id=uuid4(), sale_number="OFF-OTHER", payload={}, conflict_type="other", conflict_message="Other")
        self.assertEqual(self.client.get(f"/api/v1/pos-sales/offline/reviews/{other_review.id}/").status_code, 404)
        self.client.force_authenticate(self.tenant["owner"])
        self.assertEqual(len(self.client.get("/api/v1/pos-sales/offline/reviews/").data), 2)

    def make_price_review(self):
        payload = self.payload()
        self.product.selling_price = Decimal("110.00"); self.product.save(update_fields=["selling_price"])
        response = self.client.post("/api/v1/pos-sales/offline/sync/", payload, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        return OfflineSaleSyncReview.objects.get(pk=response.data["review_id"]), payload

    def make_manager(self, branch=None, suffix="10"):
        return get_user_model().objects.create_user(username=f"07554444{suffix}", phone=f"07554444{suffix}", password="TestPass123", business=self.tenant["business"], branch=branch or self.tenant["branch"], role="manager")

    def test_cashier_cannot_resolve_and_other_branch_manager_gets_404(self):
        review, _ = self.make_price_review()
        url = f"/api/v1/pos-sales/offline/reviews/{review.id}/resolve/"
        self.assertEqual(self.client.post(url, {"action": "reject"}, format="json").status_code, 403)
        other_branch = Branch.objects.create(business=self.tenant["business"], name="Resolution Other")
        self.client.force_authenticate(self.make_manager(other_branch, "11"))
        self.assertEqual(self.client.post(url, {"action": "reject"}, format="json").status_code, 404)

    def test_manager_rejects_once_and_payload_is_retained(self):
        review, payload = self.make_price_review(); manager = self.make_manager(suffix="12"); self.client.force_authenticate(manager)
        url = f"/api/v1/pos-sales/offline/reviews/{review.id}/resolve/"
        first = self.client.post(url, {"action": "reject", "note": "Manual cash refund required."}, format="json")
        self.assertEqual(first.status_code, 200, first.data); review.refresh_from_db()
        self.assertEqual(review.status, "rejected"); self.assertEqual(review.reviewed_by, manager); self.assertIsNotNone(review.reviewed_at)
        self.assertEqual(review.review_note, "Manual cash refund required."); self.assertEqual(review.payload["offline_id"], payload["offline_id"]); self.assertIsNone(review.server_sale)
        self.assertEqual(self.client.post(url, {"action": "reject"}, format="json").status_code, 409)
        self.assertFalse(Sale.objects.filter(offline_id=review.offline_id).exists())

    def test_owner_can_retry_after_price_is_corrected(self):
        review, _ = self.make_price_review(); self.product.selling_price = Decimal("100.00"); self.product.save(update_fields=["selling_price"])
        self.client.force_authenticate(self.tenant["owner"])
        response = self.client.post(f"/api/v1/pos-sales/offline/reviews/{review.id}/resolve/", {"action": "retry"}, format="json")
        self.assertEqual(response.status_code, 200, response.data); review.refresh_from_db()
        self.assertEqual(review.status, "resolved"); self.assertEqual(review.server_sale.status, "completed")

    def test_retry_new_conflict_stays_pending_and_updates_type(self):
        review, _ = self.make_price_review(); self.product.selling_price = Decimal("100.00"); self.product.save(update_fields=["selling_price"])
        Stock.objects.filter(product=self.product, warehouse=self.tenant["warehouse"]).update(quantity=0)
        self.client.force_authenticate(self.make_manager(suffix="13"))
        response = self.client.post(f"/api/v1/pos-sales/offline/reviews/{review.id}/resolve/", {"action": "retry"}, format="json")
        self.assertEqual(response.status_code, 409, response.data); review.refresh_from_db()
        self.assertEqual(review.status, "pending"); self.assertEqual(review.conflict_type, "stock_shortage")

    def test_honor_offline_price_uses_audited_override_and_is_idempotent(self):
        review, _ = self.make_price_review(); manager = self.make_manager(suffix="14"); self.client.force_authenticate(manager)
        url = f"/api/v1/pos-sales/offline/reviews/{review.id}/resolve/"
        response = self.client.post(url, {"action": "honor_offline_price", "note": "Customer paid cached price."}, format="json")
        self.assertEqual(response.status_code, 200, response.data); review.refresh_from_db(); sale = review.server_sale; item = sale.items.get()
        self.assertEqual(review.status, "resolved"); self.assertEqual(item.unit_price, Decimal("100.00")); self.assertEqual(item.quantity, Decimal("2.00"))
        approval = SalePriceOverrideApproval.objects.get(sale=sale, product=item.product)
        self.assertEqual(approval.original_price, Decimal("110.00")); self.assertEqual(approval.requested_price, Decimal("100.00"))
        self.assertEqual(approval.requested_by, self.cashier); self.assertEqual(approval.approved_by, manager); self.assertEqual(approval.status, "used")
        stock = Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity
        counts = (Sale.objects.filter(offline_id=review.offline_id).count(), SalePayment.objects.filter(sale=sale).count(), JournalEntry.objects.count())
        self.assertEqual(self.client.post(url, {"action": "honor_offline_price"}, format="json").status_code, 409)
        self.assertEqual((Sale.objects.filter(offline_id=review.offline_id).count(), SalePayment.objects.filter(sale=sale).count(), JournalEntry.objects.count()), counts)
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, stock)

    def test_honor_price_rejects_other_conflicts_and_missing_cash_or_stock(self):
        manager = self.make_manager(suffix="15"); self.client.force_authenticate(manager)
        stock_review = OfflineSaleSyncReview.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.cashier, offline_id=uuid4(), sale_number="OFF-STOCK-REVIEW", payload=self.payload(), conflict_type="stock_shortage", conflict_message="No stock")
        response = self.client.post(f"/api/v1/pos-sales/offline/reviews/{stock_review.id}/resolve/", {"action": "honor_offline_price"}, format="json")
        self.assertEqual(response.status_code, 409); stock_review.refresh_from_db(); self.assertEqual(stock_review.status, "pending")
        self.client.force_authenticate(self.cashier); cash_review, _ = self.make_price_review(); cash_review.payload["cash_received"] = "50.00"; cash_review.save(update_fields=["payload"])
        self.client.force_authenticate(manager)
        response = self.client.post(f"/api/v1/pos-sales/offline/reviews/{cash_review.id}/resolve/", {"action": "honor_offline_price"}, format="json")
        self.assertEqual(response.status_code, 409); cash_review.refresh_from_db(); self.assertEqual(cash_review.status, "pending")
        self.assertFalse(Sale.objects.filter(offline_id=cash_review.offline_id, status="completed").exists())
        self.client.force_authenticate(self.cashier); price_stock_review, _ = self.make_price_review()
        Stock.objects.filter(product=self.product, warehouse=self.tenant["warehouse"]).update(quantity=0)
        payments_before = SalePayment.objects.count(); journals_before = JournalEntry.objects.count()
        self.client.force_authenticate(manager)
        response = self.client.post(f"/api/v1/pos-sales/offline/reviews/{price_stock_review.id}/resolve/", {"action": "honor_offline_price"}, format="json")
        self.assertEqual(response.status_code, 409); price_stock_review.refresh_from_db(); self.assertEqual(price_stock_review.status, "pending")
        self.assertFalse(Sale.objects.filter(offline_id=price_stock_review.offline_id, status="completed").exists())
        self.assertEqual(SalePayment.objects.count(), payments_before); self.assertEqual(JournalEntry.objects.count(), journals_before)


class MpesaPOSLifecycleTests(POSAuthorityAndPaymentWorkflowTests):
    def setUp(self):
        super().setUp()
        self.config = MpesaConfiguration(
            business=self.tenant["business"], branch=None, name="Sandbox Till",
            environment="sandbox", account_type="till", shortcode="174379",
            is_active=True, is_default=True,
        )
        self.config.consumer_key = "key"
        self.config.consumer_secret = "secret"
        self.config.passkey = "passkey"
        self.config.save()

    def callback(self, checkout, result_code=0, amount=200, receipt="RCP123"):
        body = {
            "MerchantRequestID": "merchant-1", "CheckoutRequestID": checkout,
            "ResultCode": result_code, "ResultDesc": "Processed",
        }
        if result_code == 0:
            body["CallbackMetadata"] = {"Item": [
                {"Name": "Amount", "Value": amount},
                {"Name": "MpesaReceiptNumber", "Value": receipt},
                {"Name": "PhoneNumber", "Value": 254700000001},
            ]}
        return {"Body": {"stkCallback": body}}

    @patch("sales.services.requests.post")
    @patch("sales.services.requests.get")
    def test_split_stk_verifies_tender_without_completing_or_deducting_stock(self, get, post):
        get.return_value = Mock(status_code=200, json=lambda: {"access_token": "token"})
        post.return_value = Mock(status_code=200, json=lambda: {
            "CheckoutRequestID": "split-checkout-1",
            "MerchantRequestID": "split-merchant-1",
        })
        sale_id = self.create_sale_with_item("MPESA-SPLIT-1")
        initiated = self.client.post(
            "/api/v1/sales/mpesa/stk/initiate-split/",
            {"sale_id": sale_id, "phone_number": "0712345678", "amount": "100.00"},
            format="json",
        )
        self.assertEqual(initiated.status_code, 201, initiated.data)
        self.assertEqual(initiated.data["purpose"], "split_tender")
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "draft")
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            10,
        )
        process_stk_callback(
            config=self.config,
            payload=self.callback("split-checkout-1", amount=100, receipt="SPLITRCP1"),
        )
        stk = MpesaSTKRequest.objects.get(checkout_request_id="split-checkout-1")
        self.assertEqual(stk.status, "success")
        self.assertEqual(stk.payment.reference, "SPLITRCP1")
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "draft")
        self.assertEqual(
            Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity,
            10,
        )

    @patch("sales.services.requests.post")
    @patch("sales.services.requests.get")
    def test_initiation_reserves_stock_and_uses_till_transaction_type(self, get, post):
        get.return_value = Mock(status_code=200, json=lambda: {"access_token": "token"})
        post.return_value = Mock(status_code=200, json=lambda: {
            "CheckoutRequestID": "checkout-1", "MerchantRequestID": "merchant-1"
        })
        sale_id = self.create_sale_with_item("MPESA-1")
        response = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {
            "sale_id": sale_id, "phone_number": "0712345678",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["sale_status"], "payment_pending")
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 8)
        self.assertEqual(post.call_args.kwargs["json"]["TransactionType"], "CustomerBuyGoodsOnline")

    @patch("sales.services.requests.post")
    @patch("sales.services.requests.get")
    def test_success_callback_completes_once_without_double_stock_deduction(self, get, post):
        get.return_value = Mock(status_code=200, json=lambda: {"access_token": "token"})
        post.return_value = Mock(status_code=200, json=lambda: {"CheckoutRequestID": "checkout-2"})
        sale_id = self.create_sale_with_item("MPESA-2")
        initiated = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {"sale_id": sale_id, "phone_number": "0712345678"}, format="json")
        payload = self.callback(initiated.data["checkout_request_id"])
        process_stk_callback(config=self.config, payload=payload)
        process_stk_callback(config=self.config, payload=payload)
        sale = Sale.objects.get(pk=sale_id)
        self.assertEqual(sale.status, "completed")
        self.assertEqual(sale.payments.count(), 1)
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 8)

    @patch("sales.services.requests.post")
    @patch("sales.services.requests.get")
    def test_failed_callback_releases_reservation_idempotently(self, get, post):
        get.return_value = Mock(status_code=200, json=lambda: {"access_token": "token"})
        post.return_value = Mock(status_code=200, json=lambda: {"CheckoutRequestID": "checkout-3"})
        sale_id = self.create_sale_with_item("MPESA-3")
        initiated = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {"sale_id": sale_id, "phone_number": "0712345678"}, format="json")
        payload = self.callback(initiated.data["checkout_request_id"], result_code=1032)
        process_stk_callback(config=self.config, payload=payload)
        process_stk_callback(config=self.config, payload=payload)
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "draft")
        self.assertEqual(Stock.objects.get(product=self.product, warehouse=self.tenant["warehouse"]).quantity, 10)
        self.assertTrue(MpesaSTKRequest.objects.get(checkout_request_id="checkout-3").reservation_released)

    @patch("sales.services.requests.post")
    @patch("sales.services.requests.get")
    def test_amount_mismatch_is_manual_review_and_does_not_complete(self, get, post):
        get.return_value = Mock(status_code=200, json=lambda: {"access_token": "token"})
        post.return_value = Mock(status_code=200, json=lambda: {"CheckoutRequestID": "checkout-4"})
        sale_id = self.create_sale_with_item("MPESA-4")
        initiated = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {"sale_id": sale_id, "phone_number": "0712345678"}, format="json")
        process_stk_callback(config=self.config, payload=self.callback(initiated.data["checkout_request_id"], amount=100))
        self.assertEqual(Sale.objects.get(pk=sale_id).status, "payment_pending")
        self.assertEqual(MpesaSTKRequest.objects.get(checkout_request_id="checkout-4").status, "manual_review")

    def test_initiation_cannot_access_another_tenants_sale(self):
        other = onboard_business(business_name="Other", owner_first_name="Other", owner_last_name="Owner", phone="0755999999", password="TestPass123")
        other_sale = Sale.objects.create(business=other["business"], branch=other["branch"], cashier=other["owner"], sale_number="OTHER-1")
        response = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {"sale_id": other_sale.id, "phone_number": "0712345678"}, format="json")
        self.assertEqual(response.status_code, 404)

    @patch("sales.services.requests.post")
    @patch("sales.services.requests.get")
    def test_duplicate_receipt_cannot_complete_a_second_sale(self, get, post):
        get.return_value = Mock(status_code=200, json=lambda: {"access_token": "token"})
        post.side_effect = [
            Mock(status_code=200, json=lambda: {"CheckoutRequestID": "checkout-5"}),
            Mock(status_code=200, json=lambda: {"CheckoutRequestID": "checkout-6"}),
        ]
        first_id = self.create_sale_with_item("MPESA-5")
        first = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {"sale_id": first_id, "phone_number": "0712345678"}, format="json")
        process_stk_callback(config=self.config, payload=self.callback(first.data["checkout_request_id"], receipt="SAME123"))
        second_id = self.create_sale_with_item("MPESA-6")
        second = self.client.post("/api/v1/sales/mpesa/stk/initiate/", {"sale_id": second_id, "phone_number": "0712345678"}, format="json")
        process_stk_callback(config=self.config, payload=self.callback(second.data["checkout_request_id"], receipt="SAME123"))
        self.assertNotEqual(Sale.objects.get(pk=second_id).status, "completed")
        self.assertEqual(MpesaSTKRequest.objects.get(checkout_request_id="checkout-6").status, "manual_review")

    def test_only_owner_can_activate_verified_production_configuration(self):
        self.config.environment = "production"
        self.config.connection_verified_at = timezone.now()
        self.config.save()
        forbidden = self.client.post(f"/api/v1/sales/mpesa/configurations/{self.config.id}/activate/")
        self.assertEqual(forbidden.status_code, 403)
        self.client.force_authenticate(self.tenant["owner"])
        activated = self.client.post(f"/api/v1/sales/mpesa/configurations/{self.config.id}/activate/")
        self.assertEqual(activated.status_code, 200, activated.data)
        self.assertIsNotNone(activated.data["production_activated_at"])
        self.assertTrue(MpesaConfigurationAuditLog.objects.filter(configuration=self.config, action="production_activated").exists())

    def test_rotation_revokes_activation_and_audit_never_exposes_secret_values(self):
        self.config.connection_verified_at = timezone.now()
        self.config.production_activated_at = timezone.now()
        self.config.save()
        self.client.force_authenticate(self.tenant["owner"])
        response = self.client.patch(f"/api/v1/sales/mpesa/configurations/{self.config.id}/", {
            "consumer_key": "rotated-key", "consumer_secret": "rotated-secret", "passkey": "rotated-passkey",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.config.refresh_from_db()
        self.assertIsNone(self.config.connection_verified_at)
        self.assertIsNone(self.config.production_activated_at)
        self.assertEqual(self.config.consumer_secret, "rotated-secret")
        self.assertNotIn("rotated-secret", self.config._consumer_secret)
        audit = self.client.get(f"/api/v1/sales/mpesa/configurations/{self.config.id}/audit/")
        self.assertEqual(audit.status_code, 200)
        self.assertNotIn("rotated-secret", str(audit.data))

    def test_callback_log_listing_and_replay_are_tenant_scoped(self):
        log = MpesaCallbackLog.objects.create(configuration=self.config, business=self.tenant["business"], branch=self.tenant["branch"], payload={"invalid": True}, processing_error="Initial failure")
        self.client.force_authenticate(self.tenant["owner"])
        listing = self.client.get("/api/v1/sales/mpesa/callback-logs/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual([item["id"] for item in listing.data], [log.id])
        replay = self.client.post(f"/api/v1/sales/mpesa/callback-logs/{log.id}/replay/")
        self.assertEqual(replay.status_code, 200)
        self.assertFalse(replay.data["processed"])
        self.assertTrue(replay.data["processing_error"])
        log.refresh_from_db(); self.assertEqual(log.replayed_by, self.tenant["owner"])
