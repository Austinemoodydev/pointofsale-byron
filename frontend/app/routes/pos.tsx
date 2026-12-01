import {
    useEffect,
    useMemo,
    useRef,
    useState,
    useDeferredValue,
    type FormEvent,
} from "react";
import { CircleCheck, Package, ShoppingCart, Star } from "lucide-react";

import AppLayout from "../components/layout/AppLayout";
import { useConfirm } from "../components/ui/ConfirmDialog";
import { useToast } from "../components/ui/Toast";
import { hasOpenModal, Modal } from "../components/ui/Modal";
import { useAuth } from "../context/AuthContext";
import { getLabels } from "../lib/businessPresets";
import { money, normaliseKenyanPhone } from "../lib/format";
import { cacheProducts, clearOfflineCart, getCachedProducts, getOfflineCart, getOfflineSales, queueOfflineSale, saveOfflineCart, updateOfflineSale, type OfflineQueuedSale } from "../lib/offline-db";
import { useOnlineStatus } from "../hooks/use-online-status";
import {
    authApi,
    businessSettingsApi,
    categoryApi,
    customerApi,
    customerCrmApi,
    inventoryApi,
    posSalesApi,
    productApi,
    productVariantApi,
    promotionApi,
    unitApi,
    salesApi,
    type BulkStockResponse,
    type BusinessConfiguration,
    type Category,
    type Customer,
    type CustomerLoyaltyAccount,
    type CustomerQuotation,
    type LoyaltyProgramSettings,
    type Product,
    type Promotion,
    type ProductLookupResult,
    type ProductVariant,
    type POSPaymentInput,
    type Sale,
    type Salesperson,
    type CashierShift,
    type CashDrawerMovement,
    type POSPaymentMethod,
    type POSPaymentMethodType,
    type SaleDiscountApproval,
    type SalePriceOverrideApproval,
    type SalePaymentOverrideApproval,
    type POSOfflineProduct,
    type SaleReceiptPrintLog,
    type OfflineSaleSyncReview,
    type CreateProductPayload,
    type MpesaConfiguration,
} from "../lib/api";
import { cashierStrings, type CashierLanguage } from "../lib/strings";

interface CartItem {
    key: string;
    product: Product;
    variant: ProductVariant | null;
    quantity: number;
    unitPrice: number;
    discountType: "none" | "fixed" | "percentage";
    discountValue: number;
    priceOverrideReason?: string;
    priceOverrideApproval?: SalePriceOverrideApproval | null;
    promotionId?: number;
    promotionName?: string;
}

function roundMoney(value: number) {
    return Math.round((value + Number.EPSILON) * 100) / 100;
}

