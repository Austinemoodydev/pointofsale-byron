import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";

import ModulePage from "../components/ModulePage";
import { authApi, businessBranchApi, type BusinessBranch, type Salesperson, type StaffAudit, type StaffPermission, type StaffSession } from "../lib/api";

const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm";
const roles = ["admin", "manager", "accountant", "cashier", "stock_keeper", "salesperson"];

export default function StaffAdministration() {
  const [staff, setStaff] = useState<Salesperson[]>([]);
  const [branches, setBranches] = useState<BusinessBranch[]>([]);
  const [catalogue, setCatalogue] = useState<StaffPermission[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [sessions, setSessions] = useState<StaffSession[]>([]);
  const [audit, setAudit] = useState<StaffAudit[]>([]);
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const selected = useMemo(() => staff.find((member) => member.id === selectedId) ?? null, [staff, selectedId]);

  useEffect(() => { Promise.all([authApi.staff(), businessBranchApi.list(), authApi.staffPermissions()])
    .then(([people, branchList, permissions]) => { setStaff(people); setBranches(branchList); setCatalogue(permissions); setSelectedId(people[0]?.id ?? null); })
    .catch(() => setError("Unable to load staff administration.")); }, []);
  useEffect(() => { if (!selectedId) return; Promise.all([authApi.staffSessions(selectedId), authApi.staffAudit(selectedId)])
    .then(([activeSessions, history]) => { setSessions(activeSessions); setAudit(history); }).catch(() => setError("Unable to load security history.")); }, [selectedId]);

  function change<K extends keyof Salesperson>(key: K, value: Salesperson[K]) {
    if (!selected) return; setStaff((items) => items.map((item) => item.id === selected.id ? { ...item, [key]: value } : item));
  }
  async function save() {
    if (!selected) return; setError(""); setMessage("");
    try { const saved = await authApi.updateStaff(selected.id, { first_name: selected.first_name, last_name: selected.last_name, role: selected.role, branch: selected.branch, is_active: selected.is_active, can_apply_discount: selected.can_apply_discount, max_discount_percentage: selected.max_discount_percentage, commission_rate: selected.commission_rate, permissions: selected.permissions }); setStaff((items) => items.map((item) => item.id === saved.id ? saved : item)); setMessage("Staff profile and access settings saved."); }
    catch (e) { setError((e as {response?: {data?: {detail?: string}}}).response?.data?.detail ?? "Unable to save staff member."); }
  }
  async function resetPassword() { if (!selected || password.length < 8) { setError("Enter a password with at least 8 characters."); return; } try { const result = await authApi.resetStaffPassword(selected.id, password); setPassword(""); setMessage(result.detail); setSessions(await authApi.staffSessions(selected.id)); setAudit(await authApi.staffAudit(selected.id)); } catch { setError("Unable to reset password."); } }
  async function revokeSessions() { if (!selected) return; const result = await authApi.revokeStaffSessions(selected.id); setMessage(result.detail); setSessions(await authApi.staffSessions(selected.id)); setAudit(await authApi.staffAudit(selected.id)); }

  return <ModulePage title="Staff" description="Manage staff profiles, branch assignments, access, passwords, devices and audit history." actions={
    <Link to="/hr" className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50">Payroll &amp; HR</Link>
  }>
    {error && <div className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}{message && <div className="mb-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{message}</div>}
    <div className="grid gap-6 lg:grid-cols-[300px_1fr]">
      <aside><input className={input} placeholder="Search staff" onChange={(e) => { const q=e.target.value.toLowerCase(); const found=staff.find((s)=>`${s.first_name} ${s.last_name} ${s.phone}`.toLowerCase().includes(q)); if(found) setSelectedId(found.id); }} />
        <div className="mt-3 space-y-2">{staff.map((member) => <button key={member.id} onClick={() => setSelectedId(member.id)} className={`w-full rounded-xl border p-3 text-left ${selectedId===member.id?"border-emerald-600 bg-emerald-50":"border-slate-200"}`}><span className="block font-semibold">{member.first_name} {member.last_name}</span><span className="text-xs text-slate-500">{member.role.replaceAll("_", " ")} · {member.branch_name}</span><span className={`mt-1 block text-xs ${member.is_active?"text-emerald-700":"text-red-600"}`}>{member.is_active?"Active":"Deactivated"}</span></button>)}</div></aside>
      {selected ? <main className="space-y-6">
        <section className="rounded-xl border border-slate-200 p-5"><h2 className="font-semibold">Profile &amp; assignment</h2><div className="mt-4 grid gap-4 md:grid-cols-2">
          <label>First name<input className={input} value={selected.first_name} onChange={(e)=>change("first_name",e.target.value)} /></label><label>Last name<input className={input} value={selected.last_name} onChange={(e)=>change("last_name",e.target.value)} /></label>
          <label>Role<select className={input} value={selected.role} onChange={(e)=>change("role",e.target.value)}>{roles.map((role)=><option key={role}>{role}</option>)}</select></label><label>Branch<select className={input} value={selected.branch} onChange={(e)=>change("branch",Number(e.target.value))}>{branches.map((b)=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
          <label>Commission %<input className={input} type="number" min="0" max="100" value={selected.commission_rate} onChange={(e)=>change("commission_rate",e.target.value)} /></label><label>Maximum discount %<input className={input} type="number" min="0" max="100" value={selected.max_discount_percentage} onChange={(e)=>change("max_discount_percentage",e.target.value)} /></label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={selected.is_active} onChange={(e)=>change("is_active",e.target.checked)} /> Account active</label><label className="flex items-center gap-2"><input type="checkbox" checked={selected.can_apply_discount} onChange={(e)=>change("can_apply_discount",e.target.checked)} /> Can apply discounts</label>
        </div></section>
        <section className="rounded-xl border border-slate-200 p-5"><h2 className="font-semibold">Permission overrides</h2><p className="text-sm text-slate-500">Set explicit exceptions to the staff member&apos;s role permissions.</p><div className="mt-4 grid gap-2 md:grid-cols-2">{catalogue.map((p)=><label key={p.key} className="flex items-center gap-2 rounded-lg bg-slate-50 p-3"><input type="checkbox" checked={selected.permissions[p.key] ?? false} onChange={(e)=>change("permissions",{...selected.permissions,[p.key]:e.target.checked})}/><span><b className="block text-sm">{p.label}</b><small>{p.group}</small></span></label>)}</div><button onClick={()=>void save()} className="mt-5 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white">Save staff settings</button></section>
        <section className="rounded-xl border border-slate-200 p-5"><h2 className="font-semibold">Password &amp; devices</h2><div className="mt-3 flex gap-2"><input className={input} type="password" placeholder="New password" value={password} onChange={(e)=>setPassword(e.target.value)}/><button onClick={()=>void resetPassword()} className="mt-1 whitespace-nowrap rounded-lg bg-brand-600 px-4 text-sm text-white">Reset password</button><button onClick={()=>void revokeSessions()} className="mt-1 whitespace-nowrap rounded-lg border border-red-300 px-4 text-sm text-red-700">Revoke all</button></div><div className="mt-4 space-y-2">{sessions.length===0?<p className="text-sm text-slate-500">No recorded devices.</p>:sessions.map((s)=><div key={s.id} className="rounded-lg bg-slate-50 p-3 text-sm"><b>{s.ip_address ?? "Unknown IP"}</b> · {s.revoked_at?"Revoked":"Active"}<p className="truncate text-xs text-slate-500">{s.user_agent || "Unknown device"} · Last seen {new Date(s.last_seen_at).toLocaleString()}</p></div>)}</div></section>
        <section className="rounded-xl border border-slate-200 p-5"><h2 className="font-semibold">Audit history</h2><div className="mt-3 space-y-2">{audit.map((entry)=><div key={entry.id} className="border-b border-slate-100 py-2 text-sm"><b>{entry.action.replaceAll("_"," ")}</b><p className="text-xs text-slate-500">{entry.actor} · {new Date(entry.created_at).toLocaleString()} · {entry.ip_address ?? "No IP"}</p></div>)}</div></section>
      </main>:<p className="text-sm text-slate-500">No staff accounts found.</p>}
    </div>
  </ModulePage>;
}
