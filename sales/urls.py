from django.urls import path

from .views import (
    SaleCreateAPIView,
    SaleItemCreateAPIView,
    SaleCheckoutAPIView,
    SaleReceiptAPIView,
    SaleRefundAPIView,
    SalespersonPerformanceAPIView,
    CommissionSettlementAPIView,
    SalesReturnListAPIView,
    SalesReturnCreateAPIView,
    SalesReturnCompleteAPIView,
    SalesRefundCreateAPIView,
    SalesExchangeCreateAPIView,
    SalesExchangeCompleteAPIView,
    SalesReturnCancelAPIView,
    ReturnsDashboardAPIView,
    ReturnsAnalyticsAPIView,
    SalesReturnApproveAPIView,
    SalesReturnRejectAPIView,
    ReturnPolicyAPIView,
    CashierDaySummaryAPIView,
    CloseCashierShiftAPIView,
    CashierClosingDashboardAPIView,
    CashierClosingReviewAPIView,
    OpenCashierShiftAPIView,
    CurrentCashierShiftAPIView,
    CashDrawerMovementAPIView,
    CashDrawerMovementReviewAPIView,
    BranchDailyClosingAPIView,
    BranchBusinessDayCloseAPIView,
    BranchBusinessDayStatusAPIView,
    BranchBusinessDayReopenAPIView,
    BranchBusinessDayAuditAPIView,
    BranchBusinessDayTimelineAPIView,
    MpesaReconciliationListAPIView,
    MpesaCallbackAPIView,
    MpesaCallbackLogAPIView,
    MpesaCallbackReplayAPIView,
    MpesaSTKStatusAPIView,
    MpesaSTKInitiateAPIView,
    MpesaBranchListAPIView,
    MpesaConfigurationAPIView,
    MpesaConfigurationDetailAPIView,
    MpesaConfigurationTestAPIView,
    MpesaConfigurationActivateAPIView,
    MpesaConfigurationAuditAPIView,
    MpesaSandboxSTKTestAPIView,
    RegisterOpenAPIView,
    RegisterCurrentAPIView,
    RegisterMovementAPIView,
    RegisterCloseAPIView,
    RegisterHistoryAPIView,
    POSPaymentMethodListAPIView,
    MpesaSplitSTKInitiateAPIView,
)


