from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from reports.models import ReportAuditLog


class Command(BaseCommand):
    help="Review or purge report audit logs older than the configured retention period."

    def add_arguments(self,parser):
        parser.add_argument("--execute",action="store_true",help="Actually delete eligible records; the default is a dry run.")

    def handle(self,*args,**options):
        retention_days=getattr(settings,"REPORT_AUDIT_RETENTION_DAYS",2555)
        if retention_days<=0:raise CommandError("REPORT_AUDIT_RETENTION_DAYS must be greater than zero.")
        cutoff=timezone.now()-timedelta(days=retention_days)
        queryset=ReportAuditLog.maintenance_objects.filter(created_at__lt=cutoff)
        count=queryset.count()
        self.stdout.write(f"Retention: {retention_days} days")
        self.stdout.write(f"Cutoff: {cutoff.isoformat()}")
        self.stdout.write(f"Eligible audit records: {count}")
        if not options["execute"]:
            self.stdout.write(self.style.WARNING("DRY RUN ONLY. Nothing was deleted."));return
        if not getattr(settings,"REPORT_AUDIT_PURGE_ENABLED",False):
            raise CommandError("Audit purge is disabled. Set REPORT_AUDIT_PURGE_ENABLED=True before destructive cleanup.")
        deleted_count,_=queryset.delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {deleted_count} expired audit record(s)."))
