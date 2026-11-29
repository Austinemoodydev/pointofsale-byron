export interface BusinessPreset {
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
