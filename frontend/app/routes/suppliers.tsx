import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ClipboardList, PackagePlus, Pencil, Plus, Power, Search, Truck, X } from "lucide-react";

import AppLayout from "../components/layout/AppLayout";
import { useConfirm } from "../components/ui/ConfirmDialog";
import { useAuth } from "../context/AuthContext";
import { procurementApi, productApi, purchaseApi, supplierApi, type ProcurementInsights, type Product, type Purchase, type Supplier, type SupplierInvoice } from "../lib/api";

type Tab = "suppliers" | "purchases" | "procurement" | "new";
type PurchaseLine = { product_id: string; quantity: string; cost_price: string; tax_rate: string };
type SupplierForm = { name: string; phone: string; email: string; address: string; tax_number: string; notes: string };

const emptySupplierForm: SupplierForm = { name: "", phone: "", email: "", address: "", tax_number: "", notes: "" };
const emptyLine: PurchaseLine = { product_id: "", quantity: "1", cost_price: "0.00", tax_rate: "0.00" };

export default function Suppliers() {
    const { user } = useAuth();
    const confirm = useConfirm();
    const [activeTab, setActiveTab] = useState<Tab>("suppliers");
    const [suppliers, setSuppliers] = useState<Supplier[]>([]);
    const [purchases, setPurchases] = useState<Purchase[]>([]);
    const [products, setProducts] = useState<Product[]>([]);
    const [invoices, setInvoices] = useState<SupplierInvoice[]>([]);
    const [insights, setInsights] = useState<ProcurementInsights | null>(null);
    const [receiptPurchase, setReceiptPurchase] = useState<Purchase | null>(null);
    const [receiptQuantities, setReceiptQuantities] = useState<Record<string,string>>({});
    const [deliveryNote, setDeliveryNote] = useState("");
    const [supplierSearch, setSupplierSearch] = useState("");
    const [showInactive, setShowInactive] = useState(false);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [receivingId, setReceivingId] = useState<number | null>(null);
    const [error, setError] = useState("");
    const [message, setMessage] = useState("");
    const [showSupplierForm, setShowSupplierForm] = useState(false);
    const [editingSupplier, setEditingSupplier] = useState<Supplier | null>(null);
    const [supplierForm, setSupplierForm] = useState<SupplierForm>(emptySupplierForm);
    const [purchaseSupplierId, setPurchaseSupplierId] = useState("");
    const [purchaseNotes, setPurchaseNotes] = useState("");
    const [lines, setLines] = useState<PurchaseLine[]>([{ ...emptyLine }]);
    const canManage = ["owner", "manager"].includes(user?.role || "");

    async function loadData() {
        setLoading(true);
        setError("");
        try {
            const [supplierData, purchaseData, productData, invoiceData, insightData] = await Promise.all([
                supplierApi.list(supplierSearch, showInactive ? undefined : true),
                purchaseApi.list(),
                productApi.list({ status: "active", page_size: 100 }),
                procurementApi.invoices(), procurementApi.insights(),
            ]);
            setSuppliers(supplierData);
            setPurchases(purchaseData);
            setProducts(productData.results);
            setInvoices(invoiceData); setInsights(insightData);
        } catch (requestError: any) {
            setError(apiError(requestError, "Unable to load purchasing data."));
        } finally {
            setLoading(false);
        }
    }

    useEffect(() => { void loadData(); }, [showInactive]);

    const supplierTotals = useMemo(() => suppliers.reduce((result, supplier) => ({
        purchases: result.purchases + Number(supplier.total_purchases || 0),
        payments: result.payments + Number(supplier.total_payments || 0),
        balance: result.balance + Number(supplier.balance || 0),
    }), { purchases: 0, payments: 0, balance: 0 }), [suppliers]);

    const purchaseTotal = useMemo(() => lines.reduce((total, line) => {
        const subtotal = Number(line.quantity || 0) * Number(line.cost_price || 0);
        return total + subtotal + subtotal * Number(line.tax_rate || 0) / 100;
    }, 0), [lines]);

    function openSupplierCreate() {
        setEditingSupplier(null);
        setSupplierForm(emptySupplierForm);
        setError("");
        setShowSupplierForm(true);
    }

    function openSupplierEdit(supplier: Supplier) {
        setEditingSupplier(supplier);
        setSupplierForm({ name: supplier.name, phone: supplier.phone || "", email: supplier.email || "", address: supplier.address || "", tax_number: supplier.tax_number || "", notes: supplier.notes || "" });
        setError("");
        setShowSupplierForm(true);
    }

    function closeSupplierForm() {
        setShowSupplierForm(false);
        setEditingSupplier(null);
        setSupplierForm(emptySupplierForm);
    }

    async function saveSupplier() {
        if (!supplierForm.name.trim()) { setError("Supplier name is required."); return; }
        setSaving(true); setError("");
        const payload = { name: supplierForm.name.trim(), phone: supplierForm.phone.trim() || null, email: supplierForm.email.trim() || null, address: supplierForm.address.trim() || null, tax_number: supplierForm.tax_number.trim() || null, notes: supplierForm.notes.trim() || null };
        try {
            if (editingSupplier) { await supplierApi.update(editingSupplier.id, payload); setMessage("Supplier updated successfully."); }
            else { await supplierApi.create(payload); setMessage("Supplier created successfully."); }
            closeSupplierForm(); await loadData();
        } catch (requestError: any) { setError(apiError(requestError, "Unable to save supplier.")); }
        finally { setSaving(false); }
    }

    async function toggleSupplierStatus(supplier: Supplier) {
        const action = supplier.is_active ? "Deactivate" : "Activate";
        if (!await confirm({ title: `${action} ${supplier.name}?`, message: supplier.is_active ? "This supplier will be hidden from new purchasing workflows until reactivated." : "This supplier will be available for purchasing again.", confirmLabel: action, variant: supplier.is_active ? "danger" : "default" })) return;
        setError("");
        try { await supplierApi.update(supplier.id, { is_active: !supplier.is_active }); setMessage(supplier.is_active ? "Supplier deactivated." : "Supplier activated."); await loadData(); }
        catch (requestError: any) { setError(apiError(requestError, "Unable to update supplier.")); }
    }

    function updateLine(index: number, field: keyof PurchaseLine, value: string) {
        setLines((current) => current.map((line, lineIndex) => lineIndex === index ? { ...line, [field]: value } : line));
    }

    function selectProduct(index: number, productId: string) {
        const product = products.find((item) => String(item.id) === productId);
        setLines((current) => current.map((line, lineIndex) => lineIndex === index ? { ...line, product_id: productId, cost_price: product?.cost_price || line.cost_price, tax_rate: product?.tax_rate || line.tax_rate } : line));
    }

    async function createPurchase() {
        const validLines = lines.filter((line) => line.product_id && Number(line.quantity) > 0);
        if (!purchaseSupplierId) { setError("Select a supplier."); return; }
        if (validLines.length !== lines.length || validLines.length === 0) { setError("Every purchase line needs a product and a quantity greater than zero."); return; }
        if (validLines.some((line) => Number(line.cost_price) < 0 || Number(line.tax_rate) < 0 || Number(line.tax_rate) > 100)) { setError("Enter a valid cost price and tax rate for every line."); return; }
        setSaving(true); setError("");
        try {
            await purchaseApi.create({ supplier_id: Number(purchaseSupplierId), notes: purchaseNotes.trim(), items: validLines.map((line) => ({ product_id: Number(line.product_id), quantity: line.quantity, cost_price: line.cost_price, tax_rate: line.tax_rate })) });
            setPurchaseSupplierId(""); setPurchaseNotes(""); setLines([{ ...emptyLine }]); setMessage("Purchase created successfully. It is ready to receive."); await loadData(); setActiveTab("purchases");
        } catch (requestError: any) { setError(apiError(requestError, "Unable to create purchase.")); }
        finally { setSaving(false); }
    }

    async function receivePurchase(purchase: Purchase) {
        setReceiptPurchase(purchase); setDeliveryNote(""); setReceiptQuantities(Object.fromEntries(purchase.items.map((item) => [String(item.id), String(Math.max(Number(item.quantity)-Number(item.quantity_received||0),0))])));
    }

    async function approvePurchase(purchase: Purchase) { try { await purchaseApi.approve(purchase.id); setMessage("Purchase order approved."); await loadData(); } catch (e:any) { setError(apiError(e,"Unable to approve purchase.")); } }
    async function submitReceipt() { if(!receiptPurchase)return; try { setReceivingId(receiptPurchase.id); await purchaseApi.receivePartial(receiptPurchase.id,receiptQuantities,deliveryNote); setReceiptPurchase(null); setMessage("GRN posted and stock updated."); await loadData(); } catch(e:any){setError(apiError(e,"Unable to post goods receipt."));} finally{setReceivingId(null);} }

    return <AppLayout><div className="space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"><div><h1 className="text-2xl font-bold text-slate-900">Suppliers & Purchases</h1><p className="mt-1 text-sm text-slate-500">Manage supplier accounts, purchasing and goods receiving.</p></div>{canManage && <button type="button" onClick={() => setActiveTab("new")} className="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"><PackagePlus size={17} aria-hidden="true" />New Purchase</button>}</div>
        <div className="flex border-b border-slate-200" role="tablist" aria-label="Supplier management views"><TabButton active={activeTab === "suppliers"} onClick={() => setActiveTab("suppliers")} icon={<Truck size={16} />}>Suppliers</TabButton><TabButton active={activeTab === "purchases"} onClick={() => setActiveTab("purchases")} icon={<ClipboardList size={16} />}>Purchase Orders</TabButton><TabButton active={activeTab === "procurement"} onClick={() => setActiveTab("procurement")} icon={<ClipboardList size={16} />}>Invoices & Insights</TabButton>{canManage && <TabButton active={activeTab === "new"} onClick={() => setActiveTab("new")} icon={<Plus size={16} />}>New Purchase</TabButton>}</div>
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}{message && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{message}</div>}
        {activeTab === "suppliers" && <SuppliersTab suppliers={suppliers} totals={supplierTotals} search={supplierSearch} showInactive={showInactive} loading={loading} canManage={canManage} onSearchChange={setSupplierSearch} onSearch={() => void loadData()} onInactiveChange={setShowInactive} onCreate={openSupplierCreate} onEdit={openSupplierEdit} onToggleStatus={(supplier) => void toggleSupplierStatus(supplier)} />}
        {activeTab === "purchases" && <PurchasesTab purchases={purchases} loading={loading} canManage={canManage} receivingId={receivingId} onNew={() => setActiveTab("new")} onReceive={(purchase) => void receivePurchase(purchase)} onApprove={(purchase)=>void approvePurchase(purchase)} />}
        {activeTab === "procurement" && <ProcurementPanel invoices={invoices} insights={insights} purchases={purchases} suppliers={suppliers} onRefresh={()=>void loadData()} setError={setError} />}
        {activeTab === "new" && <NewPurchaseTab suppliers={suppliers.filter((supplier) => supplier.is_active)} products={products} supplierId={purchaseSupplierId} notes={purchaseNotes} lines={lines} saving={saving} total={purchaseTotal} canManage={canManage} onSupplierChange={setPurchaseSupplierId} onNotesChange={setPurchaseNotes} onAddLine={() => setLines((current) => [...current, { ...emptyLine }])} onRemoveLine={(index) => setLines((current) => current.filter((_, lineIndex) => lineIndex !== index))} onUpdateLine={updateLine} onSelectProduct={selectProduct} onCreate={() => void createPurchase()} />}
    </div>{showSupplierForm && <SupplierFormModal editing={editingSupplier} form={supplierForm} error={error} saving={saving} onChange={(field, value) => setSupplierForm((current) => ({ ...current, [field]: value }))} onClose={closeSupplierForm} onSave={() => void saveSupplier()} />}{receiptPurchase && <ReceiptModal purchase={receiptPurchase} quantities={receiptQuantities} deliveryNote={deliveryNote} saving={receivingId===receiptPurchase.id} setQuantities={setReceiptQuantities} setDeliveryNote={setDeliveryNote} onClose={()=>setReceiptPurchase(null)} onSave={()=>void submitReceipt()} />}</AppLayout>;
}

