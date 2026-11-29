from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from accounting.services import (
    post_purchase_to_accounting,
    post_purchase_return_to_accounting,
    post_supplier_payment_to_accounting,
    post_supplier_refund_to_accounting,
)
from inventory.services import record_stock_transaction

from .models import (
    GoodsReceipt, GoodsReceiptItem, Purchase, PurchaseItem, PurchaseReturn,
    PurchaseReturnItem, SupplierInvoice, SupplierPayment,
    SupplierCreditNote, SupplierPaymentAllocation, SupplierRefund,
)


@transaction.atomic
def approve_purchase(*, purchase, approved_by):
    purchase = Purchase.objects.select_for_update().get(pk=purchase.pk)
    if purchase.status not in {"draft", "pending_approval"}:
        raise ValidationError("Only a draft or pending purchase can be approved.")
    purchase.status = "approved"; purchase.approved_by = approved_by; purchase.approved_at = timezone.now()
    purchase.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return purchase


@transaction.atomic
def post_goods_receipt(*, purchase, quantities, received_by, delivery_note_number="", notes=""):
    purchase = Purchase.objects.select_for_update().select_related("business", "branch", "supplier").get(pk=purchase.pk)
    if purchase.status not in {"approved", "partially_received"}:
        raise ValidationError("Only approved purchase orders can be received.")
    grn = GoodsReceipt.objects.create(
        purchase=purchase, grn_number="GRN-" + uuid4().hex[:10].upper(),
        delivery_note_number=delivery_note_number, notes=notes,
        received_by=received_by, status="draft",
    )
    received_any = False
    for item in purchase.items.select_for_update().select_related("product"):
        quantity = Decimal(str(quantities.get(str(item.id), quantities.get(item.id, 0))))
        remaining = item.quantity - item.quantity_received
        if quantity < 0 or quantity > remaining:
            raise ValidationError(f"Receipt quantity for {item.product.name} must be between 0 and {remaining}.")
        if quantity == 0:
            continue
        GoodsReceiptItem.objects.create(goods_receipt=grn, purchase_item=item, quantity=quantity)
        item.quantity_received += quantity
        item.save(update_fields=["quantity_received"])
        if item.product.track_stock:
            record_stock_transaction(
                business=purchase.business, branch=purchase.branch, product=item.product,
                transaction_type="purchase", quantity=quantity, created_by=received_by,
                reference=grn.grn_number, notes=f"GRN for {purchase.purchase_number}",
            )
        received_any = True
    if not received_any:
        raise ValidationError("Enter at least one receipt quantity.")
    fully_received = all(item.quantity_received >= item.quantity for item in purchase.items.all())
    purchase.status = "received" if fully_received else "partially_received"
    purchase.save(update_fields=["status", "updated_at"])
    grn.status = "posted"; grn.posted_at = timezone.now(); grn.save(update_fields=["status", "posted_at"])
    if fully_received:
        post_purchase_to_accounting(purchase=purchase, created_by=received_by)
    return grn


@transaction.atomic
def approve_supplier_invoice(*, invoice, approved_by):
    invoice = SupplierInvoice.objects.select_for_update().select_related("purchase").get(pk=invoice.pk)
    if invoice.status != "draft":
        raise ValidationError("Only draft supplier invoices can be approved.")
    if invoice.purchase.status not in {"received", "invoiced", "closed"}:
        raise ValidationError("The purchase order must be fully received before invoice approval.")
    invoice.status = "approved"; invoice.approved_by = approved_by; invoice.save(update_fields=["status", "approved_by"])
    invoice.purchase.status = "invoiced"; invoice.purchase.save(update_fields=["status", "updated_at"])
    return invoice


