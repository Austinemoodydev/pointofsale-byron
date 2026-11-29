from decimal import Decimal

from django.core.exceptions import ValidationError

from .services import (
    create_sale,
    add_sale_item,
    complete_sale,
    get_sale_receipt_data,
)


def process_pos_sale(
    *,
    business,
    branch,
    cashier,
    sale_number,
    items,
    payments,
):
    """
    Complete a POS transaction from cart to payment.

    items format:

    [
        {
            "product": product,
            "variant": variant,  # optional
            "quantity": 2,
        }
    ]

    payments format:

    [
        {
            "amount_received": "200.00",
            "payment_method": "cash",
        }
    ]
    """

    if not items:
        raise ValidationError(
            "Cart cannot be empty."
        )

    if not payments:
        raise ValidationError(
            "At least one payment is required."
        )

    sale = create_sale(
        business=business,
        branch=branch,
        cashier=cashier,
        sale_number=sale_number,
    )

    for item in items:

        product = item.get("product")
        variant = item.get("variant")
        quantity = item.get("quantity")

        if not product:
            raise ValidationError(
                "Product is required."
            )

        if quantity is None:
            raise ValidationError(
                f"Quantity is required for "
                f"{product.name}."
            )

        quantity = Decimal(str(quantity))

        if quantity <= 0:
            raise ValidationError(
                f"Quantity must be greater than zero "
                f"for {product.name}."
            )

        add_sale_item(
            sale=sale,
            product=product,
            variant=variant,
            quantity=quantity,
        )

    sale = complete_sale(
        sale=sale,
        payments=payments,
    )

    return get_sale_receipt_data(sale)
