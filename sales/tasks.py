from celery import shared_task
from django.utils import timezone
from .models import MpesaSTKRequest
from .services import release_mpesa_reservation

@shared_task
def expire_pending_mpesa_requests():
    expired = MpesaSTKRequest.objects.filter(status="pending", expires_at__lte=timezone.now()).select_related("sale")
    count = 0
    for request in expired.iterator():
        request.status = "timed_out"
        request.response_description = "M-PESA request timed out."
        request.save(update_fields=["status", "response_description", "updated_at"])
        release_mpesa_reservation(request)
        count += 1
    return count
