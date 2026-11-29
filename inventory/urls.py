from django.urls import path

from .views import (
    POSBulkStockAPIView,
    POSStockAvailabilityAPIView,
    WarehouseListCreateAPIView,
    WarehouseDetailAPIView,
    InventoryStockListAPIView,
    InventoryAdjustmentAPIView,
    StockBatchListCreateAPIView,
    StockBatchDetailAPIView,
    StockTransferListCreateAPIView,
    StockTransferActionAPIView,
    StockCountListCreateAPIView,
    StockCountActionAPIView,
    InventoryResourceAPIView,
    InventoryResourceActionAPIView,
    InventoryInsightsAPIView,
)


urlpatterns = [
    path("warehouses/", WarehouseListCreateAPIView.as_view(), name="warehouse-list-create"),
    path("warehouses/<int:pk>/", WarehouseDetailAPIView.as_view(), name="warehouse-detail"),
    path("stock/", InventoryStockListAPIView.as_view(), name="inventory-stock-list"),
    path("adjustments/", InventoryAdjustmentAPIView.as_view(), name="inventory-adjustment"),
    path("batches/", StockBatchListCreateAPIView.as_view(), name="stock-batch-list-create"),
    path("batches/<int:pk>/", StockBatchDetailAPIView.as_view(), name="stock-batch-detail"),
    path("transfers/", StockTransferListCreateAPIView.as_view(), name="stock-transfer-list-create"),
    path("transfers/<int:pk>/<str:action>/", StockTransferActionAPIView.as_view(), name="stock-transfer-action"),
    path("counts/", StockCountListCreateAPIView.as_view(), name="stock-count-list-create"),
    path("counts/<int:pk>/<str:action>/", StockCountActionAPIView.as_view(), name="stock-count-action"),
    path("operations/<str:resource>/", InventoryResourceAPIView.as_view(), name="inventory-resource"),
    path("operations/<str:resource>/<int:pk>/<str:action>/", InventoryResourceActionAPIView.as_view(), name="inventory-resource-action"),
    path("insights/", InventoryInsightsAPIView.as_view(), name="inventory-insights"),
    path(
        "availability/",
        POSStockAvailabilityAPIView.as_view(),
        name="pos-stock-availability",
    ),

    path(
        "bulk/",
        POSBulkStockAPIView.as_view(),
        name="pos-stock-bulk",
    ),
]
