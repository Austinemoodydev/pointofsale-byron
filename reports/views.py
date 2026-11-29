from datetime import date
from django.db import transaction
from django.http import FileResponse, Http404
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.generics import ListAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.response import Response
from rest_framework.views import APIView
from .exports import export_executive_csv, export_executive_excel, export_executive_pdf
from .delivery_services import deliver_report_run, retry_report_delivery
from .models import ReportAuditLog, ReportDelivery, ReportPreset, ReportSchedule, ReportScheduleRecipient, ReportScheduleRun
from .audit import log_report_audit
from .presets import resolve_preset_dates
from .schedule_services import calculate_next_run, execute_report_schedule
from .tasks import deliver_scheduled_report_task
from .serializers import ReportAuditLogSerializer, ReportDeliverySerializer, ReportPresetSerializer, ReportScheduleRecipientSerializer, ReportScheduleRunSerializer, ReportScheduleSerializer
from .services import get_customer_credit_report, get_executive_business_report, get_inventory_movement_report, get_inventory_overview_report, get_product_sales_performance_report, get_profitability_report, get_purchase_supplier_report, get_returns_refunds_report, get_sales_overview_report, get_staff_sales_performance_report
from .permissions import ReportAccessMixin, enforce_object_business, ensure_report_permission, get_user_role, resolve_permitted_report_branch, role_can_access_all_branches

def parse_date(value, field):
    if not value: return None
    try: return date.fromisoformat(value)
    except ValueError: raise ValidationError({field: "Date must use YYYY-MM-DD."})

def resolve_report_branch(request, report_type, action="view"):
    return resolve_permitted_report_branch(request, requested_branch_id=request.query_params.get("branch_id") or request.query_params.get("branch"), report_type=report_type, action=action)

def audited_report_response(request,report_type,branch,report,start=None,end=None):
    log_report_audit(request=request,action="view",report_type=report_type,branch=branch,metadata={"date_from":str(start) if start else None,"date_to":str(end) if end else None})
    return Response(report)

