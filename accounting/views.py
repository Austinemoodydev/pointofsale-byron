from datetime import date, timedelta
import calendar, csv
from decimal import Decimal
from io import TextIOWrapper

from businesses.models import Branch
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import Account, AccountingAuditLog, AccountingDocument, AccountingPeriod, BankAccount, BankStatementTransaction, Budget, CostCentre, FinancialYear, FixedAsset, InventoryValuationPolicy, JournalEntry
from .serializers import AccountSerializer, AccountingAuditLogSerializer, AccountingDocumentSerializer, AccountingPeriodSerializer, BankAccountSerializer, BankStatementTransactionSerializer, BudgetSerializer, CostCentreSerializer, FinancialYearSerializer, FixedAssetSerializer, InventoryValuationPolicySerializer, JournalEntrySerializer
from .services import (
    create_default_chart_of_accounts,
    create_journal_entry,
    get_balance_sheet,
    get_general_ledger,
    get_profit_and_loss,
    get_trial_balance,
    post_journal_entry,
    reverse_journal_entry,
    get_accounts_receivable_report,
    get_accounts_payable_report,
    get_cash_flow_statement,
    get_vat_report,
)


MANAGER_ROLES = {"owner", "manager"}

RESOURCE_MAP={"financial-years":(FinancialYear,FinancialYearSerializer),"periods":(AccountingPeriod,AccountingPeriodSerializer),"cost-centres":(CostCentre,CostCentreSerializer),"bank-accounts":(BankAccount,BankAccountSerializer),"budgets":(Budget,BudgetSerializer),"fixed-assets":(FixedAsset,FixedAssetSerializer),"documents":(AccountingDocument,AccountingDocumentSerializer),"audit":(AccountingAuditLog,AccountingAuditLogSerializer)}
class AccountingResourceAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,resource):
        if resource not in RESOURCE_MAP:return Response(status=404)
        model,serializer=RESOURCE_MAP[resource]; qs=model.objects.filter(business=request.user.business)
        return Response(serializer(qs[:500],many=True).data)
    def post(self,request,resource):
        if request.user.role not in MANAGER_ROLES:return Response({"detail":"Manager permission required."},status=403)
        if resource not in RESOURCE_MAP:return Response(status=404)
        model,serializer_class=RESOURCE_MAP[resource]; serializer=serializer_class(data=request.data);serializer.is_valid(raise_exception=True)
        extras={"business":request.user.business}
        if model is AccountingDocument:extras.update(branch=request.user.branch,created_by=request.user)
        instance=serializer.save(**extras);AccountingAuditLog.objects.create(business=request.user.business,actor=request.user,action="created",object_type=resource,object_id=str(instance.pk),details={});return Response(serializer_class(instance).data,status=201)

class AccountingPeriodActionAPIView(APIView):
    permission_classes=[IsAuthenticated]
    @transaction.atomic
    def post(self,request,period_id):
        if request.user.role not in MANAGER_ROLES:return Response({"detail":"Manager permission required."},status=403)
        period=AccountingPeriod.objects.select_for_update().filter(id=period_id,business=request.user.business).first()
        if not period:return Response({"detail":"Period not found."},status=404)
        action=request.data.get("action")
        if action=="reopen" and request.user.role!="owner":return Response({"detail":"Only the owner can reopen a period."},status=403)
        if action not in {"lock","close","reopen"}:return Response({"detail":"Invalid period action."},status=400)
        period.status={"lock":"locked","close":"closed","reopen":"open"}[action];period.locked_by=request.user if action!="reopen" else None;period.locked_at=timezone.now() if action!="reopen" else None;period.closed_at=timezone.now() if action=="close" else None;period.save()
        AccountingAuditLog.objects.create(business=request.user.business,actor=request.user,action=f"period_{action}",object_type="period",object_id=str(period.id),details={"name":period.name})
        return Response(AccountingPeriodSerializer(period).data)

class BankStatementImportAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request,bank_account_id):return Response(BankStatementTransactionSerializer(BankStatementTransaction.objects.filter(bank_account_id=bank_account_id,bank_account__business=request.user.business)[:500],many=True).data)
    @transaction.atomic
    def post(self,request,bank_account_id):
        account=BankAccount.objects.filter(id=bank_account_id,business=request.user.business).first();uploaded=request.FILES.get("file")
        if not account or not uploaded:return Response({"detail":"Bank account and CSV file are required."},status=400)
        rows=[]
        for row in csv.DictReader(TextIOWrapper(uploaded.file,encoding="utf-8-sig")):
            txn=BankStatementTransaction.objects.create(bank_account=account,transaction_date=date.fromisoformat(row["date"]),reference=row["reference"],description=row.get("description",""),amount=Decimal(row["amount"]))
            journal=JournalEntry.objects.filter(business=request.user.business,status="posted",source_reference__iexact=txn.reference).first()
            if journal:txn.matched_journal=journal;txn.status="matched";txn.save(update_fields=["matched_journal","status"])
            rows.append(txn)
        return Response(BankStatementTransactionSerializer(rows,many=True).data,status=201)

class AccountingPolicyAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        policy,_=InventoryValuationPolicy.objects.get_or_create(business=request.user.business,defaults={"effective_date":timezone.localdate()});return Response(InventoryValuationPolicySerializer(policy).data)
    def put(self,request):
        if request.user.role not in MANAGER_ROLES:return Response({"detail":"Manager permission required."},status=403)
        policy,_=InventoryValuationPolicy.objects.get_or_create(business=request.user.business,defaults={"effective_date":timezone.localdate()});serializer=InventoryValuationPolicySerializer(policy,data=request.data,partial=True);serializer.is_valid(raise_exception=True);serializer.save();return Response(serializer.data)

class BranchProfitLossAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        branches=Branch.objects.filter(business=request.user.business);return Response({"consolidated":get_profit_and_loss(business=request.user.business,date_from=parse_report_date(request.query_params.get("date_from"),"date_from"),date_to=parse_report_date(request.query_params.get("date_to"),"date_to")),"branches":[{"branch_id":b.id,"branch_name":b.name,"report":get_profit_and_loss(business=request.user.business,branch=b,date_from=parse_report_date(request.query_params.get("date_from"),"date_from"),date_to=parse_report_date(request.query_params.get("date_to"),"date_to"))} for b in branches]})

class FinancialYearActionAPIView(APIView):
    permission_classes=[IsAuthenticated]
    @transaction.atomic
    def post(self,request,year_id):
        if request.user.role!="owner":return Response({"detail":"Only the owner can close a financial year."},status=403)
        year=FinancialYear.objects.select_for_update().filter(id=year_id,business=request.user.business,status="open").first()
        if not year:return Response({"detail":"Open financial year not found."},status=404)
        action=request.data.get("action")
        if action=="generate_periods":
            cursor=year.start_date;created=[]
            while cursor<=year.end_date:
                end=date(cursor.year,cursor.month,calendar.monthrange(cursor.year,cursor.month)[1]);end=min(end,year.end_date)
                period,_=AccountingPeriod.objects.get_or_create(business=request.user.business,financial_year=year,start_date=cursor,end_date=end,defaults={"name":cursor.strftime("%B %Y")});created.append(period);cursor=end.replace(day=1)+timedelta(days=32);cursor=cursor.replace(day=1)
            return Response(AccountingPeriodSerializer(created,many=True).data)
        if action!="close":return Response({"detail":"Invalid action."},status=400)
        if year.periods.exclude(status="closed").exclude(end_date=year.end_date).exists():return Response({"detail":"Close all earlier accounting periods first."},status=400)
        report=get_profit_and_loss(business=request.user.business,date_from=year.start_date,date_to=year.end_date);lines=[]
        for row in report["revenue"]["accounts"]:lines.append({"account_id":row["account_id"],"debit":row["amount"],"credit":"0"})
        for row in report["expenses"]["accounts"]:lines.append({"account_id":row["account_id"],"debit":"0","credit":row["amount"]})
        net=Decimal(report["net_profit"]);retained=Account.objects.get(business=request.user.business,code="3100")
        if net != 0:lines.append({"account_id":retained.id,"debit":str(abs(net)) if net<0 else "0","credit":str(net) if net>=0 else "0"})
        if lines:create_journal_entry(business=request.user.business,branch=request.user.branch,lines=lines,created_by=request.user,entry_date=year.end_date,description=f"Year-end close {year.name}",source_type="adjustment",source_reference=f"YEAR-CLOSE-{year.id}",auto_post=True)
        year.periods.update(status="closed",closed_at=timezone.now(),locked_by=request.user,locked_at=timezone.now());year.status="closed";year.save(update_fields=["status"]);AccountingAuditLog.objects.create(business=request.user.business,actor=request.user,action="financial_year_closed",object_type="financial_year",object_id=str(year.id),details={"net_profit":str(net)});return Response(FinancialYearSerializer(year).data)

