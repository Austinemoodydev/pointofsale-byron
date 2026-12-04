export interface Supplier {
    id: number;
    name: string;
    phone: string | null;
    email: string | null;
    address: string | null;
    tax_number: string | null;
    notes: string | null;
    is_active: boolean;
    total_purchases: string;
    total_payments: string;
    balance: string;
    created_at: string;
    updated_at: string;
}

export interface SupplierInput {
    name: string;
    phone?: string | null;
    email?: string | null;
    address?: string | null;
    tax_number?: string | null;
    notes?: string | null;
    is_active?: boolean;
}

export const supplierApi = {
    list: async (
        search?: string,
        active?: boolean,
    ): Promise<Supplier[]> => {
        const { data } = await api.get<Supplier[]>(
            "/suppliers/",
            {
                params: {
                    search: search?.trim() || undefined,
                    active:
                        active === undefined
                            ? undefined
                            : String(active),
                },
            },
        );

        return data;
    },

    get: async (supplierId: number): Promise<Supplier> => {
        const { data } = await api.get<Supplier>(
            `/suppliers/${supplierId}/`,
        );

        return data;
    },

    create: async (input: SupplierInput): Promise<Supplier> => {
        const { data } = await api.post<Supplier>(
            "/suppliers/",
            input,
        );

        return data;
    },

    update: async (
        supplierId: number,
        input: Partial<SupplierInput>,
    ): Promise<Supplier> => {
        const { data } = await api.patch<Supplier>(
            `/suppliers/${supplierId}/`,
            input,
        );

        return data;
    },
};

export interface PurchaseItem {
    id: number;
    product_name: string;
    product_sku: string;
    quantity: string;
    quantity_received: string;
    cost_price: string;
    tax_rate: string;
    tax_amount: string;
    total_amount: string;
}

export interface Purchase {
    id: number;
    purchase_number: string;
    supplier_id?: number;
    supplier_name: string;
    branch_name: string;
    status: "draft" | "pending_approval" | "approved" | "partially_received" | "received" | "invoiced" | "closed" | "cancelled";
    payment_status: string;
    payment_method: string | null;
    subtotal: string;
    tax_amount: string;
    total_amount: string;
    notes: string | null;
    purchase_date: string;
    updated_at: string;
    approved_at: string | null;
    sent_at: string | null;
    expected_delivery_date: string | null;
    items: PurchaseItem[];
}

export interface PurchaseInputItem {
    product_id: number;
    quantity: string;
    cost_price: string;
    tax_rate: string;
}

export interface PurchaseInput {
    supplier_id: number;
    notes?: string;
    items: PurchaseInputItem[];
}

export const purchaseApi = {
    list: async (): Promise<Purchase[]> => {
        const { data } = await api.get<Purchase[]>(
            "/suppliers/purchases/",
        );
        return data;
    },

    get: async (purchaseId: number): Promise<Purchase> => {
        const { data } = await api.get<Purchase>(
            `/suppliers/purchases/${purchaseId}/`,
        );
        return data;
    },

    create: async (input: PurchaseInput): Promise<Purchase> => {
        const { data } = await api.post<Purchase>(
            "/suppliers/purchases/",
            input,
        );
        return data;
    },

    receive: async (purchaseId: number): Promise<Purchase> => {
        const { data } = await api.post<Purchase>(
            `/suppliers/purchases/${purchaseId}/receive/`,
        );
        return data;
    },
    approve: async (purchaseId: number): Promise<Purchase> => (await api.post(`/suppliers/purchases/${purchaseId}/approve/`)).data,
    receivePartial: async (purchaseId: number, quantities: Record<string, string>, deliveryNoteNumber = "") => (await api.post(`/suppliers/purchases/${purchaseId}/grns/`, { quantities, delivery_note_number: deliveryNoteNumber })).data,
    grns: async (purchaseId: number): Promise<GoodsReceipt[]> => (await api.get(`/suppliers/purchases/${purchaseId}/grns/`)).data,
    downloadPdf: async (purchaseId: number): Promise<void> => { const blob = (await api.get(`/suppliers/purchases/${purchaseId}/document/`, { responseType: "blob" })).data; const url=URL.createObjectURL(blob); const a=document.createElement("a"); a.href=url; a.download="purchase-order.pdf"; a.click(); URL.revokeObjectURL(url); },
    send: async (purchaseId: number, message = "") => (await api.post(`/suppliers/purchases/${purchaseId}/document/`, { message })).data,
};

export interface GoodsReceipt { id:number;purchase:number;grn_number:string;status:string;delivery_note_number:string;received_at:string;items:{id:number;purchase_item:number;product_name:string;quantity:string}[]; }
export interface SupplierInvoice { id:number;supplier:number;supplier_name:string;purchase:number;purchase_number:string;invoice_number:string;invoice_date:string;due_date:string|null;subtotal:string;tax_amount:string;total_amount:string;amount_paid:string;status:string;attachment:string|null; }
export interface ProcurementInsights { supplier_ageing:Record<string,string>;supplier_performance:{supplier:number;supplier_name:string;orders:number;received:number;fulfilment_rate:number;total_spend:string}[];purchase_price_history:{product_id:number;product__name:string;purchase__supplier__name:string;cost_price:string;purchase__purchase_date:string}[]; }

export const procurementApi = {
    invoices: async (): Promise<SupplierInvoice[]> => (await api.get("/suppliers/supplier-invoices/")).data,
    createInvoice: async (input: FormData): Promise<SupplierInvoice> => (await api.post("/suppliers/supplier-invoices/", input, { headers:{"Content-Type":"multipart/form-data"} })).data,
    approveInvoice: async (id:number): Promise<SupplierInvoice> => (await api.post(`/suppliers/supplier-invoices/${id}/approve/`)).data,
    insights: async (): Promise<ProcurementInsights> => (await api.get("/suppliers/procurement/insights/")).data,
    reorderToPO: async (supplier:number): Promise<Purchase> => (await api.post("/suppliers/procurement/reorder-to-po/", {supplier})).data,
    allocatePayment: async (payment:number, invoice:number, amount:string) => (await api.post(`/suppliers/payments/${payment}/allocate/`, {invoice,amount})).data,
};

