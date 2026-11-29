from django.urls import path

from .views import (
    AccountListAPIView,
    BalanceSheetAPIView,
    CreateDefaultAccountsAPIView,
    GeneralLedgerAPIView,
    JournalEntryDetailAPIView,
    JournalEntryListCreateAPIView,
    PostJournalEntryAPIView,
    ReverseJournalEntryAPIView,
    ProfitAndLossAPIView,
    TrialBalanceAPIView,
    AccountsReceivableAPIView,
    AccountsPayableAPIView,
    CashFlowAPIView,
    VATReportAPIView,
    AccountingResourceAPIView, AccountingPeriodActionAPIView, BankStatementImportAPIView, AccountingPolicyAPIView, BranchProfitLossAPIView, FinancialYearActionAPIView, DepreciationRunAPIView,
)


urlpatterns = [
    path("operations/<str:resource>/", AccountingResourceAPIView.as_view()),
    path("operations/periods/<int:period_id>/action/", AccountingPeriodActionAPIView.as_view()),
    path("operations/bank-accounts/<int:bank_account_id>/statements/", BankStatementImportAPIView.as_view()),
    path("operations/policy/", AccountingPolicyAPIView.as_view()),
    path("reports/profit-loss-by-branch/", BranchProfitLossAPIView.as_view()),
    path("operations/financial-years/<int:year_id>/action/", FinancialYearActionAPIView.as_view()),
    path("operations/depreciation/run/", DepreciationRunAPIView.as_view()),
    path("accounts/", AccountListAPIView.as_view(), name="account-list"),
    path(
        "accounts/create-defaults/",
        CreateDefaultAccountsAPIView.as_view(),
        name="account-create-defaults",
    ),
    path("journals/", JournalEntryListCreateAPIView.as_view(), name="journal-list-create"),
    path("journals/<int:entry_id>/", JournalEntryDetailAPIView.as_view(), name="journal-detail"),
    path("journals/<int:entry_id>/post/", PostJournalEntryAPIView.as_view(), name="journal-post"),
    path("journals/<int:entry_id>/reverse/", ReverseJournalEntryAPIView.as_view(), name="journal-reverse"),
    path("reports/general-ledger/<int:account_id>/", GeneralLedgerAPIView.as_view(), name="general-ledger"),
    path("reports/trial-balance/", TrialBalanceAPIView.as_view(), name="trial-balance"),
    path("reports/profit-loss/", ProfitAndLossAPIView.as_view(), name="profit-loss"),
    path("reports/balance-sheet/", BalanceSheetAPIView.as_view(), name="balance-sheet"),
    path("reports/accounts-receivable/", AccountsReceivableAPIView.as_view(), name="accounts-receivable"),
    path("reports/accounts-payable/", AccountsPayableAPIView.as_view(), name="accounts-payable"),
    path("reports/cash-flow/", CashFlowAPIView.as_view(), name="cash-flow"),
    path("reports/vat/", VATReportAPIView.as_view(), name="vat-report"),
]
