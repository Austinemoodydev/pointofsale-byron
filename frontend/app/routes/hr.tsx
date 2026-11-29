import { useCallback, useEffect, useMemo, useState } from "react";


import { api } from "../lib/api";
import { useConfirm } from "../components/ui/ConfirmDialog";
type Tab =
  | "dashboard"
  | "employees"
  | "attendance"
  | "leave"
  | "workforce"
  | "payroll";


type DashboardData = {
  employees: number;
  active_employees: number;
  present_today: number;
  absent_today: number;
  pending_leave: number;
  draft_payrolls: number;
  payroll_total: string;
};


type Department = {
  id: number;
  branch: number | null;
  name: string;
  description: string;
  is_active: boolean;
};


type JobTitle = {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
};


type Employee = {
  id: number;
  branch: number;
  branch_name: string;
  department: number | null;
  department_name: string | null;
  job_title: number | null;
  job_title_name: string | null;
  employee_number: string;
  first_name: string;
  last_name: string;
  full_name: string;
  phone: string;
  email: string;
  national_id: string;
  kra_pin: string;
  nssf_number: string;
  shif_number: string;
  is_tax_resident: boolean;
  has_disability_exemption: boolean;
  disability_exemption_amount: string;
  insurance_premium: string;
  mortgage_interest: string;
  pension_contribution: string;
  post_retirement_medical_contribution: string;
  employment_type: string;
  hire_date: string;
  termination_date: string | null;
  basic_salary: string;
  status: string;
  notes: string;
};


type Attendance = {
  id: number;
  employee: number;
  employee_name: string;
  date: string;
  status: string;
  clock_in: string | null;
  clock_out: string | null;
  overtime_hours: string;
  notes: string;
};


type LeaveType = {
  id: number;
  name: string;
  days_per_year: number;
  is_paid: boolean;
  requires_approval: boolean;
  is_active: boolean;
};


type LeaveRequest = {
  id: number;
  employee: number;
  employee_name: string;
  leave_type: number;
  leave_type_name: string;
  start_date: string;
  end_date: string;
  total_days: number;
  reason: string;
  status: string;
  review_note: string;
};


type PayrollEntry = {
  id: number;
  employee: number;
  employee_name: string;
  employee_number: string;
  basic_salary: string;
  allowances: string;
  deductions: string;
  commission: string;
  overtime: string;
  gross_pay: string;
  taxable_pay: string;
  paye: string;
  shif: string;
  nssf_employee: string;
  nssf_employer: string;
  nssf_tier_i_employee: string;
  nssf_tier_ii_employee: string;
  allowable_deductions: string;
  personal_relief: string;
  insurance_relief: string;
  housing_levy_employee: string;
  housing_levy_employer: string;
  employer_cost: string;
  net_pay: string;
  payment_reference: string;
  is_paid: boolean;
};

type StatutoryConfig = {
  id: number; name: string; effective_from: string; effective_to: string | null;
  paye_bands: Array<{ limit: string | null; rate: string }>;
  personal_relief: string; shif_rate: string; shif_minimum: string;
  nssf_employee_rate: string; nssf_employer_rate: string;
  nssf_lower_earnings_limit: string; nssf_upper_earnings_limit: string;
  housing_levy_employee_rate: string; housing_levy_employer_rate: string;
  overtime_multiplier: string; monthly_hours: string; is_active: boolean;
};
type SalaryComponent = { id:number; employee:number; employee_name:string; name:string; component_type:string; amount:string; is_taxable:boolean; is_pensionable:boolean; is_active:boolean };
type EmployeeLoan = { id:number; employee:number; employee_name:string; description:string; principal:string; balance:string; monthly_installment:string; issued_on:string; status:string };
type WorkShift = { id:number; name:string; start_time:string; end_time:string; break_minutes:number; is_active:boolean };
type ShiftAssignment = { id:number; employee:number; employee_name:string; shift:number; shift_name:string; date:string };
type LeaveBalance = { id:number; employee_name:string; leave_type_name:string; year:number; available:string };
type DisciplinaryRecord = { id:number; employee_name:string; incident_date:string; category:string; description:string; action_taken:string; status:string };
type EmployeeDocument = { id:number; employee:number; employee_name:string; document_type:string; title:string; file:string; expires_on:string|null; uploaded_at:string };


type Payroll = {
  id: number;
  branch: number | null;
  name: string;
  start_date: string;
  end_date: string;
  status: string;
  entries: PayrollEntry[];
};


const API_BASE = "/hr";


async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (
    options.method || "GET"
  ).toLowerCase();

  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (options.headers) {
    new Headers(options.headers).forEach(
      (value, key) => {
        headers[key] = value;
      },
    );
  }

  let data: unknown = undefined;

  if (options.body !== undefined && options.body !== null) {
    if (typeof options.body === "string") {
      try {
        data = JSON.parse(options.body);
      } catch {
        data = options.body;
      }
    } else {
      data = options.body;
    }
  }

  const response = await api.request<T>({
    url: `${API_BASE}${path}`,
    method,
    headers,
    data,
  });

  return response.data;
}

function money(value: string | number | null | undefined) {
  const number = Number(value || 0);

  return new Intl.NumberFormat("en-KE", {
    style: "currency",
    currency: "KES",
    minimumFractionDigits: 2,
  }).format(number);
}


function today() {
  return new Date().toISOString().slice(0, 10);
}


function Card({
  title,
  value,
  subtitle,
}: {
  title: string;
  value: string | number;
  subtitle?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="text-sm font-medium text-slate-500">
        {title}
      </div>

      <div className="mt-2 text-2xl font-bold text-slate-900">
        {value}
      </div>

      {subtitle ? (
        <div className="mt-1 text-xs text-slate-500">
          {subtitle}
        </div>
      ) : null}
    </div>
  );
}


function EmptyState({ text }: { text: string }) {
  return (
    <div className="py-12 text-center text-sm text-slate-500">
      {text}
    </div>
  );
}

