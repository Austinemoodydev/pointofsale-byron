from django.urls import path
from .views import DashboardAPIView, PlatformAuditAPIView, PlatformUserActionAPIView, PlatformUserListAPIView, TenantDetailAPIView, TenantListAPIView, TenantStatusAPIView

urlpatterns = [
    path("dashboard/", DashboardAPIView.as_view()),
    path("tenants/", TenantListAPIView.as_view()),
    path("tenants/<int:pk>/", TenantDetailAPIView.as_view()),
    path("tenants/<int:pk>/status/", TenantStatusAPIView.as_view()),
    path("users/", PlatformUserListAPIView.as_view()),
    path("users/<int:pk>/action/", PlatformUserActionAPIView.as_view()),
    path("audit/", PlatformAuditAPIView.as_view()),
]
