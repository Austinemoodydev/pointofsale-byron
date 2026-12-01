import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { businessBranchApi, productApi, promotionApi, type BusinessBranch, type Product, type Promotion, type PromotionInput } from "../lib/api";
import ModulePage from "../components/ModulePage";

const inputClass = "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm";
const blankForm = (): PromotionInput => ({ name: "", branch: null, product: 0, discount_type: "percentage", discount_value: "10", starts_at: null, ends_at: null, is_active: true });
function toLocalInput(value: string | null) {
  if (!value) return "";
  const date = new Date(value); date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

export default function Promotions() {
  const { user } = useAuth();
  const canManage = user?.role === "owner" || user?.role === "admin" || Boolean(user?.permissions?.["offers.manage"]);
  const [promotions, setPromotions] = useState<Promotion[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [branches, setBranches] = useState<BusinessBranch[]>([]);
  const [form, setForm] = useState<PromotionInput>(blankForm());
  const [editingId, setEditingId] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function reload() {
    const [offers, productRows, branchRows] = await Promise.all([promotionApi.list(), productApi.list({ status: "active", page_size: 100 }), businessBranchApi.list()]);
    setPromotions(offers); setProducts(productRows.results); setBranches(branchRows);
  }
  useEffect(() => { void reload().catch(() => setError("Unable to load offers. Refresh and try again.")); }, []);

  function edit(offer: Promotion) {
    setEditingId(offer.id);
    setForm({ name: offer.name, branch: offer.branch, product: offer.product, discount_type: offer.discount_type, discount_value: offer.discount_value, starts_at: offer.starts_at, ends_at: offer.ends_at, is_active: offer.is_active });
    setMessage(""); setError("");
  }
  function reset() { setEditingId(null); setForm(blankForm()); setError(""); }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(""); setMessage("");
    const payload: PromotionInput = { ...form, product: Number(form.product), branch: form.branch ? Number(form.branch) : null, discount_value: String(form.discount_value), starts_at: form.starts_at ? new Date(form.starts_at).toISOString() : null, ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : null };
    try {
      if (editingId) await promotionApi.update(editingId, payload); else await promotionApi.create(payload);
      await reload(); setMessage(editingId ? "Promotion updated." : "Promotion saved. Matching products will receive it automatically at checkout."); reset();
    } catch (failure) { setError((failure as { response?: { data?: { detail?: string; non_field_errors?: string[] } } }).response?.data?.detail?.toString() ?? "Unable to save this promotion. Check the values and try again."); }
    finally { setSaving(false); }
  }
  async function toggle(offer: Promotion) {
    try { await promotionApi.update(offer.id, { is_active: !offer.is_active }); await reload(); }
    catch { setError("Unable to update this promotion."); }
  }
  async function remove(offer: Promotion) {
    if (!window.confirm(`Delete promotion “${offer.name}”?`)) return;
    try { await promotionApi.remove(offer.id); await reload(); setMessage("Promotion deleted."); }
    catch { setError("Unable to delete this promotion."); }
  }

  return <ModulePage title="Promotions" description="Set product offers in advance. Active offers are applied automatically when a cashier adds the product to a sale.">
    {message && <div role="status" className="mb-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{message}</div>}{error && <div role="alert" className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}
    {!canManage && <div className="mb-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">You can see currently active promotions. Ask an administrator to grant you “Create and manage promotions” if you need to create or edit offers.</div>}
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(340px,0.85fr)]">
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="mb-4 flex items-center justify-between"><div><h2 className="font-semibold text-slate-900">Offers</h2><p className="text-sm text-slate-500">One product per offer. The best active offer is selected automatically.</p></div><span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold">{promotions.length}</span></div>
        {promotions.length === 0 ? <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">No promotions yet. Create an offer to start.</p> : <div className="space-y-3">{promotions.map((offer) => <article key={offer.id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="font-semibold text-slate-900">{offer.name}</h3><p className="mt-1 text-sm text-slate-600">{offer.product_name} · {offer.discount_type === "percentage" ? `${offer.discount_value}% off` : `KES ${offer.discount_value} off per item`}</p><p className="mt-1 text-xs text-slate-500">{offer.branch_name || "All branches"}{offer.ends_at ? ` · Ends ${new Date(offer.ends_at).toLocaleString()}` : " · No end date"}</p></div><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${offer.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>{offer.is_active ? "Active" : "Paused"}</span></div>{canManage && <div className="mt-3 flex gap-2"><button type="button" onClick={() => edit(offer)} className="rounded-lg border px-3 py-2 text-sm font-medium">Edit</button><button type="button" onClick={() => void toggle(offer)} className="rounded-lg border px-3 py-2 text-sm font-medium">{offer.is_active ? "Pause" : "Activate"}</button><button type="button" onClick={() => void remove(offer)} className="rounded-lg border border-red-200 px-3 py-2 text-sm font-medium text-red-700">Delete</button></div>}</article>)}</div>}
      </section>
      {canManage && <form onSubmit={(event) => void submit(event)} className="h-fit space-y-4 rounded-xl border border-slate-200 bg-white p-5">
        <div><h2 className="font-semibold">{editingId ? "Edit promotion" : "Create promotion"}</h2><p className="text-sm text-slate-500">Choose the product, discount, branch and schedule.</p></div>
        <label className="block text-sm font-medium">Offer name<input required maxLength={120} className={inputClass} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="Weekend coffee deal" /></label>
        <label className="block text-sm font-medium">Product<select required className={inputClass} value={form.product || ""} onChange={(event) => setForm({ ...form, product: Number(event.target.value) })}><option value="" disabled>Select a product</option>{products.map((product) => <option key={product.id} value={product.id}>{product.name} · KES {product.selling_price}</option>)}</select></label>
        <div className="grid grid-cols-[1fr_130px] gap-3"><label className="block text-sm font-medium">Discount type<select className={inputClass} value={form.discount_type} onChange={(event) => setForm({ ...form, discount_type: event.target.value as PromotionInput["discount_type"] })}><option value="percentage">Percentage</option><option value="fixed">KES per item</option></select></label><label className="block text-sm font-medium">Value<input required type="number" min="0.01" max={form.discount_type === "percentage" ? 100 : undefined} step="0.01" className={inputClass} value={form.discount_value} onChange={(event) => setForm({ ...form, discount_value: event.target.value })} /></label></div>
        <label className="block text-sm font-medium">Branch<select className={inputClass} value={form.branch ?? ""} onChange={(event) => setForm({ ...form, branch: event.target.value ? Number(event.target.value) : null })}><option value="">All branches</option>{branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label>
        <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm font-medium">Starts<input type="datetime-local" className={inputClass} value={toLocalInput(form.starts_at)} onChange={(event) => setForm({ ...form, starts_at: event.target.value || null })} /></label><label className="block text-sm font-medium">Ends<input type="datetime-local" className={inputClass} value={toLocalInput(form.ends_at)} onChange={(event) => setForm({ ...form, ends_at: event.target.value || null })} /></label></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(event) => setForm({ ...form, is_active: event.target.checked })} /> Promotion is active</label>
        <div className="flex gap-2"><button disabled={saving || products.length === 0} className="rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{saving ? "Saving…" : editingId ? "Save changes" : "Create promotion"}</button>{editingId && <button type="button" onClick={reset} className="rounded-lg border px-4 py-2.5 text-sm font-medium">Cancel</button>}</div>
        {products.length === 0 && <p className="text-xs text-amber-700">Add an active product before creating an offer.</p>}
      </form>}
    </div>
  </ModulePage>;
}
