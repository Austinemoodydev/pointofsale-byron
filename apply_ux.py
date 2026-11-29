import pathlib, sys

def patch(path, old, new, marker):
    p = pathlib.Path(path)
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if marker in text:
        print("skip (already patched):", path, "->", marker[:30])
        return
    if text.count(old) != 1:
        sys.exit(f"ANCHOR NOT FOUND/UNIQUE in {path}: {old[:70]!r} (count={text.count(old)})")
    text = text.replace(old, new)
    if crlf:
        text = text.replace("\n", "\r\n")
    p.write_bytes(text.encode("utf-8"))
    print("patched:", path)

def append(path, add, marker):
    p = pathlib.Path(path)
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if marker in text:
        print("skip (already appended):", path)
        return
    text = text.rstrip("\n") + "\n" + add
    if crlf:
        text = text.replace("\n", "\r\n")
    p.write_bytes(text.encode("utf-8"))
    print("appended:", path)

append("frontend/app/lib/businessPresets.ts", '''
export interface PosLabels { tagline: string; products: string; holdPlaceholder: string }

const DEFAULT_LABELS: PosLabels = {
    tagline: "Scan products and process fast retail sales.",
    products: "Products",
    holdPlaceholder: "e.g. John, Counter 2",
};

export const BUSINESS_LABELS: Record<string, Partial<PosLabels>> = {
    supermarket: { tagline: "Scan items and clear the queue fast.", holdPlaceholder: "e.g. Customer, Lane 2" },
    pharmacy: { tagline: "Scan medicines and dispense quickly.", products: "Medicines & items", holdPlaceholder: "e.g. Patient name" },
    restaurant: { tagline: "Take orders and settle bills fast.", products: "Menu items", holdPlaceholder: "e.g. Table 4, Takeaway" },
    salon: { tagline: "Ring up services and products at the till.", products: "Services & products", holdPlaceholder: "e.g. Chair 2, Jane" },
    hardware: { tagline: "Scan materials and process counter sales.", products: "Products & materials", holdPlaceholder: "e.g. Contractor, Order 12" },
    wholesale: { tagline: "Process bulk orders quickly.", holdPlaceholder: "e.g. Customer, Order 12" },
    fashion: { tagline: "Scan items and complete sales.", products: "Items", holdPlaceholder: "e.g. Fitting room 2" },
    electronics: { tagline: "Scan devices and accessories.", holdPlaceholder: "e.g. Customer, Counter 1" },
};

export const getLabels = (type?: string | null): PosLabels => ({ ...DEFAULT_LABELS, ...(BUSINESS_LABELS[type ?? ""] ?? {}) });
''', "getLabels")

P = "frontend/app/routes/pos.tsx"
patch(P, 'import { useAuth } from "../context/AuthContext";\n',
      'import { useAuth } from "../context/AuthContext";\nimport { getLabels } from "../lib/businessPresets";\n', "getLabels")
patch(P, "    const [businessConfig, setBusinessConfig] = useState<BusinessConfiguration | null>(null);\n",
      "    const [businessConfig, setBusinessConfig] = useState<BusinessConfiguration | null>(null);\n    const labels = getLabels(businessConfig?.business.business_type);\n", "const labels = getLabels")
patch(P, "Scan products and process fast retail sales.", "{labels.tagline}", "{labels.tagline}")
patch(P, '<h2 className="font-semibold text-slate-900">Products</h2>', '<h2 className="font-semibold text-slate-900">{labels.products}</h2>', "{labels.products}")
patch(P, 'placeholder="e.g. John, Counter 2"', "placeholder={labels.holdPlaceholder}", "{labels.holdPlaceholder}")

H = "frontend/app/routes/home.tsx"
patch(H, "import api, { paymentSettlementApi,", "import api, { authApi, paymentSettlementApi,", "authApi, paymentSettlementApi")
patch(H, "type InventoryOverviewReport, type PaymentSettlement,", "type InventoryOverviewReport, type OnboardingReadiness, type PaymentSettlement,", "type OnboardingReadiness")
patch(H, '  <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"><Metric label="Today\'s sales"',
      '  <SetupChecklist canManage={user?.role==="owner"||user?.role==="admin"||user?.role==="manager"} hasSale={data.recentSales.length>0||Number(data.today?.summary.transaction_count||0)>0}/>\n  <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"><Metric label="Today\'s sales"',
      "<SetupChecklist")
append(H, '''
function SetupChecklist({canManage,hasSale}:{canManage:boolean;hasSale:boolean}){
 const [r,setR]=useState<OnboardingReadiness|null>(null);
 const [hidden,setHidden]=useState(()=>{try{return localStorage.getItem("dukaos-checklist-dismissed")==="1"}catch{return false}});
 useEffect(()=>{if(!canManage||hidden)return;let off=false;authApi.onboardingReadiness().then(x=>{if(!off)setR(x)}).catch(()=>{});return()=>{off=true}},[canManage,hidden]);
 if(!canManage||hidden||!r)return null;
 const steps=[
  {label:"Create a stock location",done:r.warehouses>0,to:"/onboarding"},
  {label:"Add your first products",done:r.products>0,to:"/products/new"},
  {label:"Set up payment methods",done:r.payment_methods>0,to:"/settings"},
  {label:"Connect M-PESA (optional)",done:r.mpesa_configurations>0,to:"/settings"},
  {label:"Add a cashier",done:r.staff>1,to:"/staff"},
  {label:"Make your first sale",done:hasSale,to:"/pos"},
 ];
 const done=steps.filter(s=>s.done).length;
 if(done===steps.length)return null;
 const dismiss=()=>{try{localStorage.setItem("dukaos-checklist-dismissed","1")}catch{}setHidden(true)};
 return <section className="rounded-2xl border border-indigo-200 bg-white p-5"><div className="flex items-start justify-between gap-4"><div><h2 className="font-semibold text-slate-900">Get ready to sell</h2><p className="text-sm text-slate-500">{done} of {steps.length} steps done</p></div><button type="button" onClick={dismiss} className="text-xs font-semibold text-slate-400 hover:text-slate-600">Hide</button></div><div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-indigo-500" style={{width:`${(done/steps.length)*100}%`}}/></div><div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">{steps.map(s=><Link key={s.label} to={s.to} className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm ${s.done?"border-emerald-200 bg-emerald-50 text-emerald-800":"border-slate-200 text-slate-700 hover:bg-slate-50"}`}><CheckCircle2 size={16} className={s.done?"text-emerald-600":"text-slate-300"}/><span className={s.done?"line-through":""}>{s.label}</span></Link>)}</div></section>
}
''', "function SetupChecklist")
print("DONE")
