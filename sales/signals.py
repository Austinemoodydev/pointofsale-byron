from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import Sale

@receiver(pre_save, sender=Sale)
def _cache_previous_status(sender, instance, **kwargs):
    if instance.pk:
        try:
            instance._previous_status = Sale.objects.only('status').get(pk=instance.pk).status
        except Sale.DoesNotExist:
            instance._previous_status = None
    else:
        instance._previous_status = None

@receiver(post_save, sender=Sale)
def _trigger_etims_on_completion(sender, instance, created, **kwargs):
    previous_status = getattr(instance, '_previous_status', None)
    if instance.status == 'completed' and previous_status != 'completed':
        from compliance.tasks import send_etims_invoice_task
        send_etims_invoice_task.delay(instance.id)
