from celery import shared_task

from .loyalty_services import process_loyalty_expiry


@shared_task(name="customers.tasks.process_loyalty_expiry")
def process_loyalty_expiry_task():
    return process_loyalty_expiry()
