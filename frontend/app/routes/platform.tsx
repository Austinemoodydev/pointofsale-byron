import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { Activity, ArrowRight, ArrowUpRight, Building2, CalendarClock, Check, CircleAlert, LayoutDashboard, LogOut, Plus, RefreshCw, Search, ShieldCheck, Users, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useConfirm } from "../components/ui/ConfirmDialog";
import { Modal } from "../components/ui/Modal";
import { StatusBadge } from "../components/ui/StatusBadge";
import { platformApi, type PlatformAudit, type PlatformDashboard, type PlatformTenant, type PlatformUser } from "../lib/api";

type Tab = "overview" | "businesses" | "users" | "activity";
type TenantStatus = PlatformTenant["status"] | "all";
type UserStatus = "all" | "active" | "disabled";
const shell = "mx-auto w-full max-w-[1500px] px-4 pb-12 pt-6 sm:px-6 lg:px-8";
const fieldClass = "min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-blue-500 focus:ring-4 focus:ring-blue-500/10";
const primaryButton = "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-700 px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-800 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-500/20 disabled:cursor-not-allowed disabled:opacity-50";
const secondaryButton = "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-500/20 disabled:opacity-50";
const tabItems: { id: Tab; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "businesses", label: "Businesses", icon: Building2 },
  { id: "users", label: "Users", icon: Users },
  { id: "activity", label: "Activity log", icon: Activity },
];
const statusOptions: TenantStatus[] = ["all", "active", "trial", "past_due", "suspended"];
const roleOptions = ["all", "owner", "admin", "manager", "accountant", "cashier", "stock_keeper", "salesperson"];
const errorMessage = (error: unknown) => {
  const value = error as { response?: { data?: { detail?: string | string[] } }; message?: string };
  const detail = value?.response?.data?.detail;
  return Array.isArray(detail) ? detail.join(" ") : detail || value?.message || "The platform request failed. Try again.";
};
const dateLabel = (value: string | null | undefined) => value ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(value)) : "—";
const dateTimeLabel = (value: string | null | undefined) => value ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "Never signed in";

