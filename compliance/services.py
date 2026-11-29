from decimal import Decimal
import requests
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import EtimsCredential, EtimsInvoice

SANDBOX_URL = "https://etims-api-sbx.kra.go.ke"
PRODUCTION_URL = "https://etims-api.kra.go.ke"

class EtimsClient:
    def __init__(self, business):
        self.credential = EtimsCredential.objects.get(business=business, enabled=True)
        self.base_url = SANDBOX_URL if self.credential.environment == "sandbox" else PRODUCTION_URL

    @property
    def headers(self): return {"Content-Type": "application/json", "Accept": "application/json", "X-CMC-Key": self.credential.cmc_key}

    def test_connection(self):
        payload = {"tin": self.credential.kra_pin, "bhfId": self.credential.branch_id, "dvcSrlNo": self.credential.device_serial}
        response = requests.post(f"{self.base_url}/selectInitOsdcInfo", json=payload, headers=self.headers, timeout=20); response.raise_for_status(); return response.json()

    def build_payload(self, sale, *, document_type="sale", sale_return=None, buyer_pin="", buyer_name=""):
        original = sale.etims_documents.filter(document_type="sale", status="acknowledged").first()
        source = sale_return.items.select_related("sale_item__product", "sale_item__variant", "sale_item__product__tax_classification") if sale_return else sale.items.select_related("product", "variant", "product__tax_classification")
        rows = []
        for index, row in enumerate(source, 1):
            item = row.sale_item if sale_return else row; quantity = row.quantity if sale_return else item.quantity; amount = row.refund_amount if sale_return else item.line_total
            classification = getattr(item.product, "tax_classification", None); tax_code = getattr(classification, "code", None) or ("B" if Decimal(str(item.tax)) > 0 else "A")
            rows.append({"itemSeq": index, "itemCd": item.variant.sku if item.variant_id else item.product.sku, "itemNm": item.product.name, "qty": str(quantity), "prc": str(item.unit_price), "totAmt": str(amount), "taxTyCd": tax_code})
        customer_name = buyer_name or (sale.customer.name if sale.customer_id else "Walk-in Customer")
        total = sum((row.refund_amount for row in sale_return.items.all()), Decimal("0")) if sale_return else sale.total
        return {"tin": self.credential.kra_pin, "bhfId": self.credential.branch_id, "invcNo": sale.sale_number, "salesTyCd": "N", "rcptTyCd": "R" if document_type == "credit_note" else "S", "pmtTyCd": "01", "custTin": buyer_pin or None, "custNm": customer_name, "orgInvcNo": original.invoice_number if original else None, "totAmt": str(total), "taxAmt": str(sale.tax), "itemList": rows}

    def submit(self, document):
        document.status = "processing"; document.attempts += 1; document.last_attempt_at = timezone.now(); document.error_message = ""; document.save(update_fields=["status", "attempts", "last_attempt_at", "error_message"])
        payload = document.payload_sent or self.build_payload(document.sale, document_type=document.document_type, sale_return=document.sale_return); document.payload_sent = payload
        try:
            response = requests.post(f"{self.base_url}/trnsSalesSave", json=payload, headers=self.headers, timeout=30); data = response.json() if response.content else {}; document.response_received = data
            if response.ok and str(data.get("resultCd", "000")) in {"000", "0"}:
                result = data.get("data") or data; document.status = "acknowledged"; document.invoice_number = str(result.get("invcNo") or result.get("rcptNo") or document.sale.sale_number); document.qr_code_url = result.get("qrCodeUrl", ""); document.kra_receipt_signature = result.get("rcptSign", "")
            else: document.status = "failed"; document.error_message = data.get("resultMsg") or response.text[:2000]
        except (requests.RequestException, ValueError) as exc: document.status = "failed"; document.error_message = str(exc)
        document.save(); return document

def queue_sale_document(sale, *, requested=False, buyer_pin="", buyer_name="", submitted_by=None):
    credential = EtimsCredential.objects.filter(business=sale.business, enabled=True).first()
    if not credential or not (credential.auto_submit or requested): return None
    if credential.require_customer_pin and not buyer_pin: raise ValidationError("Customer KRA PIN is required for eTIMS invoices.")
    document, _ = EtimsInvoice.objects.get_or_create(business=sale.business, sale=sale, sale_return=None, document_type="sale", defaults={"submitted_by": submitted_by})
    document.payload_sent = EtimsClient(sale.business).build_payload(sale, buyer_pin=buyer_pin, buyer_name=buyer_name); document.save(update_fields=["payload_sent"]); return document

def queue_credit_note(sale_return, *, submitted_by=None):
    if not EtimsInvoice.objects.filter(sale=sale_return.sale, document_type="sale", status="acknowledged").exists(): return None
    document, _ = EtimsInvoice.objects.get_or_create(business=sale_return.business, sale=sale_return.sale, sale_return=sale_return, document_type="credit_note", defaults={"submitted_by": submitted_by})
    document.payload_sent = EtimsClient(sale_return.business).build_payload(sale_return.sale, document_type="credit_note", sale_return=sale_return); document.save(update_fields=["payload_sent"]); return document
