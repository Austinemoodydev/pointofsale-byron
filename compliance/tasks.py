from celery import shared_task
from .models import EtimsInvoice
from .services import EtimsClient

@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 5})
def send_etims_invoice_task(self, document_id):
    document = EtimsInvoice.objects.select_related("business", "sale", "sale_return").get(pk=document_id)
    return EtimsClient(document.business).submit(document).status
