from django.contrib import admin

from .models import (
    MpesaConfiguration,
    Sale,
    SaleItem,
    SalePayment,
)


@admin.register(MpesaConfiguration)
class MpesaConfigurationAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "business",
        "branch",
        "account_type",
        "shortcode",
        "environment",
        "is_default",
        "is_active",
    ]
    list_filter = [
        "environment",
        "account_type",
        "is_active",
        "is_default",
    ]
    search_fields = [
        "name",
        "shortcode",
        "business__name",
    ]
    readonly_fields = [
        "callback_token",
        "created_at",
        "updated_at",
    ]


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):

    list_display = (
        "sale_number",
        "business",
        "branch",
        "cashier",
        "status",
        "total",
        "created_at",
    )

    list_filter = (
        "status",
        "business",
        "branch",
    )

    search_fields = (
        "sale_number",
        "cashier__username",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )


@admin.register(SaleItem)
class SaleItemAdmin(admin.ModelAdmin):

    list_display = (
        "sale",
        "product",
        "quantity",
        "unit_price",
        "line_total",
    )

    search_fields = (
        "sale__sale_number",
        "product__name",
    )


@admin.register(SalePayment)
class SalePaymentAdmin(admin.ModelAdmin):

    list_display = (
        "sale",
        "amount",
        "payment_method",
        "reference",
        "created_at",
    )

    list_filter = (
        "payment_method",
    )

    search_fields = (
        "sale__sale_number",
        "reference",
    )
