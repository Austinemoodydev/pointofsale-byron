import logging

from celery import shared_task
from django.utils import timezone

from .delivery_services import deliver_report_run, retry_report_delivery
from .audit import log_report_audit
from .models import ReportDelivery, ReportSchedule, ReportScheduleRun
from .schedule_services import calculate_next_run, execute_report_schedule

logger = logging.getLogger(__name__)


@shared_task(bind=True,max_retries=3,default_retry_delay=60)
def execute_scheduled_report_task(self,schedule_id):
    try:
        result=execute_report_schedule(schedule_id,force=False)
        schedule=ReportSchedule.objects.select_related("business","branch","user").filter(pk=schedule_id).first()
        if schedule:log_report_audit(action="scheduled_run",report_type=schedule.report_type,user=schedule.user,business=schedule.business,branch=schedule.branch,obj=schedule,metadata={"executed":result.get("executed"),"status":result.get("status"),"run_id":result.get("run_id"),"automatic":True})
        logger.info("Scheduled report %s result: %s",schedule_id,result)
        if not result.get("executed") or result.get("status")!="success":return result
        run_id=result.get("run_id")
        if not run_id:
            logger.warning("Report schedule %s completed without a run id.",schedule_id)
            return result
        deliver_scheduled_report_task.delay(run_id)
        return {**result,"delivery_queued":True}
    except ReportSchedule.DoesNotExist:
        logger.warning("Report schedule %s no longer exists.",schedule_id)
        return {"executed":False,"reason":"schedule_not_found"}
    except Exception as exc:
        logger.exception("Scheduled report %s failed.",schedule_id)
        raise self.retry(exc=exc)


@shared_task
def check_due_report_schedules():
    now=timezone.now();initialized=0
    missing=ReportSchedule.objects.filter(is_active=True,next_run_at__isnull=True).select_related("business","branch","preset","user")
    for schedule in missing:
        try:
            schedule.next_run_at=calculate_next_run(schedule,from_datetime=now)
            schedule.save(update_fields=["next_run_at","updated_at"]);initialized+=1
        except Exception:
            logger.exception("Could not initialize next run for schedule %s.",schedule.id)
    due_ids=list(ReportSchedule.objects.filter(is_active=True,next_run_at__isnull=False,next_run_at__lte=now).values_list("id",flat=True))
    queued=0
    for schedule_id in due_ids:
        execute_scheduled_report_task.delay(schedule_id);queued+=1
    logger.info("Report scheduler initialized=%s queued=%s",initialized,queued)
    return {"initialized":initialized,"queued":queued,"checked_at":now.isoformat()}


@shared_task(bind=True,max_retries=3,default_retry_delay=60)
def deliver_scheduled_report_task(self,run_id):
    try:run=ReportScheduleRun.objects.select_related("schedule","business","branch","user").get(pk=run_id)
    except ReportScheduleRun.DoesNotExist:
        logger.warning("Report run %s does not exist.",run_id)
        return {"delivered":False,"reason":"run_not_found","run_id":run_id}
    if run.status!="success":return {"delivered":False,"reason":"run_not_successful","run_id":run.id}
    if not run.file:return {"delivered":False,"reason":"file_missing","run_id":run.id}
    try:
        result=deliver_report_run(run.id);logger.info("Automatic report delivery for run %s: %s",run.id,result)
        log_report_audit(action="automatic_delivery",report_type=run.report_type,user=run.user,business=run.business,branch=run.branch,obj=run,metadata={"sent":result.get("sent",0),"failed":result.get("failed",0),"total":result.get("total",0),"reason":result.get("reason"),"automatic":True})
        failed_ids=ReportDelivery.objects.filter(id__in=result.get("delivery_ids",[]),status="failed").values_list("id",flat=True)
        for delivery_id in failed_ids:retry_failed_report_delivery_task.delay(delivery_id)
        return result
    except Exception as exc:
        logger.exception("Automatic delivery task failed for report run %s.",run.id)
        raise self.retry(exc=exc)


@shared_task(bind=True,max_retries=3,default_retry_delay=120)
def retry_failed_report_delivery_task(self,delivery_id):
    try:delivery=ReportDelivery.objects.select_related("run","schedule","recipient").get(pk=delivery_id)
    except ReportDelivery.DoesNotExist:return {"retried":False,"reason":"delivery_not_found"}
    if delivery.status=="sent":return {"retried":False,"reason":"already_sent","delivery_id":delivery.id}
    result=retry_report_delivery(delivery.id)
    if result.get("status")=="sent":
        logger.info("Delivery %s successfully retried.",delivery.id);return result
    error=result.get("error") or "Email delivery failed."
    logger.warning("Delivery %s failed. Celery retry %s/%s.",delivery.id,self.request.retries+1,self.max_retries)
    raise self.retry(exc=RuntimeError(error))