class DepreciationRunAPIView(APIView):
    permission_classes=[IsAuthenticated]
    @transaction.atomic
    def post(self,request):
        if request.user.role not in MANAGER_ROLES:return Response({"detail":"Manager permission required."},status=403)
        run_date=parse_report_date(request.data.get("date"),"date") or timezone.localdate();expense=Account.objects.get(business=request.user.business,code="5300");accumulated=Account.objects.get(business=request.user.business,code="1310");posted=[]
        for asset in FixedAsset.objects.select_for_update().filter(business=request.user.business,status="active"):
            monthly=((asset.cost-asset.residual_value)/asset.useful_life_months).quantize(Decimal("0.01"));amount=min(monthly,max(asset.cost-asset.residual_value-asset.accumulated_depreciation,Decimal("0")))
            if amount<=0:continue
            entry=create_journal_entry(business=request.user.business,branch=asset.branch,created_by=request.user,entry_date=run_date,description=f"Depreciation {asset.asset_code}",source_type="expense",source_reference=f"DEPR-{asset.id}-{run_date:%Y%m}",lines=[{"account_id":expense.id,"debit":amount,"credit":0},{"account_id":accumulated.id,"debit":0,"credit":amount}],auto_post=True);asset.accumulated_depreciation+=amount;asset.save(update_fields=["accumulated_depreciation"]);posted.append(entry.id)
        return Response({"posted_journals":posted,"asset_count":len(posted)})

class AccountsReceivableAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return Response(get_accounts_receivable_report(business=request.user.business, branch=report_branch(request), as_of_date=parse_report_date(request.query_params.get("as_of_date"), "as_of_date")))

class AccountsPayableAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return Response(get_accounts_payable_report(business=request.user.business, branch=report_branch(request), as_of_date=parse_report_date(request.query_params.get("as_of_date"), "as_of_date")))

class CashFlowAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return Response(get_cash_flow_statement(business=request.user.business, branch=report_branch(request), date_from=parse_report_date(request.query_params.get("date_from"), "date_from"), date_to=parse_report_date(request.query_params.get("date_to"), "date_to")))

class VATReportAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return Response(get_vat_report(business=request.user.business, branch=report_branch(request), date_from=parse_report_date(request.query_params.get("date_from"), "date_from"), date_to=parse_report_date(request.query_params.get("date_to"), "date_to")))


def parse_report_date(value, field_name):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError({field_name: "Use YYYY-MM-DD format."})


def report_branch(request):
    branch_id = request.query_params.get("branch_id")
    if request.user.branch_id:
        if branch_id and str(request.user.branch_id) != str(branch_id):
            raise ValidationError({"branch_id": "You cannot access another branch."})
        return request.user.branch
    if branch_id:
        branch = Branch.objects.filter(
            id=branch_id,
            business_id=request.user.business_id,
        ).first()
        if not branch:
            raise ValidationError({"branch_id": "Invalid branch."})
        return branch
    return None


class AccountListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        accounts = Account.objects.filter(
            business_id=request.user.business_id,
        ).select_related("parent")
        return Response(AccountSerializer(accounts, many=True).data)


class CreateDefaultAccountsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role not in MANAGER_ROLES:
            return Response(
                {"detail": "Only an owner or manager can create the chart of accounts."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not request.user.business_id:
            return Response(
                {"detail": "Your account requires a business."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        accounts = create_default_chart_of_accounts(
            business=request.user.business,
        )
        return Response(AccountSerializer(accounts, many=True).data)


class JournalEntryListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        entries = JournalEntry.objects.filter(business_id=request.user.business_id).select_related("created_by", "posted_by", "branch").prefetch_related("lines__account")
        if request.user.branch_id:
            entries = entries.filter(branch_id=request.user.branch_id)
        if entry_status := request.query_params.get("status"):
            entries = entries.filter(status=entry_status)
        if source_type := request.query_params.get("source_type"):
            entries = entries.filter(source_type=source_type)
        return Response(JournalEntrySerializer(entries, many=True).data)

    def post(self, request):
        if request.user.role not in MANAGER_ROLES:
            return Response({"detail": "Only an owner or manager can create journal entries."}, status=status.HTTP_403_FORBIDDEN)
        if not request.user.business_id:
            raise ValidationError({"business": "Your account requires a business."})
        if not request.user.branch_id:
            raise ValidationError({"branch": "Your account requires a branch."})
        try:
            entry = create_journal_entry(business=request.user.business, branch=request.user.branch, created_by=request.user, entry_date=request.data.get("entry_date"), description=request.data.get("description"), source_type=request.data.get("source_type") or "manual", source_reference=request.data.get("source_reference"), lines=request.data.get("lines") or [])
        except (DjangoValidationError, KeyError, ValueError, TypeError) as exc:
            detail = exc.messages[0] if isinstance(exc, DjangoValidationError) and exc.messages else "Invalid journal entry data."
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
        entry = JournalEntry.objects.select_related("created_by", "posted_by").prefetch_related("lines__account").get(pk=entry.pk)
        return Response(JournalEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class JournalEntryDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, entry_id):
        entries = JournalEntry.objects.filter(id=entry_id, business_id=request.user.business_id).select_related("created_by", "posted_by", "branch").prefetch_related("lines__account")
        if request.user.branch_id:
            entries = entries.filter(branch_id=request.user.branch_id)
        entry = entries.first()
        if not entry:
            return Response({"detail": "Journal entry not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(JournalEntrySerializer(entry).data)


class PostJournalEntryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, entry_id):
        if request.user.role not in MANAGER_ROLES:
            return Response({"detail": "Only an owner or manager can post journal entries."}, status=status.HTTP_403_FORBIDDEN)
        entry = JournalEntry.objects.filter(id=entry_id, business_id=request.user.business_id).first()
        if not entry:
            return Response({"detail": "Journal entry not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.branch_id and entry.branch_id != request.user.branch_id:
            return Response({"detail": "Journal entry belongs to another branch."}, status=status.HTTP_403_FORBIDDEN)
        try:
            entry = post_journal_entry(entry=entry, posted_by=request.user)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        entry = JournalEntry.objects.select_related("created_by", "posted_by").prefetch_related("lines__account").get(pk=entry.pk)
        return Response(JournalEntrySerializer(entry).data)


class ReverseJournalEntryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, entry_id):
        if request.user.role not in MANAGER_ROLES:
            return Response({"detail": "Only an owner or manager can reverse journal entries."}, status=status.HTTP_403_FORBIDDEN)
        entry = JournalEntry.objects.filter(id=entry_id, business=request.user.business).first()
        if not entry:
            return Response({"detail": "Journal entry not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.branch_id and entry.branch_id != request.user.branch_id:
            return Response({"detail": "Journal belongs to another branch."}, status=status.HTTP_403_FORBIDDEN)
        try:
            reversal = reverse_journal_entry(entry=entry, reversed_by=request.user, reason=request.data.get("reason", ""), reversal_date=parse_report_date(request.data.get("reversal_date"), "reversal_date"))
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        reversal = JournalEntry.objects.select_related("created_by", "posted_by", "reversed_from").prefetch_related("lines__account").get(pk=reversal.pk)
        return Response(JournalEntrySerializer(reversal).data, status=status.HTTP_201_CREATED)


class GeneralLedgerAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, account_id):
        account = Account.objects.filter(
            id=account_id,
            business_id=request.user.business_id,
        ).first()
        if not account:
            return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        date_from = parse_report_date(request.query_params.get("date_from"), "date_from")
        date_to = parse_report_date(request.query_params.get("date_to"), "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "date_to cannot be before date_from."})
        return Response(get_general_ledger(
            business=request.user.business,
            account=account,
            branch=report_branch(request),
            date_from=date_from,
            date_to=date_to,
        ))


class TrialBalanceAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        date_from = parse_report_date(request.query_params.get("date_from"), "date_from")
        date_to = parse_report_date(request.query_params.get("date_to"), "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "date_to cannot be before date_from."})
        return Response(get_trial_balance(
            business=request.user.business,
            branch=report_branch(request),
            date_from=date_from,
            date_to=date_to,
        ))


class ProfitAndLossAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        date_from = parse_report_date(request.query_params.get("date_from"), "date_from")
        date_to = parse_report_date(request.query_params.get("date_to"), "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "date_to cannot be before date_from."})
        return Response(get_profit_and_loss(
            business=request.user.business,
            branch=report_branch(request),
            date_from=date_from,
            date_to=date_to,
        ))


class BalanceSheetAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        as_of_date = parse_report_date(request.query_params.get("as_of_date"), "as_of_date")
        return Response(get_balance_sheet(
            business=request.user.business,
            branch=report_branch(request),
            as_of_date=as_of_date,
        ))
