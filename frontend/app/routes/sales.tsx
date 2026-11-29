import { useEffect, useState } from "react";

import AppLayout from "../components/layout/AppLayout";
import { useConfirm } from "../components/ui/ConfirmDialog";
import { useToast } from "../components/ui/Toast";
import { useAuth } from "../context/AuthContext";
import api, {
  posSalesApi,
  productApi,
  productVariantApi,
  salesApi,
  type Product,
  type ProductVariant,
  type CommissionSettlement,
  type Sale,
  type SalespersonPerformance,
  type SalesReturn,
  type ReturnsDashboard,
  type ReturnsAnalytics,
  type CashierClosingDashboard,
  type CashierClosing,
  type BranchDailyClosing,
  type BranchBusinessDay,
  type BusinessDayTimeline,
} from "../lib/api";

export default function Sales() {
  const { user } = useAuth();
  const confirm = useConfirm();
  const toast = useToast();
  const [sales, setSales] = useState<Sale[]>([]);
  const [salespersonPerformance, setSalespersonPerformance] = useState<
    SalespersonPerformance[]
  >([]);
  const [salesReturns, setSalesReturns] = useState<SalesReturn[]>([]);
  const [returnsDashboard, setReturnsDashboard] =
    useState<ReturnsDashboard | null>(null);
  const [returnsAnalytics, setReturnsAnalytics] =
    useState<ReturnsAnalytics | null>(null);
  const [rejectingReturn, setRejectingReturn] = useState<SalesReturn | null>(
    null,
  );
  const [returnRejectionReason, setReturnRejectionReason] = useState("");
  const [returnSale, setReturnSale] = useState<Sale | null>(null);
  const [returnReason, setReturnReason] = useState("");
  const [returnItems, setReturnItems] = useState<Record<number, string>>({});
  const [showReturns, setShowReturns] = useState(false);
  const [refundTarget, setRefundTarget] = useState<SalesReturn | null>(null);
  const [refundForm, setRefundForm] = useState({
    amount: "",
    payment_method: "cash" as "cash" | "mpesa",
    reference: "",
  });
  const [exchangeTarget, setExchangeTarget] = useState<SalesReturn | null>(
    null,
  );
  const [exchangeProducts, setExchangeProducts] = useState<Product[]>([]);
  const [exchangeVariants, setExchangeVariants] = useState<ProductVariant[]>(
    [],
  );
  const [exchangeForm, setExchangeForm] = useState({
    product_id: "",
    variant_id: "",
    quantity: "1.000",
    unit_price: "",
  });
  const [isReturnActionRunning, setIsReturnActionRunning] = useState(false);
  const [commissionSettlements, setCommissionSettlements] = useState<
    CommissionSettlement[]
  >([]);
  const [commissionDateFrom, setCommissionDateFrom] = useState("");
  const [commissionDateTo, setCommissionDateTo] = useState("");
  const [settlementTarget, setSettlementTarget] =
    useState<SalespersonPerformance | null>(null);
  const [settlementForm, setSettlementForm] = useState({
    amount: "",
    payment_method: "cash" as "cash" | "mpesa" | "bank",
    reference: "",
    note: "",
  });
  const [isSettling, setIsSettling] = useState(false);
  const [selectedSale, setSelectedSale] = useState<Sale | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isCancelling, setIsCancelling] = useState(false);
  const [showClosingModal, setShowClosingModal] = useState(false);
  const [openingCash, setOpeningCash] = useState("");
  const [countedCash, setCountedCash] = useState("");
  const [closingNote, setClosingNote] = useState("");
  const [isClosingShift, setIsClosingShift] = useState(false);
  const [closingDashboard, setClosingDashboard] =
    useState<CashierClosingDashboard | null>(null);
  const [closingDateFrom, setClosingDateFrom] = useState("");
  const [closingDateTo, setClosingDateTo] = useState("");
  const [rejectingClosing, setRejectingClosing] =
    useState<CashierClosing | null>(null);
  const [closingReviewNote, setClosingReviewNote] = useState("");
  const [isReviewingClosing, setIsReviewingClosing] = useState(false);
  const [branchClosing, setBranchClosing] = useState<BranchDailyClosing | null>(
    null,
  );
  const [branchClosingDate, setBranchClosingDate] = useState("");
  const [branchBusinessDay, setBranchBusinessDay] =
    useState<BranchBusinessDay | null>(null);
  const [isSigningOffDay, setIsSigningOffDay] = useState(false);
  const [showReopenDayModal, setShowReopenDayModal] = useState(false);
  const [reopenReason, setReopenReason] = useState("");
  const [isReopeningDay, setIsReopeningDay] = useState(false);
  const [confirmReopen, setConfirmReopen] = useState(false);
  const [businessDayTimeline, setBusinessDayTimeline] =
    useState<BusinessDayTimeline | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    void loadSales();
  }, []);

  async function loadSales() {
    try {
      setIsLoading(true);
      setError("");
      const [
        { data },
        performance,
        settlements,
        returns,
        dashboard,
        analytics,
      ] = await Promise.all([
        api.get<Sale[]>("/pos-sales/"),
        salesApi.salespersonPerformance(),
        salesApi.commissionSettlements(),
        salesApi.returns(),
        salesApi.returnsDashboard(),
        salesApi.returnsAnalytics(),
      ]);
      setSales(data);
      setSalespersonPerformance(performance);
      setCommissionSettlements(settlements);
      setSalesReturns(returns);
      setReturnsDashboard(dashboard);
      setReturnsAnalytics(analytics);
      if (user?.role === "owner" || user?.role === "manager") {
        const [dashboardData, branchData, dayData, timelineData] =
          await Promise.all([
            salesApi.cashierClosingDashboard(),
            salesApi.branchDailyClosing(),
            salesApi.branchBusinessDayStatus(),
            salesApi.branchBusinessDayTimeline(),
          ]);
        setClosingDashboard(dashboardData);
        setBranchClosing(branchData);
        setBranchBusinessDay(dayData);
        setBusinessDayTimeline(timelineData);
      }
    } catch (loadError: any) {
      setError(loadError?.response?.data?.detail || "Unable to load sales.");
    } finally {
      setIsLoading(false);
    }
  }

  async function handleCancelSale(sale: Sale) {
    if (!await confirm({ title: `Cancel sale ${sale.sale_number}?`, message: "Stock and customer credit will be reversed, and the cancellation will be recorded in the audit trail.", confirmLabel: "Cancel sale", variant: "danger" }))
      return;
    try {
      setIsCancelling(true);
      setError("");
      const cancelled = await posSalesApi.cancel(
        sale.id,
        "Cancelled from sales screen",
      );
      setSales((current) =>
        current.map((item) => (item.id === cancelled.id ? cancelled : item)),
      );
      setSelectedSale(cancelled);
    } catch (cancelError: any) {
      setError(cancelError?.response?.data?.detail || "Unable to cancel sale.");
    } finally {
      setIsCancelling(false);
    }
  }

  function openCreateReturn(sale: Sale) {
    setReturnSale(sale);
    setSelectedSale(null);
    setReturnReason("");
    const initial: Record<number, string> = {};
    sale.items.forEach((item) => {
      initial[item.id] = "0";
    });
    setReturnItems(initial);
  }

  async function submitSaleReturn() {
    if (!returnSale) return;
    const items = returnSale.items
      .map((item) => ({
        sale_item_id: item.id,
        quantity: returnItems[item.id] || "0",
      }))
      .filter((item) => Number(item.quantity) > 0);
    if (!items.length) {
      toast.error("Select at least one item before creating the return.");
      return;
    }
    if (!returnReason.trim()) {
      toast.error("Enter a return reason before creating the return.");
      return;
    }

    try {
      setIsReturnActionRunning(true);
      setError("");
      await salesApi.createReturn({
        sale_id: returnSale.id,
        reason: returnReason.trim(),
        items,
      });
      setReturnSale(null);
      setReturnReason("");
      setReturnItems({});
      await refreshReturns();
      setShowReturns(true);
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail || "Unable to create return.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  async function refreshReturns() {
    const [returns, dashboard, analytics] = await Promise.all([
      salesApi.returns(),
      salesApi.returnsDashboard(),
      salesApi.returnsAnalytics(),
    ]);
    setSalesReturns(returns);
    setReturnsDashboard(dashboard);
    setReturnsAnalytics(analytics);
  }

  async function handleCompleteReturn(item: SalesReturn) {
    try {
      setIsReturnActionRunning(true);
      setError("");
      await salesApi.completeReturn(item.id);
      await refreshReturns();
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail || "Unable to complete return.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  async function handleApproveReturn(item: SalesReturn) {
    try {
      setIsReturnActionRunning(true);
      setError("");
      await salesApi.approveReturn(item.id);
      await refreshReturns();
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail || "Unable to approve return.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  function openRejectReturnModal(item: SalesReturn) {
    setRejectingReturn(item);
    setReturnRejectionReason("");
  }

  async function submitReturnRejection() {
    if (!rejectingReturn) return;
    if (!returnRejectionReason.trim()) {
      toast.error("Enter a rejection reason before submitting the decision.");
      return;
    }
    try {
      setIsReturnActionRunning(true);
      setError("");
      await salesApi.rejectReturn(
        rejectingReturn.id,
        returnRejectionReason.trim(),
      );
      setRejectingReturn(null);
      setReturnRejectionReason("");
      await refreshReturns();
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail || "Unable to reject return.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  function openRefundModal(item: SalesReturn) {
    setRefundTarget(item);
    setRefundForm({
      amount: item.remaining_refundable,
      payment_method: "cash",
      reference: "",
    });
  }

  async function handleRefundReturn(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!refundTarget) return;
    try {
      setIsReturnActionRunning(true);
      setError("");
      await salesApi.refundReturn(refundTarget.id, {
        ...refundForm,
        reference: refundForm.reference || null,
      });
      await refreshReturns();
      setRefundTarget(null);
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail || "Unable to record refund.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  async function openExchangeModal(item: SalesReturn) {
    try {
      setIsReturnActionRunning(true);
      setError("");
      const products = await productApi.list({
        status: "active",
        page_size: 100,
      });
      setExchangeProducts(products.results);
      setExchangeVariants([]);
      setExchangeForm({
        product_id: "",
        variant_id: "",
        quantity: "1.000",
        unit_price: "",
      });
      setExchangeTarget(item);
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail ||
          "Unable to load replacement products.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  async function selectExchangeProduct(productId: string) {
    const product = exchangeProducts.find(
      (item) => item.id === Number(productId),
    );
    setExchangeForm((current) => ({
      ...current,
      product_id: productId,
      variant_id: "",
      unit_price: product?.selling_price || "",
    }));
    if (!productId) {
      setExchangeVariants([]);
      return;
    }
    try {
      setExchangeVariants(
        (await productVariantApi.list(Number(productId))).filter(
          (item) => item.is_active,
        ),
      );
    } catch {
      setExchangeVariants([]);
    }
  }

  async function handleCreateExchange(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!exchangeTarget) return;
    try {
      setIsReturnActionRunning(true);
      setError("");
      await salesApi.createExchange(exchangeTarget.id, {
        product_id: Number(exchangeForm.product_id),
        variant_id: exchangeForm.variant_id
          ? Number(exchangeForm.variant_id)
          : null,
        quantity: exchangeForm.quantity,
        unit_price: exchangeForm.unit_price,
      });
      await refreshReturns();
      setExchangeTarget(null);
    } catch (actionError: any) {
      setError(
        actionError?.response?.data?.detail || "Unable to create exchange.",
      );
    } finally {
      setIsReturnActionRunning(false);
    }
  }

  async function loadCommissionPerformance() {
    try {
      setError("");
      const data = await salesApi.salespersonPerformance(
        commissionDateFrom || undefined,
        commissionDateTo || undefined,
      );
      setSalespersonPerformance(data);
    } catch (loadError: any) {
      setError(
        loadError?.response?.data?.detail ||
          "Unable to load commission performance.",
      );
    }
  }

  async function resetCommissionPerformance() {
    setCommissionDateFrom("");
    setCommissionDateTo("");
    try {
      setError("");
      setSalespersonPerformance(await salesApi.salespersonPerformance());
    } catch (loadError: any) {
      setError(
        loadError?.response?.data?.detail ||
          "Unable to load commission performance.",
      );
    }
  }

  async function loadThisMonth() {
    const now = new Date();
    const formatLocalDate = (date: Date) =>
      [
        date.getFullYear(),
        String(date.getMonth() + 1).padStart(2, "0"),
        String(date.getDate()).padStart(2, "0"),
      ].join("-");
    const firstDay = formatLocalDate(
      new Date(now.getFullYear(), now.getMonth(), 1),
    );
    const today = formatLocalDate(now);
    setCommissionDateFrom(firstDay);
    setCommissionDateTo(today);
    try {
      setError("");
      setSalespersonPerformance(
        await salesApi.salespersonPerformance(firstDay, today),
      );
    } catch (loadError: any) {
      setError(
        loadError?.response?.data?.detail ||
          "Unable to load commission performance.",
      );
    }
  }

  function getPaidCommission(salespersonId: number) {
    return commissionSettlements
      .filter((item) => item.salesperson === salespersonId)
      .reduce((sum, item) => sum + Number(item.amount), 0);
  }

  function openSettlement(row: SalespersonPerformance, unpaid: number) {
    setSettlementTarget(row);
    setSettlementForm({
      amount: unpaid.toFixed(2),
      payment_method: "cash",
      reference: "",
      note: "",
    });
  }

  async function handleSettleCommission(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();
    if (!settlementTarget) return;
    try {
      setIsSettling(true);
      setError("");
      const settlement = await salesApi.settleCommission({
        salesperson_id: settlementTarget.salesperson_id,
        amount: settlementForm.amount,
        payment_method: settlementForm.payment_method,
        reference: settlementForm.reference || null,
        note: settlementForm.note || null,
      });
      setCommissionSettlements((current) => [settlement, ...current]);
      setSettlementTarget(null);
    } catch (settlementError: any) {
      setError(
        settlementError?.response?.data?.detail ||
          "Unable to settle commission.",
      );
    } finally {
      setIsSettling(false);
    }
  }

  function printCommissionStatement(salespersonId: number) {
    const performance = salespersonPerformance.find(
      (item) => item.salesperson_id === salespersonId,
    );
    if (!performance) return;

    const settlements = commissionSettlements.filter(
      (item) => item.salesperson === salespersonId,
    );
    const paid = settlements.reduce(
      (sum, item) => sum + Number(item.amount || 0),
      0,
    );
    const earned = Number(performance.total_commission || 0);
    const unpaid = Math.max(0, earned - paid);
    const name =
      `${performance.salesperson__first_name} ${performance.salesperson__last_name}`.trim() ||
      performance.salesperson__username;
    const escapeHtml = (value: unknown) =>
      String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
    const rows = settlements
      .map(
        (item) => `
            <tr>
                <td>${new Date(item.created_at).toLocaleDateString("en-KE")}</td>
                <td>${escapeHtml(item.payment_method.toUpperCase())}</td>
                <td>${escapeHtml(item.reference || "-")}</td>
                <td style="text-align:right;">${formatMoney(item.amount)}</td>
            </tr>
        `,
      )
      .join("");
    const printWindow = window.open("", "_blank");
    if (!printWindow) return;

    printWindow.document.write(`
            <html><head><title>Commission Statement</title><style>
                body { font-family: Arial, sans-serif; padding: 32px; color: #0f172a; }
                table { width: 100%; border-collapse: collapse; margin-top: 24px; }
                th, td { padding: 10px; border-bottom: 1px solid #e2e8f0; text-align: left; }
                .summary { margin-top: 24px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
                .card { border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px; }
            </style></head><body>
                <h1>Commission Statement</h1>
                <p>Salesperson: <strong>${escapeHtml(name)}</strong></p>
                <p>Generated: ${new Date().toLocaleString("en-KE")}</p>
                <div class="summary">
                    <div class="card">Earned<br /><strong>${formatMoney(earned)}</strong></div>
                    <div class="card">Paid<br /><strong>${formatMoney(paid)}</strong></div>
                    <div class="card">Unpaid<br /><strong>${formatMoney(unpaid)}</strong></div>
                </div>
                <table><thead><tr><th>Date</th><th>Method</th><th>Reference</th><th style="text-align:right;">Amount</th></tr></thead>
                <tbody>${rows || '<tr><td colspan="4">No settlement history.</td></tr>'}</tbody></table>
            </body></html>
        `);
    printWindow.document.close();
    printWindow.focus();
    printWindow.print();
  }

  function printZReport(closing: CashierClosing) {
    const printWindow = window.open("", "_blank", "width=900,height=700");
    if (!printWindow) return;
    const escapeHtml = (value: unknown) =>
      String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    const variance = Number(closing.cash_difference);
    const varianceLabel =
      variance === 0 ? "Balanced" : variance > 0 ? "Cash Over" : "Cash Short";

    printWindow.document.write(`
      <html><head><title>Z Report</title><style>
        body { font-family: Arial, sans-serif; padding: 30px; color: #111; }
        h1 { margin-bottom: 4px; } .muted { color: #666; font-size: 13px; }
        table { width: 100%; border-collapse: collapse; margin-top: 20px; }
        td, th { border-bottom: 1px solid #ddd; padding: 10px; text-align: left; }
        .total { font-weight: bold; } .section { margin-top: 28px; }
        @media print { @page { margin: 12mm; } }
      </style></head><body>
        <h1>Cashier Z-Report</h1><div class="muted">${escapeHtml(closing.closing_date)}</div>
        <div class="section"><p><strong>Cashier:</strong> ${escapeHtml(closing.cashier_name)}</p><p><strong>Transactions:</strong> ${closing.transaction_count}</p><p><strong>Status:</strong> ${escapeHtml(closing.approval_status)}</p></div>
        <table><tr><th>Payment Summary</th><th>Amount</th></tr><tr><td>Cash Sales</td><td>${formatMoney(closing.cash_sales)}</td></tr><tr><td>M-PESA Sales</td><td>${formatMoney(closing.mpesa_sales)}</td></tr><tr><td>Bank Sales</td><td>${formatMoney(closing.bank_sales)}</td></tr><tr class="total"><td>Total Sales</td><td>${formatMoney(closing.total_sales)}</td></tr></table>
        <table><tr><th>Cash Drawer Reconciliation</th><th>Amount</th></tr><tr><td>Opening Float</td><td>${formatMoney(closing.opening_cash)}</td></tr><tr><td>Cash Sales</td><td>${formatMoney(closing.cash_sales)}</td></tr><tr><td>Cash In</td><td>${formatMoney(closing.cash_in_total)}</td></tr><tr><td>Cash Refunds</td><td>-${formatMoney(closing.cash_refunds)}</td></tr><tr><td>Cash Out</td><td>-${formatMoney(closing.cash_out_total)}</td></tr><tr><td>Petty Cash</td><td>-${formatMoney(closing.petty_cash_total)}</td></tr><tr class="total"><td>Expected Cash</td><td>${formatMoney(closing.expected_cash)}</td></tr><tr><td>Counted Cash</td><td>${formatMoney(closing.counted_cash)}</td></tr><tr class="total"><td>${varianceLabel}</td><td>${formatMoney(Math.abs(variance).toString())}</td></tr></table>
        ${closing.note ? `<div class="section"><strong>Cashier Note</strong><p>${escapeHtml(closing.note)}</p></div>` : ""}
        ${closing.review_note ? `<div class="section"><strong>Manager Review</strong><p>${escapeHtml(closing.review_note)}</p></div>` : ""}
        <div class="section muted">Generated by DukaOS</div><script>window.onload = function () { window.print(); };<\/script>
      </body></html>`);
    printWindow.document.close();
  }

  function printReturnDocument(item: SalesReturn) {
    const printWindow = window.open("", "_blank");
    if (!printWindow) return;
    const escapeHtml = (value: unknown) =>
      String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
    const itemRows = item.items
      .map(
        (row) => `
            <tr><td>${escapeHtml(row.product_name)}</td><td>${escapeHtml(row.quantity)}</td><td>${formatMoney(row.unit_price)}</td><td style="text-align:right;">${formatMoney(row.total)}</td></tr>
        `,
      )
      .join("");
    const refundRows = item.refunds
      .map(
        (refund) => `
            <tr><td>${new Date(refund.created_at).toLocaleString("en-KE")}</td><td>${escapeHtml(refund.payment_method.toUpperCase())}</td><td>${escapeHtml(refund.reference || "—")}</td><td style="text-align:right;">${formatMoney(refund.amount)}</td></tr>
        `,
      )
      .join("");

    printWindow.document.write(`
            <html><head><title>${escapeHtml(item.return_number)}</title><style>
                body { font-family: Arial, sans-serif; padding: 30px; color: #0f172a; }
                h1 { margin-bottom: 4px; }
                .muted { color: #64748b; font-size: 13px; }
                .summary { margin: 20px 0; display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
                .card { border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; }
                table { width: 100%; border-collapse: collapse; margin-top: 15px; }
                th, td { padding: 9px; border-bottom: 1px solid #e2e8f0; text-align: left; font-size: 13px; }
                th { background: #f8fafc; }
            </style></head><body>
                <h1>Return / Refund Receipt</h1>
                <div class="muted">Return No: ${escapeHtml(item.return_number)}</div>
                <div class="muted">Date: ${new Date(item.created_at).toLocaleString("en-KE")}</div>
                <p><strong>Reason:</strong> ${escapeHtml(item.reason || "—")}</p>
                <div class="summary"><div class="card">Return Total<br><strong>${formatMoney(item.return_total)}</strong></div><div class="card">Refunded<br><strong>${formatMoney(item.refunded_total)}</strong></div><div class="card">Remaining<br><strong>${formatMoney(item.remaining_refundable)}</strong></div></div>
                <h3>Returned Items</h3><table><thead><tr><th>Item</th><th>Qty</th><th>Unit Price</th><th style="text-align:right;">Total</th></tr></thead><tbody>${itemRows || '<tr><td colspan="4">No returned items.</td></tr>'}</tbody></table>
                <h3>Refund History</h3><table><thead><tr><th>Date</th><th>Method</th><th>Reference</th><th style="text-align:right;">Amount</th></tr></thead><tbody>${refundRows || '<tr><td colspan="4">No refunds recorded.</td></tr>'}</tbody></table>
            </body></html>
        `);
    printWindow.document.close();
    printWindow.focus();
    printWindow.print();
  }

  async function submitCashierClosing(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      setIsClosingShift(true);
      setError("");
      const closing = await salesApi.closeCashierShift({
        opening_cash: openingCash,
        counted_cash: countedCash,
        note: closingNote,
      });
      setShowClosingModal(false);
      setOpeningCash("");
      setCountedCash("");
      setClosingNote("");

      const difference = Number(closing.cash_difference);
      if (difference === 0) {
        toast.success("Shift closed. Cash balanced.");
      } else if (difference > 0) {
        toast.info(`Shift closed. Cash over by ${formatMoney(closing.cash_difference)}.`);
      } else {
        toast.info(`Shift closed. Cash short by ${formatMoney(Math.abs(difference).toString())}.`);
      }
    } catch (closingError: any) {
      setError(
        closingError?.response?.data?.detail ||
          "Unable to close cashier shift.",
      );
    } finally {
      setIsClosingShift(false);
    }
  }

  async function loadClosingDashboard() {
    try {
      setError("");
      setClosingDashboard(
        await salesApi.cashierClosingDashboard(closingDateFrom, closingDateTo),
      );
    } catch (dashboardError: any) {
      setError(
        dashboardError?.response?.data?.detail ||
          "Unable to load cashier closings.",
      );
    }
  }

  async function loadBranchClosing() {
    try {
      setError("");
      const [closing, day, timeline] = await Promise.all([
        salesApi.branchDailyClosing(branchClosingDate),
        salesApi.branchBusinessDayStatus(branchClosingDate),
        salesApi.branchBusinessDayTimeline(branchClosingDate),
      ]);
      setBranchClosing(closing);
      setBranchBusinessDay(day);
      setBusinessDayTimeline(timeline);
    } catch (loadError: any) {
      setError(
        loadError?.response?.data?.detail || "Unable to load branch closing.",
      );
    }
  }

  async function signOffBranchDay() {
    if (!branchClosing) return;
    try {
      setIsSigningOffDay(true);
      setError("");
      await salesApi.signOffBranchBusinessDay(
        branchClosing.date,
        "Daily branch closing verified.",
      );
      toast.success("Business day closed successfully.");
      const [closing, day, timeline] = await Promise.all([
        salesApi.branchDailyClosing(branchClosing.date),
        salesApi.branchBusinessDayStatus(branchClosing.date),
        salesApi.branchBusinessDayTimeline(branchClosing.date),
      ]);
      setBranchClosing(closing);
      setBranchBusinessDay(day);
      setBusinessDayTimeline(timeline);
    } catch (signOffError: any) {
      setError(
        signOffError?.response?.data?.detail ||
          "Unable to sign off business day.",
      );
    } finally {
      setIsSigningOffDay(false);
    }
  }

  async function submitReopenDay() {
    if (!branchClosing) return;
    if (!reopenReason.trim()) {
      toast.error("Enter a reopen reason before reopening the business day.");
      return;
    }
    if (!confirmReopen) {
      toast.error("Confirm the reopen warning before continuing.");
      return;
    }
    try {
      setIsReopeningDay(true);
      setError("");
      await salesApi.reopenBranchBusinessDay(
        branchClosing.date,
        reopenReason.trim(),
      );
      setShowReopenDayModal(false);
      setReopenReason("");
      setConfirmReopen(false);
      await loadBranchClosing();
    } catch (reopenError: any) {
      setError(
        reopenError?.response?.data?.detail || "Unable to reopen business day.",
      );
    } finally {
      setIsReopeningDay(false);
    }
  }

  const canFinalSignOff = Boolean(
    branchClosing &&
      branchClosing.summary.pending_closings === 0 &&
      branchClosing.summary.rejected_closings === 0 &&
      branchClosing.summary.cashier_count > 0,
  );

  async function approveCashierClosing(item: CashierClosing) {
    try {
      setIsReviewingClosing(true);
      setError("");
      await salesApi.reviewCashierClosing(
        item.id,
        "approved",
        "Closing verified",
      );
      await loadClosingDashboard();
    } catch (reviewError: any) {
      setError(
        reviewError?.response?.data?.detail ||
          "Unable to approve cashier closing.",
      );
    } finally {
      setIsReviewingClosing(false);
    }
  }

  async function rejectCashierClosing() {
    if (!rejectingClosing || !closingReviewNote.trim()) return;
    try {
      setIsReviewingClosing(true);
      setError("");
      await salesApi.reviewCashierClosing(
        rejectingClosing.id,
        "rejected",
        closingReviewNote.trim(),
      );
      setRejectingClosing(null);
      setClosingReviewNote("");
      await loadClosingDashboard();
    } catch (reviewError: any) {
      setError(
        reviewError?.response?.data?.detail ||
          "Unable to reject cashier closing.",
      );
    } finally {
      setIsReviewingClosing(false);
    }
  }

  const formatMoney = (value: string | number) =>
    new Intl.NumberFormat("en-KE", {
      style: "currency",
      currency: "KES",
    }).format(Number(value));
  const formatDate = (value: string) => new Date(value).toLocaleString("en-KE");
  const monthlyCommission = salespersonPerformance.reduce(
    (sum, row) => sum + Number(row.total_commission || 0),
    0,
  );
  const monthlyRevenue = salespersonPerformance.reduce(
    (sum, row) => sum + Number(row.total_sales || 0),
    0,
  );
  const monthlySalesCount = salespersonPerformance.reduce(
    (sum, row) => sum + row.sales_count,
    0,
  );
  const sortedCommissionSettlements = [...commissionSettlements].sort(
    (a, b) =>
      new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  );
  const pendingReturnApprovals = salesReturns.filter(
    (item) => item.status === "pending" && item.approval_status === "pending",
  );
  const canReviewReturns = user?.role === "owner" || user?.role === "manager";

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Sales</h1>
            <p className="mt-1 text-sm text-slate-500">
              View completed and cancelled transactions with their audit status.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowClosingModal(true)}
            className="rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
          >
            Close Shift
          </button>
        </div>
        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setShowReturns(false)}
            className={`rounded-lg px-4 py-2 text-sm font-medium ${!showReturns ? "bg-slate-900 text-white" : "border border-slate-300 text-slate-700"}`}
          >
            Sales
          </button>
          <button
            type="button"
            onClick={() => setShowReturns(true)}
            className={`rounded-lg px-4 py-2 text-sm font-medium ${showReturns ? "bg-slate-900 text-white" : "border border-slate-300 text-slate-700"}`}
          >
            Returns &amp; Exchanges
          </button>
        </div>
        <div className={showReturns ? "hidden" : "contents"}>
          {branchClosing && (
            <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 className="font-semibold text-slate-900">
                    Daily Branch Closing
                  </h2>
                  <p className="mt-1 text-xs text-slate-500">
                    Consolidated end-of-day reconciliation for all cashiers.
                  </p>
                </div>
                <div className="flex items-end gap-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-600">
                      Report Date
                    </label>
                    <input
                      type="date"
                      value={branchClosingDate}
                      onChange={(event) =>
                        setBranchClosingDate(event.target.value)
                      }
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => void loadBranchClosing()}
                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
                  >
                    Load Report
                  </button>
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-4">
                <StatCard
                  label="Branch Sales"
                  value={formatMoney(branchClosing.summary.total_sales)}
                />
                <StatCard
                  label="Cash"
                  value={formatMoney(branchClosing.summary.cash_sales)}
                />
                <StatCard
                  label="M-PESA"
                  value={formatMoney(branchClosing.summary.mpesa_sales)}
                />
                <StatCard
                  label="Cash Variance"
                  value={formatMoney(branchClosing.summary.cash_difference)}
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
                <SummaryMetric
                  label="Cashiers Closed"
                  value={String(branchClosing.summary.cashier_count)}
                />
                <SummaryMetric
                  label="Approved Closings"
                  value={String(branchClosing.summary.approved_closings)}
                />
                <SummaryMetric
                  label="Pending Reviews"
                  value={String(branchClosing.summary.pending_closings)}
                />
                <SummaryMetric
                  label="Rejected Closings"
                  value={String(branchClosing.summary.rejected_closings)}
                />
                <SummaryMetric
                  label="Bank Sales"
                  value={formatMoney(branchClosing.summary.bank_sales)}
                />
                <SummaryMetric
                  label="Cash In"
                  value={formatMoney(branchClosing.summary.cash_in)}
                />
                <SummaryMetric
                  label="Cash Refunds"
                  value={`-${formatMoney(branchClosing.summary.cash_refunds)}`}
                />
                <SummaryMetric
                  label="Cash Out"
                  value={`-${formatMoney(branchClosing.summary.cash_out)}`}
                />
                <SummaryMetric
                  label="Petty Cash"
                  value={`-${formatMoney(branchClosing.summary.petty_cash)}`}
                />
                <SummaryMetric
                  label="Expected Cash"
                  value={formatMoney(branchClosing.summary.expected_cash)}
                />
                <SummaryMetric
                  label="Counted Cash"
                  value={formatMoney(branchClosing.summary.counted_cash)}
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
                {branchBusinessDay?.status === "closed" ? (
                  <div>
                    <span className="rounded-full bg-emerald-100 px-3 py-1 text-sm font-semibold text-emerald-700">
                      Business Day Closed
                    </span>
                    {branchBusinessDay.signed_off_at && (
                      <p className="mt-2 text-xs text-slate-500">
                        Signed off{" "}
                        {new Date(
                          branchBusinessDay.signed_off_at,
                        ).toLocaleString("en-KE")}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-slate-500">
                    Final sign-off locks sales and return activity for this
                    date.
                  </p>
                )}
                {branchBusinessDay?.status !== "closed" && (
                  <button
                    type="button"
                    disabled={
                      isSigningOffDay ||
                      !canFinalSignOff
                    }
                    onClick={() => void signOffBranchDay()}
                    className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {isSigningOffDay ? "Signing Off..." : "Final Sign-Off"}
                  </button>
                )}
                {branchBusinessDay?.status === "closed" &&
                  user?.role === "owner" && (
                    <button
                      type="button"
                      onClick={() => setShowReopenDayModal(true)}
                      className="rounded-lg border border-amber-300 px-4 py-2 text-sm font-semibold text-amber-700 hover:bg-amber-50"
                    >
                      Reopen Day
                    </button>
                  )}
              </div>
            </section>
          )}
          {businessDayTimeline && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <h3 className="font-semibold text-slate-900">
                End-of-Day Audit Timeline
              </h3>
              <div className="mt-4 space-y-4">
                {businessDayTimeline.timeline.length === 0 && (
                  <p className="text-sm text-slate-500">
                    No audit activity recorded for this date.
                  </p>
                )}
                {businessDayTimeline.timeline.map((item, index) => (
                  <div
                    key={`${item.action}-${index}`}
                    className="border-l-2 border-slate-300 pl-4"
                  >
                    <div className="font-medium capitalize text-slate-900">
                      {item.action.replaceAll("_", " ")}
                    </div>
                    {item.cashier && (
                      <div className="text-sm text-slate-700">
                        Cashier: {item.cashier}
                      </div>
                    )}
                    <div className="text-xs text-slate-500">
                      {item.performed_by} ·{" "}
                      {new Date(item.created_at).toLocaleString("en-KE")}
                    </div>
                    {item.note && (
                      <div className="mt-1 text-sm text-slate-700">
                        {item.note}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
          {showReopenDayModal && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
              <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
                <h2 className="text-lg font-semibold text-slate-900">
                  Reopen Business Day
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  This owner-authorized action is permanently recorded.
                </p>
                <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  Reopening this day will allow sales adjustments, returns,
                  refunds and other changes for a previously finalized business
                  day. This action is audited.
                </div>
                <textarea
                  value={reopenReason}
                  onChange={(event) => setReopenReason(event.target.value)}
                  placeholder="Reason for reopening"
                  className="mt-4 min-h-28 w-full rounded-lg border border-slate-300 p-3 text-sm"
                />
                <label className="mt-3 flex gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={confirmReopen}
                    onChange={(event) => setConfirmReopen(event.target.checked)}
                  />
                  <span>
                    I understand this business day will become editable again.
                  </span>
                </label>
                <div className="mt-4 flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setShowReopenDayModal(false);
                      setReopenReason("");
                      setConfirmReopen(false);
                    }}
                    className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={
                      isReopeningDay || !reopenReason.trim() || !confirmReopen
                    }
                    onClick={() => void submitReopenDay()}
                    className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
                  >
                    {isReopeningDay ? "Reopening..." : "Reopen Day"}
                  </button>
                </div>
              </div>
            </div>
          )}
          {closingDashboard && (
            <section className="space-y-4">
              <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-slate-200 bg-white p-4">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    Closing From
                  </label>
                  <input
                    type="date"
                    value={closingDateFrom}
                    onChange={(event) => setClosingDateFrom(event.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    Closing To
                  </label>
                  <input
                    type="date"
                    value={closingDateTo}
                    onChange={(event) => setClosingDateTo(event.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void loadClosingDashboard()}
                  className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
                >
                  Apply
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setClosingDateFrom("");
                    setClosingDateTo("");
                    void salesApi
                      .cashierClosingDashboard()
                      .then(setClosingDashboard);
                  }}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Reset
                </button>
              </div>
              <div className="grid gap-4 md:grid-cols-4">
                <StatCard
                  label="Closed Shifts"
                  value={String(closingDashboard.summary.closing_count)}
                />
                <StatCard
                  label="Total Sales"
                  value={formatMoney(closingDashboard.summary.total_sales)}
                />
                <StatCard
                  label="M-PESA"
                  value={formatMoney(closingDashboard.summary.mpesa_sales)}
                />
                <StatCard
                  label="Cash Difference"
                  value={formatMoney(closingDashboard.summary.cash_difference)}
                />
              </div>
              <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
                <table className="w-full min-w-[1750px]">
                  <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Cashier</th>
                      <th className="px-4 py-3 text-right">Transactions</th>
                      <th className="px-4 py-3 text-right">Total Sales</th>
                      <th className="px-4 py-3 text-right">Cash</th>
                      <th className="px-4 py-3 text-right">Cash In</th>
                      <th className="px-4 py-3 text-right">Cash Out</th>
                      <th className="px-4 py-3 text-right">Petty Cash</th>
                      <th className="px-4 py-3 text-right">M-PESA</th>
                      <th className="px-4 py-3 text-right">Bank</th>
                      <th className="px-4 py-3 text-right">Expected Cash</th>
                      <th className="px-4 py-3 text-right">Counted Cash</th>
                      <th className="px-4 py-3 text-right">Variance</th>
                      <th className="px-4 py-3">Review</th>
                      <th className="px-4 py-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {closingDashboard.closings.map((item) => {
                      const variance = Number(item.cash_difference);
                      const varianceLabel =
                        variance === 0
                          ? "Balanced"
                          : variance > 0
                            ? "Cash Over"
                            : "Cash Short";
                      return (
                        <tr key={item.id}>
                          <td className="px-4 py-3 text-sm">
                            {new Date(
                              `${item.closing_date}T00:00:00`,
                            ).toLocaleDateString("en-KE")}
                          </td>
                          <td className="px-4 py-3 font-medium">
                            {item.cashier_name}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {item.transaction_count}
                          </td>
                          <td className="px-4 py-3 text-right font-semibold">
                            {formatMoney(item.total_sales)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {formatMoney(item.cash_sales)}
                          </td>
                          <td className="px-4 py-3 text-right text-emerald-700">
                            {formatMoney(item.cash_in_total)}
                          </td>
                          <td className="px-4 py-3 text-right text-red-600">
                            -{formatMoney(item.cash_out_total)}
                          </td>
                          <td className="px-4 py-3 text-right text-amber-700">
                            -{formatMoney(item.petty_cash_total)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {formatMoney(item.mpesa_sales)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {formatMoney(item.bank_sales)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {formatMoney(item.expected_cash)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {formatMoney(item.counted_cash)}
                          </td>
                          <td
                            className={`px-4 py-3 text-right font-semibold ${variance < 0 ? "text-red-600" : variance > 0 ? "text-amber-600" : "text-emerald-600"}`}
                          >
                            <div>{varianceLabel}</div>
                            <div className="text-xs">
                              {formatMoney(Math.abs(variance).toString())}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <span className="capitalize">
                              {item.approval_status}
                            </span>
                            {item.review_note && (
                              <div className="mt-1 text-xs text-slate-500">
                                {item.review_note}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-2">
                              <button
                                type="button"
                                onClick={() => printZReport(item)}
                                className="rounded-lg border px-3 py-2 text-xs"
                              >
                                Z-Report
                              </button>
                              {item.approval_status === "pending" && (
                                <>
                                  <button
                                    type="button"
                                    disabled={isReviewingClosing}
                                    onClick={() =>
                                      void approveCashierClosing(item)
                                    }
                                    className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
                                  >
                                    Approve
                                  </button>
                                  <button
                                    type="button"
                                    disabled={isReviewingClosing}
                                    onClick={() => {
                                      setRejectingClosing(item);
                                      setClosingReviewNote("");
                                    }}
                                    className="rounded-lg border border-red-200 px-3 py-2 text-xs font-medium text-red-700 disabled:opacity-50"
                                  >
                                    Reject
                                  </button>
                                </>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                    {closingDashboard.closings.length === 0 && (
                      <tr>
                        <td
                          colSpan={15}
                          className="px-4 py-8 text-center text-sm text-slate-500"
                        >
                          No cashier closings found.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard label="Sales" value={String(monthlySalesCount)} />
            <StatCard label="Revenue" value={formatMoney(monthlyRevenue)} />
            <StatCard
              label="Commission Earned"
              value={formatMoney(monthlyCommission)}
            />
          </div>
          <section className="rounded-2xl border border-slate-200 bg-white">
            <div className="space-y-4 border-b border-slate-200 px-5 py-4">
              <h2 className="font-semibold text-slate-900">
                Salesperson Performance
              </h2>
              <div className="flex flex-wrap items-end gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    From
                  </label>
                  <input
                    type="date"
                    value={commissionDateFrom}
                    onChange={(event) =>
                      setCommissionDateFrom(event.target.value)
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    To
                  </label>
                  <input
                    type="date"
                    value={commissionDateTo}
                    onChange={(event) =>
                      setCommissionDateTo(event.target.value)
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void loadCommissionPerformance()}
                  className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
                >
                  Apply
                </button>
                <button
                  type="button"
                  onClick={() => void resetCommissionPerformance()}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Reset
                </button>
                <button
                  type="button"
                  onClick={() => void loadThisMonth()}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  This Month
                </button>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px]">
                <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Salesperson</th>
                    <th className="px-5 py-3">Sales</th>
                    <th className="px-5 py-3 text-right">Revenue</th>
                    <th className="px-5 py-3 text-right">Earned</th>
                    <th className="px-5 py-3 text-right">Paid</th>
                    <th className="px-5 py-3 text-right">Unpaid</th>
                    <th className="px-5 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {salespersonPerformance.map((row) => {
                    const name =
                      `${row.salesperson__first_name} ${row.salesperson__last_name}`.trim() ||
                      row.salesperson__username;
                    const paid = getPaidCommission(row.salesperson_id);
                    const unpaid = Math.max(
                      0,
                      Number(row.total_commission) - paid,
                    );
                    return (
                      <tr key={row.salesperson_id}>
                        <td className="px-5 py-4 font-medium">{name}</td>
                        <td className="px-5 py-4">{row.sales_count}</td>
                        <td className="px-5 py-4 text-right font-semibold">
                          {formatMoney(row.total_sales)}
                        </td>
                        <td className="px-5 py-4 text-right">
                          {formatMoney(row.total_commission)}
                        </td>
                        <td className="px-5 py-4 text-right text-emerald-700">
                          {formatMoney(paid)}
                        </td>
                        <td className="px-5 py-4 text-right font-semibold text-amber-700">
                          {formatMoney(unpaid)}
                        </td>
                        <td className="px-5 py-4">
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() =>
                                printCommissionStatement(row.salesperson_id)
                              }
                              className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Statement
                            </button>
                            {unpaid > 0 && (
                              <button
                                type="button"
                                onClick={() => openSettlement(row, unpaid)}
                                className="rounded-lg border border-emerald-300 px-3 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                              >
                                Pay Commission
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {!isLoading && salespersonPerformance.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-5 py-8 text-center text-sm text-slate-500"
                      >
                        No completed salesperson sales found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="font-semibold text-slate-900">
                Commission Settlement History
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Payments already made to salespersons.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[800px]">
                <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Date</th>
                    <th className="px-5 py-3">Salesperson</th>
                    <th className="px-5 py-3">Method</th>
                    <th className="px-5 py-3">Reference</th>
                    <th className="px-5 py-3">Note</th>
                    <th className="px-5 py-3 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sortedCommissionSettlements.map((item) => (
                    <tr key={item.id}>
                      <td className="px-5 py-4 text-sm text-slate-600">
                        {new Date(item.created_at).toLocaleString("en-KE")}
                      </td>
                      <td className="px-5 py-4 font-medium text-slate-900">
                        {item.salesperson_name}
                      </td>
                      <td className="px-5 py-4 text-sm uppercase">
                        {item.payment_method}
                      </td>
                      <td className="px-5 py-4 text-sm text-slate-600">
                        {item.reference || "—"}
                      </td>
                      <td className="px-5 py-4 text-sm text-slate-600">
                        {item.note || "—"}
                      </td>
                      <td className="px-5 py-4 text-right font-semibold text-emerald-700">
                        {formatMoney(item.amount)}
                      </td>
                    </tr>
                  ))}
                  {!isLoading && sortedCommissionSettlements.length === 0 && (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-5 py-8 text-center text-sm text-slate-500"
                      >
                        No commission settlements recorded.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
          <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            {isLoading ? (
              <div className="p-10 text-center text-sm text-slate-500">
                Loading sales...
              </div>
            ) : sales.length === 0 ? (
              <div className="p-10 text-center text-sm text-slate-500">
                No sales found.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px]">
                  <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-5 py-3">Sale</th>
                      <th className="px-5 py-3">Date</th>
                      <th className="px-5 py-3">Customer</th>
                      <th className="px-5 py-3">Status</th>
                      <th className="px-5 py-3 text-right">Total</th>
                      <th className="px-5 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {sales.map((sale) => (
                      <tr key={sale.id}>
                        <td className="px-5 py-4 font-semibold text-slate-900">
                          {sale.sale_number}
                        </td>
                        <td className="px-5 py-4 text-sm text-slate-600">
                          {formatDate(sale.created_at)}
                        </td>
                        <td className="px-5 py-4 text-sm text-slate-600">
                          {sale.customer_name || "Walk-in"}
                        </td>
                        <td className="px-5 py-4">
                          <SaleStatus status={sale.status} />
                        </td>
                        <td className="px-5 py-4 text-right font-semibold text-slate-900">
                          {formatMoney(sale.total)}
                        </td>
                        <td className="px-5 py-4 text-right">
                          <button
                            type="button"
                            onClick={() => setSelectedSale(sale)}
                            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                          >
                            View
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
        {showReturns && returnsDashboard && (
          <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-6">
            <StatCard
              label="Total Returns"
              value={String(returnsDashboard.total_returns)}
            />
            <StatCard
              label="Return Value"
              value={formatMoney(returnsDashboard.total_return_value)}
            />
            <StatCard
              label="Refunded"
              value={formatMoney(returnsDashboard.total_refunded)}
            />
            <StatCard
              label="Exchanges"
              value={String(returnsDashboard.exchange_count)}
            />
            <StatCard
              label="Cash Refunds"
              value={formatMoney(returnsDashboard.cash_refunds)}
            />
            <StatCard
              label="M-PESA Refunds"
              value={formatMoney(returnsDashboard.mpesa_refunds)}
            />
          </div>
        )}
        {showReturns && (
          <div className="max-w-xs">
            <StatCard
              label="Pending Approvals"
              value={String(pendingReturnApprovals.length)}
            />
          </div>
        )}
        {showReturns && returnsAnalytics && (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <h3 className="font-semibold">Top Return Reasons</h3>
              <div className="mt-4 space-y-3">
                {returnsAnalytics.top_reasons.map((item) => (
                  <div
                    key={item.reason || "No reason"}
                    className="flex justify-between gap-4"
                  >
                    <span>{item.reason || "No reason"}</span>
                    <strong>{item.count}</strong>
                  </div>
                ))}
                {returnsAnalytics.top_reasons.length === 0 && (
                  <p className="text-sm text-slate-500">
                    No completed return reasons yet.
                  </p>
                )}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <h3 className="font-semibold">Top Returned Products</h3>
              <div className="mt-4 space-y-3">
                {returnsAnalytics.top_products.map((item) => (
                  <div
                    key={item.sale_item__product_id}
                    className="flex justify-between gap-4"
                  >
                    <span>{item.sale_item__product__name}</span>
                    <div className="text-right">
                      <div className="font-semibold">
                        {item.returned_quantity}
                      </div>
                      <div className="text-xs text-slate-500">
                        {formatMoney(item.returned_value)}
                      </div>
                    </div>
                  </div>
                ))}
                {returnsAnalytics.top_products.length === 0 && (
                  <p className="text-sm text-slate-500">
                    No completed returned products yet.
                  </p>
                )}
              </div>
            </div>
          </div>
        )}
        {showReturns &&
          canReviewReturns &&
          pendingReturnApprovals.length > 0 && (
            <section className="rounded-2xl border border-amber-200 bg-white">
              <div className="border-b border-amber-100 px-5 py-4">
                <h2 className="font-semibold text-slate-900">
                  Pending Return Approvals
                </h2>
              </div>
              <div className="divide-y divide-slate-100">
                {pendingReturnApprovals.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-4 px-5 py-4"
                  >
                    <div>
                      <div className="font-semibold">{item.return_number}</div>
                      <div className="text-sm text-slate-500">
                        {item.reason}
                      </div>
                      <div className="mt-1 text-sm">
                        {formatMoney(item.return_total)}
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={isReturnActionRunning}
                        onClick={() => void handleApproveReturn(item)}
                        className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={isReturnActionRunning}
                        onClick={() => openRejectReturnModal(item)}
                        className="rounded-lg border border-red-200 px-3 py-2 text-xs font-medium text-red-700 disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        {showReturns && (
          <section className="rounded-2xl border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="font-semibold">Returns &amp; Exchanges</h2>
              <p className="mt-1 text-xs text-slate-500">
                {returnsDashboard
                  ? `${returnsDashboard.pending_returns} pending · ${returnsDashboard.completed_returns} completed · ${returnsDashboard.cancelled_returns} cancelled`
                  : ""}
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1050px]">
                <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Return</th>
                    <th className="px-5 py-3">Reason</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3 text-right">Total</th>
                    <th className="px-5 py-3 text-right">Refunded</th>
                    <th className="px-5 py-3 text-right">Remaining</th>
                    <th className="px-5 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {salesReturns.map((item) => (
                    <tr key={item.id}>
                      <td className="px-5 py-4 font-medium">
                        {item.return_number}
                      </td>
                      <td className="px-5 py-4 text-sm text-slate-600">
                        {item.reason || "—"}
                      </td>
                      <td className="px-5 py-4">
                        <div className="text-sm capitalize">{item.status}</div>
                        <span className="mt-1 inline-flex rounded-full bg-slate-100 px-2 py-1 text-xs">
                          {item.approval_status === "approved"
                            ? "Approved"
                            : item.approval_status === "rejected"
                              ? "Rejected"
                              : "Awaiting Approval"}
                        </span>
                      </td>
                      <td className="px-5 py-4 text-right">
                        {formatMoney(item.return_total)}
                      </td>
                      <td className="px-5 py-4 text-right">
                        {formatMoney(item.refunded_total)}
                      </td>
                      <td className="px-5 py-4 text-right font-semibold">
                        {formatMoney(item.remaining_refundable)}
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => printReturnDocument(item)}
                            className="rounded-lg border px-3 py-2 text-xs"
                          >
                            Print
                          </button>
                          {item.status === "pending" &&
                            item.approval_status === "approved" && (
                              <button
                                disabled={isReturnActionRunning}
                                onClick={() => void handleCompleteReturn(item)}
                                className="rounded-lg bg-slate-900 px-3 py-2 text-xs text-white disabled:opacity-50"
                              >
                                Complete
                              </button>
                            )}
                          {item.status === "completed" &&
                            Number(item.remaining_refundable) > 0 && (
                              <button
                                onClick={() => openRefundModal(item)}
                                className="rounded-lg border px-3 py-2 text-xs"
                              >
                                Refund
                              </button>
                            )}
                          {item.status === "completed" && (
                            <button
                              onClick={() => void openExchangeModal(item)}
                              className="rounded-lg border px-3 py-2 text-xs"
                            >
                              Exchange
                            </button>
                          )}
                        </div>
                        <details className="mt-3 text-sm">
                          <summary className="cursor-pointer font-medium text-slate-700">
                            Audit Trail ({item.audit_logs?.length || 0})
                          </summary>
                          {item.audit_logs?.length > 0 ? (
                            <div className="mt-2 space-y-2">
                              {item.audit_logs.map((log) => (
                                <div
                                  key={log.id}
                                  className="rounded-lg border p-3"
                                >
                                  <div className="font-medium">
                                    {log.action
                                      .replaceAll("_", " ")
                                      .toUpperCase()}
                                  </div>
                                  <div className="text-slate-500">
                                    {log.performed_by_name || "System"}
                                    {" · "}
                                    {new Date(log.created_at).toLocaleString()}
                                  </div>
                                  {log.note && (
                                    <div className="mt-1">{log.note}</div>
                                  )}
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="mt-2 text-slate-500">
                              No audit actions recorded.
                            </p>
                          )}
                        </details>
                      </td>
                    </tr>
                  ))}
                  {!isLoading && salesReturns.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-5 py-8 text-center text-sm text-slate-500"
                      >
                        No sales returns found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
      {rejectingClosing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Reject Cashier Closing
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {rejectingClosing.cashier_name} ·{" "}
                  {rejectingClosing.closing_date}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setRejectingClosing(null)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <label className="block text-sm font-medium text-slate-700">
              Reason
              <textarea
                required
                autoFocus
                value={closingReviewNote}
                onChange={(event) => setClosingReviewNote(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 p-3"
              />
            </label>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setRejectingClosing(null)}
                className="rounded-lg border px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isReviewingClosing || !closingReviewNote.trim()}
                onClick={() => void rejectCashierClosing()}
                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                {isReviewingClosing ? "Rejecting..." : "Reject Closing"}
              </button>
            </div>
          </div>
        </div>
      )}
      {showClosingModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <form
            onSubmit={submitCashierClosing}
            className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Close Cashier Shift
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Enter the cash drawer opening and physical count.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowClosingModal(false)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <label className="block text-sm font-medium text-slate-700">
              Opening Cash
              <input
                required
                min="0"
                step="0.01"
                type="number"
                value={openingCash}
                onChange={(event) => setOpeningCash(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Counted Cash
              <input
                required
                min="0"
                step="0.01"
                type="number"
                value={countedCash}
                onChange={(event) => setCountedCash(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Note
              <textarea
                value={closingNote}
                onChange={(event) => setClosingNote(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowClosingModal(false)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                disabled={isClosingShift}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                {isClosingShift ? "Closing..." : "Close Shift"}
              </button>
            </div>
          </form>
        </div>
      )}
      {selectedSale && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white shadow-xl">
            <div className="flex items-start justify-between border-b border-slate-200 p-6">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  {selectedSale.sale_number}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {formatDate(selectedSale.created_at)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedSale(null)}
                className="text-2xl text-slate-500 hover:text-slate-700"
              >
                ×
              </button>
            </div>
            <div className="space-y-5 p-6">
              {selectedSale.status === "cancelled" && (
                <div className="rounded-xl border border-red-200 bg-red-50 p-4">
                  <p className="font-semibold text-red-800">Sale Cancelled</p>
                  <p className="mt-1 text-sm text-red-700">
                    Stock and any customer credit created by this sale have been
                    reversed.
                  </p>
                </div>
              )}
              <div className="grid gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-2">
                <div>
                  <p className="text-xs text-slate-500">Customer</p>
                  <p className="font-semibold text-slate-900">
                    {selectedSale.customer_name || "Walk-in"}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Status</p>
                  <div className="mt-1">
                    <SaleStatus status={selectedSale.status} />
                  </div>
                </div>
              </div>
              <div className="overflow-hidden rounded-xl border border-slate-200">
                <table className="w-full">
                  <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Item</th>
                      <th className="px-4 py-3 text-right">Qty</th>
                      <th className="px-4 py-3 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {selectedSale.items.map((item) => (
                      <tr key={item.id}>
                        <td className="px-4 py-3 text-sm font-medium text-slate-800">
                          {item.product_name}
                          {item.variant_sku ? ` (${item.variant_sku})` : ""}
                        </td>
                        <td className="px-4 py-3 text-right text-sm text-slate-600">
                          {item.quantity}
                        </td>
                        <td className="px-4 py-3 text-right text-sm font-semibold text-slate-800">
                          {formatMoney(item.line_total)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-4 text-lg font-bold text-slate-900">
                <span>Total</span>
                <span>{formatMoney(selectedSale.total)}</span>
              </div>
              {selectedSale.status === "completed" && (
                <div className="flex gap-3">
                  <button
                    type="button"
                    onClick={() => openCreateReturn(selectedSale)}
                    className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Return Items
                  </button>
                  <button
                    type="button"
                    disabled={isCancelling}
                    onClick={() => void handleCancelSale(selectedSale)}
                    className="rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                  >
                    {isCancelling ? "Cancelling..." : "Cancel Sale"}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
      {returnSale && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex justify-between">
              <div>
                <h2 className="text-lg font-semibold">Create Return</h2>
                <p className="mt-1 text-sm text-slate-500">
                  Sale #{returnSale.sale_number}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setReturnSale(null)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <div className="mt-4 space-y-3">
              {returnSale.items.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 p-3"
                >
                  <div>
                    <div className="font-medium">
                      {item.product_name}
                      {item.variant_sku ? ` (${item.variant_sku})` : ""}
                    </div>
                    <div className="text-xs text-slate-500">
                      Sold: {item.quantity} · {formatMoney(item.unit_price)}
                    </div>
                  </div>
                  <input
                    type="number"
                    min="0"
                    max={item.quantity}
                    step="0.01"
                    value={returnItems[item.id] ?? "0"}
                    onChange={(event) =>
                      setReturnItems((current) => ({
                        ...current,
                        [item.id]: event.target.value,
                      }))
                    }
                    className="w-24 rounded-lg border border-slate-300 px-3 py-2"
                  />
                </div>
              ))}
            </div>
            <textarea
              required
              value={returnReason}
              onChange={(event) => setReturnReason(event.target.value)}
              placeholder="Reason for return"
              className="mt-4 w-full rounded-lg border border-slate-300 p-3"
            />
            <div className="mt-4 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setReturnSale(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isReturnActionRunning}
                onClick={() => void submitSaleReturn()}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                {isReturnActionRunning ? "Creating..." : "Create Return"}
              </button>
            </div>
          </div>
        </div>
      )}
      {settlementTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <form
            onSubmit={handleSettleCommission}
            className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-xl"
          >
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Pay Commission
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {`${settlementTarget.salesperson__first_name} ${settlementTarget.salesperson__last_name}`.trim() ||
                    settlementTarget.salesperson__username}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettlementTarget(null)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <label className="block text-sm font-medium text-slate-700">
              Amount
              <input
                required
                min="0.01"
                step="0.01"
                type="number"
                value={settlementForm.amount}
                onChange={(event) =>
                  setSettlementForm((current) => ({
                    ...current,
                    amount: event.target.value,
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Payment Method
              <select
                value={settlementForm.payment_method}
                onChange={(event) =>
                  setSettlementForm((current) => ({
                    ...current,
                    payment_method: event.target.value as
                      "cash" | "mpesa" | "bank",
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              >
                <option value="cash">Cash</option>
                <option value="mpesa">M-PESA</option>
                <option value="bank">Bank</option>
              </select>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Reference
              <input
                value={settlementForm.reference}
                onChange={(event) =>
                  setSettlementForm((current) => ({
                    ...current,
                    reference: event.target.value,
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Note
              <textarea
                value={settlementForm.note}
                onChange={(event) =>
                  setSettlementForm((current) => ({
                    ...current,
                    note: event.target.value,
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setSettlementTarget(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                disabled={isSettling}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                {isSettling ? "Saving..." : "Record Payment"}
              </button>
            </div>
          </form>
        </div>
      )}
      {refundTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <form
            onSubmit={handleRefundReturn}
            className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl"
          >
            <div className="flex justify-between">
              <div>
                <h2 className="text-xl font-semibold">Record Refund</h2>
                <p className="text-sm text-slate-500">
                  {refundTarget.return_number}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setRefundTarget(null)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <label className="block text-sm font-medium">
              Amount
              <input
                required
                type="number"
                min="0.01"
                max={refundTarget.remaining_refundable}
                step="0.01"
                value={refundForm.amount}
                onChange={(event) =>
                  setRefundForm((current) => ({
                    ...current,
                    amount: event.target.value,
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </label>
            <label className="block text-sm font-medium">
              Method
              <select
                value={refundForm.payment_method}
                onChange={(event) =>
                  setRefundForm((current) => ({
                    ...current,
                    payment_method: event.target.value as "cash" | "mpesa",
                  }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              >
                <option value="cash">Cash</option>
                <option value="mpesa">M-PESA</option>
              </select>
            </label>
            {refundForm.payment_method === "mpesa" && (
              <label className="block text-sm font-medium">
                M-PESA Reference
                <input
                  required
                  value={refundForm.reference}
                  onChange={(event) =>
                    setRefundForm((current) => ({
                      ...current,
                      reference: event.target.value,
                    }))
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </label>
            )}
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setRefundTarget(null)}
                className="rounded-lg border px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                disabled={isReturnActionRunning}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                Record Refund
              </button>
            </div>
          </form>
        </div>
      )}
      {rejectingReturn && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex justify-between">
              <div>
                <h2 className="text-xl font-semibold">Reject Return</h2>
                <p className="text-sm text-slate-500">
                  {rejectingReturn.return_number}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setRejectingReturn(null)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <textarea
              autoFocus
              value={returnRejectionReason}
              onChange={(event) => setReturnRejectionReason(event.target.value)}
              placeholder="Reason for rejection"
              className="w-full rounded-lg border border-slate-300 p-3"
            />
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setRejectingReturn(null)}
                className="rounded-lg border px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isReturnActionRunning}
                onClick={() => void submitReturnRejection()}
                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                {isReturnActionRunning ? "Rejecting..." : "Reject Return"}
              </button>
            </div>
          </div>
        </div>
      )}
      {exchangeTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <form
            onSubmit={handleCreateExchange}
            className="max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
          >
            <div className="flex justify-between">
              <div>
                <h2 className="text-xl font-semibold">Create Exchange</h2>
                <p className="text-sm text-slate-500">
                  {exchangeTarget.return_number}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setExchangeTarget(null)}
                className="text-2xl text-slate-500"
              >
                ×
              </button>
            </div>
            <label className="block text-sm font-medium">
              Replacement Product
              <select
                required
                value={exchangeForm.product_id}
                onChange={(event) =>
                  void selectExchangeProduct(event.target.value)
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
              >
                <option value="">Select product</option>
                {exchangeProducts.map((product) => (
                  <option key={product.id} value={product.id}>
                    {product.name}
                  </option>
                ))}
              </select>
            </label>
            {exchangeVariants.length > 0 && (
              <label className="block text-sm font-medium">
                Variant
                <select
                  value={exchangeForm.variant_id}
                  onChange={(event) => {
                    const variant = exchangeVariants.find(
                      (item) => item.id === Number(event.target.value),
                    );
                    setExchangeForm((current) => ({
                      ...current,
                      variant_id: event.target.value,
                      unit_price:
                        variant?.effective_selling_price || current.unit_price,
                    }));
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                >
                  <option value="">No variant</option>
                  {exchangeVariants.map((variant) => (
                    <option key={variant.id} value={variant.id}>
                      {variant.sku}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-sm font-medium">
                Quantity
                <input
                  required
                  type="number"
                  min="0.001"
                  step="0.001"
                  value={exchangeForm.quantity}
                  onChange={(event) =>
                    setExchangeForm((current) => ({
                      ...current,
                      quantity: event.target.value,
                    }))
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </label>
              <label className="block text-sm font-medium">
                Unit Price
                <input
                  required
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={exchangeForm.unit_price}
                  onChange={(event) =>
                    setExchangeForm((current) => ({
                      ...current,
                      unit_price: event.target.value,
                    }))
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </label>
            </div>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setExchangeTarget(null)}
                className="rounded-lg border px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                disabled={isReturnActionRunning}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                Create Exchange
              </button>
            </div>
          </form>
        </div>
      )}
    </AppLayout>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm font-medium text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
    </div>
  );
}

function SummaryMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-slate-50 p-4">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function RefundStatus({ status }: { status: SalesReturn["refund_status"] }) {
  const className =
    status === "fully_refunded"
      ? "rounded-full bg-emerald-100 px-2 py-1 text-xs text-emerald-700"
      : status === "partially_refunded"
        ? "rounded-full bg-amber-100 px-2 py-1 text-xs text-amber-700"
        : "rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-600";
  const label =
    status === "fully_refunded"
      ? "Fully Refunded"
      : status === "partially_refunded"
        ? "Partial Refund"
        : "Not Refunded";
  return <span className={className}>{label}</span>;
}

function SaleStatus({ status }: { status: Sale["status"] }) {
  if (status === "cancelled")
    return (
      <span className="rounded-full bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-700">
        Cancelled
      </span>
    );
  if (status === "completed")
    return (
      <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
        Completed
      </span>
    );
  return (
    <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
      Draft
    </span>
  );
}