export default function PlatformControlPlane() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const confirm = useConfirm();
  const [tab, setTab] = useState<Tab>("overview");
  const [dashboard, setDashboard] = useState<PlatformDashboard | null>(null);
  const [tenants, setTenants] = useState<PlatformTenant[]>([]);
  const [users, setUsers] = useState<PlatformUser[]>([]);
  const [logs, setLogs] = useState<PlatformAudit[]>([]);
  const [tenantSearch, setTenantSearch] = useState("");
  const [userSearch, setUserSearch] = useState("");
  const [tenantStatus, setTenantStatus] = useState<TenantStatus>("all");
  const [userStatus, setUserStatus] = useState<UserStatus>("all");
  const [userRole, setUserRole] = useState("all");
  const [userBusiness, setUserBusiness] = useState("all");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [tenantSearchBusy, setTenantSearchBusy] = useState(false);
  const [userSearchBusy, setUserSearchBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedTenant, setSelectedTenant] = useState<(PlatformTenant & { users_detail: PlatformUser[] }) | null>(null);
  const [selectedUser, setSelectedUser] = useState<PlatformUser | null>(null);
  const [savingTenant, setSavingTenant] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newTenant, setNewTenant] = useState({ business_name: "", owner_first_name: "", owner_last_name: "", phone: "", email: "", town: "", plan_name: "Starter", temporary_password: "" });

  const refresh = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true); else setLoading(true);
    setError("");
    try {
      const [summary, businessRows, userRows, auditRows] = await Promise.all([
        platformApi.dashboard(), platformApi.tenants(tenantSearch),
        platformApi.users(userSearch, userBusiness === "all" ? undefined : Number(userBusiness)),
        platformApi.audit(),
      ]);
      setDashboard(summary); setTenants(businessRows); setUsers(userRows); setLogs(auditRows);
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setLoading(false); setRefreshing(false); }
  }, [tenantSearch, userSearch, userBusiness]);

  useEffect(() => { void refresh(); }, []);

  async function searchBusinesses(event?: FormEvent) {
    event?.preventDefault(); setTenantSearchBusy(true); setError("");
    try { setTenants(await platformApi.tenants(tenantSearch.trim())); }
    catch (failure) { setError(errorMessage(failure)); }
    finally { setTenantSearchBusy(false); }
  }
  async function searchUsers(event?: FormEvent) {
    event?.preventDefault(); setUserSearchBusy(true); setError("");
    try { setUsers(await platformApi.users(userSearch.trim(), userBusiness === "all" ? undefined : Number(userBusiness))); }
    catch (failure) { setError(errorMessage(failure)); }
    finally { setUserSearchBusy(false); }
  }

  const visibleTenants = useMemo(() => tenants.filter((tenant) => tenantStatus === "all" || tenant.status === tenantStatus), [tenants, tenantStatus]);
  const visibleUsers = useMemo(() => users.filter((account) => (userStatus === "all" || (userStatus === "active" ? account.is_active : !account.is_active)) && (userRole === "all" || account.role === userRole)), [users, userStatus, userRole]);
  const attentionTenants = useMemo(() => tenants.filter((tenant) => tenant.status === "past_due" || tenant.status === "suspended"), [tenants]);

  async function tenantAction(tenant: PlatformTenant, action: "activate" | "suspend" | "mark_past_due") {
    let reason = "";
    if (action !== "activate") {
      const confirmed = await confirm({
        title: `${action === "suspend" ? "Suspend" : "Mark past due"} ${tenant.name}?`,
        message: action === "suspend" ? "This business and its users will lose access until it is reactivated." : "Record this business as past due for follow-up.",
        confirmLabel: action === "suspend" ? "Suspend business" : "Mark past due",
        variant: action === "suspend" ? "danger" : "default",
        input: { label: "Reason for this change", placeholder: "This will be added to the activity log", required: true },
        onConfirmInput: (value) => { reason = value; },
      });
      if (!confirmed || !reason.trim()) return;
    }
    try {
      setError(""); const updated = await platformApi.tenantAction(tenant.id, action, reason.trim());
      setSelectedTenant((current) => current?.id === tenant.id ? { ...current, ...updated, users_detail: current.users_detail } : current);
      setNotice(`${tenant.name} was updated.`); await refresh(true);
    }
    catch (failure) { setError(errorMessage(failure)); }
  }

  async function userAction(account: PlatformUser, action: "activate" | "deactivate" | "revoke_sessions") {
    let reason = "";
    if (action !== "activate") {
      const deactivate = action === "deactivate";
      const confirmed = await confirm({
        title: deactivate ? `Deactivate ${account.name}?` : `Sign ${account.name} out everywhere?`,
        message: deactivate ? "This person will lose access to their business account." : "All active sessions for this account will be revoked.",
        confirmLabel: deactivate ? "Deactivate user" : "Revoke sessions",
        variant: deactivate ? "danger" : "default",
        input: { label: "Reason for this change", placeholder: "This will be added to the activity log", required: true },
        onConfirmInput: (value) => { reason = value; },
      });
      if (!confirmed || !reason.trim()) return;
    }
    try {
      setError(""); await platformApi.userAction(account.id, action, reason.trim());
      setNotice(action === "revoke_sessions" ? `Active sessions for ${account.name} were revoked.` : `${account.name} was ${action === "activate" ? "activated" : "deactivated"}.`);
      setSelectedUser((current) => current?.id === account.id ? { ...current, is_active: action === "activate" ? true : action === "deactivate" ? false : current.is_active } : current);
      await refresh(true);
    } catch (failure) { setError(errorMessage(failure)); }
  }

  async function openTenant(id: number) {
    try { setError(""); setSelectedTenant(await platformApi.tenant(id)); }
    catch (failure) { setError(errorMessage(failure)); }
  }
  async function saveTenant() {
    if (!selectedTenant) return;
    try {
      setSavingTenant(true); setError("");
      const saved = await platformApi.updateTenant(selectedTenant.id, {
        plan_name: selectedTenant.plan_name, trial_ends_at: selectedTenant.trial_ends_at,
        subscription_ends_at: selectedTenant.subscription_ends_at, internal_note: selectedTenant.internal_note,
      });
      setSelectedTenant({ ...selectedTenant, ...saved }); setNotice(`${selectedTenant.name} details saved.`); await refresh(true);
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setSavingTenant(false); }
  }
  async function createBusiness(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setCreating(true); setError("");
    try {
      const created = await platformApi.createTenant(newTenant);
      setNotice(`${created.name} was created. Owner login: ${created.owner.phone || created.owner.username}. Share the temporary password securely.`);
      setNewTenant({ business_name: "", owner_first_name: "", owner_last_name: "", phone: "", email: "", town: "", plan_name: "Starter", temporary_password: "" });
      setCreateOpen(false); setTab("businesses"); await refresh(true);
    } catch (failure) { setError(errorMessage(failure)); }
    finally { setCreating(false); }
  }

  return <main className="min-h-screen bg-[#f5f7fb] text-slate-900">
    <header className="sticky top-0 z-30 border-b border-slate-200/90 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1500px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3"><div className="grid size-10 shrink-0 place-items-center rounded-xl bg-blue-700 text-white shadow-sm"><ShieldCheck size={20}/></div><div className="min-w-0"><p className="truncate text-sm font-bold tracking-tight">DukaOS <span className="font-medium text-slate-500">Platform</span></p><p className="hidden text-xs text-slate-500 sm:block">Administrator workspace</p></div></div>
        <div className="flex items-center gap-2 sm:gap-3"><span className="hidden max-w-40 truncate text-sm font-medium text-slate-600 sm:block">{user?.first_name || user?.username}</span><button type="button" onClick={() => void refresh(true)} disabled={refreshing} className={`${secondaryButton} min-h-10 px-3`} aria-label="Refresh dashboard"><RefreshCw size={16} className={refreshing ? "animate-spin" : ""}/><span className="hidden sm:inline">Refresh</span></button><button type="button" onClick={() => { logout(); navigate("/login", { replace: true }); }} className={`${secondaryButton} min-h-10 px-3`}><LogOut size={16}/><span className="hidden sm:inline">Sign out</span></button></div>
      </div>
    </header>

    <div className={shell}>
      <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
        <div><p className="text-xs font-bold uppercase tracking-[.18em] text-blue-700">Platform operations</p><h1 className="mt-1 text-2xl font-bold tracking-tight sm:text-3xl">Manage DukaOS accounts</h1><p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Set up businesses, review access, and keep a clear record of platform changes.</p></div>
        <button type="button" onClick={() => setCreateOpen(true)} className={primaryButton}><Plus size={17}/>Create business</button>
      </div>

      {(error || notice) && <div className={`mt-5 flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${error ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`} role={error ? "alert" : "status"}><span className="mt-0.5">{error ? <CircleAlert size={17}/> : <Check size={17}/>}</span><p className="flex-1">{error || notice}</p><button type="button" onClick={() => { setError(""); setNotice(""); }} aria-label="Dismiss message"><X size={16}/></button></div>}

      <nav className="mt-6 flex gap-1 overflow-x-auto rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm" aria-label="Platform sections" role="tablist">
        {tabItems.map(({ id, label, icon: Icon }) => <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)} className={`inline-flex min-h-11 shrink-0 items-center gap-2 rounded-xl px-3.5 text-sm font-semibold transition sm:px-4 ${tab === id ? "bg-blue-700 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"}`}><Icon size={16}/>{label}{id === "businesses" && tenants.length > 0 && <span className={`ml-0.5 rounded-full px-2 py-0.5 text-xs ${tab === id ? "bg-white/15 text-white" : "bg-slate-100 text-slate-600"}`}>{tenants.length}</span>}</button>)}
      </nav>

      {loading ? <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4"><div className="h-32 animate-pulse rounded-2xl bg-white"/><div className="h-32 animate-pulse rounded-2xl bg-white"/><div className="h-32 animate-pulse rounded-2xl bg-white"/><div className="h-32 animate-pulse rounded-2xl bg-white"/></div> : <div className="mt-6">
        {tab === "overview" && dashboard && <Overview dashboard={dashboard} tenants={attentionTenants} logs={logs} onOpenBusinesses={() => setTab("businesses")} onOpenUsers={() => setTab("users")} onOpenTenant={(id) => void openTenant(id)} onOpenActivity={() => setTab("activity")}/>}
        {tab === "businesses" && <section className="space-y-4" aria-labelledby="businesses-heading">
          <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:flex-row lg:items-center lg:justify-between"><div><h2 id="businesses-heading" className="font-semibold">Business accounts</h2><p className="mt-1 text-sm text-slate-500">Review subscription status and manage each business workspace.</p></div><div className="flex flex-col gap-2 sm:flex-row"><form onSubmit={(event) => void searchBusinesses(event)} className="relative flex min-w-0 gap-2 sm:w-[min(24rem,50vw)]"><Search className="absolute left-3 top-3 size-4 text-slate-400"/><input value={tenantSearch} onChange={(event) => setTenantSearch(event.target.value)} placeholder="Search business, email or phone" className={`${fieldClass} pl-9`}/><button className={secondaryButton} disabled={tenantSearchBusy}>{tenantSearchBusy ? "Searching…" : "Search"}</button></form><select aria-label="Filter businesses by status" value={tenantStatus} onChange={(event) => setTenantStatus(event.target.value as TenantStatus)} className={`${fieldClass} sm:w-44`}><option value="all">All statuses</option>{statusOptions.filter((status) => status !== "all").map((status) => <option key={status} value={status}>{titleCase(status)}</option>)}</select></div></div>
          {visibleTenants.length ? <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">{visibleTenants.map((tenant) => <TenantCard key={tenant.id} tenant={tenant} open={() => void openTenant(tenant.id)} action={() => void tenantAction(tenant, tenant.status === "suspended" ? "activate" : "suspend")} more={() => void tenantAction(tenant, "mark_past_due")}/>)}</div> : <EmptyPanel title="No businesses found" text="Try another search or status filter." action={tenantSearch || tenantStatus !== "all" ? <button type="button" onClick={() => { setTenantSearch(""); setTenantStatus("all"); void platformApi.tenants().then(setTenants).catch((failure) => setError(errorMessage(failure))); }} className={secondaryButton}>Clear filters</button> : undefined}/>} 
        </section>}
        {tab === "users" && <section className="space-y-4" aria-labelledby="users-heading">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"><div className="mb-4"><h2 id="users-heading" className="font-semibold">User accounts</h2><p className="mt-1 text-sm text-slate-500">Find an account across businesses, review its access, or revoke active sessions.</p></div><div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-[minmax(250px,1fr)_220px_190px_170px_auto]"><form onSubmit={(event) => void searchUsers(event)} className="relative flex min-w-0 gap-2 sm:col-span-2 xl:col-span-1"><Search className="absolute left-3 top-3 size-4 text-slate-400"/><input value={userSearch} onChange={(event) => setUserSearch(event.target.value)} placeholder="Search name, username or phone" className={`${fieldClass} pl-9`}/><button className={secondaryButton} disabled={userSearchBusy}>{userSearchBusy ? "Searching…" : "Search"}</button></form><select aria-label="Filter users by business" value={userBusiness} onChange={(event) => { const businessId = event.target.value; setUserBusiness(businessId); setUserSearchBusy(true); void platformApi.users(userSearch.trim(), businessId === "all" ? undefined : Number(businessId)).then(setUsers).catch((failure) => setError(errorMessage(failure))).finally(() => setUserSearchBusy(false)); }} className={fieldClass}><option value="all">All businesses</option>{tenants.map((tenant) => <option key={tenant.id} value={tenant.id}>{tenant.name}</option>)}</select><select aria-label="Filter users by role" value={userRole} onChange={(event) => setUserRole(event.target.value)} className={fieldClass}>{roleOptions.map((role) => <option key={role} value={role}>{role === "all" ? "All roles" : titleCase(role)}</option>)}</select><select aria-label="Filter users by status" value={userStatus} onChange={(event) => setUserStatus(event.target.value as UserStatus)} className={fieldClass}><option value="all">Any status</option><option value="active">Active</option><option value="disabled">Disabled</option></select><button type="button" onClick={() => { setUserSearch(""); setUserRole("all"); setUserStatus("all"); setUserBusiness("all"); void platformApi.users().then(setUsers).catch((failure) => setError(errorMessage(failure))); }} className={`${secondaryButton} px-3`} aria-label="Clear user filters">Clear</button></div></div>
          {visibleUsers.length ? <><p className="px-1 text-xs text-slate-500">Showing {visibleUsers.length} matching {visibleUsers.length === 1 ? "user" : "users"} in the loaded results. Select an account to view details and actions.</p><div className="hidden overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm md:block"><div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr>{["Account", "Business", "Role and branch", "Status", "Last sign in", ""].map((heading) => <th key={heading} className="px-5 py-3.5 font-semibold">{heading}</th>)}</tr></thead><tbody>{visibleUsers.map((account) => <tr key={account.id} className="border-t border-slate-100 transition hover:bg-blue-50/40"><td className="px-5 py-4"><button type="button" onClick={() => setSelectedUser(account)} className="text-left"><span className="block font-semibold text-slate-900">{account.name}</span><span className="mt-0.5 block text-xs text-slate-500">{account.phone || account.username}</span></button></td><td className="px-5 py-4 font-medium text-slate-700">{account.business_name}</td><td className="px-5 py-4"><span className="block font-medium text-slate-700">{titleCase(account.role)}</span><span className="mt-0.5 block text-xs text-slate-500">{account.branch_name || "All branches"}</span></td><td className="px-5 py-4"><StateBadge value={account.is_active ? "active" : "disabled"}/></td><td className="whitespace-nowrap px-5 py-4 text-slate-600">{dateTimeLabel(account.last_login)}</td><td className="px-5 py-4 text-right"><button type="button" onClick={() => setSelectedUser(account)} aria-label={`Open ${account.name}`} className="inline-flex size-10 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900"><ArrowRight size={17}/></button></td></tr>)}</tbody></table></div></div><div className="space-y-3 md:hidden">{visibleUsers.map((account) => <button type="button" key={account.id} onClick={() => setSelectedUser(account)} className="w-full rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-blue-300"><div className="flex items-start justify-between gap-3"><div className="min-w-0"><span className="block truncate font-semibold">{account.name}</span><span className="mt-0.5 block truncate text-sm text-slate-500">{account.business_name}</span></div><StateBadge value={account.is_active ? "active" : "disabled"}/></div><div className="mt-3 flex items-center justify-between text-xs text-slate-500"><span>{titleCase(account.role)} · {account.branch_name || "All branches"}</span><span>{dateLabel(account.last_login)}</span></div></button>)}</div></> : <EmptyPanel title="No users match these filters" text="Change the search or filters and try again." action={<button type="button" onClick={() => { setUserSearch(""); setUserRole("all"); setUserStatus("all"); setUserBusiness("all"); void platformApi.users().then(setUsers).catch((failure) => setError(errorMessage(failure))); }} className={secondaryButton}>Clear filters</button>}/>}
        </section>}
        {tab === "activity" && <section className="space-y-4"><div><h2 className="text-lg font-semibold">Platform activity</h2><p className="mt-1 text-sm text-slate-500">Privileged account and subscription changes, with the reason and actor recorded.</p></div><AuditList rows={logs}/></section>}
      </div>}
    </div>

    <Modal open={Boolean(selectedTenant)} onClose={() => setSelectedTenant(null)} title={selectedTenant?.name || "Business details"} description="Subscription, access, and owner information for this business." className="max-w-4xl p-0">
      {selectedTenant && <div className="max-h-[82vh] overflow-y-auto">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-7"><div className="flex items-center gap-2"><StateBadge value={selectedTenant.status}/><span className="text-sm text-slate-500">{selectedTenant.trading_name || selectedTenant.phone || "Business account"}</span></div><button type="button" onClick={() => void tenantAction(selectedTenant, selectedTenant.status === "suspended" ? "activate" : "suspend")} className={selectedTenant.status === "suspended" ? secondaryButton : "inline-flex min-h-11 items-center justify-center rounded-xl border border-red-200 bg-white px-4 text-sm font-semibold text-red-700 hover:bg-red-50"}>{selectedTenant.status === "suspended" ? "Reactivate business" : "Suspend business"}</button></div>
        <div className="space-y-6 p-5 sm:p-7"><div className="grid gap-3 sm:grid-cols-3"><InfoCard label="Users" value={`${selectedTenant.active_users} active of ${selectedTenant.users}`}/><InfoCard label="Branches" value={String(selectedTenant.branches)}/><InfoCard label="Created" value={dateLabel(selectedTenant.created_at)}/></div>
          <section><h3 className="text-sm font-semibold">Subscription</h3><div className="mt-3 grid gap-4 sm:grid-cols-3"><label className="text-sm font-medium text-slate-700">Plan<input value={selectedTenant.plan_name} onChange={(event) => setSelectedTenant({ ...selectedTenant, plan_name: event.target.value })} className={`${fieldClass} mt-1`}/></label><label className="text-sm font-medium text-slate-700">Trial ends<input type="datetime-local" value={toLocalInput(selectedTenant.trial_ends_at)} onChange={(event) => setSelectedTenant({ ...selectedTenant, trial_ends_at: event.target.value ? new Date(event.target.value).toISOString() : null })} className={`${fieldClass} mt-1`}/></label><label className="text-sm font-medium text-slate-700">Subscription ends<input type="datetime-local" value={toLocalInput(selectedTenant.subscription_ends_at)} onChange={(event) => setSelectedTenant({ ...selectedTenant, subscription_ends_at: event.target.value ? new Date(event.target.value).toISOString() : null })} className={`${fieldClass} mt-1`}/></label></div></section>
          {selectedTenant.suspension_reason && <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><b>Account note</b><p className="mt-1">{selectedTenant.suspension_reason}</p></div>}
          <label className="block text-sm font-medium text-slate-700">Internal support note<textarea rows={3} maxLength={2000} value={selectedTenant.internal_note || ""} onChange={(event) => setSelectedTenant({ ...selectedTenant, internal_note: event.target.value })} placeholder="Visible to platform administrators" className="mt-1 w-full rounded-xl border border-slate-200 px-3.5 py-3 text-sm outline-none focus:border-blue-500 focus:ring-4 focus:ring-blue-500/10"/></label>
          <section><div className="mb-3 flex items-center justify-between"><div><h3 className="text-sm font-semibold">Business users</h3><p className="mt-0.5 text-xs text-slate-500">Account access inside this business.</p></div><button type="button" onClick={() => { setUserBusiness(String(selectedTenant.id)); setUserSearch(""); setTab("users"); setSelectedTenant(null); void platformApi.users("", selectedTenant.id).then(setUsers).catch((failure) => setError(errorMessage(failure))); }} className="text-sm font-semibold text-blue-700 hover:text-blue-900">View all users</button></div><div className="divide-y divide-slate-100 rounded-xl border border-slate-200">{selectedTenant.users_detail.slice(0, 6).map((account) => <button type="button" key={account.id} onClick={() => { setSelectedTenant(null); setSelectedUser(account); }} className="flex w-full items-center justify-between gap-3 p-3.5 text-left hover:bg-slate-50"><div className="min-w-0"><p className="truncate text-sm font-semibold">{account.name}</p><p className="mt-0.5 truncate text-xs text-slate-500">{titleCase(account.role)} · {account.branch_name || "All branches"}</p></div><StateBadge value={account.is_active ? "active" : "disabled"}/></button>)}{selectedTenant.users_detail.length === 0 && <p className="p-5 text-sm text-slate-500">No users are attached to this business.</p>}</div></section>
          <div className="flex flex-col-reverse gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end"><button type="button" onClick={() => setSelectedTenant(null)} className={secondaryButton}>Close</button><button type="button" disabled={savingTenant} onClick={() => void saveTenant()} className={primaryButton}>{savingTenant ? "Saving…" : "Save business details"}</button></div>
        </div>
      </div>}
    </Modal>

    <Modal open={Boolean(selectedUser)} onClose={() => setSelectedUser(null)} title={selectedUser?.name || "User details"} description="User account, business assignment, and session controls." className="max-w-xl">
      {selectedUser && <div className="space-y-5"><div className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 p-4"><div className="min-w-0"><p className="truncate font-semibold">{selectedUser.phone || selectedUser.username}</p><p className="mt-1 text-sm text-slate-500">{selectedUser.business_name}</p></div><StateBadge value={selectedUser.is_active ? "active" : "disabled"}/></div><div className="grid gap-3 sm:grid-cols-2"><InfoCard label="Role" value={titleCase(selectedUser.role)}/><InfoCard label="Branch" value={selectedUser.branch_name || "All branches"}/><InfoCard label="Last sign in" value={dateTimeLabel(selectedUser.last_login)}/><InfoCard label="Account created" value={dateLabel(selectedUser.created_at)}/></div><div className="flex flex-col gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end"><button type="button" onClick={() => void userAction(selectedUser, "revoke_sessions")} className={secondaryButton}><LogOut size={16}/>Revoke sessions</button><button type="button" onClick={() => void userAction(selectedUser, selectedUser.is_active ? "deactivate" : "activate")} className={selectedUser.is_active ? "inline-flex min-h-11 items-center justify-center rounded-xl border border-red-200 px-4 text-sm font-semibold text-red-700 hover:bg-red-50" : primaryButton}>{selectedUser.is_active ? "Deactivate account" : "Activate account"}</button></div></div>}
    </Modal>

    <Modal open={createOpen} onClose={() => { setCreateOpen(false); setNewTenant({ business_name: "", owner_first_name: "", owner_last_name: "", phone: "", email: "", town: "", plan_name: "Starter", temporary_password: "" }); }} title="Create a business account" description="Set up the owner login and create the business workspace." className="max-w-2xl">
      <form onSubmit={(event) => void createBusiness(event)} className="space-y-4"><div className="grid gap-3 sm:grid-cols-2"><Field label="Business name" required value={newTenant.business_name} onChange={(value) => setNewTenant({ ...newTenant, business_name: value })}/><Field label="Owner first name" required value={newTenant.owner_first_name} onChange={(value) => setNewTenant({ ...newTenant, owner_first_name: value })}/><Field label="Owner last name" value={newTenant.owner_last_name} onChange={(value) => setNewTenant({ ...newTenant, owner_last_name: value })}/><Field label="Owner phone (login)" required value={newTenant.phone} onChange={(value) => setNewTenant({ ...newTenant, phone: value })}/><Field label="Owner email" type="email" value={newTenant.email} onChange={(value) => setNewTenant({ ...newTenant, email: value })}/><Field label="Town" value={newTenant.town} onChange={(value) => setNewTenant({ ...newTenant, town: value })}/><Field label="Plan" required value={newTenant.plan_name} onChange={(value) => setNewTenant({ ...newTenant, plan_name: value })}/><Field label="Temporary password" type="password" required minLength={8} value={newTenant.temporary_password} onChange={(value) => setNewTenant({ ...newTenant, temporary_password: value })}/></div><p className="rounded-xl border border-blue-100 bg-blue-50 p-3.5 text-sm leading-5 text-blue-900">New businesses start on a 14-day trial. Share the temporary password with the owner through a secure channel.</p><div className="flex flex-col-reverse gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end"><button type="button" onClick={() => setCreateOpen(false)} className={secondaryButton}>Cancel</button><button disabled={creating} className={primaryButton}>{creating ? "Creating…" : "Create business"}</button></div></form>
    </Modal>
  </main>;
}

function Overview({ dashboard, tenants, logs, onOpenBusinesses, onOpenUsers, onOpenTenant, onOpenActivity }: { dashboard: PlatformDashboard; tenants: PlatformTenant[]; logs: PlatformAudit[]; onOpenBusinesses: () => void; onOpenUsers: () => void; onOpenTenant: (id: number) => void; onOpenActivity: () => void }) {
  const metrics = [
    { label: "Businesses", value: dashboard.businesses, supporting: `${dashboard.active_businesses} currently active`, icon: Building2, tone: "blue", onClick: onOpenBusinesses },
    { label: "User accounts", value: dashboard.users, supporting: `${dashboard.active_users} currently active`, icon: Users, tone: "violet", onClick: onOpenUsers },
    { label: "Active sessions", value: dashboard.active_sessions, supporting: "Signed-in devices", icon: Activity, tone: "emerald", onClick: onOpenUsers },
  ];
  return <div className="space-y-5"><section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{metrics.map(({ label, value, supporting, icon: Icon, tone, onClick }) => <button type="button" onClick={onClick} key={label} className="group rounded-2xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-blue-200 hover:shadow-md"><div className="flex items-start justify-between"><div className={`grid size-11 place-items-center rounded-xl ${tone === "blue" ? "bg-blue-50 text-blue-700" : tone === "violet" ? "bg-violet-50 text-violet-700" : "bg-emerald-50 text-emerald-700"}`}><Icon size={20}/></div><ArrowUpRight className="text-slate-300 transition group-hover:text-blue-700" size={18}/></div><p className="mt-5 text-sm font-medium text-slate-500">{label}</p><p className="mt-1 text-3xl font-bold tracking-tight">{value.toLocaleString()}</p><p className="mt-1 text-xs text-slate-500">{supporting}</p></button>)}</section>
    <section className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]"><div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-start justify-between gap-3"><div><h2 className="font-semibold">Subscription status</h2><p className="mt-1 text-sm text-slate-500">Current distribution across business accounts.</p></div><button type="button" onClick={onOpenBusinesses} className="hidden items-center gap-1 text-sm font-semibold text-blue-700 hover:text-blue-900 sm:inline-flex">View businesses <ArrowRight size={15}/></button></div><div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">{(["active", "trial", "past_due", "suspended"] as const).map((status) => <div key={status} className="rounded-xl border border-slate-100 bg-slate-50 p-3.5"><StateBadge value={status}/><p className="mt-3 text-2xl font-bold">{dashboard.subscriptions[status] || 0}</p><p className="mt-0.5 text-xs text-slate-500">business{dashboard.subscriptions[status] === 1 ? "" : "es"}</p></div>)}</div></div>
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-start gap-3"><div className="grid size-10 shrink-0 place-items-center rounded-xl bg-amber-50 text-amber-700"><CircleAlert size={19}/></div><div><h2 className="font-semibold">Needs attention</h2><p className="mt-1 text-sm text-slate-500">Past-due and suspended businesses.</p></div></div><div className="mt-4 space-y-2">{tenants.slice(0, 4).map((tenant) => <button type="button" key={tenant.id} onClick={() => onOpenTenant(tenant.id)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-100 p-3 text-left transition hover:border-blue-200 hover:bg-blue-50/40"><div className="min-w-0"><p className="truncate text-sm font-semibold">{tenant.name}</p><p className="mt-0.5 truncate text-xs text-slate-500">{tenant.plan_name} · {tenant.active_users} active users</p></div><StateBadge value={tenant.status}/></button>)}{tenants.length === 0 && <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-800">No past-due or suspended businesses.</p>}</div></div></section>
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="mb-4 flex items-center justify-between gap-3"><div><h2 className="font-semibold">Recent activity</h2><p className="mt-1 text-sm text-slate-500">The latest changes made across the platform.</p></div><button type="button" onClick={onOpenActivity} className="inline-flex min-h-10 items-center gap-1 rounded-lg px-3 text-sm font-semibold text-blue-700 hover:bg-blue-50">Full activity log <ArrowRight size={15}/></button></div><AuditList rows={logs.slice(0, 5)} compact/></section>
  </div>;
}

