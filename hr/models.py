from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Department(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="hr_departments",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.CASCADE,
        related_name="hr_departments",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "branch", "name"],
                name="hr_unique_department",
            )
        ]

    def __str__(self):
        return self.name


class JobTitle(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="hr_job_titles",
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="hr_unique_job_title",
            )
        ]

    def __str__(self):
        return self.name


class Employee(models.Model):
    EMPLOYMENT_TYPES = [
        ("permanent", "Permanent"),
        ("contract", "Contract"),
        ("part_time", "Part Time"),
        ("casual", "Casual"),
        ("intern", "Intern"),
    ]

    STATUS_CHOICES = [
        ("active", "Active"),
        ("inactive", "Inactive"),
        ("suspended", "Suspended"),
        ("terminated", "Terminated"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="employees",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="employees",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="employee_profile",
        null=True,
        blank=True,
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        related_name="employees",
        null=True,
        blank=True,
    )
    job_title = models.ForeignKey(
        JobTitle,
        on_delete=models.SET_NULL,
        related_name="employees",
        null=True,
        blank=True,
    )

    employee_number = models.CharField(max_length=40)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=30, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    national_id = models.CharField(max_length=50, blank=True, default="")
    kra_pin = models.CharField(max_length=30, blank=True, default="")
    nssf_number = models.CharField(max_length=30, blank=True, default="")
    shif_number = models.CharField(max_length=30, blank=True, default="")

    # Monthly employee tax declarations. These values are deliberately stored
    # separately from salary components because they are statutory deductions
    # and reliefs that require supporting documentation and an audit trail.
    is_tax_resident = models.BooleanField(default=True)
    has_disability_exemption = models.BooleanField(default=False)
    disability_exemption_amount = models.DecimalField(
        max_digits=14, decimal_places=2, default=0
    )
    insurance_premium = models.DecimalField(
        max_digits=14, decimal_places=2, default=0
    )
    mortgage_interest = models.DecimalField(
        max_digits=14, decimal_places=2, default=0
    )
    pension_contribution = models.DecimalField(
        max_digits=14, decimal_places=2, default=0
    )
    post_retirement_medical_contribution = models.DecimalField(
        max_digits=14, decimal_places=2, default=0
    )

    employment_type = models.CharField(
        max_length=20,
        choices=EMPLOYMENT_TYPES,
        default="permanent",
    )
    hire_date = models.DateField()
    termination_date = models.DateField(null=True, blank=True)

    basic_salary = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="active",
        db_index=True,
    )

    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["first_name", "last_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "employee_number"],
                name="hr_unique_employee_number",
            )
        ]
        indexes = [
            models.Index(
                fields=["business", "branch", "status"],
                name="hr_employee_scope_idx",
            )
        ]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def clean(self):
        super().clean()

        if self.branch_id and self.business_id:
            if self.branch.business_id != self.business_id:
                raise ValidationError(
                    {"branch": "Branch must belong to the employee business."}
                )

        if self.department_id:
            if self.department.business_id != self.business_id:
                raise ValidationError(
                    {"department": "Department must belong to the employee business."}
                )

        if self.job_title_id:
            if self.job_title.business_id != self.business_id:
                raise ValidationError(
                    {"job_title": "Job title must belong to the employee business."}
                )

        if self.basic_salary < Decimal("0.00"):
            raise ValidationError(
                {"basic_salary": "Basic salary cannot be negative."}
            )

    def __str__(self):
        return f"{self.employee_number} - {self.full_name}"


class Attendance(models.Model):
    STATUS_CHOICES = [
        ("present", "Present"),
        ("late", "Late"),
        ("absent", "Absent"),
        ("leave", "On Leave"),
        ("off", "Off Day"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="hr_attendance",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="hr_attendance",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )

    date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="present",
    )
    clock_in = models.TimeField(null=True, blank=True)
    clock_out = models.TimeField(null=True, blank=True)
    overtime_hours = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=0,
    )
    notes = models.CharField(max_length=500, blank=True, default="")

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_recorded",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "employee__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "date"],
                name="hr_unique_employee_attendance_date",
            )
        ]
        indexes = [
            models.Index(
                fields=["business", "branch", "date"],
                name="hr_attendance_scope_idx",
            )
        ]

    def __str__(self):
        return f"{self.employee.full_name} - {self.date}"


