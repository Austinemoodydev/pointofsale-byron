from unittest.mock import Mock, patch
from django.test import TestCase
from rest_framework.test import APIClient
from accounts.services import onboard_business
from products.models import Category, Product, Unit
from sales.models import Sale, SaleItem
from .models import EtimsCredential
from .services import EtimsClient, queue_sale_document

class EtimsIntegrationTests(TestCase):
    def setUp(self):
        tenant = onboard_business(business_name="eTIMS Shop", owner_first_name="Tax", owner_last_name="Payer", phone="0791888000", password="TestPass123")
        self.business, self.branch, self.owner = tenant["business"], tenant["branch"], tenant["owner"]
        self.client = APIClient(); self.client.force_authenticate(self.owner)
        category = Category.objects.create(business=self.business, name="Goods"); unit = Unit.objects.create(business=self.business, name="Piece", abbreviation="pc")
        product = Product.objects.create(business=self.business, category=category, unit=unit, name="Taxable item", sku="ET-1", selling_price="116", tax_rate="16")
        self.sale = Sale.objects.create(business=self.business, branch=self.branch, cashier=self.owner, sale_number="INV-ET-1", status="completed", subtotal="100", tax="16", total="116")
        SaleItem.objects.create(sale=self.sale, product=product, quantity="1", unit_price="116", tax="16", line_total="116")

    def test_configuration_is_tenant_scoped_and_secret_is_not_returned(self):
        response = self.client.put("/api/v1/compliance/etims/configuration/", {"kra_pin":"P000000001A","branch_id":"00","device_serial":"DEVICE-1","environment":"sandbox","integration_type":"oscu","enabled":True,"auto_submit":False,"require_customer_pin":False,"cmc_key":"secret-key"}, format="json")
        self.assertEqual(response.status_code, 200); self.assertTrue(response.data["credentials_configured"]); self.assertNotIn("cmc_key", response.data)
        credential = EtimsCredential.objects.get(business=self.business); self.assertNotEqual(credential._cmc_key, "secret-key"); self.assertEqual(credential.cmc_key, "secret-key")

    @patch("compliance.services.requests.post")
    def test_requested_invoice_uses_sandbox_and_is_acknowledged(self, post):
        credential = EtimsCredential(business=self.business, kra_pin="P000000001A", branch_id="00", device_serial="DEVICE-1", environment="sandbox", enabled=True, auto_submit=False); credential.cmc_key="key"; credential.save()
        response = Mock(ok=True, content=b"{}", status_code=200); response.json.return_value={"resultCd":"000","data":{"invcNo":"KRA-100","rcptSign":"SIGNED"}}; post.return_value=response
        document = queue_sale_document(self.sale, requested=True, buyer_pin="P000000002B", buyer_name="Buyer", submitted_by=self.owner)
        EtimsClient(self.business).submit(document); document.refresh_from_db()
        self.assertEqual(document.status, "acknowledged"); self.assertEqual(document.invoice_number, "KRA-100"); self.assertEqual(document.payload_sent["custTin"], "P000000002B")
        self.assertTrue(post.call_args.args[0].startswith("https://etims-api-sbx.kra.go.ke/"))
