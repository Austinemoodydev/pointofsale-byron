import csv
from io import BytesIO

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.db.models import Q, Sum
from django.utils import timezone

from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Attendance,
    Department,
    Employee,
    EmployeeLoan,
    EmployeeDocument,
    DisciplinaryRecord,
    JobTitle,
    LeaveRequest,
    LeaveType,
    LeaveBalance,
    ShiftAssignment,
    WorkShift,
    PayrollPeriod,
    PayrollStatutoryConfiguration,
    SalaryComponent,
)
from .serializers import (
    AttendanceSerializer,
    DepartmentSerializer,
    EmployeeSerializer,
    EmployeeLoanSerializer,
    EmployeeDocumentSerializer,
    DisciplinaryRecordSerializer,
    JobTitleSerializer,
    LeaveRequestSerializer,
    LeaveReviewSerializer,
    LeaveTypeSerializer,
    LeaveBalanceSerializer,
    PayrollPeriodSerializer,
    PayrollStatutoryConfigurationSerializer,
    SalaryComponentSerializer,
    ShiftAssignmentSerializer,
    WorkShiftSerializer,
)
from .services import (
    accrue_leave_balances,
    approve_payroll_period,
    calculate_payroll_period,
    mark_payroll_paid,
    lock_payroll_period,
    reverse_payroll_period,
)


HR_MANAGEMENT_ROLES = {
    "owner",
    "admin",
    "manager",
    "accountant",
}


def require_business(user):
    if not user.business_id:
        raise ValidationError(
            "Your account requires a business."
        )


def require_hr_manager(user):
    require_business(user)

    if user.role not in HR_MANAGEMENT_ROLES:
        raise PermissionDenied(
            "You do not have permission to manage HR."
        )


def employee_queryset(user):
    require_business(user)

    qs = Employee.objects.filter(
        business_id=user.business_id,
    ).select_related(
        "branch",
        "department",
        "job_title",
        "user",
    )

    if user.role == "manager" and user.branch_id:
        qs = qs.filter(branch_id=user.branch_id)

    return qs


class HRDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        employees = employee_queryset(request.user)

        today = timezone.localdate()

        attendance = Attendance.objects.filter(
            business_id=request.user.business_id,
            date=today,
        )

        if request.user.role == "manager" and request.user.branch_id:
            attendance = attendance.filter(
                branch_id=request.user.branch_id
            )

        pending_leave = LeaveRequest.objects.filter(
            business_id=request.user.business_id,
            status="pending",
        )

        payroll = PayrollPeriod.objects.filter(
            business_id=request.user.business_id,
        )

        if request.user.role == "manager" and request.user.branch_id:
            pending_leave = pending_leave.filter(
                branch_id=request.user.branch_id
            )
            payroll = payroll.filter(
                Q(branch_id=request.user.branch_id)
                | Q(branch__isnull=True)
            )

        return Response(
            {
                "employees": employees.count(),
                "active_employees": employees.filter(
                    status="active"
                ).count(),
                "present_today": attendance.filter(
                    status__in=["present", "late"]
                ).count(),
                "absent_today": attendance.filter(
                    status="absent"
                ).count(),
                "pending_leave": pending_leave.count(),
                "draft_payrolls": payroll.filter(
                    status__in=["draft", "calculated"]
                ).count(),
                "payroll_total": str(
                    payroll.filter(
                        status__in=[
                            "calculated",
                            "approved",
                            "paid",
                        ]
                    ).aggregate(
                        total=Sum("entries__net_pay")
                    )["total"]
                    or 0
                ),
            }
        )


class DepartmentListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = Department.objects.filter(
            business_id=request.user.business_id,
        )

        if request.user.role == "manager" and request.user.branch_id:
            qs = qs.filter(
                Q(branch_id=request.user.branch_id)
                | Q(branch__isnull=True)
            )

        return Response(
            DepartmentSerializer(qs, many=True).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = DepartmentSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        branch = serializer.validated_data.get("branch")

        if (
            branch
            and branch.business_id
            != request.user.business_id
        ):
            raise ValidationError(
                "Branch does not belong to your business."
            )

        if (
            request.user.role == "manager"
            and branch
            and branch.id != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only create departments for their branch."
            )

        obj = serializer.save(
            business=request.user.business
        )

        return Response(
            DepartmentSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class JobTitleListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = JobTitle.objects.filter(
            business_id=request.user.business_id
        )

        return Response(
            JobTitleSerializer(qs, many=True).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = JobTitleSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        obj = serializer.save(
            business=request.user.business
        )

        return Response(
            JobTitleSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeeListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = employee_queryset(request.user)

        search = request.query_params.get(
            "search",
            "",
        ).strip()

        if search:
            qs = qs.filter(
                Q(employee_number__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(phone__icontains=search)
                | Q(email__icontains=search)
            )

        employee_status = request.query_params.get(
            "status"
        )

        if employee_status:
            qs = qs.filter(status=employee_status)

        return Response(
            EmployeeSerializer(qs[:250], many=True).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = EmployeeSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        branch = serializer.validated_data["branch"]

        if branch.business_id != request.user.business_id:
            raise ValidationError(
                "Branch does not belong to your business."
            )

        if (
            request.user.role == "manager"
            and branch.id != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only create employees in their branch."
            )

        department = serializer.validated_data.get(
            "department"
        )
        job_title = serializer.validated_data.get(
            "job_title"
        )
        user = serializer.validated_data.get("user")

        if (
            department
            and department.business_id
            != request.user.business_id
        ):
            raise ValidationError(
                "Department does not belong to your business."
            )

        if (
            job_title
            and job_title.business_id
            != request.user.business_id
        ):
            raise ValidationError(
                "Job title does not belong to your business."
            )

        if (
            user
            and user.business_id
            != request.user.business_id
        ):
            raise ValidationError(
                "User does not belong to your business."
            )

        obj = serializer.save(
            business=request.user.business
        )

        return Response(
            EmployeeSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeeDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, employee_id):
        require_hr_manager(request.user)

        obj = employee_queryset(request.user).filter(
            id=employee_id
        ).first()

        if not obj:
            raise ValidationError(
                "Employee not found."
            )

        return obj

    def get(self, request, employee_id):
        obj = self.get_object(
            request,
            employee_id,
        )

        return Response(
            EmployeeSerializer(obj).data
        )

    def patch(self, request, employee_id):
        obj = self.get_object(
            request,
            employee_id,
        )

        serializer = EmployeeSerializer(
            obj,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        branch = serializer.validated_data.get(
            "branch",
            obj.branch,
        )

        if branch.business_id != request.user.business_id:
            raise ValidationError(
                "Branch does not belong to your business."
            )

        if (
            request.user.role == "manager"
            and branch.id != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only manage employees in their branch."
            )

        updated = serializer.save()

        return Response(
            EmployeeSerializer(updated).data
        )


class AttendanceListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = Attendance.objects.filter(
            business_id=request.user.business_id
        ).select_related(
            "employee",
            "recorded_by",
        )

        if request.user.role == "manager" and request.user.branch_id:
            qs = qs.filter(
                branch_id=request.user.branch_id
            )

        date = request.query_params.get("date")

        if date:
            qs = qs.filter(date=date)

        employee_id = request.query_params.get(
            "employee"
        )

        if employee_id:
            qs = qs.filter(
                employee_id=employee_id
            )

        return Response(
            AttendanceSerializer(qs[:500], many=True).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = AttendanceSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        employee = serializer.validated_data[
            "employee"
        ]

        if employee.business_id != request.user.business_id:
            raise ValidationError(
                "Employee does not belong to your business."
            )

        if (
            request.user.role == "manager"
            and employee.branch_id
            != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only record attendance for their branch."
            )

        obj = serializer.save(
            business=request.user.business,
            branch=employee.branch,
            recorded_by=request.user,
        )

        return Response(
            AttendanceSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveTypeListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = LeaveType.objects.filter(
            business_id=request.user.business_id
        )

        return Response(
            LeaveTypeSerializer(qs, many=True).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = LeaveTypeSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        obj = serializer.save(
            business=request.user.business
        )

        return Response(
            LeaveTypeSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveRequestListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = LeaveRequest.objects.filter(
            business_id=request.user.business_id
        ).select_related(
            "employee",
            "leave_type",
            "reviewed_by",
        )

        if request.user.role == "manager" and request.user.branch_id:
            qs = qs.filter(
                branch_id=request.user.branch_id
            )

        leave_status = request.query_params.get(
            "status"
        )

        if leave_status:
            qs = qs.filter(status=leave_status)

        return Response(
            LeaveRequestSerializer(
                qs[:500],
                many=True,
            ).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = LeaveRequestSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        employee = serializer.validated_data[
            "employee"
        ]
        leave_type = serializer.validated_data[
            "leave_type"
        ]

        if employee.business_id != request.user.business_id:
            raise ValidationError(
                "Employee does not belong to your business."
            )

        if leave_type.business_id != request.user.business_id:
            raise ValidationError(
                "Leave type does not belong to your business."
            )

        if (
            request.user.role == "manager"
            and employee.branch_id
            != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only create leave requests for their branch."
            )

        obj = serializer.save(
            business=request.user.business,
            branch=employee.branch,
        )

        return Response(
            LeaveRequestSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveRequestReviewAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, request_id):
        require_hr_manager(request.user)

        serializer = LeaveReviewSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        leave = LeaveRequest.objects.filter(
            id=request_id,
            business_id=request.user.business_id,
        ).select_related("employee").first()

        if not leave:
            raise ValidationError(
                "Leave request not found."
            )

        if (
            request.user.role == "manager"
            and leave.branch_id
            != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only review leave for their branch."
            )

        if leave.status != "pending":
            raise ValidationError(
                "This leave request has already been reviewed."
            )

        leave.status = serializer.validated_data[
            "decision"
        ]
        leave.review_note = serializer.validated_data.get(
            "note",
            "",
        )
        leave.reviewed_by = request.user
        leave.reviewed_at = timezone.now()

        if leave.status == "approved":
            accrue_leave_balances(
                business=leave.business,
                as_of=leave.start_date,
            )
            balance, _ = LeaveBalance.objects.get_or_create(
                employee=leave.employee, leave_type=leave.leave_type, year=leave.start_date.year,
                defaults={"entitled": leave.leave_type.days_per_year, "accrued": 0},
            )
            if balance.available < leave.total_days:
                raise ValidationError(f"Insufficient leave balance. Available: {balance.available} day(s).")
            balance.taken += leave.total_days
            balance.save(update_fields=["taken"])

        leave.save(
            update_fields=[
                "status",
                "review_note",
                "reviewed_by",
                "reviewed_at",
            ]
        )

        return Response(
            LeaveRequestSerializer(leave).data
        )


class SalaryComponentListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = SalaryComponent.objects.filter(
            business_id=request.user.business_id
        ).select_related("employee")

        employee_id = request.query_params.get(
            "employee"
        )

        if employee_id:
            qs = qs.filter(
                employee_id=employee_id
            )

        if request.user.role == "manager" and request.user.branch_id:
            qs = qs.filter(
                employee__branch_id=request.user.branch_id
            )

        return Response(
            SalaryComponentSerializer(
                qs[:500],
                many=True,
            ).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = SalaryComponentSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        employee = serializer.validated_data[
            "employee"
        ]

        if employee.business_id != request.user.business_id:
            raise ValidationError(
                "Employee does not belong to your business."
            )

        if (
            request.user.role == "manager"
            and employee.branch_id
            != request.user.branch_id
        ):
            raise PermissionDenied(
                "Managers can only manage salary components for their branch."
            )

        obj = serializer.save(
            business=request.user.business
        )

        return Response(
            SalaryComponentSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


def validate_employee_scope(user, employee):
    if employee.business_id != user.business_id or (user.role == "manager" and employee.branch_id != user.branch_id):
        raise PermissionDenied("Employee does not belong to your HR scope.")


class LeaveBalanceListAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        require_hr_manager(request.user)
        qs = LeaveBalance.objects.filter(employee__business=request.user.business).select_related("employee", "leave_type")
        if request.user.role == "manager": qs = qs.filter(employee__branch_id=request.user.branch_id)
        return Response(LeaveBalanceSerializer(qs, many=True).data)


class LeaveAccrualAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        require_hr_manager(request.user)
        if request.user.role not in {"owner", "admin", "accountant"}:
            raise PermissionDenied("Only owners, admins or accountants can run leave accrual.")
        as_of = timezone.localdate()
        raw_date = request.data.get("as_of")
        if raw_date:
            try:
                as_of = timezone.datetime.strptime(raw_date, "%Y-%m-%d").date()
            except (TypeError, ValueError):
                raise ValidationError({"as_of": "Use YYYY-MM-DD."})
        updated = accrue_leave_balances(business=request.user.business, as_of=as_of)
        return Response({"detail": "Leave accrual completed.", "updated": updated, "as_of": as_of})


class WorkShiftListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        require_hr_manager(request.user)
        return Response(WorkShiftSerializer(WorkShift.objects.filter(business=request.user.business), many=True).data)
    def post(self, request):
        require_hr_manager(request.user)
        serializer = WorkShiftSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        obj = serializer.save(business=request.user.business)
        return Response(WorkShiftSerializer(obj).data, status=status.HTTP_201_CREATED)


class ShiftAssignmentListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        require_hr_manager(request.user)
        qs = ShiftAssignment.objects.filter(employee__business=request.user.business).select_related("employee", "shift")
        if request.user.role == "manager": qs = qs.filter(employee__branch_id=request.user.branch_id)
        return Response(ShiftAssignmentSerializer(qs[:500], many=True).data)
    def post(self, request):
        require_hr_manager(request.user)
        serializer = ShiftAssignmentSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        validate_employee_scope(request.user, serializer.validated_data["employee"])
        if serializer.validated_data["shift"].business_id != request.user.business_id: raise ValidationError("Shift does not belong to your business.")
        obj = serializer.save(); return Response(ShiftAssignmentSerializer(obj).data, status=status.HTTP_201_CREATED)


class EmployeeDocumentListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        require_hr_manager(request.user)
        qs = EmployeeDocument.objects.filter(employee__business=request.user.business).select_related("employee")
        if request.user.role == "manager": qs = qs.filter(employee__branch_id=request.user.branch_id)
        return Response(EmployeeDocumentSerializer(qs[:500], many=True, context={"request": request}).data)
    def post(self, request):
        require_hr_manager(request.user)
        serializer = EmployeeDocumentSerializer(data=request.data, context={"request": request}); serializer.is_valid(raise_exception=True)
        validate_employee_scope(request.user, serializer.validated_data["employee"])
        obj = serializer.save(); return Response(EmployeeDocumentSerializer(obj, context={"request": request}).data, status=status.HTTP_201_CREATED)


class DisciplinaryRecordListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        require_hr_manager(request.user)
        qs = DisciplinaryRecord.objects.filter(employee__business=request.user.business).select_related("employee")
        if request.user.role == "manager": qs = qs.filter(employee__branch_id=request.user.branch_id)
        return Response(DisciplinaryRecordSerializer(qs[:500], many=True).data)
    def post(self, request):
        require_hr_manager(request.user)
        serializer = DisciplinaryRecordSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        validate_employee_scope(request.user, serializer.validated_data["employee"])
        obj = serializer.save(); return Response(DisciplinaryRecordSerializer(obj).data, status=status.HTTP_201_CREATED)


class EmployeeLoanListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)
        qs = EmployeeLoan.objects.filter(employee__business=request.user.business).select_related("employee")
        if request.user.role == "manager":
            qs = qs.filter(employee__branch_id=request.user.branch_id)
        return Response(EmployeeLoanSerializer(qs, many=True).data)

    def post(self, request):
        require_hr_manager(request.user)
        serializer = EmployeeLoanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee = serializer.validated_data["employee"]
        if employee.business_id != request.user.business_id or (request.user.role == "manager" and employee.branch_id != request.user.branch_id):
            raise PermissionDenied("Employee does not belong to your payroll scope.")
        loan = serializer.save()
        return Response(EmployeeLoanSerializer(loan).data, status=status.HTTP_201_CREATED)


class PayrollListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)

        qs = PayrollPeriod.objects.filter(
            business_id=request.user.business_id
        ).select_related(
            "branch",
            "created_by",
            "approved_by",
        ).prefetch_related(
            "entries__employee"
        )

        if request.user.role == "manager":
            if not request.user.branch_id:
                raise PermissionDenied(
                    "Manager is not assigned to a branch."
                )

            qs = qs.filter(
                branch_id=request.user.branch_id
            )

        return Response(
            PayrollPeriodSerializer(
                qs[:100],
                many=True,
            ).data
        )

    def post(self, request):
        require_hr_manager(request.user)

        serializer = PayrollPeriodSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        branch = serializer.validated_data.get(
            "branch"
        )

        if (
            branch
            and branch.business_id
            != request.user.business_id
        ):
            raise ValidationError(
                "Branch does not belong to your business."
            )

        if request.user.role == "manager":
            if not branch or branch.id != request.user.branch_id:
                raise PermissionDenied(
                    "Managers must create payroll for their branch."
                )

        obj = serializer.save(
            business=request.user.business,
            created_by=request.user,
        )

        return Response(
            PayrollPeriodSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class PayrollDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, payroll_id):
        require_hr_manager(request.user)

        qs = PayrollPeriod.objects.filter(
            id=payroll_id,
            business_id=request.user.business_id,
        ).prefetch_related(
            "entries__employee"
        )

        if request.user.role == "manager":
            if not request.user.branch_id:
                raise PermissionDenied(
                    "Manager is not assigned to a branch."
                )

            qs = qs.filter(
                branch_id=request.user.branch_id
            )

        payroll = qs.first()

        if not payroll:
            raise ValidationError(
                "Payroll not found."
            )

        return Response(
            PayrollPeriodSerializer(payroll).data
        )


class PayrollCalculateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, payroll_id):
        require_hr_manager(request.user)

        payroll = PayrollPeriod.objects.filter(
            id=payroll_id,
            business_id=request.user.business_id,
        ).first()

        if not payroll:
            raise ValidationError(
                "Payroll not found."
            )

        if request.user.role == "manager":
            if not request.user.branch_id:
                raise PermissionDenied(
                    "Manager is not assigned to a branch."
                )

            if payroll.branch_id != request.user.branch_id:
                raise PermissionDenied(
                    "Managers can only calculate payroll for their branch."
                )

        try:
            calculate_payroll_period(
                payroll=payroll
            )
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.messages
            )

        payroll.refresh_from_db()

        return Response(
            PayrollPeriodSerializer(payroll).data
        )


class PayrollApproveAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, payroll_id):
        require_hr_manager(request.user)

        payroll = PayrollPeriod.objects.filter(
            id=payroll_id,
            business_id=request.user.business_id,
        ).first()

        if not payroll:
            raise ValidationError(
                "Payroll not found."
            )

        if request.user.role == "manager":
            if not request.user.branch_id:
                raise PermissionDenied(
                    "Manager is not assigned to a branch."
                )

            if payroll.branch_id != request.user.branch_id:
                raise PermissionDenied(
                    "Managers can only approve payroll for their branch."
                )

        try:
            approve_payroll_period(
                payroll=payroll,
                user=request.user,
            )
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.messages
            )

        payroll.refresh_from_db()

        return Response(
            PayrollPeriodSerializer(payroll).data
        )


class PayrollMarkPaidAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, payroll_id):
        require_hr_manager(request.user)

        payroll = PayrollPeriod.objects.filter(
            id=payroll_id,
            business_id=request.user.business_id,
        ).first()

        if not payroll:
            raise ValidationError(
                "Payroll not found."
            )

        if request.user.role == "manager":
            if not request.user.branch_id:
                raise PermissionDenied(
                    "Manager is not assigned to a branch."
                )

            if payroll.branch_id != request.user.branch_id:
                raise PermissionDenied(
                    "Managers can only mark payroll paid for their branch."
                )

        try:
            mark_payroll_paid(
                payroll=payroll,
                user=request.user,
            )
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.messages
            )

        payroll.refresh_from_db()

        return Response(
            PayrollPeriodSerializer(payroll).data
        )


def scoped_payroll(user, payroll_id):
    payroll = PayrollPeriod.objects.filter(id=payroll_id, business_id=user.business_id).prefetch_related("entries__employee").first()
    if not payroll or (user.role == "manager" and payroll.branch_id != user.branch_id):
        raise ValidationError("Payroll not found.")
    return payroll


class PayrollStatutoryConfigurationAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_hr_manager(request.user)
        rows = PayrollStatutoryConfiguration.objects.filter(business=request.user.business)
        return Response(PayrollStatutoryConfigurationSerializer(rows, many=True).data)

    def post(self, request):
        require_hr_manager(request.user)
        if request.user.role not in {"owner", "admin", "accountant"}:
            raise PermissionDenied("Only owners, admins or accountants can configure statutory rates.")
        serializer = PayrollStatutoryConfigurationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        config = serializer.save(business=request.user.business)
        return Response(PayrollStatutoryConfigurationSerializer(config).data, status=status.HTTP_201_CREATED)


class PayrollLockAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, payroll_id):
        require_hr_manager(request.user)
        try:
            payroll = lock_payroll_period(payroll=scoped_payroll(request.user, payroll_id), user=request.user)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(PayrollPeriodSerializer(payroll).data)


class PayrollReverseAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, payroll_id):
        require_hr_manager(request.user)
        try:
            payroll = reverse_payroll_period(payroll=scoped_payroll(request.user, payroll_id), user=request.user, reason=str(request.data.get("reason", "")))
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(PayrollPeriodSerializer(payroll).data)


class PayrollStatutoryExportAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, payroll_id):
        require_hr_manager(request.user)
        payroll = scoped_payroll(request.user, payroll_id)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="payroll-{payroll.id}-statutory.csv"'
        writer = csv.writer(response)
        writer.writerow(["Employee No", "Employee", "KRA PIN", "NSSF No", "SHIF No", "Taxable Pay", "Allowable Deductions", "Insurance Relief", "PAYE", "SHIF", "NSSF Tier I Employee", "NSSF Tier II Employee", "NSSF Employee Total", "NSSF Tier I Employer", "NSSF Tier II Employer", "NSSF Employer Total", "Housing Levy Employee", "Housing Levy Employer"])
        for entry in payroll.entries.all():
            employee = entry.employee
            writer.writerow([employee.employee_number, employee.full_name, employee.kra_pin, employee.nssf_number, employee.shif_number, entry.taxable_pay, entry.allowable_deductions, entry.insurance_relief, entry.paye, entry.shif, entry.nssf_tier_i_employee, entry.nssf_tier_ii_employee, entry.nssf_employee, entry.nssf_tier_i_employer, entry.nssf_tier_ii_employer, entry.nssf_employer, entry.housing_levy_employee, entry.housing_levy_employer])
        return response


class PayslipPDFAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, payroll_id, entry_id):
        require_hr_manager(request.user)
        payroll = scoped_payroll(request.user, payroll_id)
        entry = payroll.entries.filter(id=entry_id).select_related("employee").first()
        if not entry:
            raise ValidationError("Payroll entry not found.")
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4)
        employee, y = entry.employee, 800
        pdf.setTitle(f"Payslip {payroll.name} - {employee.full_name}")
        pdf.setFont("Helvetica-Bold", 16); pdf.drawString(50, y, payroll.business.name); y -= 26
        pdf.setFont("Helvetica-Bold", 13); pdf.drawString(50, y, f"Payslip: {payroll.name}"); y -= 30
        pdf.setFont("Helvetica", 10)
        for label, value in [("Employee", f"{employee.employee_number} - {employee.full_name}"), ("Period", f"{payroll.start_date} to {payroll.end_date}"), ("Basic salary", entry.basic_salary), ("Allowances & benefits", entry.allowances), ("Commission", entry.commission), ("Overtime", entry.overtime), ("Gross pay", entry.gross_pay), ("Allowable tax deductions", entry.allowable_deductions), ("Taxable pay", entry.taxable_pay), ("Insurance relief", entry.insurance_relief), ("PAYE", entry.paye), ("SHIF", entry.shif), ("NSSF Tier I", entry.nssf_tier_i_employee), ("NSSF Tier II", entry.nssf_tier_ii_employee), ("Housing Levy", entry.housing_levy_employee), ("Other deductions", entry.deductions), ("NET PAY", entry.net_pay)]:
            pdf.drawString(50, y, str(label)); pdf.drawRightString(540, y, f"KES {value}"); y -= 22
        pdf.drawString(50, 80, "System-generated payslip")
        pdf.showPage(); pdf.save(); buffer.seek(0)
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="payslip-{employee.employee_number}-{payroll.id}.pdf"'
        return response


class PayrollP9ExportAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        require_hr_manager(request.user)
        year = int(request.query_params.get("year", timezone.localdate().year))
        entries = PayrollPeriod.objects.filter(
            business=request.user.business,
            end_date__year=year,
            status__in=["paid", "locked"],
        ).values(
            "end_date__month",
            "entries__employee__employee_number",
            "entries__employee__first_name",
            "entries__employee__last_name",
            "entries__employee__kra_pin",
        ).annotate(
            gross=Sum("entries__gross_pay"),
            deductions=Sum("entries__allowable_deductions"),
            taxable=Sum("entries__taxable_pay"),
            personal_relief=Sum("entries__personal_relief"),
            insurance_relief=Sum("entries__insurance_relief"),
            paye=Sum("entries__paye"),
        ).order_by("entries__employee__employee_number", "end_date__month")
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="P9-detail-{year}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Year", "Month", "Employee No", "Employee", "KRA PIN", "Gross Pay", "Allowable Deductions", "Taxable Pay", "Personal Relief", "Insurance Relief", "PAYE Deducted"])
        for row in entries:
            writer.writerow([year, row["end_date__month"], row["entries__employee__employee_number"], f'{row["entries__employee__first_name"]} {row["entries__employee__last_name"]}', row["entries__employee__kra_pin"], row["gross"], row["deductions"], row["taxable"], row["personal_relief"], row["insurance_relief"], row["paye"]])
        return response
