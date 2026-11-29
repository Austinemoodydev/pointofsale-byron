from rest_framework import serializers
from .models import ReportAuditLog, ReportDelivery, ReportPreset, ReportSchedule, ReportScheduleRecipient, ReportScheduleRun

class ReportAuditLogSerializer(serializers.ModelSerializer):
    user_name=serializers.SerializerMethodField();branch_name=serializers.CharField(source="branch.name",read_only=True);action_display=serializers.CharField(source="get_action_display",read_only=True)
    def get_user_name(self,obj):
        if not obj.user:return "System"
        return obj.user.get_full_name() or getattr(obj.user,"email",None) or str(obj.user)
    class Meta:
        model=ReportAuditLog
        fields=["id","user","user_name","branch","branch_name","action","action_display","report_type","object_type","object_id","ip_address","user_agent","metadata","created_at"]
        read_only_fields=fields

class ReportPresetSerializer(serializers.ModelSerializer):
    branch_name=serializers.CharField(source="branch.name",read_only=True)
    report_type_display=serializers.CharField(source="get_report_type_display",read_only=True)
    date_range_display=serializers.CharField(source="get_date_range_type_display",read_only=True)
    class Meta:
        model=ReportPreset
        fields=["id","name","report_type","report_type_display","date_range_type","date_range_display","date_from","date_to","branch","branch_name","is_default","created_at","updated_at"]
        read_only_fields=["id","created_at","updated_at"]
    def validate_name(self,value):
        value=value.strip()
        if not value:raise serializers.ValidationError("Preset name is required.")
        return value
    def validate_branch(self,branch):
        request=self.context.get("request")
        if branch and request and branch.business_id!=request.user.business_id:raise serializers.ValidationError("Invalid branch.")
        if branch and request and request.user.branch_id and branch.id!=request.user.branch_id:raise serializers.ValidationError("You cannot access another branch.")
        return branch
    def validate(self,attrs):
        kind=attrs.get("date_range_type",getattr(self.instance,"date_range_type","custom"));start=attrs.get("date_from",getattr(self.instance,"date_from",None));end=attrs.get("date_to",getattr(self.instance,"date_to",None))
        if kind=="custom" and start and end and start>end:raise serializers.ValidationError({"date_to":"Date to cannot be before date from."})
        return attrs

class ReportScheduleSerializer(serializers.ModelSerializer):
    branch_name=serializers.CharField(source="branch.name",read_only=True)
    preset_name=serializers.CharField(source="preset.name",read_only=True)
    frequency_display=serializers.CharField(source="get_frequency_display",read_only=True)
    export_format_display=serializers.CharField(source="get_export_format_display",read_only=True)
    weekday_display=serializers.CharField(source="get_weekday_display",read_only=True)
    class Meta:
        model=ReportSchedule
        fields=["id","name","report_type","preset","preset_name","branch","branch_name","frequency","frequency_display","run_time","weekday","weekday_display","day_of_month","export_format","export_format_display","is_active","last_run_at","next_run_at","created_at","updated_at"]
        read_only_fields=["id","last_run_at","next_run_at","created_at","updated_at"]
    def validate_name(self,value):
        value=value.strip()
        if not value:raise serializers.ValidationError("Schedule name is required.")
        return value
    def validate_branch(self,branch):
        request=self.context.get("request")
        if branch and request and branch.business_id!=request.user.business_id:raise serializers.ValidationError("Invalid branch.")
        if branch and request and request.user.branch_id and branch.id!=request.user.branch_id:raise serializers.ValidationError("You cannot access another branch.")
        return branch
    def validate_preset(self,preset):
        request=self.context.get("request")
        if not preset:return preset
        if not request or preset.business_id!=request.user.business_id or preset.user_id!=request.user.id:raise serializers.ValidationError("Invalid report preset.")
        return preset
    def validate(self,attrs):
        frequency=attrs.get("frequency",getattr(self.instance,"frequency",None))
        weekday=attrs.get("weekday",getattr(self.instance,"weekday",None))
        day=attrs.get("day_of_month",getattr(self.instance,"day_of_month",None))
        preset=attrs.get("preset",getattr(self.instance,"preset",None))
        report_type=attrs.get("report_type",getattr(self.instance,"report_type",None))
        if frequency=="weekly":
            if weekday is None:raise serializers.ValidationError({"weekday":"Weekday is required for weekly schedules."})
        else:attrs["weekday"]=None
        if frequency=="monthly":
            if day is None:raise serializers.ValidationError({"day_of_month":"Day of month is required for monthly schedules."})
            if day<1 or day>28:raise serializers.ValidationError({"day_of_month":"Day of month must be between 1 and 28."})
        else:attrs["day_of_month"]=None
        if preset and preset.report_type!=report_type:raise serializers.ValidationError({"preset":"Preset report type must match schedule report type."})
        return attrs

class ReportScheduleRunSerializer(serializers.ModelSerializer):
    schedule_name=serializers.CharField(source="schedule.name",read_only=True)
    branch_name=serializers.CharField(source="branch.name",read_only=True)
    file_url=serializers.SerializerMethodField()
    class Meta:
        model=ReportScheduleRun
        fields=["id","schedule","schedule_name","branch","branch_name","status","report_type","export_format","date_from","date_to","file_url","error_message","started_at","finished_at"]
        read_only_fields=fields
    def get_file_url(self,obj):
        if not obj.file:return None
        request=self.context.get("request")
        return request.build_absolute_uri(obj.file.url) if request else obj.file.url

class ReportScheduleRecipientSerializer(serializers.ModelSerializer):
    class Meta:
        model=ReportScheduleRecipient
        fields=["id","schedule","name","email","is_active","created_at","updated_at"]
        read_only_fields=["id","created_at","updated_at"]
    def validate_email(self,value):return value.strip().lower()
    def validate_schedule(self,schedule):
        request=self.context.get("request")
        if request and (schedule.business_id!=request.user.business_id or schedule.user_id!=request.user.id):raise serializers.ValidationError("Invalid report schedule.")
        return schedule

class ReportDeliverySerializer(serializers.ModelSerializer):
    schedule_name=serializers.CharField(source="schedule.name",read_only=True)
    run_status=serializers.CharField(source="run.status",read_only=True)
    report_type=serializers.CharField(source="run.report_type",read_only=True)
    export_format=serializers.CharField(source="run.export_format",read_only=True)
    file_url=serializers.SerializerMethodField()
    class Meta:
        model=ReportDelivery
        fields=["id","schedule","schedule_name","run","run_status","report_type","export_format","recipient","recipient_name","recipient_email","status","subject","attempt_count","error_message","sent_at","created_at","updated_at","file_url"]
        read_only_fields=fields
    def get_file_url(self,obj):
        if not obj.run.file:return None
        request=self.context.get("request")
        return request.build_absolute_uri(obj.run.file.url) if request else obj.run.file.url
