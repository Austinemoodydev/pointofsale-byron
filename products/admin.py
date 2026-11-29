from django.contrib import admin

from .models import Category, Brand, Unit, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "business",
        "is_active",
        "created_at",
    )

    list_filter = (
        "business",
        "is_active",
    )

    search_fields = (
        "name",
        "business__name",
    )


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "business",
        "is_active",
        "created_at",
    )

    list_filter = (
        "business",
        "is_active",
    )

    search_fields = (
        "name",
        "business__name",
    )


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "abbreviation",
        "business",
        "is_active",
        "created_at",
    )

    list_filter = (
        "business",
        "is_active",
    )

    search_fields = (
        "name",
        "abbreviation",
        "business__name",
    )


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "sku",
        "barcode",
        "business",
        "category",
        "brand",
        "unit",
        "selling_price",
        "track_stock",
        "is_active",
    )

    list_filter = (
        "business",
        "category",
        "brand",
        "unit",
        "track_stock",
        "is_active",
    )

    search_fields = (
        "name",
        "sku",
        "barcode",
        "business__name",
    )

    list_per_page = 25