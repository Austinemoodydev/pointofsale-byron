from django.conf import settings
from django.db import models

class ReportPreset(models.Model):
    REPORT_TYPES=[("executive","Executive"),("sales","Sales Overview"),("products","Product Performance"),("staff","Staff Performance"),("returns","Returns & Refunds"),("inventory","Inventory"),("purchases","Purchases"),("customers","Customers & Credit"),("profitability","Profitability")]
    DATE_RANGE_TYPES=[("custom","Custom"),("today","Today"),("yesterday","Yesterday"),("this_week","This Week"),("this_month","This Month"),("last_month","Last Month"),("this_year","This Year"),("all_time","All Time")]
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="report_presets")
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="report_presets")
    branch=models.ForeignKey("businesses.Branch",on_delete=models.CASCADE,null=True,blank=True,related_name="report_presets")
    name=models.CharField(max_length=100)
    report_type=models.CharField(max_length=30,choices=REPORT_TYPES)
    date_range_type=models.CharField(max_length=30,choices=DATE_RANGE_TYPES,default="custom")
    date_from=models.DateField(null=True,blank=True)
    date_to=models.DateField(null=True,blank=True)
    is_default=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-is_default","name"]
        constraints=[models.UniqueConstraint(fields=["business","user","name"],name="unique_user_report_preset_name")]
    def __str__(self):return f"{self.name} ({self.get_report_type_display()})"

class ReportSchedule(models.Model):
    FREQUENCY_CHOICES=[("daily","Daily"),("weekly","Weekly"),("monthly","Monthly")]
    FORMAT_CHOICES=[("pdf","PDF"),("xlsx","Excel"),("csv","CSV")]
    WEEKDAY_CHOICES=[(0,"Monday"),(1,"Tuesday"),(2,"Wednesday"),(3,"Thursday"),(4,"Friday"),(5,"Saturday"),(6,"Sunday")]
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="report_schedules")
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="report_schedules")
    branch=models.ForeignKey("businesses.Branch",on_delete=models.CASCADE,null=True,blank=True,related_name="report_schedules")
    preset=models.ForeignKey(ReportPreset,on_delete=models.SET_NULL,null=True,blank=True,related_name="schedules")
    name=models.CharField(max_length=120)
    report_type=models.CharField(max_length=30,choices=ReportPreset.REPORT_TYPES)
    frequency=models.CharField(max_length=20,choices=FREQUENCY_CHOICES)
    run_time=models.TimeField()
    weekday=models.PositiveSmallIntegerField(choices=WEEKDAY_CHOICES,null=True,blank=True)
    day_of_month=models.PositiveSmallIntegerField(null=True,blank=True)
    export_format=models.CharField(max_length=10,choices=FORMAT_CHOICES,default="pdf")
    is_active=models.BooleanField(default=True)
    last_run_at=models.DateTimeField(null=True,blank=True)
    next_run_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-is_active","name"]
        constraints=[models.UniqueConstraint(fields=["business","user","name"],name="unique_user_report_schedule_name")]
    def __str__(self):return f"{self.name} ({self.frequency})"

class ReportScheduleRun(models.Model):
    STATUS_CHOICES=[("running","Running"),("success","Success"),("failed","Failed"),("skipped","Skipped")]
    schedule=models.ForeignKey(ReportSchedule,on_delete=models.CASCADE,related_name="runs")
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="report_schedule_runs")
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="report_schedule_runs")
    branch=models.ForeignKey("businesses.Branch",on_delete=models.SET_NULL,null=True,blank=True,related_name="report_schedule_runs")
    status=models.CharField(max_length=20,choices=STATUS_CHOICES,default="running")
    report_type=models.CharField(max_length=30,choices=ReportPreset.REPORT_TYPES)
    export_format=models.CharField(max_length=10,choices=ReportSchedule.FORMAT_CHOICES)
    date_from=models.DateField(null=True,blank=True)
    date_to=models.DateField(null=True,blank=True)
    file=models.FileField(upload_to="reports/scheduled/%Y/%m/%d/",null=True,blank=True)
    error_message=models.TextField(blank=True)
    started_at=models.DateTimeField(auto_now_add=True)
    finished_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        ordering=["-started_at"]
        indexes=[models.Index(fields=["business","status","started_at"]),models.Index(fields=["schedule","started_at"])]
    def __str__(self):return f"{self.schedule.name} - {self.status} - {self.started_at}"

