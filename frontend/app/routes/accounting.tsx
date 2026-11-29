import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import AppLayout from "../components/layout/AppLayout";
import { useConfirm } from "../components/ui/ConfirmDialog";
import {
    accountingApi,
    type AccountingAccount,
    type BalanceSheet,
    type GeneralLedger,
    type JournalEntry,
    type ProfitLoss,
    type TrialBalance,
    type AccountsReceivableReport,
    type AccountsPayableReport,
    type CashFlowReport,
    type VATReport,
    type FinancialYear,
    type AccountingPeriod,
    type AccountingPolicy,
} from "../lib/api";

type Tab =
    | "overview"
    | "accounts"
    | "journals"
    | "receivables"
    | "payables"
    | "cash-flow"
    | "vat"
    | "ledger"
    | "trial"
    | "profit"
    | "balance"
    | "operations";
const money = (value: string | number | null | undefined) =>
    new Intl.NumberFormat("en-KE", { style: "currency", currency: "KES" }).format(
        Number(value || 0),
    );

export default function Accounting() {
    const confirm = useConfirm();
    const [tab, setTab] = useState<Tab>("overview");
    const [accounts, setAccounts] = useState<AccountingAccount[]>([]);
    const [journals, setJournals] = useState<JournalEntry[]>([]);
    const [trial, setTrial] = useState<TrialBalance | null>(null);
    const [profit, setProfit] = useState<ProfitLoss | null>(null);
    const [balance, setBalance] = useState<BalanceSheet | null>(null);
    const [receivables, setReceivables] = useState<AccountsReceivableReport | null>(null);
    const [payables, setPayables] = useState<AccountsPayableReport | null>(null);
    const [cashFlow, setCashFlow] = useState<CashFlowReport | null>(null);
    const [vat, setVat] = useState<VATReport | null>(null);
    const [ledger, setLedger] = useState<GeneralLedger | null>(null);
    const [accountId, setAccountId] = useState("");
    const [dateFrom, setDateFrom] = useState("");
    const [dateTo, setDateTo] = useState("");
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [years,setYears]=useState<FinancialYear[]>([]); const [periods,setPeriods]=useState<AccountingPeriod[]>([]); const [policy,setPolicy]=useState<AccountingPolicy|null>(null); const [yearForm,setYearForm]=useState({name:"",start_date:"",end_date:""});

    async function refresh() {
        setLoading(true);
        setError("");
        try {
            const [accountData, journalData, trialData, profitData, balanceData, arData, apData, cashData, vatData] =
                await Promise.all([
                    accountingApi.accounts(),
                    accountingApi.journals(),
                    accountingApi.trialBalance(
                        dateFrom || undefined,
                        dateTo || undefined,
                    ),
                    accountingApi.profitLoss(dateFrom || undefined, dateTo || undefined),
                    accountingApi.balanceSheet(dateTo || undefined),
                    accountingApi.accountsReceivable(dateTo || undefined),
                    accountingApi.accountsPayable(dateTo || undefined),
                    accountingApi.cashFlow(dateFrom || undefined, dateTo || undefined),
                    accountingApi.vatReport(dateFrom || undefined, dateTo || undefined),
                ]);
            setAccounts(accountData);
            setJournals(journalData);
            setTrial(trialData);
            setProfit(profitData);
            setBalance(balanceData);
            setReceivables(arData); setPayables(apData);
            setCashFlow(cashData); setVat(vatData);
            setAccountId((current) => current || String(accountData[0]?.id || ""));
            const [yearRows,periodRows,policyRow]=await Promise.all([accountingApi.resources<FinancialYear>("financial-years"),accountingApi.resources<AccountingPeriod>("periods"),accountingApi.policy()]);setYears(yearRows);setPeriods(periodRows);setPolicy(policyRow);
        } catch (requestError: any) {
            setError(
                requestError?.response?.data?.detail ||
                "Unable to load accounting data.",
            );
        } finally {
            setLoading(false);
        }
    }
    async function loadLedger() {
        if (!accountId) return;
        setLoading(true);
        setError("");
        try {
            setLedger(
                await accountingApi.generalLedger(
                    Number(accountId),
                    dateFrom || undefined,
                    dateTo || undefined,
                ),
            );
        } catch (requestError: any) {
            setError(
                requestError?.response?.data?.detail ||
                "Unable to load the general ledger.",
            );
        } finally {
            setLoading(false);
        }
    }
    async function postJournal(id: number) {
        try {
            await accountingApi.postJournal(id);
            await refresh();
        } catch (requestError: any) {
            setError(
                requestError?.response?.data?.detail || "Unable to post journal.",
            );
        }
    }
    async function reverseJournal(id: number) {
        let reason = "";
        const confirmed = await confirm({
            title: "Reverse this journal?",
            message: "A reversing journal entry will be created and this action will be recorded in the audit trail.",
            confirmLabel: "Reverse journal",
            variant: "danger",
            input: { label: "Reason for reversal", placeholder: "Explain why this journal is being reversed", required: true },
            onConfirmInput: (value) => { reason = value; },
        });
        if (!confirmed || !reason) return;
        try {
            await accountingApi.reverseJournal(id, { reason: reason.trim() });
            await refresh();
        } catch (requestError: any) {
            setError(
                requestError?.response?.data?.detail || "Unable to reverse journal.",
            );
        }
    }
    useEffect(() => {
        void refresh();
    }, []);
    const posted = useMemo(
        () => journals.filter((item) => item.status === "posted").length,
        [journals],
    );
    const drafts = journals.length - posted;
    const tabs: { id: Tab; label: string }[] = [
        { id: "overview", label: "Overview" },
        { id: "accounts", label: "Chart of Accounts" },
        { id: "journals", label: "Journals" },
        { id: "receivables", label: "Receivables" },
        { id: "payables", label: "Payables" },
        { id: "cash-flow", label: "Cash Flow" },
        { id: "vat", label: "VAT" },
        { id: "ledger", label: "General Ledger" },
        { id: "trial", label: "Trial Balance" },
        { id: "profit", label: "Profit & Loss" },
        { id: "balance", label: "Balance Sheet" },
        { id: "operations", label: "Controls & Operations" },
    ];
    return (
        <AppLayout>
            <div className="space-y-6">
                <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                        <h1 className="text-2xl font-bold text-slate-900">Advanced Accounting</h1>
                        <p className="mt-1 text-sm text-slate-500">
                            Journals, ledgers, controls and formal financial statements.
                        </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                        <Link to="/payment-settlements" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">Settlements</Link>
                        <Link to="/payment-approvals" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">Approvals</Link>
                        <Link to="/payment-audit" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">Payment Audit</Link>
                        <button type="button" onClick={() => void refresh()} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">Refresh</button>
                    </div>
                </header>
                <nav
                    className="flex overflow-x-auto border-b border-slate-200"
                    role="tablist"
                >
                    {tabs.map((item) => (
                        <button
                            key={item.id}
                            role="tab"
                            aria-selected={tab === item.id}
                            onClick={() => setTab(item.id)}
                            className={`shrink-0 border-b-2 px-4 py-3 text-sm font-semibold ${tab === item.id ? "border-slate-900 text-slate-900" : "border-transparent text-slate-500"}`}
                        >
                            {item.label}
                        </button>
                    ))}
                </nav>
                {error && (
                    <p
                        role="alert"
                        className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
                    >
                        {error}
                    </p>
                )}
                <section className="rounded-xl border border-slate-200 bg-white p-5">
                    <div className="flex flex-wrap items-end gap-4">
                        <DateInput label="From" value={dateFrom} onChange={setDateFrom} />
                        <DateInput label="To / As of" value={dateTo} onChange={setDateTo} />
                        <button
                            type="button"
                            onClick={() => void refresh()}
                            className="rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white"
                        >
                            Apply Filter
                        </button>
                    </div>
                </section>
                {loading && (
                    <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-500">
                        Loading...
                    </p>
                )}
                {tab === "overview" && (
                    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                        <Stat label="Accounts" value={String(accounts.length)} />
                        <Stat label="Posted Journals" value={String(posted)} />
                        <Stat label="Draft Journals" value={String(drafts)} />
                        <Stat label="Net Profit" value={money(profit?.net_profit)} />
                        <Stat label="Total Assets" value={money(balance?.assets.total)} />
                        <Stat
                            label="Liabilities"
                            value={money(balance?.liabilities.total)}
                        />
                        <Stat label="Equity" value={money(balance?.equity.total)} />
                        <Stat
                            label={balance?.is_balanced ? "Balanced" : "Difference"}
                            value={money(balance?.difference)}
                        />
                    </div>
                )}
                {tab === "accounts" && (
                    <Panel title="Chart of Accounts">
                        <Table headers={["Code", "Account", "Type", "System", "Status"]}>
                            {accounts.map((account) => (
                                <tr key={account.id}>
                                    <Cell value={account.code} strong />
                                    <Cell value={account.name} />
                                    <Cell value={account.account_type} />
                                    <Cell value={account.is_system ? "Yes" : "No"} />
                                    <Cell value={account.is_active ? "Active" : "Inactive"} />
                                </tr>
                            ))}
                        </Table>
                    </Panel>
                )}
                {tab === "journals" && (
                    <Panel title="Journal Entries">
                        <Table
                            headers={[
                                "Date",
                                "Entry",
                                "Source",
                                "Debit",
                                "Credit",
                                "Status",
                                "Action",
                            ]}
                        >
                            {journals.map((journal) => (
                                <tr key={journal.id}>
                                    <Cell value={journal.entry_date} />
                                    <td className="px-5 py-3">
                                        <b>{journal.entry_number}</b>
                                        <p className="text-xs text-slate-500">
                                            {journal.description}
                                        </p>
                                        {journal.is_reversed && (
                                            <p className="mt-1 text-xs font-semibold text-amber-700">
                                                Reversed
                                            </p>
                                        )}
                                        {journal.source_type === "reversal" &&
                                            journal.reversed_from_number && (
                                                <p className="mt-1 text-xs text-amber-700">
                                                    Reverses {journal.reversed_from_number}
                                                </p>
                                            )}
                                    </td>
                                    <Cell value={journal.source_type} />
                                    <Cell value={money(journal.total_debit)} right />
                                    <Cell value={money(journal.total_credit)} right />
                                    <Cell value={journal.status} />
                                    <td className="px-5 py-3">
                                        {journal.status === "draft" && (
                                            <button
                                                type="button"
                                                onClick={() => void postJournal(journal.id)}
                                                className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white"
                                            >
                                                Post
                                            </button>
                                        )}
                                        {journal.status === "posted" &&
                                            journal.source_type !== "reversal" &&
                                            !journal.is_reversed && (
                                                <button
                                                    type="button"
                                                    onClick={() => void reverseJournal(journal.id)}
                                                    className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                                                >
                                                    Reverse
                                                </button>
                                            )}
                                        {journal.source_type === "reversal" && (
                                            <span className="text-xs font-semibold text-amber-700">
                                                Reversal
                                            </span>
                                        )}
                                    </td>
                                </tr>
                            ))}
                        </Table>
                    </Panel>
                )}
                {tab === "operations" && <AccountingOperations years={years} periods={periods} policy={policy} form={yearForm} setForm={setYearForm} refresh={refresh} setError={setError} setPolicy={setPolicy} />}
                {tab === "receivables" && <ReceivablesView data={receivables} />}
                {tab === "payables" && <PayablesView data={payables} />}
                {tab === "cash-flow" && <CashFlowView data={cashFlow} />}
                {tab === "vat" && <VATView data={vat} />}
                {tab === "ledger" && (
                    <div className="space-y-4">
                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <label className="block text-sm font-medium">
                                Account
                                <select
                                    value={accountId}
                                    onChange={(event) => setAccountId(event.target.value)}
                                    className="mt-1 block w-full max-w-lg rounded-lg border border-slate-300 px-4 py-2.5"
                                >
                                    {accounts.map((account) => (
                                        <option key={account.id} value={account.id}>
                                            {account.code} - {account.name}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <button
                                type="button"
                                onClick={() => void loadLedger()}
                                className="mt-4 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white"
                            >
                                Load Ledger
                            </button>
                        </section>
                        {ledger && (
                            <>
                                <div className="grid gap-4 sm:grid-cols-3">
                                    <Stat label="Opening" value={money(ledger.opening.balance)} />
                                    <Stat
                                        label="Period Debit"
                                        value={money(ledger.period.debit)}
                                    />
                                    <Stat label="Closing" value={money(ledger.closing_balance)} />
                                </div>
                                <Panel
                                    title={`${ledger.account.code} - ${ledger.account.name}`}
                                >
                                    <Table
                                        headers={[
                                            "Date",
                                            "Entry",
                                            "Description",
                                            "Debit",
                                            "Credit",
                                            "Balance",
                                        ]}
                                    >
                                        {ledger.transactions.map((line, index) => (
                                            <tr key={`${line.journal_id}-${index}`}>
                                                <Cell value={line.entry_date} />
                                                <Cell value={line.entry_number} />
                                                <Cell value={line.description} />
                                                <Cell value={money(line.debit)} right />
                                                <Cell value={money(line.credit)} right />
                                                <Cell
                                                    value={money(line.running_balance)}
                                                    right
                                                    strong
                                                />
                                            </tr>
                                        ))}
                                    </Table>
                                </Panel>
                            </>
                        )}
                    </div>
                )}
                {tab === "trial" && <TrialView data={trial} />}
                {tab === "profit" && <ProfitView data={profit} />}
                {tab === "balance" && <BalanceView data={balance} />}
            </div>
        </AppLayout>
    );
}

function AccountingOperations({years,periods,policy,form,setForm,refresh,setError,setPolicy}:{years:FinancialYear[];periods:AccountingPeriod[];policy:AccountingPolicy|null;form:{name:string;start_date:string;end_date:string};setForm:(v:{name:string;start_date:string;end_date:string})=>void;refresh:()=>Promise<void>;setError:(v:string)=>void;setPolicy:(v:AccountingPolicy)=>void}) {
    async function createYear(){try{await accountingApi.createResource("financial-years",form);setForm({name:"",start_date:"",end_date:""});await refresh();}catch(e:any){setError(e?.response?.data?.detail||"Unable to create financial year.")}}
    async function periodAction(id:number,action:"lock"|"close"|"reopen"){try{await accountingApi.periodAction(id,action);await refresh();}catch(e:any){setError(e?.response?.data?.detail||"Unable to update period.")}}
    return <div className="space-y-6"><Panel title="Financial years and month-end"><div className="grid gap-3 md:grid-cols-4"><input placeholder="2026 Financial Year" value={form.name} onChange={e=>setForm({...form,name:e.target.value})} className="rounded-lg border px-3 py-2"/><input type="date" value={form.start_date} onChange={e=>setForm({...form,start_date:e.target.value})} className="rounded-lg border px-3 py-2"/><input type="date" value={form.end_date} onChange={e=>setForm({...form,end_date:e.target.value})} className="rounded-lg border px-3 py-2"/><button onClick={()=>void createYear()} className="rounded-lg bg-slate-900 px-4 py-2 text-white">Create year</button></div><div className="mt-4 space-y-2">{years.map(y=><div key={y.id} className="flex flex-wrap items-center justify-between rounded-lg border p-3"><span><b>{y.name}</b> · {y.start_date} – {y.end_date} · {y.status}</span><div className="flex gap-2">{y.status==="open"&&<><button onClick={()=>void accountingApi.yearAction(y.id,"generate_periods").then(refresh)} className="rounded border px-3 py-1 text-sm">Generate months</button><button onClick={()=>void accountingApi.yearAction(y.id,"close").then(refresh).catch((e:any)=>setError(e?.response?.data?.detail||"Unable to close year."))} className="rounded bg-amber-700 px-3 py-1 text-sm text-white">Year-end close</button></>}</div></div>)}</div></Panel><Panel title="Accounting periods"><Table headers={["Period","Dates","Status","Controls"]}>{periods.map(p=><tr key={p.id}><Cell value={p.name} strong/><Cell value={`${p.start_date} – ${p.end_date}`}/><Cell value={p.status}/><td className="px-5 py-3"><div className="flex gap-2">{p.status==="open"&&<><button onClick={()=>void periodAction(p.id,"lock")} className="rounded border px-2 py-1 text-xs">Lock</button><button onClick={()=>void periodAction(p.id,"close")} className="rounded bg-slate-900 px-2 py-1 text-xs text-white">Close month</button></>}{p.status!=="open"&&<button onClick={()=>void periodAction(p.id,"reopen")} className="rounded border px-2 py-1 text-xs">Owner reopen</button>}</div></td></tr>)}</Table></Panel>{policy&&<Panel title="Accounting policies"><div className="grid gap-4 md:grid-cols-3"><label className="text-sm">Inventory valuation<select value={policy.method} onChange={e=>setPolicy({...policy,method:e.target.value as AccountingPolicy["method"]})} className="mt-1 w-full rounded-lg border px-3 py-2"><option value="weighted_average">Weighted average</option><option value="fifo">FIFO</option></select></label><label className="text-sm">Loyalty accounting<select value={policy.loyalty_treatment} onChange={e=>setPolicy({...policy,loyalty_treatment:e.target.value as AccountingPolicy["loyalty_treatment"]})} className="mt-1 w-full rounded-lg border px-3 py-2"><option value="contra_revenue">Contra revenue</option><option value="deferred_revenue">Deferred revenue</option></select></label><button onClick={()=>void accountingApi.savePolicy(policy).then(setPolicy)} className="self-end rounded-lg bg-blue-700 px-4 py-2 text-white">Save policies</button></div><p className="mt-4 text-sm text-slate-500">Bank accounts, statement imports, budgets, fixed assets, expenses, supplier bills, customer invoices, notes, petty cash and cost centres are available through the accounting operations API and share the locked-period ledger controls.</p></Panel>}</div>
}

function Panel({
    title,
    children,
}: {
    title: string;
    children: React.ReactNode;
}) {
    return (
        <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <h2 className="border-b border-slate-200 p-5 font-semibold text-slate-900">
                {title}
            </h2>
            {children}
        </section>
    );
}
function Table({
    headers,
    children,
}: {
    headers: string[];
    children: React.ReactNode;
}) {
    return (
        <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                        {headers.map((header) => (
                            <th key={header} className="px-5 py-3">
                                {header}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">{children}</tbody>
            </table>
        </div>
    );
}
function Cell({
    value,
    right = false,
    strong = false,
}: {
    value: string;
    right?: boolean;
    strong?: boolean;
}) {
    return (
        <td
            className={`px-5 py-3 ${right ? "text-right" : ""} ${strong ? "font-semibold" : ""}`}
        >
            {value}
        </td>
    );
}
function Stat({ label, value }: { label: string; value: string }) {
    return (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                {label}
            </p>
            <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
        </div>
    );
}
function DateInput({
    label,
    value,
    onChange,
}: {
    label: string;
    value: string;
    onChange: (value: string) => void;
}) {
    return (
        <label className="text-sm font-medium text-slate-700">
            {label}
            <input
                type="date"
                value={value}
                onChange={(event) => onChange(event.target.value)}
                className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
            />
        </label>
    );
}
function TrialView({ data }: { data: TrialBalance | null }) {
    return (
        <Panel title="Trial Balance">
            <Table
                headers={[
                    "Account",
                    "Opening Dr",
                    "Opening Cr",
                    "Period Dr",
                    "Period Cr",
                    "Closing Dr",
                    "Closing Cr",
                ]}
            >
                {data?.rows.map((row) => (
                    <tr key={row.account_id}>
                        <Cell value={`${row.code} ${row.name}`} strong />
                        {[
                            row.opening_debit,
                            row.opening_credit,
                            row.period_debit,
                            row.period_credit,
                            row.closing_debit,
                            row.closing_credit,
                        ].map((value, index) => (
                            <Cell key={index} value={money(value)} right />
                        ))}
                    </tr>
                ))}
                {data && (
                    <tr className="bg-slate-50">
                        {["TOTAL", ...Object.values(data.totals).map(money)].map(
                            (value, index) => (
                                <Cell key={index} value={value} right={index > 0} strong />
                            ),
                        )}
                    </tr>
                )}
            </Table>
        </Panel>
    );
}
function FinancialSection({
    title,
    rows,
    total,
}: {
    title: string;
    rows: { code: string; name: string; amount: string }[];
    total: string;
}) {
    return (
        <Panel title={title}>
            <div className="divide-y">
                {rows.map((row) => (
                    <div
                        className="flex justify-between px-5 py-3 text-sm"
                        key={`${row.code}-${row.name}`}
                    >
                        <span>
                            <b>{row.code}</b> {row.name}
                        </span>
                        <b>{money(row.amount)}</b>
                    </div>
                ))}
                <div className="flex justify-between bg-slate-50 px-5 py-4 font-bold">
                    <span>Total</span>
                    <span>{money(total)}</span>
                </div>
            </div>
        </Panel>
    );
}
function ProfitView({ data }: { data: ProfitLoss | null }) {
    return (
        data && (
            <div className="grid gap-5 lg:grid-cols-2">
                <FinancialSection
                    title="Revenue"
                    rows={data.revenue.accounts}
                    total={data.revenue.total}
                />
                <FinancialSection
                    title="Expenses"
                    rows={data.expenses.accounts}
                    total={data.expenses.total}
                />
                <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
                    <p className="text-sm text-slate-500">Net Profit / Loss</p>
                    <p className="mt-2 text-3xl font-bold">{money(data.net_profit)}</p>
                </div>
            </div>
        )
    );
}
function BalanceView({ data }: { data: BalanceSheet | null }) {
    return (
        data && (
            <div className="space-y-5">
                <div className="grid gap-5 lg:grid-cols-3">
                    <FinancialSection
                        title="Assets"
                        rows={data.assets.accounts}
                        total={data.assets.total}
                    />
                    <FinancialSection
                        title="Liabilities"
                        rows={data.liabilities.accounts}
                        total={data.liabilities.total}
                    />
                    <FinancialSection
                        title="Equity"
                        rows={[
                            ...data.equity.accounts,
                            {
                                code: "",
                                name: "Current Earnings",
                                amount: data.equity.current_earnings,
                            },
                        ]}
                        total={data.equity.total}
                    />
                </div>
                <div className="grid gap-4 sm:grid-cols-3">
                    <Stat label="Assets" value={money(data.assets.total)} />
                    <Stat
                        label="Liabilities + Equity"
                        value={money(data.total_liabilities_and_equity)}
                    />
                    <Stat
                        label={data.is_balanced ? "Balanced" : "Difference"}
                        value={money(data.difference)}
                    />
                </div>
            </div>
        )
    );
}

function ReceivablesView({ data }: { data: AccountsReceivableReport | null }) {
    if (!data) return null;
    return <div className="space-y-5"><div className="grid gap-4 md:grid-cols-3"><Stat label="Total Receivables" value={money(data.summary.total_outstanding)} /><Stat label="Overdue" value={money(data.summary.total_overdue)} /><Stat label="Customers Owing" value={String(data.summary.customer_count)} /></div><div className="grid gap-3 md:grid-cols-5">{Object.entries(data.aging).map(([key, value]) => <Stat key={key} label={key === "current" ? "Current" : `${key.replace("_", "–")} Days`} value={money(value)} />)}</div><Panel title="Customer Receivables"><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs uppercase text-slate-500"><th className="p-3">Customer</th><th>Phone</th><th className="text-right">Outstanding</th><th className="text-right">Overdue</th><th className="text-right">Days</th></tr></thead><tbody>{data.rows.map(row => <tr key={row.customer_id} className="border-t"><td className="p-3 font-semibold">{row.customer_name}</td><td>{row.phone || "-"}</td><td className="text-right">{money(row.outstanding)}</td><td className="text-right">{money(row.overdue)}</td><td className="text-right">{row.days_overdue}</td></tr>)}</tbody></table></div></Panel></div>;
}
function PayablesView({ data }: { data: AccountsPayableReport | null }) {
    if (!data) return null;
    return <div className="space-y-5"><div className="grid gap-4 md:grid-cols-2"><Stat label="Total Payables" value={money(data.summary.total_outstanding)} /><Stat label="Suppliers Owed" value={String(data.summary.supplier_count)} /></div><Panel title="Supplier Payables"><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs uppercase text-slate-500"><th className="p-3">Supplier</th><th className="text-right">Purchases</th><th className="text-right">Payments</th><th className="text-right">Returns</th><th className="text-right">Outstanding</th></tr></thead><tbody>{data.rows.map(row => <tr key={row.supplier_id} className="border-t"><td className="p-3 font-semibold">{row.supplier_name}</td><td className="text-right">{money(row.purchase_total)}</td><td className="text-right">{money(row.payments)}</td><td className="text-right">{money(row.returns)}</td><td className="text-right font-bold">{money(row.outstanding)}</td></tr>)}</tbody></table></div></Panel></div>;
}
function CashFlowView({ data }: { data: CashFlowReport | null }) { if (!data) return null; return <div className="space-y-5"><div className="grid gap-4 md:grid-cols-4"><Stat label="Operating Cash" value={money(data.operating.net)} /><Stat label="Investing Cash" value={money(data.investing.net)} /><Stat label="Financing Cash" value={money(data.financing.net)} /><Stat label="Net Cash Change" value={money(data.net_cash_change)} /></div><Panel title="Cash Movements"><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr><th className="p-3 text-left">Date</th><th>Journal</th><th>Account</th><th>Category</th><th className="text-right">Inflow</th><th className="text-right">Outflow</th></tr></thead><tbody>{data.transactions.map((row, index) => <tr key={`${row.journal_number}-${index}`} className="border-t"><td className="p-3">{row.date}</td><td>{row.journal_number}</td><td>{row.account_code} {row.account_name}</td><td className="capitalize">{row.category}</td><td className="text-right">{money(row.inflow)}</td><td className="text-right">{money(row.outflow)}</td></tr>)}</tbody></table></div></Panel></div>; }
function VATView({ data }: { data: VATReport | null }) { if (!data) return null; return <div className="space-y-5"><div className="grid gap-4 md:grid-cols-3"><Stat label="Output VAT" value={money(data.summary.output_vat)} /><Stat label="Input VAT" value={money(data.summary.input_vat)} /><Stat label={data.summary.position === "credit" ? "VAT Credit" : "VAT Payable"} value={money(Math.abs(Number(data.summary.net_vat_payable)))} /></div><Panel title="VAT Position"><p className="text-xl font-bold capitalize">{data.summary.position}</p></Panel></div>; }
