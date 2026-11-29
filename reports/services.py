from decimal import Decimal
from django.db.models import Avg, Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from sales.models import Sale, SalePayment

def get_sales_overview_report(*, business, branch=None, date_from=None, date_to=None):
    sales = Sale.objects.filter(business=business, status="completed")
    if branch: sales = sales.filter(branch=branch)
    if date_from: sales = sales.filter(created_at__date__gte=date_from)
    if date_to: sales = sales.filter(created_at__date__lte=date_to)
    aggregate = sales.aggregate(transaction_count=Count("id"), total_sales=Sum("total"), total_tax=Sum("tax"), total_discount=Sum("discount"))
    count = aggregate["transaction_count"] or 0
    total = aggregate["total_sales"] or Decimal("0")
    tax = aggregate["total_tax"] or Decimal("0"); discount = aggregate["total_discount"] or Decimal("0")
    grouped = SalePayment.objects.filter(sale__in=sales).values("payment_method").annotate(total=Sum("amount"), transaction_count=Count("id")).order_by("payment_method")
    payment_totals = {key: Decimal("0") for key in ["cash", "mpesa", "bank"]}; payment_rows = []
    for row in grouped:
        amount = row["total"] or Decimal("0")
        if row["payment_method"] in payment_totals: payment_totals[row["payment_method"]] = amount
        payment_rows.append({"payment_method": row["payment_method"], "total": str(amount.quantize(Decimal("0.01"))), "transaction_count": row["transaction_count"]})
    credit = max(total-sum(payment_totals.values(), Decimal("0")), Decimal("0"))
    q = lambda value: str((value or Decimal("0")).quantize(Decimal("0.01")))
    # Group in application time rather than relying on MySQL CONVERT_TZ().
    # MySQL returns NULL when its optional time-zone tables have not been
    # loaded, which previously made this endpoint crash in a fresh install.
    daily_totals = {}
    for created_at, sale_total, sale_tax, sale_discount in sales.values_list(
        "created_at", "total", "tax", "discount"
    ).iterator():
        if created_at is None:
            continue
        sale_date = timezone.localtime(created_at).date()
        bucket = daily_totals.setdefault(
            sale_date,
            {
                "total_sales": Decimal("0"),
                "transaction_count": 0,
                "tax": Decimal("0"),
                "discount": Decimal("0"),
            },
        )
        bucket["total_sales"] += sale_total or Decimal("0")
        bucket["transaction_count"] += 1
        bucket["tax"] += sale_tax or Decimal("0")
        bucket["discount"] += sale_discount or Decimal("0")
    daily_rows = [
        {
            "date": sale_date.isoformat(),
            "total_sales": q(bucket["total_sales"]),
            "transaction_count": bucket["transaction_count"],
            "tax": q(bucket["tax"]),
            "discount": q(bucket["discount"]),
        }
        for sale_date, bucket in sorted(daily_totals.items())
    ]
    return {"summary": {"total_sales": q(total), "transaction_count": count, "average_sale": q(total/count if count else 0), "total_tax": q(tax), "total_discount": q(discount), "cash_sales": q(payment_totals["cash"]), "mpesa_sales": q(payment_totals["mpesa"]), "bank_sales": q(payment_totals["bank"]), "credit_sales": q(credit)}, "payment_breakdown": payment_rows, "daily_sales": daily_rows}


def get_product_sales_performance_report(*, business, branch=None, date_from=None, date_to=None):
    from sales.models import SaleItem

    items = SaleItem.objects.filter(
        sale__business=business,
        sale__status="completed",
    )
    if branch:
        items = items.filter(sale__branch=branch)
    if date_from:
        items = items.filter(sale__created_at__date__gte=date_from)
    if date_to:
        items = items.filter(sale__created_at__date__lte=date_to)

    rows = items.values(
        "product_id", "product__name", "product__sku",
        "product__category_id", "product__category__name", "product__cost_price",
    ).annotate(quantity_sold=Sum("quantity"), revenue=Sum("line_total")).order_by("-revenue", "product_id")

    products = []
    total_revenue = total_cost = total_profit = total_quantity = Decimal("0.00")
    for row in rows:
        quantity = row["quantity_sold"] or Decimal("0.00")
        revenue = row["revenue"] or Decimal("0.00")
        estimated_cost = quantity * (row["product__cost_price"] or Decimal("0.00"))
        profit = revenue - estimated_cost
        margin = profit / revenue * Decimal("100") if revenue else Decimal("0.00")
        total_quantity += quantity; total_revenue += revenue; total_cost += estimated_cost; total_profit += profit
        q = lambda value: str(value.quantize(Decimal("0.01")))
        products.append({"product_id": row["product_id"], "product_name": row["product__name"], "sku": row["product__sku"], "category_id": row["product__category_id"], "category_name": row["product__category__name"], "quantity_sold": q(quantity), "revenue": q(revenue), "estimated_cost": q(estimated_cost), "gross_profit": q(profit), "gross_margin": q(margin)})

    category_map = {}
    for product in products:
        key = product["category_id"] if product["category_id"] is not None else "uncategorized"
        category = category_map.setdefault(key, {"category_id": product["category_id"], "category_name": product["category_name"] or "Uncategorized", "quantity_sold": Decimal("0"), "revenue": Decimal("0"), "estimated_cost": Decimal("0"), "gross_profit": Decimal("0")})
        for field in ("quantity_sold", "revenue", "estimated_cost", "gross_profit"):
            category[field] += Decimal(product[field])
    categories = []
    for category in category_map.values():
        revenue = category["revenue"]
        category["gross_margin"] = category["gross_profit"] / revenue * Decimal("100") if revenue else Decimal("0")
        categories.append({key: (str(value.quantize(Decimal("0.01"))) if isinstance(value, Decimal) else value) for key, value in category.items()})
    categories.sort(key=lambda row: Decimal(row["revenue"]), reverse=True)
    total_margin = total_profit / total_revenue * Decimal("100") if total_revenue else Decimal("0")
    q = lambda value: str(value.quantize(Decimal("0.01")))
    return {"summary": {"total_products_sold": len(products), "total_quantity_sold": q(total_quantity), "total_revenue": q(total_revenue), "estimated_cost": q(total_cost), "gross_profit": q(total_profit), "gross_margin": q(total_margin)}, "best_sellers": products[:10], "low_performers": sorted(products, key=lambda row: (Decimal(row["revenue"]), row["product_id"]))[:10], "products": products, "categories": categories}