function SuppliersTab({ suppliers, totals, search, showInactive, loading, canManage, onSearchChange, onSearch, onInactiveChange, onCreate, onEdit, onToggleStatus }: { suppliers: Supplier[]; totals: { purchases: number; payments: number; balance: number }; search: string; showInactive: boolean; loading: boolean; canManage: boolean; onSearchChange: (value: string) => void; onSearch: () => void; onInactiveChange: (value: boolean) => void; onCreate: () => void; onEdit: (supplier: Supplier) => void; onToggleStatus: (supplier: Supplier) => void }) {
    return <><div className="grid gap-4 sm:grid-cols-3"><Stat label="Received Purchases" value={totals.purchases} /><Stat label="Supplier Payments" value={totals.payments} /><Stat label="Outstanding Payable" value={totals.balance} emphasis /></div><section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"><div className="flex flex-col gap-3 border-b border-slate-200 p-5 sm:flex-row sm:items-center"><div className="relative min-w-0 flex-1"><Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" size={18} aria-hidden="true" /><input type="search" value={search} onChange={(event) => onSearchChange(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") onSearch(); }} placeholder="Search name, phone, email or PIN..." className="w-full rounded-lg border border-slate-300 py-2.5 pl-10 pr-4 text-sm outline-none focus:border-slate-500" /></div><label className="flex shrink-0 items-center gap-2 rounded-lg border border-slate-300 px-3 py-2.5 text-sm text-slate-700"><input type="checkbox" checked={showInactive} onChange={(event) => onInactiveChange(event.target.checked)} />Include inactive</label><button type="button" onClick={onSearch} className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50">Search</button>{canManage && <button type="button" onClick={onCreate} className="rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800">Add Supplier</button>}</div>{loading ? <div className="p-12 text-center text-sm text-slate-500">Loading suppliers...</div> : suppliers.length === 0 ? <EmptyState title="No suppliers found" text="Add a supplier or adjust the search." /> : <div className="overflow-x-auto"><table className="w-full min-w-[880px] text-left"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-5 py-3">Supplier</th><th className="px-5 py-3">Contact</th><th className="px-5 py-3 text-right">Purchases</th><th className="px-5 py-3 text-right">Paid</th><th className="px-5 py-3 text-right">Balance</th><th className="px-5 py-3">Status</th><th className="px-5 py-3 text-right">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{suppliers.map((supplier) => <tr key={supplier.id} className="hover:bg-slate-50"><td className="px-5 py-4"><p className="font-semibold text-slate-900">{supplier.name}</p><p className="mt-1 text-xs text-slate-500">{supplier.tax_number ? `PIN: ${supplier.tax_number}` : "No tax number"}</p></td><td className="px-5 py-4 text-sm text-slate-600"><p>{supplier.phone || "No phone"}</p><p className="mt-1 text-xs">{supplier.email || "No email"}</p></td><td className="px-5 py-4 text-right text-sm">{money(supplier.total_purchases)}</td><td className="px-5 py-4 text-right text-sm">{money(supplier.total_payments)}</td><td className="px-5 py-4 text-right font-semibold">{money(supplier.balance)}</td><td className="px-5 py-4"><StatusBadge status={supplier.is_active ? "active" : "inactive"} /></td><td className="px-5 py-4"><div className="flex justify-end gap-1">{canManage && <><IconButton label={`Edit ${supplier.name}`} onClick={() => onEdit(supplier)}><Pencil size={16} /></IconButton><IconButton label={`${supplier.is_active ? "Deactivate" : "Activate"} ${supplier.name}`} destructive={supplier.is_active} onClick={() => onToggleStatus(supplier)}><Power size={16} /></IconButton></>}</div></td></tr>)}</tbody></table></div>}</section></>;
}

function PurchasesTab({ purchases, loading, canManage, receivingId, onNew, onReceive, onApprove }: { purchases: Purchase[]; loading: boolean; canManage: boolean; receivingId: number | null; onNew: () => void; onReceive: (purchase: Purchase) => void; onApprove: (purchase: Purchase) => void }) {
    return <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"><div className="flex items-center justify-between border-b border-slate-200 p-5"><div><h2 className="font-semibold text-slate-900">Purchase Orders</h2><p className="mt-1 text-sm text-slate-500">Approve orders, record one or more GRNs, then match supplier invoices.</p></div>{canManage && <button type="button" onClick={onNew} className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white"><Plus size={16} />New Purchase</button>}</div>{loading ? <div className="p-12 text-center text-sm text-slate-500">Loading purchases...</div> : purchases.length === 0 ? <EmptyState title="No purchases yet" text="Create a purchase order to begin procurement." /> : <div className="overflow-x-auto"><table className="w-full min-w-[980px] text-left"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-5 py-3">Purchase Order</th><th className="px-5 py-3">Supplier</th><th className="px-5 py-3">Received</th><th className="px-5 py-3">Status</th><th className="px-5 py-3 text-right">Total</th><th className="px-5 py-3 text-right">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{purchases.map((purchase) => <tr key={purchase.id}><td className="px-5 py-4"><p className="font-semibold">{purchase.purchase_number}</p><p className="text-xs text-slate-500">{new Date(purchase.purchase_date).toLocaleDateString("en-KE")}</p></td><td className="px-5 py-4 text-sm">{purchase.supplier_name}</td><td className="px-5 py-4 text-sm">{purchase.items.reduce((n,i)=>n+Number(i.quantity_received||0),0)} / {purchase.items.reduce((n,i)=>n+Number(i.quantity),0)}</td><td className="px-5 py-4"><StatusBadge status={purchase.status} /></td><td className="px-5 py-4 text-right font-semibold">{money(purchase.total_amount)}</td><td className="px-5 py-4"><div className="flex justify-end gap-2">{purchase.status === "draft" && canManage && <button onClick={()=>onApprove(purchase)} className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white">Approve</button>}{["approved","partially_received"].includes(purchase.status) && canManage && <button onClick={()=>onReceive(purchase)} className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white">Record GRN</button>}<button onClick={()=>void purchaseApi.downloadPdf(purchase.id)} className="rounded-lg border px-3 py-2 text-xs font-semibold">PDF</button>{canManage && <button onClick={()=>void purchaseApi.send(purchase.id).then(()=>alert("PO emailed to supplier.")).catch(()=>alert("Supplier email is required."))} className="rounded-lg border px-3 py-2 text-xs font-semibold">Email</button>}</div></td></tr>)}</tbody></table></div>}</section>;
}

function NewPurchaseTab({ suppliers, products, supplierId, notes, lines, saving, total, canManage, onSupplierChange, onNotesChange, onAddLine, onRemoveLine, onUpdateLine, onSelectProduct, onCreate }: { suppliers: Supplier[]; products: Product[]; supplierId: string; notes: string; lines: PurchaseLine[]; saving: boolean; total: number; canManage: boolean; onSupplierChange: (value: string) => void; onNotesChange: (value: string) => void; onAddLine: () => void; onRemoveLine: (index: number) => void; onUpdateLine: (index: number, field: keyof PurchaseLine, value: string) => void; onSelectProduct: (index: number, productId: string) => void; onCreate: () => void }) {
    if (!canManage) return <section className="rounded-xl border border-slate-200 bg-white p-8 text-sm text-slate-500">Only owners and managers can create purchases.</section>;
    return <section className="rounded-xl border border-slate-200 bg-white shadow-sm"><div className="border-b border-slate-200 px-6 py-5"><h2 className="font-semibold text-slate-900">New Purchase Order</h2><p className="mt-1 text-sm text-slate-500">Confirm costs and quantities before goods are received into stock.</p></div><div className="space-y-6 p-6"><div className="grid gap-4 sm:grid-cols-2"><SelectField label="Supplier" value={supplierId} onChange={onSupplierChange}><option value="">Select supplier</option>{suppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</SelectField><TextField label="Notes" value={notes} onChange={onNotesChange} placeholder="Delivery reference or notes" /></div><div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[760px] text-left"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Product</th><th className="px-4 py-3">Quantity</th><th className="px-4 py-3">Cost (KES)</th><th className="px-4 py-3">Tax %</th><th className="px-4 py-3 text-right">Line Total</th><th className="px-4 py-3" /></tr></thead><tbody className="divide-y divide-slate-100">{lines.map((line, index) => { const subtotal = Number(line.quantity || 0) * Number(line.cost_price || 0); const lineTotal = subtotal + subtotal * Number(line.tax_rate || 0) / 100; return <tr key={index}><td className="px-4 py-3"><select value={line.product_id} onChange={(event) => onSelectProduct(index, event.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-slate-500"><option value="">Select product</option>{products.map((product) => <option key={product.id} value={product.id}>{product.name} ({product.sku})</option>)}</select></td><td className="px-4 py-3"><NumberInput value={line.quantity} min="0.001" step="0.001" onChange={(value) => onUpdateLine(index, "quantity", value)} /></td><td className="px-4 py-3"><NumberInput value={line.cost_price} min="0" step="0.01" onChange={(value) => onUpdateLine(index, "cost_price", value)} /></td><td className="px-4 py-3"><NumberInput value={line.tax_rate} min="0" max="100" step="0.01" onChange={(value) => onUpdateLine(index, "tax_rate", value)} /></td><td className="px-4 py-3 text-right text-sm font-semibold text-slate-900">{money(lineTotal)}</td><td className="px-4 py-3 text-right">{lines.length > 1 && <IconButton label="Remove purchase line" destructive onClick={() => onRemoveLine(index)}><X size={16} /></IconButton>}</td></tr>; })}</tbody></table></div><button type="button" onClick={onAddLine} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"><Plus size={16} />Add Product</button><div className="flex flex-col gap-4 border-t border-slate-200 pt-5 sm:flex-row sm:items-end sm:justify-between"><div><p className="text-sm text-slate-500">Estimated total</p><p className="mt-1 text-2xl font-bold text-slate-900">{money(total)}</p></div><button type="button" disabled={saving} onClick={onCreate} className="rounded-lg bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60">{saving ? "Creating..." : "Create Purchase"}</button></div></div></section>;
}

function SupplierFormModal({ editing, form, error, saving, onChange, onClose, onSave }: { editing: Supplier | null; form: SupplierForm; error: string; saving: boolean; onChange: (field: keyof SupplierForm, value: string) => void; onClose: () => void; onSave: () => void }) {
    return <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 p-4"><div className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl bg-white shadow-xl"><div className="flex items-start justify-between border-b border-slate-200 px-6 py-5"><div><h2 className="text-lg font-semibold text-slate-900">{editing ? "Edit Supplier" : "Add Supplier"}</h2><p className="mt-1 text-sm text-slate-500">Supplier contact and tax information.</p></div><IconButton label="Close" onClick={onClose}><X size={20} /></IconButton></div><div className="space-y-4 p-6"><TextField label="Supplier name *" value={form.name} onChange={(value) => onChange("name", value)} /><div className="grid gap-4 sm:grid-cols-2"><TextField label="Phone" value={form.phone} onChange={(value) => onChange("phone", value)} /><TextField label="Email" type="email" value={form.email} onChange={(value) => onChange("email", value)} /></div><TextField label="KRA PIN / Tax number" value={form.tax_number} onChange={(value) => onChange("tax_number", value)} /><TextField label="Address" value={form.address} onChange={(value) => onChange("address", value)} /><label className="block text-sm font-medium text-slate-700">Notes<textarea value={form.notes} onChange={(event) => onChange("notes", event.target.value)} rows={3} className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3 text-sm outline-none focus:border-slate-500" /></label>{error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}<div className="flex justify-end gap-3 border-t border-slate-100 pt-5"><button type="button" disabled={saving} onClick={onClose} className="rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50">Cancel</button><button type="button" disabled={saving || !form.name.trim()} onClick={onSave} className="rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60">{saving ? "Saving..." : editing ? "Save Changes" : "Create Supplier"}</button></div></div></div></div>;
}

function ReceiptModal({ purchase, quantities, deliveryNote, saving, setQuantities, setDeliveryNote, onClose, onSave }: { purchase: Purchase; quantities: Record<string,string>; deliveryNote:string; saving:boolean; setQuantities:(value:Record<string,string>)=>void; setDeliveryNote:(value:string)=>void; onClose:()=>void; onSave:()=>void }) {
    const hasQuantity = purchase.items.some(item => Number(quantities[String(item.id)] || 0) > 0);
    return <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 p-4"><div className="w-full max-w-2xl rounded-xl bg-white shadow-xl"><div className="flex justify-between border-b p-5"><div><h2 className="font-semibold">Goods receipt — {purchase.purchase_number}</h2><p className="text-sm text-slate-500">Enter only the quantities delivered in this shipment.</p></div><IconButton label="Close" onClick={onClose}><X size={20}/></IconButton></div><div className="space-y-4 p-5"><TextField label="Supplier delivery note" value={deliveryNote} onChange={setDeliveryNote}/><div className="divide-y rounded-lg border">{purchase.items.map(item=>{const remaining=Math.max(Number(item.quantity)-Number(item.quantity_received||0),0);return <div key={item.id} className="flex items-center justify-between p-4"><div><p className="font-medium">{item.product_name}</p><p className="text-xs text-slate-500">Ordered {item.quantity}; received {item.quantity_received || "0"}; remaining {remaining}</p></div><input aria-label={`Receive ${item.product_name}`} type="number" min="0" max={remaining} step="0.001" value={quantities[String(item.id)]||"0"} onChange={e=>setQuantities({...quantities,[String(item.id)]:e.target.value})} className="w-28 rounded-lg border px-3 py-2"/></div>})}</div><div className="flex justify-end gap-3"><button onClick={onClose} className="rounded-lg border px-4 py-2">Cancel</button><button disabled={saving||!hasQuantity} onClick={onSave} className="rounded-lg bg-emerald-600 px-4 py-2 font-semibold text-white disabled:opacity-50">{saving?"Posting...":"Post GRN"}</button></div></div></div></div>;
}

function ProcurementPanel({ invoices, insights, purchases, suppliers, onRefresh, setError }: { invoices:SupplierInvoice[]; insights:ProcurementInsights|null; purchases:Purchase[]; suppliers:Supplier[]; onRefresh:()=>void; setError:(value:string)=>void }) {
    const [purchaseId,setPurchaseId]=useState(""); const [invoiceNumber,setInvoiceNumber]=useState(""); const [dueDate,setDueDate]=useState(""); const [file,setFile]=useState<File|null>(null); const [reorderSupplier,setReorderSupplier]=useState(""); const [busy,setBusy]=useState(false);
    async function createInvoice(){const purchase=purchases.find(p=>String(p.id)===purchaseId);if(!purchase||!invoiceNumber.trim())return setError("Select a received PO and enter its supplier invoice number.");const form=new FormData();form.append("purchase",purchaseId);form.append("invoice_number",invoiceNumber.trim());form.append("invoice_date",new Date().toISOString().slice(0,10));if(dueDate)form.append("due_date",dueDate);form.append("subtotal",purchase.subtotal);form.append("tax_amount",purchase.tax_amount);form.append("total_amount",purchase.total_amount);if(file)form.append("attachment",file);try{setBusy(true);await procurementApi.createInvoice(form);setPurchaseId("");setInvoiceNumber("");setFile(null);onRefresh();}catch(e:any){setError(apiError(e,"Unable to record supplier invoice."));}finally{setBusy(false)}}
    async function reorder(){if(!reorderSupplier)return setError("Choose the supplier for the suggested purchase order.");try{setBusy(true);await procurementApi.reorderToPO(Number(reorderSupplier));onRefresh();}catch(e:any){setError(apiError(e,"No reorder suggestions are available."));}finally{setBusy(false)}}
    return <div className="space-y-6"><div className="grid gap-4 sm:grid-cols-5">{Object.entries(insights?.supplier_ageing||{}).map(([label,value])=><Stat key={label} label={label.replaceAll("_"," ")} value={Number(value)} emphasis={label!=="current"}/>)}</div><section className="rounded-xl border bg-white p-5 shadow-sm"><h2 className="font-semibold">Record supplier invoice</h2><div className="mt-4 grid gap-3 md:grid-cols-5"><select value={purchaseId} onChange={e=>setPurchaseId(e.target.value)} className="rounded-lg border px-3 py-2"><option value="">Received purchase order</option>{purchases.filter(p=>["received","invoiced"].includes(p.status)).map(p=><option key={p.id} value={p.id}>{p.purchase_number} — {p.supplier_name}</option>)}</select><input value={invoiceNumber} onChange={e=>setInvoiceNumber(e.target.value)} placeholder="Invoice number" className="rounded-lg border px-3 py-2"/><input type="date" value={dueDate} onChange={e=>setDueDate(e.target.value)} className="rounded-lg border px-3 py-2"/><input type="file" accept=".pdf,image/*" onChange={e=>setFile(e.target.files?.[0]||null)} className="rounded-lg border px-3 py-2 text-sm"/><button disabled={busy} onClick={()=>void createInvoice()} className="rounded-lg bg-slate-900 px-4 py-2 font-semibold text-white">Save invoice</button></div></section><section className="overflow-x-auto rounded-xl border bg-white shadow-sm"><table className="w-full min-w-[850px] text-left"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="p-4">Invoice</th><th className="p-4">Supplier / PO</th><th className="p-4">Due</th><th className="p-4 text-right">Total</th><th className="p-4 text-right">Paid</th><th className="p-4">Status</th><th className="p-4"/></tr></thead><tbody className="divide-y">{invoices.map(i=><tr key={i.id}><td className="p-4 font-medium">{i.invoice_number}</td><td className="p-4 text-sm">{i.supplier_name}<div className="text-xs text-slate-500">{i.purchase_number}</div></td><td className="p-4 text-sm">{i.due_date||"—"}</td><td className="p-4 text-right">{money(i.total_amount)}</td><td className="p-4 text-right">{money(i.amount_paid)}</td><td className="p-4"><StatusBadge status={i.status}/></td><td className="p-4 text-right">{i.status==="draft"&&<button onClick={()=>void procurementApi.approveInvoice(i.id).then(onRefresh).catch(e=>setError(apiError(e,"Unable to approve invoice.")))} className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white">Approve</button>}</td></tr>)}</tbody></table></section><section className="rounded-xl border bg-white p-5 shadow-sm"><div className="flex flex-wrap items-end gap-3"><div className="flex-1"><SelectField label="Generate PO from stock reorder suggestions" value={reorderSupplier} onChange={setReorderSupplier}><option value="">Choose supplier</option>{suppliers.filter(s=>s.is_active).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</SelectField></div><button disabled={busy} onClick={()=>void reorder()} className="rounded-lg bg-emerald-600 px-4 py-3 font-semibold text-white">Create draft PO</button></div></section><div className="grid gap-6 xl:grid-cols-2"><SimpleTable title="Supplier performance" headers={["Supplier","Orders","Fulfilment","Spend"]} rows={(insights?.supplier_performance||[]).map(r=>[r.supplier_name,String(r.orders),`${r.fulfilment_rate}%`,money(r.total_spend)])}/><SimpleTable title="Purchase price history" headers={["Product","Supplier","Price","Date"]} rows={(insights?.purchase_price_history||[]).map(r=>[r.product__name,r.purchase__supplier__name,money(r.cost_price),new Date(r.purchase__purchase_date).toLocaleDateString("en-KE")])}/></div></div>;
}

function SimpleTable({title,headers,rows}:{title:string;headers:string[];rows:string[][]}){return <section className="overflow-x-auto rounded-xl border bg-white shadow-sm"><h2 className="border-b p-5 font-semibold">{title}</h2><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr>{headers.map(h=><th key={h} className="p-3">{h}</th>)}</tr></thead><tbody className="divide-y">{rows.length?rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j} className="p-3">{cell}</td>)}</tr>):<tr><td colSpan={headers.length} className="p-8 text-center text-slate-500">No data yet.</td></tr>}</tbody></table></section>}