class ReportScheduleRecipient(models.Model):
    schedule=models.ForeignKey(ReportSchedule,on_delete=models.CASCADE,related_name="recipients")
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="report_schedule_recipients")
    name=models.CharField(max_length=120,blank=True)
    email=models.EmailField(max_length=190)
    is_active=models.BooleanField(default=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["name","email"]
        constraints=[models.UniqueConstraint(fields=["schedule","email"],name="unique_schedule_recipient_email")]
    def __str__(self):return f"{self.email} - {self.schedule.name}"

class ReportDelivery(models.Model):
    STATUS_CHOICES=[("pending","Pending"),("sending","Sending"),("sent","Sent"),("failed","Failed"),("skipped","Skipped")]
    schedule=models.ForeignKey(ReportSchedule,on_delete=models.SET_NULL,null=True,blank=True,related_name="deliveries")
    run=models.ForeignKey(ReportScheduleRun,on_delete=models.CASCADE,related_name="deliveries")
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="report_deliveries")
    recipient=models.ForeignKey(ReportScheduleRecipient,on_delete=models.SET_NULL,null=True,blank=True,related_name="deliveries")
    recipient_name=models.CharField(max_length=120,blank=True)
    recipient_email=models.EmailField(max_length=190)
    status=models.CharField(max_length=20,choices=STATUS_CHOICES,default="pending")
    subject=models.CharField(max_length=255,blank=True)
    error_message=models.TextField(blank=True)
    attempt_count=models.PositiveIntegerField(default=0)
    sent_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-created_at"]
        indexes=[models.Index(fields=["business","status","created_at"]),models.Index(fields=["run","status"]),models.Index(fields=["recipient_email","created_at"])]
    def __str__(self):return f"{self.recipient_email} - {self.status}"

class ImmutableAuditQuerySet(models.QuerySet):
    def update(self,**kwargs):raise PermissionError("Report audit records are immutable.")
    def delete(self):raise PermissionError("Report audit records cannot be deleted through normal application queries.")

class ImmutableAuditManager(models.Manager):
    def get_queryset(self):return ImmutableAuditQuerySet(self.model,using=self._db)

class ReportAuditLog(models.Model):
    ACTION_CHOICES=[("view","Viewed Report"),("export","Exported Report"),("preset_create","Created Preset"),("preset_update","Updated Preset"),("preset_delete","Deleted Preset"),("preset_apply","Applied Preset"),("schedule_create","Created Schedule"),("schedule_update","Updated Schedule"),("schedule_delete","Deleted Schedule"),("schedule_toggle","Toggled Schedule"),("schedule_run","Ran Schedule"),("scheduled_run","Automatic Scheduled Run"),("recipient_create","Added Recipient"),("recipient_update","Updated Recipient"),("recipient_delete","Deleted Recipient"),("recipient_toggle","Toggled Recipient"),("delivery_send","Sent Report Email"),("delivery_retry","Retried Report Email"),("automatic_delivery","Automatic Report Delivery"),("download","Downloaded Report File")]
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="report_audit_logs")
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name="report_audit_logs")
    branch=models.ForeignKey("businesses.Branch",on_delete=models.SET_NULL,null=True,blank=True,related_name="report_audit_logs")
    action=models.CharField(max_length=40,choices=ACTION_CHOICES)
    report_type=models.CharField(max_length=30,blank=True,default="")
    object_type=models.CharField(max_length=50,blank=True,default="")
    object_id=models.PositiveBigIntegerField(null=True,blank=True)
    ip_address=models.GenericIPAddressField(null=True,blank=True)
    user_agent=models.TextField(blank=True,default="")
    metadata=models.JSONField(default=dict,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    objects=ImmutableAuditManager()
    maintenance_objects=models.Manager()
    class Meta:
        ordering=["-created_at"]
        indexes=[models.Index(fields=["business","created_at"]),models.Index(fields=["business","action","created_at"]),models.Index(fields=["user","created_at"]),models.Index(fields=["report_type","created_at"])]
        base_manager_name="maintenance_objects"
        default_manager_name="objects"
    def save(self,*args,**kwargs):
        if self.pk:raise PermissionError("Existing report audit records cannot be modified.")
        return super().save(*args,**kwargs)
    def delete(self,*args,**kwargs):raise PermissionError("Report audit records cannot be deleted through normal application code.")
    def __str__(self):return f"{self.action} {self.report_type} {self.created_at}"