@transaction.atomic
def allocate_supplier_payment(*, payment, invoice, amount):
    payment = SupplierPayment.objects.select_for_update().get(pk=payment.pk)
    invoice = SupplierInvoice.objects.select_for_update().get(pk=invoice.pk)
    amount = Decimal(str(amount))
    if payment.supplier_id != invoice.supplier_id or payment.business_id != invoice.business_id:
        raise ValidationError("Payment and invoice must belong to the same supplier and business.")
    allocated_payment = payment.allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    allocated_invoice = invoice.allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if amount <= 0 or amount > payment.amount - allocated_payment or amount > invoice.total_amount - allocated_invoice:
        raise ValidationError("Allocation exceeds the unallocated payment or invoice balance.")
    allocation = SupplierPaymentAllocation.objects.create(payment=payment, invoice=invoice, amount=amount)
    paid = allocated_invoice + amount
    invoice.status = "paid" if paid >= invoice.total_amount else "partially_paid"
    invoice.save(update_fields=["status"])
    if invoice.status == "paid" and not invoice.purchase.invoices.exclude(status="paid").exists():
        invoice.purchase.status = "closed"; invoice.purchase.payment_status = "paid"
        invoice.purchase.save(update_fields=["status", "payment_status", "updated_at"])
    return allocation


@transaction.atomic
def calculate_purchase_totals(*, purchase):
    subtotal = Decimal("0.00")
    tax_total = Decimal("0.00")

    for item in purchase.items.all():
        quantity = Decimal(str(item.quantity))
        cost_price = Decimal(str(item.cost_price))
        tax_rate = Decimal(str(item.tax_rate or 0))

        if quantity <= 0:
            raise ValidationError(
                f"Quantity for {item.product.name} must be greater than zero."
            )
        if cost_price < 0:
            raise ValidationError(
                f"Cost price for {item.product.name} cannot be negative."
            )

        line_subtotal = quantity * cost_price
        line_tax = line_subtotal * tax_rate / Decimal("100")
        item.tax_amount = line_tax.quantize(Decimal("0.01"))
        item.total_amount = (line_subtotal + line_tax).quantize(Decimal("0.01"))
        item.save(update_fields=["tax_amount", "total_amount"])
        subtotal += line_subtotal
        tax_total += line_tax

    purchase.subtotal = subtotal.quantize(Decimal("0.01"))
    purchase.tax_amount = tax_total.quantize(Decimal("0.01"))
    purchase.total_amount = (subtotal + tax_total).quantize(Decimal("0.01"))
    purchase.save(
        update_fields=[
            "subtotal",
            "tax_amount",
            "total_amount",
            "updated_at",
        ]
    )
    return purchase


@transaction.atomic
def receive_purchase(*, purchase, received_by=None):
    """Receive a complete draft purchase and add it to branch stock."""

    purchase = (
        Purchase.objects
        .select_for_update()
        .select_related("business", "branch", "supplier")
        .get(pk=purchase.pk)
    )

    if purchase.status != "draft":
        raise ValidationError(
            "Only draft purchases can be received."
        )

    if not purchase.items.exists():
        raise ValidationError(
            "Cannot receive a purchase with no items."
        )

    if purchase.business_id != purchase.branch.business_id:
        raise ValidationError(
            "Purchase branch does not belong to the purchase business."
        )

    if purchase.supplier.business_id != purchase.business_id:
        raise ValidationError(
            "Supplier does not belong to this business."
        )

    calculate_purchase_totals(purchase=purchase)

    for item in purchase.items.select_related("product").all():

        if item.product.business_id != purchase.business_id:
            raise ValidationError(
                f"Product '{item.product.name}' "
                "does not belong to this business."
            )

        if item.quantity <= 0:
            raise ValidationError(
                f"Invalid quantity for {item.product.name}."
            )

        if not item.product.track_stock:
            continue

        record_stock_transaction(
            business=purchase.business,
            branch=purchase.branch,
            product=item.product,
            transaction_type="purchase",
            quantity=Decimal(item.quantity),
            created_by=received_by,
            reference=purchase.purchase_number,
            notes=f"Goods received from {purchase.supplier.name}",
        )

    purchase.status = "received"
    purchase.save(update_fields=["status", "updated_at"])
    post_purchase_to_accounting(purchase=purchase, created_by=received_by)

    return purchase