export interface AccountingAccount { id: number; code: string; name: string; account_type: "asset" | "liability" | "equity" | "revenue" | "expense"; parent: number | null; parent_name: string | null; is_active: boolean; is_system: boolean; created_at: string; updated_at: string; }
export interface JournalLine { id: number; account: number; account_code: string; account_name: string; description: string | null; debit: string; credit: string; }
export interface JournalEntry { id: number; entry_number: string; entry_date: string; source_type: string; source_reference: string | null; description: string | null; status: "draft" | "posted" | "cancelled"; total_debit: string; total_credit: string; created_by_name: string | null; posted_by_name: string | null; posted_at: string | null; reversed_from: number | null; reversed_from_number: string | null; reversal_reason: string; is_reversed: boolean; created_at: string; lines: JournalLine[]; }
export interface TrialBalanceRow { account_id: number; code: string; name: string; account_type: string; opening_debit: string; opening_credit: string; period_debit: string; period_credit: string; closing_debit: string; closing_credit: string; }
export interface TrialBalance { rows: TrialBalanceRow[]; totals: Record<"opening_debit" | "opening_credit" | "period_debit" | "period_credit" | "closing_debit" | "closing_credit", string>; }
export interface AccountsReceivableReport { summary: { total_outstanding: string; total_overdue: string; customer_count: number }; aging: { current: string; "1_30": string; "31_60": string; "61_90": string; "90_plus": string }; rows: { customer_id: number; customer_name: string; phone: string | null; outstanding: string; overdue: string; oldest_due_date: string | null; days_overdue: number }[]; }
export interface AccountsPayableReport { summary: { total_outstanding: string; supplier_count: number }; rows: { supplier_id: number; supplier_name: string; phone: string | null; purchase_total: string; payments: string; returns: string; outstanding: string }[]; }
export interface CashFlowReport { operating: { inflow: string; outflow: string; net: string }; investing: { inflow: string; outflow: string; net: string }; financing: { inflow: string; outflow: string; net: string }; net_cash_change: string; transactions: { date: string; journal_number: string; account_code: string; account_name: string; source_type: string; category: string; description: string; inflow: string; outflow: string }[]; }
export interface VATReport { summary: { output_vat: string; input_vat: string; net_vat_payable: string; position: "payable" | "credit" | "nil" }; output_transactions: VATTransaction[]; input_transactions: VATTransaction[]; }
export interface VATTransaction { date: string; journal_number: string; source_reference: string | null; description: string; debit: string; credit: string; }
export interface SalesOverviewReport { summary: { total_sales: string; transaction_count: number; average_sale: string; total_tax: string; total_discount: string; cash_sales: string; mpesa_sales: string; bank_sales: string; credit_sales: string }; payment_breakdown: { payment_method: string; total: string; transaction_count: number }[]; daily_sales: { date: string; total_sales: string; transaction_count: number; tax: string; discount: string }[]; }
export interface ProductPerformanceRow { product_id: number; product_name: string; sku: string; category_id: number | null; category_name: string | null; quantity_sold: string; revenue: string; estimated_cost: string; gross_profit: string; gross_margin: string; }
export interface CategoryPerformanceRow { category_id: number | null; category_name: string; quantity_sold: string; revenue: string; estimated_cost: string; gross_profit: string; gross_margin: string; }
export interface ProductSalesPerformanceReport { summary: { total_products_sold: number; total_quantity_sold: string; total_revenue: string; estimated_cost: string; gross_profit: string; gross_margin: string }; best_sellers: ProductPerformanceRow[]; low_performers: ProductPerformanceRow[]; products: ProductPerformanceRow[]; categories: CategoryPerformanceRow[]; }
export interface CashierPerformanceRow { cashier_id: number; cashier_name: string; username: string; transaction_count: number; total_sales: string; average_basket: string; total_tax: string; total_discount: string; }
export interface SalespersonPerformanceRow { salesperson_id: number; salesperson_name: string; username: string; sales_count: number; total_sales: string; average_sale: string; commission_earned: string; average_commission_rate: string; }
export interface StaffSalesPerformanceReport { summary: { total_sales: string; total_transactions: number; average_basket: string; cashier_count: number; salesperson_count: number; total_commission_earned: string; top_cashier: CashierPerformanceRow | null; top_salesperson: SalespersonPerformanceRow | null }; cashiers: CashierPerformanceRow[]; salespersons: SalespersonPerformanceRow[]; }
export interface ReturnProductPerformanceRow { product_id: number; product_name: string; sku: string; quantity_returned: string; refund_amount: string; return_count: number; }
export interface RefundMethodRow { payment_method: string; refund_count: number; total_amount: string; }
export interface ReturnReasonRow { reason: string; return_count: number; refunded: string; }
export interface ReturnProcessorRow { user_id: number; name: string; username: string; return_count: number; refunded: string; }
export interface ReturnDetailRow { return_id: number; return_number: string; sale_id: number; sale_number: string; reason: string; refund_total: string; returned_by: string; status: string; created_at: string; completed_at: string | null; }
export interface ReturnsRefundsReport { summary: { total_returns: number; total_refunded: string; average_refund: string; return_rate: string; returned_quantity: string; sales_count: number }; refund_methods: RefundMethodRow[]; returned_products: ReturnProductPerformanceRow[]; reasons: ReturnReasonRow[]; processors: ReturnProcessorRow[]; returns: ReturnDetailRow[]; }
export type InventoryStockStatus = "healthy" | "low_stock" | "out_of_stock";
export interface InventoryStockRow { product_id: number; product_name: string; sku: string; category: string | null; brand: string | null; unit: string | null; quantity: string; cost_price: string; stock_value: string; reorder_level: string; reorder_quantity: string; status: InventoryStockStatus; }
export interface InventoryOverviewReport { summary: { tracked_products: number; total_quantity: string; stock_value: string; low_stock_count: number; out_of_stock_count: number; healthy_stock_count: number; reorder_count: number }; low_stock: InventoryStockRow[]; out_of_stock: InventoryStockRow[]; reorder_suggestions: InventoryStockRow[]; products: InventoryStockRow[]; }
export interface InventoryMovementRow { id:number; product_id:number; product_name:string; sku:string; branch:string|null; transaction_type:string; quantity:string; reference:string; notes:string; created_by:string|null; created_at:string; }
export interface InventoryMovementTypeRow { transaction_type:string; transaction_count:number; net_quantity:string; }
export interface DamagedProductRow { product_id:number; product_name:string; sku:string; quantity:string; value:string; }
export interface WarehouseInventoryRow { warehouse_id:number; warehouse_name:string; product_count:number; quantity:string; stock_value:string; }
export interface ExpiryInventoryRow { product_id:number; product_name:string; sku:string; expiry_date:string; days_remaining:number; status:"valid"|"expiring_soon"|"expired"; }
export interface InventoryMovementReport { summary:{total_transactions:number;stock_in:string;stock_out:string;damaged_quantity:string;damaged_value:string};capabilities:{warehouse_reporting:boolean;expiry_reporting:boolean};movement_types:InventoryMovementTypeRow[];movements:InventoryMovementRow[];damaged_products:DamagedProductRow[];warehouses:WarehouseInventoryRow[];expiry:ExpiryInventoryRow[]; }
export interface SupplierPurchasePerformanceRow { supplier_id:number;supplier_name:string;phone:string;purchase_count:number;purchase_total:string;payments:string;returns:string;refunds:string;outstanding:string; }
export interface PurchaseTrendRow { date:string;purchase_count:number;total:string; }
export interface SupplierPaymentMethodRow { payment_method:string;payment_count:number;total:string; }
export interface RecentPurchaseReportRow { purchase_id:number;purchase_number:string;supplier_id:number;supplier_name:string;branch:string|null;status:string;payment_status:string;subtotal:string;tax_amount:string;total_amount:string;purchase_date:string; }
export interface PurchaseSupplierReport { summary:{purchase_count:number;purchase_subtotal:string;purchase_tax:string;purchase_total:string;supplier_payments:string;purchase_returns:string;supplier_refunds:string;outstanding_payable:string};ap_reconciliation:{account_found:boolean;operational_ap:string;accounting_ap:string;difference:string;reconciled:boolean};top_suppliers:SupplierPurchasePerformanceRow[];suppliers:SupplierPurchasePerformanceRow[];purchase_trend:PurchaseTrendRow[];payment_methods:SupplierPaymentMethodRow[];recent_purchases:RecentPurchaseReportRow[]; }
export interface CreditAgingBuckets { current:string;days_1_30:string;days_31_60:string;days_61_90:string;days_90_plus:string; }
export interface CustomerCreditReportRow { customer_id:number;customer_name:string;phone:string;allow_credit:boolean;credit_limit:string;outstanding:string;overdue:string;available_credit:string;credit_utilization:string;sales_count:number;sales_total:string;repayments:string;oldest_due_date:string|null;aging:CreditAgingBuckets; }
export interface CustomerRepaymentMethodRow { payment_method:string;transaction_count:number;total:string; }
export interface CustomerCreditReport { summary:{customer_sales:string;sales_count:number;repayments:string;repayment_count:number;outstanding_ar:string;overdue_ar:string;customers_with_debt:number;overdue_customers:number;total_credit_limit:string;credit_utilization:string;as_of_date:string};aging:CreditAgingBuckets;ar_reconciliation:{account_found:boolean;operational_ar:string;accounting_ar:string;difference:string;reconciled:boolean};capabilities:{debt_branch_field:boolean;repayment_payment_method:boolean};top_customers:CustomerCreditReportRow[];overdue_customers:CustomerCreditReportRow[];customers:CustomerCreditReportRow[];repayment_methods:CustomerRepaymentMethodRow[]; }
export interface ProfitabilityProductRow { product_id:number;product_name:string;sku:string;category:string;quantity:string;gross_revenue:string;returns:string;net_revenue:string;estimated_cogs:string;gross_profit:string;margin:string; }
export interface ProfitabilityCategoryRow { category:string;quantity:string;revenue:string;estimated_cogs:string;gross_profit:string;margin:string; }
export interface ProfitabilityBranchRow { branch:string;revenue:string;estimated_cogs:string;gross_profit:string;margin:string; }
export interface ProfitabilityReport { summary:{gross_sales:string;discounts:string;returns:string;net_sales:string;sales_tax:string;invoice_total:string;estimated_cogs:string;estimated_gross_profit:string;estimated_margin:string};ledger:{sales_revenue:string;sales_returns:string;net_sales:string;cogs:string;gross_profit:string;gross_margin:string};reconciliation:{revenue_account_found:boolean;cogs_account_found:boolean;returns_account_found:boolean;revenue_difference:string;cogs_difference:string;gross_profit_difference:string};top_products:ProfitabilityProductRow[];low_margin_products:ProfitabilityProductRow[];products:ProfitabilityProductRow[];categories:ProfitabilityCategoryRow[];branches:ProfitabilityBranchRow[]; }
export interface ExecutiveBusinessReport { summary:{net_sales:string;gross_profit:string;gross_margin:string;purchases:string;accounts_receivable:string;overdue_receivables:string;accounts_payable:string;inventory_value:string;returns:string;average_sale:string;working_capital_exposure:string;return_rate:string;overdue_ar_rate:string};health:{score:number;status:"healthy"|"watch"|"attention";alerts:string[]};reconciliation:{accounts_receivable:boolean;accounts_payable:boolean;profitability:boolean};leaders:{top_customer:{customer_id:number;customer_name:string;sales_total:string;outstanding:string}|null;top_supplier:{supplier_id:number;supplier_name:string;purchase_total:string;outstanding:string}|null;top_product:{product_id:number;product_name:string;revenue:string;gross_profit:string;margin:string}|null};profitability:{summary:ProfitabilityReport["summary"];ledger:ProfitabilityReport["ledger"];branches:ProfitabilityReport["branches"];categories:ProfitabilityReport["categories"]}; }
export type ReportPresetType = "executive"|"sales"|"products"|"staff"|"returns"|"inventory"|"purchases"|"customers"|"profitability";
export type ReportDateRangeType = "custom"|"today"|"yesterday"|"this_week"|"this_month"|"last_month"|"this_year"|"all_time";
export interface ReportPreset { id:number;name:string;report_type:ReportPresetType;report_type_display:string;date_range_type:ReportDateRangeType;date_range_display:string;date_from:string|null;date_to:string|null;branch:number|null;branch_name:string|null;is_default:boolean;created_at:string;updated_at:string; }
export interface ReportPresetInput { name:string;report_type:ReportPresetType;date_range_type:ReportDateRangeType;date_from?:string|null;date_to?:string|null;branch?:number|null;is_default?:boolean; }
export interface AppliedReportPreset { id:number;name:string;report_type:ReportPresetType;date_range_type:ReportDateRangeType;date_from:string|null;date_to:string|null;branch:number|null;branch_name:string|null;is_default:boolean; }
export type ReportScheduleFrequency = "daily"|"weekly"|"monthly";
export type ReportExportFormat = "pdf"|"xlsx"|"csv";
export interface ReportSchedule { id:number;name:string;report_type:ReportPresetType;preset:number|null;preset_name:string|null;branch:number|null;branch_name:string|null;frequency:ReportScheduleFrequency;frequency_display:string;run_time:string;weekday:number|null;weekday_display:string|null;day_of_month:number|null;export_format:ReportExportFormat;export_format_display:string;is_active:boolean;last_run_at:string|null;next_run_at:string|null;created_at:string;updated_at:string; }
export interface ReportScheduleInput { name:string;report_type:ReportPresetType;preset:number|null;branch:number|null;frequency:ReportScheduleFrequency;run_time:string;weekday:number|null;day_of_month:number|null;export_format:ReportExportFormat;is_active:boolean; }
export interface ReportScheduleRun { id:number;schedule:number;schedule_name:string;branch:number|null;branch_name:string|null;status:"running"|"success"|"failed"|"skipped";report_type:ReportPresetType;export_format:ReportExportFormat;date_from:string|null;date_to:string|null;file_url:string|null;error_message:string;started_at:string;finished_at:string|null; }
export interface ReportScheduleRunResult { executed:boolean;status?:string;reason?:string;run_id?:number;file?:string|null;error?:string;next_run_at?:string|null; }
export interface ReportScheduleRecipient { id:number;schedule:number;name:string;email:string;is_active:boolean;created_at:string;updated_at:string; }
export interface ReportScheduleRecipientInput { schedule:number;name:string;email:string;is_active:boolean; }
export type ReportDeliveryStatus="pending"|"sending"|"sent"|"failed"|"skipped";
export interface ReportDelivery { id:number;schedule:number|null;schedule_name:string|null;run:number;run_status:string;report_type:ReportPresetType;export_format:ReportExportFormat;recipient:number|null;recipient_name:string;recipient_email:string;status:ReportDeliveryStatus;subject:string;attempt_count:number;error_message:string;sent_at:string|null;created_at:string;updated_at:string;file_url:string|null; }
export interface ReportDeliveryResult { delivered:boolean;reason?:string;run_id?:number;sent?:number;failed?:number;total?:number;delivery_ids?:number[]; }
export interface ReportDeliveryRetryResult { retried:boolean;status?:string;reason?:string;delivery_id?:number;error?:string; }
export interface ReportCapability { view:boolean;export:boolean;schedule:boolean;deliver:boolean; }
export interface ReportAccess { role:string;reports:Record<ReportPresetType,ReportCapability>;can_view_audit:boolean; }
export type ReportAuditAction="view"|"export"|"preset_create"|"preset_update"|"preset_delete"|"preset_apply"|"schedule_create"|"schedule_update"|"schedule_delete"|"schedule_toggle"|"schedule_run"|"scheduled_run"|"recipient_create"|"recipient_update"|"recipient_delete"|"recipient_toggle"|"delivery_send"|"delivery_retry"|"automatic_delivery"|"download";
export interface ReportAuditLog { id:number;user:number|null;user_name:string;branch:number|null;branch_name:string|null;action:ReportAuditAction;action_display:string;report_type:string;object_type:string;object_id:number|null;ip_address:string|null;user_agent:string;metadata:Record<string,unknown>;created_at:string; }
const reportParams=(dateFrom?:string,dateTo?:string,branchId?:number|null)=>{const p=new URLSearchParams();if(dateFrom)p.set("date_from",dateFrom);if(dateTo)p.set("date_to",dateTo);if(branchId)p.set("branch_id",String(branchId));return p};
export const reportApi = {
    salesOverview: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<SalesOverviewReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/sales/overview/${p.size?`?${p}`:""}`)).data},
    productPerformance: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<ProductSalesPerformanceReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/sales/products/${p.size?`?${p}`:""}`)).data},
    staffPerformance: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<StaffSalesPerformanceReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/sales/staff-performance/${p.size?`?${p}`:""}`)).data},
    returnsRefunds: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<ReturnsRefundsReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/sales/returns/${p.size?`?${p}`:""}`)).data},
    inventoryOverview: async (branchId?:number|null):Promise<InventoryOverviewReport> => {const p=reportParams(undefined,undefined,branchId);return(await api.get(`/reports/inventory/overview/${p.size?`?${p}`:""}`)).data},
    inventoryMovements: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<InventoryMovementReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/inventory/movements/${p.size?`?${p}`:""}`)).data},
    purchaseSupplier: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<PurchaseSupplierReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/purchases/overview/${p.size?`?${p}`:""}`)).data},
    customerCredit: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<CustomerCreditReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/customers/credit/${p.size?`?${p}`:""}`)).data},
    profitability: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<ProfitabilityReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/profitability/${p.size?`?${p}`:""}`)).data},
    executive: async (dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<ExecutiveBusinessReport> => {const p=reportParams(dateFrom,dateTo,branchId);return(await api.get(`/reports/executive/${p.size?`?${p}`:""}`)).data},
    downloadExecutive: async (format:"pdf"|"xlsx"|"csv",dateFrom?:string,dateTo?:string,branchId?:number|null):Promise<Blob> => {const p=reportParams(dateFrom,dateTo,branchId);p.set("format",format);return(await api.get(`/reports/executive/export/?${p}`,{responseType:"blob"})).data},
    presets: async (reportType?:ReportPresetType):Promise<ReportPreset[]> => (await api.get("/reports/presets/",{params:{report_type:reportType}})).data,
    createPreset: async (payload:ReportPresetInput):Promise<ReportPreset> => (await api.post("/reports/presets/",payload)).data,
    updatePreset: async (id:number,payload:Partial<ReportPresetInput>):Promise<ReportPreset> => (await api.patch(`/reports/presets/${id}/`,payload)).data,
    deletePreset: async (id:number):Promise<void> => {await api.delete(`/reports/presets/${id}/`)},
    applyPreset: async (id:number):Promise<AppliedReportPreset> => (await api.get(`/reports/presets/${id}/apply/`)).data,
    schedules: async (reportType?:ReportPresetType):Promise<ReportSchedule[]> => (await api.get("/reports/schedules/",{params:{report_type:reportType}})).data,
    createSchedule: async (payload:ReportScheduleInput):Promise<ReportSchedule> => (await api.post("/reports/schedules/",payload)).data,
    updateSchedule: async (id:number,payload:Partial<ReportScheduleInput>):Promise<ReportSchedule> => (await api.patch(`/reports/schedules/${id}/`,payload)).data,
    deleteSchedule: async (id:number):Promise<void> => {await api.delete(`/reports/schedules/${id}/`)},
    toggleSchedule: async (id:number):Promise<{id:number;is_active:boolean;next_run_at:string|null}> => (await api.post(`/reports/schedules/${id}/toggle/`)).data,
    runScheduleNow: async (id:number):Promise<ReportScheduleRunResult> => (await api.post(`/reports/schedules/${id}/run/`)).data,
    scheduleRuns: async (scheduleId?:number):Promise<ReportScheduleRun[]> => (await api.get("/reports/schedules/runs/",{params:{schedule:scheduleId}})).data,
    scheduleRecipients: async (scheduleId?:number):Promise<ReportScheduleRecipient[]> => (await api.get("/reports/schedule-recipients/",{params:{schedule:scheduleId}})).data,
    createScheduleRecipient: async (payload:ReportScheduleRecipientInput):Promise<ReportScheduleRecipient> => (await api.post("/reports/schedule-recipients/",payload)).data,
    updateScheduleRecipient: async (id:number,payload:Partial<ReportScheduleRecipientInput>):Promise<ReportScheduleRecipient> => (await api.patch(`/reports/schedule-recipients/${id}/`,payload)).data,
    deleteScheduleRecipient: async (id:number):Promise<void> => {await api.delete(`/reports/schedule-recipients/${id}/`)},
    toggleScheduleRecipient: async (id:number):Promise<{id:number;is_active:boolean}> => (await api.post(`/reports/schedule-recipients/${id}/toggle/`)).data,
    reportDeliveries: async (options?:{schedule?:number;run?:number;status?:ReportDeliveryStatus;email?:string}):Promise<ReportDelivery[]> => (await api.get("/reports/deliveries/",{params:options})).data,
    deliverReportRun: async (runId:number):Promise<ReportDeliveryResult> => (await api.post(`/reports/schedule-runs/${runId}/deliver/`)).data,
    retryReportDelivery: async (deliveryId:number):Promise<ReportDeliveryRetryResult> => (await api.post(`/reports/deliveries/${deliveryId}/retry/`)).data,
    access: async ():Promise<ReportAccess> => (await api.get("/reports/access/")).data,
    auditLogs: async (options?:{action?:ReportAuditAction;reportType?:string;branch?:number;user?:number}):Promise<ReportAuditLog[]> => (await api.get("/reports/audit-logs/",{params:{action:options?.action,report_type:options?.reportType,branch:options?.branch,user:options?.user}})).data,
    downloadScheduledRun: async (runId:number):Promise<void> => {const response=await api.get(`/reports/schedule-runs/${runId}/download/`,{responseType:"blob"});const disposition=response.headers["content-disposition"] as string|undefined;const match=disposition?.match(/filename="?([^";]+)"?/);const filename=match?.[1]??`dukaos-report-${runId}`;const url=window.URL.createObjectURL(response.data);const link=document.createElement("a");link.href=url;link.download=filename;document.body.appendChild(link);link.click();link.remove();window.URL.revokeObjectURL(url)},
};
export interface GeneralLedger { account: { id: number; code: string; name: string; account_type: string; normal_balance: string }; opening: { debit: string; credit: string; balance: string }; period: { debit: string; credit: string }; closing_balance: string; transactions: { journal_id: number; entry_number: string; entry_date: string; source_type: string; source_reference: string | null; description: string; debit: string; credit: string; running_balance: string }[]; }
export interface FinancialAccount { account_id: number; code: string; name: string; amount: string; }
export interface ProfitLoss { revenue: { accounts: FinancialAccount[]; total: string }; expenses: { accounts: FinancialAccount[]; total: string }; net_profit: string; }
export interface BalanceSheet { assets: { accounts: FinancialAccount[]; total: string }; liabilities: { accounts: FinancialAccount[]; total: string }; equity: { accounts: FinancialAccount[]; base_total: string; current_earnings: string; total: string }; total_liabilities_and_equity: string; difference: string; is_balanced: boolean; }

