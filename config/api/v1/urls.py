from django.urls import include, path

from accounts.views import (
    BusinessOnboardingView,
    CurrentUserView,
    RegisterView,
    SalespersonListView,
    OnboardingReadinessAPIView,
    StaffListCreateAPIView,
    PhoneOTPRequestAPIView,
    PhoneOTPVerifyAPIView,
    PhoneLoginLookupAPIView,
    PhoneOTPRequestAPIView,
    PhoneOTPVerifyAPIView,
    PhoneLoginLookupAPIView,
    PermissionCatalogueAPIView,
    StaffDetailAPIView,
    StaffPasswordResetAPIView,
    StaffSessionsAPIView,
    StaffAuditAPIView,
)
from rest_framework_simplejwt.views import (
    TokenRefreshView,
)
from rest_framework_simplejwt.views import TokenObtainPairView
from accounts.tokens import SessionTokenObtainPairSerializer
from controlplane.views import (
    TenantBillingCallbackAPIView,
    TenantBillingSTKAPIView,
    TenantBillingStatusAPIView,
)


class SessionTokenObtainPairView(TokenObtainPairView):
    serializer_class = SessionTokenObtainPairSerializer


urlpatterns = [
    path("platform/", include("controlplane.urls")),
    path("billing/status/", TenantBillingStatusAPIView.as_view(), name="billing-status"),
    path("billing/stk/", TenantBillingSTKAPIView.as_view(), name="billing-stk"),
    path("billing/mpesa/callback/<str:token>/", TenantBillingCallbackAPIView.as_view(), name="billing-mpesa-callback"),
    path("business/", include("businesses.urls")),
    path(
        "auth/onboard-business/",
        BusinessOnboardingView.as_view(),
        name="business_onboarding",
    ),
    path(
        "auth/phone/lookup/",
        PhoneLoginLookupAPIView.as_view(),
        name="phone_login_lookup",
    ),
    path(
        "auth/phone/request-otp/",
        PhoneOTPRequestAPIView.as_view(),
        name="phone_otp_request",
    ),
    path(
        "auth/phone/verify-otp/",
        PhoneOTPVerifyAPIView.as_view(),
        name="phone_otp_verify",
    ),
    path(
        "auth/login/",
        SessionTokenObtainPairView.as_view(),
        name="login",
    ),

    path(
        "auth/refresh/",
        TokenRefreshView.as_view(),
        name="token_refresh",
    ),

    path(
        "auth/me/",
        CurrentUserView.as_view(),
        name="current_user",
    ),
    path(
        "auth/register/",
        RegisterView.as_view(),
        name="register",
    ),
    path(
        "auth/salespersons/",
        SalespersonListView.as_view(),
        name="salesperson_list",
    ),
    path("onboarding/readiness/", OnboardingReadinessAPIView.as_view(), name="onboarding_readiness"),
    path("staff/", StaffListCreateAPIView.as_view(), name="staff_list_create"),
    path("staff/permissions/", PermissionCatalogueAPIView.as_view(), name="staff_permissions"),
    path("staff/<int:pk>/", StaffDetailAPIView.as_view(), name="staff_detail"),
    path("staff/<int:pk>/password/", StaffPasswordResetAPIView.as_view(), name="staff_password"),
    path("staff/<int:pk>/sessions/", StaffSessionsAPIView.as_view(), name="staff_sessions"),
    path("staff/<int:pk>/audit/", StaffAuditAPIView.as_view(), name="staff_audit"),
]
