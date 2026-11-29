import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Eye, EyeOff } from "lucide-react";
import type { Route } from "./+types/login";

import { Button } from "../components/ui/Button";
import { PWAInstallButton } from "../components/pwa/PWAInstallButton";
import { LegalLinks } from "../components/legal/LegalPage";
import { authApi } from "../lib/api";
import { useAuth } from "../context/AuthContext";

export function meta({ }: Route.MetaArgs) {
    return [
        { title: "Login | DukaOS" },
        {
            name: "description",
            content: "Sign in to your DukaOS business account.",
        },
    ];
}

export default function Login() {
    const navigate = useNavigate();
    const { refreshUser } = useAuth();

    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");

    const [showPassword, setShowPassword] = useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState("");

    async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
        event.preventDefault();

        setError("");

        if (!username.trim() || !password) {
            setError("Please enter your username and password.");
            return;
        }

        setIsLoading(true);

        try {
            await authApi.login({
                username: username.trim(),
                password,
            });

            const currentUser = await refreshUser();
            navigate(
                currentUser?.is_superuser
                    ? "/platform"
                    : currentUser?.onboarding_completed
                      ? "/"
                      : "/onboarding",
                { replace: true },
            );
        } catch (err: any) {
            if (import.meta.env.DEV) {
                console.error("DUKAOS LOGIN ERROR:", err);
                console.error("STATUS:", err?.response?.status);
                console.error("DATA:", err?.response?.data);
            }

            const status = err?.response?.status;

            if (status === 400 || status === 401) {
                setError("Incorrect username or password.");
            } else if (err?.code === "ERR_NETWORK") {
                setError("We could not reach DukaOS. Please try again shortly.");
            } else {
                setError("Unable to sign in right now. Please try again.");
            }
        }
        finally {
            setIsLoading(false);
        }
    }

    return (
        <main className="grid min-h-screen bg-slate-50 lg:grid-cols-2">
            <section className="hidden border-r border-blue-100 bg-blue-50 px-16 py-12 lg:flex lg:flex-col lg:justify-between">
                <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-base font-bold text-white shadow-sm">
                        D
                    </div>
                    <div>
                        <p className="font-semibold text-slate-900">DukaOS</p>
                        <p className="text-xs text-slate-500">Business operating system</p>
                    </div>
                </div>

                <div className="max-w-lg">
                    <p className="text-sm font-semibold uppercase tracking-[0.16em] text-blue-600">
                        Run your business clearly
                    </p>
                    <h1 className="mt-4 text-4xl font-semibold leading-tight tracking-tight text-slate-900">
                        Sales, stock, customers and finance in one workspace.
                    </h1>
                    <p className="mt-5 text-base leading-7 text-slate-600">
                        A focused operating system built for growing Kenyan businesses.
                    </p>
                </div>

                <p className="text-xs text-slate-500">
                    Secure access to your DukaOS workspace
                </p>
            </section>

            <section className="flex items-center justify-center px-6 py-12 sm:px-10">
                <div className="w-full max-w-md">
                    <div className="mb-8 lg:hidden">
                        <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-base font-bold text-white shadow-sm">
                            D
                        </div>
                        <p className="font-semibold text-slate-900">DukaOS</p>
                    </div>

                    <div className="mb-8">
                        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
                            Welcome back
                        </h2>
                        <p className="mt-2 text-sm text-slate-500">
                            Sign in to continue to your business workspace.
                        </p>
                    </div>

                    {/* Error */}
                    {error && (
                        <div
                            role="alert"
                            className="mb-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
                        >
                            {error}
                        </div>
                    )}

                    {/* Form */}
                    <form onSubmit={handleSubmit} className="space-y-5">
                        <div>
                            <label
                                htmlFor="username"
                                className="mb-2 block text-sm font-medium text-slate-700"
                            >
                                Username
                            </label>

                            <input
                                id="username"
                                type="text"
                                value={username}
                                onChange={(event) => setUsername(event.target.value)}
                                autoComplete="username"
                                placeholder="Enter your username"
                                disabled={isLoading}
                                className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3.5 text-sm text-slate-900 caret-slate-900 shadow-sm placeholder:text-slate-400 outline-none transition focus:border-blue-600 focus:ring-2 focus:ring-blue-600/10 disabled:bg-slate-100 disabled:text-slate-500"
                            />
                        </div>

                        <div>
                            <label
                                htmlFor="password"
                                className="mb-2 block text-sm font-medium text-slate-700"
                            >
                                Password
                            </label>

                            <div className="relative">
                                <input
                                    id="password"
                                    type={showPassword ? "text" : "password"}
                                    value={password}
                                    onChange={(event) => setPassword(event.target.value)}
                                    autoComplete="current-password"
                                    placeholder="Enter your password"
                                    disabled={isLoading}
                                    className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3.5 pr-12 text-sm text-slate-900 caret-slate-900 shadow-sm placeholder:text-slate-400 outline-none transition focus:border-blue-600 focus:ring-2 focus:ring-blue-600/10 disabled:bg-slate-100 disabled:text-slate-500"
                                />

                                <button
                                    type="button"
                                    onClick={() => setShowPassword((current) => !current)}
                                    disabled={isLoading}
                                    aria-label={showPassword ? "Hide password" : "Show password"}
                                    className="absolute right-3 top-1/2 flex -translate-y-1/2 items-center justify-center text-slate-400 hover:text-slate-700"
                                >
                                    {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                                </button>
                            </div>
                        </div>

                        <Button
                            type="submit"
                            disabled={isLoading}
                            size="lg"
                            className="w-full"
                        >
                            {isLoading ? "Signing in..." : "Sign in"}
                        </Button>
                    </form>

                    <div className="mt-6 text-center">
                        <Link
                            to="/staff-login"
                            className="text-sm font-medium text-blue-600 hover:text-blue-700"
                        >
                            Sign in with staff phone number
                        </Link>
                    </div>

                    <PWAInstallButton className="mx-auto mt-4" />
                    <LegalLinks className="mt-5 justify-center" />
                </div>
            </section>
        </main>
    );
}
