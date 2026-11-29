import pathlib, sys

def patch(path, old, new, marker):
    p = pathlib.Path(path)
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if marker in text:
        print("skip (already patched):", path)
        return
    if text.count(old) != 1:
        sys.exit(f"ANCHOR NOT FOUND/UNIQUE in {path}: {old[:60]!r} (count={text.count(old)})")
    text = text.replace(old, new)
    if crlf:
        text = text.replace("\n", "\r\n")
    p.write_bytes(text.encode("utf-8"))
    print("patched:", path)

patch(
    "businesses/models.py",
    "    logo_url = models.URLField(blank=True, null=True)\n",
    '''    logo_url = models.URLField(blank=True, null=True)

    BUSINESS_TYPES = [
        ("general_retail", "General retail shop"),
        ("supermarket", "Supermarket / minimart"),
        ("pharmacy", "Pharmacy / chemist"),
        ("restaurant", "Restaurant / cafe"),
        ("salon", "Salon / barber / services"),
        ("hardware", "Hardware / building supplies"),
        ("wholesale", "Wholesale / distribution"),
        ("fashion", "Fashion / boutique"),
        ("electronics", "Electronics / phones"),
        ("other", "Other"),
    ]
    business_type = models.CharField(
        max_length=30, choices=BUSINESS_TYPES, default="general_retail"
    )
''',
    "BUSINESS_TYPES",
)

patch(
    "businesses/serializers.py",
    '            "kra_pin",\n            "logo_url",\n        ]',
    '            "kra_pin",\n            "logo_url",\n            "business_type",\n        ]',
    '"business_type"',
)

patch(
    "frontend/app/lib/api.ts",
    "        logo_url: string | null;\n    };\n    business_settings: {",
    "        logo_url: string | null;\n        business_type?: string;\n    };\n    business_settings: {",
    "business_type?: string;",
)

pathlib.Path("frontend/app/lib/businessPresets.ts").write_text('''export interface BusinessPreset {
    key: string;
    label: string;
    receipt: { receipt_header: string; receipt_footer: string; paper_size: "58mm" | "80mm" | "a4" };
    tax: { tax_enabled: boolean; default_tax_rate: string; prices_include_tax: boolean; tax_name: string };
    cash: { require_open_shift: boolean; allow_negative_stock: boolean };
}

const vat = { tax_enabled: true, default_tax_rate: "16.00", prices_include_tax: true, tax_name: "VAT" };

export const BUSINESS_PRESETS: BusinessPreset[] = [
    { key: "general_retail", label: "General retail shop",
      receipt: { receipt_header: "", receipt_footer: "Thank you for shopping with us!", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "supermarket", label: "Supermarket / minimart",
      receipt: { receipt_header: "", receipt_footer: "Thank you. Karibu tena!", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "pharmacy", label: "Pharmacy / chemist",
      receipt: { receipt_header: "", receipt_footer: "Keep this receipt. Get well soon.", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "restaurant", label: "Restaurant / cafe",
      receipt: { receipt_header: "", receipt_footer: "Thank you for dining with us!", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: true } },
    { key: "salon", label: "Salon / barber / services",
      receipt: { receipt_header: "", receipt_footer: "Thank you. See you again!", paper_size: "58mm" },
      tax: vat, cash: { require_open_shift: false, allow_negative_stock: true } },
    { key: "hardware", label: "Hardware / building supplies",
      receipt: { receipt_header: "", receipt_footer: "Goods once sold are not returnable without a receipt.", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "wholesale", label: "Wholesale / distribution",
      receipt: { receipt_header: "", receipt_footer: "Thank you for your business.", paper_size: "a4" },
      tax: { ...vat, prices_include_tax: false }, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "fashion", label: "Fashion / boutique",
      receipt: { receipt_header: "", receipt_footer: "Exchange within 7 days with this receipt.", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "electronics", label: "Electronics / phones",
      receipt: { receipt_header: "", receipt_footer: "Keep this receipt for warranty claims.", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
    { key: "other", label: "Other",
      receipt: { receipt_header: "", receipt_footer: "Thank you for your business!", paper_size: "80mm" },
      tax: vat, cash: { require_open_shift: true, allow_negative_stock: false } },
];

export const getPreset = (key: string) => BUSINESS_PRESETS.find((p) => p.key === key);
''', encoding="utf-8")
print("wrote: frontend/app/lib/businessPresets.ts")

patch(
    "frontend/app/routes/settings.tsx",
    'import ModulePage from "../components/ModulePage";\n',
    'import ModulePage from "../components/ModulePage";\nimport { BUSINESS_PRESETS, getPreset } from "../lib/businessPresets";\n',
    "businessPresets",
)
patch(
    "frontend/app/routes/settings.tsx",
    "    const changeCash = (patch: Partial<typeof cash>) => setConfig({ ...config, cash_pos_settings: { ...cash, ...patch } });\n",
    '''    const changeCash = (patch: Partial<typeof cash>) => setConfig({ ...config, cash_pos_settings: { ...cash, ...patch } });
    const applyBusinessType = (type: string) => {
        const preset = getPreset(type);
        if (!preset || !window.confirm(`Apply recommended receipt, tax and POS defaults for ${preset.label}? Review them, then press Save.`)) {
            changeBusiness({ business_type: type });
            return;
        }
        setConfig({
            ...config,
            business: { ...business, business_type: type },
            receipt_settings: { ...receipt, ...preset.receipt },
            tax_settings: { ...tax, ...preset.tax },
            cash_pos_settings: { ...cash, ...preset.cash },
        });
    };
''',
    "applyBusinessType",
)
patch(
    "frontend/app/routes/settings.tsx",
    '                <Field label="Business Name">',
    '''                <Field label="Business Type"><select disabled={!canEdit} className={inputClass} value={business.business_type ?? "general_retail"} onChange={(e) => applyBusinessType(e.target.value)}>{BUSINESS_PRESETS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</select></Field>
                <Field label="Business Name">''',
    'label="Business Type"',
)
print("DONE")
