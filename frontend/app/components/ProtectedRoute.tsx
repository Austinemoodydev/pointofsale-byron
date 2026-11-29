import { useEffect, useMemo, useRef } from "react";
import {
    Outlet,
    useLocation,
    useNavigate,
} from "react-router";

import { useAuth } from "../context/AuthContext";

type Role =
    | "owner"
    | "admin"
    | "manager"
    | "accountant"
    | "cashier"
    | "stock_keeper"
    | "salesperson";

const ROLE_HOME: Record<Role, string> = {
    owner: "/",
    admin: "/",
    manager: "/",
    accountant: "/money",
    cashier: "/pos",
    stock_keeper: "/inventory",
    salesperson: "/pos",
};

const ACCESS: Record<Role, string[]> = {
    owner: ["*"],

    admin: ["*"],

    manager: [
        "/",
        "/products",
        "/inventory",
        "/pos",
        "/sales",
        "/suppliers",
        "/customers",
        "/money",
        "/payment-settlements",
        "/payment-audit",
        "/payment-approvals",
        "/hr",
        "/reports",
        "/settings",
    ],

    accountant: [
        "/",
        "/money",
        "/accounting",
        "/suppliers",
        "/customers",
        "/hr",
        "/reports",
    ],

    cashier: [
        "/pos",
        "/sales",
        "/customers",
    ],

    stock_keeper: [
        "/products",
        "/inventory",
        "/suppliers",
    ],

    salesperson: [
        "/pos",
        "/sales",
        "/customers",
    ],
};

const ONBOARDING_SUPPORT_PATHS = [
    "/onboarding",
    "/products",
    "/inventory",
    "/settings",
];

function isOnboardingSupportPath(pathname: string) {
    return ONBOARDING_SUPPORT_PATHS.some((path) => routeMatches(pathname, path));
}

function routeMatches(
    pathname: string,
    allowedPath: string,
) {
    if (allowedPath === "*") return true;

    if (allowedPath === "/") {
        return pathname === "/";
    }

    return (
        pathname === allowedPath ||
        pathname.startsWith(`${allowedPath}/`)
    );
}

function roleHome(role?: string) {
    return ROLE_HOME[role as Role] || "/";
}

function canAccess(
    role: string | undefined,
    pathname: string,
    isSuperuser = false,
) {
    if (isSuperuser) return pathname === "/platform";
    if (pathname === "/platform") return false;
    if (!role) return false;

    const rules = ACCESS[role as Role];

    if (!rules) return false;

    // Setup belongs to the business owner/admin.
    if (pathname === "/onboarding") {
        return ["owner", "admin"].includes(role);
    }

    return rules.some((allowed) =>
        routeMatches(pathname, allowed),
    );
}

export default function ProtectedRoute() {
    const {
        isAuthenticated,
        isLoading,
        user,
    } = useAuth();

    const location = useLocation();
    const navigate = useNavigate();
    const redirectStarted = useRef(false);

    const permitted = useMemo(
        () =>
            Boolean(
                user &&
                    canAccess(
                        user.role,
                        location.pathname,
                        user.is_superuser,
                    ),
            ),
        [user, location.pathname],
    );

    useEffect(() => {
        if (isLoading) return;

        if (!isAuthenticated) {
            if (!redirectStarted.current) {
                redirectStarted.current = true;

                void navigate("/login", {
                    replace: true,
                    state: {
                        from: location.pathname,
                    },
                });
            }

            return;
        }

        redirectStarted.current = false;

        if (user?.is_superuser && location.pathname !== "/platform") {
            void navigate("/platform", { replace: true });
            return;
        }

        if (
            user &&
            !user.is_superuser &&
            !user.onboarding_completed &&
            ["owner", "admin"].includes(user.role) &&
            !isOnboardingSupportPath(location.pathname)
        ) {
            void navigate("/onboarding", { replace: true });
            return;
        }

        if (
            user &&
            !user.is_superuser &&
            user.onboarding_completed &&
            location.pathname === "/onboarding"
        ) {
            void navigate(roleHome(user.role), { replace: true });
            return;
        }

        if (
            user &&
            !user.is_superuser &&
            !user.onboarding_completed &&
            !["owner", "admin"].includes(user.role)
        ) {
            return;
        }

        if (user && !permitted) {
            const destination = roleHome(user.role);

            if (location.pathname !== destination) {
                void navigate(destination, {
                    replace: true,
                });
            }
        }
    }, [
        isAuthenticated,
        isLoading,
        location.pathname,
        navigate,
        permitted,
        user,
    ]);

    if (isLoading) {
        return (
            <div className="min-h-screen flex items-center justify-center bg-slate-50">
                <div className="text-center">
                    <div className="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-4 border-blue-100 border-t-blue-600" />

                    <p className="text-sm text-slate-500">
                        Loading DukaOS...
                    </p>
                </div>
            </div>
        );
    }

    if (!isAuthenticated || !user) {
        return null;
    }

    if (user.is_superuser && location.pathname !== "/platform") {
        return null;
    }

    if (
        !user.is_superuser &&
        !user.onboarding_completed &&
        ["owner", "admin"].includes(user.role) &&
        !isOnboardingSupportPath(location.pathname)
    ) {
        return null;
    }

    if (
        !user.is_superuser &&
        !user.onboarding_completed &&
        !["owner", "admin"].includes(user.role)
    ) {
        return (
            <main className="grid min-h-screen place-items-center bg-slate-950 px-6">
                <section className="w-full max-w-md rounded-2xl bg-white p-8 text-center shadow-2xl">
                    <div className="mx-auto grid h-12 w-12 place-items-center rounded-xl bg-amber-100 text-xl">⌛</div>
                    <h1 className="mt-5 text-xl font-bold text-slate-900">Business setup is in progress</h1>
                    <p className="mt-2 text-sm leading-6 text-slate-600">
                        Your business owner or administrator must finish DukaOS onboarding before staff can enter the workspace.
                    </p>
                </section>
            </main>
        );
    }

    if (!permitted) {
        return null;
    }

    return <Outlet />;
}