def get_staff_sales_performance_report(*, business, branch=None, date_from=None, date_to=None):
    sales = Sale.objects.filter(business=business, status="completed")
    if branch: sales = sales.filter(branch=branch)
    if date_from: sales = sales.filter(created_at__date__gte=date_from)
    if date_to: sales = sales.filter(created_at__date__lte=date_to)
    q = lambda value: str((value or Decimal("0")).quantize(Decimal("0.01")))
    cashiers = []
    cashier_rows = sales.values("cashier_id", "cashier__first_name", "cashier__last_name", "cashier__username").annotate(transaction_count=Count("id"), total_sales=Sum("total"), average_basket=Avg("total"), total_tax=Sum("tax"), total_discount=Sum("discount")).order_by("-total_sales", "cashier_id")
    for row in cashier_rows:
        name = f'{row["cashier__first_name"] or ""} {row["cashier__last_name"] or ""}'.strip() or row["cashier__username"]
        cashiers.append({"cashier_id": row["cashier_id"], "cashier_name": name, "username": row["cashier__username"], "transaction_count": row["transaction_count"], "total_sales": q(row["total_sales"]), "average_basket": q(row["average_basket"]), "total_tax": q(row["total_tax"]), "total_discount": q(row["total_discount"])})
    salespersons, total_commission = [], Decimal("0")
    salesperson_rows = sales.filter(salesperson__isnull=False).values("salesperson_id", "salesperson__first_name", "salesperson__last_name", "salesperson__username").annotate(sales_count=Count("id"), total_sales=Sum("total"), average_sale=Avg("total"), commission_earned=Sum("commission_amount"), average_commission_rate=Avg("commission_rate")).order_by("-total_sales", "salesperson_id")
    for row in salesperson_rows:
        commission = row["commission_earned"] or Decimal("0"); total_commission += commission
        name = f'{row["salesperson__first_name"] or ""} {row["salesperson__last_name"] or ""}'.strip() or row["salesperson__username"]
        salespersons.append({"salesperson_id": row["salesperson_id"], "salesperson_name": name, "username": row["salesperson__username"], "sales_count": row["sales_count"], "total_sales": q(row["total_sales"]), "average_sale": q(row["average_sale"]), "commission_earned": q(commission), "average_commission_rate": q(row["average_commission_rate"])})
    aggregate = sales.aggregate(total=Sum("total"), count=Count("id"))
    total = aggregate["total"] or Decimal("0"); count = aggregate["count"] or 0
    return {"summary": {"total_sales": q(total), "total_transactions": count, "average_basket": q(total / count if count else 0), "cashier_count": len(cashiers), "salesperson_count": len(salespersons), "total_commission_earned": q(total_commission), "top_cashier": cashiers[0] if cashiers else None, "top_salesperson": salespersons[0] if salespersons else None}, "cashiers": cashiers, "salespersons": salespersons}