class LeaveType(models.Model):
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="hr_leave_types",
    )
    name = models.CharField(max_length=100)
    days_per_year = models.PositiveIntegerField(default=0)
    is_paid = models.BooleanField(default=True)
    requires_approval = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"],
                name="hr_unique_leave_type",
            )
        ]

    def __str__(self):
        return self.name


class LeaveRequest(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("cancelled", "Cancelled"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="hr_leave_requests",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="hr_leave_requests",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="leave_requests",
    )
    leave_type = models.ForeignKey(
        LeaveType,
        on_delete=models.PROTECT,
        related_name="requests",
    )

    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True, default="")

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        db_index=True,
    )

    requested_at = models.DateTimeField(auto_now_add=True)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leave_requests_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["-requested_at"]

    @property
    def total_days(self):
        return (self.end_date - self.start_date).days + 1

    def clean(self):
        super().clean()

        if self.end_date < self.start_date:
            raise ValidationError(
                {"end_date": "End date cannot be before start date."}
            )

    def __str__(self):
        return f"{self.employee.full_name} - {self.leave_type.name}"


class SalaryComponent(models.Model):
    COMPONENT_TYPES = [
        ("allowance", "Allowance"),
        ("benefit", "Taxable Benefit"),
        ("deduction", "Deduction"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="hr_salary_components",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="salary_components",
    )

    name = models.CharField(max_length=120)
    component_type = models.CharField(
        max_length=20,
        choices=COMPONENT_TYPES,
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    is_recurring = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    is_taxable = models.BooleanField(default=True)
    is_pensionable = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["component_type", "name"]

    def __str__(self):
        return f"{self.employee.full_name} - {self.name}"


class PayrollPeriod(models.Model):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("calculated", "Calculated"),
        ("approved", "Approved"),
        ("paid", "Paid"),
        ("locked", "Locked"),
        ("reversed", "Reversed"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="payroll_periods",
    )
    branch = models.ForeignKey(
        "businesses.Branch",
        on_delete=models.PROTECT,
        related_name="payroll_periods",
        null=True,
        blank=True,
    )

    name = models.CharField(max_length=100)
    start_date = models.DateField()
    end_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft",
        db_index=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="payroll_periods_created",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payroll_periods_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="payroll_periods_locked")
    locked_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="payroll_periods_reversed")
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True, default="")
    journal_entry = models.ForeignKey("accounting.JournalEntry", on_delete=models.PROTECT, null=True, blank=True, related_name="payroll_periods")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "branch", "start_date", "end_date"],
                name="hr_unique_payroll_period",
            )
        ]

    def clean(self):
        super().clean()

        if self.end_date < self.start_date:
            raise ValidationError(
                {"end_date": "End date cannot be before start date."}
            )

    def __str__(self):
        return self.name


class PayrollEntry(models.Model):
    payroll = models.ForeignKey(
        PayrollPeriod,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        related_name="payroll_entries",
    )

    basic_salary = models.DecimalField(max_digits=14, decimal_places=2)
    allowances = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    deductions = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    commission = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    overtime = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    gross_pay = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    net_pay = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )
    taxable_pay = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    paye = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    shif = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    nssf_employee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    nssf_employer = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    nssf_tier_i_employee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    nssf_tier_ii_employee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    nssf_tier_i_employer = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    nssf_tier_ii_employer = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    housing_levy_employee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    housing_levy_employer = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    allowable_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    personal_relief = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    insurance_relief = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    employer_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    statutory_snapshot = models.JSONField(default=dict, blank=True)

    payment_reference = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )
    is_paid = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["employee__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["payroll", "employee"],
                name="hr_unique_payroll_employee",
            )
        ]

    def __str__(self):
        return f"{self.payroll.name} - {self.employee.full_name}"


