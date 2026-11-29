import { useEffect, useState } from "react";
import AppLayout from "../components/layout/AppLayout";
import { paymentAuditApi, type PaymentAuditLog } from "../lib/api";

const reviewActions = new Set(["manual_reference", "settlement_failed", "manager_override", "duplicate_blocked"]);

export default function PaymentAuditPage() {
    const [logs, setLogs] = useState<PaymentAuditLog[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        paymentAuditApi.list().then(setLogs).catch((failure) => setError(failure?.response?.data?.detail || "Unable to load payment audit." )).finally(() => setLoading(false));
    }, []);

    return <AppLayout><div className="space-y-6">
        <div><h1 className="text-2xl font-semibold">Payment Audit</h1><p className="mt-1 text-sm text-slate-500">Immutable payment and reconciliation activity for manager review.</p></div>
        {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
        <div className="overflow-x-auto rounded-xl border bg-white"><table className="min-w-full text-sm">
            <thead className="bg-slate-50"><tr>{["Date / Time", "Sale", "Action", "Method", "Amount", "Reference", "Actor", "Review"].map((label) => <th key={label} className="px-4 py-3 text-left">{label}</th>)}</tr></thead>
            <tbody>{logs.map((log) => <tr key={log.id} className="border-t">
                <td className="whitespace-nowrap px-4 py-3">{new Date(log.created_at).toLocaleString()}</td>
                <td className="px-4 py-3 font-medium">{log.sale_number || "—"}</td>
                <td className="px-4 py-3">{log.action.replaceAll("_", " ")}</td>
                <td className="px-4 py-3 uppercase">{String(log.details.payment_method || "—")}</td>
                <td className="px-4 py-3">{String(log.details.amount || "—")}</td>
                <td className="px-4 py-3">{String(log.details.reference || "—")}</td>
                <td className="px-4 py-3">{log.actor_name || "System"}</td>
                <td className="px-4 py-3">{reviewActions.has(log.action) && <span className="rounded-full bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-800">Needs Review</span>}</td>
            </tr>)}</tbody>
        </table>{loading && <div className="p-8 text-center text-sm text-slate-500">Loading audit activity...</div>}{!loading && !logs.length && !error && <div className="p-8 text-center text-sm text-slate-500">No payment audit activity yet.</div>}</div>
    </div></AppLayout>;
}
