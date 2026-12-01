import { NavLink } from "react-router";

import { useEffect, useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { businessSettingsApi } from "../../lib/api";
import { humanRole } from "../../lib/format";
import { LegalLinks } from "../legal/LegalPage";
import {
    BarChart3,
    Boxes,
    CircleDollarSign,
    FileBarChart,
    LayoutDashboard,
    Package,
    Percent,
    ScanLine,
    Settings,
    ShieldCheck,
    ShoppingCart,
    Truck,
    UserCog,
    Users,
    type LucideIcon,
} from "lucide-react";

type Role =
    | "owner"
    | "admin"
    | "manager"
    | "accountant"
    | "cashier"
    | "stock_keeper"
    | "salesperson";

type NavigationItem = {
    name: string;
    path: string;
    roles: Role[];
    permission?: string;
};

const allManagement: Role[] = [
    "owner",
    "admin",
    "manager",
];

const navigation: NavigationItem[] = [
    {
        name: "Dashboard",
        path: "/",
        roles: [
            "owner",
            "admin",
            "manager",
            "accountant",
        ],
    },
    {
        name: "Products",
        path: "/products",
        roles: [
            ...allManagement,
            "stock_keeper",
        ],
    },
    {
        name: "Inventory",
        path: "/inventory",
        roles: [
            ...allManagement,
            "stock_keeper",
        ],
    },
    {
        name: "POS",
        path: "/pos",
        roles: [
            ...allManagement,
            "cashier",
            "salesperson",
        ],
    },
    {
        name: "Sales",
        path: "/sales",
        roles: [
            ...allManagement,
            "cashier",
            "salesperson",
        ],
    },
    { name: "Promotions", path: "/promotions", roles: ["owner", "admin", "manager", "accountant", "cashier", "stock_keeper", "salesperson"], permission: "offers.manage" },
    {
        name: "Purchases",
        path: "/suppliers",
        roles: [
            ...allManagement,
            "stock_keeper",
            "accountant",
        ],
    },
    {
        name: "Customers",
        path: "/customers",
        roles: [
            ...allManagement,
            "cashier",
            "salesperson",
            "accountant",
        ],
    },
    {
        name: "Money",
        path: "/money",
        roles: [
            "owner",
            "admin",
            "manager",
            "accountant",
        ],
    },
    {
        name: "Staff",
        path: "/staff",
        roles: allManagement,
    },
    {
        name: "Reports",
        path: "/reports",
        roles: [
            "owner",
            "admin",
            "manager",
            "accountant",
        ],
    },
    {
        name: "Settings",
        path: "/settings",
        roles: allManagement,
    },
];

const navigationIcons: Record<string, LucideIcon> = {
    "/": LayoutDashboard,
    "/products": Package,
    "/promotions": Percent,
    "/inventory": Boxes,
    "/pos": ScanLine,
    "/sales": ShoppingCart,
    "/suppliers": Truck,
    "/customers": Users,
    "/money": CircleDollarSign,
    "/staff": UserCog,
    "/reports": FileBarChart,
    "/settings": Settings,
    "/platform": ShieldCheck,
};

const navigationGroups = [
    {
        name: "Home",
        paths: ["/"],
    },
    {
        name: "Sell",
        paths: ["/pos", "/sales", "/promotions", "/customers"],
    },
    {
        name: "Stock",
        paths: [
            "/products",
            "/inventory",
            "/suppliers",
        ],
    },
    {
        name: "Business",
        paths: ["/money", "/reports"],
    },
    {
        name: "Manage",
        paths: ["/staff", "/settings"],
    },
] as const;

type SidebarProps = {
    open?: boolean;
    onNavigate?: () => void;
};

export default function Sidebar({
    open = false,
    onNavigate,
}: SidebarProps) {
    const { user } = useAuth();
    const [businessName, setBusinessName] = useState("DukaOS");

    useEffect(() => {
        let active = true;
        void businessSettingsApi.get()
            .then((settings) => {
                if (active) setBusinessName(settings.business?.trading_name?.trim() || settings.business?.name || "DukaOS");
            })
            .catch(() => undefined);
        return () => { active = false; };
    }, []);

    const displayName =
        user?.first_name?.trim() ||
        user?.username ||
        "User";

    const role = humanRole(user?.role);

    const avatarLetter =
        displayName.charAt(0).toUpperCase();

    const visibleNavigation =
        navigation.filter((item) =>
            item.roles.includes(
                user?.role as Role,
            ) && (!item.permission || user?.role === "owner" || user?.role === "admin" || Boolean(user?.permissions?.[item.permission])),
        );

    return (
        <aside
            className={`sidebar ${
                open ? "open" : ""
            }`}
        >
            <div className="sidebar-brand">
                <div className="brand-logo">
                    D
                </div>

                <div>
                    <h1>DukaOS</h1>
                    <span>Business OS</span>
                </div>
            </div>

            <nav className="sidebar-nav" id="primary-navigation" aria-label="Main navigation">
                {user?.is_superuser && <div className="nav-section"><div className="nav-section-title">Platform</div><NavLink to="/platform" onClick={onNavigate} className={({isActive}) => `sidebar-link ${isActive ? "active" : ""}`}><ShieldCheck className="sidebar-link-icon" aria-hidden="true"/><span>Control Plane</span></NavLink></div>}
                {navigationGroups.map((group) => {
                    const items = visibleNavigation.filter((item) =>
                        group.paths.some((path) => path === item.path),
                    );

                    if (items.length === 0) return null;

                    return (
                        <div className="nav-section" key={group.name}>
                            <div className="nav-section-title">
                                {group.name}
                            </div>

                            {items.map((item) => {
                                const Icon = navigationIcons[item.path] ?? BarChart3;

                                return (
                                    <NavLink
                                        key={item.path}
                                        to={item.path}
                                        end={item.path === "/"}
                                        onClick={onNavigate}
                                        className={({ isActive }) =>
                                            `sidebar-link ${isActive ? "active" : ""}`
                                        }
                                    >
                                        <Icon
                                            className="sidebar-link-icon"
                                            aria-hidden="true"
                                        />
                                        <span>{item.name}</span>
                                    </NavLink>
                                );
                            })}
                        </div>
                    );
                })}
            </nav>

            <div className="sidebar-footer">
                <LegalLinks className="sidebar-legal-links" />
                <div className="business-info">
                    <strong>{businessName}</strong>

                    <span>
                        Business workspace
                    </span>
                </div>

                <div className="user-info">
                    <div className="user-avatar">
                        {avatarLetter}
                    </div>

                    <div>
                        <strong>
                            {displayName}
                        </strong>

                        <span>
                            {role}
                        </span>
                    </div>
                </div>
            </div>
        </aside>
    );
}
