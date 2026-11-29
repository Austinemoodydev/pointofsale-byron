import { Field as UIField } from "../components/ui/Field";
import { money } from "../lib/format";
import { useEffect, useMemo, useState } from "react";
import AppLayout from "../components/layout/AppLayout";
import CustomerCRMWorkspace from "../components/customers/CustomerCRMWorkspace";
import { useConfirm } from "../components/ui/ConfirmDialog";
import { useToast } from "../components/ui/Toast";
import { customerApi, type CRMDashboard, type CreditReminder, type Customer, type CustomerAgingSummary, type CustomerDebtTransaction, type Sale } from "../lib/api";

type CustomerFormState = { name: string; phone: string; email: string; town: string; notes: string; allowCredit: boolean; creditLimit: string; credit_days: string };
type CreditCustomer = Customer & { has_overdue_debt?: boolean };
const emptyForm: CustomerFormState = { name: "", phone: "", email: "", town: "", notes: "", allowCredit: false, creditLimit: "0", credit_days: "30" };

function getCollectionPriority(customer: CreditCustomer) {
    const outstanding = Number(customer.outstanding_balance || 0);
    const limit = Number(customer.credit_limit || 0);
    if (outstanding <= 0) return { level: "none", label: "No Debt", score: 0 };
    let score = outstanding;
    if (customer.has_overdue_debt) score += 100000;
    if (limit > 0 && outstanding >= limit) score += 50000;
    return {
        level: customer.has_overdue_debt ? "high" : limit > 0 && outstanding >= limit * 0.8 ? "medium" : "normal",
        label: customer.has_overdue_debt ? "High Priority" : limit > 0 && outstanding >= limit * 0.8 ? "Near Limit" : "Normal",
        score,
    };
}

