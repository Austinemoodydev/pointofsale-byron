import { useEffect, useState } from "react";

import AppLayout from "../components/layout/AppLayout";
import { posSalesApi, type SalePaymentOverrideApproval } from "../lib/api";

export default function PaymentApprovalsPage() {
    const [approvals, setApprovals] = useState<SalePaymentOverrideApproval[]>([]);
    const [loading, setLoading] = useState(true);
    const [busyId, setBusyId] = useState<number | null>(null);
    const [error, setError] = useState("");
    const [notes, setNotes] = useState<Record<number, string>>({});

    async function load() {
        try {
            setLoading(true);
            setError("");
            setApprovals(await posSalesApi.pendingPaymentOverrides());
        } catch (failure: any) {
            setError(failure?.response?.data?.detail || "Unable to load payment approvals.");
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => { void load(); }, []);

    async function review(approval: SalePaymentOverrideApproval, decision: "approved" | "rejected") {
        try {
            setBusyId(approval.id);
            setError("");
            await posSalesApi.reviewPaymentOverride(approval.id, decision, notes[approval.id] || "");
            await load();
        } catch (failure: any) {
            setError(failure?.response?.data?.detail || "Unable to review payment approval.");
        } finally {
            setBusyId(null);
        }
    }

    return <AppLayout><div className="space-y-6">
        <header className="flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-semibold text-slate-900">Payment Approvals</h1><p className="mt-1 text-sm text-slate-500">Approve restricted tenders requested by cashiers in your branch.</p></div><button type="button" onClick={() => void load()} className="rounded-lg border bg-white px-4 py-2 text-sm font-medium">Refresh</button></header>
        {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
        <div className="space-y-4">
            {loading ? <div className="rounded-xl border bg-white p-10 text-center text-slate-500">Loading approvals…</div> : approvals.length === 0 ? <div className="rounded-xl border bg-white p-10 text-center text-slate-500">No payment approvals are waiting.</div> : approvals.map((approval) => <article key={approval.id} className="rounded-xl border bg-white p-5 shadow-sm">
                <div className="flex flex-wrap justify-between gap-3"><div><h2 className="font-semibold text-slate-900">{approval.sale_number} · {approval.payment_method.toUpperCase()}</h2><p className="text-sm text-slate-500">Requested by {approval.requested_by_name}</p></div><div className="text-right"><div className="font-semibold">{approval.amount ? `KES ${Number(approval.amount).toLocaleString("en-KE", { minimumFractionDigits: 2 })}` : "No amount"}</div><div className="text-xs uppercase text-amber-700">{approval.action.replaceAll("_", " ")}</div></div></div>
                <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-2"><div><dt className="text-slate-500">Reference</dt><dd>{approval.reference || "—"}</dd></div><div><dt className="text-slate-500">Reason</dt><dd>{approval.reason}</dd></div></dl>
                <textarea value={notes[approval.id] || ""} onChange={(event) => setNotes((current) => ({ ...current, [approval.id]: event.target.value }))} rows={2} maxLength={500} placeholder="Review note (optional)" className="mt-4 w-full rounded-lg border px-3 py-2 text-sm" />
                <div className="mt-3 flex justify-end gap-2"><button type="button" disabled={busyId !== null} onClick={() => void review(approval, "rejected")} className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-sm font-semibold text-red-700 disabled:opacity-40">Reject</button><button type="button" disabled={busyId !== null} onClick={() => void review(approval, "approved")} className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">Approve</button></div>
            </article>)}
        </div>
    </div></AppLayout>;
}