export interface FinancialYear {id:number;name:string;start_date:string;end_date:string;status:"open"|"closed";}
export interface AccountingPeriod {id:number;financial_year:number;name:string;start_date:string;end_date:string;status:"open"|"locked"|"closed";locked_at:string|null;closed_at:string|null;}
export interface AccountingPolicy {id:number;method:"weighted_average"|"fifo";loyalty_treatment:"contra_revenue"|"deferred_revenue";effective_date:string;updated_at:string;}
export const accountingApi = {
    accountsReceivable: async (asOfDate?: string): Promise<AccountsReceivableReport> => (await api.get(`/accounting/reports/accounts-receivable/${asOfDate ? `?as_of_date=${encodeURIComponent(asOfDate)}` : ""}`)).data,
    accountsPayable: async (asOfDate?: string): Promise<AccountsPayableReport> => (await api.get(`/accounting/reports/accounts-payable/${asOfDate ? `?as_of_date=${encodeURIComponent(asOfDate)}` : ""}`)).data,
    cashFlow: async (dateFrom?: string, dateTo?: string): Promise<CashFlowReport> => { const p = new URLSearchParams(); if (dateFrom) p.set("date_from", dateFrom); if (dateTo) p.set("date_to", dateTo); return (await api.get(`/accounting/reports/cash-flow/${p.size ? `?${p}` : ""}`)).data; },
    vatReport: async (dateFrom?: string, dateTo?: string): Promise<VATReport> => { const p = new URLSearchParams(); if (dateFrom) p.set("date_from", dateFrom); if (dateTo) p.set("date_to", dateTo); return (await api.get(`/accounting/reports/vat/${p.size ? `?${p}` : ""}`)).data; },
    accounts: async (): Promise<AccountingAccount[]> => (await api.get("/accounting/accounts/")).data,
    createDefaults: async (): Promise<AccountingAccount[]> => (await api.post("/accounting/accounts/create-defaults/")).data,
    journals: async (): Promise<JournalEntry[]> => (await api.get("/accounting/journals/")).data,
    postJournal: async (journalId: number): Promise<JournalEntry> => (await api.post(`/accounting/journals/${journalId}/post/`)).data,
    reverseJournal: async (journalId: number, input: { reason: string; reversal_date?: string }): Promise<JournalEntry> => (await api.post(`/accounting/journals/${journalId}/reverse/`, input)).data,
    trialBalance: async (dateFrom?: string, dateTo?: string): Promise<TrialBalance> => (await api.get("/accounting/reports/trial-balance/", { params: { date_from: dateFrom, date_to: dateTo } })).data,
    generalLedger: async (accountId: number, dateFrom?: string, dateTo?: string): Promise<GeneralLedger> => (await api.get(`/accounting/reports/general-ledger/${accountId}/`, { params: { date_from: dateFrom, date_to: dateTo } })).data,
    profitLoss: async (dateFrom?: string, dateTo?: string): Promise<ProfitLoss> => (await api.get("/accounting/reports/profit-loss/", { params: { date_from: dateFrom, date_to: dateTo } })).data,
    balanceSheet: async (asOfDate?: string): Promise<BalanceSheet> => (await api.get("/accounting/reports/balance-sheet/", { params: { as_of_date: asOfDate } })).data,
    resources: async <T>(resource:string):Promise<T[]> => (await api.get(`/accounting/operations/${resource}/`)).data,
    createResource: async <T>(resource:string,input:Record<string,unknown>):Promise<T> => (await api.post(`/accounting/operations/${resource}/`,input)).data,
    periodAction: async (id:number,action:"lock"|"close"|"reopen"):Promise<AccountingPeriod> => (await api.post(`/accounting/operations/periods/${id}/action/`,{action})).data,
    yearAction: async (id:number,action:"generate_periods"|"close") => (await api.post(`/accounting/operations/financial-years/${id}/action/`,{action})).data,
    policy: async ():Promise<AccountingPolicy> => (await api.get("/accounting/operations/policy/")).data,
    savePolicy: async (input:Partial<AccountingPolicy>):Promise<AccountingPolicy> => (await api.put("/accounting/operations/policy/",input)).data,
    runDepreciation: async (date:string) => (await api.post("/accounting/operations/depreciation/run/",{date})).data,
    branchProfitLoss: async (dateFrom?:string,dateTo?:string) => (await api.get("/accounting/reports/profit-loss-by-branch/",{params:{date_from:dateFrom,date_to:dateTo}})).data,
};

// app/lib/api.ts
import axios, {
    type AxiosError,
    type InternalAxiosRequestConfig,
} from "axios";
import type { OfflineQueuedSale } from "./offline-db";

const BASE_URL =
    import.meta.env.VITE_API_BASE_URL ||
    "http://127.0.0.1:8000/api/v1";
const ACCESS_TOKEN_KEY = "dukaos_access_token";
const REFRESH_TOKEN_KEY = "dukaos_refresh_token";

export const tokenStorage = {
    getAccess: () => localStorage.getItem(ACCESS_TOKEN_KEY),
    getRefresh: () => localStorage.getItem(REFRESH_TOKEN_KEY),
    setTokens: (access: string, refresh: string) => {
        localStorage.setItem(ACCESS_TOKEN_KEY, access);
        localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
    },
    setAccess: (access: string) => {
        localStorage.setItem(ACCESS_TOKEN_KEY, access);
    },
    clear: () => {
        localStorage.removeItem(ACCESS_TOKEN_KEY);
        localStorage.removeItem(REFRESH_TOKEN_KEY);
        localStorage.removeItem("dukaos-pos-user");
    },
};

export const api = axios.create({
    baseURL: BASE_URL,
    headers: { "Content-Type": "application/json" },
});