def get_returns_refunds_report(*, business, branch=None, date_from=None, date_to=None):
    from sales.models import RefundPayment, SaleReturn, SaleReturnItem
    returns = SaleReturn.objects.filter(business=business, status="completed").select_related("sale", "returned_by")
    sales = Sale.objects.filter(business=business, status="completed")
    if branch: returns = returns.filter(branch=branch); sales = sales.filter(branch=branch)
    if date_from: returns = returns.filter(created_at__date__gte=date_from); sales = sales.filter(created_at__date__gte=date_from)
    if date_to: returns = returns.filter(created_at__date__lte=date_to); sales = sales.filter(created_at__date__lte=date_to)
    q = lambda value: str((value or Decimal("0")).quantize(Decimal("0.01")))
    aggregate = returns.aggregate(count=Count("id"), refunded=Sum("refund_total"))
    count = aggregate["count"] or 0; refunded = aggregate["refunded"] or Decimal("0"); sales_count = sales.count()
    items = SaleReturnItem.objects.filter(sale_return__in=returns)
    product_rows = items.values("sale_item__product_id", "sale_item__product__name", "sale_item__product__sku").annotate(quantity_returned=Sum("quantity"), refund_amount=Sum("refund_amount"), return_count=Count("sale_return_id", distinct=True)).order_by("-quantity_returned", "sale_item__product_id")
    products = [{"product_id": row["sale_item__product_id"], "product_name": row["sale_item__product__name"], "sku": row["sale_item__product__sku"], "quantity_returned": q(row["quantity_returned"]), "refund_amount": q(row["refund_amount"]), "return_count": row["return_count"]} for row in product_rows]
    payment_rows = RefundPayment.objects.filter(sale_return__in=returns).values("payment_method").annotate(refund_count=Count("id"), total_amount=Sum("amount")).order_by("-total_amount", "payment_method")
    methods = [{"payment_method": row["payment_method"], "refund_count": row["refund_count"], "total_amount": q(row["total_amount"])} for row in payment_rows]
    reason_rows = returns.values("reason").annotate(return_count=Count("id"), refunded=Sum("refund_total")).order_by("-return_count", "reason")
    reasons = [{"reason": row["reason"] or "No reason provided", "return_count": row["return_count"], "refunded": q(row["refunded"])} for row in reason_rows]
    staff_rows = returns.values("returned_by_id", "returned_by__first_name", "returned_by__last_name", "returned_by__username").annotate(return_count=Count("id"), refunded=Sum("refund_total")).order_by("-return_count", "returned_by_id")
    processors = []
    for row in staff_rows:
        name = f'{row["returned_by__first_name"] or ""} {row["returned_by__last_name"] or ""}'.strip() or row["returned_by__username"]
        processors.append({"user_id": row["returned_by_id"], "name": name, "username": row["returned_by__username"], "return_count": row["return_count"], "refunded": q(row["refunded"])})
    details = [{"return_id": obj.id, "return_number": obj.return_number, "sale_id": obj.sale_id, "sale_number": obj.sale.sale_number, "reason": obj.reason or "", "refund_total": q(obj.refund_total), "returned_by": obj.returned_by.get_full_name().strip() or obj.returned_by.username, "status": obj.status, "created_at": obj.created_at.isoformat(), "completed_at": obj.completed_at.isoformat() if obj.completed_at else None} for obj in returns.order_by("-created_at")]
    quantity = items.aggregate(total=Sum("quantity"))["total"] or Decimal("0")
    rate = Decimal(count) / Decimal(sales_count) * Decimal("100") if sales_count else Decimal("0")
    return {"summary": {"total_returns": count, "total_refunded": q(refunded), "average_refund": q(refunded / count if count else 0), "return_rate": q(rate), "returned_quantity": q(quantity), "sales_count": sales_count}, "refund_methods": methods, "returned_products": products, "reasons": reasons, "processors": processors, "returns": details}

def get_inventory_overview_report(*, business, branch=None):
    from inventory.models import Stock
    from products.models import Product
    products = Product.objects.filter(business=business, is_active=True, track_stock=True).select_related("category", "brand", "unit")
    stocks = Stock.objects.filter(business=business)
    if branch: stocks = stocks.filter(branch=branch)
    stock_map = {}
    for stock in stocks.only("product_id", "quantity"):
        stock_map[stock.product_id] = stock_map.get(stock.product_id, Decimal("0")) + stock.quantity
    rows=[]; total_quantity=Decimal("0"); total_value=Decimal("0"); counts={"low_stock":0,"out_of_stock":0,"healthy":0}
    q=lambda value: str(value.quantize(Decimal("0.01")))
    for product in products:
        quantity=stock_map.get(product.id, Decimal("0")); cost=product.cost_price or Decimal("0"); level=product.reorder_level or Decimal("0")
        value=quantity*cost; total_quantity+=quantity; total_value+=value
        status="out_of_stock" if quantity<=0 else ("low_stock" if level>0 and quantity<=level else "healthy")
        counts[status]+=1; suggestion=max(level-quantity, Decimal("0"))
        rows.append({"product_id":product.id,"product_name":product.name,"sku":product.sku,"category":product.category.name if product.category_id else None,"brand":product.brand.name if product.brand_id else None,"unit":product.unit.name if product.unit_id else None,"quantity":q(quantity),"cost_price":q(cost),"stock_value":q(value),"reorder_level":q(level),"reorder_quantity":q(suggestion),"status":status})
    low=[row for row in rows if row["status"]=="low_stock"]; out=[row for row in rows if row["status"]=="out_of_stock"]
    reorder=sorted((row for row in rows if Decimal(row["reorder_quantity"])>0),key=lambda row:(-Decimal(row["reorder_quantity"]),row["product_id"]))
    rows.sort(key=lambda row:(-Decimal(row["stock_value"]),row["product_id"]))
    return {"summary":{"tracked_products":len(rows),"total_quantity":q(total_quantity),"stock_value":q(total_value),"low_stock_count":counts["low_stock"],"out_of_stock_count":counts["out_of_stock"],"healthy_stock_count":counts["healthy"],"reorder_count":len(reorder)},"low_stock":low,"out_of_stock":out,"reorder_suggestions":reorder,"products":rows}