export default function POS() {
    const confirm = useConfirm();
    const toast = useToast();
    const { user: currentUser } = useAuth();
    const isOnline = useOnlineStatus();
    const [serverReachable, setServerReachable] = useState(true);
    const posOnline = isOnline && serverReachable;
    const [code, setCode] = useState("");
    const [scanMessage, setScanMessage] = useState("");
    const [scanMessageType, setScanMessageType] = useState<"success" | "error" | "">("");
    const [result, setResult] =
        useState<ProductLookupResult | null>(null);
    const [cart, setCart] = useState<CartItem[]>([]);
    const [activePromotions, setActivePromotions] = useState<Promotion[]>([]);
    const [selectedCartIndex, setSelectedCartIndex] = useState(0);
    const [editingQuantityKey, setEditingQuantityKey] = useState<string | null>(null);
    const [error, setError] = useState("");
    const [isSearching, setIsSearching] = useState(false);
    const [showCheckout, setShowCheckout] = useState(false);
    const [paymentMethod, setPaymentMethod] =
        useState<POSPaymentMethodType | "split">("cash");
    const [availablePaymentMethods, setAvailablePaymentMethods] = useState<POSPaymentMethod[]>(() => {
        try { return JSON.parse(localStorage.getItem("dukaos-pos-payment-methods") || "[]") as POSPaymentMethod[]; } catch { return []; }
    });
    const [paymentMethodsLoading, setPaymentMethodsLoading] = useState(true);
    const [cashReceived, setCashReceived] = useState("");
    const [mpesaPhone, setMpesaPhone] = useState("");
    const [mpesaStatus, setMpesaStatus] = useState("");
    const [mpesaPaymentState, setMpesaPaymentState] = useState<"idle" | "waiting" | "success" | "failed" | "timed_out">("idle");
    const [mpesaCheckoutRequestId, setMpesaCheckoutRequestId] = useState("");
    const [mpesaPendingSaleId, setMpesaPendingSaleId] = useState<number | null>(null);
    const [mpesaStatusChecking, setMpesaStatusChecking] = useState(false);
    const [mpesaManualMode, setMpesaManualMode] = useState(false);
    const [mpesaReference, setMpesaReference] = useState("");
    const [mpesaConfigurations, setMpesaConfigurations] = useState<MpesaConfiguration[]>([]);
    const [quickAddOpen, setQuickAddOpen] = useState(false);
    const [quickAddCode, setQuickAddCode] = useState("");
    const [quickAddName, setQuickAddName] = useState("");
    const [quickAddPrice, setQuickAddPrice] = useState("");
    const [quickAddStock, setQuickAddStock] = useState("1");
    const [quickAddError, setQuickAddError] = useState("");
    const [quickAddSaving, setQuickAddSaving] = useState(false);
    const [favoriteIds, setFavoriteIds] = useState<number[]>([]);
    const [favoriteProducts, setFavoriteProducts] = useState<Product[]>([]);
    const [language, setLanguage] = useState<CashierLanguage>(() => localStorage.getItem("dukaos-pos-language") === "sw" ? "sw" : "en");
    const [helpOpen, setHelpOpen] = useState(false);
    const [supportWhatsApp, setSupportWhatsApp] = useState(() => localStorage.getItem("dukaos-support-whatsapp") || import.meta.env.VITE_DUKAOS_SUPPORT_WHATSAPP || "");
    const [coachStage, setCoachStage] = useState<number | null>(null);
    const [coachDismissed, setCoachDismissed] = useState(false);
    const t = cashierStrings[language];
    const [bankAmount, setBankAmount] = useState("");
    const [bankReference, setBankReference] = useState("");
    const [cardReference, setCardReference] = useState("");
    const [cardLast4, setCardLast4] = useState("");
    const [chequeNumber, setChequeNumber] = useState("");
    const [chequeBank, setChequeBank] = useState("");
    const [chequeDate, setChequeDate] = useState("");
    const [splitCash, setSplitCash] = useState("");
    const [splitMpesa, setSplitMpesa] = useState("");
    const [splitCredit, setSplitCredit] = useState("");
    const [splitBank, setSplitBank] = useState("");
    const [splitBankReference, setSplitBankReference] = useState("");
    const [splitCard, setSplitCard] = useState("");
    const [splitCardReference, setSplitCardReference] = useState("");
    const [splitCardLast4, setSplitCardLast4] = useState("");
    const [splitCheque, setSplitCheque] = useState("");
    const [splitChequeNumber, setSplitChequeNumber] = useState("");
    const [splitChequeBank, setSplitChequeBank] = useState("");
    const [splitChequeDate, setSplitChequeDate] = useState("");
    const [splitMpesaPhone, setSplitMpesaPhone] = useState("");
    const [splitMpesaStatus, setSplitMpesaStatus] = useState("");
    const [isCheckingOut, setIsCheckingOut] = useState(false);
    const checkoutLockRef = useRef(false);
    const [checkoutError, setCheckoutError] = useState("");
    const [checkoutRecoveryMessage, setCheckoutRecoveryMessage] = useState("");
    const [etimsRequested, setEtimsRequested] = useState(false);
    const [buyerKraPin, setBuyerKraPin] = useState("");
    const [completedSale, setCompletedSale] = useState<Sale | null>(null);
    const [showReceipts, setShowReceipts] = useState(false);
    const [recentReceipts, setRecentReceipts] = useState<Sale[]>([]);
    const [receiptSearch, setReceiptSearch] = useState("");
    const [receiptLoading, setReceiptLoading] = useState(false);
    const [receiptError, setReceiptError] = useState("");
    const [receiptHistory, setReceiptHistory] = useState<SaleReceiptPrintLog[]>([]);
    const [receiptHistorySale, setReceiptHistorySale] = useState<Sale | null>(null);
    const [products, setProducts] = useState<Product[]>([]);
    const [categories, setCategories] = useState<Category[]>([]);
    const [productSearch, setProductSearch] = useState("");
    const deferredProductSearch = useDeferredValue(productSearch);
    const [shortcutsOpen, setShortcutsOpen] = useState(false);
    const [announcement, setAnnouncement] = useState("");
    const [selectedCategory, setSelectedCategory] = useState<number | null>(null);
    const [productPage, setProductPage] = useState(1);
    const [productCount, setProductCount] = useState(0);
    const [isLoadingProducts, setIsLoadingProducts] = useState(false);
    const [productGridError, setProductGridError] = useState("");
    const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);
    const [selectedProductVariants, setSelectedProductVariants] =
        useState<ProductVariant[]>([]);
    const [isLoadingVariants, setIsLoadingVariants] = useState(false);
    const [stockData, setStockData] = useState<BulkStockResponse>({
        products: {},
        variants: {},
    });
    const [isLoadingStock, setIsLoadingStock] = useState(false);
    const [stockError, setStockError] = useState("");
    const [showHoldSale, setShowHoldSale] = useState(false);
    const [showHeldSales, setShowHeldSales] = useState(false);
    const [holdLabel, setHoldLabel] = useState("");
    const [holdNote, setHoldNote] = useState("");
    const [heldSales, setHeldSales] = useState<Sale[]>([]);
    const [isHoldingSale, setIsHoldingSale] = useState(false);
    const [isLoadingHeldSales, setIsLoadingHeldSales] = useState(false);
    const [holdError, setHoldError] = useState("");
    const [recoverableSales, setRecoverableSales] = useState<Sale[]>([]);
    const [selectedRecoverySale, setSelectedRecoverySale] = useState<Sale | null>(null);
    const [showRecoveryModal, setShowRecoveryModal] = useState(false);
    const [isLoadingRecoverableSales, setIsLoadingRecoverableSales] = useState(false);
    const [isCompletingRecovery, setIsCompletingRecovery] = useState(false);
    const [recoveryPaymentMethod, setRecoveryPaymentMethod] = useState<"cash" | "bank" | "credit">("cash");
    const [recoveryCashReceived, setRecoveryCashReceived] = useState("");
    const [recoveryBankReference, setRecoveryBankReference] = useState("");
    const [recoveryError, setRecoveryError] = useState("");
    const [saleDiscountType, setSaleDiscountType] = useState<"none" | "fixed" | "percentage">("none");
    const [saleDiscountValue, setSaleDiscountValue] = useState(0);
    const [discountError, setDiscountError] = useState("");
    const [discountApproval, setDiscountApproval] = useState<SaleDiscountApproval | null>(null);
    const [discountApprovalReason, setDiscountApprovalReason] = useState("");
    const [requestingDiscountApproval, setRequestingDiscountApproval] = useState(false);
    const [priceOverrideItemKey, setPriceOverrideItemKey] = useState<string | null>(null);
    const [overridePrice, setOverridePrice] = useState("");
    const [priceOverrideReason, setPriceOverrideReason] = useState("");
    const [offlineQueue, setOfflineQueue] = useState<OfflineQueuedSale[]>([]);
    const [isSyncingOffline, setIsSyncingOffline] = useState(false);
    const [offlineReviews, setOfflineReviews] = useState<OfflineSaleSyncReview[]>([]);
    const [showOfflineReviews, setShowOfflineReviews] = useState(false);
    const [selectedOfflineReview, setSelectedOfflineReview] = useState<OfflineSaleSyncReview | null>(null);
    const [offlineReviewLoading, setOfflineReviewLoading] = useState(false);
    const [offlineReviewResolving, setOfflineReviewResolving] = useState(false);
    const [offlineReviewError, setOfflineReviewError] = useState("");
    const [offlineReviewNote, setOfflineReviewNote] = useState("");
    const [offlineReviewStatusFilter, setOfflineReviewStatusFilter] = useState<"pending" | "resolved" | "rejected">("pending");
    const [businessConfig, setBusinessConfig] = useState<BusinessConfiguration | null>(null);
    const labels = getLabels(businessConfig?.business.business_type);
    const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);

    const [customerLoyalty, setCustomerLoyalty] =
        useState<CustomerLoyaltyAccount | null>(null);

    const [loyaltySettings, setLoyaltySettings] =
        useState<LoyaltyProgramSettings | null>(null);

    const [loyaltyLoading, setLoyaltyLoading] =
        useState(false);
    const [loyaltyPointsToRedeem, setLoyaltyPointsToRedeem] = useState(0);

    const [sourceQuotation, setSourceQuotation] = useState<CustomerQuotation | null>(null);
    const [quotationLoadError, setQuotationLoadError] = useState("");
    const [quotationLoaded, setQuotationLoaded] = useState(false);
    const [salespersons, setSalespersons] = useState<Salesperson[]>([]);
    const [selectedSalespersonId, setSelectedSalespersonId] = useState<number | null>(null);
    const [creditOverrideId, setCreditOverrideId] = useState<number | null>(null);
    const [overrideReason, setOverrideReason] = useState("");
    const [isApprovingOverride, setIsApprovingOverride] = useState(false);
    const [paymentOverrideApprovals, setPaymentOverrideApprovals] = useState<SalePaymentOverrideApproval[]>([]);
    const [paymentOverrideContext, setPaymentOverrideContext] = useState<{ saleId: number; paymentMethod: string; amount: string; reference: string } | null>(null);
    const [paymentOverrideReason, setPaymentOverrideReason] = useState("");
    const [showPaymentOverride, setShowPaymentOverride] = useState(false);
    const [requestingPaymentOverride, setRequestingPaymentOverride] = useState(false);
    const [showCustomerSelector, setShowCustomerSelector] = useState(false);
    const [customerSearch, setCustomerSearch] = useState("");
    const [customers, setCustomers] = useState<Customer[]>([]);
    const [isLoadingCustomers, setIsLoadingCustomers] = useState(false);
    const [customerError, setCustomerError] = useState("");
    const [showQuickCustomer, setShowQuickCustomer] = useState(false);
    const [quickCustomerName, setQuickCustomerName] = useState("");
    const [quickCustomerPhone, setQuickCustomerPhone] = useState("");
    const [quickCustomerEmail, setQuickCustomerEmail] = useState("");
    const [quickCustomerTown, setQuickCustomerTown] = useState("");
    const [isCreatingCustomer, setIsCreatingCustomer] = useState(false);
    const [cashierShift, setCashierShift] = useState<CashierShift | null>(null);
    const [shiftOpen, setShiftOpen] = useState(() => localStorage.getItem("dukaos-pos-shift-open") === "true");
    const [openingFloat, setOpeningFloat] = useState("");
    const [showOpenShiftModal, setShowOpenShiftModal] = useState(false);
    const [isOpeningShift, setIsOpeningShift] = useState(false);
    const [shiftError, setShiftError] = useState("");
    const [cashDrawerMovements, setCashDrawerMovements] = useState<CashDrawerMovement[]>([]);
    const [showCashMovementModal, setShowCashMovementModal] = useState(false);
    const [movementType, setMovementType] = useState<"cash_in" | "cash_out" | "petty_cash">("cash_in");
    const [movementAmount, setMovementAmount] = useState("");
    const [movementReason, setMovementReason] = useState("");
    const [movementReference, setMovementReference] = useState("");
    const [isSavingMovement, setIsSavingMovement] = useState(false);
    const [showCloseShiftModal, setShowCloseShiftModal] = useState(false);
    const [showShiftPanel, setShowShiftPanel] = useState(false);
    const [countedCash, setCountedCash] = useState("");
    const [closingNote, setClosingNote] = useState("");
    const [closingSummary, setClosingSummary] = useState<CashierShift | null>(null);
    const [isClosingShift, setIsClosingShift] = useState(false);
    const [shiftHistory, setShiftHistory] = useState<CashierShift[]>([]);
    const [showShiftHistory, setShowShiftHistory] = useState(false);
    const [isLoadingShiftHistory, setIsLoadingShiftHistory] = useState(false);
    const inputRef = useRef<HTMLInputElement>(null);
    const lookupLockRef = useRef(false);
    const lastScanRef = useRef<{ code: string; at: number } | null>(null);
    const cashAmountRef = useRef<HTMLInputElement>(null);
    const checkoutConfirmRef = useRef<HTMLButtonElement>(null);
    const receiptCloseRef = useRef<HTMLButtonElement>(null);
    const productSearchRef = useRef<HTMLInputElement>(null);
    const cartRowRefs = useRef<Record<string, HTMLDivElement | null>>({});

    useEffect(() => {
        if (cart.length === 0) { setSelectedCartIndex(0); return; }
        if (selectedCartIndex >= cart.length) setSelectedCartIndex(cart.length - 1);
    }, [cart.length, selectedCartIndex]);

    useEffect(() => {
        inputRef.current?.focus();
    }, []);

    useEffect(() => {
        if (!currentUser?.business_id) return;
        const key = `dukaos-pos-favorites-${currentUser.business_id}`;
        try {
            setFavoriteIds(JSON.parse(localStorage.getItem(key) || "[]") as number[]);
            setFavoriteProducts(JSON.parse(localStorage.getItem(`${key}-products`) || "[]") as Product[]);
        } catch { setFavoriteIds([]); setFavoriteProducts([]); }
    }, [currentUser?.business_id]);

    useEffect(() => { localStorage.setItem("dukaos-pos-language", language); }, [language]);
    useEffect(() => {
        if (!currentUser?.id) return;
        const seen = localStorage.getItem(`dukaos-pos-coachmarks-${currentUser.id}`) === "done";
        setCoachDismissed(seen);
        setCoachStage(seen ? null : 1);
    }, [currentUser?.id]);
    useEffect(() => {
        if (coachDismissed) return;
        if (completedSale) { setCoachStage(4); return; }
        if (cart.length > 0) { setCoachStage(3); return; }
        if (shiftOpen) setCoachStage((stage) => stage === null ? null : 2);
    }, [shiftOpen, cart.length, completedSale, coachDismissed]);
    useEffect(() => {
        if (!posOnline) return;
        void salesApi.getMpesaConfigurations().then(setMpesaConfigurations).catch(() => setMpesaConfigurations([]));
    }, [posOnline, currentUser?.business_id]);

    function setFavorite(product: Product) {
        if (!currentUser?.business_id) return;
        const key = `dukaos-pos-favorites-${currentUser.business_id}`;
        setFavoriteIds((current) => {
            const next = current.includes(product.id) ? current.filter((id) => id !== product.id) : [...current, product.id];
            localStorage.setItem(key, JSON.stringify(next));
            return next;
        });
        setFavoriteProducts((current) => {
            const next = current.some((item) => item.id === product.id) ? current.filter((item) => item.id !== product.id) : [...current, product];
            localStorage.setItem(`${key}-products`, JSON.stringify(next));
            return next;
        });
    }

    function finishCoachmarks() {
        if (currentUser?.id) localStorage.setItem(`dukaos-pos-coachmarks-${currentUser.id}`, "done");
        setCoachDismissed(true); setCoachStage(null);
    }

    async function checkMpesaAfterTimeout() {
        if (!mpesaCheckoutRequestId || !mpesaPendingSaleId) return;
        setMpesaStatusChecking(true);
        try {
            const result = await salesApi.mpesaSTKStatus(mpesaCheckoutRequestId);
            if (result.status === "pending") { setMpesaPaymentState("timed_out"); setMpesaStatus("Still waiting for Safaricom. Check again before retrying; do not charge the customer twice."); return; }
            if (result.status === "success") {
                const sale = await posSalesApi.get(mpesaPendingSaleId);
                if (sale.status === "completed") {
                    setCompletedSale(sale); setShowCheckout(false); setCart([]); setSelectedCustomer(null); setMpesaPaymentState("success"); setMpesaStatus("Payment confirmed successfully."); setCheckoutError("");
                    await loadCashierShift();
                } else {
                    setMpesaPaymentState("success"); setMpesaStatus("Safaricom confirmed payment, but the sale is not marked complete yet. Do not charge again; ask a manager to verify it.");
                }
                return;
            }
            if (result.status !== "failed" && result.status !== "cancelled") {
                setMpesaPaymentState("timed_out"); setMpesaStatus(result.response_description || "Safaricom has not confirmed this payment. Do not charge the customer again until it is resolved."); return;
            }
            await posSalesApi.cancel(mpesaPendingSaleId, "M-PESA payment failed");
            setMpesaPaymentState("failed"); setMpesaStatus(result.response_description || "M-PESA did not confirm payment. You may retry or use the till fallback.");
            setMpesaCheckoutRequestId(""); setMpesaPendingSaleId(null);
        } catch (err: any) {
            setMpesaPaymentState("timed_out"); setMpesaStatus(err?.response?.data?.detail || "Unable to verify payment status. Do not charge the customer again until status is confirmed.");
        } finally { setMpesaStatusChecking(false); }
    }

    async function createQuickAddProduct(event?: FormEvent) {
        event?.preventDefault();
        if (!posOnline || !currentUser?.business_id) { setQuickAddError("Reconnect to the internet before creating a product."); return; }
        const price = Number(quickAddPrice); const stock = Number(quickAddStock);
        if (!quickAddName.trim() || !Number.isFinite(price) || price <= 0 || !Number.isFinite(stock) || stock <= 0) {
            setQuickAddError("Enter a product name, a price above zero, and opening stock above zero."); return;
        }
        setQuickAddSaving(true); setQuickAddError("");
        try {
            const [knownCategories, knownUnits] = await Promise.all([categoryApi.list(), unitApi.list()]);
            const category = knownCategories[0] || await categoryApi.create({ name: "Quick Add", is_active: true });
            const unit = knownUnits.find((item) => item.abbreviation.toLowerCase() === "each") || await unitApi.create({ name: "Each", abbreviation: "each", is_active: true });
            const sku = `POS-${Date.now()}`;
            const payload: CreateProductPayload = {
                category: category.id, brand: null, unit: unit.id, name: quickAddName.trim(), sku,
                barcode: quickAddCode || null, cost_price: "0", selling_price: price.toFixed(2), tax_rate: businessConfig?.tax_settings.tax_enabled ? businessConfig.tax_settings.default_tax_rate : "0",
                track_stock: true, reorder_level: "0", is_active: true,
            };
            const product = await productApi.create(payload);
            const warehouses = await inventoryApi.warehouses();
            const warehouse = warehouses.find((item) => item.is_default) || warehouses[0];
            if (!warehouse) throw new Error("Product was created, but no stock location is available. Add stock from Inventory before selling it.");
            await inventoryApi.adjust({ warehouse: warehouse.id, product: product.id, quantity: String(stock), reference: "POS-QUICK-ADD", notes: "Opening stock entered at POS" });
            setProducts((current) => [product, ...current]);
            setProductCount((count) => count + 1);
            setStockData((current) => ({ ...current, products: { ...current.products, [String(product.id)]: { quantity: String(stock), in_stock: true } as any } }));
            setQuickAddOpen(false); setQuickAddName(""); setQuickAddPrice(""); setQuickAddStock("1");
            addLookupToCart({ type: "product", product, variant: null });
            toast.success(`${product.name} created and added to this sale.`);
        } catch (err: any) {
            setQuickAddError(err?.response?.data?.detail || err?.message || "Could not create this product.");
        } finally { setQuickAddSaving(false); }
    }

    function focusScanner(select = false) {
        window.setTimeout(() => { const input = inputRef.current; if (!input) return; input.focus(); if (select) input.select(); }, 0);
    }

    function focusCashAmount() {
        window.setTimeout(() => { cashAmountRef.current?.focus(); cashAmountRef.current?.select(); }, 0);
    }

    function showScanFeedback(message: string, type: "success" | "error") {
        setScanMessage(message); setScanMessageType(type);
        setAnnouncement(message);
        window.setTimeout(() => { setScanMessage(""); setScanMessageType(""); }, 1800);
    }

    function getCheckoutFailureMessage(checkoutFailure: any) {
        const status = checkoutFailure?.response?.status;
        const detail = checkoutFailure?.response?.data?.detail;
        if (status === 401 || status === 403) return "Your session or permission is no longer valid. Re-authenticate before continuing.";
        if (!checkoutFailure?.response) return "The server did not respond. Do not repeat the payment immediately. The POS will check whether the sale was already recorded.";
        if (status === 409) return detail || "The sale could not be completed because its state changed. Check recovery before retrying.";
        if (status === 400) return detail || "The sale could not be completed. Review the payment and cart details.";
        if (status >= 500) return "The server encountered an error. The POS will check whether the sale requires recovery before another payment attempt.";
        return detail || "Checkout failed. Verify the sale status before trying again.";
    }

    async function checkCheckoutRecovery() {
        if (!posOnline) return;
        try {
            const recoverable = await posSalesApi.recoverable();
            if (Array.isArray(recoverable) && recoverable.length) { setRecoverableSales(recoverable); setShowRecoveryModal(true); }
        } catch (recoveryCheckError) { console.error("Unable to check recoverable sales", recoveryCheckError); }
    }

    async function loadCashierShift() {
        try {
            setShiftError("");
            const data = await salesApi.registerCurrent();
            setCashierShift(data.shift);
            setShiftOpen(data.open);
            localStorage.setItem("dukaos-pos-shift-open", String(data.open));
        } catch (loadError) {
            console.error(loadError);
            setShiftError("Unable to load cashier shift status.");
        }
    }

    async function loadPaymentMethods(options: { preserveSelection?: boolean } = {}) {
        try {
            setPaymentMethodsLoading(true);
            const methods = await salesApi.paymentMethods();
            setAvailablePaymentMethods(methods);
            localStorage.setItem("dukaos-pos-payment-methods", JSON.stringify(methods));
            const defaultMethod = methods.find((method) => method.is_default) ?? methods[0];
            if (defaultMethod && !options.preserveSelection) setPaymentMethod(defaultMethod.method_type);
        } catch (loadError) {
            console.error("Unable to load payment methods", loadError);
            if (!availablePaymentMethods.length) setAvailablePaymentMethods([{ id: -1, branch: null, branch_name: null, name: "Cash", method_type: "cash", is_active: true, is_default: true, requires_manager: false }]);
        } finally {
            setPaymentMethodsLoading(false);
        }
    }

    function paymentMethodEnabled(type: POSPaymentMethodType) {
        return availablePaymentMethods.some((method) => method.method_type === type);
    }

    const splitAvailable = availablePaymentMethods.length >= 2;

    async function loadCashDrawerMovements() {
        try {
            setCashDrawerMovements(await salesApi.cashDrawerMovements());
        } catch (loadError) {
            console.error(loadError);
        }
    }

    useEffect(() => {
        void loadCashierShift();
        void loadCashDrawerMovements();
        void loadPaymentMethods();
        const refreshOnFocus = () => {
            void loadCashierShift();
            void loadCashDrawerMovements();
        };
        window.addEventListener("focus", refreshOnFocus);
        return () => window.removeEventListener("focus", refreshOnFocus);
    }, []);

    useEffect(() => {
        let cancelled = false;
        void authApi.salespersons().then((people) => { if (!cancelled) setSalespersons(people); }).catch(console.error);
        void businessSettingsApi.get().then((settings) => { if (!cancelled) setBusinessConfig(settings); }).catch(console.error);
        return () => { cancelled = true; };
    }, []);

    useEffect(() => {
        let cancelled = false;
        if (!posOnline || !currentUser?.business_id) { setActivePromotions([]); return; }
        void promotionApi.list(true).then((offers) => { if (!cancelled) setActivePromotions(offers); }).catch(() => { if (!cancelled) setActivePromotions([]); });
        return () => { cancelled = true; };
    }, [posOnline, currentUser?.business_id, currentUser?.branch_id]);

    useEffect(() => {
        if (!currentUser?.business_id) {
            setLoyaltySettings(null);
            return;
        }

        let cancelled = false;

        void customerCrmApi
            .loyaltySettings()
            .then((settings) => {
                if (!cancelled) {
                    setLoyaltySettings(settings);
                }
            })
            .catch((failure) => {
                console.error(
                    "Unable to load loyalty settings.",
                    failure,
                );

                if (!cancelled) {
                    setLoyaltySettings(null);
                }
            });

        return () => {
            cancelled = true;
        };
    }, [currentUser?.business_id]);

    useEffect(() => {
        let cancelled = false;
        async function checkServer() {
            if (!isOnline) { if (!cancelled) setServerReachable(false); return; }
            try { await posSalesApi.health(); if (!cancelled) setServerReachable(true); }
            catch { if (!cancelled) setServerReachable(false); }
        }
        void checkServer(); const timer = window.setInterval(() => void checkServer(), 15000);
        return () => { cancelled = true; window.clearInterval(timer); };
    }, [isOnline]);

    useEffect(() => {
        setLoyaltyPointsToRedeem(0);
        if (!selectedCustomer?.id) {
            setCustomerLoyalty(null);
            setLoyaltyLoading(false);
            return;
        }

        if (!posOnline) {
            setCustomerLoyalty(null);
            setLoyaltyLoading(false);
            return;
        }

        let cancelled = false;

        setLoyaltyLoading(true);

        void customerCrmApi
            .loyalty(selectedCustomer.id)
            .then((account) => {
                if (!cancelled) {
                    setCustomerLoyalty(account);
                }
            })
            .catch((failure) => {
                console.error(
                    "Unable to load customer loyalty.",
                    failure,
                );

                if (!cancelled) {
                    setCustomerLoyalty(null);
                }
            })
            .finally(() => {
                if (!cancelled) {
                    setLoyaltyLoading(false);
                }
            });

        return () => {
            cancelled = true;
        };
    }, [selectedCustomer?.id, posOnline]);

    useEffect(() => {
        if (!posOnline) return;
        let cancelled = false;
        void posSalesApi.offlineCatalog().then(async (catalog) => {
            if (!cancelled) await cacheProducts({ businessId: catalog.business_id, branchId: catalog.branch_id, products: catalog.products });
        }).catch((failure) => console.error("Offline catalog refresh failed.", failure));
        return () => { cancelled = true; };
    }, [posOnline]);

    useEffect(() => {
        if (!currentUser?.id || !currentUser.business_id || !currentUser.branch_id) return;
        const key = `${currentUser.business_id}:${currentUser.branch_id}:${currentUser.id}`;
        void getOfflineCart(key).then((saved) => { if (saved?.cart.length) { setCart(saved.cart as CartItem[]); showScanFeedback("Previous cart restored.", "success"); } }).catch(console.error);
    }, [currentUser?.id, currentUser?.business_id, currentUser?.branch_id]);

    useEffect(() => {
        if (!currentUser?.id || !currentUser.business_id || !currentUser.branch_id) return;
        if (quotationLoaded) return;

        const currentBranchId = currentUser.branch_id;

        const params = new URLSearchParams(window.location.search);
        const rawQuotationId = params.get("quotation");

        if (!rawQuotationId) {
            setQuotationLoaded(true);
            return;
        }

        const quotationId = Number(rawQuotationId);

        if (!Number.isInteger(quotationId) || quotationId <= 0) {
            setQuotationLoadError("Invalid quotation reference.");
            setQuotationLoaded(true);
            return;
        }

        let cancelled = false;

        async function loadQuotationIntoPOS() {
            try {
                setQuotationLoadError("");

                const quotation =
                    await customerCrmApi.quotation(quotationId);

                if (cancelled) return;

                if (quotation.status === "converted") {
                    throw new Error(
                        "This quotation has already been converted to a sale.",
                    );
                }

                if (quotation.status !== "accepted") {
                    throw new Error(
                        "Only accepted quotations can be opened in POS.",
                    );
                }

                if (
                    quotation.valid_until &&
                    quotation.valid_until <
                        new Date().toISOString().slice(0, 10)
                ) {
                    throw new Error(
                        "This quotation has expired.",
                    );
                }

                if (
                    quotation.branch !==
                    currentBranchId
                ) {
                    throw new Error(
                        `This quotation belongs to ${quotation.branch_name}. ` +
                        "Sign in to POS with a user assigned to that branch.",
                    );
                }

                if (cart.length > 0) {
                    throw new Error(
                        "Clear or hold the current POS cart before loading a quotation.",
                    );
                }

                if (quotation.items.length === 0) {
                    throw new Error(
                        "This quotation has no items.",
                    );
                }

                const restored = await Promise.all(
                    quotation.items.map(
                        async (quoteItem): Promise<CartItem> => {
                            const product =
                                await productApi.get(
                                    quoteItem.product,
                                );

                            const availability =
                                await inventoryApi.availability(
                                    product.id,
                                    null,
                                );

                            const quantity =
                                Number(quoteItem.quantity);

                            if (
                                !Number.isFinite(quantity) ||
                                quantity <= 0
                            ) {
                                throw new Error(
                                    `Invalid quantity for ${product.name}.`,
                                );
                            }

                            if (
                                Number(availability.quantity) <
                                quantity
                            ) {
                                throw new Error(
                                    `Insufficient stock for ${product.name}. ` +
                                    `Available: ${availability.quantity}.`,
                                );
                            }

                            const unitPrice =
                                Number(quoteItem.unit_price);

                            const discount =
                                Number(
                                    quoteItem.discount_amount ||
                                    0,
                                );

                            if (
                                !Number.isFinite(unitPrice) ||
                                unitPrice <= 0
                            ) {
                                throw new Error(
                                    `Invalid quoted price for ${product.name}.`,
                                );
                            }

                            if (
                                !Number.isFinite(discount) ||
                                discount < 0
                            ) {
                                throw new Error(
                                    `Invalid quoted discount for ${product.name}.`,
                                );
                            }

                            return {
                                key: getCartKey(
                                    product,
                                    null,
                                ),
                                product,
                                variant: null,
                                quantity,
                                unitPrice,
                                discountType:
                                    discount > 0
                                        ? "fixed"
                                        : "none",
                                discountValue: discount,
                                priceOverrideReason:
                                    Math.abs(
                                        unitPrice -
                                        Number(
                                            product.selling_price,
                                        ),
                                    ) > 0.001
                                        ? `Customer quotation ${quotation.quotation_number}`
                                        : undefined,
                                priceOverrideApproval: null,
                            };
                        },
                    ),
                );

                const customer =
                    await customerApi.get(
                        quotation.customer,
                    );

                if (cancelled) return;

                setCart(restored);
                setSelectedCustomer(customer);
                setSourceQuotation(quotation);

                showScanFeedback(
                    `${quotation.quotation_number} loaded into POS.`,
                    "success",
                );

                const quotedTax =
                    Number(quotation.tax_total || 0);

                if (quotedTax > 0) {
                    setQuotationLoadError(
                        "Quotation loaded. POS will recalculate tax using the current product/tax configuration before payment.",
                    );
                }

            } catch (failure: any) {
                if (cancelled) return;

                setQuotationLoadError(
                    failure?.response?.data?.detail ||
                    failure?.message ||
                    "Unable to load quotation into POS.",
                );
            } finally {
                if (!cancelled) {
                    setQuotationLoaded(true);
                }
            }
        }

        void loadQuotationIntoPOS();

        return () => {
            cancelled = true;
        };
    }, [
        currentUser?.id,
        currentUser?.business_id,
        currentUser?.branch_id,
        quotationLoaded,
    ]);


    useEffect(() => {
        if (!currentUser?.id || !currentUser.business_id || !currentUser.branch_id) return;
        const key = `${currentUser.business_id}:${currentUser.branch_id}:${currentUser.id}`;
        const timer = window.setTimeout(() => {
            if (!cart.length) void clearOfflineCart(key).catch(console.error);
            else void saveOfflineCart({ key, businessId: currentUser.business_id!, branchId: currentUser.branch_id!, cashierId: currentUser.id, cart, customerId: selectedCustomer?.id ?? null, salespersonId: selectedSalespersonId, updatedAt: new Date().toISOString() }).catch(console.error);
        }, 100);
        return () => window.clearTimeout(timer);
    }, [cart, selectedCustomer?.id, selectedSalespersonId, currentUser]);

    useEffect(() => {
        function handleBeforeUnload(event: BeforeUnloadEvent) { if (cart.length === 0 || isCheckingOut) return; event.preventDefault(); event.returnValue = ""; }
        window.addEventListener("beforeunload", handleBeforeUnload);
        return () => window.removeEventListener("beforeunload", handleBeforeUnload);
    }, [cart.length, isCheckingOut]);

    useEffect(() => { if (!isOnline) showScanFeedback("Connection lost. Offline restrictions now apply.", "error"); }, [isOnline]);

    useEffect(() => {
        if (!showCustomerSelector) return;
        const timer = window.setTimeout(() => {
            void loadCustomers(customerSearch);
        }, 300);
        return () => window.clearTimeout(timer);
    }, [customerSearch, showCustomerSelector]);

    useEffect(() => {
        async function loadCategories() {
            try {
                const data = await categoryApi.list();
                setCategories(data.filter((category) => category.is_active));
            } catch (loadError) {
                console.error(loadError);
            }
        }

        void loadCategories();
    }, []);

    useEffect(() => {
        const timer = window.setTimeout(async () => {
            try {
                setIsLoadingProducts(true);
                setProductGridError("");
                const data = await productApi.list({
                    search: deferredProductSearch.trim() || undefined,
                    status: "active",
                    category: selectedCategory || undefined,
                    page: productPage,
                    page_size: 12,
                });
                setProducts(data.results);
                setProductCount(data.count);
            } catch (loadError) {
                console.error(loadError);
                if (currentUser?.business_id && currentUser.branch_id) {
                    const cached = await getCachedProducts(currentUser.business_id, currentUser.branch_id) as POSOfflineProduct[];
                    const term = deferredProductSearch.trim().toLowerCase();
                    const filtered = cached.filter((product) => (!selectedCategory || product.category_id === selectedCategory) && (!term || product.name.toLowerCase().includes(term) || product.sku?.toLowerCase().includes(term) || product.barcode?.toLowerCase().includes(term)));
                    setProducts(filtered.slice(0, 100).map((product) => ({ ...product, images: [] })) as unknown as Product[]);
                    setProductCount(filtered.length);
                    setProductGridError(filtered.length ? "Offline catalog — stock is last known and will be validated during sync." : "No matching products in the offline catalog.");
                } else setProductGridError("Unable to load products.");
            } finally {
                setIsLoadingProducts(false);
            }
        }, 300);

        return () => window.clearTimeout(timer);
    }, [deferredProductSearch, selectedCategory, productPage, posOnline, currentUser?.business_id, currentUser?.branch_id]);

    useEffect(() => {
        setProductPage(1);
    }, [deferredProductSearch, selectedCategory]);

    useEffect(() => {
        if (!posOnline) { setStockError("Stock: Last known — final availability is checked during sync."); return; }
        if (products.length === 0) {
            setStockData({ products: {}, variants: {} });
            return;
        }

        let cancelled = false;
        async function loadStock() {
            try {
                setIsLoadingStock(true);
                setStockError("");
                const data = await inventoryApi.bulk(
                    products.map((product) => product.id),
                );
                if (!cancelled) setStockData(data);
            } catch (loadError) {
                console.error(loadError);
                if (!cancelled) setStockError("Unable to load stock.");
            } finally {
                if (!cancelled) setIsLoadingStock(false);
            }
        }

        void loadStock();
        return () => {
            cancelled = true;
        };
    }, [products, posOnline]);

    function formatMoney(value: string | number) {
        return money(value, { currency: businessConfig?.business.currency || "KES" });
    }

    function formatHeldAge(value: string) {
        const minutes = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
        if (minutes < 60) return `${minutes} min`;
        const hours = Math.floor(minutes / 60);
        if (hours < 24) return `${hours} hr`;
        return `${Math.floor(hours / 24)} day`;
    }

    function getCartKey(
        product: Product,
        variant: ProductVariant | null,
    ) {
        return variant
            ? `variant-${variant.id}`
            : `product-${product.id}`;
    }

    function getProductStock(productId: number) {
        return stockData.products[String(productId)] || {
            quantity: "0",
            minimum_quantity: "0",
            in_stock: false,
            low_stock: false,
        };
    }

    function getVariantStock(variantId: number) {
        return stockData.variants[String(variantId)] || null;
    }

    function getSellingPrice(lookup: ProductLookupResult) {
        return Number(
            lookup.variant
                ? lookup.variant.effective_selling_price
                : lookup.product.selling_price,
        );
    }

    function addLookupToCart(lookup: ProductLookupResult) {
        if (isCheckingOut || checkoutLockRef.current) return;
        if (!shiftOpen) { showScanFeedback("Open the cashier register before starting a sale.", "error"); return; }
        const key = getCartKey(lookup.product, lookup.variant);
        const unitPrice = getSellingPrice(lookup);
        const bestPromotion = posOnline ? activePromotions
            .filter((offer) => offer.product === lookup.product.id && offer.is_active)
            .map((offer) => ({ offer, amount: offer.discount_type === "percentage" ? unitPrice * Number(offer.discount_value) / 100 : Math.min(unitPrice, Number(offer.discount_value)) }))
            .sort((a, b) => b.amount - a.amount)[0] : undefined;

        setCart((current) => {
            const existingIndex = current.findIndex((item) => item.key === key);
            const existing = existingIndex >= 0 ? current[existingIndex] : undefined;
            window.setTimeout(() => setSelectedCartIndex(existingIndex >= 0 ? existingIndex : current.length), 0);

            if (existing) {
                return current.map((item) =>
                    item.key === key
                        ? { ...item, quantity: item.quantity + 1 }
                        : item,
                );
            }

            return [
                ...current,
                {
                    key,
                    product: lookup.product,
                    variant: lookup.variant,
                    quantity: 1,
                    unitPrice,
                    discountType: bestPromotion ? bestPromotion.offer.discount_type : "none",
                    discountValue: bestPromotion ? Number(bestPromotion.offer.discount_value) : 0,
                    promotionId: bestPromotion?.offer.id,
                    promotionName: bestPromotion?.offer.name,
                },
            ];
        });

        setResult(null);
        setError("");
        setCode("");
        showScanFeedback(`${lookup.product.name}${lookup.variant ? ` - ${lookup.variant.sku || "Variant"}` : ""} added`, "success");
        focusScanner();
    }

    function addProductDirectly(product: Product) {
        if (isCheckingOut || checkoutLockRef.current) return;
        addLookupToCart({ type: "product", product, variant: null });
    }

    async function handleProductSelect(product: Product) {
        if (isCheckingOut || checkoutLockRef.current) return;
        if (!shiftOpen) { showScanFeedback("Open the cashier register before starting a sale.", "error"); return; }
        if (!posOnline) {
            const cached = product as Product & { variants?: POSOfflineProduct["variants"] };
            const variants = (cached.variants || []).map((variant) => ({
                ...variant, product: product.id, product_name: product.name, values: [], value_details: [],
                cost_price: null, wholesale_price: null, effective_cost_price: "0.00",
                effective_selling_price: variant.selling_price ?? product.selling_price,
                effective_wholesale_price: null, created_at: "", updated_at: "",
            })) as ProductVariant[];
            if (!variants.length) addProductDirectly(product);
            else { setSelectedProduct(product); setSelectedProductVariants(variants); }
            return;
        }
        try {
            setProductGridError("");
            setIsLoadingVariants(true);
            const variants = await productVariantApi.list(product.id);
            const activeVariants = variants.filter((variant) => variant.is_active);

            if (activeVariants.length === 0) {
                const availability = await inventoryApi.availability(product.id);
                if (!availability.in_stock) {
                    setProductGridError(`${product.name} is out of stock.`);
                    return;
                }
                const key = getCartKey(product, null);
                const existing = cart.find((item) => item.key === key);
                if ((existing?.quantity ?? 0) + 1 > Number(availability.quantity)) {
                    setProductGridError(
                        `Only ${availability.quantity} available for ${product.name}.`,
                    );
                    return;
                }
                addProductDirectly(product);
                return;
            }

            const stock = await inventoryApi.bulk([product.id]);
            setStockData((current) => ({
                products: { ...current.products, ...stock.products },
                variants: { ...current.variants, ...stock.variants },
            }));
            setSelectedProduct(product);
            setSelectedProductVariants(activeVariants);
        } catch (variantError) {
            console.error(variantError);
            setProductGridError("Unable to load product availability.");
        } finally {
            setIsLoadingVariants(false);
        }
    }

    function addVariantFromGrid(variant: ProductVariant) {
        if (!selectedProduct) return;

        const stock = getVariantStock(variant.id);
        if (posOnline && (!stock || !stock.in_stock)) {
            setProductGridError(
                `${selectedProduct.name} - ${variant.sku} is out of stock.`,
            );
            return;
        }
        const key = getCartKey(selectedProduct, variant);
        const existing = cart.find((item) => item.key === key);
        if (posOnline && stock && (existing?.quantity ?? 0) + 1 > Number(stock.quantity)) {
            setProductGridError(`Only ${stock.quantity} available for ${variant.sku}.`);
            return;
        }
        addLookupToCart({ type: "variant", product: selectedProduct, variant });
        setSelectedProduct(null);
        setSelectedProductVariants([]);
    }

    async function handleLookup(event?: FormEvent) {
        event?.preventDefault();
        if (isCheckingOut || checkoutLockRef.current) return;
        const lookupCode = code.trim();
        if (!lookupCode) { focusScanner(); return; }
        const now = Date.now(); const previous = lastScanRef.current;
        if (previous && previous.code.toLowerCase() === lookupCode.toLowerCase() && now - previous.at < 120) { setCode(""); focusScanner(); return; }
        if (lookupLockRef.current) return;
        lastScanRef.current = { code: lookupCode, at: now }; lookupLockRef.current = true;
        try {
            setIsSearching(true); setError(""); setResult(null); setScanMessage(""); setScanMessageType("");
            if (!posOnline && currentUser?.business_id && currentUser.branch_id) {
                const cached = await getCachedProducts(currentUser.business_id, currentUser.branch_id) as POSOfflineProduct[];
                const needle = lookupCode.toLowerCase();
                const product = cached.find((entry) => entry.sku?.toLowerCase() === needle || entry.barcode?.toLowerCase() === needle);
                let variantMatch: { entry: POSOfflineProduct; variant: POSOfflineProduct["variants"][number] } | undefined;
                for (const entry of cached) { const variant = entry.variants.find((candidate) => candidate.sku?.toLowerCase() === needle || candidate.barcode?.toLowerCase() === needle); if (variant) { variantMatch = { entry, variant }; break; } }
                const source = variantMatch?.entry ?? product;
                if (!source) throw new Error("NOT_CACHED");
                const normalized = { ...source, images: [] } as unknown as Product;
                if (variantMatch) {
                    const variant = { ...variantMatch.variant, product: source.id, product_name: source.name, values: [], value_details: [], cost_price: null, wholesale_price: null, effective_cost_price: "0.00", effective_selling_price: variantMatch.variant.selling_price ?? source.selling_price, effective_wholesale_price: null, created_at: "", updated_at: "" } as ProductVariant;
                    addLookupToCart({ type: "variant", product: normalized, variant });
                } else addLookupToCart({ type: "product", product: normalized, variant: null });
                return;
            }
            let data: ProductLookupResult;
            try {
                data = await productApi.lookup(lookupCode);
            } catch (lookupFailure: any) {
                if (posOnline && lookupFailure?.response?.status === 404) {
                    setQuickAddCode(lookupCode); setQuickAddName(""); setQuickAddPrice(""); setQuickAddStock("1"); setQuickAddError(""); setQuickAddOpen(true);
                    setScanMessage("Product not found. Add it here to continue the sale."); setScanMessageType("error");
                    return;
                }
                throw lookupFailure;
            }
            const availability = await inventoryApi.availability(data.product.id, data.variant?.id ?? null);
            if (!availability.in_stock) { const message = `${data.product.name} is out of stock.`; setError(message); showScanFeedback(message, "error"); return; }
            const key = getCartKey(data.product, data.variant); const existing = cart.find((item) => item.key === key);
            if ((existing?.quantity ?? 0) + 1 > Number(availability.quantity)) { const message = `Only ${availability.quantity} available for ${data.product.name}.`; setError(message); showScanFeedback(message, "error"); return; }
            addLookupToCart(data);
        } catch (lookupError: any) {
            console.error(lookupError);
            const message = !posOnline && lookupError?.message === "NOT_CACHED" ? "Barcode or SKU is not available in the offline catalog." : lookupError?.response?.data?.detail || "Product or variant not found.";
            setError(message); showScanFeedback(message, "error");
        } finally {
            lookupLockRef.current = false; setIsSearching(false); setCode(""); focusScanner();
        }
    }

    function removeItem(key: string) {
        if (isCheckingOut || checkoutLockRef.current) return;
        setCart((current) => current.filter((item) => item.key !== key));
        focusScanner();
    }

    const selectedCartItem = cart.length > 0 ? cart[Math.min(selectedCartIndex, cart.length - 1)] : null;

    useEffect(() => {
        if (!selectedCartItem) return;
        cartRowRefs.current[selectedCartItem.key]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }, [selectedCartIndex, selectedCartItem?.key]);

    async function updateCartQuantitySafe(item: CartItem, nextQuantity: number) {
        if (isCheckingOut || checkoutLockRef.current) return;
        if (nextQuantity <= 0) { removeItem(item.key); return; }
        if (!posOnline) { setCart((current) => current.map((entry) => entry.key === item.key ? { ...entry, quantity: nextQuantity } : entry)); setAnnouncement(`${item.product.name} quantity ${nextQuantity}`); return; }
        try {
            const availability = await inventoryApi.availability(item.product.id, item.variant?.id ?? null);
            const available = Number(availability.quantity);
            if (nextQuantity > available) { showScanFeedback(`Only ${available} available for ${item.product.name}.`, "error"); return; }
            setCart((current) => current.map((entry) => entry.key === item.key ? { ...entry, quantity: nextQuantity } : entry)); setAnnouncement(`${item.product.name} quantity ${nextQuantity}`);
        } catch (quantityError: any) {
            showScanFeedback(quantityError?.response?.data?.detail || "Unable to verify stock.", "error");
        }
    }

    function increaseSelectedQuantity() { if (selectedCartItem) void updateCartQuantitySafe(selectedCartItem, selectedCartItem.quantity + 1); }
    function decreaseSelectedQuantity() { if (selectedCartItem) void updateCartQuantitySafe(selectedCartItem, selectedCartItem.quantity - 1); }
    function removeSelectedCartItem() { if (!selectedCartItem) return; removeItem(selectedCartItem.key); focusScanner(); }

    async function loadCustomers(search = "") {
        try {
            setIsLoadingCustomers(true);
            setCustomerError("");
            setCustomers(await customerApi.list(search, true));
        } catch (failure: any) {
            console.error(failure);
            setCustomerError(failure?.response?.data?.detail || "Unable to load customers.");
        } finally {
            setIsLoadingCustomers(false);
        }
    }

    async function createQuickCustomer() {
        const name = quickCustomerName.trim();
        if (!name) {
            setCustomerError("Customer name is required.");
            return;
        }
        try {
            setIsCreatingCustomer(true);
            setCustomerError("");
            const customer = await customerApi.quickCreate({
                name,
                phone: quickCustomerPhone.trim() || null,
                email: quickCustomerEmail.trim() || null,
                town: quickCustomerTown.trim() || null,
            });
            setSelectedCustomer(customer);
            setQuickCustomerName("");
            setQuickCustomerPhone("");
            setQuickCustomerEmail("");
            setQuickCustomerTown("");
            setShowQuickCustomer(false);
            setShowCustomerSelector(false);
        } catch (failure: any) {
            console.error(failure);
            setCustomerError(failure?.response?.data?.detail || "Unable to create customer.");
        } finally {
            setIsCreatingCustomer(false);
        }
    }

    function clearCart() {
        setCart([]);
        setSelectedCustomer(null);
        setCustomerLoyalty(null);
        setSourceQuotation(null);
        setQuotationLoadError("");
        setSaleDiscountType("none"); setSaleDiscountValue(0); setDiscountError("");
        setDiscountApproval(null); setDiscountApprovalReason("");
        setPriceOverrideItemKey(null); setOverridePrice(""); setPriceOverrideReason("");
        setResult(null);
        setError("");
        window.setTimeout(() => inputRef.current?.focus(), 0);
    }

    async function confirmClearCurrentSale() {
        if (cart.length === 0 || isCheckingOut || checkoutLockRef.current) return;
        if (!await confirm({ title: "Clear this sale?", message: "All items and discounts in the current cart will be removed.", confirmLabel: "Clear sale", variant: "danger" })) return;
        clearCart(); setSelectedCartIndex(0); setCheckoutError(""); setScanMessage(""); focusScanner();
    }

    async function holdCurrentSale() {
        if (isCheckingOut || checkoutLockRef.current) return;
        if (!cart.length) return;
        if (!shiftOpen) { setHoldError("Open your cashier shift before holding a sale."); return; }
        if (discountTotal > 0) { setHoldError("Remove discounts before holding this sale. Discounted hold/resume will be added with advanced discount controls."); return; }
        try {
            setIsHoldingSale(true); setHoldError("");
            await posSalesApi.hold({
                label: holdLabel.trim() || undefined,
                note: holdNote.trim() || undefined,
                customer_id: selectedCustomer?.id ?? null,
                items: cart.map((item) => ({
                    product_id: item.product.id,
                    variant_id: item.variant?.id ?? null,
                    quantity: String(item.quantity),
                })),
            });
            setCart([]); setSelectedCustomer(null); setHoldLabel(""); setHoldNote(""); setShowHoldSale(false); setError("");
        } catch (failure: any) {
            setHoldError(failure?.response?.data?.detail || failure?.message || "Unable to hold sale.");
        } finally { setIsHoldingSale(false); }
    }

    async function loadHeldSales() {
        try { setIsLoadingHeldSales(true); setHoldError(""); setHeldSales(await posSalesApi.held()); }
        catch (failure: any) { setHoldError(failure?.response?.data?.detail || "Unable to load held sales."); }
        finally { setIsLoadingHeldSales(false); }
    }

    async function loadRecoverableSales() {
        try {
            setIsLoadingRecoverableSales(true);
            setRecoveryError("");
            setRecoverableSales(await posSalesApi.recoverable());
        } catch (failure: any) {
            setRecoveryError(failure?.response?.data?.detail || "Unable to load recoverable sales.");
        } finally {
            setIsLoadingRecoverableSales(false);
        }
    }

    async function completeRecoverySale() {
        if (!selectedRecoverySale) return;
        const outstanding = Number(selectedRecoverySale.outstanding_amount);
        if (!Number.isFinite(outstanding) || outstanding < 0) {
            setRecoveryError("Invalid outstanding balance.");
            return;
        }
        try {
            setIsCompletingRecovery(true);
            setRecoveryError("");
            let payments: POSPaymentInput[] = [];
            if (outstanding > 0 && !paymentMethodEnabled(recoveryPaymentMethod)) {
                throw new Error("This recovery payment method is not enabled for this branch.");
            }
            if (outstanding > 0 && recoveryPaymentMethod === "cash") {
                const received = Number(recoveryCashReceived);
                if (!Number.isFinite(received) || received < outstanding) {
                    throw new Error("Cash received must cover the remaining balance.");
                }
                payments = [{ payment_method: "cash", amount_received: received.toFixed(2) }];
            } else if (outstanding > 0 && recoveryPaymentMethod === "bank") {
                if (!recoveryBankReference.trim()) throw new Error("Bank reference is required.");
                payments = [{
                    payment_method: "bank",
                    amount: outstanding.toFixed(2),
                    reference: recoveryBankReference.trim(),
                }];
            } else if (outstanding > 0 && recoveryPaymentMethod === "credit") {
                if (!selectedRecoverySale.customer) {
                    throw new Error("A customer is required for credit recovery.");
                }
                payments = [{ payment_method: "credit", amount: outstanding.toFixed(2) }];
            }
            const completed = await posSalesApi.completeRecovered(
                selectedRecoverySale.id,
                payments,
                creditOverrideId,
            );
            setCompletedSale(completed);
            setCheckoutRecoveryMessage("");
            setSelectedRecoverySale(null);
            setShowRecoveryModal(false);
            setRecoveryCashReceived("");
            setRecoveryBankReference("");
            await Promise.all([loadRecoverableSales(), loadCashierShift()]);
        } catch (failure: any) {
            setRecoveryError(
                failure?.response?.data?.detail || failure?.message || "Unable to recover sale.",
            );
        } finally {
            setIsCompletingRecovery(false);
        }
    }

    async function resumeHeldSale(sale: Sale) {
        if (cart.length) { setHoldError("Clear or hold the current cart before resuming another sale."); return; }
        if (!shiftOpen) { setHoldError("Open your cashier shift before resuming a held sale."); return; }
        try {
            setHoldError("");
            const restored = await Promise.all(sale.items.map(async (saleItem): Promise<CartItem> => {
                const product = await productApi.get(saleItem.product);
                let variant: ProductVariant | null = null;
                if (saleItem.variant) {
                    variant = (await productVariantApi.list(product.id)).find((item) => item.id === saleItem.variant) || null;
                    if (!variant) throw new Error(`Variant ${saleItem.variant_sku || ""} is no longer available.`);
                }
                const availability = await inventoryApi.availability(product.id, variant?.id ?? null);
                if (Number(availability.quantity) < Number(saleItem.quantity)) throw new Error(`Insufficient stock for ${product.name}. Available: ${availability.quantity}.`);
                return { key: getCartKey(product, variant), product, variant, quantity: Number(saleItem.quantity), unitPrice: Number(saleItem.unit_price), discountType: Number(saleItem.discount) > 0 ? "fixed" : "none", discountValue: Number(saleItem.discount) };
            }));
            let restoredCustomer: Customer | null = null;
            if (sale.customer) restoredCustomer = await customerApi.get(sale.customer);
            await posSalesApi.resumeHeld(sale.id);
            setCart(restored); setSelectedCustomer(restoredCustomer); setHeldSales((current) => current.filter((item) => item.id !== sale.id)); setShowHeldSales(false);
        } catch (failure: any) { setHoldError(failure?.response?.data?.detail || failure?.message || "Unable to resume sale."); }
    }

    async function cancelHeldSale(sale: Sale) {
        if (!await confirm({ title: "Cancel held sale?", message: `Held sale "${sale.hold_label || sale.sale_number}" will be canceled and cannot be resumed.`, confirmLabel: "Cancel held sale", variant: "danger" })) return;
        try { await posSalesApi.cancelHeld(sale.id); setHeldSales((current) => current.filter((item) => item.id !== sale.id)); }
        catch (failure: any) { setHoldError(failure?.response?.data?.detail || "Unable to cancel held sale."); }
    }

    const cartItemCount = useMemo(
        () => cart.reduce((total, item) => total + item.quantity, 0),
        [cart],
    );
    function getItemGross(item: CartItem) { return item.unitPrice * item.quantity; }
    function getItemStandardPrice(item: CartItem) {
        return Number(item.variant?.selling_price ?? item.product.selling_price);
    }
    function savePriceOverride() {
        const price = Number(overridePrice);
        if (!priceOverrideItemKey || !Number.isFinite(price) || price <= 0) { setError("Enter a valid selling price."); return; }
        if (priceOverrideReason.trim().length < 3) { setError("Enter a price override reason of at least 3 characters."); return; }
        setCart((current) => current.map((item) => item.key === priceOverrideItemKey
            ? { ...item, unitPrice: price, priceOverrideReason: priceOverrideReason.trim(), priceOverrideApproval: null }
            : item));
        setPriceOverrideItemKey(null); setOverridePrice(""); setPriceOverrideReason(""); setError("");
    }
    function getItemDiscount(item: CartItem) {
        const gross = getItemGross(item);
        if (item.discountType === "percentage") return gross * Math.min(Math.max(item.discountValue, 0), 100) / 100;
        if (item.promotionId && item.discountType === "fixed") return Math.min(item.discountValue * item.quantity, gross);
        if (item.discountType === "fixed") return Math.min(Math.max(item.discountValue, 0), gross);
        return 0;
    }
    function getAppliedPromotionDiscount(item: CartItem) {
        if (!item.promotionId) return 0;
        const gross = getItemGross(item);
        return item.discountType === "percentage"
            ? gross * Math.min(Math.max(item.discountValue, 0), 100) / 100
            : Math.min(item.discountValue * item.quantity, gross);
    }
    function updateItemDiscount(key: string, type: CartItem["discountType"], value: number) {
        setDiscountError(""); const safe = Number.isFinite(value) ? Math.max(value, 0) : 0;
        const item = cart.find((entry) => entry.key === key); if (!item) return;
        const gross = getItemGross(item);
        if (type === "percentage" && safe > 100) { setDiscountError("Item percentage discount cannot exceed 100%."); return; }
        if (type === "fixed" && safe > gross) { setDiscountError(`Discount cannot exceed ${formatMoney(gross)}.`); return; }
        const promotion = item.promotionId ? activePromotions.find((offer) => offer.id === item.promotionId) : undefined;
        const keepsPromotion = Boolean(promotion && type === promotion.discount_type && safe === Number(promotion.discount_value));
        setCart((current) => current.map((entry) => entry.key === key ? { ...entry, discountType: type, discountValue: type === "none" ? 0 : safe, promotionId: keepsPromotion ? promotion?.id : undefined, promotionName: keepsPromotion ? promotion?.name : undefined } : entry));
    }
    const subtotal = useMemo(() => cart.reduce((sum, item) => sum + getItemGross(item), 0), [cart]);
    const itemDiscountTotal = useMemo(() => cart.reduce((sum, item) => sum + getItemDiscount(item), 0), [cart]);
    const afterItemDiscount = Math.max(subtotal - itemDiscountTotal, 0);
    const saleDiscountAmount = useMemo(() => saleDiscountType === "percentage" ? afterItemDiscount * Math.min(Math.max(saleDiscountValue, 0), 100) / 100 : saleDiscountType === "fixed" ? Math.min(Math.max(saleDiscountValue, 0), afterItemDiscount) : 0, [saleDiscountType, saleDiscountValue, afterItemDiscount]);
    const discountTotal = itemDiscountTotal + saleDiscountAmount;
    const promotionDiscountTotal = useMemo(() => cart.reduce((sum, item) => sum + getAppliedPromotionDiscount(item), 0), [cart]);
    const manualDiscountTotal = Math.max(discountTotal - promotionDiscountTotal, 0);
    const tax = 0;
    const total = roundMoney(Math.max(subtotal - discountTotal + tax, 0));
    const loyaltyPointValue = Number(loyaltySettings?.value_per_point || 0);
    const loyaltyMaximumValue = total * Number(loyaltySettings?.max_redemption_percent || 0) / 100;
    const loyaltyMaximumPoints = selectedCustomer && customerLoyalty?.is_active && loyaltyPointValue > 0
        ? Math.max(0, Math.min(customerLoyalty.points_balance, Math.floor(loyaltyMaximumValue / loyaltyPointValue))) : 0;
    const loyaltyRedemptionValue = roundMoney(Math.min(loyaltyPointsToRedeem * loyaltyPointValue, total));
    const amountDueAfterLoyalty = roundMoney(Math.max(total - loyaltyRedemptionValue, 0));
    const cashChange = useMemo(() => {
        const received = Number(cashReceived || 0); if (!Number.isFinite(received) || !Number.isFinite(amountDueAfterLoyalty)) return 0; return Math.max(roundMoney(received - amountDueAfterLoyalty), 0);
    }, [cashReceived, amountDueAfterLoyalty]);
    const cashInsufficient = Number(cashReceived || 0) < amountDueAfterLoyalty;
    useEffect(() => {
        if (!completedSale) return;
        setAnnouncement(`Sale ${completedSale.sale_number} completed.`);
        const focusTimer = window.setTimeout(() => receiptCloseRef.current?.focus(), 0);
        return () => window.clearTimeout(focusTimer);
    }, [completedSale]);
    function updateSaleDiscount(type: typeof saleDiscountType, value: number) {
        setDiscountError(""); const safe = Number.isFinite(value) ? Math.max(value, 0) : 0;
        if (type === "percentage" && safe > 100) { setDiscountError("Sale discount cannot exceed 100%."); return; }
        if (type === "fixed" && safe > afterItemDiscount) { setDiscountError(`Sale discount cannot exceed ${formatMoney(afterItemDiscount)}.`); return; }
        setSaleDiscountType(type); setSaleDiscountValue(type === "none" ? 0 : safe);
    }
    const canApplyDiscount = Boolean(currentUser?.can_apply_discount);
    const discountUnlimited = Boolean(currentUser?.discount_unlimited);
    const maxDiscountPercentage = Number(currentUser?.max_discount_percentage ?? 0);
    const discountPercentage = subtotal > 0 ? discountTotal / subtotal * 100 : 0;
    const discountNeedsApproval = discountTotal > 0
        && manualDiscountTotal > 0
        && !discountUnlimited
        && (!canApplyDiscount || (subtotal > 0 && manualDiscountTotal / subtotal * 100 > maxDiscountPercentage + 0.0001));

    useEffect(() => {
        setDiscountApproval(null);
    }, [discountTotal]);

    useEffect(() => {
            const handleShortcut = (event: KeyboardEvent) => {
            if (event.key === "Escape" && hasOpenModal()) return;
            if (event.defaultPrevented) return;
            const target = event.target as HTMLElement | null;
            const tag = target?.tagName?.toLowerCase();
            const typing = tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable;
            if ((!typing || target === inputRef.current) && event.key === "?") { event.preventDefault(); setShortcutsOpen((open) => !open); return; }
            if (event.key === "F1") { event.preventDefault(); focusScanner(true); return; }
            if (event.key === "F2") { event.preventDefault(); window.setTimeout(() => { productSearchRef.current?.focus(); productSearchRef.current?.select(); }, 0); return; }
            if (event.key === "Escape" && shortcutsOpen) { event.preventDefault(); setShortcutsOpen(false); return; }
            if (event.key === "Escape" && isCheckingOut) { event.preventDefault(); return; }
            if (completedSale && event.key === "Enter" && !typing) { event.preventDefault(); receiptCloseRef.current?.click(); return; }
            if (showCheckout && !typing) {
                if (event.key === "1" && paymentMethodEnabled("cash")) { event.preventDefault(); setPaymentMethod("cash"); focusCashAmount(); return; }
                if (event.key === "2" && paymentMethodEnabled("mpesa") && posOnline) { event.preventDefault(); setPaymentMethod("mpesa"); return; }
                if (event.key === "3" && paymentMethodEnabled("bank") && posOnline) { event.preventDefault(); setPaymentMethod("bank"); return; }
                if (event.key === "4" && paymentMethodEnabled("credit") && posOnline) { event.preventDefault(); setPaymentMethod("credit"); return; }
            }
            if (typing && target === inputRef.current && event.key === "F6" && cart.length && shiftOpen) {
                event.preventDefault(); setCheckoutError(""); setScanMessage(""); setScanMessageType(""); setPaymentMethod("cash"); void loadPaymentMethods(); setShowCheckout(true);
                window.setTimeout(() => { cashAmountRef.current?.focus(); cashAmountRef.current?.select(); }, 100); return;
            }
            if (typing) return;
            if (cart.length > 0 && !showCheckout && !showHoldSale && !showHeldSales) {
                if (event.key === "ArrowDown") { event.preventDefault(); setSelectedCartIndex((current) => Math.min(current + 1, cart.length - 1)); return; }
                if (event.key === "ArrowUp") { event.preventDefault(); setSelectedCartIndex((current) => Math.max(current - 1, 0)); return; }
                if (event.key === "+" || event.key === "=") { event.preventDefault(); increaseSelectedQuantity(); return; }
                if (event.key === "-") { event.preventDefault(); decreaseSelectedQuantity(); return; }
                if (event.key === "Delete" || event.key === "Backspace") { event.preventDefault(); removeSelectedCartItem(); return; }
                if (event.key === "Enter" && selectedCartItem) { event.preventDefault(); setEditingQuantityKey(selectedCartItem.key); return; }
            }
            if (event.key === "F3" && cart.length) { event.preventDefault(); setHoldError(""); setShowHoldSale(true); return; }
            if (event.key === "F4" && cart.length) { event.preventDefault(); setSaleDiscountType("fixed"); return; }
            if (event.key === "F6" && cart.length && shiftOpen) {
                event.preventDefault(); setCheckoutError(""); setScanMessage(""); setScanMessageType(""); setPaymentMethod("cash"); void loadPaymentMethods(); setShowCheckout(true);
                window.setTimeout(() => { cashAmountRef.current?.focus(); cashAmountRef.current?.select(); }, 100); return;
            }
            if (event.key === "Escape") {
                if (showCheckout || showHoldSale || showHeldSales || showCustomerSelector || showQuickCustomer) {
                    event.preventDefault();
                    setShowCheckout(false); setShowHoldSale(false); setShowHeldSales(false); setShowCustomerSelector(false); setShowQuickCustomer(false);
                    focusScanner(); return;
                } else if (cart.length) { event.preventDefault(); confirmClearCurrentSale(); }
            }
        };
        window.addEventListener("keydown", handleShortcut);
        return () => window.removeEventListener("keydown", handleShortcut);
    }, [cart, selectedCartIndex, shiftOpen, showCheckout, showHoldSale, showHeldSales, showCustomerSelector, showQuickCustomer, completedSale, posOnline, availablePaymentMethods, isCheckingOut, shortcutsOpen]);

    useEffect(() => {
        if (shiftOpen && !showCheckout && !showHoldSale && !showHeldSales && !showCustomerSelector && !showQuickCustomer) focusScanner();
    }, [shiftOpen]);
    const productPageSize = 12;
    const productTotalPages = Math.max(
        1,
        Math.ceil(productCount / productPageSize),
    );
    const visibleProducts = useMemo(() => {
        const needle = productSearch.trim().toLowerCase();
        return products.filter((product) => {
            if (selectedCategory && Number(product.category) !== selectedCategory) return false;
            if (!needle) return true;
            return [product.name, product.sku, product.barcode, product.category_name, product.brand_name].filter(Boolean).join(" ").toLowerCase().includes(needle);
        });
    }, [products, productSearch, selectedCategory]);

    useEffect(() => {
        setCreditOverrideId(null);
        setOverrideReason("");
    }, [selectedCustomer?.id, total]);

    async function approveCreditOverride() {
        if (!selectedCustomer) {
            setCheckoutError("Select a customer for the credit override.");
            return;
        }
        if (overrideReason.trim().length < 3) {
            setCheckoutError("Enter an approval reason of at least 3 characters.");
            return;
        }
        try {
            setIsApprovingOverride(true);
            setCheckoutError("");
            const result = await customerApi.approveCreditOverride(
                selectedCustomer.id,
                { amount: amountDueAfterLoyalty.toFixed(2), reason: overrideReason.trim() },
            );
            setCreditOverrideId(result.override_id);
        } catch (approvalError: any) {
            const detail = approvalError?.response?.data?.detail;
            setCheckoutError(detail || "Unable to approve the credit override.");
        } finally {
            setIsApprovingOverride(false);
        }
    }

    const loyaltyPointsPreview = (() => {
        if (
            !selectedCustomer ||
            !customerLoyalty?.is_active ||
            !loyaltySettings?.enabled
        ) {
            return 0;
        }

        const spendPerPoint = Number(
            loyaltySettings.spend_per_point
        );

        const minimumSale = Number(
            loyaltySettings.minimum_sale_amount
        );

        if (
            !Number.isFinite(spendPerPoint) ||
            spendPerPoint <= 0 ||
            !Number.isFinite(minimumSale) ||
            minimumSale < 0 ||
            total <= 0 ||
            total < minimumSale
        ) {
            return 0;
        }

        return Math.floor(
            total / spendPerPoint
        );
    })();

    function generateSaleNumber() {
        const now = new Date();
        const datePart = [
            now.getFullYear(),
            String(now.getMonth() + 1).padStart(2, "0"),
            String(now.getDate()).padStart(2, "0"),
        ].join("");
        const timePart = [
            String(now.getHours()).padStart(2, "0"),
            String(now.getMinutes()).padStart(2, "0"),
            String(now.getSeconds()).padStart(2, "0"),
            String(now.getMilliseconds()).padStart(3, "0"),
        ].join("");

        return `POS-${datePart}-${timePart}`;
    }

    function buildBackendDiscounts(saleItems: Sale["items"]) {
        const discounts = saleItems.map((saleItem, index) => {
            const item = cart[index]; if (!item) throw new Error("Sale item mismatch while applying discounts.");
            const itemDiscount = getItemDiscount(item);
            const afterItem = Math.max(getItemGross(item) - itemDiscount, 0);
            const allocated = saleDiscountAmount > 0 && afterItemDiscount > 0 ? saleDiscountAmount * afterItem / afterItemDiscount : 0;
            return { item_id: saleItem.id, amount: Math.min(itemDiscount + allocated, getItemGross(item)) };
        });
        if (discounts.length) {
            const expected = Number(discountTotal.toFixed(2));
            const current = discounts.reduce((sum, item) => sum + Number(item.amount.toFixed(2)), 0);
            discounts[discounts.length - 1].amount += Number((expected - current).toFixed(2));
        }
        return discounts.map((item, index) => ({ item_id: item.item_id, amount: item.amount.toFixed(2), ...(cart[index]?.promotionId ? { promotion_id: cart[index].promotionId } : {}) }));
    }

    async function submitOpenShift(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        try {
            setIsOpeningShift(true);
            setShiftError("");
            await salesApi.registerOpen({
                opening_float: openingFloat,
                opening_note: "POS cashier shift",
            });
            setOpeningFloat("");
            setShowOpenShiftModal(false);
            await loadCashierShift();
        } catch (openError: any) {
            setShiftError(openError?.response?.data?.detail || "Unable to open cashier shift.");
        } finally {
            setIsOpeningShift(false);
        }
    }

    function openCashMovement(type: "cash_in" | "cash_out" | "petty_cash") {
        setMovementType(type);
        setMovementAmount("");
        setMovementReason("");
        setMovementReference("");
        setShiftError("");
        setShowCashMovementModal(true);
    }

    async function submitCashMovement(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        try {
            setIsSavingMovement(true);
            setShiftError("");
            if (movementType === "petty_cash") {
                await salesApi.createCashDrawerMovement({
                    movement_type: "petty_cash", amount: movementAmount,
                    reason: movementReason.trim(), reference: movementReference.trim() || undefined,
                });
            } else {
                if (!cashierShift) throw new Error("No open cashier shift.");
                await salesApi.registerMovement(cashierShift.id, {
                    movement_type: movementType, amount: movementAmount,
                    reason: movementReason.trim(), reference: movementReference.trim() || undefined,
                });
            }
            setShowCashMovementModal(false);
            await Promise.all([loadCashDrawerMovements(), loadCashierShift()]);
        } catch (movementError: any) {
            setShiftError(movementError?.response?.data?.detail || "Unable to record cash movement.");
        } finally {
            setIsSavingMovement(false);
        }
    }

    async function submitCloseShift(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!cashierShift) return setShiftError("No open cashier shift found.");
        if (!countedCash.trim()) return setShiftError("Enter the counted cash.");
        try {
            setIsClosingShift(true); setShiftError("");
            const sales = await getOfflineSales();
            const blocking = getCurrentShiftOfflineSales(sales).filter(isOfflineSaleBlockingShiftClose);
            if (blocking.length > 0) throw new Error("Offline cash sales are still pending for this shift. Synchronize or resolve them before closing.");
            if (!posOnline) throw new Error("A cashier shift cannot be closed while the server is offline.");
            const closedShift = await salesApi.registerClose(cashierShift.id, {
                counted_cash: countedCash, closing_note: closingNote.trim(),
            });
            setClosingSummary(closedShift);
            setShowCloseShiftModal(false); setCountedCash(""); setClosingNote("");
            await Promise.all([loadCashierShift(), loadCashDrawerMovements()]);
        } catch (closeError: any) {
            setShiftError(closeError?.response?.data?.detail || closeError?.message || "Unable to close cashier shift.");
        } finally { setIsClosingShift(false); }
    }

    async function openShiftHistory() {
        try {
            setIsLoadingShiftHistory(true); setShiftError("");
            setShiftHistory(await salesApi.registerHistory());
            setShowShiftHistory(true);
        } catch (historyError) {
            console.error(historyError); setShiftError("Unable to load shift history.");
        } finally { setIsLoadingShiftHistory(false); }
    }

    async function createPOSSaleWithRetry(
        payload: Parameters<typeof posSalesApi.create>[0],
    ) {
        try {
            return await posSalesApi.create(payload);
        } catch (firstError: any) {
            const responseStatus = firstError?.response?.status;
            if (responseStatus && responseStatus < 500) throw firstError;
            return await posSalesApi.create(payload);
        }
    }

    async function completePOSSaleWithRetry(
        saleId: number,
        payments: POSPaymentInput[],
        overrideId?: number | null,
        loyaltyPoints = 0,
    ) {
        try {
            return await posSalesApi.complete(saleId, payments, overrideId, loyaltyPoints, { requested: etimsRequested, buyer_kra_pin: buyerKraPin.trim(), buyer_name: selectedCustomer?.name || "" });
        } catch (firstError: any) {
            const responseStatus = firstError?.response?.status;
            if (responseStatus && responseStatus < 500) throw firstError;
            return await posSalesApi.complete(saleId, payments, overrideId, loyaltyPoints, { requested: etimsRequested, buyer_kra_pin: buyerKraPin.trim(), buyer_name: selectedCustomer?.name || "" });
        }
    }


    async function linkCompletedQuotation(
        completed: Sale,
    ) {
        if (!sourceQuotation) return;

        try {
            const converted =
                await customerCrmApi.convertQuotation(
                    sourceQuotation.id,
                    completed.id,
                );

            setSourceQuotation(converted);

            showScanFeedback(
                `${converted.quotation_number} converted to ${completed.sale_number}.`,
                "success",
            );

            const url = new URL(window.location.href);
            url.searchParams.delete("quotation");

            window.history.replaceState(
                {},
                "",
                `${url.pathname}${url.search}${url.hash}`,
            );
        } catch (failure: any) {
            console.error(
                "Sale completed but quotation linking failed.",
                failure,
            );

            setQuotationLoadError(
                failure?.response?.data?.detail ||
                "Sale completed successfully, but the quotation could not be marked converted. Do not repeat the payment.",
            );
        }
    }

    function generateOfflineSaleNumber() {
        const stamp = new Date().toISOString().replace(/\D/g, "").slice(0, 17);
        return `OFF-${stamp}-${crypto.randomUUID().slice(0, 8).toUpperCase()}`;
    }

    async function refreshOfflineQueue() {
        try { setOfflineQueue(await getOfflineSales()); } catch (failure) { console.error("Unable to read offline queue.", failure); }
    }

    function getCurrentShiftOfflineSales(sales: OfflineQueuedSale[]) {
        if (!cashierShift || !currentUser) return [];
        return sales.filter((sale) => sale.businessId === currentUser.business_id && sale.branchId === currentUser.branch_id && sale.cashierId === currentUser.id && sale.shiftId === cashierShift.id);
    }

    function isOfflineSaleBlockingShiftClose(sale: OfflineQueuedSale) {
        return sale.status === "pending" || sale.status === "syncing" || sale.status === "failed" || sale.status === "review";
    }

    function hasLegacyUnassignedOfflineSales(sales: OfflineQueuedSale[]) {
        if (!currentUser) return false;
        return sales.some((sale) => sale.businessId === currentUser.business_id && sale.branchId === currentUser.branch_id && sale.cashierId === currentUser.id && !sale.shiftId && sale.status !== "synced");
    }

    async function prepareShiftClose() {
        if (!cashierShift) { setShiftError("No open cashier shift found."); return; }
        setShiftError("");
        let sales = await getOfflineSales();
        if (hasLegacyUnassignedOfflineSales(sales)) { setShiftError("Older offline cash sales without a register reference still exist on this device. Resolve them before closing."); return; }
        let blocking = getCurrentShiftOfflineSales(sales).filter(isOfflineSaleBlockingShiftClose);
        if (blocking.length > 0 && posOnline) { await syncOfflineQueue(); sales = await getOfflineSales(); blocking = getCurrentShiftOfflineSales(sales).filter(isOfflineSaleBlockingShiftClose); }
        if (blocking.length > 0) {
            const reviewCount = blocking.filter((sale) => sale.status === "review").length;
            if (!posOnline) setShiftError(`Cannot close this shift. ${blocking.length} offline cash sale(s) still require synchronization. Reconnect first.`);
            else if (reviewCount > 0) setShiftError(`Cannot close this shift. ${reviewCount} offline sale(s) require manager review.`);
            else setShiftError(`Cannot close this shift. ${blocking.length} offline sale(s) could not synchronize.`);
            return;
        }
        setCountedCash(""); setClosingNote(""); await loadCashierShift(); setShowCloseShiftModal(true);
    }

    async function loadOfflineReviews(reviewStatus: "pending" | "resolved" | "rejected" = offlineReviewStatusFilter) {
        if (!currentUser || !["owner", "manager"].includes(currentUser.role)) return;
        try {
            setOfflineReviewLoading(true); setOfflineReviewError("");
            setOfflineReviews(await posSalesApi.offlineReviews(reviewStatus));
        } catch (failure: any) {
            setOfflineReviewError(failure?.response?.data?.detail || "Unable to load offline sale reviews.");
        } finally { setOfflineReviewLoading(false); }
    }

    async function updateLocalQueueFromReview(review: OfflineSaleSyncReview, serverSale: Sale | null) {
        const local = (await getOfflineSales()).find((sale) => sale.offlineId === review.offline_id);
        if (!local) return;
        if (review.status === "resolved") await updateOfflineSale({ ...local, status: "synced", reviewId: review.id, serverSaleId: serverSale?.id ?? review.server_sale ?? null, lastError: "" });
        if (review.status === "rejected") await updateOfflineSale({ ...local, status: "rejected", reviewId: review.id, lastError: review.review_note || "Rejected by manager. Manual cash resolution required." });
        await refreshOfflineQueue();
    }

    async function handleOfflineReviewAction(action: "retry" | "honor_offline_price" | "reject") {
        if (!selectedOfflineReview || offlineReviewResolving) return;
        if (action === "reject" && !offlineReviewNote.trim()) { setOfflineReviewError("Enter a reason before rejecting an offline cash sale."); return; }
        try {
            setOfflineReviewResolving(true); setOfflineReviewError("");
            const result = await posSalesApi.resolveOfflineReview(selectedOfflineReview.id, action, offlineReviewNote.trim());
            setSelectedOfflineReview(result.review); await updateLocalQueueFromReview(result.review, result.sale); await loadOfflineReviews(offlineReviewStatusFilter);
            if (result.review.status === "resolved" && result.sale) { await loadCashierShift(); toast.success(`Offline sale ${result.review.sale_number} synchronized successfully.`); }
            if (result.review.status === "rejected") toast.error("Offline sale rejected. Resolve the physical cash manually.");
        } catch (failure: any) {
            const data = failure?.response?.data; setOfflineReviewError(data?.detail || "Unable to resolve this offline sale.");
            if (data?.review_id) {
                try { setSelectedOfflineReview(await posSalesApi.offlineReview(data.review_id)); await loadOfflineReviews(offlineReviewStatusFilter); } catch { /* Keep original API error. */ }
            }
        } finally { setOfflineReviewResolving(false); }
    }

    function offlineConflictLabel(value: string) { return value.replaceAll("_", " ").replace(/\b\w/g, (character) => character.toUpperCase()); }

    async function processOfflineCheckout() {
        if (!cart.length) return;
        if (!shiftOpen) { setCheckoutError("Offline sales require a shift that was confirmed open before disconnection."); return; }
        if (!cashierShift?.id) { setCheckoutError("The cached cashier shift is unavailable. Reconnect before accepting an offline sale."); return; }
        if (paymentMethod !== "cash") { setCheckoutError("Only cash payments are available while DukaOS is offline."); return; }
        if (discountTotal > 0) { setCheckoutError("Discounted sales require an online connection."); return; }
        if (cart.some((item) => Math.abs(item.unitPrice - getItemStandardPrice(item)) > 0.001)) { setCheckoutError("Price overrides require an online connection."); return; }
        if (!currentUser?.id || !currentUser.business_id || !currentUser.branch_id) { setCheckoutError("Your cached user profile is incomplete."); return; }
        const received = Number(cashReceived);
        if (loyaltyPointsToRedeem > 0 && !selectedCustomer) { setCheckoutError("Select a customer before redeeming loyalty points."); return; }
        if (loyaltyPointsToRedeem > 0 && loyaltyPointsToRedeem < Number(loyaltySettings?.minimum_redemption_points || 0)) { setCheckoutError(`Redeem at least ${loyaltySettings?.minimum_redemption_points || 0} loyalty points.`); return; }
        if (!Number.isFinite(received) || received < amountDueAfterLoyalty) { setCheckoutError("Cash received must cover the amount due after loyalty."); return; }
        try {
            setIsCheckingOut(true); setCheckoutError("");
            const queuedSale: OfflineQueuedSale = {
                offlineId: crypto.randomUUID(), businessId: currentUser.business_id, branchId: currentUser.branch_id,
                cashierId: currentUser.id, shiftId: cashierShift.id, saleNumber: generateOfflineSaleNumber(), customerId: selectedCustomer?.id ?? null,
                salespersonId: selectedSalespersonId,
                items: cart.map((item) => ({ productId: item.product.id, variantId: item.variant?.id ?? null, quantity: item.quantity.toFixed(2), expectedUnitPrice: item.unitPrice.toFixed(2) })),
                discounts: [], payment: { paymentMethod: "cash", amountReceived: received.toFixed(2) },
                loyaltyPointsToRedeem, expectedLoyaltyValue: loyaltyRedemptionValue.toFixed(2),
                expectedSubtotal: subtotal.toFixed(2), expectedDiscount: "0.00", expectedTax: tax.toFixed(2), expectedTotal: total.toFixed(2),
                createdAt: new Date().toISOString(), status: "pending", attempts: 0, lastError: "", serverSaleId: null,
            };
            await queueOfflineSale(queuedSale);
            setCart([]); setSelectedCustomer(null); setSelectedSalespersonId(null); setLoyaltyPointsToRedeem(0); setCashReceived(""); setShowCheckout(false);
            await refreshOfflineQueue();
            toast.info(`Offline cash sale ${queuedSale.saleNumber} is saved and pending sync.`);
        } catch (failure: any) { setCheckoutError(failure?.message || "Unable to save offline sale."); }
        finally { setIsCheckingOut(false); }
    }

    async function syncOfflineQueue() {
        if (!posOnline || isSyncingOffline) return;
        try {
            setIsSyncingOffline(true);
            const sales = await getOfflineSales();
            for (const queued of sales) {
                if (queued.status === "synced" || queued.status === "review" || queued.status === "rejected") continue;
                const syncing: OfflineQueuedSale = { ...queued, status: "syncing", attempts: queued.attempts + 1, lastError: "" };
                await updateOfflineSale(syncing);
                try {
                    const result = await posSalesApi.syncOfflineSale(syncing);
                    await updateOfflineSale({ ...syncing, status: "synced", serverSaleId: result.sale.id });
                } catch (failure: any) {
                    const requiresReview = failure?.response?.data?.requires_review === true;
                    const reviewId = failure?.response?.data?.review_id ?? null;
                    await updateOfflineSale({ ...syncing, status: requiresReview ? "review" : "failed", reviewId, lastError: failure?.response?.data?.detail || failure?.message || "Sync failed." });
                    if (!requiresReview) break;
                }
            }
            await refreshOfflineQueue(); await loadCashierShift();
        } finally { setIsSyncingOffline(false); }
    }

    useEffect(() => { void refreshOfflineQueue(); }, []);
    useEffect(() => { if (posOnline) void syncOfflineQueue(); }, [posOnline]);
    useEffect(() => {
        if (!posOnline || !currentUser || !["owner", "manager"].includes(currentUser.role)) return;
        void loadOfflineReviews("pending");
    }, [posOnline, currentUser?.id, currentUser?.role]);

    async function submitPaymentOverrideRequest() {
        if (!paymentOverrideContext || paymentOverrideReason.trim().length < 3) return;
        try {
            setRequestingPaymentOverride(true);
            setCheckoutError("");
            const approval = await posSalesApi.requestPaymentOverride(paymentOverrideContext.saleId, {
                action: "restricted_payment_method",
                payment_method: paymentOverrideContext.paymentMethod,
                amount: paymentOverrideContext.amount,
                reference: paymentOverrideContext.reference,
                reason: paymentOverrideReason.trim(),
            });
            setPaymentOverrideApprovals((current) => [...current.filter((item) => item.payment_method !== approval.payment_method), approval]);
            setShowPaymentOverride(false);
            setCheckoutError("Payment authorization requested. A manager must approve it before checkout can continue.");
        } catch (failure: any) {
            setCheckoutError(failure?.response?.data?.detail || "Unable to request payment authorization.");
        } finally {
            setRequestingPaymentOverride(false);
        }
    }

    async function processCheckout() {
        const checkoutTotal = amountDueAfterLoyalty;
        if (checkoutLockRef.current) return;
        if (!posOnline) {
            checkoutLockRef.current = true;
            try {
                await processOfflineCheckout();
            } finally {
                checkoutLockRef.current = false;
            }
            return;
        }
        let verifiedExternalPayment = false;
        if (!shiftOpen) {
            toast.error("Open your cashier shift before making a sale.");
            return;
        }
        if (paymentMethod !== "split" && !paymentMethodEnabled(paymentMethod)) {
            setCheckoutError("This payment method is not enabled for this branch.");
            return;
        }
        if (paymentMethod === "split" && !splitAvailable) {
            setCheckoutError("Split payment requires at least two enabled payment methods.");
            return;
        }
        if (cart.length === 0) return;
        if (loyaltyPointsToRedeem > 0 && loyaltyPointsToRedeem < Number(loyaltySettings?.minimum_redemption_points || 0)) {
            setCheckoutError(`Redeem at least ${loyaltySettings?.minimum_redemption_points || 0} loyalty points.`);
            return;
        }

        if (paymentMethod === "credit") {
            if (!selectedCustomer) {
                setCheckoutError("Select a customer for a credit sale.");
                return;
            }
            if (!selectedCustomer.allow_credit) {
                setCheckoutError("Credit is disabled for this customer.");
                return;
            }
            const outstanding = Number(selectedCustomer.outstanding_balance || 0);
            const limit = Number(selectedCustomer.credit_limit || 0);
            if (limit > 0 && outstanding + checkoutTotal > limit && !creditOverrideId) {
                setCheckoutError(
                    `Credit limit exceeded. Available credit is ${formatMoney(Math.max(limit - outstanding, 0))}.`,
                );
                return;
            }
        }

        checkoutLockRef.current = true;
        try {
            setIsCheckingOut(true);
            setCheckoutError("");

            const user = await authApi.me();
            if (!user.business_id || !user.branch_id) {
                throw new Error("Your account requires a business and branch.");
            }

            const existingPriceApproval = cart.find((item) => item.priceOverrideApproval)?.priceOverrideApproval;
            const existingPaymentApproval = paymentOverrideApprovals[0];
            const sale = discountApproval || existingPriceApproval || existingPaymentApproval
                ? await posSalesApi.get(discountApproval?.sale ?? existingPriceApproval?.sale ?? existingPaymentApproval.sale)
                : await createPOSSaleWithRetry({
                    business: user.business_id,
                    branch: user.branch_id,
                    customer_id: selectedCustomer?.id ?? null,
                    salesperson_id: selectedSalespersonId,
                    sale_number: generateSaleNumber(),
                });

            let completionStarted = false;
            let preserveDraft = Boolean(discountApproval || existingPriceApproval);
            try {
                let latestSale = sale;
                const overrideApprovals = new Map<string, SalePriceOverrideApproval>();
                let waitingForPriceApproval = false;
                for (const item of cart) {
                    if (Math.abs(item.unitPrice - getItemStandardPrice(item)) <= 0.001) continue;
                    preserveDraft = true;
                    let approval = item.priceOverrideApproval ?? null;
                    if (!approval) {
                        approval = await posSalesApi.requestPriceOverride(sale.id, {
                            product_id: item.product.id, variant_id: item.variant?.id ?? null,
                            quantity: item.quantity.toFixed(2), requested_price: item.unitPrice.toFixed(2),
                            reason: item.priceOverrideReason || "Manual selling price",
                        });
                    } else {
                        approval = await posSalesApi.priceOverride(approval.id);
                    }
                    setCart((current) => current.map((entry) => entry.key === item.key ? { ...entry, priceOverrideApproval: approval } : entry));
                    if (approval.status === "rejected") throw new Error(approval.review_note || "The manager rejected this price override.");
                    if (approval.status === "pending") waitingForPriceApproval = true;
                    else if (approval.status !== "approved" && approval.status !== "used") throw new Error("This price override is no longer valid.");
                    overrideApprovals.set(item.key, approval);
                }
                if (waitingForPriceApproval) throw new Error("Waiting for manager price approval.");

                for (let index = 0; index < cart.length; index += 1) {
                    const item = cart[index];
                    const existing = latestSale.items[index];
                    if (existing) {
                        const matches = existing.product === item.product.id
                            && (existing.variant ?? null) === (item.variant?.id ?? null)
                            && Math.abs(Number(existing.quantity) - item.quantity) <= 0.001
                            && Math.abs(Number(existing.unit_price) - item.unitPrice) <= 0.001;
                        if (!matches) throw new Error("The preserved draft no longer matches the POS cart.");
                        continue;
                    }
                    const approval = overrideApprovals.get(item.key);
                    if (approval?.status === "used") throw new Error("The used price approval has no matching sale item.");
                    latestSale = await posSalesApi.addItem(sale.id, {
                        product_id: item.product.id, variant_id: item.variant?.id ?? null,
                        quantity: String(item.quantity),
                        ...(approval ? { unit_price: item.unitPrice.toFixed(2), price_override_approval_id: approval.id } : {}),
                    });
                }
                let approvalId: number | null = null;
                let discountsAlreadyApplied = false;
                if (discountNeedsApproval) {
                    preserveDraft = true;
                    let approval = discountApproval;
                    if (!approval) {
                        if (discountApprovalReason.trim().length < 3) {
                            throw new Error("Enter a reason of at least 3 characters for manager approval.");
                        }
                        setRequestingDiscountApproval(true);
                        approval = await posSalesApi.requestDiscountApproval(
                            sale.id,
                            buildBackendDiscounts(latestSale.items),
                            discountApprovalReason.trim(),
                        );
                        setDiscountApproval(approval);
                        throw new Error("Discount approval requested. A manager must approve it before checkout can continue.");
                    }
                    approval = await posSalesApi.discountApproval(approval.id);
                    setDiscountApproval(approval);
                    if (approval.status === "pending") {
                        throw new Error("Discount approval is still pending manager review.");
                    }
                    if (approval.status === "rejected") {
                        throw new Error(approval.review_note || "The discount request was rejected by a manager.");
                    }
                    if (approval.status === "used") {
                        if (Math.abs(Number(latestSale.discount) - discountTotal) > 0.01) {
                            throw new Error("The previously approved discount no longer matches this sale.");
                        }
                        discountsAlreadyApplied = true;
                    } else if (approval.status !== "approved") {
                        throw new Error(`This discount approval is ${approval.status} and cannot be used.`);
                    } else {
                        approvalId = approval.id;
                    }
                }
                if (discountTotal > 0 && !discountsAlreadyApplied) latestSale = await posSalesApi.applyDiscounts(sale.id, buildBackendDiscounts(latestSale.items), approvalId);
                if (Math.abs(Number(latestSale.total) - total) > 0.01) throw new Error(`Sale total mismatch. POS: ${formatMoney(total)}, Server: ${formatMoney(latestSale.total)}.`);

                if (paymentMethod === "mpesa" && !mpesaManualMode) {
                    const normalizedMpesaPhone = normaliseKenyanPhone(mpesaPhone);
                    if (!normalizedMpesaPhone) throw new Error("Enter a valid Kenyan mobile number (07xx, 01xx or +254). ".trim());
                    setMpesaPaymentState("waiting"); setMpesaStatus("Waiting for customer to approve the payment on their phone…");
                    const initiated = await salesApi.initiateMpesaSTK(sale.id, normalizedMpesaPhone, loyaltyPointsToRedeem);
                    setMpesaCheckoutRequestId(initiated.checkout_request_id); setMpesaPendingSaleId(sale.id);
                    let stk = initiated;
                    for (let attempt = 0; attempt < 45 && stk.status === "pending"; attempt += 1) {
                        setMpesaPaymentState("waiting"); setMpesaStatus("Waiting for customer to approve the payment on their phone…");
                        await new Promise((resolve) => window.setTimeout(resolve, 2000));
                        stk = await salesApi.mpesaSTKStatus(initiated.checkout_request_id);
                    }
                    if (stk.status !== "success") {
                        const timedOut = stk.status === "pending" || /timeout/i.test(stk.status);
                        setMpesaPaymentState(timedOut ? "timed_out" : "failed");
                        if (timedOut) preserveDraft = true;
                        const reason = stk.response_description || `M-PESA payment ${stk.status.replaceAll("_", " ")}.`;
                        throw new Error(reason);
                    }
                    setMpesaPaymentState("success"); setMpesaStatus("Payment confirmed successfully.");
                    const completed = await posSalesApi.get(sale.id);

                    if (completed.status !== "completed") {
                        throw new Error(
                            "M-PESA was confirmed but the sale has not reached completed status yet. Do not repeat payment.",
                        );
                    }

                    setCompletedSale(completed);
                    await linkCompletedQuotation(completed);
                    setCheckoutRecoveryMessage("");
                    setCart([]);
                    setSelectedCustomer(null);
                    setSelectedSalespersonId(null);
                    setCreditOverrideId(null);
                    setSaleDiscountType("none"); setSaleDiscountValue(0); setDiscountError("");
                    setDiscountApproval(null); setDiscountApprovalReason("");
                    setShowCheckout(false);
                    setCashReceived("");
                    setCheckoutError("");
                    setMpesaPhone("");
                    setMpesaStatus("");
                    setMpesaPaymentState("idle");
                    await loadCashierShift();
                    return;
                }

                let payments: POSPaymentInput[];
                if (roundMoney(checkoutTotal) === 0) {
                    payments = [];
                } else if (paymentMethod === "cash") {
                    const received = Number(cashReceived);
                    if (!Number.isFinite(received) || received < checkoutTotal) {
                        throw new Error("Cash received must cover the sale total.");
                    }
                    payments = [{
                        payment_method: "cash" as const,
                        amount_received: received.toFixed(2),
                    }];
                } else if (paymentMethod === "mpesa") {
                    if (!mpesaReference.trim()) throw new Error("Enter the M-PESA transaction code after confirming the till payment.");
                    payments = [{ payment_method: "mpesa", amount: checkoutTotal.toFixed(2), reference: mpesaReference.trim() }];
                } else if (paymentMethod === "credit") {
                    payments = [{
                        payment_method: "credit",
                        amount: checkoutTotal.toFixed(2),
                        reference: null,
                    }];
                } else if (paymentMethod === "bank") {
                    const amount = bankAmount ? Number(bankAmount) : checkoutTotal;
                    if (!Number.isFinite(amount) || Math.abs(amount - checkoutTotal) > 0.001) throw new Error("Bank amount must equal the amount due.");
                    if (!bankReference.trim()) throw new Error("Bank transfer reference is required.");
                    payments = [{ payment_method: "bank", amount: amount.toFixed(2), reference: bankReference.trim() }];
                } else if (paymentMethod === "card") {
                    if (!cardReference.trim()) throw new Error("Enter the card terminal reference.");
                    if (cardLast4 && cardLast4.length !== 4) throw new Error("Card last four digits must contain 4 digits.");
                    payments = [{ payment_method: "card", amount: checkoutTotal.toFixed(2), reference: cardReference.trim(), payment_details: { card_last4: cardLast4 } }];
                } else if (paymentMethod === "cheque") {
                    if (!chequeNumber.trim()) throw new Error("Cheque number is required.");
                    if (!chequeBank.trim()) throw new Error("Cheque bank is required.");
                    if (!chequeDate) throw new Error("Cheque date is required.");
                    payments = [{ payment_method: "cheque", amount: checkoutTotal.toFixed(2), reference: chequeNumber.trim(), payment_details: { cheque_number: chequeNumber.trim(), bank_name: chequeBank.trim(), cheque_date: chequeDate } }];
                } else {
                    const cash = paymentMethodEnabled("cash") ? Number(splitCash || 0) : 0;
                    const mpesa = paymentMethodEnabled("mpesa") ? Number(splitMpesa || 0) : 0;
                    const credit = paymentMethodEnabled("credit") ? Number(splitCredit || 0) : 0;
                    const bank = paymentMethodEnabled("bank") ? Number(splitBank || 0) : 0;
                    const card = paymentMethodEnabled("card") ? Number(splitCard || 0) : 0;
                    const cheque = paymentMethodEnabled("cheque") ? Number(splitCheque || 0) : 0;
                    if (![cash, mpesa, credit, bank, card, cheque].every((amount) => Number.isFinite(amount) && amount >= 0)) {
                        throw new Error("Enter valid split-payment amounts.");
                    }
                    if (credit > 0 && (!selectedCustomer || !selectedCustomer.allow_credit)) {
                        throw new Error("Select a credit-enabled customer before adding credit to a split payment.");
                    }
                    if (credit > 0 && selectedCustomer) {
                        const outstanding = Number(selectedCustomer.outstanding_balance || 0);
                        const limit = Number(selectedCustomer.credit_limit || 0);
                        if (limit > 0 && outstanding + credit > limit && !creditOverrideId) {
                            throw new Error(
                                `Credit limit exceeded. Available credit is ${formatMoney(Math.max(limit - outstanding, 0))}.`,
                            );
                        }
                    }
                    const required = roundMoney(checkoutTotal);
                    if (card > 0 && !splitCardReference.trim()) throw new Error("Card terminal reference is required for the card portion.");
                    if (card > 0 && splitCardLast4 && splitCardLast4.length !== 4) throw new Error("Card last four digits must contain 4 digits.");
                    if (cheque > 0 && !splitChequeNumber.trim()) throw new Error("Cheque number is required for the cheque portion.");
                    if (cheque > 0 && !splitChequeBank.trim()) throw new Error("Cheque bank is required for the cheque portion.");
                    if (cheque > 0 && !splitChequeDate) throw new Error("Cheque date is required for the cheque portion.");
                    const nonCashAllocated = roundMoney(mpesa + bank + credit + card + cheque);
                    if (nonCashAllocated > required) {
                        throw new Error("Non-cash split payments cannot exceed the remaining amount due.");
                    }
                    const remainingForCash = roundMoney(required - nonCashAllocated);
                    if (cash < remainingForCash) {
                        throw new Error(`Remaining amount: ${formatMoney(roundMoney(remainingForCash - cash))}`);
                    }
                    if (remainingForCash === 0 && cash > 0) {
                        throw new Error("Cash is not required because non-cash payments already cover the sale total.");
                    }
                    if (bank > 0 && !splitBankReference.trim()) throw new Error("Bank reference is required for the bank portion.");
                    let verifiedMpesaReference = "";
                    if (mpesa > 0) {
                        if (!/^0?7\d{8}$|^2547\d{8}$/.test(splitMpesaPhone.trim())) {
                            throw new Error("Enter a valid Safaricom phone number for the M-PESA portion.");
                        }
                        setSplitMpesaStatus("Sending split M-PESA prompt...");
                        const initiated = await salesApi.initiateSplitMpesaSTK(
                            sale.id,
                            splitMpesaPhone.trim(),
                            mpesa.toFixed(2),
                            loyaltyPointsToRedeem,
                        );
                        let stk = initiated;
                        for (let attempt = 0; attempt < 45 && stk.status === "pending"; attempt += 1) {
                            setSplitMpesaStatus("Waiting for split M-PESA confirmation...");
                            await new Promise((resolve) => window.setTimeout(resolve, 2000));
                            stk = await salesApi.mpesaSTKStatus(initiated.checkout_request_id);
                        }
                        if (stk.status !== "success") {
                            throw new Error(stk.response_description || "M-PESA portion was not completed.");
                        }
                        if (!stk.payment_reference) {
                            throw new Error("M-PESA payment was confirmed but receipt number is unavailable.");
                        }
                        verifiedMpesaReference = stk.payment_reference;
                        setSplitMpesaStatus(`Verified: ${verifiedMpesaReference}`);
                        verifiedExternalPayment = true;
                    }
                    payments = [];
                    if (cash > 0) {
                        payments.push({
                            payment_method: "cash" as const,
                            amount_received: cash.toFixed(2),
                        });
                    }
                    if (mpesa > 0) {
                        payments.push({
                            payment_method: "mpesa" as const,
                            amount: mpesa.toFixed(2),
                            reference: verifiedMpesaReference,
                        });
                    }
                    if (bank > 0) payments.push({ payment_method: "bank", amount: bank.toFixed(2), reference: splitBankReference.trim() });
                    if (card > 0) payments.push({ payment_method: "card", amount: card.toFixed(2), reference: splitCardReference.trim(), payment_details: { card_last4: splitCardLast4 } });
                    if (cheque > 0) payments.push({ payment_method: "cheque", amount: cheque.toFixed(2), reference: splitChequeNumber.trim(), payment_details: { cheque_number: splitChequeNumber.trim(), bank_name: splitChequeBank.trim(), cheque_date: splitChequeDate } });
                    if (credit > 0) payments.push({ payment_method: "credit", amount: credit.toFixed(2) });
                }

                if (!(["owner", "manager"] as string[]).includes(user.role)) {
                    for (const payment of payments) {
                        const configured = availablePaymentMethods.find((method) => method.method_type === payment.payment_method);
                        if (!configured?.requires_manager) continue;
                        preserveDraft = true;
                        const amount = payment.amount ?? payment.amount_received ?? "0.00";
                        const reference = String(payment.reference || "");
                        let approval = paymentOverrideApprovals.find((item) =>
                            item.sale === sale.id
                            && item.payment_method === payment.payment_method
                            && Number(item.amount) === Number(amount)
                            && item.reference === reference
                        );
                        if (!approval) {
                            setPaymentOverrideContext({ saleId: sale.id, paymentMethod: payment.payment_method, amount, reference });
                            setPaymentOverrideReason("");
                            setShowPaymentOverride(true);
                            throw new Error(`${configured.name} requires manager authorization.`);
                        }
                        approval = await posSalesApi.paymentOverride(approval.id);
                        setPaymentOverrideApprovals((current) => current.map((item) => item.id === approval!.id ? approval! : item));
                        if (approval.status === "pending") throw new Error(`${configured.name} authorization is still pending manager review.`);
                        if (approval.status === "rejected") throw new Error(approval.review_note || `The ${configured.name} authorization was rejected.`);
                        if (approval.status !== "approved") throw new Error(`The ${configured.name} authorization is ${approval.status} and cannot be used.`);
                        payment.override_approval_id = approval.id;
                    }
                }

                completionStarted = true;
                const paymentSnapshot = structuredClone(payments);
                const completed = await completePOSSaleWithRetry(sale.id, paymentSnapshot, creditOverrideId, loyaltyPointsToRedeem);
                setCompletedSale(completed);
                await linkCompletedQuotation(completed);
                setCheckoutRecoveryMessage("");
                setCart([]);
                setSelectedCustomer(null);
                setSelectedSalespersonId(null);
                setCreditOverrideId(null);
                setOverrideReason("");
                setSaleDiscountType("none"); setSaleDiscountValue(0); setDiscountError("");
                setDiscountApproval(null); setDiscountApprovalReason("");
                setPaymentOverrideApprovals([]); setPaymentOverrideContext(null); setPaymentOverrideReason("");
                setShowCheckout(false);
                setCashReceived("");
                setCheckoutError("");
                setMpesaPhone("");
                setMpesaStatus("");
                setMpesaPaymentState("idle"); setMpesaManualMode(false); setMpesaReference(""); setMpesaCheckoutRequestId(""); setMpesaPendingSaleId(null);
                setSplitCash("");
                setSplitMpesa("");
                setSplitCredit("");
                setBankAmount("");
                setBankReference("");
                setCardReference(""); setCardLast4("");
                setChequeNumber(""); setChequeBank(""); setChequeDate("");
                setSplitBank("");
                setSplitBankReference("");
                setSplitCard(""); setSplitCardReference(""); setSplitCardLast4("");
                setSplitCheque(""); setSplitChequeNumber(""); setSplitChequeBank(""); setSplitChequeDate("");
                setSplitMpesaPhone("");
                setSplitMpesaStatus("");
                await loadCashierShift();
            } catch (checkoutFailure: any) {
                if (completionStarted) {
                    try {
                        const currentSale = await posSalesApi.get(sale.id);
                        if (currentSale.status === "completed") {
                            setCompletedSale(currentSale);
                            setCheckoutRecoveryMessage("");
                            setCart([]);
                            setSelectedCustomer(null);
                            setSelectedSalespersonId(null);
                            setCreditOverrideId(null);
                            setShowCheckout(false);
                            setCashReceived("");
                            setCheckoutError("");
                            await loadCashierShift();
                            return;
                        }
                    } catch (statusError) {
                        console.error("Unable to determine sale state.", statusError);
                    }
                    throw new Error(
                        "The checkout result could not be confirmed. Do not charge the customer again until the sale status is checked.",
                    );
                }
                if (!verifiedExternalPayment && !preserveDraft) {
                    try {
                        await posSalesApi.cancel(sale.id, "POS checkout failed");
                    } catch (cancellationError) {
                        console.error(cancellationError);
                    }
                }
                if (verifiedExternalPayment) {
                    const detail = checkoutFailure?.response?.data?.detail
                        || checkoutFailure?.message
                        || "Checkout failed.";
                    throw new Error(
                        `${detail} M-PESA has already been received. The draft sale was preserved for recovery.`,
                    );
                }
                throw checkoutFailure;
            }
        } catch (checkoutFailure: any) {
            console.error(checkoutFailure);
            if (paymentMethod === "mpesa" && mpesaPaymentState === "waiting") {
                setMpesaPaymentState("failed"); setMpesaStatus("Payment was not confirmed. Retry the prompt or use the till fallback.");
            }
            const rawDetail = String(checkoutFailure?.response?.data?.detail || checkoutFailure?.message || "");
            let message = getCheckoutFailureMessage(checkoutFailure);
            if (/shift|register/i.test(rawDetail)) message = "This cashier shift is no longer open. The sale was not completed.";
            else if (/business day/i.test(rawDetail)) message = "The business day is closed. A manager must reopen or start the correct business day before this sale can continue.";
            else if (/stock|insufficient/i.test(rawDetail)) message = rawDetail || "Stock changed during checkout. Adjust the cart before trying again.";
            else if (/price/i.test(rawDetail)) message = rawDetail || "A product price changed. Review the cart or use the existing manager approval workflow.";
            else if (/payment method.*(?:unavailable|disabled)/i.test(rawDetail)) {
                await loadPaymentMethods({ preserveSelection: true });
                message = "Payment methods changed. Please select a payment method again.";
            }
            setCheckoutError(message); setCheckoutRecoveryMessage(message);
            const status = checkoutFailure?.response?.status;
            if (!checkoutFailure?.response || status >= 500 || status === 409) void checkCheckoutRecovery();
        } finally {
            checkoutLockRef.current = false;
            setIsCheckingOut(false);
            setRequestingDiscountApproval(false);
        }
    }

    async function loadReceipts(search = receiptSearch) {
        try { setReceiptLoading(true); setReceiptError(""); setRecentReceipts(await posSalesApi.receipts(search.trim())); }
        catch (failure: any) { setReceiptError(failure?.response?.data?.detail || "Unable to load receipts."); }
        finally { setReceiptLoading(false); }
    }

    async function handleReceiptPrint(sale: Sale) {
        try {
            setCheckoutError(""); setReceiptError("");
            const result = await posSalesApi.printReceipt(sale.id);
            printSaleReceipt(result.receipt, result.print_log.print_type === "reprint", result.receipt.receipt_print_count, result.print_log.printed_by_name, result.print_log.printed_at);
            setRecentReceipts((current) => current.map((item) => item.id === sale.id ? result.receipt : item));
        } catch (failure: any) {
            const detail = failure?.response?.data?.detail || "Unable to print receipt.";
            setCheckoutError(detail); setReceiptError(detail);
        }
    }

    function printSaleReceipt(sale: Sale, isReprint = false, reprintNumber = 0, printedBy = "", printedAt = "") {

        const receiptWindow = window.open("", "_blank", "width=420,height=700");
        if (!receiptWindow) {
            setCheckoutError("Allow pop-ups to print the receipt.");
            return;
        }

        const escapeHtml = (value: unknown) =>
            String(value ?? "")
                .replaceAll("&", "&amp;")
                .replaceAll("<", "&lt;")
                .replaceAll(">", "&gt;")
                .replaceAll('"', "&quot;")
                .replaceAll("'", "&#039;");
        const money = (value: string | number) =>
            Number(value).toLocaleString("en-KE", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
            });
        const currency = businessConfig?.business.currency || "KES";
        const business = businessConfig?.business;
        const receipt = businessConfig?.receipt_settings;
        const paperSize = receipt?.paper_size || "80mm";
        const receiptWidth = paperSize === "58mm" ? "58mm" : paperSize === "a4" ? "210mm" : "80mm";
        const printWidth = paperSize === "58mm" ? "52mm" : paperSize === "a4" ? "190mm" : "72mm";

        const itemRows = sale.items
            .map((item) => {
                const variants = item.variant_values
                    ?.map((value) => `${value.type}: ${value.value}`)
                    .join(", ");
                return `
                    <div class="item">
                        <div class="item-name">${escapeHtml(item.product_name)}</div>
                        ${variants ? `<div class="variant">${escapeHtml(variants)}</div>` : ""}
                        ${item.variant_sku ? `<div class="sku">SKU: ${escapeHtml(item.variant_sku)}</div>` : ""}
                        <div class="item-line">
                            <span>${escapeHtml(item.quantity)} × ${money(item.unit_price)}</span>
                            <strong>${money(item.line_total)}</strong>
                        </div>
                        ${Number(item.returned_quantity) > 0 ? `<div class="small"><strong>${item.fully_returned ? "FULLY RETURNED" : `Returned: ${escapeHtml(item.returned_quantity)}`}</strong></div>` : ""}
                        ${Number(item.discount) > 0 ? `<div class="row small"><span>Discount</span><span>-${escapeHtml(currency)} ${money(item.discount)}</span></div>` : ""}
                    </div>`;
            })
            .join("");

        const paymentRows = sale.payments
            .map((payment) => {
                const method =
                    payment.payment_method === "mpesa"
                        ? "M-PESA"
                        : payment.payment_method.charAt(0).toUpperCase() +
                        payment.payment_method.slice(1);
                const cardLast4 = payment.payment_method === "card"
                    ? String(payment.payment_details?.card_last4 || "").replace(/\D/g, "").slice(-4)
                    : "";
                const chequeNumber = payment.payment_method === "cheque" ? payment.payment_details?.cheque_number : "";
                const chequeBank = payment.payment_method === "cheque" ? payment.payment_details?.bank_name : "";
                return `
                    <div class="row"><span>${escapeHtml(method)}</span><strong>${money(payment.amount)}</strong></div>
                    ${payment.reference ? `<div class="reference">Ref: ${escapeHtml(payment.reference)}</div>` : ""}
                    ${cardLast4 ? `<div class="reference">Card: **** ${escapeHtml(cardLast4)}</div>` : ""}
                    ${chequeNumber ? `<div class="reference">Cheque No: ${escapeHtml(chequeNumber)}</div>` : ""}
                    ${chequeBank ? `<div class="reference">Bank: ${escapeHtml(chequeBank)}</div>` : ""}
                    ${Number(payment.amount_received) > 0 ? `<div class="row small"><span>Received</span><span>${money(payment.amount_received)}</span></div>` : ""}
                    ${Number(payment.change_amount) > 0 ? `<div class="row small"><span>Change</span><strong>${money(payment.change_amount)}</strong></div>` : ""}`;
            })
            .join("") + (Number(sale.credit_amount) > 0
                ? `<div class="row"><span>CREDIT</span><strong>${money(sale.credit_amount)}</strong></div>`
                : "");

        const createdAt = new Date(sale.created_at).toLocaleString("en-KE");
        receiptWindow.document.write(`
            <!DOCTYPE html>
            <html>
            <head>
                <title>Receipt - ${escapeHtml(sale.sale_number)}</title>
                <meta charset="UTF-8" />
                <style>
                    * { box-sizing: border-box; }
                    body { margin: 0; padding: 16px; font-family: Arial, Helvetica, sans-serif; color: #111; background: #fff; font-size: 13px; }
                    .receipt { width: 100%; max-width: ${receiptWidth}; margin: 0 auto; }
                    .center { text-align: center; }
                    .business-name { font-size: 20px; font-weight: 700; margin-bottom: 4px; }
                    .subtitle { font-size: 12px; }
                    .reprint { margin-top: 4px; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
                    .receipt-status { margin-top: 6px; padding: 4px 6px; border-radius: 6px; font-size: 11px; font-weight: 700; text-align: center; }
                    .partially-returned { background: #fff7d6; } .refunded { background: #ffe5e5; } .voided { background: #e5e7eb; }
                    .receipt-watermark { margin: 10px 0; text-align: center; font-size: 24px; font-weight: 800; letter-spacing: 3px; }
                    .divider { border-top: 1px dashed #111; margin: 12px 0; }
                    .meta { line-height: 1.6; }
                    .item { margin-bottom: 12px; }
                    .item-name { font-weight: 700; }
                    .variant, .sku, .reference { margin-top: 2px; font-size: 11px; }
                    .item-line, .row { display: flex; justify-content: space-between; gap: 12px; margin-top: 4px; }
                    .small { font-size: 11px; }
                    .total { font-size: 17px; font-weight: 700; margin-top: 6px; }
                    .footer { margin-top: 18px; text-align: center; font-size: 11px; line-height: 1.5; }
                    @media print {
                        @page { size: ${receiptWidth} auto; margin: 4mm; }
                        body { padding: 0; }
                        .receipt { width: ${printWidth}; }
                    }
                </style>
            </head>
            <body>
                <div class="receipt">
                    <div class="center">${receipt?.show_business_name !== false ? `<div class="business-name">${escapeHtml(business?.trading_name || business?.name || "DukaOS POS")}</div>` : ""}${receipt?.show_phone && business?.phone ? `<div>${escapeHtml(business.phone)}</div>` : ""}${receipt?.show_address && business?.address ? `<div>${escapeHtml(business.address)}</div>` : ""}<div class="subtitle">Sales Receipt</div>${sale.receipt_status !== "COMPLETED" ? `<div class="receipt-status ${sale.receipt_status.toLowerCase().replaceAll(" ", "-")}">${escapeHtml(sale.receipt_status)}</div>` : ""}${isReprint ? `<div class="reprint">REPRINT #${reprintNumber}</div>` : ""}</div>
                    ${sale.receipt_status === "VOIDED" ? `<div class="receipt-watermark">VOIDED</div>` : ""}
                    <div class="divider"></div>
                    <div class="meta">
                        <div>Sale: <strong>${escapeHtml(sale.sale_number)}</strong></div>
                        <div>Sale Time: ${escapeHtml(createdAt)}</div>
                        <div>Cashier: ${escapeHtml(sale.cashier_name)}</div>
                        ${isReprint && printedBy ? `<div>Printed by: ${escapeHtml(printedBy)}</div>` : ""}
                        ${printedAt ? `<div>Printed: ${escapeHtml(new Date(printedAt).toLocaleString("en-KE"))}</div>` : ""}
                        <div>Customer: <strong>${escapeHtml(sale.customer_name || "Walk-in")}</strong></div>
                        ${sale.customer_phone ? `<div>Phone: ${escapeHtml(sale.customer_phone)}</div>` : ""}
                    </div>
                    <div class="divider"></div>
                    ${itemRows}
                    <div class="divider"></div>
                    <div class="row"><span>Subtotal</span><span>${escapeHtml(currency)} ${money(sale.subtotal)}</span></div>
                    ${Number(sale.discount) > 0 ? `<div class="row"><span>Discount</span><span>-${escapeHtml(currency)} ${money(sale.discount)}</span></div>` : ""}
                    ${Number(sale.tax) > 0 ? `<div class="row"><span>${escapeHtml(businessConfig?.tax_settings.tax_name || "Tax")}</span><span>${escapeHtml(currency)} ${money(sale.tax)}</span></div>` : ""}
                    <div class="row total"><span>TOTAL</span><span>${escapeHtml(currency)} ${money(sale.total)}</span></div>
                    ${sale.returned_item_count > 0 ? `<div class="row"><span>Returned Items</span><span>${sale.returned_item_count}</span></div>` : ""}
                    ${Number(sale.refund_total) > 0 ? `<div class="row"><span>Refunded</span><span>${escapeHtml(currency)} ${money(sale.refund_total)}</span></div>` : ""}
                    ${Number(sale.outstanding_balance) > 0 ? `<div class="row"><span>Outstanding</span><span>${escapeHtml(currency)} ${money(sale.outstanding_balance)}</span></div>` : ""}
                    <div class="divider"></div>
                    <strong>Payment</strong>
                    ${paymentRows}
                    ${Number(sale.credit_amount) > 0 ? `<div class="row"><span>Outstanding</span><strong>${escapeHtml(currency)} ${money(sale.credit_amount)}</strong></div>` : ""}
                    <div class="divider"></div>
                    <div class="footer"><strong>${escapeHtml(receipt?.receipt_footer || "Thank you for your purchase")}</strong><br />Powered by DukaOS</div>
                </div>
                <script>window.onload = function () { window.print(); };</script>
            </body>
            </html>`);
        receiptWindow.document.close();
    }

    const expectedShiftCash = Number(
        cashierShift?.live_expected_cash ?? cashierShift?.expected_cash ?? 0,
    );
    return (
        <AppLayout>
            <div className="space-y-6 pb-28 lg:pb-0">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
                    <div className="flex min-w-0 flex-wrap items-center gap-3">
                        <button type="button" onClick={() => { setShiftError(""); setShowShiftPanel(true); }} className="flex min-h-11 items-center gap-3 rounded-xl border border-slate-200 px-3 py-2 text-left hover:bg-slate-50">
                            <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${shiftOpen ? "bg-emerald-500" : "bg-amber-500"}`} />
                            <span className="min-w-0"><span className="block text-sm font-semibold text-slate-900">{shiftOpen ? `Register #${cashierShift?.id ?? "—"} · ${cashierShift?.cashier_name || currentUser?.first_name || "Cashier"}` : "Register closed"}</span><span className="block text-xs text-slate-500">{shiftOpen && cashierShift?.opened_at ? `Opened ${new Date(cashierShift.opened_at).toLocaleTimeString("en-KE", { hour: "2-digit", minute: "2-digit" })} · ` : ""}{shiftOpen ? "Shift open" : "Tap to open shift"}</span></span>
                        </button>
                        <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold ${posOnline ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-800"}`}><span className={`h-2 w-2 rounded-full ${posOnline ? "bg-emerald-500" : "bg-amber-500"}`} />{posOnline ? "Online" : "Offline"}</span>
                        {shiftOpen && !showCloseShiftModal && <span className="text-sm text-slate-700">Expected cash <strong>{formatMoney(expectedShiftCash)}</strong></span>}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                        <button type="button" onClick={() => { setCustomerError(""); setCustomerSearch(""); setShowCustomerSelector(true); }} className="min-h-10 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">{selectedCustomer ? <span className="flex items-center gap-2"><span>{selectedCustomer.name}</span>{loyaltySettings?.enabled && customerLoyalty?.is_active && <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">{customerLoyalty.points_balance.toLocaleString()} pts</span>}</span> : "Customer"}</button>
                        <button type="button" onClick={() => { setHoldError(""); void loadHeldSales(); setShowHeldSales(true); }} className="min-h-10 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">Held{heldSales.length > 0 && <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs">{heldSales.length}</span>}</button>
                        <button type="button" onClick={() => { setReceiptSearch(""); setReceiptError(""); setShowReceipts(true); void loadReceipts(""); }} className="min-h-10 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">{t.receipts}</button>
                        <details className="relative">
                        <summary className="min-h-10 cursor-pointer list-none rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">More actions</summary>
                        <div className="absolute right-0 top-12 z-30 grid min-w-56 gap-2 rounded-xl border border-slate-200 bg-white p-2 shadow-xl">
                        <button type="button" onClick={() => {
                            const firstMethod = availablePaymentMethods.find((method) =>
                                method.method_type === "cash" || method.method_type === "bank" || method.method_type === "credit"
                            );
                            if (firstMethod) setRecoveryPaymentMethod(firstMethod.method_type as "cash" | "bank" | "credit");
                            setSelectedRecoverySale(null);
                            setRecoveryError("");
                            void loadRecoverableSales();
                            setShowRecoveryModal(true);
                        }} className="rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-50">Recover payment</button>
                        <button type="button" disabled={!cart.length || isCheckingOut} onClick={() => { setHoldError(""); setShowHoldSale(true); }} className="rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40">Hold Sale</button>
                        {currentUser && ["owner", "manager"].includes(currentUser.role) && <button type="button" onClick={() => { setOfflineReviewError(""); setOfflineReviewNote(""); setSelectedOfflineReview(null); setOfflineReviewStatusFilter("pending"); setShowOfflineReviews(true); void loadOfflineReviews("pending"); }} className="rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-50">Offline reviews</button>}
                        {offlineQueue.some((sale) => ["pending", "failed", "syncing"].includes(sale.status)) && <button type="button" onClick={() => void syncOfflineQueue()} disabled={!posOnline || isSyncingOffline} className="rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">{isSyncingOffline ? "Syncing sales…" : `Sync ${offlineQueue.filter((sale) => ["pending", "failed", "syncing"].includes(sale.status)).length} offline sale(s)`}</button>}
                        {currentUser && ["owner", "manager"].includes(currentUser.role) && offlineQueue.some((sale) => sale.status === "review") && <button type="button" onClick={() => { setOfflineReviewStatusFilter("pending"); setShowOfflineReviews(true); void loadOfflineReviews("pending"); }} className="rounded-lg px-3 py-2 text-left text-sm font-medium text-red-700 hover:bg-red-50">{offlineQueue.filter((sale) => sale.status === "review").length} need review</button>}
                        <button type="button" onClick={confirmClearCurrentSale} disabled={!cart.length || isCheckingOut} className="border-t border-slate-100 px-3 py-2 text-left text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-40">{t.clearSale}</button>
                        </div>
                        </details>
                        <button type="button" onClick={() => setLanguage((value) => value === "en" ? "sw" : "en")} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" aria-label={t.language}>{language.toUpperCase()}</button>
                        <button type="button" onClick={() => setHelpOpen(true)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" aria-label={t.help}>? {t.help}</button>
                    </div>
                </div>
                {!posOnline ? <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">Offline mode: cash sales only. Stock quantities are last-known values and sales will sync when connection returns.</div> : checkoutRecoveryMessage ? <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3"><div className="font-semibold text-amber-800">Checkout needs verification</div><div className="mt-1 text-sm text-amber-700">{checkoutRecoveryMessage}</div><button type="button" onClick={() => void checkCheckoutRecovery()} className="mt-3 rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm font-semibold text-amber-800">Check recovery</button></div> : shiftError && !showCashMovementModal && !showCloseShiftModal ? <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{shiftError}</div> : (sourceQuotation || quotationLoadError) ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm">{quotationLoadError ? <p className="font-medium text-amber-800">{quotationLoadError}</p> : sourceQuotation && <div className="flex flex-wrap items-center justify-between gap-2"><span className="text-emerald-900"><strong>Quotation {sourceQuotation.quotation_number}</strong> · {sourceQuotation.customer_name}</span><span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold uppercase text-emerald-800">{sourceQuotation.status}</span></div>}</div> : null}

                <div className="grid min-h-0 gap-4 lg:grid-cols-[minmax(0,1fr)_400px]">
                    <div className="space-y-5">
                        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                            <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><div><h2 className="font-semibold text-slate-900">Scan or add a product</h2><p className="mt-1 text-xs text-slate-500">Use a barcode scanner or type a product code.</p></div><button type="button" aria-expanded={shortcutsOpen} aria-haspopup="dialog" onClick={() => setShortcutsOpen((open) => !open)} className="relative min-h-10 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700">Keyboard shortcuts{shortcutsOpen && <span role="dialog" aria-label="POS keyboard shortcuts" className="absolute right-0 top-12 z-30 grid min-w-64 grid-cols-2 gap-2 rounded-xl border border-slate-200 bg-white p-3 text-left text-xs text-slate-700 shadow-xl"><span><b>F1</b> Scan</span><span><b>F2</b> Search</span><span><b>F3</b> Hold</span><span><b>F4</b> Discount</span><span><b>F6</b> Pay</span><span><b>↑↓</b> Item</span><span><b>+</b> Increase qty</span><span><b>−</b> Decrease qty</span><span><b>Enter</b> Edit qty</span><span><b>Del</b> Remove</span><span><b>Esc</b> Close / clear</span></span>}</button></div>
                            <form onSubmit={handleLookup} className="flex gap-3">
                                <input
                                    ref={inputRef}
                                    type="text"
                                    value={code}
                                    onChange={(event) => setCode(event.target.value)}
                                    onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); if (!lookupLockRef.current) void handleLookup(); } }}
                                    placeholder={`${t.search} / barcode / SKU...`}
                                    autoComplete="off"
                                    className="min-h-14 min-w-0 flex-1 rounded-xl border-2 border-slate-300 bg-white px-4 py-3 text-lg outline-none transition placeholder:text-slate-400 focus:border-brand-600 focus:ring-4 focus:ring-brand-100"
                                />
                                <button
                                    type="submit"
                                    disabled={isSearching || !code.trim()}
                                    className="min-h-14 rounded-xl bg-brand-700 px-6 py-3 font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                    {isSearching ? "Searching..." : "Add"}
                                </button>
                            </form>
                            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500"><span>{t.scanHelp} USB and Bluetooth HID scanners are supported.</span><span className="font-medium text-slate-500">F1</span></div>
                            {quickAddOpen && <form onSubmit={createQuickAddProduct} className="mt-4 space-y-3 rounded-xl border border-brand-200 bg-brand-50 p-4"><div className="flex items-start justify-between gap-3"><div><h3 className="font-semibold text-slate-900">Add scanned product</h3><p className="text-xs text-slate-600">Code: {quickAddCode || "No barcode"}</p></div><button type="button" onClick={() => setQuickAddOpen(false)} className="rounded-lg border bg-white px-3 py-1.5 text-sm">Cancel</button></div><div className="grid gap-3 sm:grid-cols-3"><label className="text-sm font-medium">Product name<input required value={quickAddName} onChange={(event) => setQuickAddName(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" autoFocus /></label><label className="text-sm font-medium">Selling price<input required min="0.01" step="0.01" type="number" value={quickAddPrice} onChange={(event) => setQuickAddPrice(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" /></label><label className="text-sm font-medium">Opening stock<input required min="0.01" step="0.01" type="number" value={quickAddStock} onChange={(event) => setQuickAddStock(event.target.value)} className="mt-1 w-full rounded-lg border px-3 py-2" /></label></div>{quickAddError && <p role="alert" className="text-sm text-red-700">{quickAddError}</p>}<button type="submit" disabled={quickAddSaving || !shiftOpen} className="rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{quickAddSaving ? "Adding…" : "Create product and add to sale"}</button>{!shiftOpen && <span className="ml-3 text-xs text-amber-800">Open the shift before adding a product to a sale.</span>}</form>}
                            {scanMessage && <div className={`mt-3 rounded-lg border px-4 py-3 text-sm font-medium ${scanMessageType === "success" ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-red-200 bg-red-50 text-red-700"}`}>{scanMessage}</div>}
                            {error && (
                                <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                                    {error}
                                </div>
                            )}
                        </div>

                        <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
                            <div className="border-b border-slate-200 p-5">
                                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                                    <div>
                                        <h2 className="font-semibold text-slate-900">{labels.products}</h2>
                                        <p className="mt-1 text-xs text-slate-500">
                                            Search or tap a product to add it to the current sale.
                                        </p>
                                    </div>
                                    <div className="flex w-full gap-2 lg:max-w-lg">
                                        <input
                                            ref={productSearchRef}
                                            type="search"
                                            value={productSearch}
                                            onChange={(event) => setProductSearch(event.target.value)}
                                            onKeyDown={(event) => { if (event.key === "Escape") { event.preventDefault(); setProductSearch(""); focusScanner(); } }}
                                            placeholder="Search product name, SKU, or barcode..."
                                            className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-slate-500 focus:ring-2 focus:ring-slate-100"
                                        />
                                        {productSearch && <button type="button" onClick={() => setProductSearch("")} className="rounded-xl border px-4 py-3 text-sm font-medium text-slate-600">Clear</button>}
                                    </div>
                                </div>

                                <div className="mt-4 flex gap-2 overflow-x-auto pb-1">
                                    <button
                                        type="button"
                                        disabled={isCheckingOut}
                                        onClick={() => setSelectedCategory(null)}
                                        className={`whitespace-nowrap rounded-full px-4 py-2 text-sm font-medium ${selectedCategory === null
                                                ? "bg-brand-600 text-white"
                                                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                                            }`}
                                    >
                                        All
                                    </button>
                                    {categories.map((category) => (
                                        <button
                                            key={category.id}
                                            type="button"
                                            onClick={() => setSelectedCategory(category.id)}
                                            className={`whitespace-nowrap rounded-full px-4 py-2 text-sm font-medium ${selectedCategory === category.id
                                                    ? "bg-brand-600 text-white"
                                                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                                                }`}
                                        >
                                            {category.name}
                                        </button>
                                    ))}
                                </div>
                            </div>

                            {productGridError && (
                                <div className="m-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                                    {productGridError}
                                </div>
                            )}
                            {stockError && (
                                <div className="m-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
                                    {stockError}
                                </div>
                            )}
                            {isLoadingStock && (
                                <p className="px-5 pb-3 text-xs text-slate-500">
                                    Updating branch stock...
                                </p>
                            )}

                            {isLoadingProducts ? (
                                <div className="flex min-h-72 items-center justify-center">
                                    <p className="text-sm text-slate-500">Loading products...</p>
                                </div>
                            ) : visibleProducts.length === 0 ? (
                                <div className="flex min-h-72 items-center justify-center p-6 text-center">
                                    <div>
                                        <p className="font-medium text-slate-700">No products found</p>
                                        <p className="mt-1 text-sm text-slate-500">
                                            Try another search or category.
                                        </p>
                                    </div>
                                </div>
                            ) : (
                                <>
                                {favoriteProducts.length > 0 && <div className="border-b bg-amber-50/50 p-4"><h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-800"><Star size={16} className="fill-amber-400 text-amber-500" />{t.favourites}</h3><div className="flex flex-wrap gap-2">{favoriteProducts.map((favorite) => <button key={favorite.id} type="button" onClick={() => void handleProductSelect(favorite)} className="rounded-lg border border-amber-200 bg-white px-3 py-2 text-sm font-medium hover:bg-amber-50">{favorite.name} <span className="ml-1 text-xs text-slate-500">{formatMoney(favorite.selling_price)}</span></button>)}</div></div>}
                                <div className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
                                    {visibleProducts.map((product) => {
                                        const primaryImage =
                                            product.images.find((image) => image.is_primary) ||
                                            product.images[0];
                                        const stock = getProductStock(product.id);

                                        return (
                                            <div key={product.id} className="relative">
                                            {!product.barcode && <button type="button" aria-label={`${favoriteIds.includes(product.id) ? "Remove from" : "Add to"} favourites: ${product.name}`} onClick={() => setFavorite(product)} className="absolute right-2 top-2 z-10 rounded-full bg-white/95 p-2 text-amber-500 shadow"><Star size={16} className={favoriteIds.includes(product.id) ? "fill-amber-400" : ""} /></button>}
                                            <button
                                                type="button"
                                                disabled={isLoadingVariants}
                                                onClick={() => void handleProductSelect(product)}
                                                className="group flex min-h-28 flex-col justify-between overflow-hidden rounded-xl border border-slate-200 bg-white text-left transition hover:border-slate-400 hover:shadow-sm disabled:cursor-wait disabled:opacity-60"
                                            >
                                                <div className="aspect-[3/1] overflow-hidden bg-slate-100">
                                                    {primaryImage ? (
                                                        <img
                                                            src={primaryImage.image_url}
                                                            alt={product.name}
                                                            className="h-full w-full object-cover transition group-hover:scale-[1.03]"
                                                        />
                                                    ) : (
                                                        <div className="flex h-full items-center justify-center text-slate-300">
                                                            <Package size={36} strokeWidth={1.5} aria-hidden="true" />
                                                        </div>
                                                    )}
                                                </div>
                                                <div className="p-3">
                                                    <h3 className="line-clamp-2 text-sm font-semibold text-slate-900">
                                                        {product.name}
                                                    </h3>
                                                    <p className="mt-1 truncate text-xs text-slate-500">{product.sku}</p>
                                                    <div className="mt-2">
                                                                {!posOnline ? <span className="inline-flex rounded-full bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700">Stock: Last known</span> : stock.in_stock ? (
                                                            <span
                                                                className={`inline-flex rounded-full px-2 py-1 text-xs font-medium ${stock.low_stock
                                                                        ? "bg-amber-50 text-amber-700"
                                                                        : "bg-emerald-50 text-emerald-700"
                                                                    }`}
                                                            >
                                                                {stock.low_stock
                                                                    ? `Low: ${stock.quantity}`
                                                                    : `Stock: ${stock.quantity}`}
                                                            </span>
                                                        ) : (
                                                            <span className="inline-flex rounded-full bg-red-50 px-2 py-1 text-xs font-medium text-red-700">
                                                                Out of stock
                                                            </span>
                                                        )}
                                                    </div>
                                                    <div className="mt-3 flex items-end justify-between gap-2">
                                                        <span className="text-sm font-bold text-slate-900">
                                                            {formatMoney(product.selling_price)}
                                                        </span>
                                                        <span className="rounded-md bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-700">{shiftOpen ? "Add" : "Closed"}</span>
                                                    </div>
                                                    {product.barcode && <div className="mt-1 truncate text-xs text-slate-500">{product.barcode}</div>}
                                                </div>
                                            </button>
                                            </div>
                                        );
                                    })}
                                </div>
                                </>
                            )}

                            {productCount > 0 && (
                                <div className="flex flex-col gap-3 border-t border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
                                    <p className="text-xs text-slate-500">
                                        Page {productPage} of {productTotalPages} • {productCount} products
                                    </p>
                                    <div className="flex gap-2">
                                        <button
                                            type="button"
                                            disabled={productPage <= 1}
                                            onClick={() => setProductPage((page) => Math.max(1, page - 1))}
                                            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                                        >
                                            Previous
                                        </button>
                                        <button
                                            type="button"
                                            disabled={productPage >= productTotalPages}
                                            onClick={() => setProductPage((page) => Math.min(productTotalPages, page + 1))}
                                            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                                        >
                                            Next
                                        </button>
                                    </div>
                                </div>
                            )}
                        </div>

                        {result && (
                            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                                <div className="flex items-center justify-between">
                                    <div>
                                        <h2 className="font-semibold text-slate-900">
                                            {result.product.name}
                                        </h2>
                                        <p className="mt-1 text-sm text-slate-500">
                                            {result.variant?.sku || result.product.sku}
                                        </p>
                                    </div>
                                    <button
                                        type="button"
                                        onClick={() => addLookupToCart(result)}
                                        className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white"
                                    >
                                        Add to Cart
                                    </button>
                                </div>
                            </div>
                        )}

                        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:hidden">
                            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
                                <div>
                                    <h2 className="font-semibold text-slate-900">
                                        Sale Items
                                    </h2>
                                    <p className="text-xs text-slate-500">
                                        {cartItemCount} item{cartItemCount === 1 ? "" : "s"}
                                    </p>
                                </div>
                                <span className="text-xs text-slate-500">{cart.length} line(s)</span>
                            </div>

                            {cart.length === 0 ? (
                                <div className="flex min-h-72 items-center justify-center px-6 text-center">
                                    <div>
                                        <ShoppingCart className="mx-auto text-slate-300" size={42} strokeWidth={1.5} aria-hidden="true" />
                                        <p className="mt-3 font-medium text-slate-700">
                                            Cart is empty
                                        </p>
                                        <p className="mt-1 text-sm text-slate-500">
                                            Scan a barcode, enter a SKU, or choose a product to begin.
                                        </p>
                                        <button type="button" onClick={() => focusScanner()} className="mt-4 rounded-lg border px-4 py-2 text-sm font-medium">Focus Scanner — F1</button>
                                    </div>
                                </div>
                            ) : (
                                <div className="max-h-[52vh] min-h-0 space-y-2 overflow-y-auto p-2">
                                    {cart.map((item, index) => {
                                        const gross = getItemGross(item);
                                        const lineDiscount = getItemDiscount(item);
                                        const lineTotal = Math.max(gross - lineDiscount, 0);

                                        return (
                                            <div ref={(element) => { cartRowRefs.current[item.key] = element; }} key={item.key} onClick={() => setSelectedCartIndex(index)} className={`rounded-xl border px-3 py-2 transition ${selectedCartIndex === index ? "border-slate-900 bg-slate-50 ring-1 ring-inset ring-slate-900" : "border-slate-200 bg-white"}`}>
                                                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                                                    <div className="min-w-0 flex-1">
                                                        <div className="flex flex-wrap items-center gap-2">
                                                            <h3 className="font-semibold text-slate-900">
                                                                {item.product.name}
                                                            </h3>
                                                            {item.variant && (
                                                                <span className="rounded-full bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700">
                                                                    Variant
                                                                </span>
                                                            )}
                                                        </div>
                                                        <p className="mt-1 text-xs text-slate-500">
                                                            SKU: {item.variant?.sku || item.product.sku}
                                                        </p>
                                                        {item.promotionName && <p className="mt-1 text-xs font-semibold text-emerald-700">Offer applied: {item.promotionName}</p>}
                                                        {item.variant && (
                                                            <div className="mt-2 flex flex-wrap gap-1.5">
                                                                {item.variant.value_details.map((value) => (
                                                                    <span
                                                                        key={value.id}
                                                                        className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-600"
                                                                    >
                                                                        {value.type}: {value.value}
                                                                    </span>
                                                                ))}
                                                            </div>
                                                        )}
                                                        <p className="mt-2 text-sm text-slate-600">
                                                            {formatMoney(item.unitPrice)} each
                                                        </p>
                                                        <button type="button" disabled={!posOnline} onClick={() => {
                                                            setPriceOverrideItemKey(item.key);
                                                            setOverridePrice(String(item.unitPrice));
                                                            setPriceOverrideReason(item.priceOverrideReason || "");
                                                            setError("");
                                                        }} className="mt-1 text-xs font-semibold text-amber-700 disabled:opacity-40">Override Price</button>
                                                        {item.priceOverrideApproval && <p className="mt-1 text-xs font-medium capitalize text-amber-700">Price approval: {item.priceOverrideApproval.status}</p>}
                                                        {priceOverrideItemKey === item.key && (
                                                            <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3">
                                                                <p className="text-xs text-amber-800">Normal price: {formatMoney(getItemStandardPrice(item))}</p>
                                                                <input type="number" min="0.01" step="0.01" value={overridePrice} onChange={(event) => setOverridePrice(event.target.value)} className="mt-2 w-full rounded-lg border px-3 py-2 text-sm" placeholder="New selling price" />
                                                                <textarea value={priceOverrideReason} onChange={(event) => setPriceOverrideReason(event.target.value)} rows={2} className="mt-2 w-full rounded-lg border px-3 py-2 text-sm" placeholder="Reason for price override" />
                                                                <div className="mt-2 flex gap-2"><button type="button" onClick={savePriceOverride} className="rounded-lg bg-amber-700 px-3 py-2 text-xs font-semibold text-white">Save Override</button><button type="button" onClick={() => setPriceOverrideItemKey(null)} className="rounded-lg border px-3 py-2 text-xs">Cancel</button></div>
                                                            </div>
                                                        )}
                                                        <div className="mt-3 flex flex-wrap items-center gap-2">
                                                            <select value={item.discountType} disabled={!posOnline} onChange={(e) => updateItemDiscount(item.key, e.target.value as CartItem["discountType"], e.target.value === "none" ? 0 : item.discountValue)} className="rounded-lg border px-2 py-2 text-xs disabled:opacity-40"><option value="none">No Discount</option><option value="fixed">Fixed KES</option><option value="percentage">Percentage %</option></select>
                                                            {item.discountType !== "none" && <input type="number" disabled={!posOnline} min="0" max={item.discountType === "percentage" ? 100 : gross} step="0.01" value={item.discountValue} onChange={(e) => updateItemDiscount(item.key, item.discountType, Number(e.target.value))} className="w-24 rounded-lg border px-2 py-2 text-xs disabled:opacity-40" />}
                                                            {lineDiscount > 0 && <span className="text-xs text-emerald-700">− {formatMoney(lineDiscount)}</span>}
                                                        </div>
                                                    </div>

                                                    <div className="flex flex-wrap items-center gap-2">
                                                        <div className="flex items-center rounded-lg border border-slate-300">
                                                            <button
                                                                type="button"
                                                                onClick={(event) => { event.stopPropagation(); void updateCartQuantitySafe(item, item.quantity - 1); }}
                                                                className="min-h-11 w-11 text-lg text-slate-700 hover:bg-slate-50"
                                                            >
                                                                −
                                                            </button>
                                                            {editingQuantityKey === item.key ? <input autoFocus type="number" min="0.01" step="0.01" defaultValue={item.quantity} onClick={(event) => event.stopPropagation()} onBlur={(event) => { const value = Number(event.target.value); if (Number.isFinite(value) && value > 0) void updateCartQuantitySafe(item, value); setEditingQuantityKey(null); focusScanner(); }} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); const value = Number(event.currentTarget.value); if (Number.isFinite(value) && value > 0) void updateCartQuantitySafe(item, value); setEditingQuantityKey(null); focusScanner(); } else if (event.key === "Escape") { event.preventDefault(); setEditingQuantityKey(null); focusScanner(); } }} className="h-10 w-20 border-x border-slate-300 text-center text-sm outline-none" /> : <button type="button" onClick={(event) => { event.stopPropagation(); setEditingQuantityKey(item.key); }} className="h-10 min-w-20 border-x border-slate-300 px-3 text-center text-sm font-semibold">{item.quantity}</button>}
                                                            <button
                                                                type="button"
                                                                onClick={(event) => { event.stopPropagation(); void updateCartQuantitySafe(item, item.quantity + 1); }}
                                                                className="min-h-11 w-11 text-lg text-slate-700 hover:bg-slate-50"
                                                            >
                                                                +
                                                            </button>
                                                        </div>
                                                        <div className="w-28 text-right">
                                                            <p className="text-xs text-slate-500">Total</p>
                                                            {lineDiscount > 0 && <p className="text-xs text-slate-500 line-through">{formatMoney(gross)}</p>}
                                                            <p className="font-semibold text-slate-900">
                                                                {formatMoney(lineTotal)}
                                                            </p>
                                                        </div>
                                                        <button
                                                            type="button"
                                                            onClick={(event) => { event.stopPropagation(); removeItem(item.key); focusScanner(); }}
                                                            className="rounded-lg border border-red-200 px-3 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
                                                        >
                                                            Remove
                                                        </button>
                                                    </div>
                                                </div>
                                            </div>
                                        );
                                    })}
                                </div>
                            )}
                        </div>
                    </div>

                    <div id="pos-cart" className="min-w-0 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)]">
                        <div className="max-h-[calc(100vh-2rem)] overflow-y-auto rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                                <h2 className="font-semibold text-slate-900">
                                    Current Sale
                                </h2>
                                <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                                    {cartItemCount} items
                                </span>
                            </div>
                            <div className="my-4 hidden max-h-[34vh] space-y-2 overflow-y-auto lg:block">
                                {cart.length === 0 ? <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center"><ShoppingCart className="mx-auto text-slate-300" size={32} aria-hidden="true" /><p className="mt-2 font-medium text-slate-700">Your sale is empty</p><p className="mt-1 text-sm text-slate-500">Scan a product or choose one from the catalog.</p></div> : cart.map((item) => {
                                    const lineTotal = Math.max(getItemGross(item) - getItemDiscount(item), 0);
                                    return <div key={item.key} className="rounded-lg border border-slate-200 p-3"><div className="flex items-start justify-between gap-2"><div className="min-w-0"><p className="truncate text-sm font-semibold text-slate-900">{item.product.name}{item.variant ? ` · ${item.variant.sku}` : ""}</p><p className="mt-1 text-xs text-slate-500">{formatMoney(item.unitPrice)} each</p></div><span className="shrink-0 text-sm font-bold text-slate-900">{formatMoney(lineTotal)}</span></div><div className="mt-2 flex items-center justify-between gap-2"><div className="flex items-center rounded-lg border"><button type="button" aria-label={`Decrease ${item.product.name}`} onClick={() => void updateCartQuantitySafe(item, item.quantity - 1)} className="min-h-9 w-9 text-lg hover:bg-slate-50">−</button><span className="min-w-10 text-center text-sm font-semibold">{item.quantity}</span><button type="button" aria-label={`Increase ${item.product.name}`} onClick={() => void updateCartQuantitySafe(item, item.quantity + 1)} className="min-h-9 w-9 text-lg hover:bg-slate-50">+</button></div><div className="flex items-center gap-2"><select aria-label={`Discount for ${item.product.name}`} value={item.discountType} disabled={!posOnline} onChange={(event) => updateItemDiscount(item.key, event.target.value as CartItem["discountType"], event.target.value === "none" ? 0 : item.discountValue)} className="max-w-28 rounded-lg border px-2 py-2 text-xs disabled:opacity-40"><option value="none">No discount</option><option value="fixed">Fixed KES</option><option value="percentage">Percent</option></select><button type="button" aria-label={`Remove ${item.product.name}`} onClick={() => removeItem(item.key)} className="rounded-lg px-2 py-1 text-lg text-red-600 hover:bg-red-50">×</button></div></div>{item.discountType !== "none" && <input aria-label={`Discount value for ${item.product.name}`} type="number" min="0" max={item.discountType === "percentage" ? 100 : getItemGross(item)} step="0.01" value={item.discountValue} onChange={(event) => updateItemDiscount(item.key, item.discountType, Number(event.target.value))} className="mt-2 w-full rounded-lg border px-3 py-2 text-sm" />}</div>;
                                })}
                            </div>
                            <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4">
                                <div className="flex items-start justify-between gap-3">
                                    <div className="min-w-0">
                                        <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Customer</p>
                                        {selectedCustomer ? (
                                            <>
                                                <p className="mt-1 truncate font-semibold text-slate-900">{selectedCustomer.name}</p>
                                                <p className="mt-1 text-xs text-slate-500">{selectedCustomer.phone || "No phone number"}</p>
                                            </>
                                        ) : (
                                            <>
                                                <p className="mt-1 font-semibold text-slate-900">Walk-in Customer</p>
                                                <p className="mt-1 text-xs text-slate-500">No customer attached</p>
                                            </>
                                        )}
                                    </div>
                                    <button
                                        type="button"
                                        disabled={isCheckingOut}
                                        onClick={() => {
                                            setCustomerError("");
                                            setCustomerSearch("");
                                            setShowCustomerSelector(true);
                                        }}
                                        className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                                    >
                                        {selectedCustomer ? "Change" : "Select"}
                                    </button>
                                </div>
                                {selectedCustomer && (
                                    <button type="button" disabled={isCheckingOut} onClick={() => setSelectedCustomer(null)} className="mt-3 text-xs font-medium text-red-600 hover:text-red-700 disabled:opacity-40">
                                        Remove customer
                                    </button>
                                )}
                            </div>
                            <details className="mt-3 rounded-xl border border-slate-200 bg-white">
                                <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-700">More sale options</summary>
                                <div className="space-y-3 border-t p-3">
                            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                                <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-slate-500">Salesperson</label>
                                <select
                                    disabled={isCheckingOut}
                                    value={selectedSalespersonId ?? ""}
                                    onChange={(event) => setSelectedSalespersonId(event.target.value ? Number(event.target.value) : null)}
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                                >
                                    <option value="">No Salesperson</option>
                                    {salespersons.map((person) => (
                                        <option key={person.id} value={person.id}>
                                            {`${person.first_name} ${person.last_name}`.trim() || person.username} — {person.commission_rate}%
                                        </option>
                                    ))}
                                </select>
                            </div>
                            <div className="rounded-xl border bg-slate-50 p-4">
                                <p className="mb-3 text-sm font-medium">Sale Discount</p>
                                <div className="mb-3 rounded-lg border bg-white px-3 py-2 text-xs">{canApplyDiscount ? <>Discount authority: <strong>{discountUnlimited ? "Unlimited" : `Up to ${maxDiscountPercentage}%`}</strong></> : <span className="font-medium text-amber-700">Your account cannot apply discounts.</span>}</div>
                                <div className="grid grid-cols-3 gap-2">{([['none', 'None'], ['fixed', 'KES'], ['percentage', '%']] as const).map(([type, label]) => <button key={type} type="button" disabled={!posOnline} onClick={() => updateSaleDiscount(type, type === "none" ? 0 : saleDiscountValue)} className={`rounded-lg border px-2 py-2 text-xs disabled:opacity-40 ${saleDiscountType === type ? "bg-brand-600 text-white" : "bg-white"}`}>{label}</button>)}</div>
                                {saleDiscountType !== "none" && <input type="number" disabled={!posOnline} min="0" max={saleDiscountType === "percentage" ? 100 : afterItemDiscount} step="0.01" value={saleDiscountValue} onChange={(e) => updateSaleDiscount(saleDiscountType, Number(e.target.value))} className="mt-3 w-full rounded-lg border px-3 py-2 text-sm disabled:opacity-40" />}
                                {!posOnline && <p className="mt-2 text-xs text-amber-700">Discounts are unavailable offline because authorization requires a connection.</p>}
                                {discountNeedsApproval && (
                                    <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                                        <p className="font-semibold">Manager approval required ({discountPercentage.toFixed(2)}%).</p>
                                        <textarea value={discountApprovalReason} onChange={(event) => setDiscountApprovalReason(event.target.value)} placeholder="Reason for this discount" rows={2} className="mt-2 w-full rounded-lg border border-amber-200 bg-white px-3 py-2 text-sm" />
                                        {discountApproval && <p className="mt-2 font-medium">Approval #{discountApproval.id}: {discountApproval.status.replaceAll("_", " ")}</p>}
                                        {requestingDiscountApproval && <p className="mt-2">Submitting approval request…</p>}
                                    </div>
                                )}
                            </div>
                                </div>
                            </details>
                            <div className="sticky bottom-0 mt-5 border-t bg-white/95 p-4 backdrop-blur">
                            <div className="space-y-3 py-3">
                                <SummaryRow label="Subtotal" value={formatMoney(subtotal)} />
                                <SummaryRow label="Item Discounts" value={itemDiscountTotal ? `-${formatMoney(itemDiscountTotal)}` : formatMoney(0)} />
                                <SummaryRow label="Sale Discount" value={saleDiscountAmount ? `-${formatMoney(saleDiscountAmount)}` : formatMoney(0)} />
                                <SummaryRow label="Total Discount" value={discountTotal ? `-${formatMoney(discountTotal)}` : formatMoney(0)} />
                                <SummaryRow label="Tax" value={formatMoney(tax)} />
                            </div>
                            <div className="border-t border-slate-200 pt-3">
                                <div className="flex items-end justify-between gap-3">
                                    <div><div className="text-xs font-medium uppercase tracking-wide text-slate-500">Total</div><div className="text-xs text-slate-500">{cart.length} line(s)</div></div>
                                    <span className="text-3xl font-bold tracking-tight text-slate-950">
                                        {formatMoney(total)}
                                    </span>
                                </div>
                                <button
                                    type="button"
                                    disabled={!shiftOpen || cart.length === 0}
                                    onClick={() => {
                                        setCheckoutError("");
                                        setScanMessage(""); setScanMessageType("");
                                        void loadPaymentMethods();
                                        setShowCheckout(true);
                                        setMpesaStatus("");
                                    }}
                                    className="mt-4 hidden min-h-11 w-full rounded-xl bg-slate-950 px-5 py-4 text-base font-bold text-white disabled:cursor-not-allowed disabled:opacity-40 lg:block"
                                >
                                    {shiftOpen ? "Pay — F6" : "Open Shift First"}
                                </button>
                                {discountError && <div className="mt-3 rounded-lg bg-red-50 p-2 text-xs text-red-700">{discountError}</div>}
                            </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <div className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 p-3 shadow-[0_-8px_24px_rgba(15,23,42,.12)] backdrop-blur lg:hidden">
                <div className="mx-auto flex max-w-3xl items-center gap-3">
                    <div className="min-w-0 flex-1"><p className="text-xs font-medium text-slate-500">{cartItemCount} item{cartItemCount === 1 ? "" : "s"}</p><p className="truncate text-lg font-bold text-slate-950">{formatMoney(total)}</p></div>
                    <button type="button" disabled={!shiftOpen || cart.length === 0 || isCheckingOut} onClick={() => { if (!shiftOpen || !cart.length) return; setCheckoutError(""); setScanMessage(""); setScanMessageType(""); setPaymentMethod("cash"); void loadPaymentMethods(); setShowCheckout(true); setMpesaStatus(""); }} className="min-h-12 min-w-36 rounded-xl bg-brand-700 px-6 py-3 text-base font-bold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50">{shiftOpen ? "Pay" : "Open shift"}</button>
                </div>
                {!shiftOpen && <p className="mx-auto mt-1 max-w-3xl text-xs text-amber-700">Open your cashier shift before taking payment.</p>}
                {cart.length === 0 && shiftOpen && <p className="mx-auto mt-1 max-w-3xl text-xs text-slate-500">Add an item to start a sale.</p>}
            </div>
            <div aria-live="polite" aria-atomic="true" className="sr-only">{announcement}</div>
            <Modal open={showShiftPanel} onClose={() => setShowShiftPanel(false)} title="Cashier shift" description={cashierShift && shiftOpen ? `${cashierShift.cashier_name} · Shift #${cashierShift.id}` : "Open a register to begin taking sales."} className="!mr-0 !ml-auto !h-full !max-w-md !overflow-y-auto !rounded-none !rounded-l-2xl !p-6">
                <div className="space-y-5">
                    {shiftError && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{shiftError}</div>}
                    {shiftOpen && cashierShift ? <>
                        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4"><p className="text-sm font-semibold text-emerald-900">Shift is open</p><p className="mt-1 text-xs text-emerald-800">Opened {new Date(cashierShift.opened_at).toLocaleString("en-KE")}</p><p className="mt-3 text-xs font-medium uppercase tracking-wide text-emerald-800">Expected cash</p><p className="text-2xl font-bold text-emerald-950">{formatMoney(expectedShiftCash)}</p></div>
                        <div className="grid grid-cols-2 gap-3"><ShiftKPI label={t.openingFloat} value={formatMoney(cashierShift.opening_float)} /><ShiftKPI label={t.cashSales} value={formatMoney(cashierShift.cash_sales)} /><ShiftKPI label={t.cashRefunds} value={formatMoney(cashierShift.cash_refunds)} /><ShiftKPI label={t.cashInOut} value={`${formatMoney(cashierShift.cash_in)} / ${formatMoney(cashierShift.cash_out)}`} /></div>
                        <div className="grid grid-cols-2 gap-2"><button type="button" onClick={() => openCashMovement("cash_in")} className="rounded-lg border px-3 py-2.5 text-sm font-semibold">Cash in</button><button type="button" onClick={() => openCashMovement("cash_out")} className="rounded-lg border px-3 py-2.5 text-sm font-semibold">Cash out</button><button type="button" onClick={() => openCashMovement("petty_cash")} className="rounded-lg border px-3 py-2.5 text-sm font-semibold">Petty cash</button><button type="button" onClick={() => void openShiftHistory()} disabled={isLoadingShiftHistory} className="rounded-lg border px-3 py-2.5 text-sm font-semibold disabled:opacity-50">{isLoadingShiftHistory ? "Loading…" : t.shiftHistory}</button><button type="button" onClick={() => { void prepareShiftClose(); setShowShiftPanel(false); }} className="col-span-2 rounded-lg bg-red-600 px-3 py-2.5 text-sm font-semibold text-white">{t.closeShift}</button></div>
                        <section><h3 className="font-semibold text-slate-900">Recent drawer activity</h3>{cashDrawerMovements.length ? <div className="mt-2 space-y-2">{cashDrawerMovements.slice(0, 8).map((movement) => <div key={movement.id} className="rounded-lg border border-slate-200 p-3 text-sm"><div className="flex justify-between gap-2"><span className="font-semibold capitalize">{movement.movement_type.replaceAll("_", " ")}</span><span className="font-semibold">{formatMoney(movement.amount)}</span></div><p className="mt-1 text-xs text-slate-600">{movement.reason}</p><p className="mt-1 text-xs text-slate-500">{movement.created_by_name} · {new Date(movement.created_at).toLocaleString("en-KE")}</p>{movement.approval_status !== "not_required" && <span className={`mt-2 inline-block rounded-full px-2 py-1 text-xs font-semibold ${movement.approval_status === "approved" ? "bg-emerald-100 text-emerald-800" : movement.approval_status === "rejected" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-800"}`}>{movement.approval_status.replaceAll("_", " ")}</span>}</div>)}</div> : <p className="mt-2 text-sm text-slate-500">No drawer movements recorded for this shift.</p>}</section>
                    </> : <div className="rounded-xl border border-amber-200 bg-amber-50 p-5"><h3 className="font-semibold text-amber-950">Register is closed</h3><p className="mt-1 text-sm text-amber-800">Open a shift and enter the cash float before serving the next customer.</p><button type="button" onClick={() => { setShiftError(""); setShowShiftPanel(false); setShowOpenShiftModal(true); }} className="mt-4 min-h-11 w-full rounded-lg bg-brand-700 px-4 py-3 font-semibold text-white">{t.openShift}</button></div>}
                </div>
            </Modal>
            {showCashMovementModal && (
                <Modal open={true} onClose={() => setShowCashMovementModal(false)} title={movementType.replaceAll("_", " ")} closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <form onSubmit={submitCashMovement} className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl">
                        <div className="flex items-start justify-between"><div><h2 className="text-xl font-semibold capitalize text-slate-900">{movementType.replaceAll("_", " ")}</h2><p className="mt-1 text-sm text-slate-500">Record this movement against the open cash drawer.</p></div><button type="button" onClick={() => setShowCashMovementModal(false)} className="text-2xl text-slate-500">×</button></div>
                        <label className="block text-sm font-medium text-slate-700">Amount<input required type="number" min="0.01" step="0.01" value={movementAmount} onChange={(event) => setMovementAmount(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3" /></label>
                        <label className="block text-sm font-medium text-slate-700">Reason<textarea required value={movementReason} onChange={(event) => setMovementReason(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 p-3" /></label>
                        <label className="block text-sm font-medium text-slate-700">Reference (optional)<input value={movementReference} onChange={(event) => setMovementReference(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3" /></label>
                        {shiftError && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{shiftError}</div>}
                        <div className="flex justify-end gap-3"><button type="button" onClick={() => setShowCashMovementModal(false)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">Cancel</button><button disabled={isSavingMovement || !movementReason.trim()} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{isSavingMovement ? "Saving..." : "Record Movement"}</button></div>
                    </form>
                </Modal>
            )}

            {showOpenShiftModal && (
                <Modal open={true} onClose={() => setShowOpenShiftModal(false)} title="Open Cashier Shift" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <form onSubmit={submitOpenShift} className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl">
                        <div className="flex items-start justify-between">
                            <div><h2 className="text-xl font-semibold text-slate-900">Open Cashier Shift</h2><p className="mt-1 text-sm text-slate-500">Record the cash drawer opening float.</p></div>
                            <button type="button" onClick={() => setShowOpenShiftModal(false)} className="text-2xl text-slate-500">×</button>
                        </div>
                        <label className="block text-sm font-medium text-slate-700">Opening Float<input required type="number" min="0" step="0.01" value={openingFloat} onChange={(event) => setOpeningFloat(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3" /></label>
                        {shiftError && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{shiftError}</div>}
                        <div className="flex justify-end gap-3"><button type="button" onClick={() => setShowOpenShiftModal(false)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">Cancel</button><button disabled={isOpeningShift} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{isOpeningShift ? "Opening..." : "Open Shift"}</button></div>
                    </form>
                </Modal>
            )}

            {showCloseShiftModal && cashierShift && (
                <Modal open={true} onClose={() => setShowCloseShiftModal(false)} title="Close Cashier Shift" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <form onSubmit={submitCloseShift} className="w-full max-w-lg space-y-5 rounded-2xl bg-white p-6 shadow-xl">
                        <div className="flex items-start justify-between"><div><h2 className="text-xl font-semibold text-slate-900">Close cashier shift</h2><p className="mt-1 text-sm text-slate-500">Count the physical cash in the drawer, then submit your count. The cash summary appears after closing.</p></div><button type="button" onClick={() => setShowCloseShiftModal(false)} className="text-2xl text-slate-500">×</button></div>
                        {offlineQueue.some((sale) => sale.shiftId === cashierShift.id && isOfflineSaleBlockingShiftClose(sale)) && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">This shift still has unresolved offline cash sales and cannot be closed.</div>}
                        <label className="block text-sm font-medium text-slate-700">Counted cash<input type="number" min="0" step="0.01" inputMode="decimal" value={countedCash} onChange={(event) => setCountedCash(event.target.value)} required autoFocus className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3 text-lg" /></label>
                        <label className="block text-sm font-medium text-slate-700">Closing note <span className="font-normal text-slate-500">(optional)</span><textarea value={closingNote} onChange={(event) => setClosingNote(event.target.value)} rows={2} placeholder="Add a note if needed" className="mt-1 w-full rounded-lg border border-slate-300 px-4 py-3" /></label>
                        {shiftError && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{shiftError}</div>}
                        <div className="flex justify-end gap-3"><button type="button" onClick={() => setShowCloseShiftModal(false)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm">Cancel</button><button type="submit" disabled={isClosingShift} className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{isClosingShift ? "Closing..." : "Close Shift"}</button></div>
                    </form>
                </Modal>
            )}

            {closingSummary && <Modal open={true} onClose={() => setClosingSummary(null)} title="Shift closed" description={`Shift #${closingSummary.id} · ${closingSummary.cashier_name}`}><div className="w-full max-w-md space-y-4"><div className="grid grid-cols-2 gap-3"><ShiftKPI label="Counted cash" value={formatMoney(closingSummary.counted_cash ?? 0)} /><ShiftKPI label="Expected cash" value={formatMoney(closingSummary.expected_cash)} /><ShiftKPI label="Cash difference" value={formatMoney(closingSummary.variance)} highlight /><ShiftKPI label="Cash sales" value={formatMoney(closingSummary.cash_sales)} /></div><p className="text-sm text-slate-600">{closingSummary.closing_note || "The shift count was submitted and recorded."}</p><button type="button" onClick={() => setClosingSummary(null)} className="w-full rounded-lg bg-brand-700 px-4 py-3 font-semibold text-white">Done</button></div></Modal>}

            {showShiftHistory && (
                <Modal open={true} onClose={() => setShowShiftHistory(false)} title="Cashier Shift History" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="max-h-[85vh] w-full max-w-5xl overflow-hidden rounded-2xl bg-white shadow-xl">
                        <div className="flex items-center justify-between border-b p-5"><div><h2 className="text-xl font-semibold text-slate-900">Cashier Shift History</h2><p className="text-sm text-slate-500">Your recent register sessions.</p></div><button type="button" onClick={() => setShowShiftHistory(false)} className="text-2xl text-slate-500">×</button></div>
                        <div className="max-h-[70vh] overflow-auto"><table className="min-w-full text-sm"><thead className="sticky top-0 bg-slate-50"><tr className="border-b text-left">{["Date", "Branch", "Float", "Cash Sales", "Expected", "Counted", "Variance", "Status"].map((heading) => <th key={heading} className="px-4 py-3">{heading}</th>)}</tr></thead><tbody>
                            {shiftHistory.map((shift) => <tr key={shift.id} className="border-b"><td className="px-4 py-3">{shift.shift_date}</td><td className="px-4 py-3">{shift.branch_name}</td><td className="px-4 py-3">{formatMoney(shift.opening_float)}</td><td className="px-4 py-3">{formatMoney(shift.cash_sales)}</td><td className="px-4 py-3">{formatMoney(shift.expected_cash)}</td><td className="px-4 py-3">{shift.counted_cash === null ? "—" : formatMoney(shift.counted_cash)}</td><td className={`px-4 py-3 font-semibold ${Number(shift.variance) < 0 ? "text-red-600" : Number(shift.variance) > 0 ? "text-amber-600" : "text-emerald-600"}`}>{shift.status === "open" ? "—" : formatMoney(shift.variance)}</td><td className="px-4 py-3"><span className={`rounded-full px-2 py-1 text-xs font-medium ${shift.status === "open" ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-700"}`}>{shift.status}</span></td></tr>)}
                            {!shiftHistory.length && <tr><td colSpan={8} className="px-4 py-10 text-center text-slate-500">No cashier shifts found.</td></tr>}
                        </tbody></table></div>
                    </div>
                </Modal>
            )}

            {showHoldSale && (
                <Modal open={true} onClose={() => setShowHoldSale(false)} title="Hold Sale" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-md rounded-2xl bg-white shadow-xl">
                        <div className="flex justify-between border-b p-5"><div><h2 className="text-lg font-semibold">Hold Sale</h2><p className="text-sm text-slate-500">Park this cart and serve another customer.</p></div><button type="button" disabled={isHoldingSale} onClick={() => setShowHoldSale(false)}>×</button></div>
                        <div className="space-y-4 p-6">
                            <div><label className="mb-2 block text-sm font-medium">Label</label><input value={holdLabel} onChange={(e) => setHoldLabel(e.target.value)} placeholder={labels.holdPlaceholder} className="w-full rounded-lg border px-4 py-3" /></div>
                            <div><label className="mb-2 block text-sm font-medium">Note</label><textarea value={holdNote} onChange={(e) => setHoldNote(e.target.value)} rows={3} className="w-full rounded-lg border px-4 py-3" /></div>
                            <div className="rounded-lg bg-slate-50 p-4 text-sm"><div className="mb-3 flex justify-between"><span>Customer</span><strong>{selectedCustomer ? selectedCustomer.name : "Walk-in"}</strong></div><div className="flex justify-between"><span>Items</span><strong>{cartItemCount}</strong></div><div className="mt-2 flex justify-between"><span>Total</span><strong>{formatMoney(total)}</strong></div></div>
                            {holdError && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{holdError}</div>}
                            <button type="button" disabled={isHoldingSale || !cart.length} onClick={() => void holdCurrentSale()} className="w-full rounded-lg bg-blue-600 px-4 py-3 font-semibold text-white disabled:opacity-50">{isHoldingSale ? "Holding..." : "Hold Sale"}</button>
                        </div>
                    </div>
                </Modal>
            )}

            {showHeldSales && (
                <Modal open={true} onClose={() => setShowHeldSales(false)} title="Held Sales" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-3xl rounded-2xl bg-white shadow-xl">
                        <div className="flex justify-between border-b p-5"><div><h2 className="text-lg font-semibold">Held Sales</h2><p className="text-sm text-slate-500">Resume a parked customer sale.</p></div><button type="button" onClick={() => setShowHeldSales(false)}>×</button></div>
                        <div className="max-h-[70vh] overflow-y-auto p-5">
                            {holdError && <div className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{holdError}</div>}
                            {isLoadingHeldSales ? <p className="py-12 text-center">Loading held sales...</p> : !heldSales.length ? <p className="py-12 text-center">No held sales</p> : <div className="space-y-3">{heldSales.map((sale) => <div key={sale.id} className="rounded-xl border p-4"><div className="flex justify-between gap-4"><div><h3 className="font-semibold">{sale.hold_label || "Held Sale"}</h3><p className="text-xs text-slate-500">{sale.sale_number}</p><p className="mt-1 text-xs font-medium text-blue-700">{sale.customer_name ? `Customer: ${sale.customer_name}` : "Walk-in Customer"}</p>{sale.hold_note && <p className="mt-2 text-sm">{sale.hold_note}</p>}<p className="mt-2 text-xs text-slate-500">Held {formatHeldAge(sale.updated_at)} ago</p><p className="mt-1 font-semibold text-slate-900">{formatMoney(sale.total)}</p><p className="text-xs text-slate-500">{sale.items.length} item{sale.items.length === 1 ? "" : "s"}</p></div><div className="flex gap-2"><button type="button" onClick={() => void cancelHeldSale(sale)} className="rounded-lg border border-red-200 px-3 py-2 text-red-600">Cancel</button><button type="button" onClick={() => void resumeHeldSale(sale)} className="rounded-lg bg-brand-600 px-4 py-2 text-white">Resume</button></div></div></div>)}</div>}
                        </div>
                    </div>
                </Modal>
            )}

            {showRecoveryModal && (
                <Modal open={true} onClose={() => setShowRecoveryModal(false)} title="Recover Paid Draft" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="max-h-[90vh] w-full max-w-3xl overflow-hidden rounded-2xl bg-white shadow-xl">
                        <div className="flex items-center justify-between border-b p-5">
                            <div><h2 className="text-xl font-semibold text-slate-900">Recover Paid Draft</h2><p className="text-sm text-slate-500">Finish an original sale that already has a verified payment.</p></div>
                            <button type="button" onClick={() => { setShowRecoveryModal(false); setSelectedRecoverySale(null); }} className="text-2xl text-slate-500">×</button>
                        </div>
                        <div className="max-h-[75vh] overflow-y-auto p-5">
                            {recoveryError && <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{recoveryError}</div>}
                            {!selectedRecoverySale ? (
                                <div className="space-y-3">
                                    {isLoadingRecoverableSales ? <div className="py-10 text-center">Loading recoverable sales...</div> : recoverableSales.length === 0 ? <div className="py-10 text-center text-slate-500">No paid draft sales require recovery.</div> : recoverableSales.map((sale) => (
                                        <button key={sale.id} type="button" onClick={() => { setRecoveryError(""); setSelectedRecoverySale(sale); }} className="w-full rounded-xl border border-slate-200 p-4 text-left hover:bg-slate-50">
                                            <div className="flex items-center justify-between gap-4"><div><div className="font-semibold">{sale.sale_number}</div><div className="mt-1 text-xs text-slate-500">Cashier: {sale.cashier_name}</div><div className="mt-1 text-xs text-slate-500">{new Date(sale.created_at).toLocaleString("en-KE")}</div></div><div className="text-right"><div className="text-xs text-slate-500">Outstanding</div><div className="font-bold text-amber-700">{formatMoney(sale.outstanding_amount)}</div></div></div>
                                            <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4"><div>Total: {formatMoney(sale.total)}</div><div>Paid: {formatMoney(sale.received_amount)}</div><div>Method: {sale.payments.map((payment) => payment.payment_method.toUpperCase()).join(" + ") || "None"}</div><div>Customer: {sale.customer_name || "Walk-in"}</div></div>
                                        </button>
                                    ))}
                                </div>
                            ) : (
                                <div className="space-y-5">
                                    <button type="button" onClick={() => { setSelectedRecoverySale(null); setRecoveryError(""); }} className="text-sm font-medium text-slate-600">← Back to recoverable sales</button>
                                    <div className="grid grid-cols-3 gap-3">
                                        <ShiftKPI label="Sale Total" value={formatMoney(selectedRecoverySale.total)} />
                                        <ShiftKPI label="Already Paid" value={formatMoney(selectedRecoverySale.received_amount)} highlight />
                                        <ShiftKPI label="Remaining" value={formatMoney(selectedRecoverySale.outstanding_amount)} />
                                    </div>
                                    <div className="rounded-xl border bg-slate-50 p-4"><div className="font-semibold">Existing Payments</div><div className="mt-3 space-y-2">{selectedRecoverySale.payments.map((payment) => <div key={payment.id} className="flex justify-between text-sm"><div>{payment.payment_method.toUpperCase()}{payment.reference ? ` · ${payment.reference}` : ""}</div><div className="font-semibold">{formatMoney(payment.amount)}</div></div>)}</div></div>
                                    <div className="rounded-xl border p-4"><div className="font-semibold">Locked Sale Items</div><div className="mt-2">{selectedRecoverySale.items.map((item) => <div key={item.id} className="flex justify-between border-b py-2 text-sm last:border-0"><div>{item.product_name} × {item.quantity}</div><div>{formatMoney(item.line_total)}</div></div>)}</div></div>
                                    {Number(selectedRecoverySale.outstanding_amount) === 0 ? (
                                        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">Payment is already complete. Finalize this sale to deduct stock and post accounting.</div>
                                    ) : (
                                        <div className="space-y-4">
                                            <div className="grid grid-cols-3 gap-2">{(["cash", "bank", "credit"] as const).filter((method) => paymentMethodEnabled(method)).map((method) => <button key={method} type="button" disabled={method === "credit" && !selectedRecoverySale.customer} onClick={() => setRecoveryPaymentMethod(method)} className={`rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-40 ${recoveryPaymentMethod === method ? "border-slate-900 bg-brand-600 text-white" : "border-slate-200"}`}>{method.toUpperCase()}</button>)}</div>
                                            {recoveryPaymentMethod === "cash" && <label className="block text-sm font-medium">Cash Received<input type="number" min="0" step="0.01" value={recoveryCashReceived} onChange={(event) => setRecoveryCashReceived(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label>}
                                            {recoveryPaymentMethod === "bank" && <label className="block text-sm font-medium">Bank Reference<input value={recoveryBankReference} onChange={(event) => setRecoveryBankReference(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label>}
                                            {recoveryPaymentMethod === "credit" && !selectedRecoverySale.customer && <div className="text-sm text-red-700">A customer is required for credit recovery.</div>}
                                        </div>
                                    )}
                                    <button type="button" disabled={isCompletingRecovery || !shiftOpen} onClick={() => void completeRecoverySale()} className="w-full rounded-lg bg-emerald-600 px-4 py-3 font-semibold text-white disabled:opacity-50">{isCompletingRecovery ? "Finalizing..." : Number(selectedRecoverySale.outstanding_amount) === 0 ? "Complete Recovered Sale" : `Complete Recovery — Collect Remaining ${formatMoney(selectedRecoverySale.outstanding_amount)}`}</button>
                                </div>
                            )}
                        </div>
                    </div>
                </Modal>
            )}

            {showCustomerSelector && (
                <Modal open={true} onClose={() => setShowCustomerSelector(false)} title="Select Customer" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-xl">
                        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
                            <div>
                                <h2 className="text-lg font-semibold text-slate-900">Select Customer</h2>
                                <p className="mt-1 text-sm text-slate-500">Search by customer name or phone.</p>
                            </div>
                            <button type="button" onClick={() => setShowCustomerSelector(false)} className="text-2xl text-slate-500 hover:text-slate-700">×</button>
                        </div>
                        <div className="border-b border-slate-200 p-5">
                            <div className="flex flex-col gap-3 sm:flex-row">
                                <input type="search" autoFocus value={customerSearch} onChange={(event) => setCustomerSearch(event.target.value)} placeholder="Search name or phone..." className="min-w-0 flex-1 rounded-lg border border-slate-300 px-4 py-3 outline-none focus:border-slate-500" />
                                <button type="button" onClick={() => { setCustomerError(""); setShowQuickCustomer(true); }} className="rounded-lg bg-brand-600 px-4 py-3 text-sm font-medium text-white hover:bg-brand-700">+ New Customer</button>
                            </div>
                        </div>
                        <div className="max-h-[60vh] overflow-y-auto p-5">
                            {customerError && <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{customerError}</div>}
                            <button type="button" onClick={() => { setSelectedCustomer(null); setShowCustomerSelector(false); }} className="mb-3 w-full rounded-xl border border-slate-200 p-4 text-left hover:border-slate-400 hover:bg-slate-50">
                                <p className="font-semibold text-slate-900">Walk-in Customer</p>
                                <p className="mt-1 text-xs text-slate-500">Continue without attaching a customer.</p>
                            </button>
                            {isLoadingCustomers ? (
                                <p className="py-10 text-center text-sm text-slate-500">Loading customers...</p>
                            ) : customers.length === 0 ? (
                                <div className="py-10 text-center"><p className="font-medium text-slate-700">No customers found</p><p className="mt-1 text-sm text-slate-500">Try another search or create a new customer.</p></div>
                            ) : (
                                <div className="space-y-2">
                                    {customers.map((customer) => (
                                        <button key={customer.id} type="button" onClick={() => { setSelectedCustomer(customer); setShowCustomerSelector(false); }} className={`w-full rounded-xl border p-4 text-left transition hover:border-emerald-300 hover:bg-emerald-50 ${selectedCustomer?.id === customer.id ? "border-emerald-400 bg-emerald-50" : "border-slate-200"}`}>
                                            <div className="flex items-start justify-between gap-4">
                                                <div className="min-w-0"><p className="font-semibold text-slate-900">{customer.name}</p><p className="mt-1 text-sm text-slate-500">{customer.phone || "No phone"}</p>{customer.town && <p className="mt-1 text-xs text-slate-500">{customer.town}</p>}</div>
                                                <div className="text-right"><p className="text-xs text-slate-500">Purchases</p><p className="font-semibold text-slate-700">{customer.sales_count}</p></div>
                                            </div>
                                        </button>
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                </Modal>
            )}

            {showQuickCustomer && (
                <Modal open={true} onClose={() => setShowQuickCustomer(false)} title="New Customer" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-md rounded-2xl bg-white shadow-xl">
                        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
                            <div><h2 className="text-lg font-semibold text-slate-900">New Customer</h2><p className="mt-1 text-sm text-slate-500">Add a customer without leaving POS.</p></div>
                            <button type="button" disabled={isCreatingCustomer} onClick={() => setShowQuickCustomer(false)} className="text-2xl text-slate-500">×</button>
                        </div>
                        <div className="space-y-4 p-6">
                            <div><label className="mb-2 block text-sm font-medium text-slate-700">Customer Name *</label><input type="text" autoFocus value={quickCustomerName} onChange={(event) => setQuickCustomerName(event.target.value)} placeholder="e.g. John Kamau" className="w-full rounded-lg border border-slate-300 px-4 py-3 outline-none focus:border-slate-500" /></div>
                            <div><label className="mb-2 block text-sm font-medium text-slate-700">Phone</label><input type="tel" value={quickCustomerPhone} onChange={(event) => setQuickCustomerPhone(event.target.value)} placeholder="e.g. 0712345678" className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div>
                            <div><label className="mb-2 block text-sm font-medium text-slate-700">Email</label><input type="email" value={quickCustomerEmail} onChange={(event) => setQuickCustomerEmail(event.target.value)} placeholder="Optional" className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div>
                            <div><label className="mb-2 block text-sm font-medium text-slate-700">Town</label><input type="text" value={quickCustomerTown} onChange={(event) => setQuickCustomerTown(event.target.value)} placeholder="Optional" className="w-full rounded-lg border border-slate-300 px-4 py-3" /></div>
                            {customerError && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{customerError}</div>}
                            <button type="button" disabled={isCreatingCustomer || !quickCustomerName.trim()} onClick={() => void createQuickCustomer()} className="w-full rounded-lg bg-emerald-600 px-4 py-3 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50">{isCreatingCustomer ? "Creating..." : "Create & Select Customer"}</button>
                        </div>
                    </div>
                </Modal>
            )}

            {selectedProduct && (
                <Modal open={true} onClose={() => setSelectedProduct(null)} title="Select Variant" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-xl">
                        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
                            <div>
                                <h2 className="text-lg font-semibold text-slate-900">Select Variant</h2>
                                <p className="mt-1 text-sm text-slate-500">{selectedProduct.name}</p>
                            </div>
                            <button
                                type="button"
                                onClick={() => {
                                    setSelectedProduct(null);
                                    setSelectedProductVariants([]);
                                }}
                                className="text-2xl text-slate-500 hover:text-slate-700"
                            >
                                ×
                            </button>
                        </div>

                        <div className="max-h-[65vh] overflow-y-auto p-5">
                            {selectedProductVariants.length === 0 ? (
                                <p className="py-10 text-center text-sm text-slate-500">
                                    No active variants available.
                                </p>
                            ) : (
                                <div className="grid gap-3 sm:grid-cols-2">
                                    {selectedProductVariants.map((variant) => {
                                        const stock = getVariantStock(variant.id);
                                        const inStock = Boolean(stock?.in_stock);

                                        return (
                                            <button
                                                key={variant.id}
                                                type="button"
                                                disabled={!inStock}
                                                onClick={() => addVariantFromGrid(variant)}
                                                className="rounded-xl border border-slate-200 p-4 text-left transition hover:border-emerald-300 hover:bg-emerald-50 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:opacity-50"
                                            >
                                                <div className="flex items-start justify-between gap-3">
                                                    <div>
                                                        <p className="font-semibold text-slate-900">
                                                            {variant.value_details
                                                                .map((value) => value.value)
                                                                .join(" / ")}
                                                        </p>
                                                        <p className="mt-1 text-xs text-slate-500">
                                                            SKU: {variant.sku}
                                                        </p>
                                                        <p
                                                            className={`mt-2 text-xs font-medium ${inStock
                                                                    ? stock?.low_stock
                                                                        ? "text-amber-600"
                                                                        : "text-emerald-600"
                                                                    : "text-red-600"
                                                                }`}
                                                        >
                                                            {inStock
                                                                ? stock?.low_stock
                                                                    ? `Low stock: ${stock.quantity}`
                                                                    : `Available: ${stock?.quantity}`
                                                                : "Out of stock"}
                                                        </p>
                                                    </div>
                                                    <span className="whitespace-nowrap font-bold text-slate-900">
                                                        {formatMoney(variant.effective_selling_price)}
                                                    </span>
                                                </div>
                                                <div className="mt-3 flex flex-wrap gap-1.5">
                                                    {variant.value_details.map((value) => (
                                                        <span
                                                            key={value.id}
                                                            className="rounded-md bg-white px-2 py-1 text-xs text-slate-600 shadow-sm"
                                                        >
                                                            <strong>{value.type}:</strong> {value.value}
                                                        </span>
                                                    ))}
                                                </div>
                                            </button>
                                        );
                                    })}
                                </div>
                            )}
                        </div>
                    </div>
                </Modal>
            )}

            {showCheckout && (
                <Modal open={true} onClose={() => setShowCheckout(false)} title="Complete Payment" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-lg rounded-2xl bg-white shadow-xl">
                        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-5">
                            <div>
                                <h2 className="text-lg font-semibold text-slate-900">
                                    Complete Payment
                                </h2>
                                <p className="text-sm text-slate-500">
                                    Amount due: <strong>{formatMoney(amountDueAfterLoyalty)}</strong>
                                </p>
                                <p className="mt-1 text-xs text-slate-500">
                                    Customer: <strong className="text-slate-600">{selectedCustomer ? selectedCustomer.name : "Walk-in"}</strong>
                                </p>
                            </div>
                            <button
                                type="button"
                                disabled={isCheckingOut}
                                onClick={() => setShowCheckout(false)}
                                className="text-2xl text-slate-500 hover:text-slate-700"
                            >
                                ×
                            </button>
                        </div>

                        <div className="space-y-5 p-6">
                            {selectedCustomer && loyaltySettings?.enabled && customerLoyalty?.is_active && (
                                <div className="rounded-xl border border-violet-200 bg-violet-50 p-4">
                                    <div className="flex items-center justify-between"><div><p className="font-semibold text-violet-950">Redeem loyalty points</p><p className="text-xs text-violet-700">Available: {customerLoyalty.points_balance.toLocaleString()} points · 1 point = {formatMoney(loyaltyPointValue)}</p></div><button type="button" disabled={loyaltyMaximumPoints < loyaltySettings.minimum_redemption_points} onClick={() => setLoyaltyPointsToRedeem(loyaltyMaximumPoints)} className="rounded-lg border border-violet-300 bg-white px-3 py-2 text-xs font-semibold disabled:opacity-40">Use maximum</button></div>
                                    <input type="number" min="0" max={loyaltyMaximumPoints} step="1" disabled={isCheckingOut} value={loyaltyPointsToRedeem || ""} onChange={(event) => setLoyaltyPointsToRedeem(Math.max(0, Math.min(loyaltyMaximumPoints, Math.floor(Number(event.target.value)||0))))} placeholder={`Minimum ${loyaltySettings.minimum_redemption_points} points`} className="mt-3 w-full rounded-lg border border-violet-300 bg-white px-4 py-3" />
                                    {!posOnline && <p className="mt-2 text-xs text-amber-700">Offline redemption uses the last known balance and will be revalidated during sync.</p>}
                                    {loyaltyPointsToRedeem > 0 && loyaltyPointsToRedeem < loyaltySettings.minimum_redemption_points && <p className="mt-2 text-xs text-red-700">Minimum redemption is {loyaltySettings.minimum_redemption_points} points.</p>}
                                    <div className="mt-3 space-y-1 border-t border-violet-200 pt-3 text-sm"><div className="flex justify-between"><span>Sale total</span><span>{formatMoney(total)}</span></div><div className="flex justify-between font-medium text-violet-800"><span>Loyalty ({loyaltyPointsToRedeem} points)</span><span>-{formatMoney(loyaltyRedemptionValue)}</span></div><div className="flex justify-between text-base font-bold"><span>Amount to pay</span><span>{formatMoney(amountDueAfterLoyalty)}</span></div></div>
                                </div>
                            )}
                            {!paymentMethodsLoading && availablePaymentMethods.length === 0 && (
                                <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                                    No payment methods are enabled for this branch. Ask a manager to configure POS payment methods.
                                </div>
                            )}

                            <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                                {availablePaymentMethods.map((method) => {
                                    const disabled = method.method_type === "credit"
                                        && (!selectedCustomer || !selectedCustomer.allow_credit);
                                    return (
                                    <button
                                        key={method.id}
                                        type="button"
                                        disabled={disabled || isCheckingOut || (!posOnline && method.method_type !== "cash")}
                                        onClick={() => {
                                            if (isCheckingOut || checkoutLockRef.current) return;
                                            setPaymentMethod(method.method_type);
                                        }}
                                        className={`rounded-lg border px-3 py-3 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-40 ${paymentMethod === method.method_type
                                                ? "border-slate-900 bg-brand-600 text-white"
                                                : "border-slate-200 text-slate-700"
                                            }`}
                                    >
                                        <strong>{method.method_type === "cash" ? "1" : method.method_type === "mpesa" ? "2" : method.method_type === "bank" ? "3" : "4"}</strong> {method.name}
                                    </button>
                                    );
                                })}
                                {availablePaymentMethods.some((method) => method.method_type === "credit") && (!selectedCustomer || !selectedCustomer.allow_credit) && <p className="col-span-full text-xs text-slate-500">Select a credit-enabled customer to use credit.</p>}
                                {!posOnline && <p className="col-span-full text-xs text-amber-700">Offline mode accepts cash payments only.</p>}
                                {splitAvailable && (
                                    <button
                                        type="button"
                                        disabled={isCheckingOut || !posOnline}
                                        onClick={() => {
                                            if (isCheckingOut || checkoutLockRef.current) return;
                                            setPaymentMethod("split");
                                        }}
                                        className={`rounded-lg border px-3 py-3 text-sm font-medium ${paymentMethod === "split"
                                            ? "border-slate-900 bg-brand-600 text-white"
                                            : "border-slate-200 text-slate-700"
                                        }`}
                                    >
                                        Split
                                    </button>
                                )}
                            </div>

                            <fieldset disabled={isCheckingOut} className="space-y-4 disabled:opacity-60">
                            {paymentMethod === "cash" && (
                                <div>
                                    <label className="mb-2 block text-sm font-medium text-slate-700">
                                        {t.cashReceived}
                                    </label>
                                    <input
                                        ref={cashAmountRef}
                                        type="number"
                                        disabled={isCheckingOut}
                                        min="0"
                                        step="0.01"
                                        autoFocus
                                        value={cashReceived}
                                        onChange={(event) => setCashReceived(event.target.value)}
                                        onKeyDown={(event) => {
                                            if (event.key !== "Enter") return;
                                            event.preventDefault();
                                            if (isCheckingOut || checkoutLockRef.current) return;
                                            const received = Number(cashReceived);
                                            if (!Number.isFinite(received) || received < amountDueAfterLoyalty) { setCheckoutError("Cash received is less than the amount due."); return; }
                                            checkoutConfirmRef.current?.click();
                                        }}
                                        className="w-full rounded-lg border border-slate-300 px-4 py-3 outline-none focus:border-slate-500"
                                    />
                                    <div className="mt-3 flex flex-wrap gap-2"><button type="button" disabled={isCheckingOut} onClick={() => { setCashReceived(amountDueAfterLoyalty.toFixed(2)); focusCashAmount(); }} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">{t.exactCash}</button>{[50, 100, 200, 500, 1000].map((amount) => <button key={amount} type="button" disabled={isCheckingOut} onClick={() => { setCashReceived(String(amount)); focusCashAmount(); }} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40">{formatMoney(amount)}</button>)}</div>
                                    <div className="mt-4 rounded-xl border-2 border-brand-200 bg-brand-50 p-4"><div className="text-xs font-semibold uppercase tracking-wide text-slate-600">{t.changeDue}</div><div className="mt-1 text-4xl font-extrabold text-slate-900 sm:text-5xl">{formatMoney(cashChange)}</div></div>
                                    {cashReceived && cashInsufficient && <div className="mt-2 text-sm font-medium text-red-600">Cash received is below the amount due.</div>}
                                </div>
                            )}

                            {paymentMethod === "mpesa" && (
                                <div className="space-y-4">
                                    {!mpesaManualMode && <div>
                                        <label className="mb-2 block text-sm font-medium text-slate-700">
                                            Customer Safaricom number
                                        </label>
                                        <input
                                            type="tel"
                                            value={mpesaPhone}
                                            onChange={(event) => setMpesaPhone(event.target.value)}
                                            placeholder="0712345678"
                                            className="w-full rounded-lg border border-slate-300 px-4 py-3"
                                        />
                                    </div>}
                                    {mpesaManualMode ? <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4"><p className="font-semibold text-amber-900">Manual till payment</p><p className="text-sm text-amber-800">Ask the customer to pay {formatMoney(amountDueAfterLoyalty)} to {mpesaConfigurations.find((item) => item.is_active && item.is_default)?.account_type || mpesaConfigurations.find((item) => item.is_active)?.account_type || "M-PESA"} <strong>{mpesaConfigurations.find((item) => item.is_active && item.is_default)?.shortcode || mpesaConfigurations.find((item) => item.is_active)?.shortcode || "(Till code not configured)"}</strong>. Confirm the payment in your M-PESA message before entering its transaction code.</p><label className="block text-sm font-medium">M-PESA transaction code<input required value={mpesaReference} onChange={(event) => setMpesaReference(event.target.value.toUpperCase())} className="mt-1 w-full rounded-lg border bg-white px-3 py-2.5" placeholder="e.g. QJ12ABCDEF" /></label></div> : <p className="text-sm text-slate-600">An STK prompt will be sent for {formatMoney(amountDueAfterLoyalty)}. Loyalty points and stock are reserved until Safaricom responds.</p>}
                                    {mpesaStatus && <p role="status" className={`rounded-lg px-3 py-2 text-sm ${mpesaPaymentState === "success" ? "bg-emerald-50 text-emerald-800" : mpesaPaymentState === "failed" || mpesaPaymentState === "timed_out" ? "bg-red-50 text-red-700" : "bg-blue-50 text-blue-700"}`}>{mpesaPaymentState === "waiting" ? "Waiting for customer" : mpesaPaymentState === "success" ? "Success" : mpesaPaymentState === "failed" ? "Failed" : mpesaPaymentState === "timed_out" ? "Timed out" : ""}: {mpesaStatus}</p>}
                                    <div className="flex flex-wrap gap-2"><button type="button" onClick={() => { setMpesaManualMode((value) => !value); setMpesaReference(""); setMpesaStatus(""); setMpesaPaymentState("idle"); }} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">{mpesaManualMode ? "Use STK prompt" : "Manual till fallback"}</button>{!mpesaManualMode && mpesaPaymentState === "failed" && <button type="button" onClick={() => { setMpesaPaymentState("idle"); setMpesaStatus(""); setCheckoutError(""); setMpesaCheckoutRequestId(""); setMpesaPendingSaleId(null); window.setTimeout(() => checkoutConfirmRef.current?.click(), 0); }} className="rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white">Retry STK</button>}{!mpesaManualMode && mpesaPaymentState === "timed_out" && <button type="button" disabled={mpesaStatusChecking} onClick={() => void checkMpesaAfterTimeout()} className="rounded-lg bg-amber-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">{mpesaStatusChecking ? "Checking…" : "Check payment status"}</button>}</div>
                                </div>
                            )}

                            {paymentMethod === "credit" && (
                                <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
                                    <p className="font-semibold text-amber-900">Credit Sale</p>
                                    <p className="mt-1 text-sm text-amber-700">Customer: {selectedCustomer?.name}</p>
                                    <p className="mt-1 text-sm text-amber-700">Amount to credit: {formatMoney(amountDueAfterLoyalty)}</p>
                                    <p className="mt-1 text-xs text-amber-600">Credit limit: {formatMoney(selectedCustomer?.credit_limit || "0")}</p>
                                    {selectedCustomer && (
                                        <div className="grid grid-cols-2 gap-3">
                                            <div className="rounded-xl bg-slate-50 p-3">
                                                <p className="text-xs text-slate-500">Current Debt</p>
                                                <p className="font-semibold text-slate-900">
                                                    {formatMoney(selectedCustomer.outstanding_balance)}
                                                </p>
                                            </div>
                                            <div className="rounded-xl bg-slate-50 p-3">
                                                <p className="text-xs text-slate-500">Available Credit</p>
                                                <p className="font-semibold text-slate-900">
                                                    {Number(selectedCustomer.credit_limit) > 0
                                                        ? formatMoney(selectedCustomer.available_credit)
                                                        : "No Limit"}
                                                </p>
                                            </div>
                                        </div>
                                    )}
                                    {selectedCustomer && ["owner", "manager"].includes(currentUser?.role || "") && (
                                        <div className="space-y-2 border-t border-amber-200 pt-3">
                                            <label className="block text-xs font-semibold text-amber-900">
                                                Manager override reason
                                            </label>
                                            <textarea
                                                value={overrideReason}
                                                onChange={(event) => setOverrideReason(event.target.value)}
                                                disabled={Boolean(creditOverrideId)}
                                                rows={2}
                                                placeholder="Why is this credit exception approved?"
                                                className="w-full rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm outline-none disabled:bg-slate-100"
                                            />
                                            <button
                                                type="button"
                                                disabled={isApprovingOverride || Boolean(creditOverrideId)}
                                                onClick={() => void approveCreditOverride()}
                                                className="rounded-lg bg-amber-700 px-3 py-2 text-sm font-semibold text-white hover:bg-amber-800 disabled:opacity-50"
                                            >
                                                {creditOverrideId
                                                    ? "Override Approved"
                                                    : isApprovingOverride
                                                        ? "Approving..."
                                                        : "Approve Credit Override"}
                                            </button>
                                        </div>
                                    )}
                                </div>
                            )}
                        {paymentMethod === "bank" && <div className="space-y-4"><div><label className="mb-2 block text-sm font-medium">Bank amount</label><input type="number" min="0" step="0.01" value={bankAmount} onChange={(e) => setBankAmount(e.target.value)} placeholder={amountDueAfterLoyalty.toFixed(2)} className="w-full rounded-lg border px-4 py-3" /></div><div><label className="mb-2 block text-sm font-medium">Transfer reference</label><input value={bankReference} onChange={(e) => setBankReference(e.target.value)} className="w-full rounded-lg border px-4 py-3" placeholder="Bank transaction reference" /></div><p className="text-xs text-amber-700">Confirm the reference against your bank before completing the sale. Automated verification is enabled when a bank provider is configured.</p></div>}

                            {paymentMethod === "card" && <div className="space-y-4"><label className="block text-sm font-medium">Terminal Reference<input value={cardReference} onChange={(event) => setCardReference(event.target.value)} placeholder="Card transaction reference" className="mt-1 w-full rounded-xl border px-4 py-3" /></label><label className="block text-sm font-medium">Last 4 Digits <span className="font-normal text-slate-500">(optional)</span><input inputMode="numeric" maxLength={4} value={cardLast4} onChange={(event) => setCardLast4(event.target.value.replace(/\D/g, "").slice(0, 4))} placeholder="1234" className="mt-1 w-full rounded-xl border px-4 py-3" /></label><p className="text-xs text-slate-500">Record only the external terminal reference and optional last four digits. Never enter a full card number, CVV, or PIN.</p></div>}

                            {paymentMethod === "cheque" && <div className="space-y-4"><label className="block text-sm font-medium">Cheque Number<input value={chequeNumber} onChange={(event) => setChequeNumber(event.target.value)} className="mt-1 w-full rounded-xl border px-4 py-3" /></label><label className="block text-sm font-medium">Bank<input value={chequeBank} onChange={(event) => setChequeBank(event.target.value)} placeholder="KCB, Equity, Co-op..." className="mt-1 w-full rounded-xl border px-4 py-3" /></label><label className="block text-sm font-medium">Cheque Date<input type="date" value={chequeDate} onChange={(event) => setChequeDate(event.target.value)} className="mt-1 w-full rounded-xl border px-4 py-3" /></label><p className="text-xs text-amber-700">Cheque funds remain receivable until the cheque-clearance workflow confirms settlement.</p></div>}

                            {paymentMethod === "split" && (
                                <div className="space-y-4">
                                    {paymentMethodEnabled("cash") && <div>
                                        <label className="mb-2 block text-sm font-medium text-slate-700">Cash</label>
                                        <input
                                            type="number"
                                            min="0"
                                            step="0.01"
                                            value={splitCash}
                                            onChange={(event) => {
                                                const value = event.target.value;
                                                setSplitCash(value);
                                                const cash = Number(value) || 0;
                                                        setSplitMpesa(Math.max(amountDueAfterLoyalty - cash, 0).toFixed(2));
                                            }}
                                            className="w-full rounded-lg border border-slate-300 px-4 py-3"
                                        />
                                    </div>}
                                    {paymentMethodEnabled("mpesa") && <div>
                                        <label className="mb-2 block text-sm font-medium text-slate-700">M-PESA</label>
                                        <input
                                            type="number"
                                            min="0"
                                            step="0.01"
                                            value={splitMpesa}
                                            onChange={(event) => setSplitMpesa(event.target.value)}
                                            className="w-full rounded-lg border border-slate-300 px-4 py-3"
                                        />
                                    </div>}
                                    {paymentMethodEnabled("credit") && <div>
                                        <label className="mb-2 block text-sm font-medium text-slate-700">Credit</label>
                                        <input type="number" min="0" step="0.01" disabled={!selectedCustomer?.allow_credit} value={splitCredit} onChange={(event) => setSplitCredit(event.target.value)} className="w-full rounded-lg border border-slate-300 px-4 py-3 disabled:bg-slate-100 disabled:opacity-60" />
                                        {!selectedCustomer?.allow_credit && <p className="mt-1 text-xs text-slate-500">Select a credit-enabled customer to use credit.</p>}
                                    </div>}
                                    {paymentMethodEnabled("bank") && <div><label className="mb-2 block text-sm font-medium">Bank portion</label><input type="number" min="0" step="0.01" value={splitBank} onChange={(e) => setSplitBank(e.target.value)} className="w-full rounded-lg border px-4 py-3" /></div>}
                                    {paymentMethodEnabled("bank") && Number(splitBank) > 0 && <div><label className="mb-2 block text-sm font-medium">Bank reference</label><input value={splitBankReference} onChange={(e) => setSplitBankReference(e.target.value)} className="w-full rounded-lg border px-4 py-3" /></div>}
                                    {paymentMethodEnabled("card") && <div className="space-y-2"><label className="block text-sm font-medium">Card<input type="number" min="0" step="0.01" value={splitCard} onChange={(event) => setSplitCard(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label>{Number(splitCard) > 0 && <><label className="block text-sm font-medium">Card terminal reference<input value={splitCardReference} onChange={(event) => setSplitCardReference(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label><label className="block text-sm font-medium">Card last 4 <span className="font-normal text-slate-500">(optional)</span><input inputMode="numeric" maxLength={4} value={splitCardLast4} onChange={(event) => setSplitCardLast4(event.target.value.replace(/\D/g, "").slice(0, 4))} className="mt-1 w-full rounded-lg border px-4 py-3" /></label></>}</div>}
                                    {paymentMethodEnabled("cheque") && <div className="space-y-2"><label className="block text-sm font-medium">Cheque<input type="number" min="0" step="0.01" value={splitCheque} onChange={(event) => setSplitCheque(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label>{Number(splitCheque) > 0 && <><label className="block text-sm font-medium">Cheque number<input value={splitChequeNumber} onChange={(event) => setSplitChequeNumber(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label><label className="block text-sm font-medium">Cheque bank<input value={splitChequeBank} onChange={(event) => setSplitChequeBank(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label><label className="block text-sm font-medium">Cheque date<input type="date" value={splitChequeDate} onChange={(event) => setSplitChequeDate(event.target.value)} className="mt-1 w-full rounded-lg border px-4 py-3" /></label></>}</div>}
                                    {paymentMethodEnabled("mpesa") && Number(splitMpesa || 0) > 0 && <div>
                                        <label className="mb-2 block text-sm font-medium text-slate-700">
                                            M-PESA Phone
                                        </label>
                                        <input
                                            type="tel"
                                            value={splitMpesaPhone}
                                            onChange={(event) => {
                                                setSplitMpesaPhone(event.target.value);
                                                setSplitMpesaStatus("");
                                            }}
                                            placeholder="0712345678"
                                            className="w-full rounded-lg border border-slate-300 px-4 py-3"
                                        />
                                        <p className="mt-1 text-xs text-slate-500">
                                            The M-PESA portion will be verified by STK before the sale completes.
                                        </p>
                                        {splitMpesaStatus && (
                                            <p className="mt-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                                                {splitMpesaStatus}
                                            </p>
                                        )}
                                    </div>}
                                </div>
                            )}

                            </fieldset>

                            <div className="rounded-xl border border-blue-200 bg-blue-50 p-4">
                                <label className="flex items-center gap-3 text-sm font-semibold text-blue-950"><input type="checkbox" checked={etimsRequested} onChange={(e)=>setEtimsRequested(e.target.checked)} />Customer requests a KRA eTIMS tax invoice</label>
                                {etimsRequested && <label className="mt-3 block text-sm text-blue-900">Buyer KRA PIN <span className="font-normal text-blue-600">(optional unless configured as required)</span><input value={buyerKraPin} onChange={(e)=>setBuyerKraPin(e.target.value.toUpperCase())} maxLength={20} placeholder="P000000000A" className="mt-1 w-full rounded-lg border border-blue-300 bg-white px-3 py-2 uppercase" /></label>}
                            </div>

                            {checkoutError && (
                                <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                                    {checkoutError}
                                </div>
                            )}
                            <button
                                ref={checkoutConfirmRef}
                                type="button"
                                disabled={isCheckingOut || paymentMethodsLoading || availablePaymentMethods.length === 0 || !shiftOpen || cart.length === 0}
                                onClick={processCheckout}
                                className="w-full rounded-lg bg-emerald-600 px-4 py-3.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                            >
                                {isCheckingOut ? "Processing Sale..." : shiftOpen ? `Pay ${formatMoney(total)}` : "Open Shift First"}
                            </button>
                            {isCheckingOut && <div className="text-center text-sm font-medium text-slate-500">Processing payment and completing sale. Do not close this page.</div>}
                        </div>
                    </div>
                </Modal>
            )}

            {showPaymentOverride && paymentOverrideContext && (
                <Modal open={true} onClose={() => setShowPaymentOverride(false)} title="Request Payment Authorization" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl">
                        <h2 className="text-lg font-semibold text-slate-900">Request Payment Authorization</h2>
                        <p className="mt-1 text-sm text-slate-500">A manager must approve this restricted tender before the sale can complete.</p>
                        <div className="mt-4 rounded-xl bg-slate-50 p-4 text-sm"><div className="flex justify-between"><span>Method</span><strong>{paymentOverrideContext.paymentMethod.toUpperCase()}</strong></div><div className="mt-2 flex justify-between"><span>Amount</span><strong>{formatMoney(Number(paymentOverrideContext.amount))}</strong></div>{paymentOverrideContext.reference && <div className="mt-2 flex justify-between gap-4"><span>Reference</span><strong className="truncate">{paymentOverrideContext.reference}</strong></div>}</div>
                        <label className="mt-4 block text-sm font-medium">Reason<textarea rows={3} maxLength={500} value={paymentOverrideReason} onChange={(event) => setPaymentOverrideReason(event.target.value)} placeholder="Explain why this payment should be accepted" className="mt-1 w-full rounded-lg border px-3 py-2" /></label>
                        <div className="mt-5 flex justify-end gap-2"><button type="button" disabled={requestingPaymentOverride} onClick={() => setShowPaymentOverride(false)} className="rounded-lg border px-4 py-2">Cancel</button><button type="button" disabled={requestingPaymentOverride || paymentOverrideReason.trim().length < 3} onClick={() => void submitPaymentOverrideRequest()} className="rounded-lg bg-amber-600 px-4 py-2 font-semibold text-white disabled:opacity-40">{requestingPaymentOverride ? "Requesting…" : "Send to Manager"}</button></div>
                    </div>
                </Modal>
            )}

            {showOfflineReviews && (
                <Modal open={true} onClose={() => setShowOfflineReviews(false)} title="Offline Sale Review Center" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="max-h-[92vh] w-full max-w-6xl overflow-hidden rounded-2xl bg-white shadow-2xl">
                        <div className="flex items-center justify-between border-b px-6 py-4">
                            <div><h2 className="text-xl font-bold text-slate-900">Offline Sale Review Center</h2><p className="mt-1 text-sm text-slate-500">Resolve cash sales that could not be synchronized automatically.</p></div>
                            <button type="button" onClick={() => { setShowOfflineReviews(false); setSelectedOfflineReview(null); setOfflineReviewError(""); }} className="rounded-lg border px-3 py-2 text-sm">Close</button>
                        </div>
                        <div className="border-b px-6 py-3"><div className="flex flex-wrap gap-2">{(["pending", "resolved", "rejected"] as const).map((reviewStatus) => <button key={reviewStatus} type="button" onClick={() => { setOfflineReviewStatusFilter(reviewStatus); setSelectedOfflineReview(null); setOfflineReviewNote(""); void loadOfflineReviews(reviewStatus); }} className={`rounded-lg border px-3 py-2 text-sm font-medium ${offlineReviewStatusFilter === reviewStatus ? "bg-brand-600 text-white" : "bg-white text-slate-700"}`}>{reviewStatus[0].toUpperCase() + reviewStatus.slice(1)}</button>)}</div></div>
                        <div className="grid h-[68vh] min-h-0 md:grid-cols-[340px_1fr]">
                            <div className="overflow-y-auto border-r bg-slate-50 p-4">
                                {offlineReviewLoading && <div className="py-8 text-center text-sm text-slate-500">Loading reviews...</div>}
                                {!offlineReviewLoading && !offlineReviews.length && <div className="py-8 text-center text-sm text-slate-500">No {offlineReviewStatusFilter} reviews.</div>}
                                <div className="space-y-3">{offlineReviews.map((review) => <button key={review.id} type="button" onClick={() => { setSelectedOfflineReview(review); setOfflineReviewNote(review.review_note || ""); setOfflineReviewError(""); }} className={`w-full rounded-xl border p-4 text-left ${selectedOfflineReview?.id === review.id ? "border-slate-900 bg-white" : "border-slate-200 bg-white"}`}><div className="flex items-start justify-between gap-3"><div><div className="font-semibold text-slate-900">{review.sale_number}</div><div className="mt-1 text-xs text-slate-500">{review.cashier_name} • {review.branch_name}</div></div><span className="rounded-full bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-800">{offlineConflictLabel(review.conflict_type)}</span></div><div className="mt-3 text-sm font-semibold">{formatMoney(Number(review.payload?.expected_total ?? 0))}</div><div className="mt-1 line-clamp-2 text-xs text-slate-500">{review.conflict_message}</div></button>)}</div>
                            </div>
                            <div className="overflow-y-auto p-6">
                                {!selectedOfflineReview && <div className="flex h-full min-h-64 items-center justify-center text-sm text-slate-500">Select an offline sale to review.</div>}
                                {selectedOfflineReview && <div className="space-y-6">
                                    <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-xl font-bold">{selectedOfflineReview.sale_number}</h3><p className="mt-1 text-sm text-slate-500">Cashier: {selectedOfflineReview.cashier_name} • Branch: {selectedOfflineReview.branch_name}</p></div><span className="rounded-lg bg-amber-100 px-3 py-2 text-sm font-semibold text-amber-800">{offlineConflictLabel(selectedOfflineReview.conflict_type)}</span></div>
                                    <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{selectedOfflineReview.conflict_message}</div>
                                    <div className="grid gap-3 sm:grid-cols-3"><ShiftKPI label="Offline Total" value={formatMoney(Number(selectedOfflineReview.payload?.expected_total ?? 0))} /><ShiftKPI label="Cash Received" value={formatMoney(Number(selectedOfflineReview.payload?.cash_received ?? 0))} /><ShiftKPI label="Items" value={String(selectedOfflineReview.payload?.items?.length ?? 0)} /></div>
                                    <div><h4 className="mb-3 font-semibold">Offline Sale Items</h4><div className="overflow-hidden rounded-xl border">{selectedOfflineReview.payload?.items?.map((item, index) => <div key={`${item.product_id}-${item.variant_id ?? "base"}-${index}`} className="grid grid-cols-3 gap-3 border-b px-4 py-3 text-sm last:border-b-0"><div><div className="text-xs text-slate-500">Product</div><div className="font-medium">#{item.product_id}{item.variant_id ? ` / Variant #${item.variant_id}` : ""}</div></div><div><div className="text-xs text-slate-500">Quantity</div><div className="font-medium">{item.quantity}</div></div><div><div className="text-xs text-slate-500">Offline Price</div><div className="font-medium">{formatMoney(Number(item.expected_unit_price))}</div></div></div>)}</div></div>
                                    <div><label className="mb-2 block text-sm font-medium text-slate-700">Manager Note</label><textarea rows={3} value={offlineReviewNote} disabled={selectedOfflineReview.status !== "pending"} onChange={(event) => setOfflineReviewNote(event.target.value)} placeholder="Explain the resolution..." className="w-full rounded-xl border px-3 py-3 text-sm disabled:bg-slate-50" /></div>
                                    {offlineReviewError && <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{offlineReviewError}</div>}
                                    {selectedOfflineReview.status === "pending" && <div className="flex flex-wrap gap-3 border-t pt-5"><button type="button" disabled={offlineReviewResolving} onClick={() => void handleOfflineReviewAction("retry")} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{offlineReviewResolving ? "Processing..." : "Retry Sync"}</button>{selectedOfflineReview.conflict_type === "price_changed" && <button type="button" disabled={offlineReviewResolving} onClick={async () => { if (await confirm({ title: "Honor offline price?", message: "This creates an audited manager price override at the original offline price.", confirmLabel: "Honor price", variant: "danger" })) await handleOfflineReviewAction("honor_offline_price"); }} className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">Honor Offline Price</button>}<button type="button" disabled={offlineReviewResolving} onClick={async () => { if (await confirm({ title: "Reject offline cash sale?", message: "The physical cash from this sale will need manual resolution.", confirmLabel: "Reject sale", variant: "danger" })) await handleOfflineReviewAction("reject"); }} className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-sm font-semibold text-red-700 disabled:opacity-50">Reject</button></div>}
                                    {selectedOfflineReview.status !== "pending" && <div className="rounded-xl border bg-slate-50 p-4"><div className="font-semibold">{selectedOfflineReview.status.toUpperCase()}</div>{selectedOfflineReview.reviewed_by_name && <div className="mt-2 text-sm text-slate-600">Reviewed by: {selectedOfflineReview.reviewed_by_name}</div>}{selectedOfflineReview.review_note && <div className="mt-2 text-sm text-slate-600">Note: {selectedOfflineReview.review_note}</div>}{selectedOfflineReview.server_sale && <div className="mt-2 text-sm font-medium text-emerald-700">Server Sale #{selectedOfflineReview.server_sale}</div>}</div>}
                                </div>}
                            </div>
                        </div>
                    </div>
                </Modal>
            )}

            {showReceipts && (
                <Modal open={true} onClose={() => setShowReceipts(false)} title="Recent Receipts" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
                        <div className="flex items-center justify-between"><h2 className="text-xl font-semibold">Recent Receipts</h2><button type="button" onClick={() => setShowReceipts(false)} className="text-slate-500">Close</button></div>
                        <div className="mt-4 flex gap-2"><input value={receiptSearch} onChange={(event) => setReceiptSearch(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void loadReceipts(); }} placeholder="Sale number, customer, phone or payment reference" className="min-w-0 flex-1 rounded-lg border px-3 py-2" /><button type="button" onClick={() => void loadReceipts()} className="rounded-lg bg-brand-600 px-4 py-2 text-white">Search</button></div>
                        {receiptError && <div className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">{receiptError}</div>}
                        <div className="mt-4 space-y-3">
                            {receiptLoading ? <p className="text-sm text-slate-500">Loading receipts…</p> : recentReceipts.map((sale) => (
                                <div key={sale.id} className="flex items-start justify-between gap-4 rounded-xl border p-4">
                                    <div><div className="font-semibold">{receiptSearch && sale.sale_number.toLowerCase().includes(receiptSearch.toLowerCase()) ? <mark>{sale.sale_number}</mark> : sale.sale_number}</div><div className="mt-1 text-xs text-slate-500">{new Date(sale.created_at).toLocaleString("en-KE")}</div><div className="mt-1 text-sm text-slate-600">{sale.customer_name || "Walk-in Customer"}</div><div className="mt-1 text-xs font-semibold text-amber-700">{sale.receipt_status}</div>{sale.returned_item_count > 0 && <div className="text-xs text-slate-500">Returned items: {sale.returned_item_count}</div>}{Number(sale.outstanding_balance) > 0 && <div className="text-xs text-red-600">Outstanding: {formatMoney(sale.outstanding_balance)}</div>}</div>
                                    <div className="text-right"><div className="font-bold">{formatMoney(sale.total)}</div>{sale.receipt_print_count > 0 && <div className="mt-1 text-xs text-amber-700">Printed {sale.receipt_print_count} time{sale.receipt_print_count === 1 ? "" : "s"}</div>}<button type="button" onClick={() => void handleReceiptPrint(sale)} className="mt-2 rounded-lg bg-brand-600 px-3 py-2 text-xs font-semibold text-white">{sale.receipt_print_count ? "Reprint" : "Print"}</button>{currentUser && ["owner", "manager"].includes(currentUser.role) && <button type="button" onClick={() => void posSalesApi.receiptPrintHistory(sale.id).then((logs) => { setReceiptHistory(logs); setReceiptHistorySale(sale); }).catch(() => setReceiptError("Unable to load print history."))} className="ml-2 mt-2 rounded-lg border px-3 py-2 text-xs">History</button>}</div>
                                </div>
                            ))}
                            {!receiptLoading && !recentReceipts.length && <p className="text-sm text-slate-500">No receipts found.</p>}
                        </div>
                    </div>
                </Modal>
            )}

            {receiptHistorySale && (
                <Modal open={true} onClose={() => setReceiptHistorySale(null)} title="Print History" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none"><div className="w-full max-w-md rounded-2xl bg-white p-6"><div className="flex justify-between"><div><h2 className="font-semibold">Print History</h2><p className="text-sm text-slate-500">{receiptHistorySale.sale_number} · {receiptHistory.length} prints</p></div><button type="button" onClick={() => setReceiptHistorySale(null)}>Close</button></div><div className="mt-4 space-y-2">{receiptHistory.map((log, index) => <div key={log.id} className="rounded-lg border p-3 text-sm"><div className="font-semibold capitalize">{log.print_type === "reprint" ? `Reprint #${receiptHistory.length - index}` : "Original"}</div><div>{log.printed_by_name}</div><div className="text-xs text-slate-500">{new Date(log.printed_at).toLocaleString("en-KE")}</div></div>)}</div></div></Modal>
            )}

            {completedSale && (
                <Modal open={true} onClose={() => setCompletedSale(null)} title="Sale Completed" closeOnOverlay={false} showCloseButton={false} className="!max-w-none !border-0 !bg-transparent !p-0 !shadow-none">
                    <div className="w-full max-w-md overflow-hidden rounded-2xl bg-white shadow-xl">
                        <div className="p-6 text-center">
                            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
                                <CircleCheck size={30} aria-hidden="true" />
                            </div>
                            <h2 className="mt-4 text-xl font-semibold text-slate-900">Sale Completed</h2>
                            <p className="mt-1 text-sm text-slate-500">{completedSale.sale_number}</p>
                            <p className="mt-5 text-3xl font-bold text-slate-900">
                                {formatMoney(completedSale.total)}
                            </p>

                            <div className="mt-6 rounded-xl bg-slate-50 p-4 text-left">
                                <div className="flex justify-between gap-4 text-sm">
                                    <span className="text-slate-500">Customer</span>
                                    <span className="text-right font-medium text-slate-900">
                                        {completedSale.customer_name || "Walk-in"}
                                        {completedSale.customer_phone && <span className="block text-xs font-normal text-slate-500">{completedSale.customer_phone}</span>}
                                    </span>
                                </div>
                                <div className="flex justify-between text-sm">
                                    <span className="text-slate-500">Items</span>
                                    <span className="font-medium text-slate-900">{completedSale.items.length}</span>
                                </div>
                                <div className="mt-2 flex justify-between text-sm">
                                    <span className="text-slate-500">Cashier</span>
                                    <span className="font-medium text-slate-900">{completedSale.cashier_name}</span>
                                </div>
                                <div className="mt-2 flex justify-between text-sm">
                                    <span className="text-slate-500">Payment</span>
                                    <span className="font-medium text-slate-900">
                                        {completedSale.payments
                                            .map((payment) =>
                                                payment.payment_method === "mpesa"
                                                    ? "M-PESA"
                                                    : payment.payment_method.charAt(0).toUpperCase() +
                                                    payment.payment_method.slice(1),
                                            )
                                            .concat(Number(completedSale.credit_amount) > 0 ? ["Credit"] : [])
                                            .join(" + ")}
                                    </span>
                                </div>
                            </div>

                                <div className="mt-4 rounded-xl bg-emerald-50 p-5 text-center">
                                    <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">Change due</p>
                                    <p className="mt-1 text-4xl font-bold text-emerald-900">
                                        {formatMoney(
                                            completedSale.payments.reduce(
                                                (sum, payment) => sum + Number(payment.change_amount),
                                                0,
                                            ),
                                        )}
                                    </p>
                                </div>
                        </div>

                        <div className="grid grid-cols-2 gap-3 border-t border-slate-200 p-5">
                            <button
                                type="button"
                                onClick={() => void handleReceiptPrint(completedSale)}
                                className="rounded-lg border border-slate-300 bg-white px-4 py-3 font-medium text-slate-700 hover:bg-slate-50"
                            >
                                Print Receipt
                            </button>
                            <button
                                ref={receiptCloseRef}
                                type="button"
                                onClick={() => {
                                    setCompletedSale(null);
                                    focusScanner();
                                }}
                                className="rounded-lg bg-brand-600 px-4 py-3 font-medium text-white hover:bg-brand-700"
                            >
                                New Sale
                            </button>
                        </div>
                    </div>
                </Modal>
            )}
            {coachStage !== null && !coachDismissed && <div className="fixed bottom-4 right-4 z-[70] w-[min(22rem,calc(100vw-2rem))] rounded-2xl border border-brand-200 bg-white p-5 shadow-2xl" role="status" aria-live="polite"><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-brand-700">{t.guideTitle} · {coachStage}/4</p><h2 className="mt-1 font-semibold text-slate-900">{coachStage === 1 ? "Open shift" : coachStage === 2 ? "Find a product" : coachStage === 3 ? "Take payment" : "Receipt"}</h2><p className="mt-1 text-sm text-slate-600">{coachStage === 1 ? t.guideOpen : coachStage === 2 ? t.guideFind : coachStage === 3 ? t.guidePay : t.guideReceipt}</p></div><button type="button" onClick={finishCoachmarks} aria-label={t.skipGuide} className="text-slate-500">×</button></div><div className="mt-4 flex gap-2">{coachStage === 1 && !shiftOpen && <button type="button" onClick={() => { setShiftError(""); setShowOpenShiftModal(true); }} className="rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white">{t.openShift}</button>}{coachStage === 2 && <button type="button" onClick={() => focusScanner()} className="rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white">Focus scanner</button>}{coachStage === 3 && <button type="button" disabled={!shiftOpen || !cart.length} onClick={() => { setCheckoutError(""); setPaymentMethod("cash"); void loadPaymentMethods(); setShowCheckout(true); }} className="rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-40">{t.pay}</button>}{coachStage === 4 && <button type="button" onClick={finishCoachmarks} className="rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white">Finish guide</button>}<button type="button" onClick={finishCoachmarks} className="rounded-lg border px-3 py-2 text-sm font-semibold text-slate-600">{t.skipGuide}</button></div></div>}
            <Modal open={helpOpen} onClose={() => setHelpOpen(false)} title={t.help}>
                <div className="w-full max-w-lg space-y-4">
                    <h2 className="text-lg font-semibold">Quick help</h2>
                    <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-700"><li>{t.helpScan}</li><li>{t.helpCash}</li><li>{t.helpMpesa}</li><li>{t.helpOffline}</li><li>Open your shift before selling and close it when you finish.</li></ol>
                    <label className="block text-sm font-medium">WhatsApp support number<input type="tel" value={supportWhatsApp} onChange={(event) => { setSupportWhatsApp(event.target.value); localStorage.setItem("dukaos-support-whatsapp", event.target.value); }} placeholder="2547XXXXXXXX" className="mt-1 w-full rounded-lg border px-3 py-2.5" /></label>
                    {supportWhatsApp.replace(/\D/g, "").length >= 10 && <a href={`https://wa.me/${supportWhatsApp.replace(/\D/g, "")}`} target="_blank" rel="noreferrer" className="inline-flex rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white">Chat with support on WhatsApp</a>}
                    <p className="text-xs text-slate-500">The support number is saved on this device. Set VITE_DUKAOS_SUPPORT_WHATSAPP to provide a default.</p>
                </div>
            </Modal>
        </AppLayout>
    );
}

function SummaryRow({ label, value }: { label: string; value: string }) {
    return (
        <div className="flex justify-between text-sm">
            <span className="text-slate-500">{label}</span>
            <span className="font-medium text-slate-900">{value}</span>
        </div>
    );
}

function ShiftKPI({ label, value, highlight = false }: { label: string; value: string; highlight?: boolean }) {
    return <div className={`rounded-lg border p-3 ${highlight ? "border-emerald-300 bg-emerald-100" : "border-emerald-200 bg-white"}`}><div className={`text-xs ${highlight ? "font-medium text-emerald-700" : "text-slate-500"}`}>{label}</div><div className={`mt-1 font-semibold ${highlight ? "text-lg font-bold text-emerald-900" : ""}`}>{value}</div></div>;
}
