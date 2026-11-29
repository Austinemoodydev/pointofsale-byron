from django.urls import path
from .views import CustomerAgingSummaryAPIView, CustomerCreditOverrideAPIView, CustomerCreditReminderAPIView, CustomerDebtHistoryAPIView, CustomerDebtRepaymentAPIView, CustomerDetailAPIView, CustomerListCreateAPIView, CustomerSalesHistoryAPIView, QuickCustomerCreateAPIView, CustomerExportAPIView, CustomerImportAPIView, CustomerImportTemplateAPIView, CRMDashboardAPIView

from .views import (
    CustomerActivityAPIView,
    CustomerActivityDetailAPIView,
    CustomerCommunicationAPIView,
    CustomerSegmentListCreateAPIView,
    CustomerSegmentDetailAPIView,
    CustomerLoyaltyAPIView,
    CustomerLoyaltyAdjustmentAPIView,
    LoyaltyProgramSettingsAPIView,
    LoyaltyCampaignListCreateAPIView,
    LoyaltyCampaignDetailAPIView,
    CustomerQuotationListCreateAPIView,
    CustomerQuotationDetailAPIView,
    CustomerQuotationConvertAPIView,
    CustomerCRMOverviewAPIView,
)

urlpatterns = [
    path("dashboard/", CRMDashboardAPIView.as_view(), name="crm-dashboard"),
    path("export/", CustomerExportAPIView.as_view(), name="customer-export"),
    path("import/", CustomerImportAPIView.as_view(), name="customer-import"),
    path("import-template/", CustomerImportTemplateAPIView.as_view(), name="customer-import-template"),
    path(
        "loyalty/settings/",
        LoyaltyProgramSettingsAPIView.as_view(),
        name="customer-loyalty-settings",
    ),
    path("loyalty/campaigns/", LoyaltyCampaignListCreateAPIView.as_view(), name="loyalty-campaign-list-create"),
    path("loyalty/campaigns/<int:campaign_id>/", LoyaltyCampaignDetailAPIView.as_view(), name="loyalty-campaign-detail"),
    path("segments/", CustomerSegmentListCreateAPIView.as_view(), name="customer-segment-list-create"),
    path("segments/<int:segment_id>/", CustomerSegmentDetailAPIView.as_view(), name="customer-segment-detail"),

    path("quotations/", CustomerQuotationListCreateAPIView.as_view(), name="customer-quotation-list-create"),
    path("quotations/<int:quotation_id>/", CustomerQuotationDetailAPIView.as_view(), name="customer-quotation-detail"),
    path("quotations/<int:quotation_id>/convert/", CustomerQuotationConvertAPIView.as_view(), name="customer-quotation-convert"),

    path("<int:customer_id>/activities/", CustomerActivityAPIView.as_view(), name="customer-activities"),
    path("<int:customer_id>/activities/<int:activity_id>/", CustomerActivityDetailAPIView.as_view(), name="customer-activity-detail"),
    path("<int:customer_id>/communicate/", CustomerCommunicationAPIView.as_view(), name="customer-communicate"),
    path("<int:customer_id>/loyalty/", CustomerLoyaltyAPIView.as_view(), name="customer-loyalty"),
    path("<int:customer_id>/loyalty/adjust/", CustomerLoyaltyAdjustmentAPIView.as_view(), name="customer-loyalty-adjust"),
    path("<int:customer_id>/crm-overview/", CustomerCRMOverviewAPIView.as_view(), name="customer-crm-overview"),
    path("", CustomerListCreateAPIView.as_view(), name="customer-list-create"),
    path("quick-create/", QuickCustomerCreateAPIView.as_view(), name="customer-quick-create"),
    path("aging-summary/", CustomerAgingSummaryAPIView.as_view(), name="customer-aging-summary"),
    path("<int:customer_id>/", CustomerDetailAPIView.as_view(), name="customer-detail"),
    path("<int:customer_id>/sales/", CustomerSalesHistoryAPIView.as_view(), name="customer-sales-history"),
    path("<int:customer_id>/repay/", CustomerDebtRepaymentAPIView.as_view(), name="customer-debt-repayment"),
    path("<int:customer_id>/debt-history/", CustomerDebtHistoryAPIView.as_view(), name="customer-debt-history"),
    path("<int:customer_id>/credit-reminders/", CustomerCreditReminderAPIView.as_view(), name="customer-credit-reminders"),
    path("<int:customer_id>/credit-override/", CustomerCreditOverrideAPIView.as_view(), name="customer-credit-override"),
]