def get_inventory_movement_report(*, business, branch=None, date_from=None, date_to=None):
    from inventory.models import Stock, StockTransaction
    from products.models import Product
    transactions = StockTransaction.objects.filter(business=business).select_related("product", "branch", "created_by")
    if branch: transactions = transactions.filter(branch=branch)
    if date_from: transactions = transactions.filter(created_at__date__gte=date_from)
    if date_to: transactions = transactions.filter(created_at__date__lte=date_to)
    q=lambda value:str((value or Decimal("0")).quantize(Decimal("0.01")))
    stock_in=Decimal("0"); stock_out=Decimal("0")
    for quantity in transactions.values_list("quantity", flat=True):
        if quantity>0: stock_in+=quantity
        elif quantity<0: stock_out+=abs(quantity)
    type_rows=transactions.values("transaction_type").annotate(transaction_count=Count("id"),net_quantity=Sum("quantity")).order_by("transaction_type")
    movement_types=[{"transaction_type":r["transaction_type"],"transaction_count":r["transaction_count"],"net_quantity":q(r["net_quantity"])} for r in type_rows]
    damaged={}; damaged_quantity=Decimal("0"); damaged_value=Decimal("0")
    for transaction in transactions.filter(transaction_type="damage").select_related("product"):
        quantity=abs(transaction.quantity); value=quantity*(transaction.product.cost_price or Decimal("0")); damaged_quantity+=quantity; damaged_value+=value
        row=damaged.setdefault(transaction.product_id,{"product_id":transaction.product_id,"product_name":transaction.product.name,"sku":transaction.product.sku,"quantity":Decimal("0"),"value":Decimal("0")})
        row["quantity"]+=quantity; row["value"]+=value
    damaged_rows=[{**row,"quantity":q(row["quantity"]),"value":q(row["value"])} for row in damaged.values()]
    damaged_rows.sort(key=lambda row:(-Decimal(row["value"]),row["product_id"]))
    movements=[]
    for transaction in transactions.order_by("-created_at")[:200]:
        user=(transaction.created_by.get_full_name().strip() or transaction.created_by.username) if transaction.created_by else None
        movements.append({"id":transaction.id,"product_id":transaction.product_id,"product_name":transaction.product.name,"sku":transaction.product.sku,"branch":transaction.branch.name if transaction.branch_id else None,"transaction_type":transaction.transaction_type,"quantity":q(transaction.quantity),"reference":transaction.reference or "","notes":transaction.notes or "","created_by":user,"created_at":transaction.created_at.isoformat()})
    stock_fields={field.name for field in Stock._meta.get_fields()}; warehouse_supported="warehouse" in stock_fields; warehouses=[]
    if warehouse_supported:
        warehouse_stock=Stock.objects.filter(business=business,warehouse__isnull=False).select_related("warehouse","product")
        if branch: warehouse_stock=warehouse_stock.filter(branch=branch)
        warehouse_map={}
        for stock in warehouse_stock:
            row=warehouse_map.setdefault(stock.warehouse_id,{"warehouse_id":stock.warehouse_id,"warehouse_name":stock.warehouse.name,"products":set(),"quantity":Decimal("0"),"stock_value":Decimal("0")})
            row["products"].add(stock.product_id); row["quantity"]+=stock.quantity; row["stock_value"]+=stock.quantity*(stock.product.cost_price or Decimal("0"))
        warehouses=[{"warehouse_id":r["warehouse_id"],"warehouse_name":r["warehouse_name"],"product_count":len(r["products"]),"quantity":q(r["quantity"]),"stock_value":q(r["stock_value"])} for r in warehouse_map.values()]
        warehouses.sort(key=lambda row:(-Decimal(row["stock_value"]),row["warehouse_id"]))
    expiry_supported="expiry_date" in {field.name for field in Product._meta.get_fields()}; expiry=[]
    if expiry_supported:
        from django.utils import timezone
        for product in Product.objects.filter(business=business,is_active=True,expiry_date__isnull=False).order_by("expiry_date"):
            days=(product.expiry_date-timezone.localdate()).days
            expiry.append({"product_id":product.id,"product_name":product.name,"sku":product.sku,"expiry_date":product.expiry_date.isoformat(),"days_remaining":days,"status":"expired" if days<0 else ("expiring_soon" if days<=30 else "valid")})
    return {"summary":{"total_transactions":transactions.count(),"stock_in":q(stock_in),"stock_out":q(stock_out),"damaged_quantity":q(damaged_quantity),"damaged_value":q(damaged_value)},"capabilities":{"warehouse_reporting":warehouse_supported,"expiry_reporting":expiry_supported},"movement_types":movement_types,"movements":movements,"damaged_products":damaged_rows,"warehouses":warehouses,"expiry":expiry}