urlpatterns = [

    path("payment-methods/", POSPaymentMethodListAPIView.as_view(), name="pos-payment-methods"),

    path("register/open/", RegisterOpenAPIView.as_view(), name="cash-register-open"),
    path("register/current/", RegisterCurrentAPIView.as_view(), name="cash-register-current"),
    path("register/<int:shift_id>/movement/", RegisterMovementAPIView.as_view(), name="cash-register-movement"),
    path("register/<int:shift_id>/close/", RegisterCloseAPIView.as_view(), name="cash-register-close"),
    path("register/history/", RegisterHistoryAPIView.as_view(), name="cash-register-history"),

    path(
        "mpesa/branches/",
        MpesaBranchListAPIView.as_view(),
        name="mpesa-branches",
    ),
    path(
        "mpesa/configurations/",
        MpesaConfigurationAPIView.as_view(),
        name="mpesa-configurations",
    ),
    path(
        "mpesa/configurations/<int:pk>/",
        MpesaConfigurationDetailAPIView.as_view(),
        name="mpesa-configuration-detail",
    ),
    path(
        "mpesa/configurations/<int:pk>/test/",
        MpesaConfigurationTestAPIView.as_view(),
        name="mpesa-configuration-test",
    ),
    path("mpesa/configurations/<int:pk>/activate/", MpesaConfigurationActivateAPIView.as_view(), name="mpesa-configuration-activate"),
    path("mpesa/configurations/<int:pk>/audit/", MpesaConfigurationAuditAPIView.as_view(), name="mpesa-configuration-audit"),
    path(
        "mpesa/configurations/<int:pk>/test-stk/",
        MpesaSandboxSTKTestAPIView.as_view(),
        name="mpesa-test-stk",
    ),

    path(
        "mpesa/callback/<str:token>/",
        MpesaCallbackAPIView.as_view(),
        name="mpesa-callback",
    ),
    path("mpesa/callback-logs/", MpesaCallbackLogAPIView.as_view(), name="mpesa-callback-logs"),
    path("mpesa/callback-logs/<int:pk>/replay/", MpesaCallbackReplayAPIView.as_view(), name="mpesa-callback-replay"),
    path(
        "mpesa/stk/initiate/",
        MpesaSTKInitiateAPIView.as_view(),
        name="mpesa-stk-initiate",
    ),
    path(
        "mpesa/stk/initiate-split/",
        MpesaSplitSTKInitiateAPIView.as_view(),
        name="mpesa-split-stk-initiate",
    ),
    path(
        "mpesa/stk/<str:checkout_request_id>/",
        MpesaSTKStatusAPIView.as_view(),
        name="mpesa-stk-status",
    ),

    path(
        "mpesa/reconciliation/",
        MpesaReconciliationListAPIView.as_view(),
        name="mpesa-reconciliation",
    ),

    path(
        "branch-closing/sign-off/",
        BranchBusinessDayCloseAPIView.as_view(),
        name="branch-business-day-close",
    ),
    path(
        "branch-closing/status/",
        BranchBusinessDayStatusAPIView.as_view(),
        name="branch-business-day-status",
    ),
    path(
        "branch-closing/reopen/",
        BranchBusinessDayReopenAPIView.as_view(),
        name="branch-business-day-reopen",
    ),
    path(
        "branch-closing/audit/",
        BranchBusinessDayAuditAPIView.as_view(),
        name="branch-business-day-audit",
    ),
    path(
        "branch-closing/timeline/",
        BranchBusinessDayTimelineAPIView.as_view(),
        name="branch-business-day-timeline",
    ),

    path(
        "branch-closing/daily/",
        BranchDailyClosingAPIView.as_view(),
        name="branch-daily-closing",
    ),

    path(
        "cash-drawer/movements/<int:movement_id>/review/",
        CashDrawerMovementReviewAPIView.as_view(),
        name="cash-drawer-movement-review",
    ),

    path(
        "cash-drawer/movements/",
        CashDrawerMovementAPIView.as_view(),
        name="cash-drawer-movements",
    ),

    path(
        "cashier-shift/open/",
        OpenCashierShiftAPIView.as_view(),
        name="cashier-shift-open",
    ),
    path(
        "cashier-shift/current/",
        CurrentCashierShiftAPIView.as_view(),
        name="cashier-shift-current",
    ),

    path(
        "cashier-closing/<int:closing_id>/review/",
        CashierClosingReviewAPIView.as_view(),
        name="cashier-closing-review",
    ),

    path(
        "cashier-closing/dashboard/",
        CashierClosingDashboardAPIView.as_view(),
        name="cashier-closing-dashboard",
    ),

    path(
        "cashier-closing/close/",
        CloseCashierShiftAPIView.as_view(),
        name="cashier-close-shift",
    ),

    path(
        "cashier-closing/summary/",
        CashierDaySummaryAPIView.as_view(),
        name="cashier-day-summary",
    ),

    path(
        "return-policy/",
        ReturnPolicyAPIView.as_view(),
        name="return-policy",
    ),

    path(
        "returns/<int:return_id>/approve/",
        SalesReturnApproveAPIView.as_view(),
        name="sales-return-approve",
    ),
    path(
        "returns/<int:return_id>/reject/",
        SalesReturnRejectAPIView.as_view(),
        name="sales-return-reject",
    ),

    path(
        "returns/analytics/",
        ReturnsAnalyticsAPIView.as_view(),
        name="returns-analytics",
    ),

    path(
        "returns/dashboard/",
        ReturnsDashboardAPIView.as_view(),
        name="returns-dashboard",
    ),

    path(
        "returns/<int:return_id>/cancel/",
        SalesReturnCancelAPIView.as_view(),
        name="sales-return-cancel",
    ),

    path(
        "exchanges/<int:exchange_id>/complete/",
        SalesExchangeCompleteAPIView.as_view(),
        name="sales-exchange-complete",
    ),

    path(
        "returns/<int:return_id>/exchange/",
        SalesExchangeCreateAPIView.as_view(),
        name="sales-return-exchange",
    ),

    path(
        "returns/<int:return_id>/refund/",
        SalesRefundCreateAPIView.as_view(),
        name="sales-return-refund",
    ),

    path(
        "returns/<int:return_id>/complete/",
        SalesReturnCompleteAPIView.as_view(),
        name="sales-return-complete",
    ),

    path(
        "returns/create/",
        SalesReturnCreateAPIView.as_view(),
        name="sales-return-create",
    ),

    path(
        "returns/",
        SalesReturnListAPIView.as_view(),
        name="sales-return-list",
    ),

    path(
        "commission-settlements/",
        CommissionSettlementAPIView.as_view(),
        name="commission-settlements",
    ),

    path(
        "salesperson-performance/",
        SalespersonPerformanceAPIView.as_view(),
        name="salesperson-performance",
    ),

    path(
        "",
        SaleCreateAPIView.as_view(),
        name="sale-create",
    ),

    path(
        "<int:sale_id>/items/",
        SaleItemCreateAPIView.as_view(),
        name="sale-item-create",
    ),

    path(
        "<int:sale_id>/checkout/",
        SaleCheckoutAPIView.as_view(),
        name="sale-checkout",
    ),

    path(
        "<int:sale_id>/receipt/",
        SaleReceiptAPIView.as_view(),
        name="sale-receipt",
    ),

    path(
        "<int:sale_id>/refund/",
        SaleRefundAPIView.as_view(),
        name="sale-refund",
    ),
]
