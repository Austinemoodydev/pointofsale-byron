import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone

from .models import ReportDelivery, ReportScheduleRecipient, ReportScheduleRun


def build_report_email_subject(run):
    return f"DukaOS Report - {run.schedule.name if run.schedule else 'Scheduled Report'}"


def build_report_email_body(run,recipient_name=""):
    greeting=f"Hello {recipient_name}," if recipient_name else "Hello,"
    schedule_name=run.schedule.name if run.schedule else "Scheduled Report"
    business_name=run.business.name if run.business else "DukaOS"
    return f"""{greeting}

Your scheduled DukaOS report is ready.

Business: {business_name}
Report: {schedule_name}
Report Type: {run.report_type}
Period: {run.date_from or 'All'} to {run.date_to or 'All'}
Format: {run.export_format.upper()}

The generated report is attached to this email.

Regards,
DukaOS Reporting System"""


def get_report_mime_type(filename):
    mime_type,_=mimetypes.guess_type(filename)
    return mime_type or "application/octet-stream"


def _send_delivery_email(delivery):
    run=delivery.run
    if run.status!="success":raise ValueError("Only successful report runs can be emailed.")
    if not run.file:raise ValueError("Scheduled report has no generated file.")
    email=EmailMessage(subject=delivery.subject,body=build_report_email_body(run,delivery.recipient_name),from_email=settings.DEFAULT_FROM_EMAIL,to=[delivery.recipient_email])
    filename=Path(run.file.name).name
    with run.file.open("rb") as report_file:email.attach(filename,report_file.read(),get_report_mime_type(filename))
    if email.send(fail_silently=False)!=1:raise RuntimeError("Email backend did not confirm successful delivery.")


def deliver_report_to_recipient(*,run,recipient):
    with transaction.atomic():
        recipient=ReportScheduleRecipient.objects.select_for_update().get(pk=recipient.pk)
        existing=ReportDelivery.objects.filter(run=run,recipient_email__iexact=recipient.email,status="sent").first()
        if existing:return existing
        delivery=ReportDelivery.objects.create(schedule=run.schedule,run=run,business=run.business,recipient=recipient,recipient_name=recipient.name,recipient_email=recipient.email,status="sending",subject=build_report_email_subject(run),attempt_count=1)
        try:
            if not recipient.is_active:
                delivery.status="skipped";delivery.error_message="Recipient is inactive."
            else:
                _send_delivery_email(delivery);delivery.status="sent";delivery.sent_at=timezone.now();delivery.error_message=""
        except Exception as exc:
            delivery.status="failed";delivery.error_message=str(exc)[:5000]
        delivery.save(update_fields=["status","sent_at","error_message","updated_at"])
        return delivery


def deliver_report_run(run_id):
    run=ReportScheduleRun.objects.select_related("schedule","business","branch","user").get(pk=run_id)
    if run.status!="success":return {"delivered":False,"reason":"run_not_successful","run_id":run.id}
    if not run.schedule:return {"delivered":False,"reason":"schedule_missing","run_id":run.id}
    if not run.file:return {"delivered":False,"reason":"file_missing","run_id":run.id}
    recipients=run.schedule.recipients.filter(is_active=True).order_by("email")
    if not recipients.exists():return {"delivered":False,"reason":"no_active_recipients","run_id":run.id,"sent":0,"failed":0}
    sent=failed=0;delivery_ids=[]
    for recipient in recipients:
        delivery=deliver_report_to_recipient(run=run,recipient=recipient);delivery_ids.append(delivery.id)
        if delivery.status=="sent":sent+=1
        elif delivery.status=="failed":failed+=1
    return {"delivered":sent>0,"run_id":run.id,"sent":sent,"failed":failed,"total":sent+failed,"delivery_ids":delivery_ids}


def retry_report_delivery(delivery_id):
    with transaction.atomic():
        delivery=ReportDelivery.objects.select_for_update().select_related("run","recipient","schedule").get(pk=delivery_id)
        if delivery.status=="sent":return {"retried":False,"reason":"already_sent","delivery_id":delivery.id}
        if not delivery.recipient:return {"retried":False,"reason":"recipient_deleted","delivery_id":delivery.id}
        delivery.attempt_count+=1;delivery.status="sending";delivery.error_message=""
        delivery.save(update_fields=["attempt_count","status","error_message","updated_at"])
        try:
            _send_delivery_email(delivery);delivery.status="sent";delivery.sent_at=timezone.now();delivery.error_message=""
        except Exception as exc:
            delivery.status="failed";delivery.error_message=str(exc)[:5000]
        delivery.save(update_fields=["status","sent_at","error_message","updated_at"])
        result={"retried":True,"status":delivery.status,"delivery_id":delivery.id}
        if delivery.status=="failed":result["error"]=delivery.error_message
        return result
