import { Field as UIField } from "../components/ui/Field";
import { normaliseKenyanPhone } from "../lib/format";
import { BUSINESS_PRESETS, getPreset } from "../lib/businessPresets";
import {
    useEffect,
    useMemo,
    useState,
} from "react";

import { useNavigate } from "react-router";
import { Check, Circle, CircleAlert } from "lucide-react";

import { useAuth } from "../context/AuthContext";

import {
    authApi,
    businessBranchApi,
    businessSettingsApi,
    categoryApi,
    productApi,
    salesApi,
    unitApi,
    type BusinessBranch,
    type BusinessConfiguration,
    type MpesaConfiguration,
    type OnboardingReadiness,
    type CreateProductPayload,
} from "../lib/api";


type StaffRole =
    | "manager"
    | "cashier"
    | "stock_keeper"
    | "salesperson";


const steps = ["Business", "Products", "First sale"];
const onboardingStages = [1, 5, 9];
const starterProducts: Record<string, Array<{ name: string; price: string }>> = {
    general_retail: [{ name: "Bottled water", price: "50" }, { name: "Bread", price: "70" }, { name: "Cooking oil 1L", price: "320" }],
    supermarket: [{ name: "Bottled water", price: "50" }, { name: "Bread", price: "70" }, { name: "Milk 500ml", price: "65" }],
    pharmacy: [{ name: "Pain relief tablets", price: "100" }, { name: "Vitamin C", price: "250" }, { name: "Hand sanitizer", price: "180" }],
    restaurant: [{ name: "Tea", price: "50" }, { name: "Chai and mandazi", price: "100" }, { name: "Lunch plate", price: "350" }],
    salon: [{ name: "Haircut", price: "300" }, { name: "Shampoo", price: "450" }, { name: "Hair treatment", price: "800" }],
    hardware: [{ name: "Cement 50kg", price: "850" }, { name: "Nails 1kg", price: "250" }, { name: "Paint 4L", price: "1800" }],
    wholesale: [{ name: "Bottled water (crate)", price: "500" }, { name: "Cooking oil (carton)", price: "3200" }, { name: "Sugar (50kg)", price: "8500" }],
    fashion: [{ name: "T-shirt", price: "800" }, { name: "Jeans", price: "1800" }, { name: "Socks", price: "250" }],
    electronics: [{ name: "USB cable", price: "500" }, { name: "Phone charger", price: "1200" }, { name: "Earphones", price: "900" }],
    other: [{ name: "Item 1", price: "100" }, { name: "Item 2", price: "250" }, { name: "Item 3", price: "500" }],
};