function TenantCard({ tenant, open, action, more }: { tenant: PlatformTenant; open: () => void; action: () => void; more: () => void }) {
  return <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300 hover:shadow-md"><div className="flex items-start justify-between gap-3"><div className="flex min-w-0 items-center gap-3"><div className="grid size-11 shrink-0 place-items-center rounded-xl bg-blue-50 text-blue-700"><Building2 size={19}/></div><div className="min-w-0"><h3 className="truncate font-semibold">{tenant.name}</h3><p className="mt-0.5 truncate text-xs text-slate-500">{tenant.trading_name || tenant.email || tenant.phone || "No contact details"}</p></div></div><StateBadge value={tenant.status}/></div><div className="my-4 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-3"><MiniStat label="Plan" value={tenant.plan_name}/><MiniStat label="Users" value={`${tenant.active_users}/${tenant.users}`}/><MiniStat label="Branches" value={String(tenant.branches)}/></div><div className="flex items-center justify-between gap-3"><p className="text-xs text-slate-500">Created {dateLabel(tenant.created_at)}</p><div className="flex gap-2"><button type="button" onClick={more} aria-label={`Mark ${tenant.name} as past due`} title="Mark past due" className="grid size-10 place-items-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50"><CalendarClock size={17}/></button><button type="button" onClick={action} className={tenant.status === "suspended" ? "min-h-10 rounded-lg border border-emerald-200 px-3 text-xs font-semibold text-emerald-700 hover:bg-emerald-50" : "min-h-10 rounded-lg border border-red-200 px-3 text-xs font-semibold text-red-700 hover:bg-red-50"}>{tenant.status === "suspended" ? "Reactivate" : "Suspend"}</button><button type="button" onClick={open} className="inline-flex min-h-10 items-center gap-1 rounded-lg bg-slate-900 px-3 text-xs font-semibold text-white hover:bg-slate-800">Details <ArrowRight size={14}/></button></div></div></article>;
}

