import tempfile
from io import StringIO
from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo
from django.test import TestCase, override_settings
from django.core import mail
from django.core.files.base import ContentFile
from django.core.management import call_command, CommandError
from rest_framework.test import APIClient
from accounts.services import onboard_business
from products.models import Category, Product, Unit
from inventory.models import Stock, StockTransaction
from sales.models import RefundPayment, Sale, SaleItem, SalePayment, SaleReturn, SaleReturnItem
from suppliers.models import Purchase, PurchaseReturn, Supplier, SupplierPayment, SupplierRefund
from customers.models import Customer, CustomerDebtTransaction
from django.utils import timezone
from decimal import Decimal
from accounts.models import User
from businesses.models import Branch
from reports.models import ReportAuditLog, ReportDelivery, ReportPreset, ReportSchedule, ReportScheduleRecipient, ReportScheduleRun
from reports.schedule_services import calculate_next_run, execute_report_schedule
from reports.tasks import check_due_report_schedules, deliver_scheduled_report_task, execute_scheduled_report_task, retry_failed_report_delivery_task
from reports.audit import log_report_audit

class SalesOverviewTests(TestCase):
    def setUp(self):
        self.tenant = onboard_business(business_name="Reports Shop", owner_first_name="Owner", owner_last_name="Test", phone="0700888000", password="Pass12345")
        self.client = APIClient(); self.client.force_authenticate(self.tenant["owner"])
    def test_totals_payments_dates_and_branch_isolation(self):
        sale = Sale.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.tenant["owner"], sale_number="R-1", status="completed", total="100", tax="10", discount="5")
        SalePayment.objects.create(sale=sale, payment_method="cash", amount="60", amount_received="60")
        response = self.client.get("/api/v1/reports/sales/overview/")
        self.assertEqual(response.status_code, 200); self.assertEqual(response.data["summary"]["total_sales"], "100.00"); self.assertEqual(response.data["summary"]["cash_sales"], "60.00"); self.assertEqual(response.data["summary"]["credit_sales"], "40.00")
        self.assertEqual(self.client.get("/api/v1/reports/sales/overview/?date_from=bad").status_code, 400)
        other = onboard_business(business_name="Other Report", owner_first_name="O", owner_last_name="T", phone="0700888001", password="Pass12345")
        self.assertEqual(self.client.get(f"/api/v1/reports/sales/overview/?branch_id={other['branch'].id}").status_code, 400)

    def test_product_performance_math_dates_and_tenant_isolation(self):
        category = Category.objects.create(business=self.tenant["business"], name="Food")
        unit = Unit.objects.create(business=self.tenant["business"], name="Piece", abbreviation="pc")
        product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Bread", sku="BR-1", cost_price="30", selling_price="50")
        sale = Sale.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.tenant["owner"], sale_number="R-P", status="completed", total="100")
        SaleItem.objects.create(sale=sale, product=product, quantity="2", unit_price="50", line_total="100")
        data = self.client.get("/api/v1/reports/sales/products/").data
        self.assertEqual(data["summary"], {"total_products_sold": 1, "total_quantity_sold": "2.00", "total_revenue": "100.00", "estimated_cost": "60.00", "gross_profit": "40.00", "gross_margin": "40.00"})
        self.assertEqual(data["categories"][0]["category_name"], "Food")
        self.assertEqual(self.client.get("/api/v1/reports/sales/products/?date_from=2999-01-01").data["products"], [])
        other = onboard_business(business_name="Other Product Report", owner_first_name="O", owner_last_name="T", phone="0700888002", password="Pass12345")
        self.assertEqual(self.client.get(f"/api/v1/reports/sales/products/?branch_id={other['branch'].id}").status_code, 400)

    def test_staff_performance_uses_snapshotted_commission(self):
        owner = self.tenant["owner"]
        sale = Sale.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=owner, salesperson=owner, sale_number="R-S", status="completed", total="10000", tax="1600", discount="200", commission_rate="5", commission_amount="500")
        data = self.client.get("/api/v1/reports/sales/staff-performance/").data
        self.assertEqual(data["summary"]["total_sales"], "10000.00")
        self.assertEqual(data["summary"]["total_commission_earned"], "500.00")
        self.assertEqual(data["cashiers"][0]["average_basket"], "10000.00")
        self.assertEqual(data["salespersons"][0]["commission_earned"], "500.00")
        owner.commission_rate = "99"; owner.save(update_fields=["commission_rate"])
        self.assertEqual(self.client.get("/api/v1/reports/sales/staff-performance/").data["salespersons"][0]["commission_earned"], "500.00")

    def test_returns_refunds_reconcile_and_ignore_pending(self):
        category = Category.objects.create(business=self.tenant["business"], name="Returns")
        unit = Unit.objects.create(business=self.tenant["business"], name="Return Piece", abbreviation="rp")
        product = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Returned Item", sku="RET-1", cost_price="20", selling_price="50")
        sale = Sale.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], cashier=self.tenant["owner"], sale_number="R-R", status="completed", total="100")
        item = SaleItem.objects.create(sale=sale, product=product, quantity="2", unit_price="50", line_total="100")
        completed = SaleReturn.objects.create(sale=sale, business=self.tenant["business"], branch=self.tenant["branch"], returned_by=self.tenant["owner"], return_number="RET-C", reason="Damaged", refund_total="50", status="completed")
        SaleReturnItem.objects.create(sale_return=completed, sale_item=item, quantity="1", refund_amount="50")
        RefundPayment.objects.create(sale_return=completed, amount="50", payment_method="cash")
        SaleReturn.objects.create(sale=sale, business=self.tenant["business"], branch=self.tenant["branch"], returned_by=self.tenant["owner"], return_number="RET-P", refund_total="25", status="pending")
        data = self.client.get("/api/v1/reports/sales/returns/").data
        self.assertEqual(data["summary"]["total_returns"], 1); self.assertEqual(data["summary"]["total_refunded"], "50.00")
        self.assertEqual(data["summary"]["return_rate"], "100.00"); self.assertEqual(data["summary"]["returned_quantity"], "1.00")
        self.assertEqual(data["refund_methods"][0]["total_amount"], data["summary"]["total_refunded"])
        self.assertEqual(data["returned_products"][0]["product_id"], product.id)
        self.assertEqual(self.client.get("/api/v1/reports/sales/returns/?date_from=2999-01-01").data["returns"], [])

    def test_inventory_overview_value_status_and_isolation(self):
        category = Category.objects.create(business=self.tenant["business"], name="Inventory")
        unit = Unit.objects.create(business=self.tenant["business"], name="Inventory Piece", abbreviation="ip")
        low = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Low", sku="LOW-1", cost_price="30", selling_price="50", reorder_level="5")
        out = Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Out", sku="OUT-1", cost_price="10", selling_price="20", reorder_level="5")
        Product.objects.create(business=self.tenant["business"], category=category, unit=unit, name="Untracked", sku="UN-1", selling_price="1", track_stock=False)
        Stock.objects.create(business=self.tenant["business"], branch=self.tenant["branch"], warehouse=self.tenant["warehouse"], product=low, quantity="4")
        data = self.client.get("/api/v1/reports/inventory/overview/").data
        self.assertEqual(data["summary"]["tracked_products"], 2); self.assertEqual(data["summary"]["total_quantity"], "4.00")
        self.assertEqual(data["summary"]["stock_value"], "120.00"); self.assertEqual(data["summary"]["low_stock_count"], 1)
        self.assertEqual(data["summary"]["out_of_stock_count"], 1)
        self.assertEqual(next(row for row in data["reorder_suggestions"] if row["product_id"]==low.id)["reorder_quantity"], "1.00")
        self.assertEqual(next(row for row in data["reorder_suggestions"] if row["product_id"]==out.id)["reorder_quantity"], "5.00")

    def test_inventory_movements_damage_and_warehouse_reconcile(self):
        category=Category.objects.create(business=self.tenant["business"],name="Movements")
        unit=Unit.objects.create(business=self.tenant["business"],name="Movement Piece",abbreviation="mp")
        product=Product.objects.create(business=self.tenant["business"],category=category,unit=unit,name="Movement Product",sku="MOV-1",cost_price="2000",selling_price="2500")
        Stock.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],warehouse=self.tenant["warehouse"],product=product,quantity="6")
        for kind,quantity in [("purchase","10"),("sale","-3"),("sale","-2"),("sale_return","1"),("damage","-3")]:
            StockTransaction.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],warehouse=self.tenant["warehouse"],product=product,transaction_type=kind,quantity=quantity,reference=f"REF-{kind}",created_by=self.tenant["owner"])
        data=self.client.get("/api/v1/reports/inventory/movements/").data
        self.assertEqual(data["summary"]["stock_in"],"11.00");self.assertEqual(data["summary"]["stock_out"],"8.00")
        self.assertEqual(data["summary"]["damaged_quantity"],"3.00");self.assertEqual(data["summary"]["damaged_value"],"6000.00")
        self.assertTrue(data["capabilities"]["warehouse_reporting"]);self.assertFalse(data["capabilities"]["expiry_reporting"])
        self.assertEqual(data["warehouses"][0]["stock_value"],"12000.00")
        self.assertTrue(all(row["reference"].startswith("REF-") for row in data["movements"]))
        self.assertEqual(self.client.get("/api/v1/reports/inventory/movements/?date_from=bad").status_code,400)

    def test_purchase_supplier_operational_ap_and_tenant_scope(self):
        supplier=Supplier.objects.create(business=self.tenant["business"],name="Supplier A")
        purchase=Purchase.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],supplier=supplier,purchase_number="P-R",status="received",subtotal="90",tax_amount="10",total_amount="100",created_by=self.tenant["owner"])
        SupplierPayment.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],supplier=supplier,purchase=purchase,amount="30",payment_method="cash",created_by=self.tenant["owner"])
        returned=PurchaseReturn.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],supplier=supplier,purchase=purchase,return_number="PR-R",status="completed",subtotal="9",tax_amount="1",total_amount="10",created_by=self.tenant["owner"],completed_by=self.tenant["owner"])
        SupplierRefund.objects.create(purchase_return=returned,amount="2",payment_method="cash",received_by=self.tenant["owner"])
        data=self.client.get("/api/v1/reports/purchases/overview/").data
        self.assertEqual(data["summary"]["purchase_total"],"100.00");self.assertEqual(data["summary"]["supplier_payments"],"30.00")
        self.assertEqual(data["summary"]["purchase_returns"],"10.00");self.assertEqual(data["summary"]["supplier_refunds"],"2.00")
        self.assertEqual(data["summary"]["outstanding_payable"],"62.00");self.assertEqual(data["suppliers"][0]["outstanding"],"62.00")
        self.assertEqual(data["payment_methods"][0]["total"],"30.00");self.assertEqual(data["ap_reconciliation"]["difference"],"62.00")
        self.assertEqual(self.client.get("/api/v1/reports/purchases/overview/?date_from=bad").status_code,400)

    def test_customer_credit_fifo_aging_utilization_and_period_sales(self):
        customer=Customer.objects.create(business=self.tenant["business"],name="Credit Customer",allow_credit=True,credit_limit="100000")
        Sale.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],cashier=self.tenant["owner"],customer=customer,sale_number="R-C",status="completed",total="35000")
        today=timezone.localdate()
        CustomerDebtTransaction.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],customer=customer,transaction_type="credit_sale",amount="20000",due_date=today-timedelta(days=40))
        CustomerDebtTransaction.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],customer=customer,transaction_type="credit_sale",amount="15000",due_date=today-timedelta(days=10))
        CustomerDebtTransaction.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],customer=customer,transaction_type="repayment",amount="10000",payment_method="cash")
        data=self.client.get("/api/v1/reports/customers/credit/").data
        self.assertEqual(data["summary"]["customer_sales"],"35000.00");self.assertEqual(data["summary"]["outstanding_ar"],"25000.00")
        self.assertEqual(data["aging"]["days_31_60"],"10000.00");self.assertEqual(data["aging"]["days_1_30"],"15000.00")
        self.assertEqual(data["summary"]["credit_utilization"],"25.00");self.assertEqual(data["customers"][0]["available_credit"],"75000.00")
        self.assertEqual(sum(Decimal(v) for v in data["aging"].values()),Decimal(data["summary"]["outstanding_ar"]))
        self.assertEqual(data["repayment_methods"][0]["total"],"10000.00")

    def test_profitability_excludes_tax_and_deducts_returns(self):
        category=Category.objects.create(business=self.tenant["business"],name="Profit")
        unit=Unit.objects.create(business=self.tenant["business"],name="Profit Piece",abbreviation="pp")
        product=Product.objects.create(business=self.tenant["business"],category=category,unit=unit,name="Profit Item",sku="PROF-1",cost_price="60",selling_price="100")
        sale=Sale.objects.create(business=self.tenant["business"],branch=self.tenant["branch"],cashier=self.tenant["owner"],sale_number="R-PROF",status="completed",subtotal="200",discount="20",tax="28.80",total="208.80")
        item=SaleItem.objects.create(sale=sale,product=product,quantity="2",unit_price="100",discount="20",line_total="208.80")
        returned=SaleReturn.objects.create(sale=sale,business=self.tenant["business"],branch=self.tenant["branch"],returned_by=self.tenant["owner"],return_number="RET-PROF",refund_total="90",status="completed")
        SaleReturnItem.objects.create(sale_return=returned,sale_item=item,quantity="1",refund_amount="90")
        data=self.client.get("/api/v1/reports/profitability/").data
        self.assertEqual(data["summary"]["gross_sales"],"200.00");self.assertEqual(data["summary"]["discounts"],"20.00")
        self.assertEqual(data["summary"]["net_sales"],"90.00");self.assertEqual(data["summary"]["sales_tax"],"28.80")
        self.assertEqual(data["summary"]["estimated_cogs"],"60.00");self.assertEqual(data["summary"]["estimated_gross_profit"],"30.00")
        self.assertEqual(data["summary"]["estimated_margin"],"33.33");self.assertEqual(data["products"][0]["quantity"],"1.00")
        self.assertEqual(data["categories"][0]["gross_profit"],"30.00");self.assertEqual(data["branches"][0]["gross_profit"],"30.00")

    def test_executive_report_composes_existing_reports(self):
        response=self.client.get("/api/v1/reports/executive/")
        self.assertEqual(response.status_code,200)
        self.assertEqual(set(response.data),{"summary","health","reconciliation","leaders","sales","profitability","receivables","payables","inventory","returns"})
        self.assertEqual(response.data["summary"]["average_sale"],"0.00")
        self.assertGreaterEqual(response.data["health"]["score"],0);self.assertLessEqual(response.data["health"]["score"],100)
        self.assertEqual(self.client.get("/api/v1/reports/executive/?date_from=bad").status_code,400)

    def test_executive_export_files_are_valid_and_protected(self):
        for fmt,content_type,signature in [("pdf","application/pdf",b"%PDF"),("xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",b"PK"),("csv","text/csv",b"Reports Shop")]:
            response=self.client.get(f"/api/v1/reports/executive/export/?format={fmt}")
            self.assertEqual(response.status_code,200,fmt);self.assertTrue(response["Content-Type"].startswith(content_type),fmt);self.assertTrue(response.content.startswith(signature),fmt)
        self.assertEqual(self.client.get("/api/v1/reports/executive/export/?format=zip").status_code,400)
        anonymous=APIClient();self.assertEqual(anonymous.get("/api/v1/reports/executive/export/?format=pdf").status_code,401)

    def test_report_preset_crud_apply_defaults_and_isolation(self):
        payload={"name":"Monthly Management","report_type":"executive","date_range_type":"this_month","branch":None,"is_default":True}
        created=self.client.post("/api/v1/reports/presets/",payload,format="json")
        self.assertEqual(created.status_code,201);preset_id=created.data["id"]
        applied=self.client.get(f"/api/v1/reports/presets/{preset_id}/apply/")
        today=timezone.localdate();self.assertEqual(applied.data["date_from"],today.replace(day=1).isoformat());self.assertEqual(applied.data["date_to"],today.isoformat())
        second=self.client.post("/api/v1/reports/presets/",{**payload,"name":"Today Management","date_range_type":"today"},format="json")
        self.assertEqual(second.status_code,201);self.assertFalse(ReportPreset.objects.get(pk=preset_id).is_default)
        updated=self.client.patch(f"/api/v1/reports/presets/{preset_id}/",{"name":"Renamed"},format="json");self.assertEqual(updated.status_code,200)
        other_user=User.objects.create_user(username="preset-other",password="Pass12345",business=self.tenant["business"],branch=self.tenant["branch"],role="owner")
        other_client=APIClient();other_client.force_authenticate(other_user)
        self.assertEqual(other_client.get(f"/api/v1/reports/presets/{preset_id}/").status_code,404)
        other_tenant=onboard_business(business_name="Preset Other Tenant",owner_first_name="O",owner_last_name="T",phone="0700888010",password="Pass12345")
        invalid=self.client.post("/api/v1/reports/presets/",{**payload,"name":"Bad Branch","branch":other_tenant["branch"].id},format="json");self.assertEqual(invalid.status_code,400)
        self.assertEqual(self.client.delete(f"/api/v1/reports/presets/{preset_id}/").status_code,204)

    def test_all_preset_date_modes(self):
        today=timezone.localdate()
        expectations={"today":(today,today),"yesterday":(today-timedelta(days=1),today-timedelta(days=1)),"this_week":(today-timedelta(days=today.weekday()),today),"this_month":(today.replace(day=1),today),"last_month":((today.replace(day=1)-timedelta(days=1)).replace(day=1),today.replace(day=1)-timedelta(days=1)),"this_year":(today.replace(month=1,day=1),today),"all_time":(None,None)}
        for index,(mode,(start,end)) in enumerate(expectations.items()):
            response=self.client.post("/api/v1/reports/presets/",{"name":f"Mode {index}","report_type":"sales","date_range_type":mode},format="json")
            applied=self.client.get(f'/api/v1/reports/presets/{response.data["id"]}/apply/').data
            self.assertEqual(applied["date_from"],start.isoformat() if start else None);self.assertEqual(applied["date_to"],end.isoformat() if end else None)
        custom=self.client.post("/api/v1/reports/presets/",{"name":"Custom","report_type":"sales","date_range_type":"custom","date_from":"2026-01-01","date_to":"2026-01-31"},format="json")
        applied=self.client.get(f'/api/v1/reports/presets/{custom.data["id"]}/apply/').data;self.assertEqual(applied["date_from"],"2026-01-01")

    def test_report_schedule_crud_validation_toggle_and_isolation(self):
        preset=ReportPreset.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name="Schedule Preset",report_type="executive",date_range_type="this_month")
        base={"report_type":"executive","preset":preset.id,"branch":self.tenant["branch"].id,"run_time":"08:00:00","export_format":"pdf","is_active":True}
        daily=self.client.post("/api/v1/reports/schedules/",{**base,"name":"Daily Management","frequency":"daily"},format="json")
        self.assertEqual(daily.status_code,201);self.assertIsNone(daily.data["weekday"]);self.assertIsNone(daily.data["day_of_month"])
        weekly=self.client.post("/api/v1/reports/schedules/",{**base,"name":"Weekly Management","frequency":"weekly","weekday":0,"export_format":"xlsx"},format="json")
        monthly=self.client.post("/api/v1/reports/schedules/",{**base,"name":"Monthly Management","frequency":"monthly","day_of_month":28,"export_format":"csv"},format="json")
        self.assertEqual(weekly.status_code,201);self.assertEqual(monthly.status_code,201)
        self.assertEqual(self.client.post("/api/v1/reports/schedules/",{**base,"name":"Broken Weekly","frequency":"weekly"},format="json").status_code,400)
        invalid_month=self.client.post("/api/v1/reports/schedules/",{**base,"name":"Broken Monthly","frequency":"monthly","day_of_month":31},format="json")
        self.assertEqual(invalid_month.status_code,400);self.assertIn("day_of_month",invalid_month.data)
        wrong=self.client.post("/api/v1/reports/schedules/",{**base,"name":"Wrong Preset","report_type":"sales","frequency":"daily"},format="json")
        self.assertEqual(wrong.status_code,400);self.assertIn("preset",wrong.data)
        schedule_id=daily.data["id"]
        self.assertEqual(self.client.get("/api/v1/reports/schedules/?report_type=executive&active=true").status_code,200)
        self.assertEqual(self.client.get(f"/api/v1/reports/schedules/{schedule_id}/").status_code,200)
        self.assertEqual(self.client.patch(f"/api/v1/reports/schedules/{schedule_id}/",{"name":"Daily Updated"},format="json").data["name"],"Daily Updated")
        toggled=self.client.post(f"/api/v1/reports/schedules/{schedule_id}/toggle/");self.assertFalse(toggled.data["is_active"])
        self.assertTrue(self.client.post(f"/api/v1/reports/schedules/{schedule_id}/toggle/").data["is_active"])
        other_user=User.objects.create_user(username="schedule-other",password="Pass12345",business=self.tenant["business"],branch=self.tenant["branch"],role="owner")
        other_client=APIClient();other_client.force_authenticate(other_user)
        self.assertEqual(other_client.get(f"/api/v1/reports/schedules/{schedule_id}/").status_code,404)
        other=onboard_business(business_name="Other Schedule Tenant",owner_first_name="O",owner_last_name="T",phone="0700888020",password="Pass12345")
        cross=self.client.post("/api/v1/reports/schedules/",{**base,"name":"Cross Tenant","branch":other["branch"].id,"frequency":"daily"},format="json")
        self.assertEqual(cross.status_code,400)
        self.assertEqual(self.client.delete(f"/api/v1/reports/schedules/{schedule_id}/").status_code,204)
        self.assertFalse(ReportSchedule.objects.filter(pk=schedule_id).exists())

    def test_schedule_next_run_calculation_and_api_initialization(self):
        tz=timezone.get_current_timezone();anchor=timezone.make_aware(datetime(2026,9,4,23,0),tz)
        nairobi=ZoneInfo("Africa/Nairobi")
        daily=ReportSchedule(frequency="daily",run_time=time(8,0));daily_next=calculate_next_run(daily,from_datetime=anchor).astimezone(nairobi);self.assertEqual((daily_next.date().isoformat(),daily_next.time().isoformat()),("2026-09-05","08:00:00"))
        weekly=ReportSchedule(frequency="weekly",weekday=0,run_time=time(7,30));self.assertEqual(calculate_next_run(weekly,from_datetime=anchor).astimezone(nairobi).date().isoformat(),"2026-09-07")
        monthly=ReportSchedule(frequency="monthly",day_of_month=1,run_time=time(8,0));self.assertEqual(calculate_next_run(monthly,from_datetime=anchor).astimezone(nairobi).date().isoformat(),"2026-10-01")
        created=self.client.post("/api/v1/reports/schedules/",{"name":"Initialized","report_type":"sales","frequency":"daily","run_time":"08:00:00","export_format":"pdf"},format="json")
        self.assertEqual(created.status_code,201);self.assertIsNotNone(created.data["next_run_at"])
        schedule_id=created.data["id"]
        disabled=self.client.patch(f"/api/v1/reports/schedules/{schedule_id}/",{"is_active":False},format="json");self.assertIsNone(disabled.data["next_run_at"])
        enabled=self.client.post(f"/api/v1/reports/schedules/{schedule_id}/toggle/");self.assertTrue(enabled.data["is_active"]);self.assertIsNotNone(enabled.data["next_run_at"])

    def test_schedule_execution_formats_reports_history_failure_and_due_guard(self):
        preset=ReportPreset.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name="Dynamic Dates",report_type="executive",date_range_type="today")
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            for index,report_type in enumerate(["executive","sales","products","staff","returns","inventory","purchases","customers","profitability"]):
                report_preset=preset if report_type=="executive" else None
                schedule=ReportSchedule.objects.create(business=self.tenant["business"],user=self.tenant["owner"],branch=self.tenant["branch"],preset=report_preset,name=f"Run {report_type}",report_type=report_type,frequency="daily",run_time=time(8),export_format="csv",is_active=True)
                result=execute_report_schedule(schedule.id,force=True)
                self.assertEqual(result["status"],"success",report_type);run=ReportScheduleRun.objects.get(pk=result["run_id"])
                self.assertTrue(run.file.name.endswith(".csv"));self.assertIsNotNone(run.finished_at);self.assertEqual(run.date_from,timezone.localdate() if report_preset else None)
                schedule.refresh_from_db();self.assertIsNotNone(schedule.last_run_at);self.assertIsNotNone(schedule.next_run_at)
            for export_format,signature in [("pdf",b"%PDF"),("xlsx",b"PK")]:
                schedule=ReportSchedule.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name=f"Format {export_format}",report_type="executive",frequency="daily",run_time=time(8),export_format=export_format)
                result=execute_report_schedule(schedule.id,force=True);run=ReportScheduleRun.objects.get(pk=result["run_id"])
                with run.file.open("rb") as generated:self.assertTrue(generated.read(4).startswith(signature))
            guarded=schedule.runs.count();schedule.next_run_at=timezone.now()+timedelta(hours=1);schedule.save(update_fields=["next_run_at"])
            self.assertEqual(execute_report_schedule(schedule.id),{"executed":False,"reason":"not_due"});self.assertEqual(schedule.runs.count(),guarded)
            broken=ReportSchedule.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name="Broken Run",report_type="sales",frequency="daily",run_time=time(8),export_format="csv")
            ReportSchedule.objects.filter(pk=broken.pk).update(report_type="unsupported")
            failed=execute_report_schedule(broken.pk,force=True);self.assertEqual(failed["status"],"failed")
            failed_run=ReportScheduleRun.objects.get(pk=failed["run_id"]);self.assertIn("Unsupported report type",failed_run.error_message);self.assertIsNotNone(failed_run.finished_at)
            manual=self.client.post(f"/api/v1/reports/schedules/{schedule.id}/run/");self.assertEqual(manual.status_code,200);self.assertEqual(manual.data["status"],"success")
            history=self.client.get(f"/api/v1/reports/schedules/runs/?schedule={schedule.id}&status=success");self.assertEqual(history.status_code,200);self.assertGreaterEqual(len(history.data),2);self.assertTrue(history.data[0]["file_url"])
            other_user=User.objects.create_user(username="run-other",password="Pass12345",business=self.tenant["business"],branch=self.tenant["branch"],role="owner")
            other_client=APIClient();other_client.force_authenticate(other_user)
            self.assertEqual(other_client.post(f"/api/v1/reports/schedules/{schedule.id}/run/").status_code,400);self.assertEqual(other_client.get("/api/v1/reports/schedules/runs/").data,[])

    def test_celery_due_scanner_repairs_queues_and_ignores_inactive(self):
        common={"business":self.tenant["business"],"user":self.tenant["owner"],"report_type":"sales","frequency":"daily","run_time":time(8),"export_format":"csv"}
        missing=ReportSchedule.objects.create(**common,name="Missing Next",is_active=True,next_run_at=None)
        due=ReportSchedule.objects.create(**common,name="Due",is_active=True,next_run_at=timezone.now()-timedelta(minutes=1))
        ReportSchedule.objects.create(**common,name="Inactive Due",is_active=False,next_run_at=timezone.now()-timedelta(minutes=1))
        with patch("reports.tasks.execute_scheduled_report_task.delay") as delay:
            result=check_due_report_schedules()
        missing.refresh_from_db();self.assertIsNotNone(missing.next_run_at)
        self.assertEqual(result["initialized"],1);self.assertEqual(result["queued"],1);delay.assert_called_once_with(due.id)
        self.assertEqual(execute_scheduled_report_task(999999),{"executed":False,"reason":"schedule_not_found"})

    def test_schedule_recipients_and_delivery_history_api_isolation(self):
        schedule=ReportSchedule.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name="Email Schedule",report_type="executive",frequency="daily",run_time=time(8),export_format="pdf")
        created=self.client.post("/api/v1/reports/schedule-recipients/",{"schedule":schedule.id,"name":"Business Owner","email":" OWNER@Example.com ","is_active":True},format="json")
        self.assertEqual(created.status_code,201);self.assertEqual(created.data["email"],"owner@example.com");recipient_id=created.data["id"]
        second=self.client.post("/api/v1/reports/schedule-recipients/",{"schedule":schedule.id,"name":"Manager","email":"manager@example.com"},format="json");self.assertEqual(second.status_code,201)
        duplicate=self.client.post("/api/v1/reports/schedule-recipients/",{"schedule":schedule.id,"email":"OWNER@example.com"},format="json");self.assertEqual(duplicate.status_code,400)
        self.assertEqual(len(self.client.get(f"/api/v1/reports/schedule-recipients/?schedule={schedule.id}&active=true").data),2)
        self.assertEqual(self.client.patch(f"/api/v1/reports/schedule-recipients/{recipient_id}/",{"name":"Owner Updated"},format="json").data["name"],"Owner Updated")
        self.assertFalse(self.client.post(f"/api/v1/reports/schedule-recipients/{recipient_id}/toggle/").data["is_active"])
        self.assertEqual(len(self.client.get("/api/v1/reports/schedule-recipients/?active=false").data),1)
        recipient=ReportScheduleRecipient.objects.get(pk=recipient_id)
        run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf",finished_at=timezone.now())
        delivery=ReportDelivery.objects.create(schedule=schedule,run=run,business=schedule.business,recipient=recipient,recipient_name=recipient.name,recipient_email=recipient.email,status="failed",subject="Report",attempt_count=2,error_message="SMTP unavailable")
        by_schedule=self.client.get(f"/api/v1/reports/deliveries/?schedule={schedule.id}");self.assertEqual(len(by_schedule.data),1);self.assertEqual(by_schedule.data[0]["recipient_email"],"owner@example.com");self.assertEqual(by_schedule.data[0]["attempt_count"],2)
        self.assertEqual(len(self.client.get(f"/api/v1/reports/deliveries/?run={run.id}&status=failed&email=OWNER@example.com").data),1)
        other_user=User.objects.create_user(username="recipient-other",password="Pass12345",business=self.tenant["business"],branch=self.tenant["branch"],role="owner")
        other_client=APIClient();other_client.force_authenticate(other_user)
        self.assertEqual(other_client.get(f"/api/v1/reports/schedule-recipients/{recipient_id}/").status_code,404);self.assertEqual(other_client.get("/api/v1/reports/deliveries/").data,[])
        self.assertEqual(other_client.post("/api/v1/reports/schedule-recipients/",{"schedule":schedule.id,"email":"intruder@example.com"},format="json").status_code,400)
        other=onboard_business(business_name="Delivery Other Tenant",owner_first_name="O",owner_last_name="T",phone="0700888030",password="Pass12345")
        cross=self.client.post("/api/v1/reports/schedule-recipients/",{"schedule":ReportSchedule.objects.create(business=other["business"],user=other["owner"],name="Other",report_type="sales",frequency="daily",run_time=time(8),export_format="csv").id,"email":"bad@example.com"},format="json")
        self.assertEqual(cross.status_code,400)
        self.assertEqual(self.client.delete(f"/api/v1/reports/schedule-recipients/{recipient_id}/").status_code,204);delivery.refresh_from_db();self.assertIsNone(delivery.recipient_id);self.assertEqual(delivery.recipient_email,"owner@example.com")

    @override_settings(MAILERS={"default":{"BACKEND":"django.core.mail.backends.locmem.EmailBackend"}},DEFAULT_FROM_EMAIL="DukaOS <reports@test.local>")
    def test_report_email_delivery_attachments_idempotency_failure_and_retry(self):
        schedule=ReportSchedule.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name="Email Reports",report_type="executive",frequency="daily",run_time=time(8),export_format="pdf")
        owner=ReportScheduleRecipient.objects.create(schedule=schedule,business=schedule.business,name="Owner",email="owner@example.com")
        manager=ReportScheduleRecipient.objects.create(schedule=schedule,business=schedule.business,name="Manager",email="manager@example.com")
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            for export_format,content in [("pdf",b"%PDF-test"),("xlsx",b"PK-test"),("csv",b"field,value")]:
                run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format=export_format,date_from=timezone.localdate(),date_to=timezone.localdate(),finished_at=timezone.now())
                run.file.save(f"report.{export_format}",ContentFile(content))
                before=len(mail.outbox);response=self.client.post(f"/api/v1/reports/schedule-runs/{run.id}/deliver/")
                self.assertEqual(response.status_code,200);self.assertTrue(response.data["delivered"]);self.assertEqual(response.data["sent"],2);self.assertEqual(len(mail.outbox),before+2)
                for message in mail.outbox[-2:]:
                    self.assertIn(schedule.business.name,message.body);self.assertIn("Period:",message.body);self.assertEqual(len(message.attachments),1);self.assertTrue(message.attachments[0][0].endswith(export_format))
                self.client.post(f"/api/v1/reports/schedule-runs/{run.id}/deliver/");self.assertEqual(len(mail.outbox),before+2);self.assertEqual(ReportDelivery.objects.filter(run=run,status="sent").count(),2)
            empty_schedule=ReportSchedule.objects.create(business=schedule.business,user=schedule.user,name="No Recipients",report_type="sales",frequency="daily",run_time=time(8),export_format="csv")
            empty_run=ReportScheduleRun.objects.create(schedule=empty_schedule,business=schedule.business,user=schedule.user,status="success",report_type="sales",export_format="csv")
            empty_run.file.save("empty.csv",ContentFile(b"empty"));no_recipients=self.client.post(f"/api/v1/reports/schedule-runs/{empty_run.id}/deliver/");self.assertEqual(no_recipients.data["reason"],"no_active_recipients")
            failed_run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="failed",report_type="executive",export_format="pdf")
            self.assertEqual(self.client.post(f"/api/v1/reports/schedule-runs/{failed_run.id}/deliver/").data["reason"],"run_not_successful")
            missing=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf")
            self.assertEqual(self.client.post(f"/api/v1/reports/schedule-runs/{missing.id}/deliver/").data["reason"],"file_missing")
            retry_run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf")
            retry_run.file.save("retry.pdf",ContentFile(b"%PDF-retry"));manager.is_active=False;manager.save(update_fields=["is_active"])
            with patch("django.core.mail.EmailMessage.send",side_effect=RuntimeError("SMTP unavailable")):
                failed=self.client.post(f"/api/v1/reports/schedule-runs/{retry_run.id}/deliver/")
            self.assertEqual(failed.data["failed"],1);delivery=ReportDelivery.objects.get(run=retry_run,recipient=owner);self.assertEqual(delivery.status,"failed");self.assertEqual(delivery.attempt_count,1);self.assertIn("SMTP unavailable",delivery.error_message)
            retried=self.client.post(f"/api/v1/reports/deliveries/{delivery.id}/retry/");self.assertEqual(retried.data["status"],"sent");delivery.refresh_from_db();self.assertEqual(delivery.attempt_count,2);self.assertIsNotNone(delivery.sent_at)
            self.assertEqual(self.client.post(f"/api/v1/reports/deliveries/{delivery.id}/retry/").data["reason"],"already_sent")
            other_user=User.objects.create_user(username="delivery-other",password="Pass12345",business=schedule.business,branch=self.tenant["branch"],role="owner")
            other_client=APIClient();other_client.force_authenticate(other_user)
            self.assertEqual(other_client.post(f"/api/v1/reports/schedule-runs/{retry_run.id}/deliver/").status_code,400);self.assertEqual(other_client.post(f"/api/v1/reports/deliveries/{delivery.id}/retry/").status_code,400)

    @override_settings(MAILERS={"default":{"BACKEND":"django.core.mail.backends.locmem.EmailBackend"}})
    def test_celery_automatic_delivery_retry_guards_and_manual_queue(self):
        schedule=ReportSchedule.objects.create(business=self.tenant["business"],user=self.tenant["owner"],name="Automatic Email",report_type="executive",frequency="daily",run_time=time(8),export_format="pdf",next_run_at=timezone.now()-timedelta(minutes=1))
        recipient=ReportScheduleRecipient.objects.create(schedule=schedule,business=schedule.business,name="Owner",email="auto@example.com")
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf")
            run.file.save("automatic.pdf",ContentFile(b"%PDF-auto"))
            delivered=deliver_scheduled_report_task(run.id);self.assertTrue(delivered["delivered"]);self.assertEqual(ReportDelivery.objects.get(run=run).status,"sent")
            before=len(mail.outbox);deliver_scheduled_report_task(run.id);self.assertEqual(len(mail.outbox),before)
            failed_run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="failed",report_type="executive",export_format="pdf")
            self.assertEqual(deliver_scheduled_report_task(failed_run.id)["reason"],"run_not_successful")
            missing=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf")
            self.assertEqual(deliver_scheduled_report_task(missing.id)["reason"],"file_missing")
            empty_schedule=ReportSchedule.objects.create(business=schedule.business,user=schedule.user,name="No Email",report_type="sales",frequency="daily",run_time=time(8),export_format="csv")
            empty=ReportScheduleRun.objects.create(schedule=empty_schedule,business=schedule.business,user=schedule.user,status="success",report_type="sales",export_format="csv");empty.file.save("empty.csv",ContentFile(b"x"))
            self.assertEqual(deliver_scheduled_report_task(empty.id)["reason"],"no_active_recipients")
            retry_run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf");retry_run.file.save("retry-auto.pdf",ContentFile(b"%PDF"))
            with patch("django.core.mail.EmailMessage.send",side_effect=RuntimeError("temporary SMTP")),patch("reports.tasks.retry_failed_report_delivery_task.delay") as retry_delay:
                first=deliver_scheduled_report_task(retry_run.id)
            failed_delivery=ReportDelivery.objects.get(pk=first["delivery_ids"][0]);retry_delay.assert_called_once_with(failed_delivery.id);self.assertEqual(failed_delivery.status,"failed")
            retried=retry_failed_report_delivery_task(failed_delivery.id);self.assertEqual(retried["status"],"sent")
            self.assertEqual(retry_failed_report_delivery_task(failed_delivery.id)["reason"],"already_sent")
            with patch("reports.tasks.execute_report_schedule",return_value={"executed":True,"status":"success","run_id":run.id}),patch("reports.tasks.deliver_scheduled_report_task.delay") as queue_delivery:
                result=execute_scheduled_report_task(schedule.id)
            self.assertTrue(result["delivery_queued"]);queue_delivery.assert_called_once_with(run.id)
            with patch("reports.tasks.execute_report_schedule",return_value={"executed":True,"status":"failed","run_id":failed_run.id}),patch("reports.tasks.deliver_scheduled_report_task.delay") as no_queue:
                execute_scheduled_report_task(schedule.id)
            no_queue.assert_not_called()
            with patch("reports.views.deliver_scheduled_report_task.delay") as manual_queue,self.captureOnCommitCallbacks(execute=True):
                response=self.client.post(f"/api/v1/reports/schedules/{schedule.id}/run/")
            self.assertEqual(response.status_code,200);self.assertTrue(response.data["delivery_queued"]);manual_queue.assert_called_once_with(response.data["run_id"])

    def test_report_permission_matrix_and_branch_isolation(self):
        business=self.tenant["business"];branch=self.tenant["branch"]
        second_branch=Branch.objects.create(business=business,name="Restricted Branch")
        def client_for(username,role,assigned=branch):
            user=User.objects.create_user(username=username,password="Pass12345",business=business,branch=assigned,role=role)
            client=APIClient();client.force_authenticate(user);return user,client
        manager,manager_client=client_for("report-manager","manager")
        accountant,accountant_client=client_for("report-accountant","accountant")
        cashier,cashier_client=client_for("report-cashier","cashier")
        self.assertEqual(manager_client.get("/api/v1/reports/profitability/").status_code,200)
        self.assertEqual(manager_client.get(f"/api/v1/reports/profitability/?branch_id={second_branch.id}").status_code,403)
        self.assertEqual(accountant_client.get("/api/v1/reports/profitability/").status_code,200)
        self.assertEqual(accountant_client.get("/api/v1/reports/sales/staff-performance/").status_code,403)
        self.assertEqual(cashier_client.get("/api/v1/reports/sales/overview/").status_code,200)
        self.assertEqual(cashier_client.get("/api/v1/reports/sales/returns/").status_code,200)
        self.assertEqual(cashier_client.get("/api/v1/reports/profitability/").status_code,403)
        self.assertEqual(cashier_client.get("/api/v1/reports/executive/export/?format=pdf").status_code,403)
        cashier_access=cashier_client.get("/api/v1/reports/access/");self.assertEqual(cashier_access.status_code,200);self.assertTrue(cashier_access.data["reports"]["sales"]["view"]);self.assertFalse(cashier_access.data["reports"]["sales"]["export"]);self.assertFalse(cashier_access.data["reports"]["profitability"]["view"]);self.assertFalse(cashier_access.data["can_view_audit"])
        payload={"name":"Forbidden","report_type":"sales","preset":None,"branch":branch.id,"frequency":"daily","run_time":"08:00","weekday":None,"day_of_month":None,"export_format":"pdf","is_active":True}
        self.assertEqual(cashier_client.post("/api/v1/reports/schedules/",payload,format="json").status_code,403)
        self.assertEqual(self.client.get("/api/v1/reports/executive/").status_code,200)
        owner_access=self.client.get("/api/v1/reports/access/");self.assertEqual(owner_access.status_code,200);self.assertTrue(owner_access.data["reports"]["executive"]["deliver"]);self.assertTrue(owner_access.data["can_view_audit"])
        self.assertEqual(self.client.get(f"/api/v1/reports/executive/?branch_id={second_branch.id}").status_code,200)

    @override_settings(MAILERS={"default":{"BACKEND":"django.core.mail.backends.locmem.EmailBackend"}})
    def test_report_audit_events_api_and_protected_download(self):
        response=self.client.get("/api/v1/reports/profitability/",HTTP_X_FORWARDED_FOR="203.0.113.8, 10.0.0.1",HTTP_USER_AGENT="Audit Browser")
        self.assertEqual(response.status_code,200);view_log=ReportAuditLog.objects.get(action="view",report_type="profitability");self.assertEqual(str(view_log.ip_address),"127.0.0.1");self.assertEqual(view_log.user_agent,"Audit Browser")
        self.assertEqual(self.client.get("/api/v1/reports/executive/export/?format=csv").status_code,200);self.assertTrue(ReportAuditLog.objects.filter(action="export",metadata__format="csv").exists())
        payload={"name":"Audited Schedule","report_type":"executive","preset":None,"branch":None,"frequency":"daily","run_time":"08:00","weekday":None,"day_of_month":None,"export_format":"pdf","is_active":False}
        created=self.client.post("/api/v1/reports/schedules/",payload,format="json");self.assertEqual(created.status_code,201);schedule=ReportSchedule.objects.get(pk=created.data["id"]);self.assertTrue(ReportAuditLog.objects.filter(action="schedule_create",object_id=schedule.id).exists())
        recipient=self.client.post("/api/v1/reports/schedule-recipients/",{"schedule":schedule.id,"name":"Owner","email":"audit@example.com","is_active":True},format="json");self.assertEqual(recipient.status_code,201);self.assertTrue(ReportAuditLog.objects.filter(action="recipient_create",object_id=recipient.data["id"]).exists())
        with tempfile.TemporaryDirectory() as media_root,override_settings(MEDIA_ROOT=media_root):
            run=ReportScheduleRun.objects.create(schedule=schedule,business=schedule.business,user=schedule.user,status="success",report_type="executive",export_format="pdf");run.file.save("audit.pdf",ContentFile(b"%PDF-audit"))
            download=self.client.get(f"/api/v1/reports/schedule-runs/{run.id}/download/");self.assertEqual(download.status_code,200);self.assertTrue(ReportAuditLog.objects.filter(action="download",object_id=run.id).exists())
            # Closing the whole response emits request_finished, which closes the
            # MySQL connection inside TestCase's outer atomic block. Close only
            # the file handle so later assertions can keep using the transaction.
            for closer in download._resource_closers:
                closer()
            deliver_scheduled_report_task(run.id);automatic=ReportAuditLog.objects.get(action="automatic_delivery",object_id=run.id);self.assertIsNone(automatic.ip_address);self.assertTrue(automatic.metadata["automatic"])
        with patch("reports.tasks.execute_report_schedule",return_value={"executed":False,"reason":"not_due"}):execute_scheduled_report_task(schedule.id)
        self.assertTrue(ReportAuditLog.objects.filter(action="scheduled_run",object_id=schedule.id,metadata__automatic=True).exists())
        audit_response=self.client.get("/api/v1/reports/audit-logs/?report_type=executive");self.assertEqual(audit_response.status_code,200);self.assertGreaterEqual(len(audit_response.data),4)
        other=onboard_business(business_name="Audit Other",owner_first_name="Other",owner_last_name="Owner",phone="0700888099",password="Pass12345");other_client=APIClient();other_client.force_authenticate(other["owner"]);self.assertEqual(other_client.get("/api/v1/reports/audit-logs/").data,[]);self.assertEqual(other_client.get(f"/api/v1/reports/schedule-runs/{run.id}/download/").status_code,404)

    @override_settings(REPORT_AUDIT_METADATA_MAX_STRING_LENGTH=5,REPORT_AUDIT_PURGE_ENABLED=False)
    def test_audit_immutability_sanitization_and_retention_guards(self):
        log=log_report_audit(action="view",report_type="sales",business=self.tenant["business"],metadata={"api_key":"never-store","nested":{"token":"secret","safe":"123456789"}})
        self.assertEqual(log.metadata["api_key"],"[REDACTED]");self.assertEqual(log.metadata["nested"]["token"],"[REDACTED]");self.assertEqual(log.metadata["nested"]["safe"],"12345...[TRUNCATED]")
        log.metadata={"changed":True}
        with self.assertRaises(PermissionError):log.save()
        with self.assertRaises(PermissionError):ReportAuditLog.objects.update(action="export")
        with self.assertRaises(PermissionError):ReportAuditLog.objects.all().delete()
        output=StringIO();call_command("purge_report_audit_logs",stdout=output);self.assertIn("DRY RUN ONLY. Nothing was deleted.",output.getvalue())
        with self.assertRaises(CommandError):call_command("purge_report_audit_logs",execute=True,stdout=StringIO())
