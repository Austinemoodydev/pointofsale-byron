from decimal import Decimal

from django.core.exceptions import ValidationError


def get_discount_policy(user):
    if not user or not user.is_authenticated:
        return {"allowed": False, "unlimited": False, "max_percentage": Decimal("0.00")}
    if user.role == "owner":
        return {"allowed": True, "unlimited": True, "max_percentage": Decimal("100.00")}
    if user.role == "stock_keeper":
        return {"allowed": False, "unlimited": False, "max_percentage": Decimal("0.00")}
    if user.role in {"manager", "cashier"}:
        return {
            "allowed": bool(user.can_apply_discount),
            "unlimited": False,
            "max_percentage": Decimal(str(user.max_discount_percentage)),
        }
    return {"allowed": False, "unlimited": False, "max_percentage": Decimal("0.00")}


def validate_sale_discount_permission(*, user, sale, discounts):
    policy = get_discount_policy(user)
    if not policy["allowed"]:
        raise ValidationError("You are not allowed to apply discounts.")
    if policy["unlimited"]:
        return
    maximum = policy["max_percentage"]
    if maximum <= 0:
        raise ValidationError("Your discount limit is 0%.")
    items = {item.id: item for item in sale.items.all()}
    for data in discounts:
        item = items.get(data["item_id"])
        if not item:
            raise ValidationError("Sale item does not belong to this sale.")
        gross = item.quantity * item.unit_price
        if gross <= 0:
            continue
        percentage = Decimal(str(data["amount"])) / gross * Decimal("100")
        if percentage > maximum:
            raise ValidationError(
                f"Discount on {item.product.name} is {percentage:.2f}%. "
                f"Your maximum allowed discount is {maximum:.2f}%."
            )
