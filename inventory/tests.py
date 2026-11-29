from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import onboard_business
from inventory.models import Stock, StockTransaction, Warehouse
from businesses.models import Branch
from products.models import Category, Product, Unit


class WarehouseInventoryWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Warehouse Shop", owner_first_name="Owner", owner_last_name="One", phone="0722000001", password="TestPass123")
        self.other = onboard_business(business_name="Other Shop", owner_first_name="Owner", owner_last_name="Two", phone="0722000002", password="TestPass123")
        category = Category.objects.create(business=self.tenant["business"], name="General")
        unit = Unit.objects.create(business=self.tenant["business"], name="Piece", abbreviation="pc")
        self.product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Test Product", sku="TEST-1", cost_price=10, selling_price=20)
        self.client = APIClient()
        self.client.force_authenticate(self.tenant["owner"])

    def test_onboarding_creates_default_warehouse(self):
        warehouse = Warehouse.objects.get(business=self.tenant["business"])
        self.assertEqual(warehouse.branch, self.tenant["branch"])
        self.assertTrue(warehouse.is_default)

    def test_adjustment_updates_warehouse_balance_and_ledger(self):
        response = self.client.post("/api/v1/inventory/adjustments/", {"warehouse": self.tenant["warehouse"].id, "product": self.product.id, "quantity": "12.00", "notes": "Opening count"}, format="json")
        self.assertEqual(response.status_code, 201)
        stock = Stock.objects.get(warehouse=self.tenant["warehouse"], product=self.product)
        self.assertEqual(str(stock.quantity), "12.00")
        self.assertTrue(StockTransaction.objects.filter(warehouse=self.tenant["warehouse"], product=self.product, transaction_type="adjustment").exists())

    def test_cross_tenant_warehouse_is_rejected(self):
        response = self.client.post("/api/v1/inventory/adjustments/", {"warehouse": self.other["warehouse"].id, "product": self.product.id, "quantity": "1"}, format="json")
        self.assertEqual(response.status_code, 400)

    def _destination(self):
        branch = Branch.objects.create(business=self.tenant["business"], name="Second Branch")
        return Warehouse.objects.create(business=self.tenant["business"], branch=branch, name="Second Store", code="SECOND")

    def test_transfer_state_machine_moves_stock_on_dispatch_and_receipt(self):
        destination = self._destination()
        self.client.post("/api/v1/inventory/adjustments/", {"warehouse": self.tenant["warehouse"].id, "product": self.product.id, "quantity": "10"}, format="json")
        created = self.client.post("/api/v1/inventory/transfers/", {"source": self.tenant["warehouse"].id, "destination": destination.id, "items": [{"product": self.product.id, "quantity_requested": "4"}]}, format="json")
        self.assertEqual(created.status_code, 201)
        transfer_id = created.data["id"]
        self.assertEqual(self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/approve/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch/").status_code, 200)
        self.assertEqual(Stock.objects.get(warehouse=self.tenant["warehouse"], product=self.product).quantity, 6)
        received = self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/receive/", {}, format="json")
        self.assertEqual(received.status_code, 200)
        self.assertEqual(received.data["status"], "received")
        self.assertEqual(Stock.objects.get(warehouse=destination, product=self.product).quantity, 4)

    def test_stock_count_variance_requires_approval_before_adjustment(self):
        self.client.post("/api/v1/inventory/adjustments/", {"warehouse": self.tenant["warehouse"].id, "product": self.product.id, "quantity": "10"}, format="json")
        created = self.client.post("/api/v1/inventory/counts/", {"warehouse": self.tenant["warehouse"].id, "items": [{"product": self.product.id, "counted_quantity": "8"}]}, format="json")
        count_id = created.data["id"]
        self.assertEqual(Stock.objects.get(warehouse=self.tenant["warehouse"], product=self.product).quantity, 10)
        self.client.post(f"/api/v1/inventory/counts/{count_id}/submit/")
        approved = self.client.post(f"/api/v1/inventory/counts/{count_id}/approve/")
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(Stock.objects.get(warehouse=self.tenant["warehouse"], product=self.product).quantity, 8)

    def test_inventory_insights_are_tenant_scoped(self):
        self.client.post("/api/v1/inventory/adjustments/", {"warehouse": self.tenant["warehouse"].id, "product": self.product.id, "quantity": "3"}, format="json")
        result = self.client.get("/api/v1/inventory/insights/")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(float(result.data["valuation"]), 30.0)