def get_supplier_balance(*, business, supplier):
    """Calculate how much the business currently owes a supplier."""

    total_purchases = (
        Purchase.objects
        .filter(
            business=business,
            supplier=supplier,
            status__in=["received", "invoiced", "closed"],
        )
        .aggregate(
            total=Sum("total_amount")
        )["total"]
        or Decimal("0")
    )

    total_payments = (
        SupplierPayment.objects
        .filter(
            business=business,
            supplier=supplier,
        )
        .aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0")
    )
    total_returns = (
        PurchaseReturn.objects.filter(business=business, supplier=supplier, status="completed").aggregate(total=Sum("total_amount"))["total"]
        or Decimal("0")
    )

    return {
        "total_purchases": total_purchases,
        "total_payments": total_payments,
        "balance": total_purchases - total_returns - total_payments,
    }


@transaction.atomic
def update_purchase_payment_status(*, purchase):
    """Set a purchase payment status from its recorded supplier payments."""
    purchase = Purchase.objects.select_for_update().get(pk=purchase.pk)
    total_paid = (
        SupplierPayment.objects
        .filter(business=purchase.business, purchase=purchase)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )
    total_amount = Decimal(str(purchase.total_amount))

    if total_paid <= 0:
        new_status = "unpaid"
    elif total_paid < total_amount:
        new_status = "partial"
    else:
        new_status = "paid"

    if purchase.payment_status != new_status:
        purchase.payment_status = new_status
        purchase.save(update_fields=["payment_status", "updated_at"])

    return purchase


@transaction.atomic
def record_supplier_payment(
    *,
    business,
    branch,
    supplier,
    amount,
    payment_method,
    created_by,
    purchase=None,
    reference=None,
    notes=None,
):
    """Record an allocated or general payment to a supplier."""
    amount = Decimal(str(amount)).quantize(Decimal("0.01"))

    if amount <= 0:
        raise ValidationError("Payment amount must be greater than zero.")
    if supplier.business_id != business.id:
        raise ValidationError("Supplier does not belong to this business.")
    if branch.business_id != business.id:
        raise ValidationError("Branch does not belong to this business.")
    if payment_method not in {"cash", "mpesa", "bank"}:
        raise ValidationError("Invalid supplier payment method.")

    supplier_balance = Decimal(str(get_supplier_balance(
        business=business,
        supplier=supplier,
    )["balance"]))
    if supplier_balance <= 0:
        raise ValidationError("This supplier has no outstanding balance.")
    if amount > supplier_balance:
        raise ValidationError(
            "Payment cannot exceed the supplier's outstanding balance."
        )

    if purchase is not None:
        purchase = (
            Purchase.objects
            .select_for_update()
            .filter(
                pk=purchase.pk,
                business=business,
                supplier=supplier,
                branch=branch,
            )
            .first()
        )
        if not purchase:
            raise ValidationError("Invalid purchase for this supplier.")
        if purchase.status != "received":
            raise ValidationError("Only received purchases can be paid.")

        purchase_paid = (
            SupplierPayment.objects
            .filter(business=business, purchase=purchase)
            .aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )
        purchase_balance = Decimal(str(purchase.total_amount)) - Decimal(str(purchase_paid))
        if purchase_balance <= 0:
            raise ValidationError("This purchase is already fully paid.")
        if amount > purchase_balance:
            raise ValidationError(
                "Payment cannot exceed the outstanding amount for this purchase."
            )

    payment = SupplierPayment.objects.create(
        business=business,
        branch=branch,
        supplier=supplier,
        purchase=purchase,
        amount=amount,
        payment_method=payment_method,
        reference=reference or None,
        notes=notes or None,
        created_by=created_by,
    )
    if purchase is not None:
        update_purchase_payment_status(purchase=purchase)
    post_supplier_payment_to_accounting(payment=payment)
    return payment


def generate_purchase_return_number():
    return f"PRN-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}"


