import { Field as UIField } from "../components/ui/Field";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import ModulePage from "../components/ModulePage";
import { useAuth } from "../context/AuthContext";
import { inventoryApi, productApi, salesApi, type InventoryStockRow, type MpesaBranch, type Product, type Warehouse } from "../lib/api";

const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm";

export default function Inventory() {
    const { user } = useAuth();
    const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
    const [branches, setBranches] = useState<MpesaBranch[]>([]);
    const [products, setProducts] = useState<Product[]>([]);
    const [stock, setStock] = useState<InventoryStockRow[]>([]);
    const [filter, setFilter] = useState<number>();
    const [busy, setBusy] = useState(true);
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");
    const [warehouseForm, setWarehouseForm] = useState({ branch: 0, name: "", code: "", is_default: false });
    const [adjustment, setAdjustment] = useState({ warehouse: 0, product: 0, quantity: "", reference: "", notes: "" });
    const canAdjust = ["owner", "manager", "stock_keeper"].includes(user?.role || "");
    const canCreate = ["owner", "manager"].includes(user?.role || "");

    async function load(warehouse = filter) {
        setBusy(true); setError("");
        try {
            const [ws, bs, ps, rows] = await Promise.all([inventoryApi.warehouses(), salesApi.getMpesaBranches(), productApi.list({ status: "active", page_size: 100 }), inventoryApi.stock(warehouse)]);
            setWarehouses(ws); setBranches(bs); setProducts(ps.results); setStock(rows.products);
            if (ws.length) setAdjustment((old) => ({ ...old, warehouse: old.warehouse || ws.find((w) => w.is_default)?.id || ws[0].id }));
            if (bs.length) setWarehouseForm((old) => ({ ...old, branch: old.branch || bs[0].id }));
        } catch (e: any) { setError(e?.response?.data?.detail || "Unable to load inventory."); }
        finally { setBusy(false); }
    }
    useEffect(() => { void load(); }, []);

    async function createWarehouse() {
        if (!warehouseForm.branch || !warehouseForm.name.trim() || !warehouseForm.code.trim()) return setError("Branch, warehouse name and code are required.");
        setBusy(true); setError(""); setMessage("");
        try { await inventoryApi.createWarehouse({ ...warehouseForm, name: warehouseForm.name.trim(), code: warehouseForm.code.trim().toUpperCase() }); setMessage("Warehouse created."); setWarehouseForm((v) => ({ ...v, name: "", code: "", is_default: false })); await load(); }
        catch (e: any) { setError(e?.response?.data?.code?.[0] || e?.response?.data?.detail || "Unable to create warehouse."); }
    }

    async function adjust() {
        if (!adjustment.warehouse || !adjustment.product || !adjustment.quantity || Number(adjustment.quantity) === 0) return setError("Warehouse, product and a non-zero quantity are required.");
        setBusy(true); setError(""); setMessage("");
        try { await inventoryApi.adjust(adjustment); setMessage("Stock adjustment posted to the ledger."); setAdjustment((v) => ({ ...v, quantity: "", reference: "", notes: "" })); await load(filter); }
        catch (e: any) { setError(e?.response?.data?.detail || "Unable to adjust stock."); }
    }

    return <ModulePage title="Inventory" description="Manage branch warehouses, balances and audited stock adjustments." actions={
        <Link to="/inventory/operations" className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50">
            Advanced Inventory Tools
        </Link>
    }>
        {error && <p role="alert" className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {message && <p className="mb-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{message}</p>}
        <div className="grid gap-6 xl:grid-cols-2">
            <section className="rounded-2xl border bg-white p-6"><h2 className="font-semibold">Warehouses</h2><p className="mt-1 text-sm text-slate-500">The default warehouse supplies this branch's POS.</p>
                <div className="mt-4 space-y-2">{warehouses.length ? warehouses.map((w) => <div key={w.id} className="flex justify-between rounded-lg border p-3"><div><b>{w.name}</b><p className="text-xs text-slate-500">{w.branch_name} · {w.code}</p></div>{w.is_default && <span className="text-xs font-semibold text-emerald-700">Default</span>}</div>) : <p className="text-sm text-slate-500">No warehouses configured.</p>}</div>
                {canCreate && <div className="mt-5 grid gap-3 sm:grid-cols-2"><Select label="Branch" value={warehouseForm.branch} onChange={(value) => setWarehouseForm({ ...warehouseForm, branch: value })} options={branches.map((b) => [b.id, b.name])} /><Field label="Name" value={warehouseForm.name} onChange={(name) => setWarehouseForm({ ...warehouseForm, name })} /><Field label="Code" value={warehouseForm.code} onChange={(code) => setWarehouseForm({ ...warehouseForm, code })} /><label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" checked={warehouseForm.is_default} onChange={(e) => setWarehouseForm({ ...warehouseForm, is_default: e.target.checked })} />Make default</label><button disabled={busy} onClick={() => void createWarehouse()} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white sm:col-span-2">Create warehouse</button></div>}
            </section>
            <section className="rounded-2xl border bg-white p-6"><h2 className="font-semibold">Stock adjustment</h2><p className="mt-1 text-sm text-slate-500">Positive adds stock; negative removes stock. Every change creates a ledger entry.</p>
                {canAdjust ? <div className="mt-5 grid gap-3 sm:grid-cols-2"><Select label="Warehouse" value={adjustment.warehouse} onChange={(warehouse) => setAdjustment({ ...adjustment, warehouse })} options={warehouses.map((w) => [w.id, `${w.name} — ${w.branch_name}`])} /><Select label="Product" value={adjustment.product} onChange={(product) => setAdjustment({ ...adjustment, product })} options={[[0, "Select product"], ...products.map((p): [number, string] => [p.id, p.name])]} /><Field label="Quantity change" type="number" value={adjustment.quantity} onChange={(quantity) => setAdjustment({ ...adjustment, quantity })} /><Field label="Reference" value={adjustment.reference} onChange={(reference) => setAdjustment({ ...adjustment, reference })} /><div className="sm:col-span-2"><Field label="Reason" value={adjustment.notes} onChange={(notes) => setAdjustment({ ...adjustment, notes })} /></div><button disabled={busy} onClick={() => void adjust()} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white sm:col-span-2">Post adjustment</button></div> : <p className="mt-4 text-sm text-slate-500">Your role cannot adjust stock.</p>}
            </section>
        </div>
        <section className="mt-6 rounded-2xl border bg-white p-6"><div className="flex items-center justify-between gap-3"><h2 className="font-semibold">Warehouse stock</h2><select className="rounded-lg border px-3 py-2 text-sm" value={filter || ""} onChange={(e) => { const value = e.target.value ? Number(e.target.value) : undefined; setFilter(value); void load(value); }}><option value="">All warehouses</option>{warehouses.map((w) => <option key={w.id} value={w.id}>{w.name} — {w.branch_name}</option>)}</select></div>
            {busy ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : !stock.length ? <p className="mt-4 text-sm text-slate-500">No stock records. Post an opening adjustment to begin.</p> : <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b"><th className="p-2">Product</th><th className="p-2">Warehouse</th><th className="p-2 text-right">Quantity</th><th className="p-2 text-right">Minimum</th></tr></thead><tbody>{stock.map((row) => <tr key={row.id} className="border-b"><td className="p-2">{row.product_name}</td><td className="p-2">{warehouses.find((w) => w.id === row.warehouse)?.name}</td><td className="p-2 text-right font-semibold">{row.quantity}</td><td className="p-2 text-right">{row.minimum_quantity}</td></tr>)}</tbody></table></div>}
        </section>
    </ModulePage>;
}

function Field({ label, value, onChange, type = "text" }: { label: string; value: string; onChange: (v: string) => void; type?: string }) { const id = `inventory-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`; return <UIField id={id} label={label}><input className={input} type={type} step={type === "number" ? "0.01" : undefined} value={value} onChange={(e) => onChange(e.target.value)} /></UIField>; }
function Select({ label, value, onChange, options }: { label: string; value: number; onChange: (v: number) => void; options: (number | string)[][] }) { return <label className="text-sm">{label}<select className={input} value={value} onChange={(e) => onChange(Number(e.target.value))}>{options.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>; }