class PayrollStatutoryConfiguration(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="payroll_statutory_configurations")
    name = models.CharField(max_length=120)
    effective_from = models.DateField(db_index=True)
    effective_to = models.DateField(null=True, blank=True)
    paye_bands = models.JSONField(default=list)
    personal_relief = models.DecimalField(max_digits=14, decimal_places=2, default=2400)
    shif_rate = models.DecimalField(max_digits=8, decimal_places=6, default=Decimal("0.0275"))
    shif_minimum = models.DecimalField(max_digits=14, decimal_places=2, default=300)
    nssf_employee_rate = models.DecimalField(max_digits=8, decimal_places=6, default=Decimal("0.06"))
    nssf_employer_rate = models.DecimalField(max_digits=8, decimal_places=6, default=Decimal("0.06"))
    nssf_lower_earnings_limit = models.DecimalField(max_digits=14, decimal_places=2, default=9000)
    nssf_upper_earnings_limit = models.DecimalField(max_digits=14, decimal_places=2, default=108000)
    housing_levy_employee_rate = models.DecimalField(max_digits=8, decimal_places=6, default=Decimal("0.015"))
    housing_levy_employer_rate = models.DecimalField(max_digits=8, decimal_places=6, default=Decimal("0.015"))
    overtime_multiplier = models.DecimalField(max_digits=6, decimal_places=3, default=Decimal("1.5"))
    monthly_hours = models.DecimalField(max_digits=8, decimal_places=2, default=225)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from"]
        constraints = [models.UniqueConstraint(fields=["business", "effective_from"], name="hr_unique_statutory_effective_date")]


class EmployeeLoan(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="loans")
    description = models.CharField(max_length=160)
    principal = models.DecimalField(max_digits=14, decimal_places=2)
    balance = models.DecimalField(max_digits=14, decimal_places=2)
    monthly_installment = models.DecimalField(max_digits=14, decimal_places=2)
    issued_on = models.DateField()
    status = models.CharField(max_length=20, choices=[("active", "Active"), ("paid", "Paid"), ("cancelled", "Cancelled")], default="active")
    created_at = models.DateTimeField(auto_now_add=True)


class LoanRepayment(models.Model):
    loan = models.ForeignKey(EmployeeLoan, on_delete=models.PROTECT, related_name="repayments")
    payroll_entry = models.ForeignKey(PayrollEntry, on_delete=models.PROTECT, related_name="loan_repayments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    paid_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["loan", "payroll_entry"], name="hr_unique_loan_payroll_repayment")]


class LeaveBalance(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_balances")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.CASCADE, related_name="balances")
    year = models.PositiveIntegerField()
    entitled = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    accrued = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    taken = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    carried_forward = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "leave_type", "year"], name="hr_unique_leave_balance")]

    @property
    def available(self):
        return self.accrued + self.carried_forward - self.taken


class WorkShift(models.Model):
    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="work_shifts")
    name = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_minutes = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)


class ShiftAssignment(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="shift_assignments")
    shift = models.ForeignKey(WorkShift, on_delete=models.PROTECT, related_name="assignments")
    date = models.DateField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="hr_unique_employee_shift_date")]


class EmployeeDocument(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=80)
    title = models.CharField(max_length=160)
    file = models.FileField(upload_to="hr/employee-documents/%Y/%m/")
    expires_on = models.DateField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)


class DisciplinaryRecord(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="disciplinary_records")
    incident_date = models.DateField()
    category = models.CharField(max_length=80)
    description = models.TextField()
    action_taken = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=[("open", "Open"), ("closed", "Closed"), ("appealed", "Appealed")], default="open")
    created_at = models.DateTimeField(auto_now_add=True)