export default function Onboarding() {
    const navigate = useNavigate();

    const {
        user,
        refreshUser,
    } = useAuth();

    const [
        config,
        setConfig,
    ] = useState<BusinessConfiguration | null>(
        null,
    );

    const [
        branches,
        setBranches,
    ] = useState<BusinessBranch[]>([]);

    const [
        mpesa,
        setMpesa,
    ] = useState<MpesaConfiguration[]>([]);

    const [
        readiness,
        setReadiness,
    ] = useState<OnboardingReadiness | null>(
        null,
    );

    const [
        step,
        setStep,
    ] = useState(1);

    const [
        loading,
        setLoading,
    ] = useState(true);

    const [
        saving,
        setSaving,
    ] = useState(false);

    const [
        error,
        setError,
    ] = useState("");

    const [
        success,
        setSuccess,
    ] = useState("");

    const [
        staff,
        setStaff,
    ] = useState({
        first_name: "",
        last_name: "",
        phone: "",
        password: "",
        role: "cashier" as StaffRole,
        branch: "",
        commission_rate: "0",
    });


    async function reloadReadiness() {
        const result =
            await authApi.onboardingReadiness();

        setReadiness(result);

        return result;
    }


    useEffect(() => {
        let cancelled = false;

        void businessSettingsApi.get()
            .then((settings) => {
                if (cancelled) return;
                    setConfig(settings);
                    const saved = settings.business_settings.onboarding_step;
                    setStep(saved <= 1 ? 1 : saved <= 5 ? 5 : 9);

                    const defaultBranch = settings.branch?.id;

                    if (defaultBranch) {
                        setStaff(
                            (current) => ({
                                ...current,
                                branch:
                                    String(
                                        defaultBranch,
                                    ),
                            }),
                        );
                    }
            })
            .catch(() => {
                if (cancelled) return;
                setError(
                    "Unable to load business setup.",
                );
            })
            .finally(() => {
                if (!cancelled) setLoading(false);
            });

        void Promise.all([
            businessBranchApi.list(),
            salesApi.getMpesaConfigurations().catch(() => []),
            authApi.onboardingReadiness(),
        ]).then(([branchData, mpesaData, readinessData]) => {
            if (cancelled) return;
            setBranches(branchData);
            setMpesa(mpesaData);
            setReadiness(readinessData);
            const defaultBranch = branchData[0]?.id;
            if (defaultBranch) {
                setStaff((current) => ({
                    ...current,
                    branch: current.branch || String(defaultBranch),
                }));
            }
        }).catch(() => {
            if (!cancelled) setError("Some setup checks could not be loaded. Please retry.");
        });

        return () => {
            cancelled = true;
        };
    }, []);


    const requirements = useMemo(
        () => [
            {
                label: "Active warehouse",
                ready:
                    (readiness?.warehouses ??
                        0) >= 1,
                detail: `${
                    readiness?.warehouses ??
                    0
                } configured`,
            },

            {
                label: "Product catalog",
                ready:
                    (readiness?.products ??
                        0) >= 1,
                optional: true,
                detail: `${
                    readiness?.products ??
                    0
                } active products`,
            },

            {
                label:
                    "Default payment methods",
                ready:
                    (readiness
                        ?.payment_methods ??
                        0) >= 6,
                detail: `${
                    readiness
                        ?.payment_methods ??
                    0
                } / 6 ready`,
            },

            {
                label: "Staff accounts",
                ready:
                    (readiness?.staff ??
                        0) >= 1,
                optional: true,
                detail: `${
                    readiness?.staff ?? 0
                } created`,
            },

            {
                label: "M-PESA",
                ready: mpesa.length > 0,
                optional: true,
                detail:
                    mpesa.length > 0
                        ? "Configured"
                        : "Optional for cash-only POS",
            },
        ],
        [readiness, mpesa],
    );


    const requiredReady = (readiness?.warehouses ?? 0) >= 1 && (readiness?.products ?? 0) >= 1;


    const readyCount =
        requirements.filter(
            (item) =>
                item.ready,
        ).length;


    const progress = Math.round(
        (readyCount /
            requirements.length) *
            100,
    );


    function update<
        K extends keyof BusinessConfiguration,
    >(
        section: K,
        values: Partial<
            BusinessConfiguration[K]
        >,
    ) {
        setConfig((current) =>
            current
                ? {
                      ...current,
                      [section]: {
                          ...current[
                              section
                          ],
                          ...values,
                      },
                  }
                : current,
        );
    }

    function applyBusinessPreset(key: string) {
        const preset = getPreset(key);
        if (!preset) return;
        setConfig((current) => current ? {
            ...current,
            business: { ...current.business, business_type: key },
            receipt_settings: { ...current.receipt_settings, ...preset.receipt },
            tax_settings: { ...current.tax_settings, ...preset.tax },
            cash_pos_settings: { ...current.cash_pos_settings, ...preset.cash },
        } : current);
    }

    async function createStarterProducts() {
        if (!config || !user?.business_id) return;
        setSaving(true); setError(""); setSuccess("");
        try {
            const selected = config.business.business_type || "general_retail";
            const definitions = starterProducts[selected] || starterProducts.other;
            const [existingCategories, existingUnits, existingProducts] = await Promise.all([
                categoryApi.list(), unitApi.list(), productApi.list({ page: 1, page_size: 500, status: "all" }),
            ]);
            const category = existingCategories.find((item) => item.name.toLowerCase() === "starter products")
                || await categoryApi.create({ name: "Starter Products", is_active: true });
            const unit = existingUnits.find((item) => item.abbreviation.toLowerCase() === "each")
                || await unitApi.create({ name: "Each", abbreviation: "each", is_active: true });
            const existingSkus = new Set(existingProducts.results.map((item) => item.sku.toLowerCase()));
            for (const [index, item] of definitions.entries()) {
                const sku = `START-${selected.toUpperCase()}-${index + 1}`;
                if (existingSkus.has(sku.toLowerCase())) continue;
                const payload: CreateProductPayload = {
                    category: category.id, brand: null, unit: unit.id, name: item.name,
                    sku, cost_price: "0", selling_price: item.price, wholesale_price: null,
                    tax_rate: config.tax_settings.tax_enabled ? config.tax_settings.default_tax_rate : "0",
                    track_stock: true, reorder_level: "0", is_active: true,
                };
                await productApi.create(payload);
            }
            const updated = await authApi.onboardingReadiness();
            setReadiness(updated);
            setSuccess("Starter products added. You can edit their names and prices in the product catalog.");
        } catch (err: any) {
            setError(err?.response?.data?.detail || "Could not create starter products. You can add them from the product catalog.");
        } finally { setSaving(false); }
    }


    async function saveStep(
        nextStep: number,
    ) {
        if (!config) return;

        setSaving(true);
        setError("");
        setSuccess("");

        try {
            const updated =
                await businessSettingsApi.update(
                    {
                        business:
                            config.business,

                        branch:
                            config.branch,

                        owner:
                            config.owner,

                        receipt_settings:
                            config.receipt_settings,

                        tax_settings:
                            config.tax_settings,

                        cash_pos_settings:
                            config.cash_pos_settings,

                        business_settings: {
                            ...config.business_settings,

                            onboarding_step:
                                nextStep,

                            onboarding_completed:
                                config
                                    .business_settings
                                    .onboarding_completed,
                        },
                    },
                );

            setConfig(updated);

            setStep(nextStep);

            setSuccess(
                "Setup progress saved.",
            );
        } catch (err: any) {
            setError(
                err?.response?.data
                    ?.detail ||
                    "Could not save this setup step.",
            );
        } finally {
            setSaving(false);
        }
    }


    async function finishOnboarding() {
        if (!config) return;

        if (!requiredReady) {
            setError(
                "Your starter workspace is not ready yet. Please retry loading setup or contact support.",
            );

            return;
        }

        setSaving(true);
        setError("");
        setSuccess("");

        try {
            const updated =
                await businessSettingsApi.update(
                    {
                        business: config.business,
                        receipt_settings: config.receipt_settings,
                        tax_settings: config.tax_settings,
                        cash_pos_settings: config.cash_pos_settings,
                        business_settings: {
                            ...config.business_settings,

                            onboarding_step:
                                9,

                            onboarding_completed:
                                true,
                        },
                    },
                );

            setConfig(updated);

            await refreshUser();

            setSuccess(
                "Business setup completed.",
            );

            navigate("/pos", {
                replace: true,
            });
        } catch (err: any) {
            setError(
                err?.response?.data
                    ?.detail ||
                    "Unable to complete onboarding.",
            );
        } finally {
            setSaving(false);
        }
    }


    async function createStaff() {
        const firstName =
            staff.first_name.trim();

        const phone = normaliseKenyanPhone(staff.phone);

        if (!firstName || !phone) {
            setError(
                "Enter the staff member's first name and phone number.",
            );

            return;
        }

        if (!staff.branch) {
            setError(
                "Select the branch where this staff member works.",
            );

            return;
        }

        if (
            staff.password &&
            staff.password.length < 8
        ) {
            setError(
                "If you use a password, it must contain at least 8 characters.",
            );

            return;
        }

        setSaving(true);
        setError("");
        setSuccess("");

        try {
            await authApi.createStaff({
                first_name:
                    firstName,

                last_name:
                    staff.last_name.trim(),

                phone,

                password:
                    staff.password ||
                    undefined,

                role:
                    staff.role,

                branch:
                    Number(
                        staff.branch,
                    ),

                commission_rate:
                    staff.commission_rate,
            });

            setStaff(
                (current) => ({
                    ...current,
                    first_name: "",
                    last_name: "",
                    phone: "",
                    password: "",
                    role: "cashier",
                    commission_rate:
                        "0",
                }),
            );

            await reloadReadiness();

            setSuccess(
                "Staff account created. They can now use Staff phone login and request an OTP.",
            );
        } catch (err: any) {
            const data =
                err?.response?.data;

            setError(
                data?.detail ||
                    data?.phone?.[0] ||
                    data?.branch?.[0] ||
                    "Unable to create staff account.",
            );
        } finally {
            setSaving(false);
        }
    }


    if (loading) {
        return (
            <main className="grid min-h-screen place-items-center bg-slate-50">
                <div className="text-center">
                    <div className="mx-auto h-9 w-9 animate-spin rounded-full border-4 border-slate-200 border-t-brand-600" />

                    <p className="mt-3 text-sm text-slate-500">
                        Loading DukaOS
                        setup...
                    </p>
                </div>
            </main>
        );
    }


    if (!config) {
        return (
            <main className="grid min-h-screen place-items-center bg-slate-50 px-4">
                <div className="max-w-md rounded-2xl border bg-white p-6 text-center shadow-sm">
                    <h1 className="font-bold text-slate-900">
                        Setup unavailable
                    </h1>

                    <p className="mt-2 text-sm text-red-700">
                        {error}
                    </p>
                </div>
            </main>
        );
    }


    return (
        <main className="min-h-screen bg-slate-50 px-4 py-6 sm:py-8">
            <div className="mx-auto max-w-6xl">
                <header className="mb-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
                    <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-start">
                        <div>
                            <p className="text-sm font-semibold text-brand-600">
                                DukaOS
                                Business Setup
                            </p>

                            <h1 className="mt-1 text-2xl font-bold text-slate-900 sm:text-3xl">
                                Get your
                                business ready
                                to sell
                            </h1>

                            <p className="mt-2 max-w-2xl text-sm text-slate-600 sm:text-base">
                                Your registered business and owner details are already filled in. Complete this guided setup to unlock DukaOS.
                            </p>
                        </div>

                    </div>

                    <div className="mt-6">
                        <div className="flex items-center justify-between text-sm">
                            <span className="font-semibold text-slate-700">
                                Operational
                                readiness
                            </span>

                            <span className="font-bold text-brand-600">
                                {progress}%
                            </span>
                        </div>

                        <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-200">
                            <div
                                className="h-full rounded-full bg-brand-600 transition-all"
                                style={{
                                    width: `${progress}%`,
                                }}
                            />
                        </div>
                    </div>
                </header>


                <div className="grid gap-6 lg:grid-cols-[260px_minmax(0,1fr)]">
                    <aside className="h-fit rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                        <h2 className="px-2 text-sm font-bold text-slate-900">
                            Setup
                            checklist
                        </h2>

                        <div className="mt-3 space-y-1">
                            {steps.map(
                                (
                                    label,
                                    index,
                                ) => {
                                    const number = onboardingStages[index];

                                    const active =
                                        number ===
                                        step;

                                    return (
                                        <button
                                            key={
                                                label
                                            }
                                            type="button"
                                            onClick={() =>
                                                setStep(
                                                    number,
                                                )
                                            }
                                            className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm ${
                                                active
                                                    ? "bg-brand-50 font-semibold text-brand-700"
                                                    : "text-slate-600 hover:bg-slate-50"
                                            }`}
                                        >
                                            <span
                                                className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold ${
                                                    number <=
                                                    config
                                                        .business_settings
                                                        .onboarding_step
                                                        ? "bg-brand-600 text-white"
                                                        : "bg-slate-100 text-slate-500"
                                                }`}
                                            >
                                                {
                                                    number
                                                }
                                            </span>

                                            {
                                                label
                                            }
                                        </button>
                                    );
                                },
                            )}
                        </div>

                        <div className="mt-5 border-t pt-4">
                            <p className="px-2 text-xs font-bold uppercase tracking-wide text-slate-500">
                                Setup status
                            </p>

                            <div className="mt-3 space-y-3">
                                {requirements.map(
                                    (
                                        item,
                                    ) => (
                                        <div
                                            key={
                                                item.label
                                            }
                                            className="px-2"
                                        >
                                            <div className="flex gap-2">
                                                <span
                                                    className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-xs font-bold ${
                                                        item.ready
                                                            ? "bg-emerald-100 text-emerald-700"
                                                            : item.optional
                                                              ? "bg-slate-100 text-slate-500"
                                                              : "bg-amber-100 text-amber-700"
                                                    }`}
                                                >
                                                    {item.ready
                                                        ? <Check size={13} aria-hidden="true" />
                                                        : item.optional
                                                          ? <Circle size={11} aria-hidden="true" />
                                                          : <CircleAlert size={13} aria-hidden="true" />}
                                                </span>

                                                <div>
                                                    <p className="text-sm font-medium text-slate-700">
                                                        {
                                                            item.label
                                                        }
                                                    </p>

                                                    <p className="text-xs text-slate-500">
                                                        {
                                                            item.detail
                                                        }
                                                    </p>
                                                </div>
                                            </div>
                                        </div>
                                    ),
                                )}
                            </div>
                        </div>
                    </aside>


                    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8">
                        {error && (
                            <div
                                role="alert"
                                className="mb-5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
                            >
                                {error}
                            </div>
                        )}

                        {success && (
                            <div className="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-700">
                                {
                                    success
                                }
                            </div>
                        )}

                        {!config.business_settings.onboarding_completed && requiredReady && (
                            <div className="mb-6 flex flex-col gap-3 rounded-xl border border-brand-200 bg-brand-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                                <div><p className="font-semibold text-brand-900">Ready for the first sale?</p><p className="text-sm text-brand-800">Your business has a stock location and at least one product. Staff, payment methods and M-PESA can be set up later.</p></div>
                                <button type="button" disabled={saving} onClick={() => void finishOnboarding()} className="min-h-11 shrink-0 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">Start selling</button>
                            </div>
                        )}


                        {step === 1 && (
                            <>
                                <StepTitle
                                    title="Business information"
                                    text="Confirm the details customers and staff will see throughout DukaOS."
                                />

                                <div className="grid gap-4 sm:grid-cols-2">
                                    <Field
                                        label="Business name"
                                        value={
                                            config
                                                .business
                                                .name
                                        }
                                        onChange={(
                                            name,
                                        ) =>
                                            update(
                                                "business",
                                                {
                                                    name,
                                                },
                                            )
                                        }
                                    />

                                    <label className="block text-sm font-medium text-slate-700">
                                        Business type
                                        <select
                                            value={config.business.business_type || "general_retail"}
                                            onChange={(event) => applyBusinessPreset(event.target.value)}
                                            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
                                        >
                                            {BUSINESS_PRESETS.map((preset) => <option key={preset.key} value={preset.key}>{preset.label}</option>)}
                                        </select>
                                    </label>

                                    <Field
                                        label="Phone"
                                        value={
                                            config
                                                .business
                                                .phone
                                        }
                                        onChange={(
                                            phone,
                                        ) =>
                                            update(
                                                "business",
                                                {
                                                    phone,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Town"
                                        value={
                                            config
                                                .business
                                                .town ||
                                            ""
                                        }
                                        onChange={(
                                            town,
                                        ) =>
                                            update(
                                                "business",
                                                {
                                                    town,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="County"
                                        value={
                                            config
                                                .business
                                                .county ||
                                            ""
                                        }
                                        onChange={(
                                            county,
                                        ) =>
                                            update(
                                                "business",
                                                {
                                                    county,
                                                },
                                            )
                                        }
                                    />
                                </div>
                            </>
                        )}


                        {step === 2 && (
                            <>
                                <StepTitle
                                    title="Primary branch"
                                    text="Confirm the first branch that holds stock and processes sales."
                                />

                                {config.branch ? (
                                    <div className="grid gap-4 sm:grid-cols-2">
                                        <Field
                                            label="Branch name"
                                            value={
                                                config
                                                    .branch
                                                    .name
                                            }
                                            onChange={(
                                                name,
                                            ) =>
                                                update(
                                                    "branch",
                                                    {
                                                        name,
                                                    },
                                                )
                                            }
                                        />

                                        <Field
                                            label="Town"
                                            value={
                                                config
                                                    .branch
                                                    .town ||
                                                ""
                                            }
                                            onChange={(
                                                town,
                                            ) =>
                                                update(
                                                    "branch",
                                                    {
                                                        town,
                                                    },
                                                )
                                            }
                                        />

                                        <Field
                                            label="Phone"
                                            value={
                                                config
                                                    .branch
                                                    .phone ||
                                                ""
                                            }
                                            onChange={(
                                                phone,
                                            ) =>
                                                update(
                                                    "branch",
                                                    {
                                                        phone,
                                                    },
                                                )
                                            }
                                        />

                                        <Field
                                            label="Address"
                                            value={
                                                config
                                                    .branch
                                                    .address ||
                                                ""
                                            }
                                            onChange={(
                                                address,
                                            ) =>
                                                update(
                                                    "branch",
                                                    {
                                                        address,
                                                    },
                                                )
                                            }
                                        />
                                    </div>
                                ) : (
                                    <p className="rounded-xl bg-amber-50 p-4 text-sm text-amber-700">
                                        Your
                                        account
                                        does not
                                        currently
                                        have a
                                        branch
                                        assigned.
                                    </p>
                                )}
                            </>
                        )}


                        {step === 3 && (
                            <>
                                <StepTitle
                                    title="Owner account"
                                    text="Confirm the person responsible for this business."
                                />

                                <div className="grid gap-4 sm:grid-cols-2">
                                    <Field
                                        label="First name"
                                        value={
                                            config
                                                .owner
                                                .first_name
                                        }
                                        onChange={(
                                            first_name,
                                        ) =>
                                            update(
                                                "owner",
                                                {
                                                    first_name,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Last name"
                                        value={
                                            config
                                                .owner
                                                .last_name
                                        }
                                        onChange={(
                                            last_name,
                                        ) =>
                                            update(
                                                "owner",
                                                {
                                                    last_name,
                                                },
                                            )
                                        }
                                    />

                                    <div className="sm:col-span-2">
                                        <p className="text-sm font-medium text-slate-700">
                                            Login
                                            phone
                                        </p>

                                        <div className="mt-2 rounded-xl border bg-slate-50 px-4 py-3 text-sm text-slate-600">
                                            {
                                                config
                                                    .owner
                                                    .phone
                                            }
                                        </div>
                                    </div>
                                </div>
                            </>
                        )}


                        {step === 4 && (
                            <>
                                <StepTitle
                                    title="Business defaults"
                                    text="Set the receipt, tax and numbering defaults used by DukaOS."
                                />

                                <div className="grid gap-4 sm:grid-cols-2">
                                    <label className="text-sm font-medium text-slate-700">
                                        Receipt
                                        paper

                                        <select
                                            value={
                                                config
                                                    .receipt_settings
                                                    .paper_size
                                            }
                                            onChange={(
                                                event,
                                            ) =>
                                                update(
                                                    "receipt_settings",
                                                    {
                                                        paper_size:
                                                            event
                                                                .target
                                                                .value as
                                                                | "58mm"
                                                                | "80mm"
                                                                | "a4",
                                                    },
                                                )
                                            }
                                            className="mt-2 w-full rounded-xl border border-slate-300 bg-white px-4 py-3"
                                        >
                                            <option value="58mm">
                                                58
                                                mm
                                            </option>

                                            <option value="80mm">
                                                80
                                                mm
                                            </option>

                                            <option value="a4">
                                                A4
                                            </option>
                                        </select>
                                    </label>

                                    <Field
                                        label="Receipt prefix"
                                        value={
                                            config
                                                .business_settings
                                                .receipt_prefix
                                        }
                                        onChange={(
                                            receipt_prefix,
                                        ) =>
                                            update(
                                                "business_settings",
                                                {
                                                    receipt_prefix,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Invoice prefix"
                                        value={
                                            config
                                                .business_settings
                                                .invoice_prefix
                                        }
                                        onChange={(
                                            invoice_prefix,
                                        ) =>
                                            update(
                                                "business_settings",
                                                {
                                                    invoice_prefix,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Tax name"
                                        value={
                                            config
                                                .tax_settings
                                                .tax_name
                                        }
                                        onChange={(
                                            tax_name,
                                        ) =>
                                            update(
                                                "tax_settings",
                                                {
                                                    tax_name,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Default tax rate %"
                                        type="number"
                                        value={
                                            config
                                                .tax_settings
                                                .default_tax_rate
                                        }
                                        onChange={(
                                            default_tax_rate,
                                        ) =>
                                            update(
                                                "tax_settings",
                                                {
                                                    default_tax_rate,
                                                },
                                            )
                                        }
                                    />
                                </div>
                            </>
                        )}


                        {step === 5 && (
                            <>
                                <StepTitle
                                    title="Products"
                                    text="You need at least one active product before completing setup."
                                />

                                <StatusCard
                                    ready={
                                        (readiness?.products ??
                                            0) >
                                        0
                                    }
                                    title={`${readiness?.products ?? 0} active products`}
                                    text="Create products individually or use the product import tools."
                                />

                                <div className="mt-5 flex flex-wrap gap-3">
                                    <button type="button" onClick={() => void productApi.downloadImportTemplate()} className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700">Download CSV template</button>
                                    <button type="button" onClick={() => navigate("/products/operations")} className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700">Import from Excel / CSV</button>
                                    <button type="button" disabled={saving} onClick={() => void createStarterProducts()} className="rounded-lg border border-brand-300 bg-brand-50 px-4 py-2.5 text-sm font-semibold text-brand-800 disabled:opacity-50">{saving ? "Creating…" : "Use starter products"}</button>
                                    <button
                                        type="button"
                                        onClick={() =>
                                            navigate(
                                                "/products/new",
                                            )
                                        }
                                        className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white"
                                    >
                                        Add
                                        product
                                    </button>

                                    <button
                                        type="button"
                                        onClick={() =>
                                            navigate(
                                                "/products",
                                            )
                                        }
                                        className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700"
                                    >
                                        Product
                                        catalog
                                    </button>

                                    <button
                                        type="button"
                                        onClick={() =>
                                            navigate(
                                                "/inventory",
                                            )
                                        }
                                        className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700"
                                    >
                                        Inventory
                                    </button>
                                </div>
                            </>
                        )}


                        {step === 6 && (
                            <>
                                <StepTitle
                                    title="Staff accounts"
                                    text="Create branch-assigned staff. Phone OTP is the recommended login for cashiers and other shop staff."
                                />

                                <StatusCard
                                    ready={
                                        (readiness?.staff ??
                                            0) >
                                        0
                                    }
                                    optional
                                    title={`${readiness?.staff ?? 0} staff accounts`}
                                    text="Staff are optional for a one-person business and can be added later."
                                />

                                <div className="mt-6 grid gap-4 sm:grid-cols-2">
                                    <Field
                                        label="First name"
                                        value={
                                            staff.first_name
                                        }
                                        onChange={(
                                            first_name,
                                        ) =>
                                            setStaff(
                                                {
                                                    ...staff,
                                                    first_name,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Last name"
                                        value={
                                            staff.last_name
                                        }
                                        onChange={(
                                            last_name,
                                        ) =>
                                            setStaff(
                                                {
                                                    ...staff,
                                                    last_name,
                                                },
                                            )
                                        }
                                    />

                                    <Field
                                        label="Phone"
                                        placeholder="0712 345 678"
                                        value={
                                            staff.phone
                                        }
                                        onChange={(
                                            phone,
                                        ) =>
                                            setStaff(
                                                {
                                                    ...staff,
                                                    phone,
                                                },
                                            )
                                        }
                                    />

                                    <label className="text-sm font-medium text-slate-700">
                                        Branch

                                        <select
                                            value={
                                                staff.branch
                                            }
                                            onChange={(
                                                event,
                                            ) =>
                                                setStaff(
                                                    {
                                                        ...staff,
                                                        branch:
                                                            event
                                                                .target
                                                                .value,
                                                    },
                                                )
                                            }
                                            className="mt-2 w-full rounded-xl border border-slate-300 bg-white px-4 py-3"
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
                                                        {branch.town
                                                            ? ` — ${branch.town}`
                                                            : ""}
                                                    </option>
                                                ),
                                            )}
                                        </select>
                                    </label>

                                    <label className="text-sm font-medium text-slate-700">
                                        Role

                                        <select
                                            value={
                                                staff.role
                                            }
                                            onChange={(
                                                event,
                                            ) =>
                                                setStaff(
                                                    {
                                                        ...staff,
                                                        role: event
                                                            .target
                                                            .value as StaffRole,
                                                    },
                                                )
                                            }
                                            className="mt-2 w-full rounded-xl border border-slate-300 bg-white px-4 py-3"
                                        >
                                            <option value="cashier">
                                                Cashier
                                            </option>

                                            <option value="manager">
                                                Manager
                                            </option>

                                            <option value="stock_keeper">
                                                Stock
                                                keeper
                                            </option>

                                            <option value="salesperson">
                                                Salesperson
                                            </option>
                                        </select>
                                    </label>

                                    <Field
                                        label="Password (optional)"
                                        type="password"
                                        value={
                                            staff.password
                                        }
                                        onChange={(
                                            password,
                                        ) =>
                                            setStaff(
                                                {
                                                    ...staff,
                                                    password,
                                                },
                                            )
                                        }
                                    />

                                    {staff.role ===
                                        "salesperson" && (
                                        <Field
                                            label="Commission rate %"
                                            type="number"
                                            value={
                                                staff.commission_rate
                                            }
                                            onChange={(
                                                commission_rate,
                                            ) =>
                                                setStaff(
                                                    {
                                                        ...staff,
                                                        commission_rate,
                                                    },
                                                )
                                            }
                                        />
                                    )}
                                </div>

                                <div className="mt-5 rounded-xl border border-brand-100 bg-brand-50 p-4">
                                    <p className="font-semibold text-brand-900">
                                        Phone
                                        login
                                    </p>

                                    <p className="mt-1 text-sm text-brand-700">
                                        A
                                        password
                                        is not
                                        required.
                                        After you
                                        create the
                                        account,
                                        staff can
                                        open Staff
                                        phone
                                        login,
                                        enter this
                                        number and
                                        request an
                                        OTP.
                                    </p>

                                    <button
                                        type="button"
                                        onClick={() =>
                                            window.open(
                                                "/staff-login",
                                                "_blank",
                                            )
                                        }
                                        className="mt-3 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white"
                                    >
                                        Preview
                                        staff
                                        login
                                    </button>
                                </div>

                                <button
                                    type="button"
                                    disabled={
                                        saving
                                    }
                                    onClick={() =>
                                        void createStaff()
                                    }
                                    className="mt-5 rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                                >
                                    Create
                                    staff
                                    account
                                </button>
                            </>
                        )}


                        {step === 7 && (
                            <>
                                <StepTitle
                                    title="Payment methods"
                                    text="DukaOS requires the six default payment methods before setup can be marked complete."
                                />

                                <StatusCard
                                    ready={
                                        (readiness?.payment_methods ??
                                            0) >=
                                        6
                                    }
                                    title={`${readiness?.payment_methods ?? 0} / 6 payment methods ready`}
                                    text="Cash, M-PESA, bank, card, cheque and credit are managed from Settings."
                                />

                                <button
                                    type="button"
                                    onClick={() =>
                                        navigate(
                                            "/settings",
                                        )
                                    }
                                    className="mt-5 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white"
                                >
                                    Open
                                    payment
                                    settings
                                </button>
                            </>
                        )}


                        {step === 8 && (
                            <>
                                <StepTitle
                                    title="M-PESA"
                                    text="M-PESA configuration is optional for a cash-only shop and can be completed later."
                                />

                                <StatusCard
                                    ready={
                                        mpesa.length >
                                        0
                                    }
                                    optional
                                    title={
                                        mpesa.length >
                                        0
                                            ? "M-PESA configured"
                                            : "M-PESA not configured"
                                    }
                                    text="Configure Daraja credentials and test the connection from Settings when you are ready to accept M-PESA."
                                />

                                <button
                                    type="button"
                                    onClick={() =>
                                        navigate(
                                            "/settings",
                                        )
                                    }
                                    className="mt-5 rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white"
                                >
                                    Open
                                    M-PESA
                                    settings
                                </button>
                            </>
                        )}


                        {step === 9 && (
                            <>
                                <StepTitle
                                    title="Ready to use DukaOS"
                                    text="Your products are ready. Next, open the register and make your first sale. Staff, payments and M-PESA can be finished from the dashboard checklist."
                                />

                                <div className="grid gap-3 sm:grid-cols-2">
                                    {requirements.filter((item) => !["Default payment methods", "Staff accounts", "M-PESA"].includes(item.label)).map(
                                        (
                                            item,
                                        ) => (
                                            <StatusCard
                                                key={
                                                    item.label
                                                }
                                                ready={
                                                    item.ready
                                                }
                                                optional={
                                                    item.optional
                                                }
                                                title={
                                                    item.label
                                                }
                                                text={
                                                    item.detail
                                                }
                                            />
                                        ),
                                    )}
                                </div>

                                {config
                                    .business_settings
                                    .onboarding_completed ? (
                                    <div className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50 p-5">
                                        <p className="font-bold text-emerald-800">
                                            Setup
                                            completed
                                        </p>

                                        <p className="mt-1 text-sm text-emerald-700">
                                            Your
                                            business
                                            is marked
                                            ready.
                                            You can
                                            still
                                            return
                                            here to
                                            review
                                            setup.
                                        </p>
                                    </div>
                                ) : (
                                        <button
                                        type="button"
                                        disabled={
                                            saving ||
                                            !requiredReady
                                        }
                                        onClick={() =>
                                            void finishOnboarding()
                                        }
                                        className="mt-6 rounded-xl bg-brand-600 px-6 py-3 text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-40"
                                    >
                                        Go to first sale
                                    </button>
                                )}
                            </>
                        )}


                        <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t pt-5">
                            <button
                                type="button"
                                disabled={
                                    step === 1 ||
                                    saving
                                }
                                onClick={() =>
                                    setStep(onboardingStages[Math.max(0, onboardingStages.indexOf(step) - 1)])
                                }
                                className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:opacity-40"
                            >
                                Back
                            </button>

                            <div className="flex flex-wrap gap-2">
                                {step < 9 && (
                                    <button
                                        type="button"
                                        disabled={
                                            saving
                                        }
                                        onClick={() =>
                                            void saveStep(
                                                onboardingStages[onboardingStages.indexOf(step) + 1],
                                            )
                                        }
                                        className="rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                                    >
                                        {saving
                                            ? "Saving..."
                                            : "Save & continue"}
                                    </button>
                                )}
                            </div>
                        </div>


                        <p className="mt-5 text-center text-xs text-slate-500">
                            Signed in
                            as{" "}
                            {user?.first_name ||
                                user?.username ||
                                "business owner"}
                        </p>
                    </section>
                </div>
            </div>
        </main>
    );
}


function StepTitle({
    title,
    text,
}: {
    title: string;
    text: string;
}) {
    return (
        <div className="mb-6">
            <h2 className="text-xl font-bold text-slate-900 sm:text-2xl">
                {title}
            </h2>

            <p className="mt-1 text-sm text-slate-500">
                {text}
            </p>
        </div>
    );
}


function StatusCard({
    ready,
    optional = false,
    title,
    text,
}: {
    ready: boolean;
    optional?: boolean;
    title: string;
    text: string;
}) {
    return (
        <div
            className={`rounded-xl border p-4 ${
                ready
                    ? "border-emerald-200 bg-emerald-50"
                    : optional
                      ? "border-slate-200 bg-slate-50"
                      : "border-amber-200 bg-amber-50"
            }`}
        >
            <div className="flex items-start gap-3">
                <span
                    className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold ${
                        ready
                            ? "bg-emerald-100 text-emerald-700"
                            : optional
                              ? "bg-slate-200 text-slate-600"
                              : "bg-amber-100 text-amber-700"
                    }`}
                >
                    {ready
                        ? <Check size={15} aria-hidden="true" />
                        : optional
                          ? <Circle size={13} aria-hidden="true" />
                          : <CircleAlert size={15} aria-hidden="true" />}
                </span>

                <div>
                    <p className="font-semibold text-slate-800">
                        {title}

                        {optional &&
                            !ready && (
                                <span className="ml-2 text-xs font-normal text-slate-500">
                                    Optional
                                </span>
                            )}
                    </p>

                    <p className="mt-1 text-sm text-slate-500">
                        {text}
                    </p>
                </div>
            </div>
        </div>
    );
}


function Field({ label, value, onChange, type = "text", placeholder = "" }: { label: string; value: string; onChange: (value: string) => void; type?: string; placeholder?: string }) { const id = `onboarding-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`; return <UIField id={id} label={label}><input type={type} value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 outline-none transition focus:border-brand-600" /></UIField>; }

