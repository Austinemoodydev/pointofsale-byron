import {
    useEffect,
    useMemo,
    useState,
} from "react";

import {
    businessBranchApi,
    customerCrmApi,
    productApi,
    type BusinessBranch,
    type Customer,
    type CustomerCRMActivity,
    type CustomerCRMActivityType,
    type CustomerCRMOverview,
    type CustomerQuotation,
    type CustomerQuotationStatus,
    type CustomerSegment,
    type Product,
} from "../../lib/api";

import { useAuth } from "../../context/AuthContext";
import { useToast } from "../ui/Toast";

type Tab =
    | "overview"
    | "activity"
    | "followups"
    | "loyalty"
    | "segments"
    | "quotations";

interface Props {
    customer: Customer;
}

interface QuoteLine {
    product: number | "";
    description: string;
    quantity: string;
    unit_price: string;
    discount_amount: string;
    tax_amount: string;
}

const emptyQuoteLine = (): QuoteLine => ({
    product: "",
    description: "",
    quantity: "1",
    unit_price: "0",
    discount_amount: "0",
    tax_amount: "0",
});

function money(value: string | number) {
    return new Intl.NumberFormat(
        "en-KE",
        {
            style: "currency",
            currency: "KES",
        },
    ).format(Number(value || 0));
}

function dateTime(value: string | null | undefined) {
    if (!value) return "—";

    return new Date(value).toLocaleString(
        "en-KE",
        {
            dateStyle: "medium",
            timeStyle: "short",
        },
    );
}

function dateOnly(value: string | null | undefined) {
    if (!value) return "—";

    return new Date(
        `${value}T00:00:00`,
    ).toLocaleDateString("en-KE");
}

function errorMessage(error: any, fallback: string) {
    const data = error?.response?.data;

    if (typeof data?.detail === "string") {
        return data.detail;
    }

    if (data && typeof data === "object") {
        const first = Object.values(data)[0];

        if (Array.isArray(first)) {
            return String(first[0]);
        }

        if (typeof first === "string") {
            return first;
        }
    }

    return fallback;
}