export default function HRPage() {
  const confirm = useConfirm();
  const [tab, setTab] = useState<Tab>("dashboard");

  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [dashboard, setDashboard] =
    useState<DashboardData | null>(null);

  const [employees, setEmployees] = useState<Employee[]>([]);
  const [departments, setDepartments] =
    useState<Department[]>([]);
  const [jobTitles, setJobTitles] =
    useState<JobTitle[]>([]);
  const [attendance, setAttendance] =
    useState<Attendance[]>([]);
  const [leaveTypes, setLeaveTypes] =
    useState<LeaveType[]>([]);
  const [leaveRequests, setLeaveRequests] =
    useState<LeaveRequest[]>([]);
  const [payrolls, setPayrolls] =
    useState<Payroll[]>([]);
  const [statutoryConfigs, setStatutoryConfigs] = useState<StatutoryConfig[]>([]);
  const [salaryComponents, setSalaryComponents] = useState<SalaryComponent[]>([]);
  const [employeeLoans, setEmployeeLoans] = useState<EmployeeLoan[]>([]);
  const [workShifts,setWorkShifts]=useState<WorkShift[]>([]); const [shiftAssignments,setShiftAssignments]=useState<ShiftAssignment[]>([]);
  const [leaveBalances,setLeaveBalances]=useState<LeaveBalance[]>([]); const [disciplinaryRecords,setDisciplinaryRecords]=useState<DisciplinaryRecord[]>([]);
  const [employeeDocuments,setEmployeeDocuments]=useState<EmployeeDocument[]>([]);

  const [employeeSearch, setEmployeeSearch] =
    useState("");

  const [showEmployeeForm, setShowEmployeeForm] =
    useState(false);

  const [employeeForm, setEmployeeForm] = useState({
    branch: "",
    department: "",
    job_title: "",
    employee_number: "",
    first_name: "",
    last_name: "",
    phone: "",
    email: "",
    national_id: "",
    kra_pin: "",
    nssf_number: "",
    shif_number: "",
    is_tax_resident: true,
    has_disability_exemption: false,
    disability_exemption_amount: "0",
    insurance_premium: "0",
    mortgage_interest: "0",
    pension_contribution: "0",
    post_retirement_medical_contribution: "0",
    employment_type: "permanent",
    hire_date: today(),
    basic_salary: "0.00",
    status: "active",
    notes: "",
  });

  const [attendanceForm, setAttendanceForm] = useState({
    employee: "",
    date: today(),
    status: "present",
    clock_in: "",
    clock_out: "",
    overtime_hours: "0",
    notes: "",
  });

  const [leaveForm, setLeaveForm] = useState({
    employee: "",
    leave_type: "",
    start_date: today(),
    end_date: today(),
    reason: "",
  });

  const [payrollForm, setPayrollForm] = useState({
    branch: "",
    name: "",
    start_date: "",
    end_date: "",
  });
  const [statutoryForm, setStatutoryForm] = useState({
    name: "Kenya statutory rates", effective_from: today(), personal_relief: "2400",
    shif_rate: "0.0275", shif_minimum: "300", nssf_employee_rate: "0.06",
    nssf_employer_rate: "0.06", nssf_lower_earnings_limit: "9000",
    nssf_upper_earnings_limit: "108000", housing_levy_employee_rate: "0.015",
    housing_levy_employer_rate: "0.015", overtime_multiplier: "1.5", monthly_hours: "225",
  });
  const [componentForm, setComponentForm] = useState({ employee:"", name:"", component_type:"allowance", amount:"0", is_taxable:true, is_pensionable:false });
  const [loanForm, setLoanForm] = useState({ employee:"", description:"", principal:"0", monthly_installment:"0", issued_on:today() });
  const [shiftForm,setShiftForm]=useState({name:"",start_time:"08:00",end_time:"17:00",break_minutes:"60"});
  const [assignmentForm,setAssignmentForm]=useState({employee:"",shift:"",date:today()});
  const [disciplineForm,setDisciplineForm]=useState({employee:"",incident_date:today(),category:"",description:"",action_taken:"",status:"open"});
  const [documentForm,setDocumentForm]=useState({employee:"",document_type:"",title:"",expires_on:""});
  const [documentFile,setDocumentFile]=useState<File|null>(null);


  const load = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const [
        dashboardData,
        employeeData,
        departmentData,
        titleData,
        attendanceData,
        leaveTypeData,
        leaveData,
        payrollData,
        statutoryData,
        componentData,
        loanData,
        shiftData, assignmentData, balanceData, disciplineData, documentData,
      ] = await Promise.all([
        request<DashboardData>("/dashboard/"),
        request<Employee[]>("/employees/"),
        request<Department[]>("/departments/"),
        request<JobTitle[]>("/job-titles/"),
        request<Attendance[]>(
          `/attendance/?date=${today()}`,
        ),
        request<LeaveType[]>("/leave-types/"),
        request<LeaveRequest[]>("/leave-requests/"),
        request<Payroll[]>("/payroll/"),
        request<StatutoryConfig[]>("/payroll/statutory-config/"),
        request<SalaryComponent[]>("/salary-components/"),
        request<EmployeeLoan[]>("/employee-loans/"),
        request<WorkShift[]>("/shifts/"), request<ShiftAssignment[]>("/shift-assignments/"),
        request<LeaveBalance[]>("/leave-balances/"), request<DisciplinaryRecord[]>("/disciplinary-records/"),
        request<EmployeeDocument[]>("/employee-documents/"),
      ]);

      setDashboard(dashboardData);
      setEmployees(employeeData);
      setDepartments(departmentData);
      setJobTitles(titleData);
      setAttendance(attendanceData);
      setLeaveTypes(leaveTypeData);
      setLeaveRequests(leaveData);
      setPayrolls(payrollData);
      setStatutoryConfigs(statutoryData);
      setSalaryComponents(componentData);
      setEmployeeLoans(loanData);
      setWorkShifts(shiftData); setShiftAssignments(assignmentData); setLeaveBalances(balanceData); setDisciplinaryRecords(disciplineData);
      setEmployeeDocuments(documentData);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load HR data.",
      );
    } finally {
      setLoading(false);
    }
  }, []);


  useEffect(() => {
    void load();
  }, [load]);


  const filteredEmployees = useMemo(() => {
    const q = employeeSearch.trim().toLowerCase();

    if (!q) return employees;

    return employees.filter((employee) =>
      [
        employee.employee_number,
        employee.full_name,
        employee.phone,
        employee.email,
        employee.department_name || "",
        employee.job_title_name || "",
      ]
        .join(" ")
        .toLowerCase()
        .includes(q),
    );
  }, [employees, employeeSearch]);


  async function createEmployee(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setWorking(true);
    setError("");
    setSuccess("");

    try {
      await request<Employee>("/employees/", {
        method: "POST",
        body: JSON.stringify({
          ...employeeForm,
          branch: Number(employeeForm.branch),
          department: employeeForm.department
            ? Number(employeeForm.department)
            : null,
          job_title: employeeForm.job_title
            ? Number(employeeForm.job_title)
            : null,
          basic_salary: employeeForm.basic_salary,
        }),
      });

      setSuccess("Employee created successfully.");
      setShowEmployeeForm(false);

      setEmployeeForm({
        branch: "",
        department: "",
        job_title: "",
        employee_number: "",
        first_name: "",
        last_name: "",
        phone: "",
        email: "",
        national_id: "",
        kra_pin: "",
        nssf_number: "",
        shif_number: "",
        is_tax_resident: true,
        has_disability_exemption: false,
        disability_exemption_amount: "0",
        insurance_premium: "0",
        mortgage_interest: "0",
        pension_contribution: "0",
        post_retirement_medical_contribution: "0",
        employment_type: "permanent",
        hire_date: today(),
        basic_salary: "0.00",
        status: "active",
        notes: "",
      });

      await load();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create employee.",
      );
    } finally {
      setWorking(false);
    }
  }


  async function recordAttendance(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setWorking(true);
    setError("");
    setSuccess("");

    try {
      await request<Attendance>("/attendance/", {
        method: "POST",
        body: JSON.stringify({
          employee: Number(attendanceForm.employee),
          date: attendanceForm.date,
          status: attendanceForm.status,
          clock_in: attendanceForm.clock_in || null,
          clock_out: attendanceForm.clock_out || null,
          overtime_hours:
            attendanceForm.overtime_hours || "0",
          notes: attendanceForm.notes,
        }),
      });

      setSuccess("Attendance recorded.");
      setAttendanceForm({
        employee: "",
        date: today(),
        status: "present",
        clock_in: "",
        clock_out: "",
        overtime_hours: "0",
        notes: "",
      });

      await load();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to record attendance.",
      );
    } finally {
      setWorking(false);
    }
  }


  async function createLeave(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setWorking(true);
    setError("");
    setSuccess("");

    try {
      await request<LeaveRequest>("/leave-requests/", {
        method: "POST",
        body: JSON.stringify({
          employee: Number(leaveForm.employee),
          leave_type: Number(leaveForm.leave_type),
          start_date: leaveForm.start_date,
          end_date: leaveForm.end_date,
          reason: leaveForm.reason,
        }),
      });

      setSuccess("Leave request created.");

      setLeaveForm({
        employee: "",
        leave_type: "",
        start_date: today(),
        end_date: today(),
        reason: "",
      });

      await load();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create leave request.",
      );
    } finally {
      setWorking(false);
    }
  }


  async function reviewLeave(
    id: number,
    decision: "approved" | "rejected",
  ) {
    setWorking(true);
    setError("");
    setSuccess("");

    try {
      await request(
        `/leave-requests/${id}/review/`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            note: "",
          }),
        },
      );

      setSuccess(
        decision === "approved"
          ? "Leave approved."
          : "Leave rejected.",
      );

      await load();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to review leave.",
      );
    } finally {
      setWorking(false);
    }
  }


  async function createPayroll(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setWorking(true);
    setError("");
    setSuccess("");

    try {
      await request<Payroll>("/payroll/", {
        method: "POST",
        body: JSON.stringify({
          branch: payrollForm.branch
            ? Number(payrollForm.branch)
            : null,
          name: payrollForm.name,
          start_date: payrollForm.start_date,
          end_date: payrollForm.end_date,
        }),
      });

      setSuccess("Payroll period created.");

      setPayrollForm({
        branch: "",
        name: "",
        start_date: "",
        end_date: "",
      });

      await load();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create payroll.",
      );
    } finally {
      setWorking(false);
    }
  }


  async function payrollAction(
    payroll: Payroll,
    action: "calculate" | "approve" | "mark-paid" | "lock" | "reverse",
  ) {
    let reversalReason = "";
    if (action === "reverse") {
      const confirmed = await confirm({
        title: `Reverse payroll ${payroll.name}?`,
        message: "A payroll reversal will create an accounting adjustment and be recorded in the audit trail.",
        confirmLabel: "Reverse payroll",
        variant: "danger",
        input: { label: "Reason for reversal", placeholder: "Explain why this payroll is being reversed", required: true },
        onConfirmInput: (value) => { reversalReason = value; },
      });
      if (!confirmed || !reversalReason) return;
    }
    setWorking(true);
    setError("");
    setSuccess("");

    try {
      await request(
        `/payroll/${payroll.id}/${action}/`,
        {
          method: "POST",
          body: JSON.stringify(action === "reverse" ? { reason: reversalReason } : {}),
        },
      );

      setSuccess(
        action === "calculate"
          ? "Payroll calculated."
          : action === "approve"
            ? "Payroll approved."
            : action === "mark-paid" ? "Payroll marked as paid."
              : action === "lock" ? "Payroll locked." : "Payroll reversed with an accounting reversal.",
      );

      await load();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Payroll action failed.",
      );
    } finally {
      setWorking(false);
    }
  }

  async function createStatutoryConfig(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setWorking(true); setError(""); setSuccess("");
    try {
      await request<StatutoryConfig>("/payroll/statutory-config/", { method: "POST", body: JSON.stringify({
        ...statutoryForm, paye_bands: [
          { limit: "24000", rate: "0.10" }, { limit: "8333", rate: "0.25" },
          { limit: "467667", rate: "0.30" }, { limit: "300000", rate: "0.325" },
          { limit: null, rate: "0.35" },
        ], is_active: true,
      }) });
      setSuccess("Effective-dated statutory configuration saved."); await load();
    } catch (err) { setError(err instanceof Error ? err.message : "Unable to save statutory configuration."); }
    finally { setWorking(false); }
  }

  async function downloadPayroll(path: string, filename: string) {
    try {
      const response = await api.request<Blob>({ url: `${API_BASE}${path}`, method: "get", responseType: "blob" });
      const url = URL.createObjectURL(response.data); const anchor = document.createElement("a");
      anchor.href = url; anchor.download = filename; anchor.click(); URL.revokeObjectURL(url);
    } catch { setError("Unable to download payroll document."); }
  }

  async function createComponent(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setWorking(true); setError("");
    try { await request("/salary-components/", {method:"POST", body:JSON.stringify({...componentForm,employee:Number(componentForm.employee),is_recurring:true,is_active:true})}); setSuccess("Salary component added."); setComponentForm({ employee:"", name:"", component_type:"allowance", amount:"0", is_taxable:true, is_pensionable:false }); await load(); }
    catch(err){setError(err instanceof Error?err.message:"Unable to add salary component.");} finally{setWorking(false);}
  }

  async function createLoan(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setWorking(true); setError("");
    try { await request("/employee-loans/", {method:"POST",body:JSON.stringify({...loanForm,employee:Number(loanForm.employee)})}); setSuccess("Employee loan/advance created."); setLoanForm({employee:"",description:"",principal:"0",monthly_installment:"0",issued_on:today()}); await load(); }
    catch(err){setError(err instanceof Error?err.message:"Unable to create employee loan.");} finally{setWorking(false);}
  }
  async function createWorkforce(path:string,payload:object,message:string){setWorking(true);setError("");try{await request(path,{method:"POST",body:JSON.stringify(payload)});setSuccess(message);await load();}catch(err){setError(err instanceof Error?err.message:"Workforce action failed.");}finally{setWorking(false);}}

  async function uploadEmployeeDocument(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!documentFile) { setError("Select a document file."); return; }
    setWorking(true); setError("");
    try {
      const data = new FormData();
      data.append("employee", documentForm.employee);
      data.append("document_type", documentForm.document_type);
      data.append("title", documentForm.title);
      if (documentForm.expires_on) data.append("expires_on", documentForm.expires_on);
      data.append("file", documentFile);
      await api.post(`${API_BASE}/employee-documents/`, data);
      setDocumentForm({employee:"", document_type:"", title:"", expires_on:""});
      setDocumentFile(null); setSuccess("Employee document uploaded."); await load();
    } catch (err) { setError(err instanceof Error ? err.message : "Unable to upload employee document."); }
    finally { setWorking(false); }
  }


  const tabs: Array<{
    key: Tab;
    label: string;
  }> = [
    { key: "dashboard", label: "Overview" },
    { key: "employees", label: "Employees" },
    { key: "attendance", label: "Attendance" },
    { key: "leave", label: "Leave" },
    { key: "workforce", label: "Workforce" },
    { key: "payroll", label: "Payroll" },
  ];


  return (
    <div className="min-h-screen bg-slate-50 p-4 md:p-6">
      <div className="mx-auto max-w-7xl">
        <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              HR & Payroll
            </h1>

            <p className="mt-1 text-sm text-slate-500">
              Manage employees, attendance, leave and payroll.
            </p>
          </div>

          <button
            type="button"
            onClick={() => void load()}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>

        <div className="mb-6 overflow-x-auto">
          <div className="flex min-w-max gap-2">
            {tabs.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setTab(item.key)}
                className={`rounded-lg px-4 py-2 text-sm font-medium ${
                  tab === item.key
                    ? "bg-slate-900 text-white"
                    : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        {error ? (
          <div className="mb-5 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {error}
          </div>
        ) : null}

        {success ? (
          <div className="mb-5 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">
            {success}
          </div>
        ) : null}

        {loading ? (
          <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-slate-500">
            Loading HR & Payroll...
          </div>
        ) : null}

        {!loading && tab === "dashboard" ? (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Card
                title="Employees"
                value={dashboard?.employees || 0}
                subtitle={`${dashboard?.active_employees || 0} active`}
              />

              <Card
                title="Present Today"
                value={dashboard?.present_today || 0}
              />

              <Card
                title="Absent Today"
                value={dashboard?.absent_today || 0}
              />

              <Card
                title="Pending Leave"
                value={dashboard?.pending_leave || 0}
              />

              <Card
                title="Payroll In Progress"
                value={dashboard?.draft_payrolls || 0}
              />

              <Card
                title="Payroll Value"
                value={money(
                  dashboard?.payroll_total || 0,
                )}
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="font-semibold text-slate-900">
                HR workspace
              </h2>

              <p className="mt-2 text-sm leading-6 text-slate-500">
                Use the tabs above to manage staff records,
                daily attendance, employee leave and payroll
                processing.
              </p>
            </div>
          </div>
        ) : null}

        {!loading && tab === "employees" ? (
          <div className="space-y-5">
            <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
              <input
                value={employeeSearch}
                onChange={(e) =>
                  setEmployeeSearch(e.target.value)
                }
                placeholder="Search employee..."
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-slate-500 md:max-w-sm"
              />

              <button
                type="button"
                onClick={() =>
                  setShowEmployeeForm((value) => !value)
                }
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
              >
                {showEmployeeForm
                  ? "Close Form"
                  : "Add Employee"}
              </button>
            </div>

            {showEmployeeForm ? (
              <form
                onSubmit={createEmployee}
                className="rounded-xl border border-slate-200 bg-white p-5"
              >
                <h2 className="mb-4 font-semibold text-slate-900">
                  New Employee
                </h2>

                <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                  <input
                    required
                    placeholder="Employee number"
                    value={employeeForm.employee_number}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        employee_number: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    required
                    placeholder="First name"
                    value={employeeForm.first_name}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        first_name: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    required
                    placeholder="Last name"
                    value={employeeForm.last_name}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        last_name: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    required
                    type="number"
                    placeholder="Branch ID"
                    value={employeeForm.branch}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        branch: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <select
                    value={employeeForm.department}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        department: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="">
                      No department
                    </option>

                    {departments.map((item) => (
                      <option
                        key={item.id}
                        value={item.id}
                      >
                        {item.name}
                      </option>
                    ))}
                  </select>

                  <select
                    value={employeeForm.job_title}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        job_title: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="">
                      No job title
                    </option>

                    {jobTitles.map((item) => (
                      <option
                        key={item.id}
                        value={item.id}
                      >
                        {item.name}
                      </option>
                    ))}
                  </select>

                  <input
                    placeholder="Phone"
                    value={employeeForm.phone}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        phone: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    type="email"
                    placeholder="Email"
                    value={employeeForm.email}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        email: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    placeholder="National ID"
                    value={employeeForm.national_id}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        national_id: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    placeholder="KRA PIN"
                    value={employeeForm.kra_pin}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        kra_pin: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input placeholder="NSSF number" value={employeeForm.nssf_number} onChange={(e) => setEmployeeForm({...employeeForm, nssf_number:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <input placeholder="SHIF number" value={employeeForm.shif_number} onChange={(e) => setEmployeeForm({...employeeForm, shif_number:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <label className="flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm"><input type="checkbox" checked={employeeForm.is_tax_resident} onChange={(e) => setEmployeeForm({...employeeForm, is_tax_resident:e.target.checked})} /> Kenyan tax resident</label>
                  <label className="flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm"><input type="checkbox" checked={employeeForm.has_disability_exemption} onChange={(e) => setEmployeeForm({...employeeForm, has_disability_exemption:e.target.checked})} /> Valid disability exemption</label>
                  {[
                    ["disability_exemption_amount", "Monthly disability exemption (0 uses KES 150,000)"],
                    ["insurance_premium", "Monthly qualifying insurance premium"],
                    ["mortgage_interest", "Monthly qualifying mortgage interest"],
                    ["pension_contribution", "Monthly registered pension contribution"],
                    ["post_retirement_medical_contribution", "Post-retirement medical contribution"],
                  ].map(([key, label]) => (
                    <input key={key} type="number" min="0" step="0.01" placeholder={label} title={label} value={employeeForm[key as keyof typeof employeeForm] as string} onChange={(e) => setEmployeeForm({...employeeForm, [key]:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  ))}

                  <select
                    value={employeeForm.employment_type}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        employment_type: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="permanent">
                      Permanent
                    </option>
                    <option value="contract">
                      Contract
                    </option>
                    <option value="part_time">
                      Part Time
                    </option>
                    <option value="casual">
                      Casual
                    </option>
                    <option value="intern">
                      Intern
                    </option>
                  </select>

                  <input
                    required
                    type="date"
                    value={employeeForm.hire_date}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        hire_date: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    required
                    type="number"
                    min="0"
                    step="0.01"
                    placeholder="Basic salary"
                    value={employeeForm.basic_salary}
                    onChange={(e) =>
                      setEmployeeForm({
                        ...employeeForm,
                        basic_salary: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <button
                  disabled={working}
                  className="mt-5 rounded-lg bg-slate-900 px-5 py-2 text-sm font-medium text-white disabled:opacity-50"
                >
                  {working
                    ? "Saving..."
                    : "Create Employee"}
                </button>
              </form>
            ) : null}

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">
                        Employee
                      </th>
                      <th className="px-4 py-3">
                        Branch
                      </th>
                      <th className="px-4 py-3">
                        Department
                      </th>
                      <th className="px-4 py-3">
                        Job
                      </th>
                      <th className="px-4 py-3">
                        Salary
                      </th>
                      <th className="px-4 py-3">
                        Status
                      </th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-slate-100">
                    {filteredEmployees.map(
                      (employee) => (
                        <tr key={employee.id}>
                          <td className="px-4 py-3">
                            <div className="font-medium text-slate-900">
                              {employee.full_name}
                            </div>
                            <div className="text-xs text-slate-500">
                              {employee.employee_number}
                            </div>
                          </td>

                          <td className="px-4 py-3">
                            {employee.branch_name}
                          </td>

                          <td className="px-4 py-3">
                            {employee.department_name ||
                              "—"}
                          </td>

                          <td className="px-4 py-3">
                            {employee.job_title_name ||
                              "—"}
                          </td>

                          <td className="px-4 py-3">
                            {money(
                              employee.basic_salary,
                            )}
                          </td>

                          <td className="px-4 py-3 capitalize">
                            {employee.status}
                          </td>
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>

              {!filteredEmployees.length ? (
                <EmptyState text="No employees found." />
              ) : null}
            </div>
          </div>
        ) : null}

        {!loading && tab === "attendance" ? (
          <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
            <form
              onSubmit={recordAttendance}
              className="h-fit rounded-xl border border-slate-200 bg-white p-5"
            >
              <h2 className="mb-4 font-semibold">
                Record Attendance
              </h2>

              <div className="space-y-3">
                <select
                  required
                  value={attendanceForm.employee}
                  onChange={(e) =>
                    setAttendanceForm({
                      ...attendanceForm,
                      employee: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">
                    Select employee
                  </option>

                  {employees
                    .filter(
                      (employee) =>
                        employee.status === "active",
                    )
                    .map((employee) => (
                      <option
                        key={employee.id}
                        value={employee.id}
                      >
                        {employee.full_name}
                      </option>
                    ))}
                </select>

                <input
                  required
                  type="date"
                  value={attendanceForm.date}
                  onChange={(e) =>
                    setAttendanceForm({
                      ...attendanceForm,
                      date: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <select
                  value={attendanceForm.status}
                  onChange={(e) =>
                    setAttendanceForm({
                      ...attendanceForm,
                      status: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="present">
                    Present
                  </option>
                  <option value="late">
                    Late
                  </option>
                  <option value="absent">
                    Absent
                  </option>
                  <option value="leave">
                    Leave
                  </option>
                  <option value="off">
                    Off Day
                  </option>
                </select>

                <div className="grid grid-cols-2 gap-3">
                  <input
                    type="time"
                    value={attendanceForm.clock_in}
                    onChange={(e) =>
                      setAttendanceForm({
                        ...attendanceForm,
                        clock_in: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />

                  <input
                    type="time"
                    value={attendanceForm.clock_out}
                    onChange={(e) =>
                      setAttendanceForm({
                        ...attendanceForm,
                        clock_out: e.target.value,
                      })
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <input
                  type="number"
                  min="0"
                  step="0.25"
                  placeholder="Overtime hours"
                  value={
                    attendanceForm.overtime_hours
                  }
                  onChange={(e) =>
                    setAttendanceForm({
                      ...attendanceForm,
                      overtime_hours: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <button
                  disabled={working}
                  className="w-full rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                >
                  Record Attendance
                </button>
              </div>
            </form>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-5 py-4">
                <h2 className="font-semibold">
                  Today's Attendance
                </h2>
              </div>

              <div className="divide-y divide-slate-100">
                {attendance.map((record) => (
                  <div
                    key={record.id}
                    className="flex flex-col gap-2 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div>
                      <div className="font-medium">
                        {record.employee_name}
                      </div>

                      <div className="text-xs text-slate-500">
                        {record.clock_in || "—"} →{" "}
                        {record.clock_out || "—"}
                      </div>
                    </div>

                    <div className="text-sm capitalize">
                      {record.status}
                    </div>
                  </div>
                ))}

                {!attendance.length ? (
                  <EmptyState text="No attendance recorded today." />
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        {!loading && tab === "leave" ? (
          <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
            <form
              onSubmit={createLeave}
              className="h-fit rounded-xl border border-slate-200 bg-white p-5"
            >
              <h2 className="mb-4 font-semibold">
                New Leave Request
              </h2>

              <div className="space-y-3">
                <select
                  required
                  value={leaveForm.employee}
                  onChange={(e) =>
                    setLeaveForm({
                      ...leaveForm,
                      employee: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">
                    Select employee
                  </option>

                  {employees.map((employee) => (
                    <option
                      key={employee.id}
                      value={employee.id}
                    >
                      {employee.full_name}
                    </option>
                  ))}
                </select>

                <select
                  required
                  value={leaveForm.leave_type}
                  onChange={(e) =>
                    setLeaveForm({
                      ...leaveForm,
                      leave_type: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">
                    Select leave type
                  </option>

                  {leaveTypes
                    .filter((item) => item.is_active)
                    .map((item) => (
                      <option
                        key={item.id}
                        value={item.id}
                      >
                        {item.name}
                      </option>
                    ))}
                </select>

                <input
                  required
                  type="date"
                  value={leaveForm.start_date}
                  onChange={(e) =>
                    setLeaveForm({
                      ...leaveForm,
                      start_date: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <input
                  required
                  type="date"
                  value={leaveForm.end_date}
                  onChange={(e) =>
                    setLeaveForm({
                      ...leaveForm,
                      end_date: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <textarea
                  placeholder="Reason"
                  value={leaveForm.reason}
                  onChange={(e) =>
                    setLeaveForm({
                      ...leaveForm,
                      reason: e.target.value,
                    })
                  }
                  className="min-h-24 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <button
                  disabled={working}
                  className="w-full rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                >
                  Create Request
                </button>
              </div>
            </form>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-5 py-4">
                <h2 className="font-semibold">
                  Leave Requests
                </h2>
              </div>

              <div className="divide-y divide-slate-100">
                {leaveRequests.map((leave) => (
                  <div
                    key={leave.id}
                    className="p-5"
                  >
                    <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                      <div>
                        <div className="font-medium">
                          {leave.employee_name}
                        </div>

                        <div className="mt-1 text-sm text-slate-500">
                          {leave.leave_type_name} ·{" "}
                          {leave.start_date} →{" "}
                          {leave.end_date} ·{" "}
                          {leave.total_days} day(s)
                        </div>
                      </div>

                      <div className="capitalize">
                        {leave.status}
                      </div>
                    </div>

                    {leave.status === "pending" ? (
                      <div className="mt-4 flex gap-2">
                        <button
                          disabled={working}
                          onClick={() =>
                            void reviewLeave(
                              leave.id,
                              "approved",
                            )
                          }
                          className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white"
                        >
                          Approve
                        </button>

                        <button
                          disabled={working}
                          onClick={() =>
                            void reviewLeave(
                              leave.id,
                              "rejected",
                            )
                          }
                          className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium"
                        >
                          Reject
                        </button>
                      </div>
                    ) : null}
                  </div>
                ))}

                {!leaveRequests.length ? (
                  <EmptyState text="No leave requests." />
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        {!loading && tab === "workforce" ? <div className="space-y-5">
          <div className="grid gap-5 lg:grid-cols-3">
            <form onSubmit={(e)=>{e.preventDefault();void createWorkforce("/shifts/",{...shiftForm,break_minutes:Number(shiftForm.break_minutes),is_active:true},"Shift created.")}} className="rounded-xl border border-slate-200 bg-white p-5"><h2 className="font-semibold">Shift rules</h2><div className="mt-3 space-y-3"><input required placeholder="Shift name" value={shiftForm.name} onChange={e=>setShiftForm({...shiftForm,name:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/><div className="flex gap-2"><input type="time" value={shiftForm.start_time} onChange={e=>setShiftForm({...shiftForm,start_time:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/><input type="time" value={shiftForm.end_time} onChange={e=>setShiftForm({...shiftForm,end_time:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/></div><input type="number" min="0" placeholder="Break minutes" value={shiftForm.break_minutes} onChange={e=>setShiftForm({...shiftForm,break_minutes:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/></div><button className="mt-3 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white">Create shift</button></form>
            <form onSubmit={(e)=>{e.preventDefault();void createWorkforce("/shift-assignments/",{employee:Number(assignmentForm.employee),shift:Number(assignmentForm.shift),date:assignmentForm.date},"Shift assigned.")}} className="rounded-xl border border-slate-200 bg-white p-5"><h2 className="font-semibold">Schedule employee</h2><div className="mt-3 space-y-3"><select required value={assignmentForm.employee} onChange={e=>setAssignmentForm({...assignmentForm,employee:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"><option value="">Employee</option>{employees.map(x=><option key={x.id} value={x.id}>{x.full_name}</option>)}</select><select required value={assignmentForm.shift} onChange={e=>setAssignmentForm({...assignmentForm,shift:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"><option value="">Shift</option>{workShifts.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select><input required type="date" value={assignmentForm.date} onChange={e=>setAssignmentForm({...assignmentForm,date:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/></div><button className="mt-3 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white">Assign shift</button></form>
            <form onSubmit={(e)=>{e.preventDefault();void createWorkforce("/disciplinary-records/",{...disciplineForm,employee:Number(disciplineForm.employee)},"Disciplinary record saved.")}} className="rounded-xl border border-slate-200 bg-white p-5"><h2 className="font-semibold">Disciplinary record</h2><div className="mt-3 space-y-3"><select required value={disciplineForm.employee} onChange={e=>setDisciplineForm({...disciplineForm,employee:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"><option value="">Employee</option>{employees.map(x=><option key={x.id} value={x.id}>{x.full_name}</option>)}</select><input required type="date" value={disciplineForm.incident_date} onChange={e=>setDisciplineForm({...disciplineForm,incident_date:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/><input required placeholder="Category" value={disciplineForm.category} onChange={e=>setDisciplineForm({...disciplineForm,category:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/><textarea required placeholder="Incident details" value={disciplineForm.description} onChange={e=>setDisciplineForm({...disciplineForm,description:e.target.value})} className="w-full rounded-lg border px-3 py-2 text-sm"/></div><button className="mt-3 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white">Save record</button></form>
          </div>
          <div className="mt-5 grid gap-5 lg:grid-cols-2">
            <form onSubmit={uploadEmployeeDocument} className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="font-semibold">Employee documents</h2>
              <p className="mt-1 text-xs text-slate-500">Upload contracts, certificates, IDs and compliance records.</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <select required value={documentForm.employee} onChange={(e)=>setDocumentForm({...documentForm,employee:e.target.value})} className="rounded-lg border px-3 py-2 text-sm"><option value="">Employee</option>{employees.map(x=><option key={x.id} value={x.id}>{x.full_name}</option>)}</select>
                <input required placeholder="Document type" value={documentForm.document_type} onChange={(e)=>setDocumentForm({...documentForm,document_type:e.target.value})} className="rounded-lg border px-3 py-2 text-sm" />
                <input required placeholder="Document title" value={documentForm.title} onChange={(e)=>setDocumentForm({...documentForm,title:e.target.value})} className="rounded-lg border px-3 py-2 text-sm" />
                <input type="date" title="Expiry date" value={documentForm.expires_on} onChange={(e)=>setDocumentForm({...documentForm,expires_on:e.target.value})} className="rounded-lg border px-3 py-2 text-sm" />
                <input required type="file" onChange={(e)=>setDocumentFile(e.target.files?.[0] ?? null)} className="rounded-lg border px-3 py-2 text-sm sm:col-span-2" />
              </div>
              <button disabled={working} className="mt-3 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50">Upload document</button>
            </form>
            <div className="rounded-xl border border-slate-200 bg-white p-5"><h2 className="font-semibold">Recent documents</h2>{employeeDocuments.slice(0,10).map((document)=><a key={document.id} href={document.file} target="_blank" rel="noreferrer" className="mt-3 block border-b pb-2 text-sm text-blue-700">{document.employee_name} · {document.title}{document.expires_on ? ` · expires ${document.expires_on}` : ""}</a>)}{!employeeDocuments.length ? <p className="mt-3 text-sm text-slate-500">No documents uploaded.</p> : null}</div>
          </div>
          <div className="grid gap-5 lg:grid-cols-3"><div className="rounded-xl border bg-white p-5"><h3 className="font-semibold">Upcoming assignments</h3>{shiftAssignments.slice(0,10).map(x=><div key={x.id} className="mt-3 border-b pb-2 text-sm">{x.date} · {x.employee_name} · {x.shift_name}</div>)}</div><div className="rounded-xl border bg-white p-5"><h3 className="font-semibold">Leave balances</h3>{leaveBalances.slice(0,10).map(x=><div key={x.id} className="mt-3 border-b pb-2 text-sm">{x.employee_name} · {x.leave_type_name}: {x.available} days</div>)}</div><div className="rounded-xl border bg-white p-5"><h3 className="font-semibold">Case register</h3>{disciplinaryRecords.slice(0,10).map(x=><div key={x.id} className="mt-3 border-b pb-2 text-sm">{x.incident_date} · {x.employee_name} · {x.category} ({x.status})</div>)}</div></div>
        </div> : null}

        {!loading && tab === "payroll" ? (
          <div className="space-y-5">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div><h2 className="font-semibold">Kenyan statutory configuration</h2><p className="mt-1 text-sm text-slate-500">Effective-dated PAYE, SHIF, NSSF, Housing Levy and overtime rules. Past payslips retain their calculation snapshot.</p></div>
                <button type="button" onClick={() => void downloadPayroll(`/payroll/p9/?year=${new Date().getFullYear()}`, `P9-summary-${new Date().getFullYear()}.csv`)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium">Export annual P9 summary</button>
              </div>
              <form onSubmit={createStatutoryConfig} className="mt-4 grid gap-3 md:grid-cols-4">
                <input required value={statutoryForm.name} onChange={(e) => setStatutoryForm({...statutoryForm, name:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Configuration name" />
                <input required type="date" value={statutoryForm.effective_from} onChange={(e) => setStatutoryForm({...statutoryForm, effective_from:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                {[['personal_relief','Monthly personal relief'],['shif_rate','SHIF rate'],['shif_minimum','SHIF minimum'],['nssf_employee_rate','NSSF employee rate'],['nssf_employer_rate','NSSF employer rate'],['nssf_lower_earnings_limit','NSSF lower limit'],['nssf_upper_earnings_limit','NSSF upper limit'],['housing_levy_employee_rate','Housing levy employee'],['housing_levy_employer_rate','Housing levy employer'],['overtime_multiplier','Overtime multiplier'],['monthly_hours','Monthly hours']].map(([key,label]) => <input key={key} required type="number" step="0.000001" value={statutoryForm[key as keyof typeof statutoryForm]} onChange={(e) => setStatutoryForm({...statutoryForm,[key]:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder={label} title={label} />)}
                <button disabled={working} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white">Save new effective version</button>
              </form>
              <div className="mt-3 text-xs text-slate-500">{statutoryConfigs.length ? `Active versions: ${statutoryConfigs.map((item) => `${item.name} (${item.effective_from})`).join(', ')}` : "The first calculation will create the 2026 Kenya baseline automatically."}</div>
            </div>
            <div className="grid gap-5 lg:grid-cols-2">
              <form onSubmit={createComponent} className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="font-semibold">Allowances, benefits & deductions</h2>
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  <select required value={componentForm.employee} onChange={(e)=>setComponentForm({...componentForm,employee:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm"><option value="">Employee</option>{employees.map(e=><option key={e.id} value={e.id}>{e.full_name}</option>)}</select>
                  <input required placeholder="Component name" value={componentForm.name} onChange={(e)=>setComponentForm({...componentForm,name:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <select value={componentForm.component_type} onChange={(e)=>setComponentForm({...componentForm,component_type:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm"><option value="allowance">Allowance</option><option value="benefit">Benefit</option><option value="deduction">Deduction</option></select>
                  <input required type="number" min="0" step="0.01" value={componentForm.amount} onChange={(e)=>setComponentForm({...componentForm,amount:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={componentForm.is_taxable} onChange={(e)=>setComponentForm({...componentForm,is_taxable:e.target.checked})}/> Taxable</label>
                  <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={componentForm.is_pensionable} onChange={(e)=>setComponentForm({...componentForm,is_pensionable:e.target.checked})}/> Pensionable</label>
                </div><button disabled={working} className="mt-4 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white">Add component</button>
                <p className="mt-3 text-xs text-slate-500">{salaryComponents.length} active/configured component(s)</p>
              </form>
              <form onSubmit={createLoan} className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="font-semibold">Loans & salary advances</h2>
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  <select required value={loanForm.employee} onChange={(e)=>setLoanForm({...loanForm,employee:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm"><option value="">Employee</option>{employees.map(e=><option key={e.id} value={e.id}>{e.full_name}</option>)}</select>
                  <input required placeholder="Loan / advance description" value={loanForm.description} onChange={(e)=>setLoanForm({...loanForm,description:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <input required type="number" min="0.01" step="0.01" placeholder="Principal" value={loanForm.principal} onChange={(e)=>setLoanForm({...loanForm,principal:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <input required type="number" min="0.01" step="0.01" placeholder="Monthly installment" value={loanForm.monthly_installment} onChange={(e)=>setLoanForm({...loanForm,monthly_installment:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <input required type="date" value={loanForm.issued_on} onChange={(e)=>setLoanForm({...loanForm,issued_on:e.target.value})} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div><button disabled={working} className="mt-4 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white">Create loan</button>
                <p className="mt-3 text-xs text-slate-500">{employeeLoans.filter(l=>l.status==='active').length} active loan(s); repayments are posted on payroll payment and restored on reversal.</p>
              </form>
            </div>
            <form
              onSubmit={createPayroll}
              className="rounded-xl border border-slate-200 bg-white p-5"
            >
              <h2 className="mb-4 font-semibold">
                Create Payroll Period
              </h2>

              <div className="grid gap-3 md:grid-cols-4">
                <input
                  required
                  placeholder="Payroll name"
                  value={payrollForm.name}
                  onChange={(e) =>
                    setPayrollForm({
                      ...payrollForm,
                      name: e.target.value,
                    })
                  }
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <input
                  type="number"
                  placeholder="Branch ID (owner optional)"
                  value={payrollForm.branch}
                  onChange={(e) =>
                    setPayrollForm({
                      ...payrollForm,
                      branch: e.target.value,
                    })
                  }
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <input
                  required
                  type="date"
                  value={payrollForm.start_date}
                  onChange={(e) =>
                    setPayrollForm({
                      ...payrollForm,
                      start_date: e.target.value,
                    })
                  }
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />

                <input
                  required
                  type="date"
                  value={payrollForm.end_date}
                  onChange={(e) =>
                    setPayrollForm({
                      ...payrollForm,
                      end_date: e.target.value,
                    })
                  }
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <button
                disabled={working}
                className="mt-4 rounded-lg bg-slate-900 px-5 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Create Payroll
              </button>
            </form>

            <div className="space-y-4">
              {payrolls.map((payroll) => {
                const total = payroll.entries.reduce(
                  (sum, entry) =>
                    sum + Number(entry.net_pay || 0),
                  0,
                );

                return (
                  <div
                    key={payroll.id}
                    className="rounded-xl border border-slate-200 bg-white p-5"
                  >
                    <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                      <div>
                        <h3 className="font-semibold text-slate-900">
                          {payroll.name}
                        </h3>

                        <div className="mt-1 text-sm text-slate-500">
                          {payroll.start_date} →{" "}
                          {payroll.end_date}
                        </div>

                        <div className="mt-2 text-sm">
                          Net payroll:{" "}
                          <strong>
                            {money(total)}
                          </strong>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium capitalize">
                          {payroll.status}
                        </span>

                        {(payroll.status === "draft" ||
                          payroll.status ===
                            "calculated") && (
                          <button
                            disabled={working}
                            onClick={() =>
                              void payrollAction(
                                payroll,
                                "calculate",
                              )
                            }
                            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium"
                          >
                            Calculate
                          </button>
                        )}

                        {payroll.status ===
                        "calculated" ? (
                          <button
                            disabled={working}
                            onClick={() =>
                              void payrollAction(
                                payroll,
                                "approve",
                              )
                            }
                            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white"
                          >
                            Approve
                          </button>
                        ) : null}

                        {payroll.status ===
                        "approved" ? (
                          <button
                            disabled={working}
                            onClick={() =>
                              void payrollAction(
                                payroll,
                                "mark-paid",
                              )
                            }
                            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white"
                          >
                            Mark Paid
                          </button>
                        ) : null}
                        {payroll.status === "paid" ? <button disabled={working} onClick={() => void payrollAction(payroll, "lock")} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium">Lock</button> : null}
                        {payroll.status === "paid" || payroll.status === "locked" ? <button disabled={working} onClick={() => void payrollAction(payroll, "reverse")} className="rounded-lg border border-red-300 px-3 py-2 text-xs font-medium text-red-700">Reverse</button> : null}
                        {payroll.entries.length ? <button type="button" onClick={() => void downloadPayroll(`/payroll/${payroll.id}/statutory-export/`, `${payroll.name}-statutory.csv`)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium">Statutory export</button> : null}
                      </div>
                    </div>

                    {payroll.entries.length ? (
                      <div className="mt-5 overflow-x-auto">
                        <table className="w-full text-left text-sm">
                          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                            <tr>
                              <th className="py-2">
                                Employee
                              </th>
                              <th className="py-2">
                                Basic
                              </th>
                              <th className="py-2">
                                Allowances
                              </th>
                              <th className="py-2">
                                Commission
                              </th>
                              <th className="py-2">
                                Deductions
                              </th>
                              <th className="py-2">PAYE</th>
                              <th className="py-2">SHIF</th>
                              <th className="py-2">NSSF</th>
                              <th className="py-2">Housing Levy</th>
                              <th className="py-2">
                                Net Pay
                              </th>
                              <th className="py-2">Payslip</th>
                            </tr>
                          </thead>

                          <tbody>
                            {payroll.entries.map(
                              (entry) => (
                                <tr
                                  key={entry.id}
                                  className="border-b border-slate-100"
                                >
                                  <td className="py-3">
                                    {entry.employee_name}
                                  </td>
                                  <td className="py-3">
                                    {money(
                                      entry.basic_salary,
                                    )}
                                  </td>
                                  <td className="py-3">
                                    {money(
                                      entry.allowances,
                                    )}
                                  </td>
                                  <td className="py-3">
                                    {money(
                                      entry.commission,
                                    )}
                                  </td>
                                  <td className="py-3">
                                    {money(
                                      entry.deductions,
                                    )}
                                  </td>
                                  <td className="py-3">{money(entry.paye)}</td>
                                  <td className="py-3">{money(entry.shif)}</td>
                                  <td className="py-3">{money(entry.nssf_employee)}</td>
                                  <td className="py-3">{money(entry.housing_levy_employee)}</td>
                                  <td className="py-3 font-medium">
                                    {money(
                                      entry.net_pay,
                                    )}
                                  </td>
                                  <td className="py-3"><button type="button" onClick={() => void downloadPayroll(`/payroll/${payroll.id}/entries/${entry.id}/payslip/`, `payslip-${entry.employee_number}.pdf`)} className="text-xs font-medium text-blue-700">PDF</button></td>
                                </tr>
                              ),
                            )}
                          </tbody>
                        </table>
                      </div>
                    ) : null}
                  </div>
                );
              })}

              {!payrolls.length ? (
                <div className="rounded-xl border border-slate-200 bg-white">
                  <EmptyState text="No payroll periods created." />
                </div>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
