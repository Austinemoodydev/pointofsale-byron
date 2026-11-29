from django.contrib import admin

from .models import Stock, StockTransaction


@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):

    list_display = (
        "product",
        "branch",
        "business",
        "quantity",
        "minimum_quantity",
        "maximum_quantity",
        "updated_at",
    )

    list_filter = (
        "business",
        "branch",
    )

    search_fields = (
        "product__name",
        "product__sku",
        "product__barcode",
        "branch__name",
        "business__name",
    )
@admin.register(StockTransaction)
class StockTransactionAdmin(admin.ModelAdmin):

    list_display = (
        "product",
        "branch",
        "business",
        "transaction_type",
        "quantity",
        "reference",
        "created_by",
        "created_at",
    )

    list_filter = (
        "business",
        "branch",
        "transaction_type",
    )

    search_fields = (
        "product__name",
        "product__sku",
        "product__barcode",
        "branch__name",
        "business__name",
        "created_by__username",
    )

    list_per_page = 25