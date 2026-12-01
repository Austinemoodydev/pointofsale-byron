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
import { humanRole } from "../../lib/format";
import { businessSettingsApi, paymentSettlementApi, reportApi } from "../../lib/api";
import { PWAInstallButton } from "../pwa/PWAInstallButton";
import { usePWA } from "../../context/PWAContext";

type TopbarProps = {
    onMenuClick?: () => void;
    menuExpanded?: boolean;
};

export default function Topbar({
    onMenuClick,
    menuExpanded = false,
}: TopbarProps) {
    const navigate = useNavigate();
    const { isOnline, offlineQueueCount, syncingOfflineCount } = usePWA();

    const {
        user,
        logout,
    } = useAuth();

    const [notificationsOpen, setNotificationsOpen] =
        useState(false);

    const [profileOpen, setProfileOpen] =
        useState(false);
    const [pageSearch, setPageSearch] = useState("");
    const [highlightedPage, setHighlightedPage] = useState(0);
    const searchRef = useRef<HTMLInputElement>(null);
    const searchContainerRef = useRef<HTMLDivElement>(null);
    const notificationsRef = useRef<HTMLDivElement>(null);
    const profileRef = useRef<HTMLDivElement>(null);
    const notificationsTriggerRef = useRef<HTMLButtonElement>(null);
    const profileTriggerRef = useRef<HTMLButtonElement>(null);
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

    const role = humanRole(user?.role);

    const avatarLetter =
        displayName.charAt(0).toUpperCase();

    const quickPages = [
        { label: "Dashboard", path: "/", roles: ["owner", "admin", "manager", "accountant"] },
        { label: "Point of sale", path: "/pos", roles: ["owner", "admin", "manager", "cashier", "salesperson"] },
        { label: "Sales and receipts", path: "/sales", roles: ["owner", "admin", "manager", "cashier", "salesperson"] },
        { label: "Products", path: "/products", roles: ["owner", "admin", "manager", "stock_keeper"] },
        { label: "Inventory", path: "/inventory", roles: ["owner", "admin", "manager", "stock_keeper"] },
        { label: "Purchases and suppliers", path: "/suppliers", roles: ["owner", "admin", "manager", "stock_keeper", "accountant"] },
        { label: "Customers", path: "/customers", roles: ["owner", "admin", "manager", "cashier", "salesperson", "accountant"] },
        { label: "Money and accounting", path: "/money", roles: ["owner", "admin", "manager", "accountant"] },
        { label: "Reports", path: "/reports", roles: ["owner", "admin", "manager", "accountant"] },
        { label: "Staff", path: "/staff", roles: ["owner", "admin", "manager"] },
        { label: "Settings", path: "/settings", roles: ["owner", "admin", "manager"] },
        ...(user?.is_superuser ? [{ label: "Control Plane", path: "/platform", roles: [user.role] }] : []),
    ];
    const matchingPages = pageSearch.trim()
        ? quickPages.filter((page) => page.roles.includes(user?.role || "") && page.label.toLowerCase().includes(pageSearch.trim().toLowerCase())).slice(0, 5)
        : [];

    useEffect(() => {
        const focusSearch = (event: KeyboardEvent) => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
                event.preventDefault();
                searchRef.current?.focus();
            }
            if (event.key === "Escape") {
                if (notificationsOpen) {
                    setNotificationsOpen(false);
                    notificationsTriggerRef.current?.focus();
                } else if (profileOpen) {
                    setProfileOpen(false);
                    profileTriggerRef.current?.focus();
                }
                setPageSearch("");
            }
        };
        window.addEventListener("keydown", focusSearch);
        return () => window.removeEventListener("keydown", focusSearch);
    }, [notificationsOpen, profileOpen]);

    useEffect(() => {
        if (!notificationsOpen && !profileOpen && !pageSearch) return;
        const closeOutside = (event: MouseEvent) => {
            const target = event.target as Node;
            if (notificationsOpen && !notificationsRef.current?.contains(target)) setNotificationsOpen(false);
            if (profileOpen && !profileRef.current?.contains(target)) setProfileOpen(false);
            if (pageSearch && !searchContainerRef.current?.contains(target)) setPageSearch("");
        };
        document.addEventListener("mousedown", closeOutside);
        return () => document.removeEventListener("mousedown", closeOutside);
    }, [notificationsOpen, profileOpen, pageSearch]);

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

                <div className="topbar-search" ref={searchContainerRef}>
                    <Search className="search-icon" size={18} />
                    <input
                        ref={searchRef}
                        type="search"
                        value={pageSearch}
                        onChange={(event) => { setPageSearch(event.target.value); setHighlightedPage(0); }}
                        onKeyDown={(event) => {
                            if (event.key === "ArrowDown" && matchingPages.length) {
                                event.preventDefault();
                                setHighlightedPage((current) => (current + 1) % matchingPages.length);
                            } else if (event.key === "ArrowUp" && matchingPages.length) {
                                event.preventDefault();
                                setHighlightedPage((current) => (current - 1 + matchingPages.length) % matchingPages.length);
                            } else if (event.key === "Enter" && matchingPages[highlightedPage]) {
                                navigate(matchingPages[highlightedPage].path);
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
                        {matchingPages.map((page, index) => <button key={page.path} type="button" role="option" aria-selected={index === highlightedPage} className={index === highlightedPage ? "bg-brand-50 text-brand-700" : ""} onMouseEnter={() => setHighlightedPage(index)} onClick={() => { navigate(page.path); setPageSearch(""); }}>{page.label}</button>)}
                    </div>}
                </div>
            </div>

            <div className="topbar-actions">
                <span className={`inline-flex min-h-8 items-center gap-1.5 rounded-full px-2.5 text-xs font-semibold ${!isOnline ? "bg-amber-50 text-amber-800" : offlineQueueCount > 0 ? "bg-blue-50 text-blue-800" : "bg-emerald-50 text-emerald-800"}`} role="status" aria-live="polite">
                    <span className={`size-2 rounded-full ${!isOnline ? "bg-amber-500" : offlineQueueCount > 0 ? "bg-blue-500" : "bg-emerald-500"}`} aria-hidden="true" />
                    {!isOnline ? "Offline" : offlineQueueCount > 0 ? `Syncing ${syncingOfflineCount || offlineQueueCount}` : "All synced"}
                </span>
                <PWAInstallButton />

                <div className="branch-selector" aria-label={`Current branch: ${branchName}`}>
                    <span className="branch-icon">
                        <Building2 size={16} />
                    </span>

                    <span className="branch-details">
                        <strong>{branchName}</strong>
                        <small>
                            Current branch
                        </small>
                    </span>

                </div>

                <div className="topbar-dropdown" ref={notificationsRef}>
                    <button
                        ref={notificationsTriggerRef}
                        type="button"
                        className="topbar-icon-button notification-button"
                        aria-label="Notifications"
                        aria-expanded={notificationsOpen}
                        aria-haspopup="menu"
                        onClick={() => { setProfileOpen(false); setNotificationsOpen((current) => !current); }}
                    >
                        <Bell size={18} />

                        {alerts.length > 0 && <span className="notification-badge">{alerts.length}</span>}
                    </button>

                    {notificationsOpen && (
                        <div className="dropdown-panel notification-panel" role="menu" aria-label="Notifications">
                            <div className="dropdown-header">
                                <strong>
                                    Notifications
                                </strong>

                                <span>
                                    {alerts.length} open
                                </span>
                            </div>

                            {alerts.map((alert) => (
                                <button key={alert.title} type="button" role="menuitem" className="notification-item w-full text-left" onClick={() => { setNotificationsOpen(false); navigate(alert.path); }}>
                                    <strong>{alert.title}</strong>
                                    <span>{alert.detail}</span>
                                </button>
                            ))}
                            {alerts.length === 0 && <div className="notification-item"><strong>All caught up</strong><span>No operational alerts require attention.</span></div>}
                            <button type="button" role="menuitem" className="view-all-button" onClick={() => { setNotificationsOpen(false); navigate("/"); }}>Open dashboard</button>
                        </div>
                    )}
                </div>

                <div className="topbar-dropdown" ref={profileRef}>
                    <button
                        ref={profileTriggerRef}
                        type="button"
                        className="profile-button"
                        onClick={() => { setNotificationsOpen(false); setProfileOpen((current) => !current); }}
                        aria-label="Open profile menu"
                        aria-expanded={profileOpen}
                        aria-haspopup="menu"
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
                        <div className="dropdown-panel profile-panel" role="menu" aria-label="Profile options">
                            <button type="button" role="menuitem" onClick={() => { setProfileOpen(false); navigate("/settings"); }}>
                                <Settings size={15} />
                                Settings
                            </button>

                            <button
                                type="button"
                                role="menuitem"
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