class SalesOverviewReportAPIView(ReportAccessMixin, APIView):
    report_type = "sales"
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        start = parse_date(request.query_params.get("date_from"), "date_from"); end = parse_date(request.query_params.get("date_to"), "date_to")
        if start and end and start > end: raise ValidationError({"date_to": "Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_sales_overview_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class ProductSalesPerformanceAPIView(ReportAccessMixin, APIView):
    report_type = "products"
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        start = parse_date(request.query_params.get("date_from"), "date_from"); end = parse_date(request.query_params.get("date_to"), "date_to")
        if start and end and start > end: raise ValidationError({"date_to": "Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_product_sales_performance_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class StaffSalesPerformanceAPIView(ReportAccessMixin, APIView):
    report_type = "staff"
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        start = parse_date(request.query_params.get("date_from"), "date_from"); end = parse_date(request.query_params.get("date_to"), "date_to")
        if start and end and start > end: raise ValidationError({"date_to": "Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_staff_sales_performance_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class ReturnsRefundsReportAPIView(ReportAccessMixin, APIView):
    report_type = "returns"
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        start = parse_date(request.query_params.get("date_from"), "date_from"); end = parse_date(request.query_params.get("date_to"), "date_to")
        if start and end and start > end: raise ValidationError({"date_to": "Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_returns_refunds_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class InventoryOverviewReportAPIView(ReportAccessMixin, APIView):
    report_type = "inventory"
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        branch=resolve_report_branch(request,self.report_type);report=get_inventory_overview_report(business=request.user.business,branch=branch);return audited_report_response(request,self.report_type,branch,report)

class InventoryMovementReportAPIView(ReportAccessMixin, APIView):
    report_type = "inventory"
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        start=parse_date(request.query_params.get("date_from"),"date_from"); end=parse_date(request.query_params.get("date_to"),"date_to")
        if start and end and start>end: raise ValidationError({"date_to":"Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_inventory_movement_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class PurchaseSupplierReportAPIView(ReportAccessMixin, APIView):
    report_type="purchases"
    permission_classes=[IsAuthenticated]
    def get(self,request):
        if not request.user.business_id: raise ValidationError("User has no business.")
        start=parse_date(request.query_params.get("date_from"),"date_from");end=parse_date(request.query_params.get("date_to"),"date_to")
        if start and end and start>end: raise ValidationError({"date_to":"Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_purchase_supplier_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class CustomerCreditReportAPIView(ReportAccessMixin, APIView):
    report_type="customers"
    permission_classes=[IsAuthenticated]
    def get(self,request):
        if not request.user.business_id:raise ValidationError("User has no business.")
        start=parse_date(request.query_params.get("date_from"),"date_from");end=parse_date(request.query_params.get("date_to"),"date_to")
        if start and end and start>end:raise ValidationError({"date_to":"Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_customer_credit_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class ProfitabilityReportAPIView(ReportAccessMixin, APIView):
    report_type="profitability"
    permission_classes=[IsAuthenticated]
    def get(self,request):
        if not request.user.business_id:raise ValidationError("User has no business.")
        start=parse_date(request.query_params.get("date_from"),"date_from");end=parse_date(request.query_params.get("date_to"),"date_to")
        if start and end and start>end:raise ValidationError({"date_to":"Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_profitability_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class ExecutiveBusinessReportAPIView(ReportAccessMixin, APIView):
    report_type="executive"
    permission_classes=[IsAuthenticated]
    def get(self,request):
        if not request.user.business_id:raise ValidationError("User has no business.")
        start=parse_date(request.query_params.get("date_from"),"date_from");end=parse_date(request.query_params.get("date_to"),"date_to")
        if start and end and start>end:raise ValidationError({"date_to":"Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type);report=get_executive_business_report(business=request.user.business,branch=branch,date_from=start,date_to=end);return audited_report_response(request,self.report_type,branch,report,start,end)

class ExecutiveReportExportAPIView(ReportAccessMixin, APIView):
    report_type="executive";report_action="export"
    permission_classes=[IsAuthenticated]
    # The format query parameter selects a file, not a DRF renderer.
    def perform_content_negotiation(self, request, force=False):
        return super().perform_content_negotiation(request, force=True)

    def get(self,request):
        if not request.user.business_id:raise ValidationError("User has no business.")
        export_format=request.query_params.get("format","pdf").lower()
        if export_format not in {"pdf","xlsx","csv"}:raise ValidationError({"format":"Supported formats are pdf, xlsx and csv."})
        start=parse_date(request.query_params.get("date_from"),"date_from");end=parse_date(request.query_params.get("date_to"),"date_to")
        if start and end and start>end:raise ValidationError({"date_to":"Date to cannot be before date from."})
        branch=resolve_report_branch(request,self.report_type,"export");report=get_executive_business_report(business=request.user.business,branch=branch,date_from=start,date_to=end)
        log_report_audit(request=request,action="export",report_type="executive",branch=branch,metadata={"format":export_format,"date_from":str(start) if start else None,"date_to":str(end) if end else None})
        common={"report":report,"business_name":request.user.business.name,"date_from":start,"date_to":end}
        if export_format=="csv":return export_executive_csv(**common)
        if export_format=="xlsx":return export_executive_excel(**common)
        return export_executive_pdf(**common)

class ReportPresetListCreateAPIView(ListCreateAPIView):
    pagination_class=None
    permission_classes=[IsAuthenticated];serializer_class=ReportPresetSerializer
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportPreset.objects.none()
        queryset=ReportPreset.objects.select_related("branch","user").filter(business_id=user.business_id,user=user)
        report_type=self.request.query_params.get("report_type")
        return queryset.filter(report_type=report_type) if report_type else queryset
    def perform_create(self,serializer):
        user=self.request.user
        if not user.business_id:raise ValidationError("User has no business.")
        report_type=serializer.validated_data["report_type"]
        ensure_report_permission(user,report_type,"view")
        branch=serializer.validated_data.get("branch")
        resolve_permitted_report_branch(self.request,requested_branch_id=branch.id if branch else None,report_type=report_type)
        preset=serializer.save(business=user.business,user=user)
        log_report_audit(request=self.request,action="preset_create",report_type=preset.report_type,branch=preset.branch,obj=preset,metadata={"name":preset.name,"date_range_type":preset.date_range_type,"is_default":preset.is_default})
        if preset.is_default:ReportPreset.objects.filter(business=user.business,user=user,report_type=preset.report_type,is_default=True).exclude(pk=preset.pk).update(is_default=False)

class ReportPresetDetailAPIView(RetrieveUpdateDestroyAPIView):
    permission_classes=[IsAuthenticated];serializer_class=ReportPresetSerializer
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportPreset.objects.none()
        return ReportPreset.objects.select_related("branch","user").filter(business_id=user.business_id,user=user)
    def get_object(self):
        preset=super().get_object();ensure_report_permission(self.request.user,preset.report_type,"view");return preset
    def perform_update(self,serializer):
        report_type=serializer.validated_data.get("report_type",serializer.instance.report_type)
        ensure_report_permission(self.request.user,report_type,"view")
        branch=serializer.validated_data.get("branch",serializer.instance.branch)
        resolve_permitted_report_branch(self.request,requested_branch_id=branch.id if branch else None,report_type=report_type)
        preset=serializer.save()
        log_report_audit(request=self.request,action="preset_update",report_type=preset.report_type,branch=preset.branch,obj=preset,metadata={"name":preset.name,"date_range_type":preset.date_range_type,"is_default":preset.is_default})
        if preset.is_default:ReportPreset.objects.filter(business=preset.business,user=preset.user,report_type=preset.report_type,is_default=True).exclude(pk=preset.pk).update(is_default=False)
    def perform_destroy(self,instance):
        log_report_audit(request=self.request,action="preset_delete",report_type=instance.report_type,branch=instance.branch,obj=instance,metadata={"name":instance.name});instance.delete()

class ReportPresetApplyAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,pk):
        if not request.user.business_id:raise ValidationError("User has no business.")
        preset=ReportPreset.objects.select_related("branch").filter(pk=pk,business_id=request.user.business_id,user=request.user).first()
        if not preset:raise ValidationError("Report preset not found.")
        ensure_report_permission(request.user,preset.report_type,"view")
        resolve_permitted_report_branch(request,requested_branch_id=preset.branch_id,report_type=preset.report_type)
        start,end=resolve_preset_dates(preset)
        log_report_audit(request=request,action="preset_apply",report_type=preset.report_type,branch=preset.branch,obj=preset,metadata={"name":preset.name,"resolved_date_from":str(start) if start else None,"resolved_date_to":str(end) if end else None})
        return Response({"id":preset.id,"name":preset.name,"report_type":preset.report_type,"date_range_type":preset.date_range_type,"date_from":start.isoformat() if start else None,"date_to":end.isoformat() if end else None,"branch":preset.branch_id,"branch_name":preset.branch.name if preset.branch else None,"is_default":preset.is_default})

class ReportScheduleListCreateAPIView(ListCreateAPIView):
    pagination_class=None
    permission_classes=[IsAuthenticated];serializer_class=ReportScheduleSerializer
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportSchedule.objects.none()
        queryset=ReportSchedule.objects.select_related("branch","preset","user").filter(business_id=user.business_id,user=user)
        report_type=self.request.query_params.get("report_type")
        if report_type:queryset=queryset.filter(report_type=report_type)
        active=self.request.query_params.get("active")
        if active=="true":queryset=queryset.filter(is_active=True)
        elif active=="false":queryset=queryset.filter(is_active=False)
        return queryset
    def perform_create(self,serializer):
        user=self.request.user
        if not user.business_id:raise ValidationError("User has no business.")
        report_type=serializer.validated_data["report_type"]
        ensure_report_permission(user,report_type,"schedule")
        branch=serializer.validated_data.get("branch")
        resolve_permitted_report_branch(self.request,requested_branch_id=branch.id if branch else None,report_type=report_type,action="schedule")
        schedule=serializer.save(business=user.business,user=user)
        log_report_audit(request=self.request,action="schedule_create",report_type=schedule.report_type,branch=schedule.branch,obj=schedule,metadata={"name":schedule.name,"frequency":schedule.frequency,"run_time":str(schedule.run_time),"export_format":schedule.export_format,"is_active":schedule.is_active})
        if schedule.is_active:
            schedule.next_run_at=calculate_next_run(schedule)
            schedule.save(update_fields=["next_run_at","updated_at"])

class ReportScheduleDetailAPIView(RetrieveUpdateDestroyAPIView):
    permission_classes=[IsAuthenticated];serializer_class=ReportScheduleSerializer
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportSchedule.objects.none()
        return ReportSchedule.objects.select_related("branch","preset","user").filter(business_id=user.business_id,user=user)
    def get_object(self):
        schedule=super().get_object();ensure_report_permission(self.request.user,schedule.report_type,"schedule");resolve_permitted_report_branch(self.request,requested_branch_id=schedule.branch_id,report_type=schedule.report_type,action="schedule");return schedule
    def perform_update(self,serializer):
        report_type=serializer.validated_data.get("report_type",serializer.instance.report_type)
        ensure_report_permission(self.request.user,report_type,"schedule")
        branch=serializer.validated_data.get("branch",serializer.instance.branch)
        resolve_permitted_report_branch(self.request,requested_branch_id=branch.id if branch else None,report_type=report_type,action="schedule")
        schedule=serializer.save()
        log_report_audit(request=self.request,action="schedule_update",report_type=schedule.report_type,branch=schedule.branch,obj=schedule,metadata={"name":schedule.name,"frequency":schedule.frequency,"export_format":schedule.export_format,"is_active":schedule.is_active})
        schedule.next_run_at=calculate_next_run(schedule) if schedule.is_active else None
        schedule.save(update_fields=["next_run_at","updated_at"])
    def perform_destroy(self,instance):
        log_report_audit(request=self.request,action="schedule_delete",report_type=instance.report_type,branch=instance.branch,obj=instance,metadata={"name":instance.name});instance.delete()

class ReportScheduleToggleAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,pk):
        if not request.user.business_id:raise ValidationError("User has no business.")
        schedule=ReportSchedule.objects.filter(pk=pk,business_id=request.user.business_id,user=request.user).first()
        if not schedule:raise ValidationError("Report schedule not found.")
        enforce_object_business(request.user,schedule)
        ensure_report_permission(request.user,schedule.report_type,"schedule")
        resolve_permitted_report_branch(request,requested_branch_id=schedule.branch_id,report_type=schedule.report_type,action="schedule")
        schedule.is_active=not schedule.is_active
        schedule.next_run_at=calculate_next_run(schedule) if schedule.is_active else None
        schedule.save(update_fields=["is_active","next_run_at","updated_at"])
        log_report_audit(request=request,action="schedule_toggle",report_type=schedule.report_type,branch=schedule.branch,obj=schedule,metadata={"is_active":schedule.is_active})
        return Response({"id":schedule.id,"is_active":schedule.is_active,"next_run_at":schedule.next_run_at})

class ReportScheduleRunListAPIView(ListCreateAPIView):
    pagination_class=None
    permission_classes=[IsAuthenticated];serializer_class=ReportScheduleRunSerializer;http_method_names=["get","head","options"]
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportScheduleRun.objects.none()
        role=ensure_report_permission(user,"sales","view")
        queryset=ReportScheduleRun.objects.select_related("schedule","branch").filter(business_id=user.business_id,user=user)
        if role not in {"owner","admin"}:
            from .permissions import REPORT_ACCESS_MATRIX
            queryset=queryset.filter(report_type__in=REPORT_ACCESS_MATRIX.get(role,set()))
        schedule_id=self.request.query_params.get("schedule")
        if schedule_id:queryset=queryset.filter(schedule_id=schedule_id)
        run_status=self.request.query_params.get("status")
        if run_status:queryset=queryset.filter(status=run_status)
        return queryset

class ReportScheduleRunNowAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,pk):
        if not request.user.business_id:raise ValidationError("User has no business.")
        schedule=ReportSchedule.objects.filter(pk=pk,business_id=request.user.business_id,user=request.user).first()
        if not schedule:raise ValidationError("Report schedule not found.")
        enforce_object_business(request.user,schedule)
        ensure_report_permission(request.user,schedule.report_type,"schedule")
        resolve_permitted_report_branch(request,requested_branch_id=schedule.branch_id,report_type=schedule.report_type,action="schedule")
        result=execute_report_schedule(schedule.id,force=True)
        log_report_audit(request=request,action="schedule_run",report_type=schedule.report_type,branch=schedule.branch,obj=schedule,metadata={"executed":result.get("executed"),"status":result.get("status"),"run_id":result.get("run_id")})
        if result.get("executed") and result.get("status")=="success" and result.get("run_id"):
            run_id=result["run_id"]
            transaction.on_commit(lambda:deliver_scheduled_report_task.delay(run_id))
            result["delivery_queued"]=True
        return Response(result)

class ReportScheduleRecipientListCreateAPIView(ListCreateAPIView):
    pagination_class=None
    permission_classes=[IsAuthenticated];serializer_class=ReportScheduleRecipientSerializer
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportScheduleRecipient.objects.none()
        ensure_report_permission(user,"sales","deliver")
        queryset=ReportScheduleRecipient.objects.select_related("schedule").filter(business_id=user.business_id,schedule__user=user)
        schedule_id=self.request.query_params.get("schedule")
        if schedule_id:queryset=queryset.filter(schedule_id=schedule_id)
        active=self.request.query_params.get("active")
        if active=="true":queryset=queryset.filter(is_active=True)
        elif active=="false":queryset=queryset.filter(is_active=False)
        return queryset
    def perform_create(self,serializer):
        if not self.request.user.business_id:raise ValidationError("User has no business.")
        schedule=serializer.validated_data["schedule"]
        enforce_object_business(self.request.user,schedule)
        ensure_report_permission(self.request.user,schedule.report_type,"deliver")
        resolve_permitted_report_branch(self.request,requested_branch_id=schedule.branch_id,report_type=schedule.report_type,action="deliver")
        recipient=serializer.save(business=schedule.business)
        log_report_audit(request=self.request,action="recipient_create",report_type=schedule.report_type,branch=schedule.branch,obj=recipient,metadata={"schedule_id":schedule.id,"recipient_email":recipient.email,"recipient_name":recipient.name})

class ReportScheduleRecipientDetailAPIView(RetrieveUpdateDestroyAPIView):
    permission_classes=[IsAuthenticated];serializer_class=ReportScheduleRecipientSerializer
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportScheduleRecipient.objects.none()
        return ReportScheduleRecipient.objects.select_related("schedule").filter(business_id=user.business_id,schedule__user=user)
    def get_object(self):
        recipient=super().get_object();ensure_report_permission(self.request.user,recipient.schedule.report_type,"deliver");resolve_permitted_report_branch(self.request,requested_branch_id=recipient.schedule.branch_id,report_type=recipient.schedule.report_type,action="deliver");return recipient
    def perform_update(self,serializer):
        recipient=serializer.save();schedule=recipient.schedule;log_report_audit(request=self.request,action="recipient_update",report_type=schedule.report_type,branch=schedule.branch,obj=recipient,metadata={"schedule_id":schedule.id,"recipient_email":recipient.email,"is_active":recipient.is_active})
    def perform_destroy(self,instance):
        schedule=instance.schedule;log_report_audit(request=self.request,action="recipient_delete",report_type=schedule.report_type,branch=schedule.branch,obj=instance,metadata={"schedule_id":schedule.id,"recipient_email":instance.email});instance.delete()

class ReportScheduleRecipientToggleAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,pk):
        if not request.user.business_id:raise ValidationError("User has no business.")
        recipient=ReportScheduleRecipient.objects.filter(pk=pk,business_id=request.user.business_id,schedule__user=request.user).first()
        if not recipient:raise ValidationError("Recipient not found.")
        ensure_report_permission(request.user,recipient.schedule.report_type,"deliver")
        resolve_permitted_report_branch(request,requested_branch_id=recipient.schedule.branch_id,report_type=recipient.schedule.report_type,action="deliver")
        recipient.is_active=not recipient.is_active
        recipient.save(update_fields=["is_active","updated_at"])
        log_report_audit(request=request,action="recipient_toggle",report_type=recipient.schedule.report_type,branch=recipient.schedule.branch,obj=recipient,metadata={"schedule_id":recipient.schedule_id,"recipient_email":recipient.email,"is_active":recipient.is_active})
        return Response({"id":recipient.id,"is_active":recipient.is_active})

class ReportDeliveryListAPIView(ListCreateAPIView):
    pagination_class=None
    permission_classes=[IsAuthenticated];serializer_class=ReportDeliverySerializer;http_method_names=["get","head","options"]
    def get_queryset(self):
        user=self.request.user
        if not user.business_id:return ReportDelivery.objects.none()
        ensure_report_permission(user,"sales","deliver")
        queryset=ReportDelivery.objects.select_related("schedule","run","recipient").filter(business_id=user.business_id,run__user=user)
        schedule_id=self.request.query_params.get("schedule")
        if schedule_id:queryset=queryset.filter(schedule_id=schedule_id)
        run_id=self.request.query_params.get("run")
        if run_id:queryset=queryset.filter(run_id=run_id)
        delivery_status=self.request.query_params.get("status")
        if delivery_status:queryset=queryset.filter(status=delivery_status)
        email=self.request.query_params.get("email")
        if email:queryset=queryset.filter(recipient_email__iexact=email.strip())
        return queryset

class ReportRunDeliverAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,run_id):
        if not request.user.business_id:raise ValidationError("User has no business.")
        run=ReportScheduleRun.objects.filter(pk=run_id,business_id=request.user.business_id,user=request.user).first()
        if not run:raise ValidationError("Report run not found.")
        enforce_object_business(request.user,run)
        if not run.schedule_id:raise PermissionDenied("This run has no report schedule.")
        ensure_report_permission(request.user,run.report_type,"deliver")
        resolve_permitted_report_branch(request,requested_branch_id=run.branch_id,report_type=run.report_type,action="deliver")
        result=deliver_report_run(run.id);log_report_audit(request=request,action="delivery_send",report_type=run.report_type,branch=run.branch,obj=run,metadata={"sent":result.get("sent",0),"failed":result.get("failed",0),"total":result.get("total",0),"reason":result.get("reason")});return Response(result)

class ReportDeliveryRetryAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request,pk):
        if not request.user.business_id:raise ValidationError("User has no business.")
        delivery=ReportDelivery.objects.filter(pk=pk,business_id=request.user.business_id,run__user=request.user).first()
        if not delivery:raise ValidationError("Report delivery not found.")
        enforce_object_business(request.user,delivery)
        ensure_report_permission(request.user,delivery.run.report_type,"deliver")
        resolve_permitted_report_branch(request,requested_branch_id=delivery.run.branch_id,report_type=delivery.run.report_type,action="deliver")
        result=retry_report_delivery(delivery.id);delivery.refresh_from_db();log_report_audit(request=request,action="delivery_retry",report_type=delivery.run.report_type,branch=delivery.run.branch,obj=delivery,metadata={"recipient_email":delivery.recipient_email,"result_status":result.get("status"),"attempt_count":delivery.attempt_count});return Response(result)

class ReportAuditLogListAPIView(ListAPIView):
    pagination_class=None
    serializer_class=ReportAuditLogSerializer;permission_classes=[IsAuthenticated]
    def get_queryset(self):
        user=self.request.user;ensure_report_permission(user,"executive","view")
        queryset=ReportAuditLog.objects.filter(business=user.business).select_related("user","branch")
        branch_id=self.request.query_params.get("branch")
        if branch_id:
            branch=resolve_permitted_report_branch(self.request,requested_branch_id=branch_id,report_type="executive");queryset=queryset.filter(branch=branch)
        elif not role_can_access_all_branches(get_user_role(user)):
            branch=resolve_permitted_report_branch(self.request,report_type="executive");queryset=queryset.filter(branch=branch)
        for parameter,field in (("action","action"),("report_type","report_type"),("user","user_id")):
            value=self.request.query_params.get(parameter)
            if value:queryset=queryset.filter(**{field:value})
        return queryset.order_by("-created_at")[:500]

class ReportScheduleRunDownloadAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,run_id):
        run=ReportScheduleRun.objects.select_related("business","branch","user","schedule").filter(pk=run_id,business=request.user.business,user=request.user).first()
        if not run:raise Http404("Report run not found.")
        ensure_report_permission(request.user,run.report_type,"export")
        resolve_permitted_report_branch(request,requested_branch_id=run.branch_id,report_type=run.report_type,action="export")
        if not run.file:raise Http404("Report file does not exist.")
        log_report_audit(request=request,action="download",report_type=run.report_type,branch=run.branch,obj=run,metadata={"filename":run.file.name,"export_format":run.export_format})
        return FileResponse(run.file.open("rb"),as_attachment=True,filename=run.file.name.split("/")[-1])

class ReportAccessAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        role=get_user_role(request.user);permissions={}
        for report_type in ("executive","sales","products","staff","returns","inventory","purchases","customers","profitability"):
            capability={}
            for action in ("view","export","schedule","deliver"):
                try:ensure_report_permission(request.user,report_type,action);capability[action]=True
                except PermissionDenied:capability[action]=False
            permissions[report_type]=capability
        try:ensure_report_permission(request.user,"executive","view");can_view_audit=True
        except PermissionDenied:can_view_audit=False
        return Response({"role":role,"reports":permissions,"can_view_audit":can_view_audit})