function Badge({
    children,
    tone = "slate",
}: {
    children: React.ReactNode;
    tone?:
        | "slate"
        | "blue"
        | "green"
        | "amber"
        | "red"
        | "violet";
}) {
    const classes = {
        slate:
            "bg-slate-100 text-slate-700",
        blue:
            "bg-blue-50 text-blue-700",
        green:
            "bg-emerald-50 text-emerald-700",
        amber:
            "bg-amber-50 text-amber-700",
        red:
            "bg-red-50 text-red-700",
        violet:
            "bg-violet-50 text-violet-700",
    };

    return (
        <span
            className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${classes[tone]}`}
        >
            {children}
        </span>
    );
}

function EmptyState({
    title,
    description,
}: {
    title: string;
    description: string;
}) {
    return (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 py-8 text-center">
            <p className="font-semibold text-slate-800">
                {title}
            </p>

            <p className="mt-1 text-sm text-slate-500">
                {description}
            </p>
        </div>
    );
}

export default function CustomerCRMWorkspace({
    customer,
}: Props) {
    const { user } = useAuth();
    const toast = useToast();

    const role = user?.role || "";

    const canUseCRM = [
        "owner",
        "admin",
        "manager",
        "cashier",
        "salesperson",
    ].includes(role);

    const canManageCRM = [
        "owner",
        "admin",
        "manager",
    ].includes(role);

    const [tab, setTab] =
        useState<Tab>("overview");

    const [overview, setOverview] =
        useState<CustomerCRMOverview | null>(
            null,
        );

    const [segments, setSegments] =
        useState<CustomerSegment[]>([]);

    const [branches, setBranches] =
        useState<BusinessBranch[]>([]);

    const [products, setProducts] =
        useState<Product[]>([]);

    const [loading, setLoading] =
        useState(true);

    const [error, setError] =
        useState("");

    const [actionError, setActionError] =
        useState("");

    const [activityType, setActivityType] =
        useState<CustomerCRMActivityType>(
            "note",
        );

    const [activitySubject, setActivitySubject] =
        useState("");

    const [
        activityDescription,
        setActivityDescription,
    ] = useState("");

    const [activityBranch, setActivityBranch] =
        useState<number | "">("");

    const [followUpAt, setFollowUpAt] =
        useState("");

    const [savingActivity, setSavingActivity] =
        useState(false);
    const [communicationChannel, setCommunicationChannel] = useState<"email" | "sms" | "whatsapp" | "call">("email");
    const [communicationSubject, setCommunicationSubject] = useState("");
    const [communicationMessage, setCommunicationMessage] = useState("");
    const [sendingCommunication, setSendingCommunication] = useState(false);

    const [loyaltyPoints, setLoyaltyPoints] =
        useState("");

    const [loyaltyNote, setLoyaltyNote] =
        useState("");

    const [savingLoyalty, setSavingLoyalty] =
        useState(false);

    const [newSegmentName, setNewSegmentName] =
        useState("");

    const [
        newSegmentDescription,
        setNewSegmentDescription,
    ] = useState("");

    const [savingSegment, setSavingSegment] =
        useState(false);

    const [quoteBranch, setQuoteBranch] =
        useState<number | "">("");

    const [quoteValidUntil, setQuoteValidUntil] =
        useState("");

    const [quoteNotes, setQuoteNotes] =
        useState("");

    const [quoteTerms, setQuoteTerms] =
        useState("");

    const [quoteLines, setQuoteLines] =
        useState<QuoteLine[]>([
            emptyQuoteLine(),
        ]);

    const [savingQuote, setSavingQuote] =
        useState(false);

    useEffect(() => {
        void loadCRM();
    }, [customer.id]);

    async function loadCRM() {
        try {
            setLoading(true);
            setError("");

            const [
                crmData,
                segmentData,
                branchData,
                productData,
            ] = await Promise.all([
                customerCrmApi.overview(
                    customer.id,
                ),
                customerCrmApi.segments(),
                businessBranchApi.list(),
                productApi.list({
                    status: "active",
                    page_size: 100,
                }),
            ]);

            setOverview(crmData);
            setSegments(segmentData);
            setBranches(branchData);
            setProducts(productData.results);

            if (
                branchData.length === 1
            ) {
                setActivityBranch(
                    branchData[0].id,
                );

                setQuoteBranch(
                    branchData[0].id,
                );
            }
        } catch (failure: any) {
            setError(
                errorMessage(
                    failure,
                    "Unable to load customer CRM information.",
                ),
            );
        } finally {
            setLoading(false);
        }
    }

    async function refreshOverview() {
        const crmData =
            await customerCrmApi.overview(
                customer.id,
            );

        setOverview(crmData);
    }

    async function createActivity() {
        if (!activitySubject.trim()) {
            setActionError(
                "Enter an activity subject.",
            );
            return;
        }

        try {
            setSavingActivity(true);
            setActionError("");

            await customerCrmApi.createActivity(
                customer.id,
                {
                    branch:
                        activityBranch === ""
                            ? null
                            : activityBranch,
                    activity_type:
                        activityType,
                    subject:
                        activitySubject.trim(),
                    description:
                        activityDescription.trim(),
                    follow_up_at:
                        followUpAt
                            ? new Date(
                                  followUpAt,
                              ).toISOString()
                            : null,
                    completed:
                        !followUpAt,
                },
            );

            setActivitySubject("");
            setActivityDescription("");
            setFollowUpAt("");

            await refreshOverview();
        } catch (failure: any) {
            setActionError(
                errorMessage(
                    failure,
                    "Unable to save customer activity.",
                ),
            );
        } finally {
            setSavingActivity(false);
        }
    }

    async function completeFollowUp(activity: CustomerCRMActivity) {
        try {
            setActionError("");
            await customerCrmApi.updateActivity(customer.id, activity.id, { completed: true });
            await refreshOverview();
        } catch (failure: any) { setActionError(errorMessage(failure, "Unable to complete follow-up.")); }
    }

    async function sendCommunication() {
        if (!communicationMessage.trim()) { setActionError("Enter a message."); return; }
        try {
            setSendingCommunication(true); setActionError("");
            const result = await customerCrmApi.communicate(customer.id, { channel: communicationChannel, subject: communicationSubject.trim(), message: communicationMessage.trim() });
            if (communicationChannel === "sms" && customer.phone) window.location.href = `sms:${customer.phone}?body=${encodeURIComponent(communicationMessage.trim())}`;
            if (communicationChannel === "whatsapp" && customer.phone) window.open(`https://wa.me/${customer.phone.replace(/\D/g, "")}?text=${encodeURIComponent(communicationMessage.trim())}`, "_blank", "noopener,noreferrer");
            setCommunicationSubject(""); setCommunicationMessage("");
            await refreshOverview();
            if (result.status === "sent") toast.success("Email sent and recorded in the customer timeline.");
        } catch (failure: any) { setActionError(errorMessage(failure, "Unable to send or record communication.")); }
        finally { setSendingCommunication(false); }
    }

    async function adjustLoyalty() {
        const points =
            Number(loyaltyPoints);

        if (
            !Number.isInteger(points) ||
            points === 0
        ) {
            setActionError(
                "Enter a non-zero whole number of points.",
            );
            return;
        }

        try {
            setSavingLoyalty(true);
            setActionError("");

            await customerCrmApi.adjustLoyalty(
                customer.id,
                {
                    points,
                    notes:
                        loyaltyNote.trim(),
                },
            );

            setLoyaltyPoints("");
            setLoyaltyNote("");

            await refreshOverview();
        } catch (failure: any) {
            setActionError(
                errorMessage(
                    failure,
                    "Unable to adjust loyalty points.",
                ),
            );
        } finally {
            setSavingLoyalty(false);
        }
    }

    async function toggleSegment(
        segment: CustomerSegment,
    ) {
        if (!canManageCRM) return;

        try {
            setActionError("");

            const members =
                segment.customers || [];

            const alreadyMember =
                members.includes(customer.id);

            const nextCustomers =
                alreadyMember
                    ? members.filter(
                          (id) =>
                              id !== customer.id,
                      )
                    : [
                          ...members,
                          customer.id,
                      ];

            await customerCrmApi.updateSegment(
                segment.id,
                {
                    customers:
                        nextCustomers,
                },
            );

            const updatedSegments =
                await customerCrmApi.segments();

            setSegments(updatedSegments);

            await refreshOverview();
        } catch (failure: any) {
            setActionError(
                errorMessage(
                    failure,
                    "Unable to update customer segment.",
                ),
            );
        }
    }

    async function createSegment() {
        if (!newSegmentName.trim()) {
            setActionError(
                "Enter a segment name.",
            );
            return;
        }

        try {
            setSavingSegment(true);
            setActionError("");

            await customerCrmApi.createSegment(
                {
                    name:
                        newSegmentName.trim(),
                    description:
                        newSegmentDescription.trim(),
                    is_active: true,
                    customers: [
                        customer.id,
                    ],
                },
            );

            setNewSegmentName("");
            setNewSegmentDescription("");

            const updatedSegments =
                await customerCrmApi.segments();

            setSegments(updatedSegments);

            await refreshOverview();
        } catch (failure: any) {
            setActionError(
                errorMessage(
                    failure,
                    "Unable to create segment.",
                ),
            );
        } finally {
            setSavingSegment(false);
        }
    }

    function updateQuoteLine(
        index: number,
        patch: Partial<QuoteLine>,
    ) {
        setQuoteLines((current) =>
            current.map(
                (line, lineIndex) =>
                    lineIndex === index
                        ? {
                              ...line,
                              ...patch,
                          }
                        : line,
            ),
        );
    }

    function selectQuoteProduct(
        index: number,
        productId: string,
    ) {
        if (!productId) {
            updateQuoteLine(index, {
                product: "",
                description: "",
                unit_price: "0",
            });

            return;
        }

        const product =
            products.find(
                (item) =>
                    item.id ===
                    Number(productId),
            );

        if (!product) return;

        updateQuoteLine(index, {
            product: product.id,
            description:
                product.name,
            unit_price:
                product.selling_price,
        });
    }

    function removeQuoteLine(index: number) {
        setQuoteLines((current) => {
            if (current.length === 1) {
                return [emptyQuoteLine()];
            }

            return current.filter(
                (_, lineIndex) =>
                    lineIndex !== index,
            );
        });
    }

    const quoteTotal = useMemo(
        () =>
            quoteLines.reduce(
                (total, line) => {
                    const quantity =
                        Number(
                            line.quantity ||
                                0,
                        );

                    const price =
                        Number(
                            line.unit_price ||
                                0,
                        );

                    const discount =
                        Number(
                            line.discount_amount ||
                                0,
                        );

                    const tax =
                        Number(
                            line.tax_amount ||
                                0,
                        );

                    return (
                        total +
                        quantity * price -
                        discount +
                        tax
                    );
                },
                0,
            ),
        [quoteLines],
    );

    async function createQuotation() {
        if (quoteBranch === "") {
            setActionError(
                "Select a branch for the quotation.",
            );
            return;
        }

        const validLines =
            quoteLines.filter(
                (line) =>
                    line.product !== "",
            );

        if (validLines.length === 0) {
            setActionError(
                "Add at least one product.",
            );
            return;
        }

        for (const line of validLines) {
            if (
                Number(line.quantity) <= 0
            ) {
                setActionError(
                    "Quotation quantity must be greater than zero.",
                );
                return;
            }

            if (
                Number(line.unit_price) < 0
            ) {
                setActionError(
                    "Quotation price cannot be negative.",
                );
                return;
            }
        }

        try {
            setSavingQuote(true);
            setActionError("");

            await customerCrmApi.createQuotation(
                {
                    customer:
                        customer.id,
                    branch:
                        quoteBranch,
                    valid_until:
                        quoteValidUntil ||
                        null,
                    notes:
                        quoteNotes.trim(),
                    terms:
                        quoteTerms.trim(),
                    items:
                        validLines.map(
                            (line) => ({
                                product:
                                    Number(
                                        line.product,
                                    ),
                                description:
                                    line.description,
                                quantity:
                                    line.quantity,
                                unit_price:
                                    line.unit_price,
                                discount_amount:
                                    line.discount_amount ||
                                    "0",
                                tax_amount:
                                    line.tax_amount ||
                                    "0",
                            }),
                        ),
                },
            );

            setQuoteLines([
                emptyQuoteLine(),
            ]);

            setQuoteValidUntil("");
            setQuoteNotes("");
            setQuoteTerms("");

            await refreshOverview();
        } catch (failure: any) {
            setActionError(
                errorMessage(
                    failure,
                    "Unable to create quotation.",
                ),
            );
        } finally {
            setSavingQuote(false);
        }
    }

    async function changeQuoteStatus(
        quote: CustomerQuotation,
        status: CustomerQuotationStatus,
    ) {
        try {
            setActionError("");

            await customerCrmApi.updateQuotation(
                quote.id,
                { status },
            );

            await refreshOverview();
        } catch (failure: any) {
            setActionError(
                errorMessage(
                    failure,
                    "Unable to update quotation.",
                ),
            );
        }
    }

    const customerSegmentIds =
        new Set(
            overview?.segments.map(
                (segment) => segment.id,
            ) || [],
        );

    if (loading) {
        return (
            <div className="py-12 text-center text-sm text-slate-500">
                Loading CRM workspace...
            </div>
        );
    }

    if (error) {
        return (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4">
                <p className="text-sm font-medium text-red-700">
                    {error}
                </p>

                <button
                    type="button"
                    onClick={() =>
                        void loadCRM()
                    }
                    className="mt-3 rounded-lg border border-red-200 bg-white px-3 py-2 text-sm font-semibold text-red-700"
                >
                    Retry
                </button>
            </div>
        );
    }

    if (!overview) return null;

    const tabs: Array<{
        key: Tab;
        label: string;
    }> = [
        {
            key: "overview",
            label: "CRM Overview",
        },
        {
            key: "activity",
            label: "Timeline",
        },
        {
            key: "followups",
            label: "Follow-ups",
        },
        {
            key: "loyalty",
            label: "Loyalty",
        },
        {
            key: "segments",
            label: "Segments",
        },
        {
            key: "quotations",
            label: "Quotations",
        },
    ];

    return (
        <div className="mt-6 border-t border-slate-200 pt-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h3 className="text-lg font-semibold text-slate-900">
                        Customer CRM
                    </h3>

                    <p className="mt-1 text-sm text-slate-500">
                        Relationship history,
                        loyalty, segmentation and
                        quotations.
                    </p>
                </div>

                <Badge tone="blue">
                    {overview.activities.length}{" "}
                    activities
                </Badge>
            </div>

            <div className="mb-5 flex gap-2 overflow-x-auto border-b border-slate-200">
                {tabs.map((item) => (
                    <button
                        key={item.key}
                        type="button"
                        onClick={() => {
                            setTab(item.key);
                            setActionError("");
                        }}
                        className={`whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-semibold ${
                            tab === item.key
                                ? "border-blue-600 text-blue-700"
                                : "border-transparent text-slate-500 hover:text-slate-800"
                        }`}
                    >
                        {item.label}
                    </button>
                ))}
            </div>

            {actionError && (
                <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                    {actionError}
                </div>
            )}

            {tab === "overview" && (
                <div className="space-y-5">
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                                Loyalty Balance
                            </p>

                            <p className="mt-2 text-2xl font-bold text-slate-900">
                                {
                                    overview.loyalty
                                        .points_balance
                                }
                            </p>

                            <p className="text-xs text-slate-500">
                                points
                            </p>
                        </div>

                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                                Segments
                            </p>

                            <p className="mt-2 text-2xl font-bold text-slate-900">
                                {
                                    overview
                                        .segments
                                        .length
                                }
                            </p>
                        </div>

                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                                Quotations
                            </p>

                            <p className="mt-2 text-2xl font-bold text-slate-900">
                                {
                                    overview
                                        .quotations
                                        .length
                                }
                            </p>
                        </div>

                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                                Activities
                            </p>

                            <p className="mt-2 text-2xl font-bold text-slate-900">
                                {
                                    overview
                                        .activities
                                        .length
                                }
                            </p>
                        </div>
                    </div>

                    <div className="grid gap-5 lg:grid-cols-2">
                        <section className="rounded-xl border border-slate-200 p-4">
                            <div className="mb-3 flex items-center justify-between">
                                <h4 className="font-semibold text-slate-900">
                                    Recent Activity
                                </h4>

                                <button
                                    type="button"
                                    onClick={() =>
                                        setTab(
                                            "activity",
                                        )
                                    }
                                    className="text-sm font-semibold text-blue-600"
                                >
                                    View all
                                </button>
                            </div>

                            {overview.activities
                                .length === 0 ? (
                                <EmptyState
                                    title="No CRM activity"
                                    description="Notes, calls and follow-ups will appear here."
                                />
                            ) : (
                                <div className="space-y-3">
                                    {overview.activities
                                        .slice(0, 5)
                                        .map(
                                            (
                                                activity,
                                            ) => (
                                                <div
                                                    key={
                                                        activity.id
                                                    }
                                                    className="rounded-lg bg-slate-50 p-3"
                                                >
                                                    <div className="flex items-start justify-between gap-3">
                                                        <div>
                                                            <p className="text-sm font-semibold text-slate-800">
                                                                {
                                                                    activity.subject
                                                                }
                                                            </p>

                                                            <p className="mt-1 text-xs text-slate-500">
                                                                {
                                                                    activity.activity_type
                                                                }{" "}
                                                                ·{" "}
                                                                {dateTime(
                                                                    activity.occurred_at,
                                                                )}
                                                            </p>
                                                        </div>

                                                        {activity.follow_up_at &&
                                                            !activity.completed && (
                                                                <Badge tone="amber">
                                                                    Follow-up
                                                                </Badge>
                                                            )}
                                                    </div>
                                                </div>
                                            ),
                                        )}
                                </div>
                            )}
                        </section>

                        <section className="rounded-xl border border-slate-200 p-4">
                            <div className="mb-3 flex items-center justify-between">
                                <h4 className="font-semibold text-slate-900">
                                    Customer Segments
                                </h4>

                                <button
                                    type="button"
                                    onClick={() =>
                                        setTab(
                                            "segments",
                                        )
                                    }
                                    className="text-sm font-semibold text-blue-600"
                                >
                                    Manage
                                </button>
                            </div>

                            {overview.segments
                                .length === 0 ? (
                                <EmptyState
                                    title="No segments"
                                    description="Use segments to group customers for CRM workflows."
                                />
                            ) : (
                                <div className="flex flex-wrap gap-2">
                                    {overview.segments.map(
                                        (segment) => (
                                            <Badge
                                                key={
                                                    segment.id
                                                }
                                                tone="violet"
                                            >
                                                {
                                                    segment.name
                                                }
                                            </Badge>
                                        ),
                                    )}
                                </div>
                            )}
                        </section>
                    </div>
                </div>
            )}

            {tab === "activity" && (
                <div className="grid gap-5 lg:grid-cols-[340px_1fr]">
                    {canUseCRM && (
                        <section className="rounded-xl border border-slate-200 p-4">
                            <h4 className="font-semibold text-slate-900">
                                Record Activity
                            </h4>

                            <div className="mt-4 space-y-3">
                                <select
                                    value={
                                        activityType
                                    }
                                    onChange={(event) =>
                                        setActivityType(
                                            event
                                                .target
                                                .value as CustomerCRMActivityType,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                >
                                    <option value="note">
                                        Note
                                    </option>
                                    <option value="call">
                                        Phone Call
                                    </option>
                                    <option value="whatsapp">
                                        WhatsApp
                                    </option>
                                    <option value="sms">
                                        SMS
                                    </option>
                                    <option value="email">
                                        Email
                                    </option>
                                    <option value="visit">
                                        Visit
                                    </option>
                                    <option value="follow_up">
                                        Follow Up
                                    </option>
                                    <option value="other">
                                        Other
                                    </option>
                                </select>

                                <input
                                    value={
                                        activitySubject
                                    }
                                    onChange={(event) =>
                                        setActivitySubject(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    placeholder="Subject"
                                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <textarea
                                    value={
                                        activityDescription
                                    }
                                    onChange={(event) =>
                                        setActivityDescription(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    placeholder="Notes / conversation details"
                                    rows={4}
                                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <select
                                    value={
                                        activityBranch
                                    }
                                    onChange={(event) =>
                                        setActivityBranch(
                                            event
                                                .target
                                                .value
                                                ? Number(
                                                      event
                                                          .target
                                                          .value,
                                                  )
                                                : "",
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                >
                                    <option value="">
                                        No branch
                                    </option>

                                    {branches.map(
                                        (branch) => (
                                            <option
                                                key={
                                                    branch.id
                                                }
                                                value={
                                                    branch.id
                                                }
                                            >
                                                {
                                                    branch.name
                                                }
                                            </option>
                                        ),
                                    )}
                                </select>

                                <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">
                                        Follow-up
                                        date/time
                                        (optional)
                                    </label>

                                    <input
                                        type="datetime-local"
                                        value={
                                            followUpAt
                                        }
                                        onChange={(
                                            event,
                                        ) =>
                                            setFollowUpAt(
                                                event
                                                    .target
                                                    .value,
                                            )
                                        }
                                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                    />
                                </div>

                                <button
                                    type="button"
                                    disabled={
                                        savingActivity
                                    }
                                    onClick={() =>
                                        void createActivity()
                                    }
                                    className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                                >
                                    {savingActivity
                                        ? "Saving..."
                                        : "Record Activity"}
                                </button>
                            </div>
                            <div className="mt-6 border-t border-slate-200 pt-5">
                                <h4 className="font-semibold text-slate-900">Contact Customer</h4>
                                <div className="mt-3 space-y-3">
                                    <select value={communicationChannel} onChange={(event) => setCommunicationChannel(event.target.value as typeof communicationChannel)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"><option value="email">Email</option><option value="sms">SMS</option><option value="whatsapp">WhatsApp</option><option value="call">Phone call</option></select>
                                    <input value={communicationSubject} onChange={(event) => setCommunicationSubject(event.target.value)} placeholder="Subject" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                                    <textarea rows={4} value={communicationMessage} onChange={(event) => setCommunicationMessage(event.target.value)} placeholder="Message" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                                    <button type="button" disabled={sendingCommunication || !communicationMessage.trim()} onClick={() => void sendCommunication()} className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{sendingCommunication ? "Working..." : communicationChannel === "email" ? "Send Email" : "Open & Record"}</button>
                                </div>
                            </div>
                        </section>
                    )}

                    <section className="rounded-xl border border-slate-200 p-4">
                        <h4 className="mb-4 font-semibold text-slate-900">
                            Activity Timeline
                        </h4>

                        {overview.activities
                            .length === 0 ? (
                            <EmptyState
                                title="No activities yet"
                                description="Customer interactions will appear here."
                            />
                        ) : (
                            <div className="space-y-3">
                                {overview.activities.map(
                                    (
                                        activity: CustomerCRMActivity,
                                    ) => (
                                        <div
                                            key={
                                                activity.id
                                            }
                                            className="rounded-xl border border-slate-200 p-4"
                                        >
                                            <div className="flex flex-wrap items-start justify-between gap-3">
                                                <div>
                                                    <div className="flex flex-wrap items-center gap-2">
                                                        <p className="font-semibold text-slate-900">
                                                            {
                                                                activity.subject
                                                            }
                                                        </p>

                                                        <Badge tone="blue">
                                                            {
                                                                activity.activity_type
                                                            }
                                                        </Badge>
                                                    </div>

                                                    {activity.description && (
                                                        <p className="mt-2 whitespace-pre-wrap text-sm text-slate-600">
                                                            {
                                                                activity.description
                                                            }
                                                        </p>
                                                    )}
                                                </div>

                                                <span className="text-xs text-slate-500">
                                                    {dateTime(
                                                        activity.occurred_at,
                                                    )}
                                                </span>
                                            </div>

                                            <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-500">
                                                {activity.created_by_name && (
                                                    <span>
                                                        By{" "}
                                                        {
                                                            activity.created_by_name
                                                        }
                                                    </span>
                                                )}

                                                {activity.follow_up_at && (
                                                    <span>
                                                        Follow-up:{" "}
                                                        {dateTime(
                                                            activity.follow_up_at,
                                                        )}
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                    ),
                                )}
                            </div>
                        )}
                    </section>
                </div>
            )}

            {tab === "followups" && (
                <div className="space-y-4">
                    <div><h4 className="font-semibold text-slate-900">Follow-up Queue</h4><p className="mt-1 text-sm text-slate-500">Open customer commitments ordered by due date.</p></div>
                    {overview.activities.filter((activity) => activity.follow_up_at && !activity.completed).length === 0 ? <EmptyState title="No open follow-ups" description="Schedule a follow-up from the Timeline tab." /> : <div className="space-y-3">{overview.activities.filter((activity) => activity.follow_up_at && !activity.completed).sort((a, b) => String(a.follow_up_at).localeCompare(String(b.follow_up_at))).map((activity) => {
                        const overdue = Boolean(activity.follow_up_at && new Date(activity.follow_up_at).getTime() < Date.now());
                        return <div key={activity.id} className={`rounded-xl border p-4 ${overdue ? "border-red-200 bg-red-50" : "border-slate-200"}`}><div className="flex flex-wrap items-start justify-between gap-3"><div><div className="flex items-center gap-2"><strong>{activity.subject}</strong><Badge tone={overdue ? "red" : "amber"}>{overdue ? "Overdue" : "Upcoming"}</Badge></div>{activity.description && <p className="mt-2 text-sm text-slate-600">{activity.description}</p>}<p className="mt-2 text-xs text-slate-500">Due {dateTime(activity.follow_up_at)} · {activity.created_by_name || "Unknown owner"}</p></div><button type="button" onClick={() => void completeFollowUp(activity)} className="rounded-lg bg-emerald-700 px-3 py-2 text-sm font-semibold text-white">Mark complete</button></div></div>;
                    })}</div>}
                </div>
            )}

            {tab === "loyalty" && (
                <div className="space-y-5">
                    {overview.loyalty.expiring_points > 0 && overview.loyalty.next_expiry_at && (
                        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                            <strong>{overview.loyalty.expiring_points} points</strong> expire by {dateTime(overview.loyalty.next_expiry_at)}. Contact the customer before the expiry date.
                        </div>
                    )}
                    <div className="grid gap-3 sm:grid-cols-3">
                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs uppercase tracking-wide text-slate-500">
                                Current Balance
                            </p>

                            <p className="mt-2 text-3xl font-bold text-slate-900">
                                {
                                    overview.loyalty
                                        .points_balance
                                }
                            </p>

                            <p className="text-sm text-slate-500">
                                points
                            </p>
                        </div>

                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs uppercase tracking-wide text-slate-500">
                                Lifetime Earned
                            </p>

                            <p className="mt-2 text-2xl font-bold text-emerald-700">
                                {
                                    overview.loyalty
                                        .lifetime_points_earned
                                }
                            </p>
                        </div>

                        <div className="rounded-xl border border-slate-200 p-4">
                            <p className="text-xs uppercase tracking-wide text-slate-500">
                                Lifetime Redeemed
                            </p>

                            <p className="mt-2 text-2xl font-bold text-amber-700">
                                {
                                    overview.loyalty
                                        .lifetime_points_redeemed
                                }
                            </p>
                        </div>
                    </div>

                    {canManageCRM && (
                        <section className="rounded-xl border border-slate-200 p-4">
                            <h4 className="font-semibold text-slate-900">
                                Adjust Loyalty
                                Points
                            </h4>

                            <p className="mt-1 text-sm text-slate-500">
                                Positive points
                                add to the
                                balance. Negative
                                points redeem or
                                correct the balance.
                            </p>

                            <div className="mt-4 grid gap-3 md:grid-cols-[180px_1fr_auto]">
                                <input
                                    type="number"
                                    step="1"
                                    value={
                                        loyaltyPoints
                                    }
                                    onChange={(event) =>
                                        setLoyaltyPoints(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    placeholder="+100 or -50"
                                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <input
                                    value={
                                        loyaltyNote
                                    }
                                    onChange={(event) =>
                                        setLoyaltyNote(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    placeholder="Reason for adjustment"
                                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <button
                                    type="button"
                                    disabled={
                                        savingLoyalty
                                    }
                                    onClick={() =>
                                        void adjustLoyalty()
                                    }
                                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                                >
                                    {savingLoyalty
                                        ? "Saving..."
                                        : "Apply"}
                                </button>
                            </div>
                        </section>
                    )}

                    <section className="rounded-xl border border-slate-200">
                        <div className="border-b border-slate-200 px-4 py-3">
                            <h4 className="font-semibold text-slate-900">
                                Loyalty History
                            </h4>
                        </div>

                        {overview.loyalty
                            .transactions.length ===
                        0 ? (
                            <div className="p-4">
                                <EmptyState
                                    title="No loyalty transactions"
                                    description="Loyalty adjustments and future rewards will appear here."
                                />
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <table className="min-w-full">
                                    <thead className="bg-slate-50">
                                        <tr>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Date
                                            </th>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Type
                                            </th>
                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase text-slate-500">
                                                Points
                                            </th>
                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase text-slate-500">
                                                Balance
                                            </th>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Notes
                                            </th>
                                        </tr>
                                    </thead>

                                    <tbody>
                                        {overview.loyalty.transactions.map(
                                            (
                                                transaction,
                                            ) => (
                                                <tr
                                                    key={
                                                        transaction.id
                                                    }
                                                    className="border-t border-slate-100"
                                                >
                                                    <td className="px-4 py-3 text-sm text-slate-600">
                                                        {dateTime(
                                                            transaction.created_at,
                                                        )}
                                                    </td>

                                                    <td className="px-4 py-3">
                                                        <Badge
                                                            tone={
                                                                transaction.points >=
                                                                0
                                                                    ? "green"
                                                                    : "amber"
                                                            }
                                                        >
                                                            {
                                                                transaction.transaction_type
                                                            }
                                                        </Badge>
                                                    </td>

                                                    <td
                                                        className={`px-4 py-3 text-right text-sm font-semibold ${
                                                            transaction.points >=
                                                            0
                                                                ? "text-emerald-700"
                                                                : "text-amber-700"
                                                        }`}
                                                    >
                                                        {transaction.points >
                                                        0
                                                            ? "+"
                                                            : ""}
                                                        {
                                                            transaction.points
                                                        }
                                                    </td>

                                                    <td className="px-4 py-3 text-right text-sm font-semibold text-slate-800">
                                                        {
                                                            transaction.balance_after
                                                        }
                                                    </td>

                                                    <td className="px-4 py-3 text-sm text-slate-600">
                                                        {transaction.notes ||
                                                            "—"}
                                                    </td>
                                                </tr>
                                            ),
                                        )}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </section>
                </div>
            )}

            {tab === "segments" && (
                <div className="space-y-5">
                    {canManageCRM && (
                        <section className="rounded-xl border border-slate-200 p-4">
                            <h4 className="font-semibold text-slate-900">
                                Create Segment
                            </h4>

                            <div className="mt-4 grid gap-3 md:grid-cols-[220px_1fr_auto]">
                                <input
                                    value={
                                        newSegmentName
                                    }
                                    onChange={(event) =>
                                        setNewSegmentName(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    placeholder="VIP Customers"
                                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <input
                                    value={
                                        newSegmentDescription
                                    }
                                    onChange={(event) =>
                                        setNewSegmentDescription(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    placeholder="Segment description"
                                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <button
                                    type="button"
                                    disabled={
                                        savingSegment
                                    }
                                    onClick={() =>
                                        void createSegment()
                                    }
                                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                                >
                                    {savingSegment
                                        ? "Creating..."
                                        : "Create"}
                                </button>
                            </div>
                        </section>
                    )}

                    {segments.length === 0 ? (
                        <EmptyState
                            title="No customer segments"
                            description="Create segments such as VIP, Wholesale, Frequent Buyer or At Risk."
                        />
                    ) : (
                        <div className="grid gap-3 md:grid-cols-2">
                            {segments.map(
                                (segment) => {
                                    const assigned =
                                        customerSegmentIds.has(
                                            segment.id,
                                        );

                                    return (
                                        <div
                                            key={
                                                segment.id
                                            }
                                            className="rounded-xl border border-slate-200 p-4"
                                        >
                                            <div className="flex items-start justify-between gap-4">
                                                <div>
                                                    <div className="flex flex-wrap items-center gap-2">
                                                        <p className="font-semibold text-slate-900">
                                                            {
                                                                segment.name
                                                            }
                                                        </p>

                                                        {assigned && (
                                                            <Badge tone="green">
                                                                Assigned
                                                            </Badge>
                                                        )}
                                                    </div>

                                                    <p className="mt-1 text-sm text-slate-500">
                                                        {segment.description ||
                                                            "No description"}
                                                    </p>

                                                    <p className="mt-2 text-xs text-slate-500">
                                                        {
                                                            segment.customer_count
                                                        }{" "}
                                                        customer
                                                        {segment.customer_count ===
                                                        1
                                                            ? ""
                                                            : "s"}
                                                    </p>
                                                </div>

                                                {canManageCRM && (
                                                    <button
                                                        type="button"
                                                        onClick={() =>
                                                            void toggleSegment(
                                                                segment,
                                                            )
                                                        }
                                                        className={`rounded-lg px-3 py-2 text-xs font-semibold ${
                                                            assigned
                                                                ? "border border-red-200 bg-red-50 text-red-700"
                                                                : "border border-emerald-200 bg-emerald-50 text-emerald-700"
                                                        }`}
                                                    >
                                                        {assigned
                                                            ? "Remove"
                                                            : "Assign"}
                                                    </button>
                                                )}
                                            </div>
                                        </div>
                                    );
                                },
                            )}
                        </div>
                    )}
                </div>
            )}

            {tab === "quotations" && (
                <div className="space-y-5">
                    {canUseCRM && (
                        <section className="rounded-xl border border-slate-200 p-4">
                            <div>
                                <h4 className="font-semibold text-slate-900">
                                    New Quotation
                                </h4>

                                <p className="mt-1 text-sm text-slate-500">
                                    Build a customer
                                    quotation using
                                    existing products.
                                </p>
                            </div>

                            <div className="mt-4 grid gap-3 md:grid-cols-2">
                                <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">
                                        Branch
                                    </label>

                                    <select
                                        value={
                                            quoteBranch
                                        }
                                        onChange={(
                                            event,
                                        ) =>
                                            setQuoteBranch(
                                                event
                                                    .target
                                                    .value
                                                    ? Number(
                                                          event
                                                              .target
                                                              .value,
                                                      )
                                                    : "",
                                            )
                                        }
                                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                    >
                                        <option value="">
                                            Select
                                            branch
                                        </option>

                                        {branches.map(
                                            (
                                                branch,
                                            ) => (
                                                <option
                                                    key={
                                                        branch.id
                                                    }
                                                    value={
                                                        branch.id
                                                    }
                                                >
                                                    {
                                                        branch.name
                                                    }
                                                </option>
                                            ),
                                        )}
                                    </select>
                                </div>

                                <div>
                                    <label className="mb-1 block text-xs font-medium text-slate-600">
                                        Valid Until
                                    </label>

                                    <input
                                        type="date"
                                        value={
                                            quoteValidUntil
                                        }
                                        onChange={(
                                            event,
                                        ) =>
                                            setQuoteValidUntil(
                                                event
                                                    .target
                                                    .value,
                                            )
                                        }
                                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                    />
                                </div>
                            </div>

                            <div className="mt-4 space-y-3">
                                {quoteLines.map(
                                    (
                                        line,
                                        index,
                                    ) => (
                                        <div
                                            key={
                                                index
                                            }
                                            className="rounded-xl bg-slate-50 p-3"
                                        >
                                            <div className="grid gap-2 lg:grid-cols-[2fr_90px_130px_110px_110px_auto]">
                                                <select
                                                    value={
                                                        line.product
                                                    }
                                                    onChange={(
                                                        event,
                                                    ) =>
                                                        selectQuoteProduct(
                                                            index,
                                                            event
                                                                .target
                                                                .value,
                                                        )
                                                    }
                                                    className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm"
                                                >
                                                    <option value="">
                                                        Select
                                                        product
                                                    </option>

                                                    {products.map(
                                                        (
                                                            product,
                                                        ) => (
                                                            <option
                                                                key={
                                                                    product.id
                                                                }
                                                                value={
                                                                    product.id
                                                                }
                                                            >
                                                                {
                                                                    product.name
                                                                }{" "}
                                                                —{" "}
                                                                {money(
                                                                    product.selling_price,
                                                                )}
                                                            </option>
                                                        ),
                                                    )}
                                                </select>

                                                <input
                                                    type="number"
                                                    min="0.001"
                                                    step="0.001"
                                                    value={
                                                        line.quantity
                                                    }
                                                    onChange={(
                                                        event,
                                                    ) =>
                                                        updateQuoteLine(
                                                            index,
                                                            {
                                                                quantity:
                                                                    event
                                                                        .target
                                                                        .value,
                                                            },
                                                        )
                                                    }
                                                    placeholder="Qty"
                                                    className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm"
                                                />

                                                <input
                                                    type="number"
                                                    min="0"
                                                    step="0.01"
                                                    value={
                                                        line.unit_price
                                                    }
                                                    onChange={(
                                                        event,
                                                    ) =>
                                                        updateQuoteLine(
                                                            index,
                                                            {
                                                                unit_price:
                                                                    event
                                                                        .target
                                                                        .value,
                                                            },
                                                        )
                                                    }
                                                    placeholder="Price"
                                                    className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm"
                                                />

                                                <input
                                                    type="number"
                                                    min="0"
                                                    step="0.01"
                                                    value={
                                                        line.discount_amount
                                                    }
                                                    onChange={(
                                                        event,
                                                    ) =>
                                                        updateQuoteLine(
                                                            index,
                                                            {
                                                                discount_amount:
                                                                    event
                                                                        .target
                                                                        .value,
                                                            },
                                                        )
                                                    }
                                                    placeholder="Discount"
                                                    className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm"
                                                />

                                                <input
                                                    type="number"
                                                    min="0"
                                                    step="0.01"
                                                    value={
                                                        line.tax_amount
                                                    }
                                                    onChange={(
                                                        event,
                                                    ) =>
                                                        updateQuoteLine(
                                                            index,
                                                            {
                                                                tax_amount:
                                                                    event
                                                                        .target
                                                                        .value,
                                                            },
                                                        )
                                                    }
                                                    placeholder="Tax"
                                                    className="rounded-lg border border-slate-300 bg-white px-2 py-2 text-sm"
                                                />

                                                <button
                                                    type="button"
                                                    onClick={() =>
                                                        removeQuoteLine(
                                                            index,
                                                        )
                                                    }
                                                    className="rounded-lg border border-red-200 bg-white px-3 py-2 text-sm font-semibold text-red-600"
                                                >
                                                    ×
                                                </button>
                                            </div>
                                        </div>
                                    ),
                                )}
                            </div>

                            <button
                                type="button"
                                onClick={() =>
                                    setQuoteLines(
                                        (
                                            current,
                                        ) => [
                                            ...current,
                                            emptyQuoteLine(),
                                        ],
                                    )
                                }
                                className="mt-3 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700"
                            >
                                + Add Line
                            </button>

                            <div className="mt-4 grid gap-3 md:grid-cols-2">
                                <textarea
                                    value={
                                        quoteNotes
                                    }
                                    onChange={(event) =>
                                        setQuoteNotes(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    rows={3}
                                    placeholder="Quotation notes"
                                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />

                                <textarea
                                    value={
                                        quoteTerms
                                    }
                                    onChange={(event) =>
                                        setQuoteTerms(
                                            event
                                                .target
                                                .value,
                                        )
                                    }
                                    rows={3}
                                    placeholder="Terms and conditions"
                                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                                />
                            </div>

                            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
                                <div>
                                    <p className="text-xs uppercase tracking-wide text-slate-500">
                                        Estimated
                                        Total
                                    </p>

                                    <p className="text-xl font-bold text-slate-900">
                                        {money(
                                            quoteTotal,
                                        )}
                                    </p>
                                </div>

                                <button
                                    type="button"
                                    disabled={
                                        savingQuote
                                    }
                                    onClick={() =>
                                        void createQuotation()
                                    }
                                    className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                                >
                                    {savingQuote
                                        ? "Creating..."
                                        : "Create Quotation"}
                                </button>
                            </div>
                        </section>
                    )}

                    <section className="rounded-xl border border-slate-200">
                        <div className="border-b border-slate-200 px-4 py-3">
                            <h4 className="font-semibold text-slate-900">
                                Quotation History
                            </h4>
                        </div>

                        {overview.quotations
                            .length === 0 ? (
                            <div className="p-4">
                                <EmptyState
                                    title="No quotations"
                                    description="Customer quotations will appear here."
                                />
                            </div>
                        ) : (
                            <div className="overflow-x-auto">
                                <table className="min-w-full">
                                    <thead className="bg-slate-50">
                                        <tr>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Quotation
                                            </th>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Branch
                                            </th>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Date
                                            </th>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Valid
                                                Until
                                            </th>
                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase text-slate-500">
                                                Total
                                            </th>
                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase text-slate-500">
                                                Status
                                            </th>
                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase text-slate-500">
                                                Action
                                            </th>
                                        </tr>
                                    </thead>

                                    <tbody>
                                        {overview.quotations.map(
                                            (
                                                quote,
                                            ) => (
                                                <tr
                                                    key={
                                                        quote.id
                                                    }
                                                    className="border-t border-slate-100"
                                                >
                                                    <td className="px-4 py-3">
                                                        <p className="text-sm font-semibold text-slate-900">
                                                            {
                                                                quote.quotation_number
                                                            }
                                                        </p>

                                                        <p className="text-xs text-slate-500">
                                                            {
                                                                quote.items
                                                                    .length
                                                            }{" "}
                                                            line
                                                            {quote.items
                                                                .length ===
                                                            1
                                                                ? ""
                                                                : "s"}
                                                        </p>
                                                    </td>

                                                    <td className="px-4 py-3 text-sm text-slate-600">
                                                        {
                                                            quote.branch_name
                                                        }
                                                    </td>

                                                    <td className="px-4 py-3 text-sm text-slate-600">
                                                        {dateOnly(
                                                            quote.quotation_date,
                                                        )}
                                                    </td>

                                                    <td className="px-4 py-3 text-sm text-slate-600">
                                                        {dateOnly(
                                                            quote.valid_until,
                                                        )}
                                                    </td>

                                                    <td className="px-4 py-3 text-right text-sm font-semibold text-slate-900">
                                                        {money(
                                                            quote.total,
                                                        )}
                                                    </td>

                                                    <td className="px-4 py-3">
                                                        <Badge
                                                            tone={
                                                                quote.status ===
                                                                "accepted"
                                                                    ? "green"
                                                                    : quote.status ===
                                                                        "rejected" ||
                                                                      quote.status ===
                                                                        "cancelled"
                                                                    ? "red"
                                                                    : quote.status ===
                                                                        "sent"
                                                                    ? "blue"
                                                                    : quote.status ===
                                                                        "expired"
                                                                    ? "amber"
                                                                    : "slate"
                                                            }
                                                        >
                                                            {
                                                                quote.status
                                                            }
                                                        </Badge>
                                                    </td>

                                                    <td className="px-4 py-3 text-right">
                                                        <div className="flex items-center justify-end gap-2">
                                                            {quote.status === "accepted" &&
                                                                ["owner", "manager", "cashier"].includes(role) &&
                                                                !quote.converted_sale && (
                                                                    <button
                                                                        type="button"
                                                                        onClick={() => {
                                                                            window.location.href =
                                                                                `/pos?quotation=${quote.id}`;
                                                                        }}
                                                                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                                                                    >
                                                                        Open in POS
                                                                    </button>
                                                                )}

                                                        {canUseCRM &&
                                                            ![
                                                                "converted",
                                                                "cancelled",
                                                            ].includes(
                                                                quote.status,
                                                            ) && (
                                                                <select
                                                                    value={
                                                                        quote.status
                                                                    }
                                                                    onChange={(
                                                                        event,
                                                                    ) =>
                                                                        void changeQuoteStatus(
                                                                            quote,
                                                                            event
                                                                                .target
                                                                                .value as CustomerQuotationStatus,
                                                                        )
                                                                    }
                                                                    className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
                                                                >
                                                                    <option value="draft">
                                                                        Draft
                                                                    </option>
                                                                    <option value="sent">
                                                                        Sent
                                                                    </option>
                                                                    <option value="accepted">
                                                                        Accepted
                                                                    </option>
                                                                    <option value="rejected">
                                                                        Rejected
                                                                    </option>
                                                                    <option value="expired">
                                                                        Expired
                                                                    </option>
                                                                    <option value="cancelled">
                                                                        Cancelled
                                                                    </option>
                                                                </select>
                                                            )}

                                                            {quote.status === "converted" &&
                                                                quote.converted_sale && (
                                                                    <span className="text-xs font-semibold text-emerald-700">
                                                                        Sale #{quote.converted_sale}
                                                                    </span>
                                                                )}
                                                        </div>
                                                    </td>
                                                </tr>
                                            ),
                                        )}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </section>
                </div>
            )}
        </div>
    );
}
