from django.contrib import admin

from .models import (
    Supplier,
    Purchase,
    PurchaseItem,
    SupplierPayment,
)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "business",
        "phone",
        "email",
        "tax_number",
        "is_active",
        "created_at",
    )

    list_filter = (
        "business",
        "is_active",
    )

    search_fields = (
        "name",
        "phone",
        "email",
        "tax_number",
        "business__name",
    )



list_per_page = 25

@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):

    list_display = (
        "purchase_number",
        "supplier",
        "branch",
        "status",
        "payment_status",
        "total_amount",
        "purchase_date",
    )

    list_filter = (
        "business",
        "branch",
        "status",
        "payment_status",
        "payment_method",
    )

    search_fields = (
        "purchase_number",
        "supplier__name",
    )

    readonly_fields = (
        "purchase_date",
        "updated_at",
    )

    list_per_page = 25


@admin.register(PurchaseItem)
class PurchaseItemAdmin(admin.ModelAdmin):

    list_display = (
        "purchase",
        "product",
        "quantity",
        "cost_price",
        "total_amount",
    )

    list_filter = (
        "product",
    )

    search_fields = (
        "product__name",
        "product__sku",
        "purchase__purchase_number",
    )

    list_per_page = 50

@admin.register(SupplierPayment)
class SupplierPaymentAdmin(admin.ModelAdmin):

    list_display = (
        "supplier",
        "purchase",
        "branch",
        "amount",
        "payment_method",
        "reference",
        "payment_date",
    )

    list_filter = (
        "business",
        "branch",
        "payment_method",
    )

    search_fields = (
        "supplier__name",
        "purchase__purchase_number",
        "reference",
    )

    readonly_fields = (
        "payment_date",
    )

    list_per_page = 50 