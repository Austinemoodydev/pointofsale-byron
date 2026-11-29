from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from .models import ReportSchedule, ReportScheduleRun
from .presets import resolve_preset_dates
from .scheduled_exports import build_scheduled_export
from .services import (
    get_customer_credit_report,
    get_executive_business_report,
    get_inventory_overview_report,
    get_product_sales_performance_report,
    get_profitability_report,
    get_purchase_supplier_report,
    get_returns_refunds_report,
    get_sales_overview_report,
    get_staff_sales_performance_report,
)

REPORT_TITLES={
    "executive":"Executive Business Performance Report",
    "sales":"Sales Overview Report",
    "products":"Product Performance Report",
    "staff":"Staff Performance Report",
    "returns":"Returns and Refunds Report",
    "inventory":"Inventory Overview Report",
    "purchases":"Purchase and Supplier Report",
    "customers":"Customer Credit Report",
    "profitability":"Profitability and Margin Report",
}


def calculate_next_run(schedule, *, from_datetime=None):
    now=from_datetime or timezone.now();tz=ZoneInfo(settings.CELERY_TIMEZONE)
    if timezone.is_naive(now):now=timezone.make_aware(now,tz)
    local_now=timezone.localtime(now,tz);today=local_now.date()
    if schedule.frequency=="daily":
        candidate=timezone.make_aware(datetime.combine(today,schedule.run_time),tz)
        return candidate+timedelta(days=1) if candidate<=local_now else candidate
    if schedule.frequency=="weekly":
        if schedule.weekday is None:raise ValueError("Weekly schedule has no weekday.")
        candidate_date=today+timedelta(days=(schedule.weekday-today.weekday())%7)
        candidate=timezone.make_aware(datetime.combine(candidate_date,schedule.run_time),tz)
        return timezone.make_aware(datetime.combine(candidate_date+timedelta(days=7),schedule.run_time),tz) if candidate<=local_now else candidate
    if schedule.frequency=="monthly":
        if schedule.day_of_month is None:raise ValueError("Monthly schedule has no day of month.")
        candidate=timezone.make_aware(datetime.combine(today.replace(day=schedule.day_of_month),schedule.run_time),tz)
        if candidate>local_now:return candidate
        next_month=today.replace(year=today.year+1,month=1,day=schedule.day_of_month) if today.month==12 else today.replace(month=today.month+1,day=schedule.day_of_month)
        return timezone.make_aware(datetime.combine(next_month,schedule.run_time),tz)
    raise ValueError("Unsupported schedule frequency.")


def initialize_schedule_next_run(schedule):
    schedule.next_run_at=calculate_next_run(schedule) if schedule.is_active else None
    schedule.save(update_fields=["next_run_at","updated_at"])
    return schedule.next_run_at


def get_due_report_schedules(*,at=None):
    return ReportSchedule.objects.filter(is_active=True,next_run_at__lte=at or timezone.now()).order_by("next_run_at","pk")


def resolve_schedule_dates(schedule):
    return resolve_preset_dates(schedule.preset) if schedule.preset else (None,None)


def generate_schedule_report(*,schedule,date_from,date_to):
    common={"business":schedule.business,"branch":schedule.branch}
    dated={**common,"date_from":date_from,"date_to":date_to}
    resolvers={
        "executive":lambda:get_executive_business_report(**dated),
        "sales":lambda:get_sales_overview_report(**dated),
        "products":lambda:get_product_sales_performance_report(**dated),
        "staff":lambda:get_staff_sales_performance_report(**dated),
        "returns":lambda:get_returns_refunds_report(**dated),
        "inventory":lambda:get_inventory_overview_report(**common),
        "purchases":lambda:get_purchase_supplier_report(**dated),
        "customers":lambda:get_customer_credit_report(**dated),
        "profitability":lambda:get_profitability_report(**dated),
    }
    resolver=resolvers.get(schedule.report_type)
    if not resolver:raise ValueError(f"Unsupported report type: {schedule.report_type}")
    return resolver()


def execute_report_schedule(schedule_id, *, force=False):
    now=timezone.now()
    with transaction.atomic():
        schedule=ReportSchedule.objects.select_for_update().select_related("business","branch","preset","user").get(pk=schedule_id)
        if not schedule.is_active and not force:return {"executed":False,"reason":"inactive"}
        if not force and schedule.next_run_at and schedule.next_run_at>now:return {"executed":False,"reason":"not_due"}
        schedule.next_run_at=calculate_next_run(schedule,from_datetime=now)
        schedule.save(update_fields=["next_run_at","updated_at"])
        run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,branch=schedule.branch,status="running",report_type=schedule.report_type,export_format=schedule.export_format)
    try:
        date_from,date_to=resolve_schedule_dates(schedule);run.date_from=date_from;run.date_to=date_to
        report=generate_schedule_report(schedule=schedule,date_from=date_from,date_to=date_to)
        file_bytes,extension=build_scheduled_export(export_format=schedule.export_format,title=REPORT_TITLES.get(schedule.report_type,"Scheduled Report"),business_name=schedule.business.name,report=report,date_from=date_from,date_to=date_to)
        timestamp=timezone.localtime(timezone.now()).strftime("%Y%m%d_%H%M%S_%f")
        filename=f"{slugify(schedule.name) or 'scheduled-report'}_{timestamp}.{extension}"
        run.file.save(filename,ContentFile(file_bytes),save=False)
        run.status="success";run.finished_at=timezone.now()
        run.save(update_fields=["date_from","date_to","file","status","finished_at"])
        schedule.last_run_at=run.finished_at;schedule.save(update_fields=["last_run_at","updated_at"])
        return {"executed":True,"status":"success","run_id":run.id,"file":run.file.name if run.file else None,"next_run_at":schedule.next_run_at}
    except Exception as exc:
        run.status="failed";run.error_message=str(exc)[:5000];run.finished_at=timezone.now()
        run.save(update_fields=["date_from","date_to","status","error_message","finished_at"])
        schedule.last_run_at=run.finished_at;schedule.save(update_fields=["last_run_at","updated_at"])
        return {"executed":True,"status":"failed","run_id":run.id,"error":str(exc),"next_run_at":schedule.next_run_at}
