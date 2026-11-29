from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import onboard_business
from accounting.models import Account, JournalEntry
from accounting.services import create_default_chart_of_accounts, get_trial_balance
from inventory.models import Stock
from products.models import Category, Product, Unit
from suppliers.models import Supplier


class PurchaseReceiveTests(TestCase):
	def setUp(self):
		tenant = onboard_business(
			business_name="Supplier Purchase Test",
			owner_first_name="Owner",
			owner_last_name="Test",
			phone="0791000001",
			password="TestPass123",
		)
		self.business = tenant["business"]
		self.branch = tenant["branch"]
		self.owner = tenant["owner"]
		create_default_chart_of_accounts(business=self.business)
		category = Category.objects.create(business=self.business, name="General")
		unit = Unit.objects.create(business=self.business, name="Piece", abbreviation="pc")
		self.product = Product.objects.create(
			business=self.business,
			category=category,
			unit=unit,
			name="Test Product",
			sku="TEST-PRODUCT",
			selling_price=Decimal("750.00"),
			tax_rate=Decimal("16.00"),
		)
		self.supplier = Supplier.objects.create(
			business=self.business,
			name="Test Supplier",
		)
		self.client = APIClient()
		self.client.force_authenticate(self.owner)

	def test_create_then_receive_increases_stock_once(self):
		response = self.client.post(
			"/api/v1/suppliers/purchases/",
			{
				"supplier_id": self.supplier.id,
				"notes": "Test stock delivery",
				"items": [{
					"product_id": self.product.id,
					"quantity": "10",
					"cost_price": "500.00",
					"tax_rate": "16.00",
				}],
			},
			format="json",
		)
		self.assertEqual(response.status_code, 201)
		self.assertEqual(response.data["status"], "draft")
		self.assertEqual(response.data["subtotal"], "5000.00")
		self.assertEqual(response.data["tax_amount"], "800.00")
		self.assertEqual(response.data["total_amount"], "5800.00")

		purchase_id = response.data["id"]
		received = self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/receive/", format="json")
		self.assertEqual(received.status_code, 200)
		self.assertEqual(received.data["status"], "received")
		purchase_journal = JournalEntry.objects.get(source_type="purchase", source_reference=received.data["purchase_number"])
		self.assertEqual(purchase_journal.status, "posted")
		self.assertEqual(purchase_journal.total_debit, Decimal("5800.00"))
		self.assertEqual(purchase_journal.total_credit, Decimal("5800.00"))
		self.assertTrue(purchase_journal.lines.filter(account__code="1200", debit=Decimal("5000.00")).exists())
		self.assertTrue(purchase_journal.lines.filter(account__code="1210", debit=Decimal("800.00")).exists())
		self.assertTrue(purchase_journal.lines.filter(account__code="2000", credit=Decimal("5800.00")).exists())
		self.assertEqual(
			Stock.objects.get(branch=self.branch, product=self.product).quantity,
			Decimal("10.00"),
		)

		repeated = self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/receive/", format="json")
		self.assertEqual(repeated.status_code, 400)
		self.assertEqual(repeated.data["detail"], "Only draft purchases can be received.")

	def test_supplier_payment_updates_purchase_and_statement(self):
		created = self.client.post(
			"/api/v1/suppliers/purchases/",
			{
				"supplier_id": self.supplier.id,
				"items": [{
					"product_id": self.product.id,
					"quantity": "10",
					"cost_price": "500.00",
					"tax_rate": "16.00",
				}],
			},
			format="json",
		)
		self.assertEqual(created.status_code, 201)
		purchase_id = created.data["id"]
		self.assertEqual(self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/receive/", format="json").status_code, 200)

		statement = self.client.get(f"/api/v1/suppliers/{self.supplier.id}/statement/")
		self.assertEqual(statement.data["summary"]["balance"], "5800.00")

		first_payment = self.client.post(
			f"/api/v1/suppliers/{self.supplier.id}/payments/",
			{"purchase_id": purchase_id, "amount": "2000.00", "payment_method": "cash", "reference": "CASH-001"},
			format="json",
		)
		self.assertEqual(first_payment.status_code, 201)
		cash_journal = JournalEntry.objects.get(source_type="payment", source_reference=f"SUPPAY-{first_payment.data['id']}")
		self.assertEqual(cash_journal.status, "posted")
		self.assertTrue(cash_journal.lines.filter(account__code="2000", debit=Decimal("2000.00")).exists())
		self.assertTrue(cash_journal.lines.filter(account__code="1000", credit=Decimal("2000.00")).exists())
		self.assertEqual(self.client.get(f"/api/v1/suppliers/purchases/{purchase_id}/").data["payment_status"], "partial")

		second_payment = self.client.post(
			f"/api/v1/suppliers/{self.supplier.id}/payments/",
			{"purchase_id": purchase_id, "amount": "3800.00", "payment_method": "mpesa", "reference": "QXX1234567"},
			format="json",
		)
		self.assertEqual(second_payment.status_code, 201)
		mpesa_journal = JournalEntry.objects.get(source_type="payment", source_reference=f"SUPPAY-{second_payment.data['id']}")
		self.assertTrue(mpesa_journal.lines.filter(account__code="1020", credit=Decimal("3800.00")).exists())
		self.assertEqual(self.client.get(f"/api/v1/suppliers/purchases/{purchase_id}/").data["payment_status"], "paid")

		statement = self.client.get(f"/api/v1/suppliers/{self.supplier.id}/statement/")
		self.assertEqual(statement.data["summary"], {"total_purchases": "5800.00", "total_payments": "5800.00", "balance": "0.00"})
		payable = Account.objects.get(business=self.business, code="2000")
		payable_ledger = self.client.get(f"/api/v1/accounting/reports/general-ledger/{payable.id}/")
		self.assertEqual(payable_ledger.status_code, 200)
		self.assertEqual(payable_ledger.data["closing_balance"], statement.data["summary"]["balance"])
		overpayment = self.client.post(f"/api/v1/suppliers/{self.supplier.id}/payments/", {"amount": "100.00", "payment_method": "cash"}, format="json")
		self.assertEqual(overpayment.status_code, 400)
		self.assertEqual(overpayment.data["detail"], "This supplier has no outstanding balance.")

	def test_purchase_return_removes_stock_and_posts_supplier_refund(self):
		purchase = self.client.post("/api/v1/suppliers/purchases/", {
			"supplier_id": self.supplier.id,
			"items": [{"product_id": self.product.id, "quantity": "10", "cost_price": "500.00", "tax_rate": "16.00"}],
		}, format="json")
		self.assertEqual(purchase.status_code, 201)
		purchase_id = purchase.data["id"]
		self.assertEqual(self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/receive/", format="json").status_code, 200)
		purchase_item_id = purchase.data["items"][0]["id"]
		created = self.client.post("/api/v1/suppliers/purchase-returns/", {
			"purchase": purchase_id,
			"reason": "Damaged goods",
			"items": [{"purchase_item_id": purchase_item_id, "quantity": "2"}],
		}, format="json")
		self.assertEqual(created.status_code, 201)
		self.assertEqual(created.data["status"], "draft")
		self.assertEqual(created.data["subtotal"], "1000.00")
		self.assertEqual(created.data["tax_amount"], "160.00")
		self.assertEqual(created.data["total_amount"], "1160.00")
		return_id = created.data["id"]
		completed = self.client.post(f"/api/v1/suppliers/purchase-returns/{return_id}/complete/", format="json")
		self.assertEqual(completed.status_code, 200)
		self.assertEqual(completed.data["status"], "completed")
		self.assertEqual(Stock.objects.get(branch=self.branch, product=self.product).quantity, Decimal("8.00"))
		journal = JournalEntry.objects.get(source_type="return", source_reference=completed.data["return_number"])
		self.assertTrue(journal.lines.filter(account__code="2000", debit=Decimal("1160.00")).exists())
		self.assertTrue(journal.lines.filter(account__code="1200", credit=Decimal("1000.00")).exists())
		self.assertTrue(journal.lines.filter(account__code="1210", credit=Decimal("160.00")).exists())
		self.assertEqual(self.client.get(f"/api/v1/suppliers/{self.supplier.id}/statement/").data["summary"]["balance"], "4640.00")

		excess = self.client.post("/api/v1/suppliers/purchase-returns/", {"purchase": purchase_id, "items": [{"purchase_item_id": purchase_item_id, "quantity": "9"}]}, format="json")
		self.assertEqual(excess.status_code, 400)
		self.assertIn("Only 8.000 remains returnable", excess.data["detail"])
		refund = self.client.post(f"/api/v1/suppliers/purchase-returns/{return_id}/refunds/", {"amount": "1160.00", "payment_method": "mpesa", "reference": "QWE123456"}, format="json")
		self.assertEqual(refund.status_code, 201)
		refund_journal = JournalEntry.objects.get(source_type="payment", source_reference=f"SUPREF-{refund.data['id']}")
		self.assertTrue(refund_journal.lines.filter(account__code="1020", debit=Decimal("1160.00")).exists())
		self.assertTrue(refund_journal.lines.filter(account__code="2000", credit=Decimal("1160.00")).exists())
		self.assertEqual(get_trial_balance(business=self.business)["totals"]["period_debit"], get_trial_balance(business=self.business)["totals"]["period_credit"])

	def test_approved_order_supports_multiple_grns_and_invoice(self):
		created = self.client.post("/api/v1/suppliers/purchases/", {
			"supplier_id": self.supplier.id,
			"items": [{"product_id": self.product.id, "quantity": "10", "cost_price": "500.00", "tax_rate": "16.00"}],
		}, format="json")
		purchase_id = created.data["id"]
		item_id = created.data["items"][0]["id"]
		approved = self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/approve/", format="json")
		self.assertEqual(approved.status_code, 200)
		first = self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/grns/", {"quantities": {str(item_id): "4"}, "delivery_note_number": "DN-1"}, format="json")
		self.assertEqual(first.status_code, 201)
		self.assertEqual(self.client.get(f"/api/v1/suppliers/purchases/{purchase_id}/").data["status"], "partially_received")
		second = self.client.post(f"/api/v1/suppliers/purchases/{purchase_id}/grns/", {"quantities": {str(item_id): "6"}, "delivery_note_number": "DN-2"}, format="json")
		self.assertEqual(second.status_code, 201)
		self.assertEqual(Stock.objects.get(branch=self.branch, product=self.product).quantity, Decimal("10.00"))
		self.assertEqual(len(self.client.get(f"/api/v1/suppliers/purchases/{purchase_id}/grns/").data), 2)
		invoice = self.client.post("/api/v1/suppliers/supplier-invoices/", {
			"purchase": purchase_id, "invoice_number": "INV-100", "invoice_date": "2026-09-18",
			"subtotal": "5000.00", "tax_amount": "800.00", "total_amount": "5800.00",
		}, format="json")
		self.assertEqual(invoice.status_code, 201)
		approved_invoice = self.client.post(f"/api/v1/suppliers/supplier-invoices/{invoice.data['id']}/approve/", format="json")
		self.assertEqual(approved_invoice.status_code, 200)
		self.assertEqual(approved_invoice.data["status"], "approved")
