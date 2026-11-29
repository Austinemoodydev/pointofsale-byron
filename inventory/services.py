from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import (
    Stock,
    StockTransaction,
    VariantStock,
    Warehouse,
    StockTransfer,
)


def get_default_warehouse(*, business, branch):
    if branch.business_id != business.id:
        raise ValidationError("Branch does not belong to this business.")
    warehouse = Warehouse.objects.filter(
        business=business, branch=branch, is_default=True, is_active=True
    ).first()
    if not warehouse:
        raise ValidationError("No active default warehouse is configured for this branch.")
    return warehouse


@transaction.atomic
def record_stock_transaction(
    *,
    business,
    branch,
    product,
    transaction_type,
    quantity,
    created_by=None,
    reference=None,
    notes=None,
    variant=None,
    warehouse=None,
):
    """
    Record a stock movement and update current stock.

    Positive quantity = stock coming in.
    Negative quantity = stock going out.

    If variant is supplied, stock is tracked against
    that ProductVariant.

    If variant is None, normal product-level stock
    is used.
    """

    quantity = Decimal(str(quantity))

    if quantity == 0:
        raise ValidationError(
            "Stock transaction quantity cannot be zero."
        )

    if product.business_id != business.id:
        raise ValidationError(
            "Product does not belong to this business."
        )

    if branch.business_id != business.id:
        raise ValidationError(
            "Branch does not belong to this business."
        )

    warehouse = warehouse or get_default_warehouse(business=business, branch=branch)
    if warehouse.business_id != business.id or warehouse.branch_id != branch.id:
        raise ValidationError("Warehouse does not belong to this business and branch.")
    if not warehouse.is_active:
        raise ValidationError("Warehouse is inactive.")

    if variant is not None:
        if variant.business_id != business.id:
            raise ValidationError(
                "Variant does not belong to this business."
            )

        if variant.product_id != product.id:
            raise ValidationError(
                "Variant does not belong to this product."
            )

        stock, created = (
            VariantStock.objects
            .select_for_update()
            .get_or_create(
                business=business,
                branch=branch,
                warehouse=warehouse,
                product=product,
                variant=variant,
                defaults={
                    "quantity": Decimal("0"),
                },
            )
        )

    else:
        stock, created = (
            Stock.objects
            .select_for_update()
            .get_or_create(
                business=business,
                branch=branch,
                warehouse=warehouse,
                product=product,
                defaults={
                    "quantity": Decimal("0"),
                },
            )
        )

    new_quantity = stock.quantity + quantity

    if new_quantity < 0:
        item_name = product.name

        if variant is not None:
            item_name = (
                f"{product.name} "
                f"({variant.sku})"
            )

        raise ValidationError(
            f"Insufficient stock for "
            f"{item_name}. "
            f"Available: {stock.quantity}, "
            f"Requested: {abs(quantity)}."
        )

    stock.quantity = new_quantity

    stock.save(
        update_fields=[
            "quantity",
            "updated_at",
        ]
    )

    stock_transaction = StockTransaction.objects.create(
        business=business,
        branch=branch,
        warehouse=warehouse,
        product=product,
        variant=variant,
        transaction_type=transaction_type,
        quantity=quantity,
        reference=reference,
        notes=notes,
        created_by=created_by,
    )

    return stock, stock_transaction


@transaction.atomic
def transition_transfer(*, transfer, action, user, received_quantities=None):
    from django.utils import timezone
    transitions = {
        "approve": ("requested", "approved"),
        "dispatch": ("approved", "dispatched"),
        "mark_in_transit": ("dispatched", "in_transit"),
        "receive": (("dispatched", "in_transit"), "received"),
        "cancel": (("requested", "approved"), "cancelled"),
    }
    if action not in transitions:
        raise ValidationError("Unsupported transfer action.")
    expected, target = transitions[action]
    allowed = expected if isinstance(expected, tuple) else (expected,)
    transfer = StockTransfer.objects.select_for_update().prefetch_related("items__product", "items__variant").get(pk=transfer.pk)
    if transfer.status not in allowed:
        raise ValidationError(f"A {transfer.status} transfer cannot be {action.replace('_', ' ')}ed.")
    if action == "approve":
        transfer.approved_by = user; transfer.approved_at = timezone.now()
    elif action == "dispatch":
        for item in transfer.items.all():
            quantity = item.quantity_requested
            record_stock_transaction(business=transfer.business, branch=transfer.source.branch, warehouse=transfer.source, product=item.product, variant=item.variant, transaction_type="transfer_out", quantity=-quantity, created_by=user, reference=transfer.reference, notes=f"Dispatched to {transfer.destination.name}")
            item.quantity_dispatched = quantity; item.save(update_fields=["quantity_dispatched"])
        transfer.dispatched_by = user; transfer.dispatched_at = timezone.now()
    elif action == "receive":
        received_quantities = received_quantities or {}
        for item in transfer.items.all():
            quantity = Decimal(str(received_quantities.get(str(item.id), item.quantity_dispatched)))
            if quantity < 0 or quantity > item.quantity_dispatched:
                raise ValidationError("Received quantity cannot exceed dispatched quantity.")
            if quantity:
                record_stock_transaction(business=transfer.business, branch=transfer.destination.branch, warehouse=transfer.destination, product=item.product, variant=item.variant, transaction_type="transfer_in", quantity=quantity, created_by=user, reference=transfer.reference, notes=f"Received from {transfer.source.name}")
            item.quantity_received = quantity; item.save(update_fields=["quantity_received"])
        transfer.received_by = user; transfer.received_at = timezone.now()
    transfer.status = target; transfer.save()
    return transfer
