import { useEffect, useState } from "react";

import AppLayout from "../components/layout/AppLayout";
import { customerApi, paymentSettlementApi, type Customer, type PaymentOperations, type PaymentProvider, type PaymentSettlement } from "../lib/api";

const filters: PaymentSettlement["status"][] = ["pending", "settled", "failed"];

export default function PaymentSettlementsPage() {
    const [settlements, setSettlements] = useState<PaymentSettlement[]>([]);
    const [statusFilter, setStatusFilter] = useState<PaymentSettlement["status"]>("pending");
    const [loading, setLoading] = useState(true);
    const [busyId, setBusyId] = useState<number | null>(null);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const [selected, setSelected] = useState<PaymentSettlement | null>(null);
    const [action, setAction] = useState<"settle" | "fail" | null>(null);
    const [settlementAmount, setSettlementAmount] = useState("");
    const [processingFee, setProcessingFee] = useState("0.00");
    const [settlementReference, setSettlementReference] = useState("");
    const [settlementDate, setSettlementDate] = useState(new Date().toISOString().slice(0, 10));
    const [failureReason, setFailureReason] = useState("");
    const [customers, setCustomers] = useState<Customer[]>([]);
    const [recoveryCustomerId, setRecoveryCustomerId] = useState<number | null>(null);
    const [providers,setProviders]=useState<PaymentProvider[]>([]); const [operations,setOperations]=useState<PaymentOperations|null>(null); const [providerId,setProviderId]=useState(""); const [importFile,setImportFile]=useState<File|null>(null); const [showProvider,setShowProvider]=useState(false); const [providerName,setProviderName]=useState("");

    async function load() {
        try {
            setLoading(true);
            setError("");
            const [rows,providerRows,ops]=await Promise.all([paymentSettlementApi.list(statusFilter),paymentSettlementApi.providers(),paymentSettlementApi.operations()]);setSettlements(rows);setProviders(providerRows);setOperations(ops);
        } catch (failure: any) {
            setError(failure?.response?.data?.detail || "Unable to load payment settlements.");
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => { void load(); }, [statusFilter]);

    async function handleSettle(settlement: PaymentSettlement) {
        setSelected(settlement); setAction("settle"); setError(""); setSettlementAmount(settlement.expected_amount); setProcessingFee("0.00"); setSettlementReference(""); setSettlementDate(new Date().toISOString().slice(0, 10));
    }

    async function submitSettlement() {
        if (!selected || !settlementReference.trim()) return;
        const expected = Number(selected.expected_amount), received = Number(settlementAmount), fee = Number(processingFee || 0);
        if (!Number.isFinite(received) || !Number.isFinite(fee) || Math.abs(received + fee - expected) > 0.001) { setError(selected.payment_method === "card" ? "Bank amount plus processing fee must equal the original card payment." : "Cleared amount must equal the cheque payment."); return; }
        try {
            setBusyId(selected.id); setError(""); setSuccess("");
            await paymentSettlementApi.settle(selected.id, {
                settled_amount: Number(settlementAmount).toFixed(2), processing_fee: selected.payment_method === "card" ? Number(processingFee || 0).toFixed(2) : "0.00",
                settlement_reference: settlementReference.trim(), settlement_date: settlementDate,
            });
            const bank = Number(settlementAmount), fee = selected.payment_method === "card" ? Number(processingFee || 0) : 0;
            setSuccess(selected.payment_method === "card" ? `Settlement posted — Bank +KES ${bank.toLocaleString("en-KE")}, Processing Fees +KES ${fee.toLocaleString("en-KE")}, Card Clearing -KES ${Number(selected.expected_amount).toLocaleString("en-KE")}.` : `Settlement posted — Bank +KES ${bank.toLocaleString("en-KE")}, Cheques Receivable -KES ${Number(selected.expected_amount).toLocaleString("en-KE")}.`);
            setAction(null); setSelected(null); await load();
        } catch (failure: any) {
            setError(failure?.response?.data?.detail || "Unable to settle payment.");
        } finally { setBusyId(null); }
    }

    async function handleFail(settlement: PaymentSettlement) {
        setSelected(settlement); setAction("fail"); setFailureReason(""); setRecoveryCustomerId(null); setError("");
        if (settlement.payment_method === "cheque") { try { setCustomers(await customerApi.list(undefined, true)); } catch { setError("Unable to load customers for bounced-cheque recovery."); } }
    }

    async function submitFailure() {
        if (!selected || failureReason.trim().length < 3) return;
        if (selected.payment_method === "cheque" && !recoveryCustomerId) { setError("Select the customer responsible for the bounced cheque."); return; }
        try {
            setBusyId(selected.id); setError(""); setSuccess("");
            await paymentSettlementApi.fail(selected.id, { reason: failureReason.trim(), recovery_customer_id: recoveryCustomerId || undefined });
            setSuccess(selected.payment_method === "cheque" ? "Bounced cheque posted to Accounts Receivable for the selected customer." : "Card settlement marked failed for finance investigation."); setAction(null); setSelected(null); await load();
        } catch (failure: any) {
            setError(failure?.response?.data?.detail || "Unable to mark settlement as failed.");
        } finally { setBusyId(null); }
    }

    async function importSettlements(){if(!providerId||!importFile)return setError("Choose a provider and CSV file.");try{setLoading(true);const result=await paymentSettlementApi.importCsv(Number(providerId),importFile);setSuccess(`Imported ${result.row_count} rows: ${result.matched_count} automatically reconciled, ${result.exception_count} exceptions.`);setImportFile(null);await load();}catch(e:any){setError(e?.response?.data?.detail||"Settlement import failed.");}finally{setLoading(false)}}
    async function createProvider(){if(!providerName.trim())return;try{await paymentSettlementApi.createProvider({name:providerName.trim(),provider_type:"gateway",settlement_format:"csv",reference_column:"reference",amount_column:"amount",fee_column:"fee",date_column:"date",is_active:true});setProviderName("");setShowProvider(false);await load();}catch(e:any){setError(e?.response?.data?.detail||"Unable to create provider.")}}

    return <AppLayout><div className="space-y-6">
        <header><h1 className="text-2xl font-semibold text-slate-900">Payment Settlements</h1><p className="mt-1 text-sm text-slate-500">Review card settlements and cheque clearances without changing completed sales.</p></header>
        <div className="grid gap-4 sm:grid-cols-4">{["pending","settled","failed"].map(key=><div key={key} className="rounded-xl border bg-white p-4"><p className="text-xs uppercase text-slate-500">{key}</p><p className="mt-1 text-xl font-bold">KES {Number(operations?.settlements?.[key]?.amount||0).toLocaleString("en-KE")}</p><p className="text-xs text-slate-500">{operations?.settlements?.[key]?.count||0} transactions</p></div>)}<div className="rounded-xl border bg-white p-4"><p className="text-xs uppercase text-slate-500">Open disputes</p><p className="mt-1 text-xl font-bold text-red-700">{operations?.open_disputes||0}</p></div></div>
        <section className="rounded-xl border bg-white p-5"><div className="flex flex-wrap items-end gap-3"><label className="min-w-52 text-sm font-medium">Gateway / bank provider<select value={providerId} onChange={e=>setProviderId(e.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2"><option value="">Choose provider</option>{providers.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label><label className="text-sm font-medium">Settlement CSV<input type="file" accept=".csv,text/csv" onChange={e=>setImportFile(e.target.files?.[0]||null)} className="mt-1 block rounded-lg border px-3 py-2"/></label><button onClick={()=>void importSettlements()} className="rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white">Import & reconcile</button><button onClick={()=>setShowProvider(!showProvider)} className="rounded-lg border px-4 py-2.5 text-sm font-semibold">Configure provider</button></div>{showProvider&&<div className="mt-4 flex gap-2"><input value={providerName} onChange={e=>setProviderName(e.target.value)} placeholder="Provider name" className="rounded-lg border px-3 py-2"/><button onClick={()=>void createProvider()} className="rounded-lg bg-brand-600 px-4 py-2 text-white">Add CSV provider</button></div>}<p className="mt-3 text-xs text-slate-500">CSV columns: reference, amount, fee, date (YYYY-MM-DD). Matching uses the unique POS reference and validates amount plus fee.</p></section>
        <div className="flex gap-2 overflow-x-auto">{filters.map((filter) => <button key={filter} type="button" onClick={() => setStatusFilter(filter)} className={`rounded-lg border px-4 py-2 text-sm font-medium capitalize ${statusFilter === filter ? "bg-brand-600 text-white" : "bg-white"}`}>{filter}</button>)}</div>
        {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
        {success && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{success}</div>}
        <div className="overflow-x-auto rounded-xl border bg-white"><table className="min-w-full text-sm"><thead className="bg-slate-50"><tr>{["Sale", "Type", "Amount", "POS Ref", "Status", "Reviewed By", "Action"].map((label) => <th key={label} className={`px-4 py-3 text-left ${label === "Amount" || label === "Action" ? "text-right" : ""}`}>{label}</th>)}</tr></thead><tbody>
            {loading ? <tr><td colSpan={7} className="px-4 py-12 text-center text-slate-500">Loading settlements…</td></tr> : settlements.length === 0 ? <tr><td colSpan={7} className="px-4 py-12 text-center text-slate-500">No {statusFilter} settlements.</td></tr> : settlements.map((settlement) => <tr key={settlement.id} className="border-t">
                <td className="px-4 py-3 font-medium">{settlement.sale_number}</td><td className="px-4 py-3 uppercase">{settlement.payment_method}</td><td className="px-4 py-3 text-right font-semibold">KES {Number(settlement.expected_amount).toLocaleString("en-KE", { minimumFractionDigits: 2 })}</td><td className="px-4 py-3">{settlement.payment_reference || "—"}</td><td className="px-4 py-3 capitalize">{settlement.status}</td><td className="px-4 py-3">{settlement.reviewed_by_name || "—"}</td>
                <td className="px-4 py-3 text-right">{settlement.status === "pending" && <div className="flex justify-end gap-2"><button type="button" disabled={busyId !== null} onClick={() => void handleSettle(settlement)} className="rounded-lg bg-emerald-600 px-3 py-2 text-white disabled:opacity-40">Settle</button><button type="button" disabled={busyId !== null} onClick={() => void handleFail(settlement)} className="rounded-lg bg-red-600 px-3 py-2 text-white disabled:opacity-40">Fail</button></div>}</td>
            </tr>)}</tbody></table></div>
        {selected && action && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"><div className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-xl"><div><h2 className="text-lg font-semibold">{action === "settle" ? selected.payment_method === "card" ? "Settle Card Payment" : "Clear Cheque" : selected.payment_method === "cheque" ? "Record Bounced Cheque" : "Fail Card Settlement"}</h2><p className="text-sm text-slate-500">Original payment: KES {Number(selected.expected_amount).toLocaleString("en-KE", { minimumFractionDigits: 2 })}</p></div>{action === "settle" ? <><label className="block text-sm font-medium">{selected.payment_method === "card" ? "Bank amount received" : "Cleared amount"}<input type="number" min="0" step="0.01" value={settlementAmount} onChange={(event) => setSettlementAmount(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" /></label>{selected.payment_method === "card" && <label className="block text-sm font-medium">Processor fee<input type="number" min="0" step="0.01" value={processingFee} onChange={(event) => setProcessingFee(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" /></label>}<label className="block text-sm font-medium">Bank reference<input value={settlementReference} onChange={(event) => setSettlementReference(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" /></label><label className="block text-sm font-medium">Settlement date<input type="date" value={settlementDate} onChange={(event) => setSettlementDate(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" /></label></> : <><label className="block text-sm font-medium">Failure reason<textarea value={failureReason} onChange={(event) => setFailureReason(event.target.value)} rows={3} className="mt-1 w-full rounded-lg border px-3 py-2" /></label>{selected.payment_method === "cheque" && <label className="block text-sm font-medium">Customer responsible<select value={recoveryCustomerId ?? ""} onChange={(event) => setRecoveryCustomerId(event.target.value ? Number(event.target.value) : null)} className="mt-1 w-full rounded-lg border px-3 py-2"><option value="">Select customer</option>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}{customer.phone ? ` — ${customer.phone}` : ""}</option>)}</select></label>}</>}<div className="flex justify-end gap-2"><button type="button" disabled={busyId !== null} onClick={() => { setAction(null); setSelected(null); }} className="rounded-lg border px-4 py-2">Cancel</button><button type="button" disabled={busyId !== null} onClick={() => void (action === "settle" ? submitSettlement() : submitFailure())} className={`rounded-lg px-4 py-2 font-medium text-white disabled:opacity-40 ${action === "settle" ? "bg-emerald-600" : "bg-red-600"}`}>{busyId ? "Processing…" : action === "settle" ? "Post Settlement" : selected.payment_method === "cheque" ? "Confirm Bounced Cheque" : "Mark Failed"}</button></div></div></div>}
    </div></AppLayout>;
}