@transaction.atomic
def create_purchase_return(*, purchase, items, reason, created_by):
    if purchase.status != "received":
        raise ValidationError("Only received purchases can be returned.")
    if not items:
        raise ValidationError("Purchase return requires at least one item.")
    purchase_return = PurchaseReturn.objects.create(business=purchase.business, branch=purchase.branch, supplier=purchase.supplier, purchase=purchase, return_number=generate_purchase_return_number(), reason=reason or "", created_by=created_by)
    subtotal = tax_total = total = Decimal("0.00")
    for item_data in items:
        purchase_item = PurchaseItem.objects.select_for_update().select_related("product").filter(id=item_data.get("purchase_item_id"), purchase=purchase).first()
        if not purchase_item:
            raise ValidationError("Invalid purchase item.")
        quantity = Decimal(str(item_data.get("quantity", "0")))
        if quantity <= 0:
            raise ValidationError("Return quantity must be greater than zero.")
        previously_returned = PurchaseReturnItem.objects.filter(purchase_item=purchase_item, purchase_return__status="completed").aggregate(total=Sum("quantity"))["total"] or Decimal("0.000")
        available = purchase_item.quantity - previously_returned
        if quantity > available:
            raise ValidationError(f"Cannot return {quantity}. Only {available} remains returnable for {purchase_item.product.name}.")
        line_subtotal = (quantity * purchase_item.cost_price).quantize(Decimal("0.01"))
        line_tax = (line_subtotal * purchase_item.tax_rate / Decimal("100")).quantize(Decimal("0.01"))
        line_total = line_subtotal + line_tax
        PurchaseReturnItem.objects.create(purchase_return=purchase_return, purchase_item=purchase_item, quantity=quantity, cost_price=purchase_item.cost_price, tax_rate=purchase_item.tax_rate, subtotal=line_subtotal, tax_amount=line_tax, total_amount=line_total)
        subtotal += line_subtotal; tax_total += line_tax; total += line_total
    purchase_return.subtotal = subtotal.quantize(Decimal("0.01")); purchase_return.tax_amount = tax_total.quantize(Decimal("0.01")); purchase_return.total_amount = total.quantize(Decimal("0.01"))
    purchase_return.save(update_fields=["subtotal", "tax_amount", "total_amount", "updated_at"])
    return purchase_return


@transaction.atomic
def complete_purchase_return(*, purchase_return, completed_by):
    purchase_return = PurchaseReturn.objects.select_for_update().select_related("business", "branch", "supplier", "purchase").get(pk=purchase_return.pk)
    if purchase_return.status != "draft":
        raise ValidationError("Only draft purchase returns can be completed.")
    items = purchase_return.items.select_related("purchase_item", "purchase_item__product").all()
    if not items:
        raise ValidationError("Purchase return has no items.")
    for item in items:
        product = item.purchase_item.product
        if product.track_stock:
            record_stock_transaction(business=purchase_return.business, branch=purchase_return.branch, product=product, transaction_type="purchase_return", quantity=-item.quantity, created_by=completed_by, reference=purchase_return.return_number, notes=f"Purchase return to {purchase_return.supplier.name}")
    purchase_return.status = "completed"; purchase_return.completed_by = completed_by; purchase_return.completed_at = timezone.now()
    purchase_return.save(update_fields=["status", "completed_by", "completed_at", "updated_at"])
    post_purchase_return_to_accounting(purchase_return=purchase_return, created_by=completed_by)
    SupplierCreditNote.objects.get_or_create(
        purchase_return=purchase_return,
        defaults={
            "supplier": purchase_return.supplier,
            "credit_number": f"CN-{purchase_return.return_number}",
            "amount": purchase_return.total_amount,
            "notes": purchase_return.reason or "Credit generated from purchase return",
        },
    )
    return purchase_return


@transaction.atomic
def record_supplier_refund(*, purchase_return, amount, payment_method, reference, received_by):
    if purchase_return.status != "completed":
        raise ValidationError("Supplier refund requires a completed purchase return.")
    amount = Decimal(str(amount)).quantize(Decimal("0.01"))
    if amount <= 0:
        raise ValidationError("Refund amount must be greater than zero.")
    if payment_method not in {"cash", "mpesa", "bank"}:
        raise ValidationError("Invalid refund payment method.")
    refunded = purchase_return.refunds.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    remaining = purchase_return.total_amount - refunded
    if amount > remaining:
        raise ValidationError(f"Refund exceeds remaining supplier credit. Remaining: {remaining}")
    refund = SupplierRefund.objects.create(purchase_return=purchase_return, amount=amount, payment_method=payment_method, reference=reference or "", received_by=received_by)
    post_supplier_refund_to_accounting(supplier_refund=refund)
    return refund
