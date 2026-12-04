from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import onboard_business
from inventory.models import Stock, StockTransaction
from inventory.services import record_stock_transaction
from products.models import Category, Product, Unit, TaxClassification


class ProductImportWorkflowTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Import Shop", owner_first_name="Owner", owner_last_name="Import", phone="0744000001", password="TestPass123")
        self.other = onboard_business(business_name="Other Import Shop", owner_first_name="Other", owner_last_name="Owner", phone="0744000002", password="TestPass123")
        Category.objects.create(business=self.tenant["business"], name="General")
        Unit.objects.create(business=self.tenant["business"], name="Piece", abbreviation="pc")
        self.client = APIClient()
        self.client.force_authenticate(self.tenant["owner"])

    def test_product_create_generates_unique_sku_and_barcode_when_omitted(self):
        payload = {
            "name": "Auto-coded Soap",
            "category": Category.objects.get(business=self.tenant["business"]).id,
            "unit": Unit.objects.get(business=self.tenant["business"]).id,
            "barcode": None,
            "selling_price": "75.00",
        }

        first = self.client.post("/api/v1/products/", payload, format="json")
        second = self.client.post("/api/v1/products/", payload, format="json")

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        self.assertTrue(first.data["sku"].startswith("DUK-SKU-"))
        self.assertTrue(first.data["barcode"].startswith("DUK-BC-"))
        self.assertNotEqual(first.data["sku"], second.data["sku"])
        self.assertNotEqual(first.data["barcode"], second.data["barcode"])

        labels = self.client.get(
            "/api/v1/products/labels-pdf/",
            {"ids": first.data["id"]},
        )
        self.assertEqual(labels.status_code, 200)
        self.assertEqual(labels["Content-Type"], "application/pdf")
        self.assertTrue(labels.content.startswith(b"%PDF-"))

    def test_product_create_preserves_supplied_sku_and_barcode(self):
        response = self.client.post(
            "/api/v1/products/",
            {
                "name": "Manually coded Soap",
                "sku": "SOAP-MANUAL",
                "barcode": "123456789",
                "category": Category.objects.get(business=self.tenant["business"]).id,
                "unit": Unit.objects.get(business=self.tenant["business"]).id,
                "selling_price": "75.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["sku"], "SOAP-MANUAL")
        self.assertEqual(response.data["barcode"], "123456789")

    def upload(self, content, *, commit=False, mode="error"):
        upload = SimpleUploadedFile("products.csv", content.encode(), content_type="text/csv")
        return self.client.post("/api/v1/products/import/", {"file": upload, "commit": str(commit).lower(), "duplicate_mode": mode}, format="multipart")

    def test_preview_then_commit_creates_product_stock_and_ledger(self):
        csv_data = "name,sku,barcode,category,unit,cost_price,selling_price,tax_rate,reorder_level,opening_stock,warehouse_code\nSoap,SOAP-1,,General,Piece,50,75,16,5,20,MAIN\n"
        preview = self.upload(csv_data)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["errors"], 0)
        self.assertFalse(Product.objects.filter(business=self.tenant["business"], sku="SOAP-1").exists())

        committed = self.upload(csv_data, commit=True)
        self.assertEqual(committed.status_code, 201)
        self.assertEqual(committed.data["imported"], 1)
        product = Product.objects.get(business=self.tenant["business"], sku="SOAP-1")
        self.assertEqual(Stock.objects.get(product=product, warehouse=self.tenant["warehouse"]).quantity, 20)
        self.assertTrue(StockTransaction.objects.filter(product=product, transaction_type="opening", reference="PRODUCT-IMPORT").exists())

    def test_duplicate_and_cross_tenant_warehouse_codes_are_safe(self):
        Product.objects.create(business=self.tenant["business"], category=Category.objects.get(business=self.tenant["business"]), unit=Unit.objects.get(business=self.tenant["business"]), name="Existing", sku="DUP-1", selling_price=10)
        duplicate = self.upload("name,sku,category,unit,selling_price\nChanged,DUP-1,General,Piece,20\n")
        self.assertEqual(duplicate.data["errors"], 1)
        self.other["warehouse"].code = "FOREIGN"
        self.other["warehouse"].save(update_fields=["code"])
        foreign = self.upload("name,sku,category,unit,selling_price,opening_stock,warehouse_code\nBad,BAD-1,General,Piece,20,1,FOREIGN\n")
        self.assertEqual(foreign.data["errors"], 1)

    def test_commercial_product_operations_are_tenant_scoped(self):
        product = Product.objects.create(
            business=self.tenant["business"], category=Category.objects.get(business=self.tenant["business"]),
            unit=Unit.objects.get(business=self.tenant["business"]), name="Mapped", sku="MAP-1", selling_price=100,
        )
        tax = self.client.post("/api/v1/products/tax-classes/", {"name": "Standard", "code": "STD", "rate": "16.00", "is_active": True}, format="json")
        self.assertEqual(tax.status_code, 201)
        tier = self.client.post("/api/v1/products/price-tiers/", {"product": product.id, "name": "Carton", "minimum_quantity": "12", "unit_price": "85", "is_active": True}, format="json")
        self.assertEqual(tier.status_code, 201)
        foreign_product = Product.objects.create(
            business=self.other["business"], category=Category.objects.create(business=self.other["business"], name="Other"),
            unit=Unit.objects.create(business=self.other["business"], name="Other Unit", abbreviation="ou"), name="Foreign", sku="FOREIGN-1", selling_price=5,
        )
        rejected = self.client.post("/api/v1/products/price-tiers/", {"product": foreign_product.id, "name": "Bad", "minimum_quantity": "1", "unit_price": "1"}, format="json")
        self.assertEqual(rejected.status_code, 400)
        exported = self.client.get("/api/v1/products/export/")
        self.assertContains(exported, "MAP-1")
        self.assertNotContains(exported, "FOREIGN-1")

    def test_batch_expiry_tracking(self):
        product = Product.objects.create(
            business=self.tenant["business"], category=Category.objects.get(business=self.tenant["business"]),
            unit=Unit.objects.get(business=self.tenant["business"]), name="Perishable", sku="PER-1", selling_price=20,
        )
        record_stock_transaction(
            business=self.tenant["business"], branch=self.tenant["branch"],
            warehouse=self.tenant["warehouse"], product=product,
            transaction_type="purchase", quantity=5, created_by=self.tenant["owner"],
        )
        response = self.client.post("/api/v1/inventory/batches/", {
            "warehouse": self.tenant["warehouse"].id, "product": product.id, "batch_number": "LOT-001",
            "quantity": "5", "expires_at": "2020-01-01",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["expiry_status"], "expired")