def get_purchase_supplier_report(*, business, branch=None, date_from=None, date_to=None):
    from suppliers.models import Purchase, PurchaseReturn, Supplier, SupplierPayment, SupplierRefund
    purchases=Purchase.objects.filter(business=business,status="received").select_related("supplier","branch")
    payments=SupplierPayment.objects.filter(business=business)
    returns=PurchaseReturn.objects.filter(business=business,status="completed")
    refunds=SupplierRefund.objects.filter(purchase_return__business=business)
    if branch:
        purchases=purchases.filter(branch=branch);payments=payments.filter(branch=branch);returns=returns.filter(branch=branch);refunds=refunds.filter(purchase_return__branch=branch)
    if date_from:
        purchases=purchases.filter(purchase_date__date__gte=date_from);payments=payments.filter(payment_date__date__gte=date_from);returns=returns.filter(completed_at__date__gte=date_from);refunds=refunds.filter(created_at__date__gte=date_from)
    if date_to:
        purchases=purchases.filter(purchase_date__date__lte=date_to);payments=payments.filter(payment_date__date__lte=date_to);returns=returns.filter(completed_at__date__lte=date_to);refunds=refunds.filter(created_at__date__lte=date_to)
    q=lambda value:str((value or Decimal("0")).quantize(Decimal("0.01")))
    p=purchases.aggregate(count=Count("id"),subtotal=Sum("subtotal"),tax=Sum("tax_amount"),total=Sum("total_amount"))
    purchase_total=p["total"] or Decimal("0"); payment_total=payments.aggregate(v=Sum("amount"))["v"] or Decimal("0"); return_total=returns.aggregate(v=Sum("total_amount"))["v"] or Decimal("0"); refund_total=refunds.aggregate(v=Sum("amount"))["v"] or Decimal("0")
    operational=purchase_total-payment_total-return_total+refund_total
    supplier_rows=[]
    for supplier in Supplier.objects.filter(business=business,is_active=True):
        sp=purchases.filter(supplier=supplier); sy=payments.filter(supplier=supplier); sr=returns.filter(supplier=supplier); sf=refunds.filter(purchase_return__supplier=supplier)
        pt=sp.aggregate(v=Sum("total_amount"))["v"] or Decimal("0"); py=sy.aggregate(v=Sum("amount"))["v"] or Decimal("0"); rt=sr.aggregate(v=Sum("total_amount"))["v"] or Decimal("0"); rf=sf.aggregate(v=Sum("amount"))["v"] or Decimal("0")
        if not any((pt,py,rt,rf)): continue
        supplier_rows.append({"supplier_id":supplier.id,"supplier_name":supplier.name,"phone":supplier.phone or "","purchase_count":sp.count(),"purchase_total":q(pt),"payments":q(py),"returns":q(rt),"refunds":q(rf),"outstanding":q(pt-py-rt+rf)})
    supplier_rows.sort(key=lambda row:(-Decimal(row["purchase_total"]),row["supplier_id"]))
    trend=purchases.annotate(day=TruncDate("purchase_date")).values("day").annotate(purchase_count=Count("id"),total=Sum("total_amount")).order_by("day")
    purchase_trend=[{"date":r["day"].isoformat() if r["day"] else "Unscheduled","purchase_count":r["purchase_count"],"total":q(r["total"])} for r in trend]
    method_rows=payments.values("payment_method").annotate(payment_count=Count("id"),total=Sum("amount")).order_by("-total","payment_method")
    methods=[{"payment_method":r["payment_method"],"payment_count":r["payment_count"],"total":q(r["total"])} for r in method_rows]
    recent=[{"purchase_id":obj.id,"purchase_number":obj.purchase_number,"supplier_id":obj.supplier_id,"supplier_name":obj.supplier.name,"branch":obj.branch.name if obj.branch_id else None,"status":obj.status,"payment_status":obj.payment_status,"subtotal":q(obj.subtotal),"tax_amount":q(obj.tax_amount),"total_amount":q(obj.total_amount),"purchase_date":obj.purchase_date.isoformat()} for obj in purchases.order_by("-purchase_date")[:100]]
    accounting_ap=Decimal("0"); account_found=False
    try:
        from accounting.models import Account, JournalLine
        account=Account.objects.filter(business=business,code="2000",is_active=True).first()
        if account:
            account_found=True; lines=JournalLine.objects.filter(entry__business=business,entry__status="posted",account=account)
            if branch: lines=lines.filter(entry__branch=branch)
            if date_to: lines=lines.filter(entry__entry_date__lte=date_to)
            totals=lines.aggregate(debit=Sum("debit"),credit=Sum("credit")); accounting_ap=(totals["credit"] or Decimal("0"))-(totals["debit"] or Decimal("0"))
    except (LookupError, ImportError):
        account_found=False
    difference=operational-accounting_ap
    return {"summary":{"purchase_count":p["count"] or 0,"purchase_subtotal":q(p["subtotal"]),"purchase_tax":q(p["tax"]),"purchase_total":q(purchase_total),"supplier_payments":q(payment_total),"purchase_returns":q(return_total),"supplier_refunds":q(refund_total),"outstanding_payable":q(operational)},"ap_reconciliation":{"account_found":account_found,"operational_ap":q(operational),"accounting_ap":q(accounting_ap),"difference":q(difference),"reconciled":difference.quantize(Decimal("0.01"))==Decimal("0.00")},"top_suppliers":supplier_rows[:10],"suppliers":supplier_rows,"purchase_trend":purchase_trend,"payment_methods":methods,"recent_purchases":recent}

