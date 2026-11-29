from django.contrib import admin

from .models import Business, Branch


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "phone",
        "town",
        "county",
        "country",
        "is_active",
        "created_at",
    )

    search_fields = (
        "name",
        "trading_name",
        "phone",
        "kra_pin",
    )

    list_filter = (
        "is_active",
        "country",
    )


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "business",
        "town",
        "is_main",
        "is_active",
    )

    search_fields = (
        "name",
        "business__name",
        "town",
    )

    list_filter = (
        "is_main",
        "is_active",
    )