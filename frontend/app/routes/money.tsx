import { Banknote, BookOpen, CheckCheck, ReceiptText } from "lucide-react";
import { Link } from "react-router";

import AppLayout from "../components/layout/AppLayout";
import { useAuth } from "../context/AuthContext";

const cardClass =
    "group rounded-2xl border border-slate-200 bg-white p-5 transition hover:border-slate-400 hover:shadow-sm";

export default function Money() {
    const { user } = useAuth();
    const canReviewPayments = ["owner", "admin", "manager"].includes(user?.role || "");
    const canUseAccounting = ["owner", "admin", "accountant"].includes(user?.role || "");

    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>Money</h1>
                        <p>Review payments, approvals and your business financial records.</p>
                    </div>
                </div>

                <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                    {canReviewPayments && (
                        <Link to="/payment-settlements" className={cardClass}>
                            <Banknote className="text-emerald-700" size={24} aria-hidden="true" />
                            <h2 className="mt-4 font-semibold text-slate-900">Payment Settlements</h2>
                            <p className="mt-1 text-sm text-slate-500">Clear card and cheque payments against bank results.</p>
                        </Link>
                    )}

                    {canReviewPayments && (
                        <Link to="/payment-approvals" className={cardClass}>
                            <CheckCheck className="text-indigo-700" size={24} aria-hidden="true" />
                            <h2 className="mt-4 font-semibold text-slate-900">Payment Approvals</h2>
                            <p className="mt-1 text-sm text-slate-500">Review payment actions that require manager authority.</p>
                        </Link>
                    )}

                    {canReviewPayments && (
                        <Link to="/payment-audit" className={cardClass}>
                            <ReceiptText className="text-slate-700" size={24} aria-hidden="true" />
                            <h2 className="mt-4 font-semibold text-slate-900">Payment Audit</h2>
                            <p className="mt-1 text-sm text-slate-500">Inspect the permanent history of sensitive payment activity.</p>
                        </Link>
                    )}

                    {canUseAccounting && (
                        <Link to="/accounting" className={cardClass}>
                            <BookOpen className="text-amber-700" size={24} aria-hidden="true" />
                            <h2 className="mt-4 font-semibold text-slate-900">Advanced Accounting</h2>
                            <p className="mt-1 text-sm text-slate-500">Expenses, journals, receivables, payables and financial statements.</p>
                        </Link>
                    )}
                </section>
            </div>
        </AppLayout>
    );
}
