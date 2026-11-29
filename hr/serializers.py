from rest_framework import serializers

from .models import (
    Attendance,
    Department,
    Employee,
    EmployeeLoan,
    EmployeeDocument,
    DisciplinaryRecord,
    LeaveBalance,
    ShiftAssignment,
    WorkShift,
    JobTitle,
    LeaveRequest,
    LeaveType,
    PayrollEntry,
    PayrollPeriod,
    PayrollStatutoryConfiguration,
    SalaryComponent,
)


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = [
            "id",
            "branch",
            "name",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class JobTitleSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobTitle
        fields = [
            "id",
            "name",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class EmployeeSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    department_name = serializers.CharField(
        source="department.name",
        read_only=True,
        allow_null=True,
    )
    job_title_name = serializers.CharField(
        source="job_title.name",
        read_only=True,
        allow_null=True,
    )
    branch_name = serializers.CharField(
        source="branch.name",
        read_only=True,
    )

    class Meta:
        model = Employee
        fields = [
            "id",
            "branch",
            "branch_name",
            "user",
            "department",
            "department_name",
            "job_title",
            "job_title_name",
            "employee_number",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "email",
            "national_id",
            "kra_pin",
            "nssf_number",
            "shif_number",
            "is_tax_resident",
            "has_disability_exemption",
            "disability_exemption_amount",
            "insurance_premium",
            "mortgage_interest",
            "pension_contribution",
            "post_retirement_medical_contribution",
            "employment_type",
            "hire_date",
            "termination_date",
            "basic_salary",
            "status",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "full_name",
            "branch_name",
            "department_name",
            "job_title_name",
            "created_at",
            "updated_at",
        ]

    def validate_basic_salary(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Basic salary cannot be negative."
            )
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        monetary_declarations = [
            "disability_exemption_amount",
            "insurance_premium",
            "mortgage_interest",
            "pension_contribution",
            "post_retirement_medical_contribution",
        ]
        errors = {
            field: "Amount cannot be negative."
            for field in monetary_declarations
            if attrs.get(field, 0) < 0
        }
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class AttendanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(
        source="employee.full_name",
        read_only=True,
    )

    class Meta:
        model = Attendance
        fields = [
            "id",
            "employee",
            "employee_name",
            "date",
            "status",
            "clock_in",
            "clock_out",
            "overtime_hours",
            "notes",
            "recorded_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "recorded_by",
            "created_at",
            "updated_at",
        ]


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = [
            "id",
            "name",
            "days_per_year",
            "is_paid",
            "requires_approval",
            "is_active",
        ]


class LeaveRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(
        source="employee.full_name",
        read_only=True,
    )
    leave_type_name = serializers.CharField(
        source="leave_type.name",
        read_only=True,
    )
    total_days = serializers.IntegerField(read_only=True)
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.username",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = LeaveRequest
        fields = [
            "id",
            "employee",
            "employee_name",
            "leave_type",
            "leave_type_name",
            "start_date",
            "end_date",
            "total_days",
            "reason",
            "status",
            "requested_at",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "review_note",
        ]
        read_only_fields = [
            "status",
            "requested_at",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
        ]

    def validate(self, attrs):
        start = attrs.get("start_date")
        end = attrs.get("end_date")

        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "End date cannot be before start date."}
            )

        return attrs


class LeaveReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=["approved", "rejected"]
    )
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
    )


class SalaryComponentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(
        source="employee.full_name",
        read_only=True,
    )

    class Meta:
        model = SalaryComponent
        fields = [
            "id",
            "employee",
            "employee_name",
            "name",
            "component_type",
            "amount",
            "is_recurring",
            "is_active",
            "is_taxable",
            "is_pensionable",
            "created_at",
        ]
        read_only_fields = ["created_at"]


class PayrollEntrySerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(
        source="employee.full_name",
        read_only=True,
    )
    employee_number = serializers.CharField(
        source="employee.employee_number",
        read_only=True,
    )

    class Meta:
        model = PayrollEntry
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_number",
            "basic_salary",
            "allowances",
            "deductions",
            "commission",
            "overtime",
            "gross_pay",
            "taxable_pay",
            "paye",
            "shif",
            "nssf_employee",
            "nssf_employer",
            "nssf_tier_i_employee",
            "nssf_tier_ii_employee",
            "nssf_tier_i_employer",
            "nssf_tier_ii_employer",
            "housing_levy_employee",
            "housing_levy_employer",
            "allowable_deductions",
            "personal_relief",
            "insurance_relief",
            "employer_cost",
            "statutory_snapshot",
            "net_pay",
            "payment_reference",
            "is_paid",
        ]


class PayrollPeriodSerializer(serializers.ModelSerializer):
    entries = PayrollEntrySerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = PayrollPeriod
        fields = [
            "id",
            "branch",
            "name",
            "start_date",
            "end_date",
            "status",
            "created_by",
            "approved_by",
            "approved_at",
            "paid_at",
            "locked_by",
            "locked_at",
            "reversed_by",
            "reversed_at",
            "reversal_reason",
            "journal_entry",
            "created_at",
            "updated_at",
            "entries",
        ]
        read_only_fields = [
            "status",
            "created_by",
            "approved_by",
            "approved_at",
            "paid_at",
            "locked_by",
            "locked_at",
            "reversed_by",
            "reversed_at",
            "reversal_reason",
            "journal_entry",
            "created_at",
            "updated_at",
            "entries",
        ]


class PayrollStatutoryConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayrollStatutoryConfiguration
        exclude = ["business"]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if end and start and end < start:
            raise serializers.ValidationError("Effective-to cannot precede effective-from.")
        bands = attrs.get("paye_bands", getattr(self.instance, "paye_bands", []))
        if not bands or any("rate" not in band for band in bands):
            raise serializers.ValidationError("PAYE bands require a rate and optional limit.")
        return attrs


class EmployeeLoanSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    class Meta:
        model = EmployeeLoan
        fields = ["id", "employee", "employee_name", "description", "principal", "balance", "monthly_installment", "issued_on", "status", "created_at"]
        read_only_fields = ["balance", "status", "created_at"]

    def create(self, validated_data):
        validated_data["balance"] = validated_data["principal"]
        return super().create(validated_data)

    def validate(self, attrs):
        if attrs.get("principal", 0) <= 0 or attrs.get("monthly_installment", 0) <= 0:
            raise serializers.ValidationError("Principal and monthly installment must be greater than zero.")
        return attrs


class LeaveBalanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    available = serializers.DecimalField(max_digits=7, decimal_places=2, read_only=True)
    class Meta:
        model = LeaveBalance
        fields = ["id", "employee", "employee_name", "leave_type", "leave_type_name", "year", "entitled", "accrued", "taken", "carried_forward", "available"]


class WorkShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkShift
        exclude = ["business"]


class ShiftAssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    shift_name = serializers.CharField(source="shift.name", read_only=True)
    class Meta:
        model = ShiftAssignment
        fields = ["id", "employee", "employee_name", "shift", "shift_name", "date"]


class EmployeeDocumentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    class Meta:
        model = EmployeeDocument
        fields = ["id", "employee", "employee_name", "document_type", "title", "file", "expires_on", "uploaded_at"]
        read_only_fields = ["uploaded_at"]


class DisciplinaryRecordSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    class Meta:
        model = DisciplinaryRecord
        fields = ["id", "employee", "employee_name", "incident_date", "category", "description", "action_taken", "status", "created_at"]
        read_only_fields = ["created_at"]