def get_customer_credit_report(*, business, branch=None, date_from=None, date_to=None):
    from django.utils import timezone
    from customers.models import Customer, CustomerDebtTransaction
    as_of=date_to or timezone.localdate(); q=lambda value:str((value or Decimal("0")).quantize(Decimal("0.01")))
    fields={field.name for field in CustomerDebtTransaction._meta.get_fields()}; has_branch="branch" in fields; has_method="payment_method" in fields
    sales=Sale.objects.filter(business=business,status="completed",customer__isnull=False)
    if branch:sales=sales.filter(branch=branch)
    if date_from:sales=sales.filter(created_at__date__gte=date_from)
    if date_to:sales=sales.filter(created_at__date__lte=date_to)
    repayments=CustomerDebtTransaction.objects.filter(business=business,transaction_type="repayment")
    if branch: repayments=repayments.filter(branch=branch) if has_branch else repayments.none()
    if date_from:repayments=repayments.filter(created_at__date__gte=date_from)
    if date_to:repayments=repayments.filter(created_at__date__lte=date_to)
    debts=CustomerDebtTransaction.objects.filter(business=business).order_by("created_at","id")
    if date_to: debts=debts.filter(created_at__date__lte=as_of)
    if branch: debts=debts.filter(branch=branch) if has_branch else debts.filter(sale__branch=branch)
    aging={key:Decimal("0") for key in ("current","days_1_30","days_31_60","days_61_90","days_90_plus")}
    rows=[];outstanding=overdue=credit_limits=Decimal("0");debt_count=overdue_count=0
    for customer in Customer.objects.filter(business=business,is_active=True).order_by("name"):
        tx=list(debts.filter(customer=customer)); credits=[x for x in tx if x.transaction_type=="credit_sale"]
        pool=sum((x.amount for x in tx if x.transaction_type in {"repayment","credit_reversal"}),Decimal("0"))
        adjustments=sum((x.amount for x in tx if x.transaction_type=="adjustment"),Decimal("0"))
        ca={key:Decimal("0") for key in aging};oldest=None
        for credit in credits:
            amount=credit.amount
            if pool>=amount:pool-=amount;continue
            remaining=amount-pool;pool=Decimal("0");due=credit.due_date
            if not due or due>=as_of:key="current"
            else:
                days=(as_of-due).days
                key="days_1_30" if days<=30 else ("days_31_60" if days<=60 else ("days_61_90" if days<=90 else "days_90_plus"))
                oldest=due if oldest is None or due<oldest else oldest
            ca[key]+=remaining
        ca["current"]=max(ca["current"]+adjustments,Decimal("0"))
        balance=sum(ca.values(),Decimal("0")); late=sum((ca[k] for k in aging if k!="current"),Decimal("0"))
        if balance>0:debt_count+=1
        if late>0:overdue_count+=1
        outstanding+=balance;overdue+=late
        for key in aging:aging[key]+=ca[key]
        limit=customer.credit_limit or Decimal("0")
        if customer.allow_credit and limit>0:credit_limits+=limit
        cs=sales.filter(customer=customer);cr=repayments.filter(customer=customer)
        rows.append({"customer_id":customer.id,"customer_name":customer.name,"phone":customer.phone or "","allow_credit":customer.allow_credit,"credit_limit":q(limit),"outstanding":q(balance),"overdue":q(late),"available_credit":q(max(limit-balance,Decimal("0"))),"credit_utilization":q(balance/limit*100 if limit else 0),"sales_count":cs.count(),"sales_total":q(cs.aggregate(v=Sum("total"))["v"]),"repayments":q(cr.aggregate(v=Sum("amount"))["v"]),"oldest_due_date":oldest.isoformat() if oldest else None,"aging":{k:q(v) for k,v in ca.items()}})
    top=sorted(rows,key=lambda row:(-Decimal(row["sales_total"]),row["customer_id"]))[:10]
    late_rows=sorted((r for r in rows if Decimal(r["overdue"])>0),key=lambda row:(-Decimal(row["overdue"]),row["customer_id"]))
    methods=[]
    if has_method:
        methods=[{"payment_method":r["payment_method"],"transaction_count":r["transaction_count"],"total":q(r["total"])} for r in repayments.values("payment_method").annotate(transaction_count=Count("id"),total=Sum("amount")).order_by("-total","payment_method")]
    accounting_ar=Decimal("0");found=False
    try:
        from accounting.models import Account, JournalLine
        account=Account.objects.filter(business=business,code="1100",is_active=True).first()
        if account:
            found=True;lines=JournalLine.objects.filter(entry__business=business,entry__status="posted",account=account)
            if branch:lines=lines.filter(entry__branch=branch)
            if date_to:lines=lines.filter(entry__entry_date__lte=date_to)
            totals=lines.aggregate(debit=Sum("debit"),credit=Sum("credit"));accounting_ar=(totals["debit"] or Decimal("0"))-(totals["credit"] or Decimal("0"))
    except (LookupError,ImportError):found=False
    difference=outstanding-accounting_ar
    return {"summary":{"customer_sales":q(sales.aggregate(v=Sum("total"))["v"]),"sales_count":sales.count(),"repayments":q(repayments.aggregate(v=Sum("amount"))["v"]),"repayment_count":repayments.count(),"outstanding_ar":q(outstanding),"overdue_ar":q(overdue),"customers_with_debt":debt_count,"overdue_customers":overdue_count,"total_credit_limit":q(credit_limits),"credit_utilization":q(outstanding/credit_limits*100 if credit_limits else 0),"as_of_date":as_of.isoformat()},"aging":{k:q(v) for k,v in aging.items()},"ar_reconciliation":{"account_found":found,"operational_ar":q(outstanding),"accounting_ar":q(accounting_ar),"difference":q(difference),"reconciled":difference.quantize(Decimal("0.01"))==Decimal("0.00")},"capabilities":{"debt_branch_field":has_branch,"repayment_payment_method":has_method},"top_customers":top,"overdue_customers":late_rows,"customers":rows,"repayment_methods":methods}

