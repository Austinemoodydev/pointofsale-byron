from django.urls import path

from .views import (
    PurchaseDetailAPIView,
    PurchaseListCreateAPIView,
    PurchaseReturnListCreateAPIView,
    CompletePurchaseReturnAPIView,
    ReceivePurchaseAPIView,
    SupplierDetailAPIView,
    SupplierListCreateAPIView,
    SupplierPaymentListCreateAPIView,
    SupplierRefundCreateAPIView,
    SupplierStatementAPIView,
    GoodsReceiptListCreateAPIView,
    ProcurementInsightsAPIView,
    ProcurementResourceAPIView,
    PurchaseApproveAPIView,
    PurchaseDocumentAPIView,
    PurchaseRequestListCreateAPIView,
    ReorderToPurchaseAPIView,
    SupplierInvoiceApproveAPIView,
    SupplierInvoiceListCreateAPIView,
    SupplierPaymentAllocationAPIView,
)


urlpatterns = [
    path(
        "",
        SupplierListCreateAPIView.as_view(),
        name="supplier-list-create",
    ),
    path("purchase-requests/", PurchaseRequestListCreateAPIView.as_view(), name="purchase-request-list-create"),
    path("purchases/<int:purchase_id>/approve/", PurchaseApproveAPIView.as_view(), name="purchase-approve"),
    path("purchases/<int:purchase_id>/grns/", GoodsReceiptListCreateAPIView.as_view(), name="goods-receipt-list-create"),
    path("purchases/<int:purchase_id>/document/", PurchaseDocumentAPIView.as_view(), name="purchase-document"),
    path("supplier-invoices/", SupplierInvoiceListCreateAPIView.as_view(), name="supplier-invoice-list-create"),
    path("supplier-invoices/<int:invoice_id>/approve/", SupplierInvoiceApproveAPIView.as_view(), name="supplier-invoice-approve"),
    path("payments/<int:payment_id>/allocate/", SupplierPaymentAllocationAPIView.as_view(), name="supplier-payment-allocate"),
    path("procurement/insights/", ProcurementInsightsAPIView.as_view(), name="procurement-insights"),
    path("procurement/reorder-to-po/", ReorderToPurchaseAPIView.as_view(), name="reorder-to-purchase"),
    path("procurement/<str:resource>/", ProcurementResourceAPIView.as_view(), name="procurement-resource"),
    path(
        "purchases/",
        PurchaseListCreateAPIView.as_view(),
        name="purchase-list-create",
    ),
    path(
        "purchases/<int:purchase_id>/",
        PurchaseDetailAPIView.as_view(),
        name="purchase-detail",
    ),
    path(
        "purchases/<int:purchase_id>/receive/",
        ReceivePurchaseAPIView.as_view(),
        name="purchase-receive",
    ),
    path("purchase-returns/", PurchaseReturnListCreateAPIView.as_view(), name="purchase-return-list-create"),
    path("purchase-returns/<int:return_id>/complete/", CompletePurchaseReturnAPIView.as_view(), name="purchase-return-complete"),
    path("purchase-returns/<int:return_id>/refunds/", SupplierRefundCreateAPIView.as_view(), name="supplier-refund-create"),
    path(
        "<int:supplier_id>/payments/",
        SupplierPaymentListCreateAPIView.as_view(),
        name="supplier-payments",
    ),
    path(
        "<int:supplier_id>/statement/",
        SupplierStatementAPIView.as_view(),
        name="supplier-statement",
    ),
    path(
        "<int:supplier_id>/",
        SupplierDetailAPIView.as_view(),
        name="supplier-detail",
    ),
]
