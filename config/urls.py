from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from core.views import health_live, health_ready


urlpatterns = [
    path("health/live/", health_live, name="health-live"),
    path("health/ready/", health_ready, name="health-ready"),
    path("admin/", admin.site.urls),
    path("api/", include("config.api.urls")),

path(
    "api/v1/products/",
    include("products.urls"),
),
    path("api/v1/customers/", include("customers.urls")),

    path(
        "api/v1/suppliers/",
        include("suppliers.urls"),
    ),

    path(
        "api/v1/accounting/",
        include("accounting.urls"),
    ),
    path("api/v1/reports/", include("reports.urls")),


    path("api/v1/hr/", include("hr.urls")),
    path("api/v1/compliance/", include("compliance.urls")),

    path(
        "api/v1/sales/",
        include("sales.urls")
    ),
    path(
        "api/v1/pos-sales/",
        include("sales.api.urls"),
    ),

    path(
    "api/v1/inventory/",
    include("inventory.urls"),
),




]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
