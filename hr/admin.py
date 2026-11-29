from django.contrib import admin

from .models import (
    Attendance,
    Department,
    Employee,
    JobTitle,
    LeaveRequest,
    LeaveType,
    PayrollEntry,
    PayrollPeriod,
    SalaryComponent,
)


admin.site.register(Department)
admin.site.register(JobTitle)
admin.site.register(Employee)
admin.site.register(Attendance)
admin.site.register(LeaveType)
admin.site.register(LeaveRequest)
admin.site.register(SalaryComponent)
admin.site.register(PayrollPeriod)
admin.site.register(PayrollEntry)