export default function Customers() {
    const confirm = useConfirm();
    const toast = useToast();
    const [customers, setCustomers] = useState<CreditCustomer[]>([]);
    const [search, setSearch] = useState("");
    const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all");
    const [creditFilter, setCreditFilter] = useState<"all" | "debtors" | "overdue" | "near_limit" | "blocked">("all");
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState("");
    const [page, setPage] = useState(1);
    const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
    const [customerSales, setCustomerSales] = useState<Sale[]>([]);
    const [isLoadingHistory, setIsLoadingHistory] = useState(false);
    const [debtHistory, setDebtHistory] = useState<CustomerDebtTransaction[]>([]);
    const [creditReminders, setCreditReminders] = useState<CreditReminder[]>([]);
    const [isLoadingDebtHistory, setIsLoadingDebtHistory] = useState(false);
    const [historyError, setHistoryError] = useState("");
    const [showCreate, setShowCreate] = useState(false);
    const [showEdit, setShowEdit] = useState(false);
    const [form, setForm] = useState<CustomerFormState>(emptyForm);
    const [formError, setFormError] = useState("");
    const [isSaving, setIsSaving] = useState(false);
    const [showRepayment, setShowRepayment] = useState(false);
    const [repaymentAmount, setRepaymentAmount] = useState("");
    const [repaymentMethod, setRepaymentMethod] = useState<"cash" | "mpesa" | "bank">("cash");
    const [repaymentReference, setRepaymentReference] = useState("");
    const [repaymentError, setRepaymentError] = useState("");
    const [isRepaying, setIsRepaying] = useState(false);
    const [agingSummary, setAgingSummary] = useState<CustomerAgingSummary | null>(null);
    const [crmDashboard, setCrmDashboard] = useState<CRMDashboard | null>(null);
    const [isImporting, setIsImporting] = useState(false);
    const [showReminder, setShowReminder] = useState(false);
    const [reminderChannel, setReminderChannel] = useState<"sms" | "whatsapp" | "call" | "manual">("manual");
    const [reminderMessage, setReminderMessage] = useState("");
    const [reminderError, setReminderError] = useState("");
    const [isSavingReminder, setIsSavingReminder] = useState(false);
    const pageSize = 10;

    useEffect(() => {
        const timer = window.setTimeout(() => void loadCustomers(), 300);
        return () => window.clearTimeout(timer);
    }, [search]);
    useEffect(() => setPage(1), [search, statusFilter, creditFilter]);

    async function loadCustomers() {
        try {
            setIsLoading(true); setError("");
            const [customerData, agingData, dashboardData] = await Promise.all([customerApi.list(search), customerApi.agingSummary(), customerApi.dashboard()]);
            setCustomers(customerData);
            setAgingSummary(agingData);
            setCrmDashboard(dashboardData);
        } catch (failure: any) {
            console.error(failure);
            setError(failure?.response?.data?.detail || "Unable to load customers.");
        } finally { setIsLoading(false); }
    }

    const visibleCustomers = useMemo(() => customers.filter((customer) => {
        const statusMatches = statusFilter === "all" || (statusFilter === "active" ? customer.is_active : !customer.is_active);
        const outstanding = Number(customer.outstanding_balance || 0);
        const limit = Number(customer.credit_limit || 0);
        const creditMatches = creditFilter === "all"
            || (creditFilter === "debtors" && outstanding > 0)
            || (creditFilter === "overdue" && outstanding > 0 && Boolean(customer.has_overdue_debt))
            || (creditFilter === "near_limit" && customer.allow_credit && limit > 0 && outstanding >= limit * 0.8)
            || (creditFilter === "blocked" && outstanding > 0 && (!customer.allow_credit || Boolean(customer.has_overdue_debt) || (limit > 0 && outstanding >= limit)));
        return statusMatches && creditMatches;
    }), [customers, statusFilter, creditFilter]);
    const filteredCustomers = visibleCustomers;
    const totalPages = Math.max(1, Math.ceil(visibleCustomers.length / pageSize));
    const paginatedCustomers = useMemo(() => visibleCustomers.slice((page - 1) * pageSize, page * pageSize), [visibleCustomers, page]);
    const stats = useMemo(() => ({
        total: customers.length,
        active: customers.filter((customer) => customer.is_active).length,
        purchases: customers.reduce((sum, customer) => sum + Number(customer.sales_count || 0), 0),
        revenue: customers.reduce((sum, customer) => sum + Number(customer.total_spent || 0), 0),
    }), [customers]);

    const formatMoney = money;
    const formatDate = (value: string) => new Date(value).toLocaleString("en-KE");
    const updateForm = (field: keyof CustomerFormState, value: string | boolean) => setForm((current) => ({ ...current, [field]: value }));

    function openCreate() { setForm(emptyForm); setFormError(""); setShowCreate(true); }

    async function importCustomers(file: File) {
        try {
            setIsImporting(true); setError("");
            const result = await customerApi.importCsv(file);
            toast.success(`Imported ${result.imported} and updated ${result.updated} customers.`);
            await loadCustomers();
        } catch (failure: any) {
            const errors = failure?.response?.data?.errors;
            setError(Array.isArray(errors) && errors.length ? `Import failed at row ${errors[0].row}: ${errors[0].detail}` : failure?.response?.data?.detail || "Customer import failed.");
        } finally { setIsImporting(false); }
    }
    function openEdit(customer: Customer) {
        setForm({ name: customer.name || "", phone: customer.phone || "", email: customer.email || "", town: customer.town || "", notes: customer.notes || "", allowCredit: customer.allow_credit, creditLimit: customer.credit_limit || "0", credit_days: String(customer.credit_days || 30) });
        setSelectedCustomer(customer); setFormError(""); setShowEdit(true);
    }

    async function createCustomer() {
        if (!form.name.trim()) { setFormError("Customer name is required."); return; }
        try {
            setIsSaving(true); setFormError("");
            const created = await customerApi.quickCreate({ name: form.name.trim(), phone: form.phone.trim() || null, email: form.email.trim() || null, town: form.town.trim() || null });
            if (form.allowCredit || Number(form.creditLimit) > 0) await customerApi.update(created.id, { allow_credit: form.allowCredit, credit_limit: form.creditLimit || "0", credit_days: Number(form.credit_days) });
            setShowCreate(false); await loadCustomers();
        } catch (failure: any) { setFormError(failure?.response?.data?.detail || "Unable to create customer."); }
        finally { setIsSaving(false); }
    }

    async function saveCustomer() {
        if (!selectedCustomer || !form.name.trim()) { if (!form.name.trim()) setFormError("Customer name is required."); return; }
        try {
            setIsSaving(true); setFormError("");
            const updated = await customerApi.update(selectedCustomer.id, { name: form.name.trim(), phone: form.phone.trim() || null, email: form.email.trim() || null, town: form.town.trim() || null, notes: form.notes.trim() || null, allow_credit: form.allowCredit, credit_limit: form.creditLimit || "0", credit_days: Number(form.credit_days) });
            setSelectedCustomer(updated); setShowEdit(false); await loadCustomers();
        } catch (failure: any) { setFormError(failure?.response?.data?.detail || "Unable to update customer."); }
        finally { setIsSaving(false); }
    }

    async function toggleCustomerStatus(customer: Customer) {
        const action = customer.is_active ? "deactivate" : "activate";
        const verb = action === "deactivate" ? "Deactivate" : "Activate";
        if (!await confirm({ title: `${verb} ${customer.name}?`, message: action === "deactivate" ? "This customer will no longer be available for new transactions." : "This customer will be available for new transactions again.", confirmLabel: verb, variant: action === "deactivate" ? "danger" : "default" })) return;
        try {
            const updated = await customerApi.update(customer.id, { is_active: !customer.is_active });
            setCustomers((current) => current.map((item) => item.id === updated.id ? updated : item));
            if (selectedCustomer?.id === updated.id) setSelectedCustomer(updated);
        } catch (failure: any) { setError(failure?.response?.data?.detail || `Unable to ${action} customer.`); }
    }

    async function recordRepayment() {
        if (!selectedCustomer) return;
        const amount = Number(repaymentAmount);
        if (!Number.isFinite(amount) || amount <= 0) { setRepaymentError("Enter a valid repayment amount."); return; }
        if (amount > Number(selectedCustomer.outstanding_balance)) { setRepaymentError("Repayment cannot exceed the outstanding balance."); return; }
        if ((repaymentMethod === "mpesa" || repaymentMethod === "bank") && !repaymentReference.trim()) { setRepaymentError(`Enter the ${repaymentMethod === "mpesa" ? "M-PESA" : "bank"} reference.`); return; }
        try {
            setIsRepaying(true); setRepaymentError("");
            await customerApi.repay(selectedCustomer.id, { amount: amount.toFixed(2), payment_method: repaymentMethod, reference: repaymentMethod === "cash" ? null : repaymentReference.trim() });
            const refreshed = await customerApi.get(selectedCustomer.id);
            const updatedDebtHistory = await customerApi.debtHistory(selectedCustomer.id);
            const updatedAging = await customerApi.agingSummary();
            setSelectedCustomer(refreshed);
            setDebtHistory(updatedDebtHistory);
            setAgingSummary(updatedAging);
            setCustomers((current) => current.map((customer) => customer.id === refreshed.id ? refreshed : customer));
            setRepaymentAmount(""); setRepaymentReference(""); setRepaymentMethod("cash"); setShowRepayment(false);
        } catch (failure: any) { setRepaymentError(failure?.response?.data?.detail || "Unable to record repayment."); }
        finally { setIsRepaying(false); }
    }

    async function recordCreditReminder() {
        if (!selectedCustomer || !reminderMessage.trim()) { setReminderError("Enter a reminder message."); return; }
        try {
            setIsSavingReminder(true); setReminderError("");
            await customerApi.createCreditReminder(selectedCustomer.id, { channel: reminderChannel, message: reminderMessage.trim() });
            setCreditReminders(await customerApi.creditReminders(selectedCustomer.id));
            setShowReminder(false);
        } catch (failure: any) { setReminderError(failure?.response?.data?.detail || "Unable to record collection reminder."); }
        finally { setIsSavingReminder(false); }
    }

    async function viewCustomer(customer: Customer) {
        setSelectedCustomer(customer); setCustomerSales([]); setDebtHistory([]); setCreditReminders([]); setHistoryError(""); setIsLoadingHistory(true); setIsLoadingDebtHistory(true);
        try {
            const [sales, debtTransactions, reminders] = await Promise.all([customerApi.sales(customer.id), customerApi.debtHistory(customer.id), customerApi.creditReminders(customer.id)]);
            setCustomerSales(sales); setDebtHistory(debtTransactions); setCreditReminders(reminders);
        }
        catch (failure: any) { setHistoryError(failure?.response?.data?.detail || "Unable to load customer sales history."); }
        finally { setIsLoadingHistory(false); setIsLoadingDebtHistory(false); }
    }
    function closeCustomerDetail() { setSelectedCustomer(null); setCustomerSales([]); setDebtHistory([]); setCreditReminders([]); setHistoryError(""); }

    function printCustomerStatement() {
        if (!selectedCustomer) return;
        const statementWindow = window.open("", "_blank", "width=900,height=700");
        if (!statementWindow) return;

        const escapeHtml = (value: unknown) => String(value ?? "")
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#039;");
        const rows = debtHistory.map((transaction) => {
            const isNegative = transaction.transaction_type === "repayment" || transaction.transaction_type === "credit_reversal";
            const label = transaction.transaction_type === "credit_sale" ? "Credit Sale" : transaction.transaction_type === "repayment" ? "Repayment" : transaction.transaction_type === "credit_reversal" ? "Credit Reversal" : "Adjustment";
            return `<tr><td>${escapeHtml(new Date(transaction.created_at).toLocaleDateString("en-KE"))}</td><td>${label}</td><td>${escapeHtml(transaction.reference || "-")}</td><td>${escapeHtml(transaction.sale_number || "-")}</td><td style="text-align:right;">${isNegative ? "-" : "+"}${escapeHtml(formatMoney(transaction.amount))}</td></tr>`;
        }).join("");

        statementWindow.document.write(`<!DOCTYPE html><html><head><title>Customer Statement</title><style>
            body{font-family:Arial,sans-serif;padding:32px;color:#0f172a}h1{margin-bottom:4px}.muted{color:#64748b;font-size:13px}.summary{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0}.card{border:1px solid #e2e8f0;padding:14px;border-radius:8px}table{width:100%;border-collapse:collapse}th,td{padding:10px;border-bottom:1px solid #e2e8f0;text-align:left;font-size:13px}th{background:#f8fafc}.footer{margin-top:30px;font-size:12px;color:#64748b}@media print{button{display:none}}
        </style></head><body>
            <h1>Customer Credit Statement</h1><div class="muted">Generated ${escapeHtml(new Date().toLocaleString("en-KE"))}</div><hr />
            <h2>${escapeHtml(selectedCustomer.name)}</h2><div class="muted">Phone: ${escapeHtml(selectedCustomer.phone || "-")}<br />Email: ${escapeHtml(selectedCustomer.email || "-")}<br />Town: ${escapeHtml(selectedCustomer.town || "-")}</div>
            <div class="summary"><div class="card"><div class="muted">Credit Limit</div><strong>${Number(selectedCustomer.credit_limit) > 0 ? escapeHtml(formatMoney(selectedCustomer.credit_limit)) : "No Limit"}</strong></div><div class="card"><div class="muted">Outstanding Balance</div><strong>${escapeHtml(formatMoney(selectedCustomer.outstanding_balance))}</strong></div><div class="card"><div class="muted">Available Credit</div><strong>${Number(selectedCustomer.credit_limit) > 0 ? escapeHtml(formatMoney(selectedCustomer.available_credit)) : "No Limit"}</strong></div></div>
            <table><thead><tr><th>Date</th><th>Transaction</th><th>Reference</th><th>Sale</th><th style="text-align:right;">Amount</th></tr></thead><tbody>${rows || '<tr><td colspan="5">No credit transactions found.</td></tr>'}</tbody></table>
            <div class="footer">This statement reflects recorded credit sales, repayments and reversals in DukaOS.</div>
        </body></html>`);
        statementWindow.document.close();
        statementWindow.focus();
        statementWindow.print();
    }

    async function customerHasOverdueDebt(customer: Customer) {
        const knownStatus = (customer as CreditCustomer).has_overdue_debt;
        if (typeof knownStatus === "boolean") return knownStatus;
        const transactions = await customerApi.debtHistory(customer.id);
        let settled = transactions
            .filter((item) => item.transaction_type === "repayment" || item.transaction_type === "credit_reversal")
            .reduce((sum, item) => sum + Number(item.amount), 0);
        return transactions
            .filter((item) => item.transaction_type === "credit_sale")
            .sort((left, right) => new Date(left.created_at).getTime() - new Date(right.created_at).getTime())
            .some((item) => {
                const amount = Number(item.amount);
                const remaining = Math.max(amount - settled, 0);
                settled = Math.max(settled - amount, 0);
                return remaining > 0 && Boolean(item.due_date) && new Date(`${item.due_date}T00:00:00`).getTime() < new Date().setHours(0, 0, 0, 0);
            });
    }

    async function exportCreditReport() {
        const rows = await Promise.all(filteredCustomers.map(async (customer) => {
            const hasOverdueDebt = await customerHasOverdueDebt(customer);
            return {
            Name: customer.name,
            Phone: customer.phone || "",
            Email: customer.email || "",
            Town: customer.town || "",
            "Credit Enabled": customer.allow_credit ? "Yes" : "No",
            "Credit Limit": customer.credit_limit,
            "Outstanding Balance": customer.outstanding_balance,
            "Available Credit": customer.available_credit,
            "Credit Days": customer.credit_days,
            Overdue: hasOverdueDebt ? "Yes" : "No",
            Status: customer.is_active ? "Active" : "Inactive",
            };
        }));
        if (rows.length === 0) return;

        const headers = Object.keys(rows[0]) as Array<keyof typeof rows[number]>;
        const escapeCsv = (value: unknown) => {
            const text = String(value ?? "");
            return `"${text.replace(/"/g, '""')}"`;
        };
        const csv = [
            headers.map(escapeCsv).join(","),
            ...rows.map((row) => headers.map((header) => escapeCsv(row[header])).join(",")),
        ].join("\n");
        const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = `customer-credit-report-${new Date().toISOString().slice(0, 10)}.csv`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    }

    async function printCreditSummaryReport() {
        if (filteredCustomers.length === 0) return;
        const reportWindow = window.open("", "_blank", "width=1000,height=800");
        if (!reportWindow) return;

        try {
            const reportCustomers = await Promise.all(filteredCustomers.map(async (customer) => ({
                customer,
                hasOverdueDebt: await customerHasOverdueDebt(customer),
            })));
            const totalOutstanding = reportCustomers.reduce((sum, item) => sum + Number(item.customer.outstanding_balance || 0), 0);
            const totalCreditLimit = reportCustomers.reduce((sum, item) => sum + Number(item.customer.credit_limit || 0), 0);
            const overdueCount = reportCustomers.filter((item) => item.hasOverdueDebt).length;
            const escapeHtml = (value: unknown) => String(value ?? "")
                .replaceAll("&", "&amp;")
                .replaceAll("<", "&lt;")
                .replaceAll(">", "&gt;")
                .replaceAll('"', "&quot;")
                .replaceAll("'", "&#039;");
            const rows = reportCustomers.map(({ customer, hasOverdueDebt }) => `<tr><td>${escapeHtml(customer.name)}</td><td>${escapeHtml(customer.phone || "-")}</td><td>${escapeHtml(customer.town || "-")}</td><td style="text-align:right;">${escapeHtml(formatMoney(customer.credit_limit))}</td><td style="text-align:right;">${escapeHtml(formatMoney(customer.outstanding_balance))}</td><td>${hasOverdueDebt ? "Overdue" : "Current"}</td></tr>`).join("");

            reportWindow.document.write(`<!DOCTYPE html><html><head><title>Customer Credit Summary</title><style>
                body{font-family:Arial,sans-serif;padding:32px;color:#0f172a}h1{margin-bottom:4px}.muted{color:#64748b;font-size:13px}.summary{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0}.card{border:1px solid #e2e8f0;border-radius:8px;padding:14px}table{width:100%;border-collapse:collapse}th,td{padding:10px;border-bottom:1px solid #e2e8f0;text-align:left;font-size:13px}th{background:#f8fafc}.footer{margin-top:30px;font-size:12px;color:#64748b}@media print{button{display:none}}
            </style></head><body><h1>Customer Credit Summary</h1><div class="muted">Generated ${escapeHtml(new Date().toLocaleString("en-KE"))}</div><div class="summary"><div class="card"><div class="muted">Customers</div><strong>${reportCustomers.length}</strong></div><div class="card"><div class="muted">Outstanding Debt</div><strong>${escapeHtml(formatMoney(totalOutstanding))}</strong></div><div class="card"><div class="muted">Overdue Customers</div><strong>${overdueCount}</strong></div></div><p class="muted">Total configured credit limit: ${escapeHtml(formatMoney(totalCreditLimit))}</p><table><thead><tr><th>Customer</th><th>Phone</th><th>Town</th><th style="text-align:right;">Credit Limit</th><th style="text-align:right;">Outstanding</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table><div class="footer">Report generated from DukaOS customer credit records.</div></body></html>`);
            reportWindow.document.close();
            reportWindow.focus();
            reportWindow.print();
        } catch (reportError: any) {
            reportWindow.close();
            setError(reportError?.response?.data?.detail || "Unable to prepare the credit report.");
        }
    }

    const creditCustomers = customers.filter((customer) => customer.allow_credit);
    const debtors = customers.filter((customer) => Number(customer.outstanding_balance || 0) > 0);
    const overdueCustomers = debtors.filter((customer) => customer.has_overdue_debt);
    const totalDebt = debtors.reduce((sum, customer) => sum + Number(customer.outstanding_balance || 0), 0);
    const nearLimitCustomers = customers.filter((customer) => {
        const limit = Number(customer.credit_limit || 0);
        const outstanding = Number(customer.outstanding_balance || 0);
        return customer.allow_credit && limit > 0 && outstanding >= limit * 0.8;
    });
    const collectionPriorityCustomers = [...debtors]
        .sort((left, right) => getCollectionPriority(right).score - getCollectionPriority(left).score)
        .slice(0, 10);

    return <AppLayout>
        <div className="space-y-6">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div><h1 className="text-2xl font-bold text-slate-900">Customers</h1><p className="mt-1 text-sm text-slate-500">Manage customer profiles and completed-sales history.</p></div>
                <div className="flex flex-wrap gap-2"><button type="button" onClick={() => void customerApi.downloadImportTemplate()} className="rounded-lg border px-3 py-2 text-sm font-semibold">CSV Template</button><label className="cursor-pointer rounded-lg border px-3 py-2 text-sm font-semibold">{isImporting ? "Importing..." : "Import CSV"}<input type="file" accept=".csv,text/csv" disabled={isImporting} className="hidden" onChange={(event) => { const file = event.target.files?.[0]; if (file) void importCustomers(file); event.target.value = ""; }} /></label><button type="button" onClick={() => void customerApi.exportCsv()} className="rounded-lg border px-3 py-2 text-sm font-semibold">Export CSV</button><button type="button" onClick={openCreate} className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700">+ Add Customer</button></div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard label="Customers" value={String(stats.total)} />
                <StatCard label="Active" value={String(stats.active)} />
                <StatCard label="Purchases" value={String(stats.purchases)} />
                <StatCard label="Customer Revenue" value={formatMoney(stats.revenue)} />
            </div>
            {crmDashboard && <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"><StatCard label="Outstanding Credit" value={formatMoney(crmDashboard.outstanding_credit)} /><StatCard label="Overdue Follow-ups" value={String(crmDashboard.overdue_followups)} /><StatCard label="Open Quotations" value={String(crmDashboard.open_quotations)} /><StatCard label="Loyalty Members" value={String(crmDashboard.loyalty_members)} /></div>}
            {agingSummary && <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
                <StatCard label="Outstanding" value={formatMoney(agingSummary.total_outstanding)} />
                <StatCard label="Current" value={formatMoney(agingSummary.current)} />
                <StatCard label="1â€“30 Days" value={formatMoney(agingSummary.days_1_30)} />
                <StatCard label="31â€“60 Days" value={formatMoney(agingSummary.days_31_60)} />
                <StatCard label="61â€“90 Days" value={formatMoney(agingSummary.days_61_90)} />
                <StatCard label="90+ Days" value={formatMoney(agingSummary.days_90_plus)} />
            </div>}
            {agingSummary && agingSummary.overdue_customers > 0 && <div className="rounded-xl border border-red-200 bg-red-50 p-4"><p className="font-semibold text-red-800">Overdue Accounts</p><p className="mt-1 text-sm text-red-700">{agingSummary.overdue_customers} customer{agingSummary.overdue_customers === 1 ? "" : "s"} currently have overdue balances.</p></div>}
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
                <StatCard label="Credit Customers" value={String(creditCustomers.length)} />
                <StatCard label="Total Debtors" value={String(debtors.length)} />
                <StatCard label="Outstanding Debt" value={formatMoney(totalDebt)} />
                <StatCard label="Overdue" value={String(overdueCustomers.length)} />
                <StatCard label="Near Limit" value={String(nearLimitCustomers.length)} />
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white">
                <div className="border-b border-slate-200 px-5 py-4"><h2 className="font-semibold text-slate-900">Collection Priority</h2><p className="mt-1 text-xs text-slate-500">Customers requiring the most attention.</p></div>
                {collectionPriorityCustomers.length === 0 ? <div className="p-8 text-center text-sm text-slate-500">No outstanding customer debt.</div> : <div className="divide-y">{collectionPriorityCustomers.map((customer) => {
                    const priority = getCollectionPriority(customer);
                    return <button key={customer.id} type="button" onClick={() => void viewCustomer(customer)} className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left hover:bg-slate-50"><div><p className="font-medium text-slate-900">{customer.name}</p><p className="mt-1 text-xs text-slate-500">{customer.phone || "No phone"}</p></div><div className="text-right"><p className="font-semibold text-slate-900">{formatMoney(customer.outstanding_balance)}</p><span className={`mt-1 inline-block rounded-full px-2 py-1 text-xs font-semibold ${priority.level === "high" ? "bg-red-50 text-red-700" : priority.level === "medium" ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-600"}`}>{priority.label}</span></div></button>;
                })}</div>}
            </div>
            <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
                <div className="flex flex-col gap-3 border-b border-slate-200 p-5 sm:flex-row">
                    <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, phone or email..." className="min-w-0 flex-1 rounded-lg border border-slate-300 px-4 py-2.5 outline-none focus:border-slate-500" />
                    <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as typeof statusFilter)} className="rounded-lg border border-slate-300 bg-white px-4 py-2.5">
                        <option value="all">All Customers</option><option value="active">Active</option><option value="inactive">Inactive</option>
                    </select>
                    <select value={creditFilter} onChange={(event) => setCreditFilter(event.target.value as typeof creditFilter)} className="rounded-lg border border-slate-300 bg-white px-4 py-2.5">
                        <option value="all">All Credit Statuses</option><option value="debtors">Debtors</option><option value="overdue">Overdue</option><option value="near_limit">Near Limit</option><option value="blocked">Blocked</option>
                    </select>
                    <button type="button" onClick={() => void exportCreditReport()} disabled={filteredCustomers.length === 0} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">Export Credit CSV</button>
                    <button type="button" onClick={() => void printCreditSummaryReport()} disabled={filteredCustomers.length === 0} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">Print Credit Report</button>
                </div>
                {error && <div className="m-5 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}
                {isLoading ? <div className="p-12 text-center text-sm text-slate-500">Loading customers...</div> : paginatedCustomers.length === 0 ? <div className="p-12 text-center"><p className="font-medium text-slate-700">No customers found</p><p className="mt-1 text-sm text-slate-500">Add a customer or adjust the search.</p></div> : <><div className="space-y-3 p-3 md:hidden">{paginatedCustomers.map((customer) => <article key={customer.id} className="rounded-xl border border-slate-200 p-4"><div className="flex items-start justify-between gap-3"><div><h3 className="font-semibold text-slate-900">{customer.name}</h3><p className="text-sm text-slate-500">{customer.phone || "No phone"} · {customer.town || "No town"}</p></div><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${customer.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{customer.is_active ? "Active" : "Inactive"}</span></div><div className="mt-3 grid grid-cols-2 gap-3 text-sm"><div><span className="text-slate-500">Spent</span><p className="font-semibold">{formatMoney(customer.total_spent)}</p></div><div><span className="text-slate-500">Balance</span><p className="font-semibold">{formatMoney(customer.outstanding_balance)}</p></div><div><span className="text-slate-500">Purchases</span><p>{customer.sales_count}</p></div></div><div className="mt-3 flex flex-wrap gap-2"><button type="button" onClick={() => void viewCustomer(customer)} className="min-h-10 rounded-md px-3 text-sm font-medium text-brand-700 hover:bg-brand-50">View</button><button type="button" onClick={() => openEdit(customer)} className="min-h-10 rounded-md px-3 text-sm font-medium hover:bg-slate-100">Edit</button><button type="button" onClick={() => void toggleCustomerStatus(customer)} className="min-h-10 rounded-md px-3 text-sm font-medium text-red-600 hover:bg-red-50">{customer.is_active ? "Deactivate" : "Activate"}</button></div></article>)}</div><div className="hidden overflow-x-auto md:block">
                    <table className="w-full min-w-[1000px] text-left"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-5 py-3">Customer</th><th className="px-5 py-3">Contact</th><th className="px-5 py-3">Purchases</th><th className="px-5 py-3">Total Spent</th><th className="px-5 py-3">Balance</th><th className="px-5 py-3">Status</th><th className="px-5 py-3 text-right">Actions</th></tr></thead>
                    <tbody className="divide-y divide-slate-100">{paginatedCustomers.map((customer) => <tr key={customer.id} className="hover:bg-slate-50"><td className="px-5 py-4"><p className="font-semibold text-slate-900">{customer.name}</p><p className="mt-1 text-xs text-slate-500">{customer.town || "No town"}</p></td><td className="px-5 py-4 text-sm text-slate-600"><p>{customer.phone || "No phone"}</p><p className="mt-1 text-xs">{customer.email || "No email"}</p></td><td className="px-5 py-4 text-sm font-medium">{customer.sales_count}</td><td className="px-5 py-4 font-semibold">{formatMoney(customer.total_spent)}</td><td className="px-5 py-4">{Number(customer.outstanding_balance) > 0 ? <span className="font-semibold text-red-600">{formatMoney(customer.outstanding_balance)}</span> : <span className="text-sm text-slate-500">KES 0.00</span>}</td><td className="px-5 py-4"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${customer.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{customer.is_active ? "Active" : "Inactive"}</span></td><td className="px-5 py-4"><div className="flex justify-end gap-2"><button type="button" onClick={() => void viewCustomer(customer)} className="rounded-md px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-50">View</button><button type="button" onClick={() => openEdit(customer)} className="rounded-md px-3 py-1.5 text-sm font-medium hover:bg-slate-100">Edit</button><button type="button" onClick={() => void toggleCustomerStatus(customer)} className={`rounded-md px-3 py-1.5 text-sm font-medium ${customer.is_active ? "text-red-600 hover:bg-red-50" : "text-emerald-700 hover:bg-emerald-50"}`}>{customer.is_active ? "Deactivate" : "Activate"}</button></div></td></tr>)}</tbody></table>
                </div></>}
                <div className="flex items-center justify-between border-t border-slate-200 px-5 py-4 text-sm"><span className="text-slate-500">Page {page} of {totalPages}</span><div className="flex gap-2"><button type="button" disabled={page <= 1} onClick={() => setPage((current) => current - 1)} className="rounded-lg border px-3 py-2 disabled:opacity-40">Previous</button><button type="button" disabled={page >= totalPages} onClick={() => setPage((current) => current + 1)} className="rounded-lg border px-3 py-2 disabled:opacity-40">Next</button></div></div>
            </section>
        </div>

        {(showCreate || showEdit) && <CustomerFormModal title={showCreate ? "Add Customer" : "Edit Customer"} form={form} error={formError} isSaving={isSaving} onChange={updateForm} onClose={() => { setShowCreate(false); setShowEdit(false); }} onSave={() => void (showCreate ? createCustomer() : saveCustomer())} />}
        {selectedCustomer && !showEdit && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"><div className="max-h-[90vh] w-full max-w-5xl overflow-y-auto rounded-2xl bg-white shadow-xl">
            <div className="flex items-start justify-between border-b border-slate-200 p-6"><div><div className="flex items-center gap-3"><h2 className="text-xl font-semibold text-slate-900">{selectedCustomer.name}</h2><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${selectedCustomer.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{selectedCustomer.is_active ? "Active" : "Inactive"}</span></div><p className="mt-1 text-sm text-slate-500">Customer details and completed purchases</p></div><button type="button" onClick={closeCustomerDetail} className="text-2xl text-slate-500">Ã—</button></div>
            <div className="p-6"><div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-7"><DetailCard label="Phone" value={selectedCustomer.phone || "No phone"} /><DetailCard label="Email" value={selectedCustomer.email || "No email"} /><DetailCard label="Purchases" value={String(selectedCustomer.sales_count)} /><DetailCard label="Total Spent" value={formatMoney(selectedCustomer.total_spent)} /><DetailCard label="Outstanding Debt" value={formatMoney(selectedCustomer.outstanding_balance)} /><DetailCard label="Credit Limit" value={selectedCustomer.allow_credit ? formatMoney(selectedCustomer.credit_limit) : "Credit disabled"} /><DetailCard label="Available Credit" value={selectedCustomer.allow_credit ? formatMoney(selectedCustomer.available_credit) : "â€”"} /></div>
            {selectedCustomer.notes && <div className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600"><strong className="text-slate-800">Notes:</strong> {selectedCustomer.notes}</div>}
            <div className="mt-5 flex flex-wrap gap-3"><button type="button" onClick={() => openEdit(selectedCustomer)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium">Edit Customer</button><button type="button" onClick={() => void toggleCustomerStatus(selectedCustomer)} className={`rounded-lg border px-4 py-2 text-sm font-medium ${selectedCustomer.is_active ? "border-red-200 text-red-600" : "border-emerald-200 text-emerald-600"}`}>{selectedCustomer.is_active ? "Deactivate" : "Activate"}</button><button type="button" disabled={isLoadingDebtHistory || !selectedCustomer} onClick={printCustomerStatement} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 disabled:opacity-50">Print Statement</button>{Number(selectedCustomer.outstanding_balance) > 0 && <><button type="button" onClick={() => { setRepaymentAmount(""); setRepaymentReference(""); setRepaymentMethod("cash"); setRepaymentError(""); setShowRepayment(true); }} className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700">Record Repayment</button><button type="button" onClick={() => { setReminderChannel("manual"); setReminderMessage(`Dear ${selectedCustomer.name}, your outstanding balance is ${formatMoney(selectedCustomer.outstanding_balance)}. Please make payment at your earliest convenience.`); setReminderError(""); setShowReminder(true); }} className="rounded-lg border border-amber-300 px-4 py-2 text-sm font-medium text-amber-700 hover:bg-amber-50">Collection Reminder</button></>}</div>
            <div className="mt-8">
                <div className="mb-4"><h3 className="font-semibold text-slate-900">Credit &amp; Repayment Ledger</h3><p className="mt-1 text-xs text-slate-500">Complete history of customer credit and repayments.</p></div>
                {isLoadingDebtHistory ? (
                    <div className="py-10 text-center text-sm text-slate-500">Loading debt history...</div>
                ) : debtHistory.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-300 py-10 text-center text-sm text-slate-500">No credit transactions.</div>
                ) : (
                    <div className="overflow-x-auto rounded-xl border">
                        <table className="w-full min-w-[850px]">
                            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Reference</th><th className="px-4 py-3">Sale</th><th className="px-4 py-3">Due Date</th><th className="px-4 py-3 text-right">Amount</th></tr></thead>
                            <tbody className="divide-y">
                                {debtHistory.map((transaction) => {
                                    const isNegative = transaction.transaction_type === "repayment" || transaction.transaction_type === "credit_reversal";
                                    return <tr key={transaction.id}>
                                        <td className="px-4 py-4 text-sm text-slate-600">{formatDate(transaction.created_at)}</td>
                                        <td className="px-4 py-4">
                                            {transaction.transaction_type === "credit_sale" ? <span className="rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700">Credit Sale</span> : transaction.transaction_type === "repayment" ? <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">Repayment</span> : transaction.transaction_type === "credit_reversal" ? <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700">Credit Reversal</span> : <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">Adjustment</span>}
                                            {transaction.is_overdue && <span className="ml-2 rounded-full bg-red-100 px-2 py-1 text-xs font-semibold text-red-700">{transaction.days_overdue} days overdue</span>}
                                        </td>
                                        <td className="px-4 py-4 text-sm text-slate-600">{transaction.reference || "â€”"}</td>
                                        <td className="px-4 py-4 text-sm font-medium text-slate-700">{transaction.sale_number || "â€”"}</td>
                                        <td className="px-4 py-4 text-sm">{transaction.due_date ? <span className={transaction.is_overdue ? "font-semibold text-red-600" : "text-slate-600"}>{new Date(transaction.due_date + "T00:00:00").toLocaleDateString("en-KE")}</span> : "â€”"}</td>
                                        <td className="px-4 py-4 text-right"><span className={transaction.transaction_type === "credit_sale" ? "font-semibold text-red-600" : transaction.transaction_type === "repayment" ? "font-semibold text-emerald-600" : transaction.transaction_type === "credit_reversal" ? "font-semibold text-amber-600" : "font-semibold text-slate-700"}>{isNegative ? "-" : "+"}{formatMoney(transaction.amount)}</span></td>
                                    </tr>;
                                })}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
            <div className="mt-8"><h3 className="font-semibold text-slate-900">Collection Reminder History</h3><p className="mt-1 text-xs text-slate-500">Recorded calls, messages and manual collection actions.</p>
                {isLoadingDebtHistory ? <div className="py-8 text-center text-sm text-slate-500">Loading reminder history...</div> : creditReminders.length === 0 ? <div className="mt-4 rounded-xl border border-dashed border-slate-300 py-8 text-center text-sm text-slate-500">No collection reminders recorded.</div> : <div className="mt-4 divide-y rounded-xl border border-slate-200">{creditReminders.map((reminder) => <div key={reminder.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between"><div><div className="flex items-center gap-2"><span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold uppercase text-amber-700">{reminder.channel}</span><span className="text-xs text-slate-500">{formatDate(reminder.created_at)}</span></div><p className="mt-2 text-sm text-slate-700">{reminder.message}</p></div><p className="text-xs text-slate-500">By {reminder.sent_by_name || "Unknown user"}</p></div>)}</div>}
            </div>
            <div className="mt-8"><h3 className="font-semibold text-slate-900">Sales History</h3><p className="mt-1 text-xs text-slate-500">Completed sales attached to this customer.</p>
                {historyError && <div className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{historyError}</div>}
                {isLoadingHistory ? <div className="py-12 text-center text-sm text-slate-500">Loading sales history...</div> : customerSales.length === 0 ? <div className="mt-4 rounded-xl border border-dashed border-slate-300 py-12 text-center"><p className="font-medium text-slate-700">No completed sales</p><p className="mt-1 text-sm text-slate-500">Customer purchases will appear here.</p></div> : <div className="mt-4 overflow-x-auto rounded-xl border"><table className="w-full min-w-[800px]"><thead className="bg-slate-50 text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Sale</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Cashier</th><th className="px-4 py-3">Items</th><th className="px-4 py-3">Payment</th><th className="px-4 py-3 text-right">Total</th></tr></thead><tbody className="divide-y">{customerSales.map((sale) => <tr key={sale.id} className="hover:bg-slate-50"><td className="px-4 py-4"><p className="font-medium">{sale.sale_number}</p><p className="mt-1 text-xs text-emerald-600">Completed</p></td><td className="px-4 py-4 text-sm text-slate-600">{formatDate(sale.created_at)}</td><td className="px-4 py-4 text-sm text-slate-600">{sale.cashier_name}</td><td className="px-4 py-4 text-sm">{sale.items.length}</td><td className="px-4 py-4 text-sm">{sale.payments.map((payment) => payment.payment_method === "mpesa" ? "M-PESA" : payment.payment_method.charAt(0).toUpperCase() + payment.payment_method.slice(1)).join(" + ")}</td><td className="px-4 py-4 text-right font-semibold">{formatMoney(sale.total)}</td></tr>)}</tbody></table></div>}
            </div></div>
        
                <CustomerCRMWorkspace
                    customer={selectedCustomer}
                />
</div></div>}
        {showReminder && selectedCustomer && <div className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/50 p-4"><div className="w-full max-w-md rounded-2xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b px-6 py-5"><div><h2 className="font-semibold text-slate-900">Collection Reminder</h2><p className="mt-1 text-xs text-slate-500">{selectedCustomer.name}</p></div><button type="button" disabled={isSavingReminder} onClick={() => setShowReminder(false)} className="text-2xl text-slate-500">Ã—</button></div>
            <div className="space-y-4 p-6"><div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">This records a collection action only. No SMS or WhatsApp message is sent yet.</div><div><label className="mb-2 block text-sm font-medium">Channel</label><select value={reminderChannel} onChange={(event) => setReminderChannel(event.target.value as typeof reminderChannel)} className="w-full rounded-lg border border-slate-300 px-4 py-3"><option value="sms">SMS</option><option value="whatsapp">WhatsApp</option><option value="call">Phone Call</option><option value="manual">Manual</option></select></div><div><label className="mb-2 block text-sm font-medium">Message</label><textarea rows={5} value={reminderMessage} onChange={(event) => setReminderMessage(event.target.value)} className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div>{reminderError && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{reminderError}</div>}<button type="button" disabled={isSavingReminder || !reminderMessage.trim()} onClick={() => void recordCreditReminder()} className="w-full rounded-lg bg-amber-600 px-4 py-3 font-semibold text-white disabled:opacity-50">{isSavingReminder ? "Recording..." : "Record Collection Action"}</button></div>
        </div></div>}
        {showRepayment && selectedCustomer && <div className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/50 p-4"><div className="w-full max-w-md rounded-2xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b px-6 py-5"><div><h2 className="font-semibold text-slate-900">Record Repayment</h2><p className="mt-1 text-xs text-slate-500">{selectedCustomer.name}</p></div><button type="button" disabled={isRepaying} onClick={() => setShowRepayment(false)} className="text-2xl text-slate-500">Ã—</button></div>
            <div className="space-y-4 p-6"><div className="rounded-xl bg-slate-50 p-4"><p className="text-xs text-slate-500">Outstanding Balance</p><p className="mt-1 text-xl font-bold text-slate-900">{formatMoney(selectedCustomer.outstanding_balance)}</p></div>
                <div><label className="mb-2 block text-sm font-medium">Amount</label><input type="number" min="0" step="0.01" value={repaymentAmount} onChange={(event) => setRepaymentAmount(event.target.value)} className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div>
                <div><label className="mb-2 block text-sm font-medium">Payment Method</label><select value={repaymentMethod} onChange={(event) => setRepaymentMethod(event.target.value as "cash" | "mpesa" | "bank")} className="w-full rounded-lg border border-slate-300 px-4 py-3"><option value="cash">Cash</option><option value="mpesa">M-PESA</option><option value="bank">Bank</option></select></div>
                {repaymentMethod !== "cash" && <div><label className="mb-2 block text-sm font-medium">{repaymentMethod === "mpesa" ? "M-PESA" : "Bank"} Reference</label><input value={repaymentReference} onChange={(event) => setRepaymentReference(event.target.value)} placeholder={repaymentMethod === "mpesa" ? "e.g. TQA1234567" : "e.g. BANK-88991"} className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div>}
                {repaymentError && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{repaymentError}</div>}
                <button type="button" disabled={isRepaying} onClick={() => void recordRepayment()} className="w-full rounded-lg bg-emerald-600 px-4 py-3 font-semibold text-white disabled:opacity-50">{isRepaying ? "Recording..." : "Record Repayment"}</button>
            </div>
        </div></div>}
    </AppLayout>;
}

function StatCard({ label, value }: { label: string; value: string }) { return <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p><p className="mt-2 text-2xl font-bold text-slate-900">{value}</p></div>; }
function DetailCard({ label, value }: { label: string; value: string }) { return <div className="rounded-xl bg-slate-50 p-4"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 break-words font-semibold text-slate-900">{value}</p></div>; }

function CustomerFormModal({ title, form, error, isSaving, onChange, onClose, onSave }: { title: string; form: CustomerFormState; error: string; isSaving: boolean; onChange: (field: keyof CustomerFormState, value: string | boolean) => void; onClose: () => void; onSave: () => void }) {
    return <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 p-4"><div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white shadow-xl"><div className="flex items-center justify-between border-b px-6 py-5"><h2 className="text-lg font-semibold">{title}</h2><button type="button" disabled={isSaving} onClick={onClose} className="text-2xl text-slate-500">Ã—</button></div><div className="space-y-4 p-6"><Field label="Customer Name *" value={form.name} onChange={(value) => onChange("name", value)} /><Field label="Phone" value={form.phone} onChange={(value) => onChange("phone", value)} /><Field label="Email" type="email" value={form.email} onChange={(value) => onChange("email", value)} /><Field label="Town" value={form.town} onChange={(value) => onChange("town", value)} /><div><label className="mb-2 block text-sm font-medium text-slate-700">Notes</label><textarea rows={3} value={form.notes} onChange={(event) => onChange("notes", event.target.value)} className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div><label className="flex items-center gap-3 rounded-lg border border-slate-200 p-4"><input type="checkbox" checked={form.allowCredit} onChange={(event) => onChange("allowCredit", event.target.checked)} /><span><strong className="block text-sm text-slate-800">Allow credit purchases</strong><span className="text-xs text-slate-500">Customer can buy now and repay later.</span></span></label>{form.allowCredit && <><Field label="Credit Limit (KES)" type="number" value={form.creditLimit} onChange={(value) => onChange("creditLimit", value)} /><Field label="Credit Terms (Days)" type="number" value={form.credit_days} onChange={(value) => onChange("credit_days", value)} /></>}{error && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}<button type="button" disabled={isSaving || !form.name.trim()} onClick={onSave} className="w-full rounded-lg bg-emerald-600 px-4 py-3 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50">{isSaving ? "Saving..." : "Save Customer"}</button></div></div></div>;
}
function Field({ label, value, type = "text", onChange }: { label: string; value: string; type?: string; onChange: (value: string) => void }) { const id = `customer-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`; return <UIField id={id} label={label}><input type={type} value={value} onChange={(event) => onChange(event.target.value)} className="w-full rounded-lg border border-slate-300 px-4 py-3 outline-none focus:border-brand-600" /></UIField>; }

