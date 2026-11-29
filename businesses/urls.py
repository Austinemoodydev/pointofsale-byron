from django.urls import path

from .views import BusinessConfigurationAPIView, BusinessBranchListAPIView


urlpatterns = [
    path("settings/", BusinessConfigurationAPIView.as_view(), name="business-settings"),
    path("branches/", BusinessBranchListAPIView.as_view(), name="business-branches"),
]
