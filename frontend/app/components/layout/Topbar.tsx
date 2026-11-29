import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import {
    Bell,
    Building2,
    ChevronDown,
    LogOut,
    Menu,
    Search,
    Settings,
} from "lucide-react";

import { useAuth } from "../../context/AuthContext";
import { businessSettingsApi, paymentSettlementApi, reportApi } from "../../lib/api";
import { PWAInstallButton } from "../pwa/PWAInstallButton";

type TopbarProps = {
    onMenuClick?: () => void;
    menuExpanded?: boolean;
};

export default function Topbar({
    onMenuClick,
    menuExpanded = false,
}: TopbarProps) {
    const navigate = useNavigate();

    const {
        user,
        logout,
    } = useAuth();

    const [notificationsOpen, setNotificationsOpen] =
        useState(false);

    const [profileOpen, setProfileOpen] =
        useState(false);
    const [pageSearch, setPageSearch] = useState("");
    const searchRef = useRef<HTMLInputElement>(null);
    const [branchName, setBranchName] = useState("Current Branch");
    const [alerts, setAlerts] = useState<{ title: string; detail: string; path: string }[]>([]);

    useEffect(() => {
        if (!user) return;
        void businessSettingsApi.get().then((settings) => setBranchName(settings.branch?.name || "All Branches")).catch(() => undefined);
        if (!["owner", "admin", "manager", "accountant"].includes(user.role)) return;
        void Promise.allSettled([
            reportApi.inventoryOverview(),
            reportApi.customerCredit(),
            paymentSettlementApi.list("pending"),
        ]).then(([inventoryResult, creditResult, settlementResult]) => {
            const next: { title: string; detail: string; path: string }[] = [];
            if (inventoryResult.status === "fulfilled" && inventoryResult.value.summary.low_stock_count) next.push({ title: "Stock needs attention", detail: `${inventoryResult.value.summary.low_stock_count} low-stock product${inventoryResult.value.summary.low_stock_count === 1 ? "" : "s"}.`, path: "/inventory" });
            if (creditResult.status === "fulfilled" && Number(creditResult.value.summary.overdue_ar) > 0) next.push({ title: "Customer debt overdue", detail: `${creditResult.value.summary.overdue_customers} customer account${creditResult.value.summary.overdue_customers === 1 ? "" : "s"} require follow-up.`, path: "/customers" });
            if (settlementResult.status === "fulfilled" && settlementResult.value.length) next.push({ title: "Settlements pending", detail: `${settlementResult.value.length} payment settlement${settlementResult.value.length === 1 ? "" : "s"} await review.`, path: "/payment-settlements" });
            setAlerts(next);
        });
    }, [user]);

    function handleLogout() {
        setProfileOpen(false);

        logout();

        navigate("/login", {
            replace: true,
        });
    }

    const displayName =
        user?.first_name?.trim() ||
        user?.username ||
        "User";

    const role =
        user?.role
            ? user.role.charAt(0).toUpperCase() +
            user.role.slice(1)
            : "User";

    const avatarLetter =
        displayName.charAt(0).toUpperCase();

    const quickPages = [
        { label: "Dashboard", path: "/" },
        { label: "Point of sale", path: "/pos" },
        { label: "Sales and receipts", path: "/sales" },
        { label: "Products", path: "/products" },
        { label: "Inventory", path: "/inventory" },
        { label: "Purchases and suppliers", path: "/suppliers" },
        { label: "Customers", path: "/customers" },
        { label: "Money and accounting", path: "/money" },
        { label: "Reports", path: "/reports" },
        { label: "Staff", path: "/staff" },
        { label: "Settings", path: "/settings" },
    ];
    const matchingPages = pageSearch.trim()
        ? quickPages.filter((page) => page.label.toLowerCase().includes(pageSearch.trim().toLowerCase())).slice(0, 5)
        : [];

    useEffect(() => {
        const focusSearch = (event: KeyboardEvent) => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
                event.preventDefault();
                searchRef.current?.focus();
            }
            if (event.key === "Escape") setPageSearch("");
        };
        window.addEventListener("keydown", focusSearch);
        return () => window.removeEventListener("keydown", focusSearch);
    }, []);

    return (
        <header className="topbar">
            <div className="topbar-left">
                <button
                    type="button"
                    className="mobile-menu-button"
                    onClick={onMenuClick}
                    aria-label="Open navigation"
                    aria-expanded={menuExpanded}
                    aria-controls="primary-navigation"
                >
                    <Menu size={20} />
                </button>

                <div className="topbar-search">
                    <Search className="search-icon" size={18} />
                    <input
                        ref={searchRef}
                        type="search"
                        value={pageSearch}
                        onChange={(event) => setPageSearch(event.target.value)}
                        onKeyDown={(event) => {
                            if (event.key === "Enter" && matchingPages[0]) {
                                navigate(matchingPages[0].path);
                                setPageSearch("");
                            }
                        }}
                        placeholder="Find a page..."
                        aria-label="Find a page"
                        aria-expanded={matchingPages.length > 0}
                        aria-controls="quick-page-results"
                    />
                    <span className="search-shortcut">Ctrl K</span>
                    {matchingPages.length > 0 && <div className="quick-page-results" id="quick-page-results" role="listbox" aria-label="Matching pages">
                        {matchingPages.map((page) => <button key={page.path} type="button" role="option" aria-selected="false" onClick={() => { navigate(page.path); setPageSearch(""); }}>{page.label}</button>)}
                    </div>}
                </div>
            </div>

            <div className="topbar-actions">
                <PWAInstallButton />

                <button
                    type="button"
                    className="branch-selector"
                >
                    <span className="branch-icon">
                        <Building2 size={16} />
                    </span>

                    <span className="branch-details">
                        <strong>{branchName}</strong>
                        <small>
                            Current branch
                        </small>
                    </span>

                    <span className="dropdown-arrow">
                        <ChevronDown size={14} />
                    </span>
                </button>

                <div className="topbar-dropdown">
                    <button
                        type="button"
                        className="topbar-icon-button notification-button"
                        aria-label="Notifications"
                        onClick={() =>
                            setNotificationsOpen(
                                (current) => !current,
                            )
                        }
                    >
                        <Bell size={18} />

                        {alerts.length > 0 && <span className="notification-badge">{alerts.length}</span>}
                    </button>

                    {notificationsOpen && (
                        <div className="dropdown-panel notification-panel">
                            <div className="dropdown-header">
                                <strong>
                                    Notifications
                                </strong>

                                <span>
                                    {alerts.length} open
                                </span>
                            </div>

                            {alerts.map((alert) => (
                                <button key={alert.title} type="button" className="notification-item w-full text-left" onClick={() => { setNotificationsOpen(false); navigate(alert.path); }}>
                                    <strong>{alert.title}</strong>
                                    <span>{alert.detail}</span>
                                </button>
                            ))}
                            {alerts.length === 0 && <div className="notification-item"><strong>All caught up</strong><span>No operational alerts require attention.</span></div>}
                            <button type="button" className="view-all-button" onClick={() => { setNotificationsOpen(false); navigate("/"); }}>Open command centre</button>
                        </div>
                    )}
                </div>

                <div className="topbar-dropdown">
                    <button
                        type="button"
                        className="profile-button"
                        onClick={() =>
                            setProfileOpen(
                                (current) => !current,
                            )
                        }
                        aria-label="Open profile menu"
                    >
                        <span className="profile-avatar">
                            {avatarLetter}
                        </span>

                        <span className="profile-details">
                            <strong>
                                {displayName}
                            </strong>

                            <small>
                                {role}
                            </small>
                        </span>

                        <span className="dropdown-arrow">
                            <ChevronDown size={14} />
                        </span>
                    </button>

                    {profileOpen && (
                        <div className="dropdown-panel profile-panel">
                            <button type="button" onClick={() => { setProfileOpen(false); navigate("/settings"); }}>
                                <Settings size={15} />
                                Settings
                            </button>

                            <button
                                type="button"
                                onClick={handleLogout}
                            >
                                <LogOut size={15} />
                                Sign out
                            </button>
                        </div>
                    )}
                </div>
            </div>
        </header>
    );
}
