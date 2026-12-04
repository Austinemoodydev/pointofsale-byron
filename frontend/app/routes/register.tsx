import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router";

import { authApi } from "../lib/api";
import { LegalLinks } from "../components/legal/LegalPage";
import { useAuth } from "../context/AuthContext";
import { Field as UIField } from "../components/ui/Field";
import { PasswordVisibilityToggle } from "../components/ui/PasswordVisibilityToggle";
import { normaliseKenyanPhone } from "../lib/format";

export default function Register() {
    const navigate = useNavigate();
    const { refreshUser } = useAuth();

    const [form, setForm] = useState({
        first_name: "",
        last_name: "",
        phone: "",
        password: "",
        confirm_password: "",
        business_name: "",
        town: "",
        county: "",
    });

    const [showPassword, setShowPassword] = useState(false);
    const [showConfirmPassword, setShowConfirmPassword] =
        useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState("");
    const [acceptTerms, setAcceptTerms] = useState(false);
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
    const formRef = useRef<HTMLFormElement>(null);

    function validateField(name: string) {
        const value = form[name as keyof typeof form];
        let message = "";
        if (["first_name", "phone", "business_name"].includes(name) && !value.trim()) message = "This field is required.";
        else if (name === "phone" && !normaliseKenyanPhone(value)) message = "Enter a valid Kenyan mobile number, e.g. 0712 345 678.";
        else if (name === "password" && value.length < 8) message = "Use at least 8 characters.";
        else if (name === "confirm_password" && value !== form.password) message = "Passwords do not match.";
        setFieldErrors((current) => ({ ...current, [name]: message }));
        return message;
    }

    function updateField(
        event: React.ChangeEvent<HTMLInputElement>,
    ) {
        const { name, value } = event.target;

        setForm((current) => ({
            ...current,
            [name]: value,
        }));
    }

    async function handleSubmit(
        event: React.FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();
        setError("");
        const invalid = ["first_name", "phone", "password", "confirm_password", "business_name"].find((name) => validateField(name));
        if (invalid) {
            setError("Review the highlighted fields before continuing.");
            formRef.current?.querySelector<HTMLElement>(`#${invalid}`)?.focus();
            return;
        }

        if (!acceptTerms) {
            setError("Accept the Terms of Service and Privacy Policy to create an account.");
            return;
        }

        setIsLoading(true);

        try {
            const registered = await authApi.register({
                first_name: form.first_name.trim(),
                last_name: form.last_name.trim(),
                phone: form.phone.trim(),
                password: form.password,
                business_name: form.business_name.trim(),
                town: form.town.trim(),
                county: form.county.trim(),
                accept_terms: acceptTerms,
            });

            await authApi.login({
                username: registered.phone || form.phone.trim(),
                password: form.password,
            });
            await refreshUser();

            navigate("/onboarding", {
                replace: true,
            });
        } catch (err: any) {
            const data = err?.response?.data;

            if (typeof data === "string") {
                setError(data);
            } else if (data) {
                const messages = Object.entries(data)
                    .flatMap(([field, value]) => {
                        if (Array.isArray(value)) {
                            return value.map((message) =>
                                `${field}: ${message}`,
                            );
                        }

                        return [`${field}: ${String(value)}`];
                    });

                setError(
                    messages.length
                        ? messages.join(" ")
                        : "Registration failed. Please check your details.",
                );
            } else {
                setError(
                    "Unable to create your account. Please try again.",
                );
            }
        } finally {
            setIsLoading(false);
        }
    }

    return (
        <main className="min-h-screen bg-slate-50 px-4 py-10">
            <div className="mx-auto w-full max-w-2xl">
                <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xl">
                    {/* Header */}

                    <div className="mb-8 text-center">
                        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-brand-600 text-xl font-bold text-white">
                            D
                        </div>

                        <h1 className="text-2xl font-bold text-slate-900">
                            Create your DukaOS account
                        </h1>

                        <p className="mt-2 text-sm text-slate-500">
                            Start with your mobile number and shop name. Add stock and connect M-PESA during guided setup.
                        </p>
                    </div>

                    {error && (
                        <div
                            role="alert"
                            className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
                        >
                            {error}
                        </div>
                    )}

                    <form ref={formRef} onSubmit={handleSubmit} className="space-y-8">
                        {/* Owner Information */}

                        <section>
                            <div className="mb-4">
                                <h2 className="text-base font-semibold text-slate-900">
                                    Owner information
                                </h2>

                                <p className="text-sm text-slate-500">
                                    Enter the details of the business owner.
                                </p>
                            </div>

                            <div className="grid gap-5 sm:grid-cols-2">
                                <Field
                                    label="First name"
                                    name="first_name"
                                    error={fieldErrors.first_name} onBlur={() => validateField("first_name")}
                                    value={form.first_name}
                                    onChange={updateField}
                                    required
                                />

                                <Field
                                    label="Last name"
                                    name="last_name"
                                    error={fieldErrors.last_name} onBlur={() => validateField("last_name")}
                                    value={form.last_name}
                                    onChange={updateField}
                                />

                                <Field
                                    label="Mobile number (used to sign in)"
                                    name="phone"
                                    error={fieldErrors.phone} onBlur={() => validateField("phone")}
                                    type="tel"
                                    value={form.phone}
                                    onChange={updateField}
                                    placeholder="0712 345 678"
                                    hint="Kenyan numbers beginning 07, 01 or +254 are accepted."
                                    required
                                />

                                <UIField id="password" label="Password" required error={fieldErrors.password} hint="Use at least 8 characters.">
                                    <div className="relative">
                                        <input
                                            id="password"
                                            name="password"
                                            type={showPassword ? "text" : "password"}
                                            value={form.password}
                                            onChange={updateField}
                                            placeholder="Minimum 8 characters"
                                            disabled={isLoading}
                                            onBlur={() => validateField("password")}
                                            required
                                            className="w-full rounded-lg border border-slate-300 px-4 py-3 pr-14 text-sm outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/10"
                                        />
                                        <PasswordVisibilityToggle visible={showPassword} onToggle={() => setShowPassword((current) => !current)} disabled={isLoading} />
                                    </div>
                                </UIField>

                                <UIField id="confirm_password" label="Confirm password" required error={fieldErrors.confirm_password}>
                                    <div className="relative">
                                        <input
                                            id="confirm_password"
                                            name="confirm_password"
                                            type={showConfirmPassword ? "text" : "password"}
                                            value={form.confirm_password}
                                            onChange={updateField}
                                            autoComplete="new-password"
                                            onBlur={() => validateField("confirm_password")}
                                            required
                                            className="w-full rounded-lg border border-slate-300 bg-white px-4 py-3 pr-14 text-sm text-slate-900 caret-slate-900 placeholder:text-slate-500 outline-none transition focus:border-brand-600 focus:ring-2 focus:ring-brand-600/10"
                                        />
                                        <PasswordVisibilityToggle visible={showConfirmPassword} onToggle={() => setShowConfirmPassword((current) => !current)} disabled={isLoading} />
                                    </div>
                                </UIField>
                            </div>
                        </section>

                        {/* Business Information */}

                        <section className="border-t border-slate-200 pt-8">
                            <div className="mb-4">
                                <h2 className="text-base font-semibold text-slate-900">
                                    Business information
                                </h2>

                                <p className="text-sm text-slate-500">
                                    This will become your main business account.
                                </p>
                            </div>

                            <div className="grid gap-5 sm:grid-cols-2">
                                <div className="sm:col-span-2">
                                    <Field
                                        label="Business name"
                                        name="business_name"
                                        error={fieldErrors.business_name} onBlur={() => validateField("business_name")}
                                    value={form.business_name}
                                        onChange={updateField}
                                        placeholder="e.g. Austin General Store"
                                        required
                                    />
                                </div>

                                <Field
                                    label="Town"
                                    name="town"
                                    error={fieldErrors.town} onBlur={() => validateField("town")}
                                    value={form.town}
                                    onChange={updateField}
                                    placeholder="e.g. Migori"
                                />

                                <Field
                                    label="County"
                                    name="county"
                                    error={fieldErrors.county} onBlur={() => validateField("county")}
                                    value={form.county}
                                    onChange={updateField}
                                    placeholder="e.g. Migori County"
                                />
                            </div>
                        </section>

                        {/* Submit */}

                        <label className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
                            <input
                                type="checkbox"
                                checked={acceptTerms}
                                onChange={(event) => setAcceptTerms(event.target.checked)}
                                required
                                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600"
                            />
                            <span>
                                I agree to the <Link to="/terms" target="_blank" className="font-semibold text-blue-600 hover:underline">Terms of Service</Link>{" "}
                                and acknowledge the <Link to="/privacy" target="_blank" className="font-semibold text-blue-600 hover:underline">Privacy Policy</Link>.
                            </span>
                        </label>

                        <button
                            type="submit"
                            disabled={isLoading}
                            className="w-full rounded-lg bg-brand-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                            {isLoading
                                ? "Creating account..."
                                : "Create DukaOS account"}
                        </button>
                    </form>

                    <div className="mt-6 text-center">
                        <p className="text-sm text-slate-500">
                            Already have an account?{" "}
                            <Link
                                to="/login"
                                className="font-semibold text-slate-900 hover:underline"
                            >
                                Sign in
                            </Link>
                        </p>
                    </div>
                    <LegalLinks className="mt-5 justify-center" />
                </div>
            </div>
        </main>
    );
}

interface FieldProps {
    label: string;
    name: string;
    type?: string;
    value: string;
    placeholder?: string;
    hint?: string;
    required?: boolean;
    error?: string;
    onBlur?: () => void;
    onChange: (
        event: React.ChangeEvent<HTMLInputElement>,
    ) => void;
}

function Field({
    label,
    name,
    type = "text",
    value,
    placeholder,
    hint,
    required = false,
    error,
    onBlur,
    onChange,
}: FieldProps) {
    const autoComplete = name === "first_name"
        ? "given-name"
        : name === "last_name"
          ? "family-name"
          : name === "phone"
            ? "tel"
            : name === "business_name"
              ? "organization"
              : undefined;
    return <UIField id={name} label={label} required={required} error={error} hint={hint}><input id={name} name={name} type={type} inputMode={name === "phone" ? "tel" : undefined} autoComplete={autoComplete} value={value} placeholder={placeholder} onChange={onChange} onBlur={onBlur} required={required} className="w-full rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 caret-slate-900 placeholder:text-slate-500 outline-none transition focus:border-brand-600 focus:ring-2 focus:ring-brand-600/10 disabled:bg-slate-100 disabled:text-slate-500" /></UIField>;
}