def get_profitability_report(*,business,branch=None,date_from=None,date_to=None):
    from sales.models import SaleItem,SaleReturn,SaleReturnItem
    zero=Decimal("0");q=lambda value:str((value or zero).quantize(Decimal("0.01")))
    sales=Sale.objects.filter(business=business,status="completed")
    if branch:sales=sales.filter(branch=branch)
    if date_from:sales=sales.filter(created_at__date__gte=date_from)
    if date_to:sales=sales.filter(created_at__date__lte=date_to)
    summary=sales.aggregate(subtotal=Sum("subtotal"),discount=Sum("discount"),tax=Sum("tax"),total=Sum("total"))
    gross=summary["subtotal"] or zero;discounts=summary["discount"] or zero;tax=summary["tax"] or zero;invoice=summary["total"] or zero
    returns=SaleReturn.objects.filter(business=business,status="completed")
    if branch:returns=returns.filter(branch=branch)
    if date_from:returns=returns.filter(created_at__date__gte=date_from)
    if date_to:returns=returns.filter(created_at__date__lte=date_to)
    return_items=SaleReturnItem.objects.filter(sale_return__in=returns).select_related("sale_item__product__category","sale_return__branch")
    returned_revenue=return_items.aggregate(v=Sum("refund_amount"))["v"] or zero;net_sales=gross-discounts-returned_revenue
    products={};categories={};branches={};estimated_cogs=zero;returned_cogs=zero
    for item in SaleItem.objects.filter(sale__in=sales).select_related("product__category","sale__branch"):
        quantity=item.quantity;revenue=quantity*item.unit_price-(item.discount or zero);cost=quantity*(item.product.cost_price or zero);estimated_cogs+=cost
        p=products.setdefault(item.product_id,{"product_id":item.product_id,"product_name":item.product.name,"sku":item.product.sku,"category":item.product.category.name if item.product.category_id else "Uncategorized","quantity":zero,"revenue":zero,"returns":zero,"estimated_cogs":zero})
        p["quantity"]+=quantity;p["revenue"]+=revenue;p["estimated_cogs"]+=cost
        cname=p["category"];c=categories.setdefault(cname,{"category":cname,"quantity":zero,"revenue":zero,"returns":zero,"estimated_cogs":zero});c["quantity"]+=quantity;c["revenue"]+=revenue;c["estimated_cogs"]+=cost
        bname=item.sale.branch.name if item.sale.branch_id else "No Branch";b=branches.setdefault(bname,{"branch":bname,"revenue":zero,"returns":zero,"estimated_cogs":zero});b["revenue"]+=revenue;b["estimated_cogs"]+=cost
    for item in return_items:
        product=item.sale_item.product;quantity=item.quantity;refund=item.refund_amount or zero;cost=quantity*(product.cost_price or zero);returned_cogs+=cost
        if product.id in products:products[product.id]["returns"]+=refund;products[product.id]["quantity"]-=quantity;products[product.id]["estimated_cogs"]-=cost
        cname=product.category.name if product.category_id else "Uncategorized"
        if cname in categories:categories[cname]["returns"]+=refund;categories[cname]["quantity"]-=quantity;categories[cname]["estimated_cogs"]-=cost
        bname=item.sale_return.branch.name if item.sale_return.branch_id else "No Branch"
        if bname in branches:branches[bname]["returns"]+=refund;branches[bname]["estimated_cogs"]-=cost
    def finish(rows,kind):
        result=[]
        for row in rows.values():
            revenue=row["revenue"]-row["returns"];profit=revenue-row["estimated_cogs"];margin=profit/revenue*100 if revenue else zero
            base={k:v for k,v in row.items() if k not in {"revenue","returns","estimated_cogs"}}
            if kind=="product":base.update({"gross_revenue":q(row["revenue"]),"returns":q(row["returns"]),"net_revenue":q(revenue)})
            else:base["revenue"]=q(revenue)
            if "quantity" in base:base["quantity"]=q(base["quantity"])
            base.update({"estimated_cogs":q(row["estimated_cogs"]),"gross_profit":q(profit),"margin":q(margin)});result.append(base)
        result.sort(key=lambda row:(-Decimal(row["gross_profit"]),str(row)));return result
    product_rows=finish(products,"product");category_rows=finish(categories,"category");branch_rows=finish(branches,"branch")
    net_cogs=estimated_cogs-returned_cogs;estimated_profit=net_sales-net_cogs
    ledger_sales=ledger_returns=ledger_cogs=zero;revenue_found=cogs_found=returns_found=False
    try:
        from accounting.models import Account,JournalLine
        def balance(account,normal):
            lines=JournalLine.objects.filter(entry__business=business,entry__status="posted",account=account)
            if branch:lines=lines.filter(entry__branch=branch)
            if date_from:lines=lines.filter(entry__entry_date__gte=date_from)
            if date_to:lines=lines.filter(entry__entry_date__lte=date_to)
            totals=lines.aggregate(debit=Sum("debit"),credit=Sum("credit"));debit=totals["debit"] or zero;credit=totals["credit"] or zero
            return credit-debit if normal=="credit" else debit-credit
        account=Account.objects.filter(business=business,code="4000",is_active=True).first()
        if account:revenue_found=True;ledger_sales=balance(account,"credit")
        account=Account.objects.filter(business=business,code="5000",is_active=True).first()
        if account:cogs_found=True;ledger_cogs=balance(account,"debit")
        account=Account.objects.filter(business=business,name__iexact="Sales Returns",is_active=True).first()
        if account:returns_found=True;ledger_returns=balance(account,"debit")
    except (LookupError,ImportError):pass
    ledger_net=ledger_sales-ledger_returns;ledger_profit=ledger_net-ledger_cogs
    return {"summary":{"gross_sales":q(gross),"discounts":q(discounts),"returns":q(returned_revenue),"net_sales":q(net_sales),"sales_tax":q(tax),"invoice_total":q(invoice),"estimated_cogs":q(net_cogs),"estimated_gross_profit":q(estimated_profit),"estimated_margin":q(estimated_profit/net_sales*100 if net_sales else zero)},"ledger":{"sales_revenue":q(ledger_sales),"sales_returns":q(ledger_returns),"net_sales":q(ledger_net),"cogs":q(ledger_cogs),"gross_profit":q(ledger_profit),"gross_margin":q(ledger_profit/ledger_net*100 if ledger_net else zero)},"reconciliation":{"revenue_account_found":revenue_found,"cogs_account_found":cogs_found,"returns_account_found":returns_found,"revenue_difference":q(net_sales-ledger_net),"cogs_difference":q(net_cogs-ledger_cogs),"gross_profit_difference":q(estimated_profit-ledger_profit)},"top_products":product_rows[:10],"low_margin_products":sorted(product_rows,key=lambda row:(Decimal(row["margin"]),row["product_id"]))[:10],"products":product_rows,"categories":category_rows,"branches":branch_rows}