function AuditList({ rows, compact = false }: { rows: PlatformAudit[]; compact?: boolean }) {
  if (!rows.length) return <div className="rounded-xl bg-slate-50 px-4 py-10 text-center"><Activity className="mx-auto size-7 text-slate-300"/><p className="mt-2 text-sm font-medium text-slate-700">No activity recorded yet</p><p className="mt-1 text-xs text-slate-500">Platform actions will appear here.</p></div>;
  return <div className="divide-y divide-slate-100">{rows.map((row) => <article key={row.id} className="flex gap-3 py-3.5 first:pt-0 last:pb-0"><div className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-full bg-slate-100 text-slate-500"><Activity size={16}/></div><div className="min-w-0 flex-1"><div className="flex flex-col justify-between gap-1 sm:flex-row sm:items-start"><p className="text-sm font-semibold capitalize text-slate-800">{row.action.replaceAll("_", " ")}</p><time className="shrink-0 text-xs text-slate-500">{dateTimeLabel(row.created_at)}</time></div><p className="mt-1 truncate text-xs text-slate-600">{row.business_name || "Platform"}{row.target_user ? ` · ${row.target_user}` : ""}{!compact && row.actor ? ` · by ${row.actor}` : ""}</p>{!compact && (row.reason || row.ip_address) && <p className="mt-1 text-xs text-slate-500">{row.reason || "No reason provided"}{row.ip_address ? ` · ${row.ip_address}` : ""}</p>}</div></article>)}</div>;
}

function StateBadge({ value }: { value: string }) {
  const tone = value === "active" ? "success" : value === "trial" ? "warning" : value === "past_due" || value === "suspended" || value === "disabled" ? "danger" : "neutral";
  return <StatusBadge tone={tone}>{titleCase(value)}</StatusBadge>;
}
function titleCase(value: string) { return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }
function MiniStat({ label, value }: { label: string; value: string }) { return <div className="min-w-0"><p className="truncate text-[10px] font-semibold uppercase tracking-wide text-slate-400">{label}</p><p className="mt-1 truncate text-sm font-semibold text-slate-800">{value}</p></div>; }
function InfoCard({ label, value }: { label: string; value: string }) { return <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5"><p className="text-xs font-medium text-slate-500">{label}</p><p className="mt-1 truncate text-sm font-semibold text-slate-800">{value}</p></div>; }
function EmptyPanel({ title, text, action }: { title: string; text: string; action?: ReactNode }) { return <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-14 text-center"><div className="mx-auto grid size-12 place-items-center rounded-2xl bg-slate-100 text-slate-400"><Search size={21}/></div><h3 className="mt-4 font-semibold">{title}</h3><p className="mt-1 text-sm text-slate-500">{text}</p>{action && <div className="mt-4 flex justify-center">{action}</div>}</div>; }
function Field({ label, value, onChange, type = "text", required = false, minLength }: { label: string; value: string; onChange: (value: string) => void; type?: string; required?: boolean; minLength?: number }) { return <label className="block text-sm font-medium text-slate-700">{label}<input required={required} minLength={minLength} type={type} autoComplete={type === "password" ? "new-password" : undefined} value={value} onChange={(event) => onChange(event.target.value)} className={`${fieldClass} mt-1`}/></label>; }
function toLocalInput(value: string | null) { if (!value) return ""; const date = new Date(value); date.setMinutes(date.getMinutes() - date.getTimezoneOffset()); return date.toISOString().slice(0, 16); }