function TabButton({ active, icon, children, onClick }: { active: boolean; icon: ReactNode; children: ReactNode; onClick: () => void }) { return <button type="button" role="tab" aria-selected={active} onClick={onClick} className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold ${active ? "border-slate-900 text-slate-900" : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700"}`}>{icon}{children}</button>; }
function Stat({ label, value, emphasis = false }: { label: string; value: number; emphasis?: boolean }) { return <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"><p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p><p className={`mt-2 text-2xl font-bold ${emphasis ? "text-amber-700" : "text-slate-900"}`}>{money(value)}</p></div>; }
function StatusBadge({ status }: { status: string }) { const labels: Record<string, string> = { active: "Active", inactive: "Inactive", draft: "Draft", received: "Received", cancelled: "Cancelled" }; const colors: Record<string, string> = { active: "bg-emerald-50 text-emerald-700", inactive: "bg-slate-100 text-slate-500", draft: "bg-amber-50 text-amber-700", received: "bg-emerald-50 text-emerald-700", cancelled: "bg-red-50 text-red-700" }; return <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${colors[status] || "bg-slate-100 text-slate-600"}`}>{labels[status] || status}</span>; }
function IconButton({ label, children, onClick, destructive = false }: { label: string; children: ReactNode; onClick: () => void; destructive?: boolean }) { return <button type="button" title={label} aria-label={label} onClick={onClick} className={`rounded-md p-2 ${destructive ? "text-red-600 hover:bg-red-50" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"}`}>{children}</button>; }
function EmptyState({ title, text }: { title: string; text: string }) { return <div className="p-12 text-center"><p className="font-medium text-slate-700">{title}</p><p className="mt-1 text-sm text-slate-500">{text}</p></div>; }
function TextField({ label, value, onChange, type = "text", placeholder }: { label: string; value: string; onChange: (value: string) => void; type?: string; placeholder?: string }) { return <label className="block text-sm font-medium text-slate-700">{label}<input type={type} value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3 text-sm outline-none focus:border-slate-500" /></label>; }
function SelectField({ label, value, onChange, children }: { label: string; value: string; onChange: (value: string) => void; children: ReactNode }) { return <label className="block text-sm font-medium text-slate-700">{label}<select value={value} onChange={(event) => onChange(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-slate-500">{children}</select></label>; }
function NumberInput({ value, min, max, step, onChange }: { value: string; min: string; max?: string; step: string; onChange: (value: string) => void }) { return <input type="number" value={value} min={min} max={max} step={step} onChange={(event) => onChange(event.target.value)} className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500" />; }
function apiError(error: any, fallback: string) { const data = error?.response?.data; const message = data?.detail || data?.items || data?.name; return Array.isArray(message) ? message[0] : message || fallback; }
function money(value: string | number) { return new Intl.NumberFormat("en-KE", { style: "currency", currency: "KES" }).format(Number(value || 0)); }