def get_executive_business_report(*,business,branch=None,date_from=None,date_to=None):
    sales=get_sales_overview_report(business=business,branch=branch,date_from=date_from,date_to=date_to)
    profit=get_profitability_report(business=business,branch=branch,date_from=date_from,date_to=date_to)
    purchases=get_purchase_supplier_report(business=business,branch=branch,date_from=date_from,date_to=date_to)
    customers=get_customer_credit_report(business=business,branch=branch,date_from=date_from,date_to=date_to)
    inventory=get_inventory_overview_report(business=business,branch=branch)
    returns=get_returns_refunds_report(business=business,branch=branch,date_from=date_from,date_to=date_to)
    value=lambda x:Decimal(str(x or 0));q=lambda x:str(x.quantize(Decimal("0.01")))
    net=value(profit["summary"]["net_sales"]);gross_profit=value(profit["ledger"]["gross_profit"]);margin=value(profit["ledger"]["gross_margin"])
    purchases_total=value(purchases["summary"]["purchase_total"]);ar=value(customers["summary"]["outstanding_ar"]);overdue=value(customers["summary"]["overdue_ar"]);ap=value(purchases["summary"]["outstanding_payable"]);stock=value(inventory["summary"]["stock_value"]);return_total=value(returns["summary"]["total_refunded"])
    transaction_count=sales["summary"]["transaction_count"];average=net/transaction_count if transaction_count else Decimal("0")
    return_rate=return_total/(net+return_total)*100 if net+return_total>0 else Decimal("0");overdue_rate=overdue/ar*100 if ar>0 else Decimal("0")
    score=100;warnings=[]
    if margin<10:score-=25;warnings.append("Gross margin is below 10%.")
    elif margin<20:score-=10;warnings.append("Gross margin is below 20%.")
    if overdue_rate>50:score-=20;warnings.append("More than 50% of receivables are overdue.")
    elif overdue_rate>25:score-=10;warnings.append("Overdue receivables require attention.")
    if return_rate>10:score-=15;warnings.append("Return rate is above 10%.")
    elif return_rate>5:score-=5;warnings.append("Return rate is above 5%.")
    if ap>stock+ar:score-=15;warnings.append("Supplier liabilities exceed inventory plus receivables.")
    score=max(0,min(score,100));status="healthy" if score>=80 else ("watch" if score>=60 else "attention")
    top_customer=customers["top_customers"][0] if customers["top_customers"] else None;top_supplier=purchases["top_suppliers"][0] if purchases["top_suppliers"] else None;top_product=profit["top_products"][0] if profit["top_products"] else None
    customer_leader={"customer_id":top_customer["customer_id"],"customer_name":top_customer["customer_name"],"sales_total":top_customer["sales_total"],"outstanding":top_customer["outstanding"]} if top_customer else None
    supplier_leader={"supplier_id":top_supplier["supplier_id"],"supplier_name":top_supplier["supplier_name"],"purchase_total":top_supplier["purchase_total"],"outstanding":top_supplier["outstanding"]} if top_supplier else None
    product_leader={"product_id":top_product["product_id"],"product_name":top_product["product_name"],"revenue":top_product["net_revenue"],"gross_profit":top_product["gross_profit"],"margin":top_product["margin"]} if top_product else None
    ar_ok=customers["ar_reconciliation"]["reconciled"];ap_ok=purchases["ap_reconciliation"]["reconciled"];profit_ok=abs(value(profit["reconciliation"]["gross_profit_difference"]))<Decimal("0.01")
    alerts=list(warnings)
    if not ar_ok:alerts.append("Customer receivables do not reconcile with accounting AR.")
    if not ap_ok:alerts.append("Supplier balances do not reconcile with accounting AP.")
    if not profit_ok:alerts.append("Operational gross profit differs from accounting gross profit.")
    if customers["summary"]["overdue_customers"]>0:alerts.append(f'{customers["summary"]["overdue_customers"]} customer account(s) have overdue balances.')
    return {"summary":{"net_sales":q(net),"gross_profit":q(gross_profit),"gross_margin":q(margin),"purchases":q(purchases_total),"accounts_receivable":q(ar),"overdue_receivables":q(overdue),"accounts_payable":q(ap),"inventory_value":q(stock),"returns":q(return_total),"average_sale":q(average),"working_capital_exposure":q(stock+ar-ap),"return_rate":q(return_rate),"overdue_ar_rate":q(overdue_rate)},"health":{"score":score,"status":status,"alerts":alerts},"reconciliation":{"accounts_receivable":ar_ok,"accounts_payable":ap_ok,"profitability":profit_ok},"leaders":{"top_customer":customer_leader,"top_supplier":supplier_leader,"top_product":product_leader},"sales":{"summary":sales["summary"],"daily_sales":sales["daily_sales"],"payment_methods":sales["payment_breakdown"]},"profitability":{"summary":profit["summary"],"ledger":profit["ledger"],"branches":profit["branches"],"categories":profit["categories"]},"receivables":{"summary":customers["summary"],"aging":customers["aging"],"overdue_customers":customers["overdue_customers"][:10]},"payables":{"summary":purchases["summary"],"top_suppliers":purchases["top_suppliers"]},"inventory":{"summary":inventory["summary"],"low_stock":inventory["low_stock"][:10],"out_of_stock":inventory["out_of_stock"][:10]},"returns":{"summary":returns["summary"],"reasons":returns["reasons"]}}