// Attach access token to every request
api.interceptors.request.use((config) => {
    const token = tokenStorage.getAccess();
    if (token && config.headers) {
        config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
});

// Queue requests while a refresh is in flight so we don't fire
// multiple refresh calls at once
let isRefreshing = false;
let pendingQueue: {
    resolve: (token: string) => void;
    reject: (err: unknown) => void;
}[] = [];

function flushQueue(error: unknown, token: string | null) {
    pendingQueue.forEach(({ resolve, reject }) => {
        if (error || !token) {
            reject(error);
        } else {
            resolve(token);
        }
    });
    pendingQueue = [];
}

interface RetriableConfig extends InternalAxiosRequestConfig {
    _retry?: boolean;
}

api.interceptors.response.use(
    (response) => response,
    async (error: AxiosError) => {
        const originalRequest = error.config as RetriableConfig;

        if (error.response?.status !== 401 || !originalRequest || originalRequest._retry) {
            return Promise.reject(error);
        }

        // Don't try to refresh on the auth endpoints themselves
        if (originalRequest.url?.includes("/auth/login") ||
            originalRequest.url?.includes("/auth/refresh")) {
            tokenStorage.clear();
            return Promise.reject(error);
        }

        const refreshToken = tokenStorage.getRefresh();
        if (!refreshToken) {
            tokenStorage.clear();

            if (typeof window !== "undefined") {
                window.dispatchEvent(
                    new Event("dukaos:session-expired"),
                );
            }

            return Promise.reject(error);
        }

        if (isRefreshing) {
            return new Promise((resolve, reject) => {
                pendingQueue.push({
                    resolve: (token: string) => {
                        originalRequest.headers.Authorization = `Bearer ${token}`;
                        resolve(api(originalRequest));
                    },
                    reject,
                });
            });
        }

        originalRequest._retry = true;
        isRefreshing = true;

        try {
            const { data } = await axios.post(`${BASE_URL}/auth/refresh/`, {
                refresh: refreshToken,
            });
            const newAccess: string = data.access;
            tokenStorage.setAccess(newAccess);
            flushQueue(null, newAccess);
            originalRequest.headers.Authorization = `Bearer ${newAccess}`;
            return api(originalRequest);
        } catch (refreshError) {
            flushQueue(refreshError, null);
            tokenStorage.clear();

            if (typeof window !== "undefined") {
                window.dispatchEvent(
                    new Event("dukaos:session-expired"),
                );
            }

            return Promise.reject(refreshError);
        } finally {
            isRefreshing = false;
        }
    }
);

// ---- Auth endpoints ----

export interface LoginPayload {
    username: string;
    password: string;
}

export interface LoginResponse {
    access: string;
    refresh: string;
}

export interface RegisterPayload {
    first_name: string;
    last_name?: string;
    phone: string;
    password: string;
    business_name: string;
    town?: string;
    county?: string;
    accept_terms: boolean;
}

export interface CurrentUser {
    id: number;
    username: string;
    first_name: string;
    last_name: string;
    phone: string;
    role: string;
    business_id: number | null;
    branch_id: number | null;
    is_superuser: boolean;
    can_apply_discount: boolean;
    discount_unlimited: boolean;
    max_discount_percentage: string;
    onboarding_completed: boolean;
    permissions: Record<string, boolean>;
}

export interface PlatformTenant { id:number; name:string; trading_name:string|null; email:string|null; phone:string; is_active:boolean; created_at:string; branches:number; users:number; active_users:number; status:"trial"|"active"|"past_due"|"suspended"; plan_name:string; trial_ends_at:string|null; subscription_ends_at:string|null; suspension_reason:string; internal_note:string; }
export interface TenantBillingStatus {
    status: "trial" | "active" | "past_due" | "suspended";
    trial_started_at: string | null;
    trial_ends_at: string | null;
    setup_fee_paid_at: string | null;
    subscription_ends_at: string | null;
    grace_ends_at: string | null;
    setup_fee: string;
    monthly_service_fee: string;
    activation_fee_due: boolean;
    pending_payment: { id: number; purpose: "activation" | "renewal"; amount: string; status: "pending"; created_at: string } | null;
}
export interface PlatformUser { id:number; name:string; username:string; phone:string|null; role:string; business_id:number; business_name:string; branch_name:string|null; is_active:boolean; last_login:string|null; created_at:string; }
export interface PlatformAudit { id:number; action:string; actor:string; business_id:number|null; business_name:string|null; target_user:string|null; reason:string; metadata:Record<string,unknown>; ip_address:string|null; created_at:string; }
export interface PlatformDashboard { businesses:number; active_businesses:number; users:number; active_users:number; active_sessions:number; subscriptions:Record<string,number>; recent_audit:PlatformAudit[]; }

export const platformApi = {
    dashboard: async ():Promise<PlatformDashboard> => (await api.get("/platform/dashboard/")).data,
    tenants: async (search=""):Promise<PlatformTenant[]> => (await api.get("/platform/tenants/",{params:{search}})).data,
    createTenant: async (input: { business_name: string; owner_first_name: string; owner_last_name: string; phone: string; email: string; town: string; plan_name: string; temporary_password: string }): Promise<PlatformTenant & { owner: PlatformUser }> => (await api.post("/platform/tenants/", input)).data,
    tenant: async (id:number):Promise<PlatformTenant & {users_detail:PlatformUser[]}> => (await api.get(`/platform/tenants/${id}/`)).data,
    updateTenant: async (id:number,input:Partial<Pick<PlatformTenant,"plan_name"|"trial_ends_at"|"subscription_ends_at"|"internal_note">>):Promise<PlatformTenant> => (await api.patch(`/platform/tenants/${id}/`,input)).data,
    tenantAction: async (id:number,action:"activate"|"suspend"|"mark_past_due",reason=""):Promise<PlatformTenant> => (await api.post(`/platform/tenants/${id}/status/`,{action,reason})).data,
    users: async (search="",businessId?:number):Promise<PlatformUser[]> => (await api.get("/platform/users/",{params:{search,business_id:businessId}})).data,
    userAction: async (id:number,action:"activate"|"deactivate"|"revoke_sessions",reason=""):Promise<PlatformUser> => (await api.post(`/platform/users/${id}/action/`,{action,reason})).data,
    audit: async (businessId?:number):Promise<PlatformAudit[]> => (await api.get("/platform/audit/",{params:{business_id:businessId}})).data,
};

export const tenantBillingApi = {
    status: async (): Promise<TenantBillingStatus> =>
        (await api.get("/billing/status/")).data,
    startStk: async (purpose: "activation" | "renewal", phone_number: string): Promise<{ id: number; purpose: string; amount: string; status: string; customer_message: string }> =>
        (await api.post("/billing/stk/", { purpose, phone_number })).data,
};

export interface Salesperson {
    id: number;
    first_name: string;
    last_name: string;
    username: string;
    role: string;
    commission_rate: string;
    phone: string;
    branch: number;
    branch_name: string;
    is_active: boolean;
    can_apply_discount: boolean;
    max_discount_percentage: string;
    permissions: Record<string, boolean>;
    last_login: string | null;
    created_at: string;
}

export interface StaffPermission { key: string; label: string; group: string; }
export interface Promotion { id: number; name: string; business: number; branch: number | null; branch_name: string | null; product: number; product_name: string; discount_type: "percentage" | "fixed"; discount_value: string; starts_at: string | null; ends_at: string | null; is_active: boolean; created_at: string; updated_at: string; }
export type PromotionInput = Pick<Promotion, "name" | "branch" | "product" | "discount_type" | "discount_value" | "starts_at" | "ends_at" | "is_active">;
export const promotionApi = {
    list: async (active = false): Promise<Promotion[]> => (await api.get<Promotion[]>("/pos-sales/promotions/", { params: active ? { active: "true" } : undefined })).data,
    create: async (input: PromotionInput): Promise<Promotion> => (await api.post<Promotion>("/pos-sales/promotions/", input)).data,
    update: async (id: number, input: Partial<PromotionInput>): Promise<Promotion> => (await api.patch<Promotion>(`/pos-sales/promotions/${id}/`, input)).data,
    remove: async (id: number): Promise<void> => { await api.delete(`/pos-sales/promotions/${id}/`); },
};
export interface StaffSession { id: number; ip_address: string | null; user_agent: string; created_at: string; last_seen_at: string; revoked_at: string | null; }
export interface StaffAudit { id: number; action: string; changes: Record<string, unknown>; actor: string; ip_address: string | null; created_at: string; }

export interface OnboardingReadiness {
    warehouses: number; products: number; staff: number; payment_methods: number; mpesa_configurations: number;
}

export const authApi = {
    login: async (payload: LoginPayload): Promise<LoginResponse> => {
        // Never allow a failed account switch to fall back to the previous user.
        tokenStorage.clear();
        const { data } = await api.post<LoginResponse>("/auth/login/", payload);
        tokenStorage.setTokens(data.access, data.refresh);
        return data;
    },
    register: async (payload: RegisterPayload) => {
        const { data } = await api.post("/auth/register/", payload);
        return data;
    },
    me: async (): Promise<CurrentUser> => {
        const { data } = await api.get<CurrentUser>("/auth/me/");
        return data;
    },
    salespersons: async (): Promise<Salesperson[]> => {
        const { data } = await api.get<Salesperson[]>("/auth/salespersons/");
        return data;
    },
    onboardingReadiness: async (): Promise<OnboardingReadiness> => {
        const { data } = await api.get<OnboardingReadiness>("/onboarding/readiness/"); return data;
    },
    createStaff: async (payload: { first_name: string; last_name?: string; phone: string; password?: string; role: "manager" | "cashier" | "stock_keeper" | "salesperson"; branch: number; commission_rate?: string }): Promise<Salesperson> => {
        const { data } = await api.post<Salesperson>("/staff/", payload); return data;
    },
    staff: async (): Promise<Salesperson[]> => (await api.get("/staff/")).data,
    staffPermissions: async (): Promise<StaffPermission[]> => (await api.get("/staff/permissions/")).data,
    updateStaff: async (id: number, payload: Partial<Salesperson>): Promise<Salesperson> => (await api.patch(`/staff/${id}/`, payload)).data,
    resetStaffPassword: async (id: number, password: string): Promise<{detail: string}> => (await api.post(`/staff/${id}/password/`, { password })).data,
    staffSessions: async (id: number): Promise<StaffSession[]> => (await api.get(`/staff/${id}/sessions/`)).data,
    revokeStaffSessions: async (id: number): Promise<{detail: string}> => (await api.delete(`/staff/${id}/sessions/`)).data,
    staffAudit: async (id: number): Promise<StaffAudit[]> => (await api.get(`/staff/${id}/audit/`)).data,
    logout: () => {
        tokenStorage.clear();
    },
};

export interface ProductImage {
    id: number;
    image: string;
    image_url: string;
    is_primary: boolean;
    created_at: string;
}

export interface Product {
    id: number;
    category: number;
    category_name: string;
    brand: number | null;
    brand_name: string | null;
    unit: number;
    unit_name: string;
    unit_abbreviation: string;
    images: ProductImage[];
    name: string;
    sku: string;
    barcode: string | null;
    description: string | null;
    cost_price: string;
    selling_price: string;
    wholesale_price: string | null;
    tax_rate: string;
    tax_classification: number | null;
    tax_classification_name: string | null;
    track_stock: boolean;
    reorder_level: string;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface PaginatedProducts {
    count: number;
    next: string | null;
    previous: string | null;
    results: Product[];
}

export interface ProductImportResult {
    total: number;
    errors: number;
    imported: number;
    rows: { row: number; data: Record<string, string>; action: string; errors: string[] }[];
}

export interface ProductListParams {
    search?: string;
    status?: "all" | "active" | "inactive";
    page?: number;
    page_size?: number;
    category?: number;
    brand?: number;
}

export const productApi = {
    exportCsv: async () => {
        const { data } = await api.get("/products/export/", { responseType: "blob" });
        const url = URL.createObjectURL(data); const anchor = document.createElement("a");
        anchor.href = url; anchor.download = "dukaos-products.csv"; anchor.click(); URL.revokeObjectURL(url);
    },
    labels: async (ids: number[]): Promise<ProductLabel[]> => (await api.get("/products/labels/", { params: { ids: ids.join(",") } })).data,
    printLabels: async (ids: number[], copies = 1) => {
        const printWindow = window.open("about:blank", "_blank");
        try {
            const { data } = await api.get("/products/labels-pdf/", { params: { ids: ids.join(","), copies }, responseType: "blob" });
            const url = URL.createObjectURL(data);
            if (printWindow) {
                printWindow.location.href = url;
            } else {
                const link = document.createElement("a");
                link.href = url;
                link.download = "product-labels.pdf";
                link.click();
            }
            window.setTimeout(() => URL.revokeObjectURL(url), 60000);
        } catch (error) {
            printWindow?.close();
            throw error;
        }
    },
    importFile: async (file: File, duplicateMode: "error" | "skip" | "update", commit = false): Promise<ProductImportResult> => {
        const form = new FormData();
        form.append("file", file);
        form.append("duplicate_mode", duplicateMode);
        form.append("commit", String(commit));
        const { data } = await api.post<ProductImportResult>("/products/import/", form, { headers: { "Content-Type": "multipart/form-data" } });
        return data;
    },
    downloadImportTemplate: async () => {
        const { data } = await api.get("/products/import-template/", { responseType: "blob" });
        const url = URL.createObjectURL(data);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "dukaos-product-import.csv";
        anchor.click();
        URL.revokeObjectURL(url);
    },
    list: async (
        params: ProductListParams = {},
    ): Promise<PaginatedProducts> => {
        const { data } =
            await api.get<PaginatedProducts>(
                "/products/",
                {
                    params: {
                        search:
                            params.search || undefined,

                        status:
                            params.status &&
                                params.status !== "all"
                                ? params.status
                                : undefined,

                        page:
                            params.page || 1,

                        page_size:
                            params.page_size || 20,

                        category:
                            params.category || undefined,

                        brand:
                            params.brand || undefined,
                    },
                },
            );

        return data;
    },

    get: async (id: number): Promise<Product> => {
        const { data } = await api.get<Product>(
            `/products/${id}/`,
        );

        return data;
    },

    create: async (
        payload: CreateProductPayload,
    ): Promise<Product> => {
        const { data } = await api.post<Product>(
            "/products/",
            payload,
        );

        return data;
    },

    update: async (
        id: number,
        payload: CreateProductPayload,
    ): Promise<Product> => {
        const { data } = await api.put<Product>(
            `/products/${id}/`,
            payload,
        );

        return data;
    },

    setActive: async (
        id: number,
        is_active: boolean,
    ): Promise<Product> => {
        const { data } = await api.patch<Product>(
            `/products/${id}/`,
            { is_active },
        );

        return data;
    },

    lookup: async (
        code: string,
    ): Promise<ProductLookupResult> => {
        const { data } = await api.get<ProductLookupResult>(
            "/products/lookup/",
            {
                params: {
                    code,
                },
            },
        );

        return data;
    },

    uploadImage: async (
        productId: number,
        file: File,
    ): Promise<ProductImage> => {
        const formData = new FormData();
        formData.append("image", file);

        const { data } = await api.post<ProductImage>(
            `/products/${productId}/images/`,
            formData,
            {
                headers: {
                    "Content-Type": "multipart/form-data",
                },
            },
        );

        return data;
    },

    setPrimaryImage: async (
        productId: number,
        imageId: number,
    ): Promise<ProductImage> => {
        const { data } = await api.patch<ProductImage>(
            `/products/${productId}/images/${imageId}/primary/`,
            {},
        );

        return data;
    },

    deleteImage: async (
        productId: number,
        imageId: number,
    ): Promise<void> => {
        await api.delete(
            `/products/${productId}/images/${imageId}/`,
        );
    },
};

export interface ProductLabel { id: number; name: string; sku: string; barcode: string; price: string; }
export interface TaxClassification { id: number; name: string; code: string; rate: string; description: string; is_active: boolean; }
export interface ProductPriceTier { id: number; product: number; product_name: string; name: string; minimum_quantity: string; unit_price: string; valid_from: string|null; valid_until: string|null; is_active: boolean; }
export interface SupplierProductMapping { id: number; product: number; product_name: string; supplier: number; supplier_name: string; supplier_sku: string; supplier_price: string|null; lead_time_days: number; minimum_order_quantity: string; is_preferred: boolean; }
export interface BundleItem { id: number; bundle: number; bundle_name: string; component: number; component_name: string; quantity: string; }
export interface StockBatch { id:number; warehouse:number; warehouse_name:string; product:number; product_name:string; variant:number|null; variant_sku:string|null; batch_number:string; quantity:string; manufactured_at:string|null; expires_at:string|null; received_at:string; cost_price:string|null; notes:string; expiry_status:"no_expiry"|"expired"|"expiring_soon"|"valid"; }

const crud = <T>(path: string) => ({
    list: async (params?: Record<string, unknown>): Promise<T[]> => (await api.get(path, { params })).data,
    create: async (payload: Partial<T>): Promise<T> => (await api.post(path, payload)).data,
    update: async (id: number, payload: Partial<T>): Promise<T> => (await api.patch(`${path}${id}/`, payload)).data,
    remove: async (id: number): Promise<void> => { await api.delete(`${path}${id}/`); },
});
export const taxClassificationApi = crud<TaxClassification>("/products/tax-classes/");
export const priceTierApi = crud<ProductPriceTier>("/products/price-tiers/");
export const supplierProductApi = crud<SupplierProductMapping>("/products/supplier-mappings/");
export const bundleItemApi = crud<BundleItem>("/products/bundle-items/");
export const stockBatchApi = crud<StockBatch>("/inventory/batches/");

export interface Category {
    id: number;
    name: string;
    description: string | null;
    is_active: boolean;
}

export interface Brand {
    id: number;
    name: string;
    description: string | null;
    is_active: boolean;
}

export interface Unit {
    id: number;
    name: string;
    abbreviation: string;
    is_active: boolean;
}

export interface VariantType {
    id: number;
    name: string;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface VariantValue {
    id: number;
    variant_type: number;
    variant_type_name: string;
    name: string;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface ProductVariantValueDetail {
    id: number;
    type_id: number;
    type: string;
    value: string;
}

export interface ProductVariant {
    id: number;
    product: number;
    product_name: string;
    values: number[];
    value_details: ProductVariantValueDetail[];
    sku: string;
    barcode: string | null;
    cost_price: string | null;
    selling_price: string | null;
    wholesale_price: string | null;
    effective_cost_price: string;
    effective_selling_price: string;
    effective_wholesale_price: string | null;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

export interface ProductVariantPayload {
    product: number;
    values: number[];
    sku: string;
    barcode?: string | null;
    cost_price?: string | null;
    selling_price?: string | null;
    wholesale_price?: string | null;
    is_active: boolean;
}

export interface ProductLookupResult {
    type: "product" | "variant";
    product: Product;
    variant: ProductVariant | null;
}

export interface CreateProductPayload {
    category: number;
    brand: number | null;
    unit: number;
    name: string;
    sku?: string;
    barcode?: string | null;
    description?: string | null;
    cost_price: string;
    selling_price: string;
    wholesale_price?: string | null;
    tax_rate: string;
    track_stock: boolean;
    reorder_level: string;
    is_active: boolean;
}

export const categoryApi = {
    list: async (): Promise<Category[]> => {
        const { data } = await api.get<Category[]>("/products/categories/");
        return data;
    },

    create: async (payload: {
        name: string;
        description?: string | null;
        is_active: boolean;
    }): Promise<Category> => {
        const { data } = await api.post<Category>(
            "/products/categories/",
            payload,
        );
        return data;
    },

    update: async (
        id: number,
        payload: {
            name: string;
            description?: string | null;
            is_active: boolean;
        },
    ): Promise<Category> => {
        const { data } = await api.put<Category>(
            `/products/categories/${id}/`,
            payload,
        );
        return data;
    },
};

export const brandApi = {
    list: async (): Promise<Brand[]> => {
        const { data } = await api.get<Brand[]>("/products/brands/");
        return data;
    },

    create: async (payload: {
        name: string;
        description?: string | null;
        is_active: boolean;
    }): Promise<Brand> => {
        const { data } = await api.post<Brand>(
            "/products/brands/",
            payload,
        );
        return data;
    },

    update: async (
        id: number,
        payload: {
            name: string;
            description?: string | null;
            is_active: boolean;
        },
    ): Promise<Brand> => {
        const { data } = await api.put<Brand>(
            `/products/brands/${id}/`,
            payload,
        );
        return data;
    },
};

export const unitApi = {
    list: async (): Promise<Unit[]> => {
        const { data } = await api.get<Unit[]>("/products/units/");
        return data;
    },

    create: async (payload: {
        name: string;
        abbreviation: string;
        is_active: boolean;
    }): Promise<Unit> => {
        const { data } = await api.post<Unit>(
            "/products/units/",
            payload,
        );
        return data;
    },

    update: async (
        id: number,
        payload: {
            name: string;
            abbreviation: string;
            is_active: boolean;
        },
    ): Promise<Unit> => {
        const { data } = await api.put<Unit>(
            `/products/units/${id}/`,
            payload,
        );
        return data;
    },
};

export const variantTypeApi = {
    list: async (): Promise<VariantType[]> => {
        const { data } = await api.get<VariantType[]>(
            "/products/variant-types/",
        );

        return data;
    },

    create: async (payload: {
        name: string;
        is_active: boolean;
    }): Promise<VariantType> => {
        const { data } = await api.post<VariantType>(
            "/products/variant-types/",
            payload,
        );

        return data;
    },

    update: async (
        id: number,
        payload: {
            name: string;
            is_active: boolean;
        },
    ): Promise<VariantType> => {
        const { data } = await api.put<VariantType>(
            `/products/variant-types/${id}/`,
            payload,
        );

        return data;
    },
};

export const variantValueApi = {
    list: async (
        variantType?: number,
    ): Promise<VariantValue[]> => {
        const { data } = await api.get<VariantValue[]>(
            "/products/variant-values/",
            {
                params: {
                    variant_type: variantType || undefined,
                },
            },
        );

        return data;
    },

    create: async (payload: {
        variant_type: number;
        name: string;
        is_active: boolean;
    }): Promise<VariantValue> => {
        const { data } = await api.post<VariantValue>(
            "/products/variant-values/",
            payload,
        );

        return data;
    },

    update: async (
        id: number,
        payload: {
            variant_type: number;
            name: string;
            is_active: boolean;
        },
    ): Promise<VariantValue> => {
        const { data } = await api.put<VariantValue>(
            `/products/variant-values/${id}/`,
            payload,
        );

        return data;
    },
};

export const productVariantApi = {
    list: async (
        productId: number,
    ): Promise<ProductVariant[]> => {
        const { data } = await api.get<ProductVariant[]>(
            "/products/variants/",
            {
                params: {
                    product: productId,
                },
            },
        );

        return data;
    },

    create: async (
        payload: ProductVariantPayload,
    ): Promise<ProductVariant> => {
        const { data } = await api.post<ProductVariant>(
            "/products/variants/",
            payload,
        );

        return data;
    },

    update: async (
        id: number,
        payload: ProductVariantPayload,
    ): Promise<ProductVariant> => {
        const { data } = await api.put<ProductVariant>(
            `/products/variants/${id}/`,
            payload,
        );

        return data;
    },

    setActive: async (
        id: number,
        is_active: boolean,
    ): Promise<ProductVariant> => {
        const { data } = await api.patch<ProductVariant>(
            `/products/variants/${id}/`,
            { is_active },
        );

        return data;
    },

    remove: async (id: number): Promise<void> => {
        await api.delete(`/products/variants/${id}/`);
    },
};

export interface SaleItem {
    id: number;
    product: number;
    product_name: string;
    variant: number | null;
    variant_sku: string | null;
    variant_name?: string | null;
    variant_values: { type: string; value: string }[];
    quantity: string;
    unit_price: string;
    discount: string;
    tax: string;
    line_total: string;
    total?: string;
    returned_quantity: string;
    fully_returned: boolean;
}

export interface SalePayment {
    id: number;
    amount: string;
    amount_received: string;
    change_amount: string;
    payment_method: "cash" | "mpesa" | "bank" | "card" | "cheque" | "credit";
    reference: string | null;
    payment_details: Record<string, unknown>;
    created_at: string;
}

export interface Customer {
    id: number;
    name: string;
    phone: string | null;
    email: string | null;
    town: string | null;
    notes: string | null;
    is_active: boolean;
    sales_count: number;
    total_spent: string;
    allow_credit: boolean;
    credit_limit: string;
    credit_days: number;
    outstanding_balance: string;
    available_credit: string;
    has_overdue_debt: boolean;
    created_at: string;
    updated_at: string;
}

export interface CustomerDebtSummary {
    outstanding_balance: string;
    credit_limit: string;
    available_credit: string;
}

export interface DebtRepaymentInput {
    amount: string;
    payment_method: "cash" | "mpesa" | "bank";
    reference?: string | null;
}

export interface DebtRepaymentResponse {
    detail: string;
    transaction_id: number;
    amount: string;
    outstanding_balance: string;
}

export interface CustomerDebtTransaction {
    id: number;
    transaction_type: "credit_sale" | "repayment" | "credit_reversal" | "adjustment";
    amount: string;
    reference: string | null;
    sale: number | null;
    sale_number: string | null;
    due_date: string | null;
    is_overdue: boolean;
    days_overdue: number;
    created_at: string;
}

export interface CustomerAgingSummary {
    current: string;
    days_1_30: string;
    days_31_60: string;
    days_61_90: string;
    days_90_plus: string;
    total_outstanding: string;
    overdue_customers: number;
}

export interface CreditOverrideResponse {
    override_id: number;
    detail: string;
}

export interface CreditReminder {
    id: number;
    channel: "sms" | "whatsapp" | "call" | "manual";
    message: string;
    sent_by: number | null;
    sent_by_name: string | null;
    created_at: string;
}

export interface SalespersonPerformance {
    salesperson_id: number;
    salesperson__first_name: string;
    salesperson__last_name: string;
    salesperson__username: string;
    sales_count: number;
    total_sales: string;
    total_commission: string;
}

export interface SalesRefund {
    id: number;
    amount: string;
    payment_method: "cash" | "mpesa";
    reference: string | null;
    processed_by: number | null;
    processed_by_name: string;
    created_at: string;
}

export interface SalesReturnItem {
    id: number;
    sale_item: number;
    product_name: string;
    quantity: string;
    unit_price: string;
    total: string;
}

export interface SalesReturn {
    id: number;
    return_number: string;
    sale: number;
    reason: string | null;
    status: "pending" | "completed" | "cancelled";
    approval_status: "pending" | "approved" | "rejected";
    approved_by: number | null;
    approved_at: string | null;
    rejected_by: number | null;
    rejected_at: string | null;
    approval_note: string | null;
    items: SalesReturnItem[];
    return_total: string;
    refunded_total: string;
    remaining_refundable: string;
    refund_status: "not_refunded" | "partially_refunded" | "fully_refunded";
    refunds: SalesRefund[];
    audit_logs: {
        id: number;
        action: string;
        performed_by: number | null;
        performed_by_name: string | null;
        note: string | null;
        created_at: string;
    }[];
    created_at: string;
    completed_at: string | null;
}

export interface ReturnsDashboard {
    total_returns: number;
    completed_returns: number;
    pending_returns: number;
    cancelled_returns: number;
    total_return_value: string;
    total_refunded: string;
    cash_refunds: string;
    mpesa_refunds: string;
    exchange_count: number;
}

export interface ReturnReasonAnalytics {
    reason: string;
    count: number;
}

export interface ReturnedProductAnalytics {
    sale_item__product_id: number;
    sale_item__product__name: string;
    returned_quantity: string;
    returned_value: string;
}

export interface ReturnsAnalytics {
    top_reasons: ReturnReasonAnalytics[];
    top_products: ReturnedProductAnalytics[];
}

export interface ReturnPolicy {
    return_window_days: number;
    require_receipt: boolean;
    cashier_max_return_amount: string;
    manager_approval_required: boolean;
    allow_return_after_window_for_manager: boolean;
    updated_at: string;
}

export interface CashierClosing {
    id: number;
    cashier: number;
    cashier_name: string;
    closing_date: string;
    opening_cash: string;
    expected_cash: string;
    counted_cash: string;
    cash_difference: string;
    cash_sales: string;
    cash_refunds: string;
    cash_in_total: string;
    cash_out_total: string;
    petty_cash_total: string;
    mpesa_sales: string;
    bank_sales: string;
    total_sales: string;
    transaction_count: number;
    note: string | null;
    status: "open" | "closed";
    closed_at: string | null;
    approval_status: "pending" | "approved" | "rejected";
    reviewed_by: number | null;
    reviewed_at: string | null;
    review_note: string | null;
}

export interface CashierClosingDashboard {
    summary: {
        closing_count: number;
        total_sales: string;
        cash_sales: string;
        cash_refunds: string;
        mpesa_sales: string;
        bank_sales: string;
        cash_difference: string;
    };
    closings: CashierClosing[];
}

export interface CashierShift {
    id: number;
    cashier: number;
    cashier_name: string;
    branch: number;
    branch_name: string;
    shift_date: string;
    opening_float: string;
    cash_sales: string;
    cash_refunds: string;
    cash_in: string;
    cash_out: string;
    expected_cash: string;
    live_expected_cash: string;
    counted_cash: string | null;
    variance: string;
    status: "open" | "closed";
    note: string | null;
    closing_note: string;
    opened_at: string;
    closed_at: string | null;
    closed_by: number | null;
    closed_by_name: string | null;
    movements: CashDrawerMovement[];
}

export interface CurrentCashierShiftResponse {
    shift: CashierShift | null;
    is_open: boolean;
}

export interface CurrentRegisterResponse {
    open: boolean;
    shift: CashierShift | null;
}

export type POSPaymentMethodType = "cash" | "mpesa" | "bank" | "card" | "cheque" | "credit";

export interface POSPaymentMethod {
    id: number;
    name: string;
    method_type: POSPaymentMethodType;
    branch: number | null;
    branch_name: string | null;
    is_active: boolean;
    is_default: boolean;
    requires_manager: boolean;
}

export interface CashDrawerMovement {
    id: number;
    movement_type: "cash_in" | "cash_out" | "petty_cash";
    amount: string;
    reason: string;
    reference: string | null;
    created_by: number;
    created_by_name: string;
    created_at: string;
    approval_status: "not_required" | "pending" | "approved" | "rejected";
    approved_by: number | null;
    approved_at: string | null;
}

export interface BranchDailyClosing {
    date: string;
    summary: {
        cashier_count: number;
        approved_closings: number;
        pending_closings: number;
        rejected_closings: number;
        total_sales: string;
        cash_sales: string;
        cash_refunds: string;
        mpesa_sales: string;
        bank_sales: string;
        cash_in: string;
        cash_out: string;
        petty_cash: string;
        expected_cash: string;
        counted_cash: string;
        cash_difference: string;
    };
    closings: CashierClosing[];
}

export interface BranchBusinessDay {
    date: string;
    status: "open" | "closed";
    signed_off_at: string | null;
}

export interface BusinessDayAuditLog {
    id: number;
    date: string;
    action: "closed" | "reopened";
    performed_by: string;
    reason: string | null;
    created_at: string;
}

export interface BusinessDayTimelineItem {
    type: "business_day" | "cashier_closing";
    action: string;
    performed_by: string;
    note: string | null;
    created_at: string;
    cashier?: string;
}

export interface BusinessDayTimeline {
    date: string;
    timeline: BusinessDayTimelineItem[];
}

export interface MpesaReconciliation {
    id: number;
    transaction_code: string;
    phone_number: string | null;
    amount: string;
    status: "matched" | "unmatched" | "manual_review";
    transaction_time: string | null;
    sale: number | null;
    sale_number: string | null;
    payment: number | null;
    matched_at: string | null;
    note: string | null;
    created_at: string;
}

export interface MpesaSTKRequest {
    id: number;
    sale: number;
    sale_number: string;
    payment: number | null;
    payment_reference: string | null;
    purpose: "full_sale" | "split_tender";
    checkout_request_id: string;
    merchant_request_id: string | null;
    phone_number: string;
    amount: string;
    sale_status: "draft" | "payment_pending" | "completed" | "cancelled";
    status: "pending" | "success" | "failed" | "cancelled" | "timed_out" | "manual_review";
    response_code: string | null;
    response_description: string | null;
    created_at: string;
    updated_at: string;
}

export interface MpesaConfiguration {
    id: number;
    name: string;
    branch: number | null;
    branch_name: string | null;
    environment: "sandbox" | "production";
    account_type: "paybill" | "till";
    shortcode: string;
    is_active: boolean;
    is_default: boolean;
    connection_verified_at: string | null;
    production_activated_at: string | null;
    credentials_rotated_at: string | null;
    created_at: string;
    updated_at: string;
}

export interface MpesaConfigurationAuditLog {
    id: number;
    configuration: number;
    action: "created" | "updated" | "credentials_rotated" | "connection_verified" | "production_activated";
    changed_fields: string[];
    actor_name: string;
    created_at: string;
}
export interface MpesaCallbackLog { id: number; configuration: number | null; processed: boolean; processing_error: string | null; created_at: string; replayed_at: string | null; }

export interface MpesaBranch {
    id: number;
    name: string;
}

export interface MpesaConfigurationInput {
    name: string;
    branch: number | null;
    environment: "sandbox" | "production";
    account_type: "paybill" | "till";
    shortcode: string;
    consumer_key?: string;
    consumer_secret?: string;
    passkey?: string;
    is_active: boolean;
    is_default: boolean;
}


export interface BusinessBranch {
    id: number;
    name: string;
    phone: string | null;
    address: string | null;
    town: string | null;
}

export const businessBranchApi = {
    list: async (): Promise<BusinessBranch[]> => {
        const { data } = await api.get<BusinessBranch[]>(
            "/business/branches/",
        );
        return data;
    },
};
export interface BusinessConfiguration {
    business: {
        name: string;
        trading_name: string | null;
        phone: string;
        email: string | null;
        address: string | null;
        town: string | null;
        county: string | null;
        country: string;
        currency: string;
        kra_pin: string | null;
        logo_url: string | null;
        business_type?: string;
    };
    business_settings: {
        timezone: string;
        invoice_prefix: string;
        receipt_prefix: string;
        next_invoice_number: number;
        next_receipt_number: number;
        onboarding_step: number;
        onboarding_completed: boolean;
        updated_at: string;
    };
    receipt_settings: {
        show_business_name: boolean;
        receipt_header: string;
        receipt_footer: string;
        paper_size: "58mm" | "80mm" | "a4";
        show_phone: boolean;
        show_address: boolean;
        updated_at: string;
    };
    tax_settings: {
        tax_enabled: boolean;
        default_tax_rate: string;
        prices_include_tax: boolean;
        tax_name: string;
        updated_at: string;
    };
    cash_pos_settings: {
        require_open_shift: boolean;
        allow_multiple_shifts_per_day: boolean;
        allow_negative_stock: boolean;
        cash_out_approval_threshold: string;
        require_cash_out_approval: boolean;
        updated_at: string;
    };
    branch: {
        id: number;
        name: string;
        phone: string | null;
        address: string | null;
        town: string | null;
    } | null;
    owner: {
        first_name: string;
        last_name: string;
        phone: string;
    };
}

export interface EtimsConfiguration { kra_pin:string;branch_id:string;device_serial:string;environment:"sandbox"|"production";integration_type:"oscu"|"vscu";enabled:boolean;auto_submit:boolean;require_customer_pin:boolean;cmc_key?:string;credentials_configured:boolean;last_tested_at?:string|null;last_test_successful?:boolean; }
export interface EtimsDocument { id:number;sale:number;sale_number:string;sale_return:number|null;return_number:string|null;document_type:"sale"|"credit_note"|"cancellation";invoice_number:string;qr_code_url:string;kra_receipt_signature:string;status:string;error_message:string;attempts:number;last_attempt_at:string|null;created_at:string; }
export const etimsApi = {
    configuration: async ():Promise<EtimsConfiguration> => (await api.get("/compliance/etims/configuration/")).data,
    saveConfiguration: async (input:Partial<EtimsConfiguration>):Promise<EtimsConfiguration> => (await api.put("/compliance/etims/configuration/",input)).data,
    test: async () => (await api.post("/compliance/etims/test/")).data,
    documents: async ():Promise<EtimsDocument[]> => (await api.get("/compliance/etims/documents/")).data,
    retry: async (id:number):Promise<EtimsDocument> => (await api.post(`/compliance/etims/documents/${id}/retry/`)).data,
};

export const businessSettingsApi = {
    get: async (): Promise<BusinessConfiguration> => {
        const { data } = await api.get<BusinessConfiguration>(
            "/business/settings/",
        );
        return data;
    },
    update: async (
        payload: Partial<BusinessConfiguration>,
    ): Promise<BusinessConfiguration> => {
        const { data } = await api.patch<BusinessConfiguration>(
            "/business/settings/",
            payload,
        );
        return data;
    },
};

export interface MpesaConnectionTestResult {
    success: boolean;
    message: string;
    environment: string;
    shortcode: string;
    account_type: string;
}

export interface MpesaSTKTestResult {
    success: boolean;
    message: string;
    checkout_request_id: string | null;
    merchant_request_id: string | null;
    response_description: string | null;
}

export interface CommissionSettlement {
    id: number;
    salesperson: number;
    salesperson_name: string;
    amount: string;
    payment_method: "cash" | "mpesa" | "bank";
    reference: string | null;
    note: string | null;
    created_at: string;
}

export const salesApi = {
    initiateSplitMpesaSTK: async (
        saleId: number,
        phoneNumber: string,
        amount: string,
        loyaltyPoints = 0,
    ): Promise<MpesaSTKRequest> => {
        const { data } = await api.post<MpesaSTKRequest>(
            "/sales/mpesa/stk/initiate-split/",
            { sale_id: saleId, phone_number: phoneNumber, amount, loyalty_points_to_redeem: loyaltyPoints },
        );
        return data;
    },
    paymentMethods: async (): Promise<POSPaymentMethod[]> => {
        const { data } = await api.get<POSPaymentMethod[]>(
            "/sales/payment-methods/",
        );
        return data;
    },
    initiateMpesaSTK: async (saleId: number, phoneNumber: string, loyaltyPoints = 0): Promise<MpesaSTKRequest> => {
        const { data } = await api.post<MpesaSTKRequest>("/sales/mpesa/stk/initiate/", {
            sale_id: saleId,
            phone_number: phoneNumber,
            loyalty_points_to_redeem: loyaltyPoints,
        });
        return data;
    },
    getMpesaBranches: async (): Promise<MpesaBranch[]> => {
        const { data } = await api.get<MpesaBranch[]>("/sales/mpesa/branches/");
        return data;
    },
    getMpesaConfigurations: async (): Promise<MpesaConfiguration[]> => {
        const { data } = await api.get<MpesaConfiguration[]>(
            "/sales/mpesa/configurations/",
        );
        return data;
    },
    saveMpesaConfiguration: async (
        payload: MpesaConfigurationInput,
    ): Promise<MpesaConfiguration> => {
        const { data } = await api.post<MpesaConfiguration>(
            "/sales/mpesa/configurations/",
            payload,
        );
        return data;
    },
    updateMpesaConfiguration: async (
        id: number,
        payload: Partial<MpesaConfigurationInput>,
    ): Promise<MpesaConfiguration> => {
        const { data } = await api.patch<MpesaConfiguration>(
            `/sales/mpesa/configurations/${id}/`,
            payload,
        );
        return data;
    },
    testMpesaConfiguration: async (
        configId: number,
    ): Promise<MpesaConnectionTestResult> => {
        const { data } = await api.post<MpesaConnectionTestResult>(
            `/sales/mpesa/configurations/${configId}/test/`,
        );
        return data;
    },
    activateMpesaConfiguration: async (configId: number): Promise<MpesaConfiguration> => {
        const { data } = await api.post<MpesaConfiguration>(
            `/sales/mpesa/configurations/${configId}/activate/`,
        );
        return data;
    },
    mpesaConfigurationAudit: async (configId: number): Promise<MpesaConfigurationAuditLog[]> => {
        const { data } = await api.get<MpesaConfigurationAuditLog[]>(`/sales/mpesa/configurations/${configId}/audit/`);
        return data;
    },
    mpesaCallbackLogs: async (): Promise<MpesaCallbackLog[]> => {
        const { data } = await api.get<MpesaCallbackLog[]>("/sales/mpesa/callback-logs/"); return data;
    },
    replayMpesaCallback: async (id: number): Promise<MpesaCallbackLog> => {
        const { data } = await api.post<MpesaCallbackLog>(`/sales/mpesa/callback-logs/${id}/replay/`); return data;
    },
    testMpesaSTK: async (
        configId: number,
        phoneNumber: string,
    ): Promise<MpesaSTKTestResult> => {
        const { data } = await api.post<MpesaSTKTestResult>(
            `/sales/mpesa/configurations/${configId}/test-stk/`,
            { phone_number: phoneNumber },
        );
        return data;
    },
    mpesaSTKStatus: async (
        checkoutRequestId: string,
    ): Promise<MpesaSTKRequest> => {
        const { data } = await api.get<MpesaSTKRequest>(
            `/sales/mpesa/stk/${encodeURIComponent(checkoutRequestId)}/`,
        );
        return data;
    },
    mpesaReconciliation: async (
        status?: string,
    ): Promise<MpesaReconciliation[]> => {
        const params = new URLSearchParams();
        if (status) params.set("status", status);
        const query = params.toString();
        const { data } = await api.get<MpesaReconciliation[]>(
            `/sales/mpesa/reconciliation/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    branchBusinessDayStatus: async (date?: string): Promise<BranchBusinessDay> => {
        const params = new URLSearchParams();
        if (date) params.set("date", date);
        const { data } = await api.get<BranchBusinessDay>(
            `/sales/branch-closing/status/?${params.toString()}`,
        );
        return data;
    },
    signOffBranchBusinessDay: async (date: string, note?: string) => {
        const { data } = await api.post("/sales/branch-closing/sign-off/", {
            date,
            note,
        });
        return data;
    },
    reopenBranchBusinessDay: async (date: string, reason: string) => {
        const { data } = await api.post("/sales/branch-closing/reopen/", {
            date,
            reason,
        });
        return data;
    },
    branchBusinessDayAudit: async (
        date?: string,
    ): Promise<BusinessDayAuditLog[]> => {
        const params = new URLSearchParams();
        if (date) params.set("date", date);
        const query = params.toString();
        const { data } = await api.get<BusinessDayAuditLog[]>(
            `/sales/branch-closing/audit/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    branchBusinessDayTimeline: async (
        date?: string,
    ): Promise<BusinessDayTimeline> => {
        const params = new URLSearchParams();
        if (date) params.set("date", date);
        const query = params.toString();
        const { data } = await api.get<BusinessDayTimeline>(
            `/sales/branch-closing/timeline/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    branchDailyClosing: async (date?: string): Promise<BranchDailyClosing> => {
        const params = new URLSearchParams();
        if (date) params.set("date", date);
        const query = params.toString();
        const { data } = await api.get<BranchDailyClosing>(
            `/sales/branch-closing/daily/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    reviewCashDrawerMovement: async (
        movementId: number,
        decision: "approved" | "rejected",
    ): Promise<CashDrawerMovement> => {
        const { data } = await api.post<CashDrawerMovement>(
            `/sales/cash-drawer/movements/${movementId}/review/`,
            { decision },
        );
        return data;
    },
    cashDrawerMovements: async (): Promise<CashDrawerMovement[]> => {
        const { data } = await api.get<CashDrawerMovement[]>(
            "/sales/cash-drawer/movements/",
        );
        return data;
    },
    createCashDrawerMovement: async (input: {
        movement_type: "cash_in" | "cash_out" | "petty_cash";
        amount: string;
        reason: string;
        reference?: string;
    }): Promise<CashDrawerMovement> => {
        const { data } = await api.post<CashDrawerMovement>(
            "/sales/cash-drawer/movements/",
            input,
        );
        return data;
    },
    openCashierShift: async (input: {
        opening_float: string;
        note?: string;
    }): Promise<CashierShift> => {
        const { data } = await api.post<CashierShift>(
            "/sales/cashier-shift/open/",
            input,
        );
        return data;
    },
    currentCashierShift: async (): Promise<CurrentCashierShiftResponse> => {
        const { data } = await api.get<CurrentCashierShiftResponse>(
            "/sales/cashier-shift/current/",
        );
        return data;
    },
    registerCurrent: async (): Promise<CurrentRegisterResponse> => {
        const { data } = await api.get<CurrentRegisterResponse>("/sales/register/current/");
        return data;
    },
    registerOpen: async (input: {
        opening_float: string;
        opening_note?: string;
    }): Promise<CashierShift> => {
        const { data } = await api.post<CashierShift>("/sales/register/open/", input);
        return data;
    },
    registerMovement: async (
        shiftId: number,
        input: {
            movement_type: "cash_in" | "cash_out";
            amount: string;
            reason: string;
            reference?: string;
        },
    ): Promise<CashDrawerMovement> => {
        const { data } = await api.post<CashDrawerMovement>(
            `/sales/register/${shiftId}/movement/`, input,
        );
        return data;
    },
    registerClose: async (
        shiftId: number,
        input: { counted_cash: string; closing_note?: string },
    ): Promise<CashierShift> => {
        const { data } = await api.post<CashierShift>(
            `/sales/register/${shiftId}/close/`, input,
        );
        return data;
    },
    registerHistory: async (): Promise<CashierShift[]> => {
        const { data } = await api.get<CashierShift[]>("/sales/register/history/");
        return data;
    },
    reviewCashierClosing: async (
        closingId: number,
        decision: "approved" | "rejected",
        note?: string,
    ): Promise<CashierClosing> => {
        const { data } = await api.post<CashierClosing>(
            `/sales/cashier-closing/${closingId}/review/`,
            { decision, note },
        );
        return data;
    },
    cashierClosingDashboard: async (
        dateFrom?: string,
        dateTo?: string,
    ): Promise<CashierClosingDashboard> => {
        const params = new URLSearchParams();
        if (dateFrom) params.set("date_from", dateFrom);
        if (dateTo) params.set("date_to", dateTo);
        const query = params.toString();
        const { data } = await api.get<CashierClosingDashboard>(
            `/sales/cashier-closing/dashboard/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    closeCashierShift: async (input: {
        opening_cash?: string;
        counted_cash: string;
        note?: string;
    }): Promise<CashierClosing> => {
        const { data } = await api.post<CashierClosing>(
            "/sales/cashier-closing/close/",
            input,
        );
        return data;
    },
    returnPolicy: async (): Promise<ReturnPolicy> => {
        const { data } = await api.get<ReturnPolicy>("/sales/return-policy/");
        return data;
    },
    updateReturnPolicy: async (
        input: Partial<ReturnPolicy>,
    ): Promise<ReturnPolicy> => {
        const { data } = await api.patch<ReturnPolicy>(
            "/sales/return-policy/",
            input,
        );
        return data;
    },
    approveReturn: async (returnId: number, note?: string): Promise<SalesReturn> => {
        const { data } = await api.post<SalesReturn>(
            `/sales/returns/${returnId}/approve/`,
            { note },
        );
        return data;
    },
    rejectReturn: async (returnId: number, reason: string): Promise<SalesReturn> => {
        const { data } = await api.post<SalesReturn>(
            `/sales/returns/${returnId}/reject/`,
            { reason },
        );
        return data;
    },
    returnsAnalytics: async (
        dateFrom?: string,
        dateTo?: string,
    ): Promise<ReturnsAnalytics> => {
        const params = new URLSearchParams();
        if (dateFrom) params.set("date_from", dateFrom);
        if (dateTo) params.set("date_to", dateTo);
        const query = params.toString();
        const { data } = await api.get<ReturnsAnalytics>(
            `/sales/returns/analytics/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    returnsDashboard: async (
        dateFrom?: string,
        dateTo?: string,
    ): Promise<ReturnsDashboard> => {
        const params = new URLSearchParams();
        if (dateFrom) params.set("date_from", dateFrom);
        if (dateTo) params.set("date_to", dateTo);
        const query = params.toString();
        const { data } = await api.get<ReturnsDashboard>(
            `/sales/returns/dashboard/${query ? `?${query}` : ""}`,
        );
        return data;
    },
    returns: async (): Promise<SalesReturn[]> => {
        const { data } = await api.get<SalesReturn[]>("/sales/returns/");
        return data;
    },
    createReturn: async (input: {
        sale_id: number;
        reason: string;
        items: { sale_item_id: number; quantity: string }[];
    }): Promise<SalesReturn> => {
        const { data } = await api.post<SalesReturn>("/sales/returns/create/", input);
        return data;
    },
    completeReturn: async (returnId: number): Promise<SalesReturn> => {
        const { data } = await api.post<SalesReturn>(`/sales/returns/${returnId}/complete/`);
        return data;
    },
    refundReturn: async (
        returnId: number,
        input: { amount: string; payment_method: "cash" | "mpesa" | "bank"; reference?: string | null },
    ) => {
        const { data } = await api.post(`/sales/returns/${returnId}/refund/`, input);
        return data;
    },
    createExchange: async (
        returnId: number,
        input: { product_id: number; variant_id?: number | null; quantity: string; unit_price: string },
    ) => {
        const { data } = await api.post(`/sales/returns/${returnId}/exchange/`, input);
        return data;
    },
    salespersonPerformance: async (
        dateFrom?: string,
        dateTo?: string,
    ): Promise<SalespersonPerformance[]> => {
        const params = new URLSearchParams();
        if (dateFrom) params.set("date_from", dateFrom);
        if (dateTo) params.set("date_to", dateTo);
        const query = params.toString();
        const { data } = await api.get<SalespersonPerformance[]>(
            `/sales/salesperson-performance/${query ? `?${query}` : ""}`,
        );

        return data;
    },
    commissionSettlements: async (): Promise<CommissionSettlement[]> => {
        const { data } = await api.get<CommissionSettlement[]>(
            "/sales/commission-settlements/",
        );
        return data;
    },
    settleCommission: async (input: {
        salesperson_id: number;
        amount: string;
        payment_method: "cash" | "mpesa" | "bank";
        reference?: string | null;
        note?: string | null;
    }): Promise<CommissionSettlement> => {
        const { data } = await api.post<CommissionSettlement>(
            "/sales/commission-settlements/",
            input,
        );
        return data;
    },
};

export interface CustomerCreateInput {
    name: string;
    phone?: string | null;
    email?: string | null;
    town?: string | null;
}

export interface CustomerUpdateInput {
    name?: string;
    phone?: string | null;
    email?: string | null;
    town?: string | null;
    notes?: string | null;
    is_active?: boolean;
    allow_credit?: boolean;
    credit_limit?: string;
    credit_days?: number;
}

export interface CRMDashboard {
    total_customers: number; active_customers: number; loyalty_members: number;
    outstanding_credit: string; overdue_followups: number; upcoming_followups: number;
    open_quotations: number; segments: number;
}

export interface CustomerImportResult { imported: number; updated: number; errors: { row: number; detail: string }[]; }

export const customerApi = {
    dashboard: async (): Promise<CRMDashboard> => (await api.get<CRMDashboard>("/customers/dashboard/")).data,
    exportCsv: async (): Promise<void> => {
        const data = (await api.get("/customers/export/", { responseType: "blob" })).data;
        const url = URL.createObjectURL(data); const anchor = document.createElement("a");
        anchor.href = url; anchor.download = "dukaos-customers.csv"; anchor.click(); URL.revokeObjectURL(url);
    },
    downloadImportTemplate: async (): Promise<void> => {
        const data = (await api.get("/customers/import-template/", { responseType: "blob" })).data;
        const url = URL.createObjectURL(data); const anchor = document.createElement("a");
        anchor.href = url; anchor.download = "dukaos-customer-import.csv"; anchor.click(); URL.revokeObjectURL(url);
    },
    importCsv: async (file: File): Promise<CustomerImportResult> => {
        const form = new FormData(); form.append("file", file);
        return (await api.post<CustomerImportResult>("/customers/import/", form, { headers: { "Content-Type": "multipart/form-data" } })).data;
    },
    approveCreditOverride: async (
        customerId: number,
        input: { amount: string; reason: string },
    ): Promise<CreditOverrideResponse> => {
        const { data } = await api.post<CreditOverrideResponse>(
            `/customers/${customerId}/credit-override/`,
            input,
        );
        return data;
    },
    list: async (search?: string, activeOnly = false): Promise<Customer[]> => {
        const { data } = await api.get<Customer[]>("/customers/", {
            params: { search: search?.trim() || undefined, active: activeOnly ? "true" : undefined },
        });
        return data;
    },
    get: async (customerId: number): Promise<Customer> => {
        const { data } = await api.get<Customer>(`/customers/${customerId}/`);
        return data;
    },
    quickCreate: async (input: CustomerCreateInput): Promise<Customer> => {
        const { data } = await api.post<Customer>("/customers/quick-create/", input);
        return data;
    },
    update: async (customerId: number, input: CustomerUpdateInput): Promise<Customer> => {
        const { data } = await api.patch<Customer>(`/customers/${customerId}/`, input);
        return data;
    },
    sales: async (customerId: number): Promise<Sale[]> => {
        const { data } = await api.get<Sale[]>(`/customers/${customerId}/sales/`);
        return data;
    },
    repay: async (customerId: number, input: DebtRepaymentInput): Promise<DebtRepaymentResponse> => {
        const { data } = await api.post<DebtRepaymentResponse>(`/customers/${customerId}/repay/`, input);
        return data;
    },
    debtHistory: async (customerId: number): Promise<CustomerDebtTransaction[]> => {
        const { data } = await api.get<CustomerDebtTransaction[]>(`/customers/${customerId}/debt-history/`);
        return data;
    },
    agingSummary: async (): Promise<CustomerAgingSummary> => {
        const { data } = await api.get<CustomerAgingSummary>("/customers/aging-summary/");
        return data;
    },
    creditReminders: async (customerId: number): Promise<CreditReminder[]> => {
        const { data } = await api.get<CreditReminder[]>(`/customers/${customerId}/credit-reminders/`);
        return data;
    },
    createCreditReminder: async (customerId: number, input: { channel: "sms" | "whatsapp" | "call" | "manual"; message: string }): Promise<CreditReminder> => {
        const { data } = await api.post<CreditReminder>(`/customers/${customerId}/credit-reminders/`, input);
        return data;
    },
};


/* =====================================================
   CUSTOMER CRM
   ===================================================== */

export type CustomerCRMActivityType =
    | "note"
    | "call"
    | "whatsapp"
    | "sms"
    | "email"
    | "visit"
    | "sale"
    | "quotation"
    | "payment"
    | "follow_up"
    | "other";

export interface CustomerCRMActivity {
    id: number;
    customer: number;
    branch: number | null;
    activity_type: CustomerCRMActivityType;
    subject: string;
    description: string;
    occurred_at: string;
    follow_up_at: string | null;
    completed: boolean;
    created_by: number | null;
    created_by_name: string | null;
    created_at: string;
}

export interface CustomerSegment {
    id: number;
    name: string;
    description: string;
    color: string;
    is_active: boolean;
    customers: number[];
    customer_count: number;
    created_at: string;
    updated_at: string;
}

export interface CustomerLoyaltyTransaction {
    id: number;
    transaction_type:
        | "earn"
        | "redeem"
        | "adjustment"
        | "reversal"
        | "redemption_restore"
        | "expiry";
    points: number;
    balance_after: number;
    branch: number | null;
    sale: number | null;
    reference: string;
    notes: string;
    created_by: number | null;
    created_at: string;
}

export interface CustomerLoyaltyAccount {
    id: number;
    customer: number;
    customer_name: string;
    points_balance: number;
    lifetime_points_earned: number;
    lifetime_points_redeemed: number;
    is_active: boolean;
    joined_at: string;
    updated_at: string;
    transactions: CustomerLoyaltyTransaction[];
    expiring_points: number;
    next_expiry_at: string | null;
}

export interface LoyaltyProgramSettings {
    enabled: boolean;
    spend_per_point: string;
    minimum_sale_amount: string;
    points_expiry_days: number;

    value_per_point: string;
    minimum_redemption_points: number;
    max_redemption_percent: string;
}

export interface LoyaltyCampaign {
    id: number; branch: number | null; branch_name: string | null; name: string;
    points_multiplier: string; starts_at: string; ends_at: string; is_active: boolean;
    created_at: string; updated_at: string;
}

export interface CustomerQuotationItem {
    id: number;
    product: number;
    product_name: string;
    description: string;
    quantity: string;
    unit_price: string;
    discount_amount: string;
    tax_amount: string;
    line_total: string;
}

export type CustomerQuotationStatus =
    | "draft"
    | "sent"
    | "accepted"
    | "rejected"
    | "expired"
    | "converted"
    | "cancelled";

export interface CustomerQuotation {
    id: number;
    quotation_number: string;
    customer: number;
    customer_name: string;
    branch: number;
    branch_name: string;
    status: CustomerQuotationStatus;
    quotation_date: string;
    valid_until: string | null;
    subtotal: string;
    discount_total: string;
    tax_total: string;
    total: string;
    notes: string;
    terms: string;
    converted_sale: number | null;
    items: CustomerQuotationItem[];
    created_at: string;
    updated_at: string;
}

export interface CustomerCRMOverview {
    customer_id: number;
    activities: CustomerCRMActivity[];
    segments: CustomerSegment[];
    loyalty: CustomerLoyaltyAccount;
    quotations: CustomerQuotation[];
}

export interface CustomerQuotationCreateInput {
    customer: number;
    branch: number;
    valid_until?: string | null;
    notes?: string;
    terms?: string;
    items: Array<{
        product: number;
        description?: string;
        quantity: string;
        unit_price: string;
        discount_amount?: string;
        tax_amount?: string;
    }>;
}

export const customerCrmApi = {
    overview: async (
        customerId: number,
    ): Promise<CustomerCRMOverview> => {
        const { data } =
            await api.get<CustomerCRMOverview>(
                `/customers/${customerId}/crm-overview/`,
            );

        return data;
    },

    activities: async (
        customerId: number,
    ): Promise<CustomerCRMActivity[]> => {
        const { data } =
            await api.get<CustomerCRMActivity[]>(
                `/customers/${customerId}/activities/`,
            );

        return data;
    },

    createActivity: async (
        customerId: number,
        input: {
            branch?: number | null;
            activity_type: CustomerCRMActivityType;
            subject: string;
            description?: string;
            occurred_at?: string;
            follow_up_at?: string | null;
            completed?: boolean;
        },
    ): Promise<CustomerCRMActivity> => {
        const { data } =
            await api.post<CustomerCRMActivity>(
                `/customers/${customerId}/activities/`,
                input,
            );

        return data;
    },

    segments: async (): Promise<CustomerSegment[]> => {
        const { data } =
            await api.get<CustomerSegment[]>(
                "/customers/segments/",
            );

        return data;
    },

    createSegment: async (
        input: {
            name: string;
            description?: string;
            color?: string;
            is_active?: boolean;
            customers?: number[];
        },
    ): Promise<CustomerSegment> => {
        const { data } =
            await api.post<CustomerSegment>(
                "/customers/segments/",
                input,
            );

        return data;
    },

    updateSegment: async (
        segmentId: number,
        input: Partial<{
            name: string;
            description: string;
            color: string;
            is_active: boolean;
            customers: number[];
        }>,
    ): Promise<CustomerSegment> => {
        const { data } =
            await api.patch<CustomerSegment>(
                `/customers/segments/${segmentId}/`,
                input,
            );

        return data;
    },

    deleteSegment: async (
        segmentId: number,
    ): Promise<void> => {
        await api.delete(
            `/customers/segments/${segmentId}/`,
        );
    },

    loyaltySettings: async (): Promise<LoyaltyProgramSettings> => {
        const { data } =
            await api.get<LoyaltyProgramSettings>(
                "/customers/loyalty/settings/",
            );

        return data;
    },

    updateLoyaltySettings: async (
        input: Partial<LoyaltyProgramSettings>,
    ): Promise<LoyaltyProgramSettings> => {
        const { data } =
            await api.patch<LoyaltyProgramSettings>(
                "/customers/loyalty/settings/",
                input,
            );

        return data;
    },

    updateActivity: async (customerId: number, activityId: number, input: Partial<CustomerCRMActivity>): Promise<CustomerCRMActivity> => {
        return (await api.patch<CustomerCRMActivity>(`/customers/${customerId}/activities/${activityId}/`, input)).data;
    },

    communicate: async (customerId: number, input: { channel: "email" | "sms" | "whatsapp" | "call"; subject?: string; message: string }): Promise<{ status: string; activity: CustomerCRMActivity }> => {
        return (await api.post(`/customers/${customerId}/communicate/`, input)).data;
    },

    loyaltyCampaigns: async (): Promise<LoyaltyCampaign[]> => {
        const { data } = await api.get<LoyaltyCampaign[]>("/customers/loyalty/campaigns/");
        return data;
    },

    createLoyaltyCampaign: async (input: Omit<LoyaltyCampaign, "id" | "branch_name" | "created_at" | "updated_at">): Promise<LoyaltyCampaign> => {
        const { data } = await api.post<LoyaltyCampaign>("/customers/loyalty/campaigns/", input);
        return data;
    },

    deleteLoyaltyCampaign: async (campaignId: number): Promise<void> => {
        await api.delete(`/customers/loyalty/campaigns/${campaignId}/`);
    },

    loyalty: async (
        customerId: number,
    ): Promise<CustomerLoyaltyAccount> => {
        const { data } =
            await api.get<CustomerLoyaltyAccount>(
                `/customers/${customerId}/loyalty/`,
            );

        return data;
    },

    adjustLoyalty: async (
        customerId: number,
        input: {
            points: number;
            notes?: string;
        },
    ): Promise<CustomerLoyaltyAccount> => {
        const { data } =
            await api.post<CustomerLoyaltyAccount>(
                `/customers/${customerId}/loyalty/adjust/`,
                input,
            );

        return data;
    },

    quotations: async (
        options?: {
            customer?: number;
            status?: CustomerQuotationStatus;
        },
    ): Promise<CustomerQuotation[]> => {
        const { data } =
            await api.get<CustomerQuotation[]>(
                "/customers/quotations/",
                {
                    params: {
                        customer:
                            options?.customer || undefined,
                        status:
                            options?.status || undefined,
                    },
                },
            );

        return data;
    },

    quotation: async (
        quotationId: number,
    ): Promise<CustomerQuotation> => {
        const { data } =
            await api.get<CustomerQuotation>(
                `/customers/quotations/${quotationId}/`,
            );

        return data;
    },

    createQuotation: async (
        input: CustomerQuotationCreateInput,
    ): Promise<CustomerQuotation> => {
        const { data } =
            await api.post<CustomerQuotation>(
                "/customers/quotations/",
                input,
            );

        return data;
    },

    updateQuotation: async (
        quotationId: number,
        input: Partial<{
            status: CustomerQuotationStatus;
            valid_until: string | null;
            notes: string;
            terms: string;
        }>,
    ): Promise<CustomerQuotation> => {
        const { data } =
            await api.patch<CustomerQuotation>(
                `/customers/quotations/${quotationId}/`,
                input,
            );

        return data;
    },

    convertQuotation: async (
        quotationId: number,
        saleId: number,
    ): Promise<CustomerQuotation> => {
        const { data } =
            await api.post<CustomerQuotation>(
                `/customers/quotations/${quotationId}/convert/`,
                {
                    sale_id: saleId,
                },
            );

        return data;
    },
};

export interface Sale {
    id: number;
    sale_number: string;
    business: number;
    branch: number;
    cashier: number;
    cashier_name: string;
    salesperson: number | null;
    salesperson_name: string | null;
    commission_rate: string;
    commission_amount: string;
    customer: number | null;
    customer_name: string | null;
    customer_phone: string | null;
    status: "draft" | "payment_pending" | "completed" | "cancelled";
    is_held: boolean;
    hold_label: string | null;
    hold_note: string | null;
    subtotal: string;
    discount: string;
    tax: string;
    total: string;
    loyalty_points_redeemed: number;
    loyalty_redemption_value: string;
    amount_due_after_loyalty: string;
    credit_amount: string;
    received_amount: string;
    outstanding_amount: string;
    has_received_payment: boolean;
    receipt_print_count: number;
    refund_total: string;
    returned_item_count: number;
    outstanding_balance: string;
    receipt_status: "COMPLETED" | "PARTIALLY RETURNED" | "REFUNDED" | "VOIDED";
    items: SaleItem[];
    payments: SalePayment[];
    created_at: string;
    updated_at: string;
}

export interface POSPaymentInput {
    payment_method: "cash" | "mpesa" | "bank" | "card" | "cheque" | "credit";
    amount?: string;
    amount_received?: string;
    reference?: string | null;
    payment_details?: Record<string, unknown>;
    override_approval_id?: number | null;
}

export interface SalePaymentOverrideApproval {
    id: number;
    sale: number;
    sale_number: string;
    requested_by: number;
    requested_by_name: string;
    action: "manual_mpesa" | "restricted_payment_method" | "refund_method_change" | "manual_bank_reference" | "other";
    payment_method: string;
    amount: string | null;
    reference: string;
    reason: string;
    status: "pending" | "approved" | "rejected" | "used" | "expired" | "cancelled";
    reviewed_by: number | null;
    reviewed_by_name: string | null;
    review_note: string;
    reviewed_at: string | null;
    used_at: string | null;
    expires_at: string | null;
    created_at: string;
}

export type PaymentSettlement = {
    id: number;
    payment: number;
    payment_method: "card" | "cheque";
    sale_number: string;
    payment_reference: string | null;
    business: number;
    branch: number;
    status: "pending" | "settled" | "failed" | "cancelled";
    expected_amount: string;
    settled_amount: string | null;
    processing_fee: string;
    net_settled_amount: string | null;
    settlement_reference: string;
    settlement_date: string | null;
    failure_reason: string;
    recovery_customer: number | null;
    reviewed_by: number | null;
    reviewed_by_name: string | null;
    reviewed_at: string | null;
    created_at: string;
    updated_at: string;
};

export const paymentSettlementApi = {
    list: async (status?: string): Promise<PaymentSettlement[]> => (await api.get("/pos-sales/settlements/", { params: status ? { status } : undefined })).data,
    settle: async (id: number, payload: { settled_amount: string; processing_fee?: string; settlement_reference: string; settlement_date: string }): Promise<PaymentSettlement> => (await api.post(`/pos-sales/settlements/${id}/settle/`, payload)).data,
    fail: async (id: number, payload: { reason: string; recovery_customer_id?: number }): Promise<PaymentSettlement> => (await api.post(`/pos-sales/settlements/${id}/fail/`, payload)).data,
    providers: async ():Promise<PaymentProvider[]> => (await api.get("/pos-sales/payment-providers/")).data,
    createProvider: async (input:Partial<PaymentProvider>):Promise<PaymentProvider> => (await api.post("/pos-sales/payment-providers/",input)).data,
    importCsv: async (provider:number,file:File):Promise<SettlementImport> => {const form=new FormData();form.append("provider",String(provider));form.append("file",file);return (await api.post("/pos-sales/settlement-imports/",form,{headers:{"Content-Type":"multipart/form-data"}})).data;},
    operations: async ():Promise<PaymentOperations> => (await api.get("/pos-sales/payment-operations/")).data,
    dispute: async (input:{payment:number;dispute_type:"chargeback"|"reversal";amount:string;reason:string;external_reference?:string}) => (await api.post("/pos-sales/payment-operations/",input)).data,
};
export type PaymentProvider={id:number;name:string;provider_type:"card"|"bank"|"gateway";settlement_format:"csv"|"api";reference_column:string;amount_column:string;fee_column:string;date_column:string;is_active:boolean;created_at:string};
export type SettlementImport={id:number;provider:number;provider_name:string;filename:string;status:string;row_count:number;matched_count:number;exception_count:number;created_at:string};
export type PaymentOperations={settlements:Record<string,{count:number;amount:string}>;open_disputes:number;imports:SettlementImport[];disputes:{id:number;payment:number;sale_number:string;payment_method:string;dispute_type:string;amount:string;reason:string;status:string;external_reference:string;created_at:string}[]};

export type PaymentAuditLog = {
    id: number;
    sale: number | null;
    sale_number: string | null;
    payment: number | null;
    action: string;
    actor: number | null;
    actor_name: string | null;
    details: Record<string, unknown>;
    created_at: string;
};

export const paymentAuditApi = {
    list: async (): Promise<PaymentAuditLog[]> => (await api.get("/pos-sales/payment-audit/")).data,
};

export interface SaleReceiptPrintLog {
    id: number;
    sale: number;
    printed_by: number;
    printed_by_name: string;
    print_type: "original" | "reprint";
    printed_at: string;
}

export interface SaleReceiptPrintResponse {
    receipt: Sale;
    print_log: SaleReceiptPrintLog;
}

export interface POSOfflineProduct {
    id: number; name: string; sku: string | null; barcode: string | null; selling_price: string; tax_rate: string;
    category_id: number | null;
    variants: { id: number; sku: string | null; barcode: string | null; selling_price: string | null; is_active: boolean }[];
}
export interface POSOfflineCatalog { business_id: number; branch_id: number; generated_at: string; products: POSOfflineProduct[]; }
export type OfflineSaleConflictType = "price_changed" | "stock_shortage" | "product_missing" | "variant_missing" | "customer_missing" | "salesperson_missing" | "total_mismatch" | "shift_closed" | "business_day_closed" | "other";
export type OfflineSaleReviewStatus = "pending" | "resolved" | "rejected";
export interface OfflineSaleSyncReview {
    id: number; offline_id: string; sale_number: string; business: number; branch: number; branch_name: string; cashier: number; cashier_name: string;
    payload: { offline_id: string; sale_number: string; business_id: number; branch_id: number; cashier_id: number; customer_id?: number | null; salesperson_id?: number | null; items: { product_id: number; variant_id?: number | null; quantity: string; expected_unit_price: string }[]; expected_total: string; cash_received: string; created_at: string };
    conflict_type: OfflineSaleConflictType; conflict_message: string; status: OfflineSaleReviewStatus; reviewed_by: number | null; reviewed_by_name: string | null; reviewed_at: string | null; review_note: string; server_sale: number | null; created_at: string; updated_at: string;
}
export interface OfflineSaleReviewResolutionResponse { review: OfflineSaleSyncReview; sale: Sale | null; }

export interface SaleDiscountApproval {
    id: number;
    sale: number;
    sale_number: string;
    requested_by: number;
    requested_by_name: string;
    requested_percentage: string;
    requested_discount_amount: string;
    reason: string;
    status: "pending" | "approved" | "rejected" | "used" | "cancelled";
    approved_by: number | null;
    approved_by_name: string | null;
    approved_at: string | null;
    review_note: string;
    used_at: string | null;
    created_at: string;
}

export interface SalePriceOverrideApproval {
    id: number;
    sale: number;
    product: number;
    product_name: string;
    variant: number | null;
    variant_sku: string | null;
    original_price: string;
    requested_price: string;
    quantity: string;
    reason: string;
    status: "pending" | "approved" | "rejected" | "used" | "cancelled";
    requested_by: number;
    requested_by_name: string;
    approved_by: number | null;
    approved_by_name: string | null;
    approved_at: string | null;
    review_note: string;
    used_at: string | null;
    created_at: string;
}

export const posSalesApi = {
    health: async (): Promise<{ online: boolean; business_id: number; branch_id: number }> => {
        const { data } = await api.get("/pos-sales/health/", { timeout: 5000 }); return data;
    },
    offlineCatalog: async (): Promise<POSOfflineCatalog> => {
        const { data } = await api.get<POSOfflineCatalog>("/pos-sales/offline/catalog/"); return data;
    },
    syncOfflineSale: async (sale: OfflineQueuedSale): Promise<{ created: boolean; sale: Sale }> => {
        const { data } = await api.post("/pos-sales/offline/sync/", {
            offline_id: sale.offlineId, sale_number: sale.saleNumber, business_id: sale.businessId,
            branch_id: sale.branchId, cashier_id: sale.cashierId, shift_id: sale.shiftId, customer_id: sale.customerId,
            salesperson_id: sale.salespersonId,
            items: sale.items.map((item) => ({ product_id: item.productId, variant_id: item.variantId, quantity: item.quantity, expected_unit_price: item.expectedUnitPrice })),
            expected_total: sale.expectedTotal, cash_received: sale.payment.amountReceived, created_at: sale.createdAt,
            loyalty_points_to_redeem: sale.loyaltyPointsToRedeem || 0,
            expected_loyalty_value: sale.expectedLoyaltyValue || "0.00",
        }); return data;
    },
    offlineReviews: async (reviewStatus: OfflineSaleReviewStatus = "pending"): Promise<OfflineSaleSyncReview[]> => {
        const { data } = await api.get<OfflineSaleSyncReview[]>("/pos-sales/offline/reviews/", { params: { status: reviewStatus } }); return data;
    },
    offlineReview: async (reviewId: number): Promise<OfflineSaleSyncReview> => {
        const { data } = await api.get<OfflineSaleSyncReview>(`/pos-sales/offline/reviews/${reviewId}/`); return data;
    },
    resolveOfflineReview: async (reviewId: number, action: "retry" | "honor_offline_price" | "reject", note = ""): Promise<OfflineSaleReviewResolutionResponse> => {
        const { data } = await api.post<OfflineSaleReviewResolutionResponse>(`/pos-sales/offline/reviews/${reviewId}/resolve/`, { action, note }); return data;
    },
    receipts: async (search = ""): Promise<Sale[]> => {
        const { data } = await api.get<Sale[]>("/pos-sales/receipts/", { params: { search: search || undefined } });
        return data;
    },
    receipt: async (saleId: number): Promise<Sale> => {
        const { data } = await api.get<Sale>(`/pos-sales/receipts/${saleId}/`);
        return data;
    },
    printReceipt: async (saleId: number): Promise<SaleReceiptPrintResponse> => {
        const { data } = await api.post<SaleReceiptPrintResponse>(`/pos-sales/receipts/${saleId}/print/`, {});
        return data;
    },
    receiptPrintHistory: async (saleId: number): Promise<SaleReceiptPrintLog[]> => {
        const { data } = await api.get<SaleReceiptPrintLog[]>(`/pos-sales/receipts/${saleId}/print-history/`);
        return data;
    },
    recoverable: async (): Promise<Sale[]> => {
        const { data } = await api.get<Sale[]>("/pos-sales/recoverable/");
        return data;
    },
    recoverableDetail: async (saleId: number): Promise<Sale> => {
        const { data } = await api.get<Sale>(`/pos-sales/recoverable/${saleId}/`);
        return data;
    },
    completeRecovered: async (
        saleId: number,
        payments: POSPaymentInput[],
        creditOverrideId?: number | null,
    ): Promise<Sale> => {
        const { data } = await api.post<Sale>(
            `/pos-sales/recoverable/${saleId}/complete/`,
            { payments, credit_override_id: creditOverrideId ?? null },
        );
        return data;
    },
    get: async (saleId: number): Promise<Sale> => {
        const { data } = await api.get<Sale>(`/pos-sales/${saleId}/`);
        return data;
    },
    applyDiscounts: async (
        saleId: number,
        discounts: { item_id: number; amount: string; promotion_id?: number }[],
        approvalId?: number | null,
    ): Promise<Sale> => {
        const { data } = await api.post<Sale>(`/pos-sales/${saleId}/discounts/`, {
            discounts,
            approval_id: approvalId ?? null,
        });
        return data;
    },
    requestDiscountApproval: async (
        saleId: number,
        discounts: { item_id: number; amount: string; promotion_id?: number }[],
        reason: string,
    ): Promise<SaleDiscountApproval> => {
        const { data } = await api.post<SaleDiscountApproval>(
            `/pos-sales/${saleId}/discount-approval/`,
            { discounts, reason },
        );
        return data;
    },
    pendingDiscountApprovals: async (): Promise<SaleDiscountApproval[]> => {
        const { data } = await api.get<SaleDiscountApproval[]>(
            "/pos-sales/discount-approvals/pending/",
        );
        return data;
    },
    discountApproval: async (approvalId: number): Promise<SaleDiscountApproval> => {
        const { data } = await api.get<SaleDiscountApproval>(
            `/pos-sales/discount-approvals/${approvalId}/`,
        );
        return data;
    },
    reviewDiscountApproval: async (
        approvalId: number,
        decision: "approved" | "rejected",
        note = "",
    ): Promise<SaleDiscountApproval> => {
        const { data } = await api.post<SaleDiscountApproval>(
            `/pos-sales/discount-approvals/${approvalId}/review/`,
            { decision, note },
        );
        return data;
    },
    requestPriceOverride: async (
        saleId: number,
        input: { product_id: number; variant_id?: number | null; quantity: string; requested_price: string; reason: string },
    ): Promise<SalePriceOverrideApproval> => {
        const { data } = await api.post<SalePriceOverrideApproval>(`/pos-sales/${saleId}/price-override/`, input);
        return data;
    },
    priceOverride: async (approvalId: number): Promise<SalePriceOverrideApproval> => {
        const { data } = await api.get<SalePriceOverrideApproval>(`/pos-sales/price-overrides/${approvalId}/`);
        return data;
    },
    pendingPriceOverrides: async (): Promise<SalePriceOverrideApproval[]> => {
        const { data } = await api.get<SalePriceOverrideApproval[]>("/pos-sales/price-overrides/pending/");
        return data;
    },
    reviewPriceOverride: async (approvalId: number, decision: "approved" | "rejected", note = ""): Promise<SalePriceOverrideApproval> => {
        const { data } = await api.post<SalePriceOverrideApproval>(`/pos-sales/price-overrides/${approvalId}/review/`, { decision, note });
        return data;
    },
    requestPaymentOverride: async (
        saleId: number,
        input: { action: SalePaymentOverrideApproval["action"]; payment_method: string; amount?: string | null; reference?: string; reason: string },
    ): Promise<SalePaymentOverrideApproval> => {
        const { data } = await api.post<SalePaymentOverrideApproval>(`/pos-sales/${saleId}/payment-override/`, input);
        return data;
    },
    paymentOverride: async (approvalId: number): Promise<SalePaymentOverrideApproval> => {
        const { data } = await api.get<SalePaymentOverrideApproval>(`/pos-sales/payment-overrides/${approvalId}/`);
        return data;
    },
    pendingPaymentOverrides: async (): Promise<SalePaymentOverrideApproval[]> => {
        const { data } = await api.get<SalePaymentOverrideApproval[]>("/pos-sales/payment-overrides/pending/");
        return data;
    },
    reviewPaymentOverride: async (approvalId: number, decision: "approved" | "rejected", note = ""): Promise<SalePaymentOverrideApproval> => {
        const { data } = await api.post<SalePaymentOverrideApproval>(`/pos-sales/payment-overrides/${approvalId}/review/`, { decision, note });
        return data;
    },
    hold: async (payload: {
        label?: string;
        note?: string;
        customer_id?: number | null;
        items: { product_id: number; variant_id?: number | null; quantity: string }[];
    }): Promise<Sale> => {
        const { data } = await api.post<Sale>("/pos-sales/hold/", payload);
        return data;
    },
    held: async (): Promise<Sale[]> => {
        const { data } = await api.get<Sale[]>("/pos-sales/held/");
        return data;
    },
    resumeHeld: async (saleId: number): Promise<void> => {
        await api.post(`/pos-sales/held/${saleId}/resume/`);
    },
    cancelHeld: async (saleId: number): Promise<void> => {
        await api.post(`/pos-sales/held/${saleId}/cancel/`);
    },
    create: async (payload: {
        business: number;
        branch: number;
        sale_number: string;
        customer_id?: number | null;
        salesperson_id?: number | null;
    }): Promise<Sale> => {
        const { data } = await api.post<Sale>("/pos-sales/create/", payload);
        return data;
    },

    addItem: async (
        saleId: number,
        payload: {
            product_id: number;
            variant_id?: number | null;
            quantity: string;
            unit_price?: string;
            price_override_approval_id?: number | null;
        },
    ): Promise<Sale> => {
        const { data } = await api.post<Sale>(
            `/pos-sales/${saleId}/add-item/`,
            payload,
        );
        return data;
    },

    complete: async (
        saleId: number,
        payments: POSPaymentInput[],
        creditOverrideId?: number | null,
        loyaltyPoints = 0,
        etims?: { requested:boolean; buyer_kra_pin?:string; buyer_name?:string },
    ): Promise<Sale> => {
        const { data } = await api.post<Sale>(
            `/pos-sales/${saleId}/complete/`,
            {
                payments,
                credit_override_id: creditOverrideId ?? null,
                loyalty_points_to_redeem: loyaltyPoints,
                etims_requested: etims?.requested ?? false,
                buyer_kra_pin: etims?.buyer_kra_pin ?? "",
                buyer_name: etims?.buyer_name ?? "",
            },
        );
        return data;
    },

    cancel: async (saleId: number, reason = ""): Promise<Sale> => {
        const { data } = await api.post<Sale>(
            `/pos-sales/${saleId}/cancel/`,
            { reason },
        );
        return data;
    },
};

export interface StockAvailability {
    type: "product" | "variant";
    product_id: number;
    variant_id: number | null;
    quantity: string;
    minimum_quantity: string;
    in_stock: boolean;
    low_stock: boolean;
}

export interface StockSummary {
    quantity: string;
    minimum_quantity: string;
    in_stock: boolean;
    low_stock: boolean;
}

export interface VariantStockSummary extends StockSummary {
    product_id: number;
}

export interface BulkStockResponse {
    products: Record<string, StockSummary>;
    variants: Record<string, VariantStockSummary>;
}

export interface Warehouse {
    id: number; branch: number; branch_name: string; name: string; code: string;
    address: string; is_default: boolean; is_active: boolean; created_at: string; updated_at: string;
}

export interface InventoryStockRow {
    id: number; warehouse: number; product: number; product_name: string;
    quantity: string; minimum_quantity: string; maximum_quantity: string | null; updated_at: string;
}
export interface StockTransferItem { id:number;product:number;product_name:string;quantity_requested:string;quantity_dispatched:string;quantity_received:string; }
export interface StockTransfer { id:number;reference:string;source:number;source_name:string;destination:number;destination_name:string;status:string;notes:string;created_at:string;items:StockTransferItem[]; }
export interface StockCountItem { id:number;product:number;product_name:string;expected_quantity:string;counted_quantity:string;variance:string; }
export interface StockCount { id:number;reference:string;warehouse:number;warehouse_name:string;status:string;is_cycle_count:boolean;notes:string;created_at:string;items:StockCountItem[]; }
export interface InventoryResourceRow { id:number;warehouse:number;warehouse_name:string;product:number;product_name:string;quantity?:string;reference?:string;serial_number?:string;reason?:string;status:string;expires_at?:string|null;created_at:string; }
export interface InventoryInsights { valuation:string;active_reserved_quantity:string;transfer_summary:Record<string,number>;reorder_suggestions:{product:number;product_name:string;warehouse:number;warehouse_name:string;quantity:string;reorder_level:string;suggested_quantity:string}[];stock_ageing:{product_name:string;warehouse_name:string;quantity:string;age_days:number;value:string}[]; }

export const inventoryApi = {
    transfers: async ():Promise<StockTransfer[]> => (await api.get("/inventory/transfers/")).data,
    createTransfer: async (payload:{source:number;destination:number;notes:string;items:{product:number;quantity_requested:string}[]}):Promise<StockTransfer> => (await api.post("/inventory/transfers/",payload)).data,
    transferAction: async (id:number,action:string,payload:Record<string,unknown>={}):Promise<StockTransfer> => (await api.post(`/inventory/transfers/${id}/${action}/`,payload)).data,
    counts: async ():Promise<StockCount[]> => (await api.get("/inventory/counts/")).data,
    createCount: async (payload:{warehouse:number;is_cycle_count:boolean;notes:string;items:{product:number;counted_quantity:string}[]}):Promise<StockCount> => (await api.post("/inventory/counts/",payload)).data,
    countAction: async (id:number,action:string):Promise<StockCount> => (await api.post(`/inventory/counts/${id}/${action}/`)).data,
    resources: async (resource:"serials"|"reservations"|"dispositions"):Promise<InventoryResourceRow[]> => (await api.get(`/inventory/operations/${resource}/`)).data,
    createResource: async (resource:"serials"|"reservations"|"dispositions",payload:Record<string,unknown>):Promise<InventoryResourceRow> => (await api.post(`/inventory/operations/${resource}/`,payload)).data,
    resourceAction: async (resource:"reservations"|"dispositions",id:number,action:string):Promise<InventoryResourceRow> => (await api.post(`/inventory/operations/${resource}/${id}/${action}/`)).data,
    insights: async ():Promise<InventoryInsights> => (await api.get("/inventory/insights/")).data,
    warehouses: async (): Promise<Warehouse[]> => {
        const { data } = await api.get<Warehouse[]>("/inventory/warehouses/"); return data;
    },
    createWarehouse: async (input: { branch: number; name: string; code: string; address?: string; is_default?: boolean }): Promise<Warehouse> => {
        const { data } = await api.post<Warehouse>("/inventory/warehouses/", input); return data;
    },
    stock: async (warehouse?: number): Promise<{ products: InventoryStockRow[]; variants: InventoryStockRow[] }> => {
        const { data } = await api.get("/inventory/stock/", { params: { warehouse } }); return data;
    },
    adjust: async (input: { warehouse: number; product: number; quantity: string; reference?: string; notes?: string }) => {
        const { data } = await api.post("/inventory/adjustments/", input); return data;
    },
    availability: async (
        productId: number,
        variantId?: number | null,
    ): Promise<StockAvailability> => {
        const { data } = await api.get<StockAvailability>(
            "/inventory/availability/",
            { params: { product: productId, variant: variantId || undefined } },
        );
        return data;
    },

    bulk: async (productIds: number[]): Promise<BulkStockResponse> => {
        if (productIds.length === 0) return { products: {}, variants: {} };

        const { data } = await api.get<BulkStockResponse>("/inventory/bulk/", {
            params: { products: productIds.join(",") },
        });
        return data;
    },
};

export default api;

