from decimal import (
    Decimal,
    ROUND_FLOOR,
    ROUND_HALF_UP,
)

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta

from businesses.models import BusinessSettings

from .models import (
    CustomerLoyaltyAccount,
    CustomerLoyaltyTransaction,
    CustomerLoyaltyReservation,
    LoyaltyCampaign,
)


ZERO = Decimal("0.00")
MONEY = Decimal("0.01")


def money(value):
    return Decimal(str(value)).quantize(
        MONEY,
        rounding=ROUND_HALF_UP,
    )


def get_business_loyalty_settings(business):
    settings, _ = BusinessSettings.objects.get_or_create(
        business=business,
    )

    return settings


def loyalty_rules_payload(business):
    settings = get_business_loyalty_settings(
        business
    )

    return {
        "enabled": bool(
            settings.loyalty_enabled
        ),
        "spend_per_point": str(
            settings.loyalty_spend_per_point
        ),
        "minimum_sale_amount": str(
            settings.loyalty_minimum_sale_amount
        ),
        "points_expiry_days": int(
            settings.loyalty_points_expiry_days
        ),

        # Redemption configuration.
        "value_per_point": str(
            settings.loyalty_value_per_point
        ),
        "minimum_redemption_points": int(
            settings.loyalty_minimum_redemption_points
        ),
        "max_redemption_percent": str(
            settings.loyalty_max_redemption_percent
        ),
    }


def calculate_sale_loyalty_points(sale):
    settings = get_business_loyalty_settings(
        sale.business
    )

    if not settings.loyalty_enabled:
        return 0

    if not sale.customer_id:
        return 0

    # Earn only on the portion not funded by redeemed
    # loyalty value.
    sale_total = calculate_sale_earning_base(
        sale
    )

    spend_per_point = Decimal(
        str(settings.loyalty_spend_per_point)
    )

    minimum_sale = Decimal(
        str(settings.loyalty_minimum_sale_amount)
    )

    if spend_per_point <= ZERO:
        return 0

    if sale_total <= ZERO:
        return 0

    if sale_total < minimum_sale:
        return 0

    now = timezone.now()
    campaign = LoyaltyCampaign.objects.filter(
        business=sale.business, is_active=True,
        starts_at__lte=now, ends_at__gte=now,
    ).filter(Q(branch__isnull=True) | Q(branch=sale.branch)).order_by("-points_multiplier").first()
    multiplier = Decimal(str(campaign.points_multiplier)) if campaign else Decimal("1")
    points = (
        sale_total / spend_per_point
        * multiplier
    ).to_integral_value(
        rounding=ROUND_FLOOR
    )

    return max(
        int(points),
        0,
    )


def calculate_loyalty_redemption(
    *,
    business,
    account,
    sale_total,
    requested_points,
    available_points=None,
):
    """
    Calculate redemption from server-owned business rules.

    This function performs no database mutation.

    The POS may request a number of points, but it may
    never choose:
    - point monetary value
    - maximum redemption value
    - final amount due
    """
    settings = get_business_loyalty_settings(
        business
    )

    if not settings.loyalty_enabled:
        raise ValidationError(
            "The loyalty program is disabled."
        )

    if account.business_id != business.pk:
        raise ValidationError(
            "Loyalty account belongs to another business."
        )

    if not account.is_active:
        raise ValidationError(
            "This loyalty account is inactive."
        )

    try:
        requested_points = int(
            requested_points
        )
    except (TypeError, ValueError):
        raise ValidationError(
            "Enter a valid number of loyalty points."
        )

    if requested_points <= 0:
        raise ValidationError(
            "Redemption points must be greater than zero."
        )

    minimum_points = int(
        settings.loyalty_minimum_redemption_points
    )

    if requested_points < minimum_points:
        raise ValidationError(
            "The requested redemption is below the "
            "minimum redemption."
        )

    available_points = account.points_balance if available_points is None else int(available_points)
    if requested_points > available_points:
        raise ValidationError(
            "The customer does not have enough loyalty points."
        )

    sale_total = money(
        sale_total
    )

    if sale_total <= ZERO:
        raise ValidationError(
            "Loyalty cannot be redeemed on a zero-value sale."
        )

    point_value = money(
        settings.loyalty_value_per_point
    )

    if point_value <= ZERO:
        raise ValidationError(
            "The loyalty point value is invalid."
        )

    max_percent = Decimal(
        str(settings.loyalty_max_redemption_percent)
    )

    if (
        max_percent <= ZERO
        or max_percent > Decimal("100.00")
    ):
        raise ValidationError(
            "The maximum redemption percentage is invalid."
        )

    requested_value = money(
        Decimal(requested_points)
        * point_value
    )

    maximum_value = money(
        sale_total
        * max_percent
        / Decimal("100.00")
    )

    if requested_value > maximum_value:
        raise ValidationError(
            "The requested loyalty redemption exceeds "
            "the maximum allowed for this sale."
        )

    if requested_value > sale_total:
        raise ValidationError(
            "Loyalty redemption cannot exceed the sale total."
        )

    return {
        "points": requested_points,
        "value": requested_value,
        "sale_total": sale_total,
        "amount_due": money(
            sale_total - requested_value
        ),
        "point_value": point_value,
        "maximum_value": maximum_value,
    }


def _get_or_create_locked_account(sale):
    account = (
        CustomerLoyaltyAccount.objects
        .select_for_update()
        .filter(
            customer=sale.customer,
        )
        .first()
    )

    if account is None:
        try:
            CustomerLoyaltyAccount.objects.create(
                customer=sale.customer,
                business=sale.business,
            )
        except IntegrityError:
            # Another transaction may have created the
            # one-to-one account.
            pass

        account = (
            CustomerLoyaltyAccount.objects
            .select_for_update()
            .get(
                customer=sale.customer,
            )
        )

    if account.business_id != sale.business_id:
        raise ValidationError(
            "Customer loyalty account belongs "
            "to another business."
        )

    return account


@transaction.atomic
def award_sale_loyalty_points(
    *,
    sale,
    created_by=None,
):
    """
    Award loyalty once after a completed customer sale.

    The unique idempotency key provides a real database
    uniqueness boundary on MySQL without relying on
    conditional unique constraints.
    """
    from sales.models import Sale

    sale = (
        Sale.objects
        .select_for_update()
        .select_related(
            "business",
            "branch",
            "customer",
            "cashier",
        )
        .get(pk=sale.pk)
    )

    if sale.status != "completed":
        return None

    if not sale.customer_id:
        return None

    key = (
        f"loyalty:earn:sale:{sale.pk}"
    )

    existing = (
        CustomerLoyaltyTransaction.objects
        .select_for_update()
        .filter(
            idempotency_key=key,
        )
        .first()
    )

    if existing:
        return existing

    # Compatibility with any 9F-B earn row created before
    # the idempotency_key migration.
    existing = (
        CustomerLoyaltyTransaction.objects
        .select_for_update()
        .filter(
            business=sale.business,
            sale=sale,
            transaction_type="earn",
        )
        .order_by("id")
        .first()
    )

    if existing:
        if not existing.idempotency_key:
            existing.idempotency_key = key
            existing.save(
                update_fields=[
                    "idempotency_key",
                ]
            )

        return existing

    settings = get_business_loyalty_settings(
        sale.business
    )

    if not settings.loyalty_enabled:
        return None

    points = calculate_sale_loyalty_points(
        sale
    )

    if points <= 0:
        return None

    account = _get_or_create_locked_account(
        sale
    )

    if not account.is_active:
        return None

    # C2-B.6: re-check earning idempotency after account lock.
    #
    # This closes the same concurrency window as redemption:
    # never mutate the balance until the operation key has been
    # checked while holding the loyalty-account row lock.
    existing = (
        CustomerLoyaltyTransaction.objects
        .filter(
            idempotency_key=key,
        )
        .first()
    )

    if existing:
        return existing

    # Compatibility with any pre-idempotency earn row must also
    # be checked again after acquiring the account lock.
    existing = (
        CustomerLoyaltyTransaction.objects
        .filter(
            business=sale.business,
            sale=sale,
            transaction_type="earn",
        )
        .order_by("id")
        .first()
    )

    if existing:
        if not existing.idempotency_key:
            existing.idempotency_key = key
            existing.save(
                update_fields=[
                    "idempotency_key",
                ]
            )

        return existing

    account.points_balance += points
    account.lifetime_points_earned += points

    account.save(
        update_fields=[
            "points_balance",
            "lifetime_points_earned",
            "updated_at",
        ]
    )

    actor = created_by or sale.cashier

    try:
        return CustomerLoyaltyTransaction.objects.create(
            account=account,
            business=sale.business,
            branch=sale.branch,
            sale=sale,
            transaction_type="earn",
            points=points,
            balance_after=account.points_balance,
            reference=f"SALE-{sale.sale_number}",
            idempotency_key=key,
            notes=(
                "Points earned from completed "
                f"sale {sale.sale_number}."
            ),
            created_by=actor,
        )
    except IntegrityError:
        # Unique key protects against a concurrent second
        # insertion. Re-read the winning ledger row.
        return (
            CustomerLoyaltyTransaction.objects
            .get(
                idempotency_key=key,
            )
        )


@transaction.atomic
def reverse_returned_sale_loyalty_points(
    *,
    sales_return,
    created_by=None,
):
    """
    Reverse original EARN points proportionally when a
    return is completed.

    Redemption refunding is deliberately NOT performed
    here. That requires the final 9F-C2 sale-redemption
    contract.

    Safety:
    - completed returns only
    - one reversal operation per return
    - original earn only
    - cumulative reversal <= original earned points
    - customer balance never becomes negative
    """
    from sales.models import SaleReturn

    sales_return = (
        SaleReturn.objects
        .select_for_update()
        .select_related(
            "sale",
            "business",
            "branch",
            "returned_by",
        )
        .get(pk=sales_return.pk)
    )

    if sales_return.status != "completed":
        return None

    sale = sales_return.sale

    if not sale.customer_id:
        return None

    key = (
        "loyalty:return-reversal:return:"
        f"{sales_return.pk}"
    )

    existing = (
        CustomerLoyaltyTransaction.objects
        .select_for_update()
        .filter(
            idempotency_key=key,
        )
        .first()
    )

    if existing:
        return existing

    earn = (
        CustomerLoyaltyTransaction.objects
        .select_for_update()
        .filter(
            sale=sale,
            transaction_type="earn",
        )
        .order_by("id")
        .first()
    )

    if earn is None:
        return None

    original_points = max(
        int(earn.points),
        0,
    )

    if original_points <= 0:
        return None

    account = (
        CustomerLoyaltyAccount.objects
        .select_for_update()
        .get(
            pk=earn.account_id,
        )
    )

    sale_total = money(
        sale.total
    )

    if sale_total <= ZERO:
        return None

    # Current return subsystem stores refund value on the
    # return items, so calculate the authoritative return
    # value from those items.
    return_value = money(
        sum(
            (
                item.refund_amount
                for item
                in sales_return.items.all()
            ),
            ZERO,
        )
    )

    if return_value <= ZERO:
        return None

    previous_reversed = (
        CustomerLoyaltyTransaction.objects
        .filter(
            account=account,
            sale=sale,
            transaction_type="reversal",
            idempotency_key__startswith=(
                "loyalty:return-reversal:return:"
            ),
        )
    )

    previous_points = sum(
        abs(int(row.points))
        for row in previous_reversed
    )

    remaining_reversible = max(
        original_points - previous_points,
        0,
    )

    if remaining_reversible <= 0:
        return None

    proportional_points = int(
        (
            Decimal(original_points)
            * return_value
            / sale_total
        ).to_integral_value(
            rounding=ROUND_FLOOR
        )
    )

    # Detect cumulative completed return value using the
    # actual return-item refund amounts.
    completed_returns = (
        sale.returns
        .filter(
            status="completed",
        )
        .prefetch_related(
            "items",
        )
    )

    cumulative_return_value = ZERO

    for completed_return in completed_returns:
        cumulative_return_value += sum(
            (
                item.refund_amount
                for item
                in completed_return.items.all()
            ),
            ZERO,
        )

    cumulative_return_value = money(
        cumulative_return_value
    )

    if cumulative_return_value >= sale_total:
        points_to_reverse = (
            remaining_reversible
        )
    else:
        points_to_reverse = min(
            proportional_points,
            remaining_reversible,
        )

    # Never create a negative loyalty balance. If points
    # have already been spent, only the available balance
    # can currently be reversed.
    points_to_reverse = min(
        points_to_reverse,
        max(
            int(account.points_balance),
            0,
        ),
    )

    if points_to_reverse <= 0:
        return None

    account.points_balance -= points_to_reverse

    account.save(
        update_fields=[
            "points_balance",
            "updated_at",
        ]
    )

    actor = (
        created_by
        or sales_return.returned_by
    )

    try:
        return CustomerLoyaltyTransaction.objects.create(
            account=account,
            business=sales_return.business,
            branch=sales_return.branch,
            sale=sale,
            transaction_type="reversal",
            points=-points_to_reverse,
            balance_after=account.points_balance,
            reference=(
                f"RETURN-{sales_return.return_number}"
            ),
            idempotency_key=key,
            notes=(
                "Earned loyalty points reversed for "
                f"completed return "
                f"{sales_return.return_number}."
            ),
            created_by=actor,
        )
    except IntegrityError:
        return (
            CustomerLoyaltyTransaction.objects
            .get(
                idempotency_key=key,
            )
        )


# ==========================================================
# PHASE 9F-C2
# SALE REDEMPTION FOUNDATION
# ==========================================================

def get_sale_payable_total(sale):
    """
    Amount external payment tenders must settle.

    Sale.total remains the commercial sale value.
    Loyalty is not represented as SalePayment.
    """
    sale_total = money(
        sale.total
    )

    redemption_value = money(
        getattr(
            sale,
            "loyalty_redemption_value",
            ZERO,
        )
        or ZERO
    )

    if redemption_value < ZERO:
        raise ValidationError(
            "Loyalty redemption value cannot be negative."
        )

    if redemption_value > sale_total:
        raise ValidationError(
            "Loyalty redemption cannot exceed the sale total."
        )

    return money(
        sale_total - redemption_value
    )


def calculate_sale_earning_base(sale):
    """
    Points are earned on the portion of the sale that was
    not funded by redeemed loyalty value.

    This prevents earning new points on value paid using
    previously earned points.
    """
    return get_sale_payable_total(
        sale
    )


@transaction.atomic
def prepare_sale_loyalty_redemption(
    *,
    sale,
    requested_points,
):
    """
    Validate and snapshot a redemption onto a draft sale.

    No loyalty points are deducted here.

    Deduction happens only when the sale is actually
    completed, so:
    - abandoned drafts do not consume points
    - failed checkout does not consume points
    - retries remain safe

    Revalidation is performed again at commit time.
    """
    from sales.models import Sale

    sale = (
        Sale.objects
        .select_for_update()
        .select_related(
            "business",
            "branch",
            "customer",
        )
        .get(
            pk=sale.pk
        )
    )

    if sale.status != "draft":
        raise ValidationError(
            "Loyalty redemption can only be prepared "
            "for a draft sale."
        )

    if not sale.customer_id and requested_points not in (None, "", 0, "0"):
        raise ValidationError(
            "Select a customer before redeeming "
            "loyalty points."
        )

    if requested_points in (
        None,
        "",
        0,
        "0",
    ):
        CustomerLoyaltyReservation.objects.filter(sale=sale, status="active").update(status="released")
        sale.loyalty_points_redeemed = 0
        sale.loyalty_redemption_value = ZERO

        sale.save(
            update_fields=[
                "loyalty_points_redeemed",
                "loyalty_redemption_value",
                "updated_at",
            ]
        )

        return {
            "points": 0,
            "value": ZERO,
            "sale_total": money(
                sale.total
            ),
            "amount_due": money(
                sale.total
            ),
        }

    account = (
        CustomerLoyaltyAccount.objects
        .select_for_update()
        .filter(
            customer_id=sale.customer_id,
            business_id=sale.business_id,
        )
        .first()
    )

    if account is None:
        raise ValidationError(
            "This customer does not have a loyalty account."
        )

    reserved_elsewhere = CustomerLoyaltyReservation.objects.filter(
        account=account, status="active", expires_at__gt=timezone.now()
    ).exclude(sale=sale).aggregate(total=Sum("points"))["total"] or 0
    result = calculate_loyalty_redemption(
        business=sale.business,
        account=account,
        sale_total=sale.total,
        requested_points=requested_points,
        available_points=account.points_balance - reserved_elsewhere,
    )

    sale.loyalty_points_redeemed = result[
        "points"
    ]

    sale.loyalty_redemption_value = result[
        "value"
    ]

    sale.save(
        update_fields=[
            "loyalty_points_redeemed",
            "loyalty_redemption_value",
            "updated_at",
        ]
    )

    CustomerLoyaltyReservation.objects.update_or_create(
        sale=sale,
        defaults={"account": account, "points": result["points"], "value": result["value"], "status": "active", "expires_at": timezone.now() + timedelta(minutes=15)},
    )

    return result


@transaction.atomic
def commit_sale_loyalty_redemption(
    *,
    sale,
    created_by=None,
):
    """
    Deduct the redemption exactly once after the sale has
    reached completed status.

    The operation is protected by:
        loyalty:redeem:sale:<sale.pk>

    The server revalidates the customer's CURRENT balance
    and CURRENT business rules while holding the account
    lock.

    This prevents:
    - stale browser balances
    - two tills spending the same points
    - duplicate checkout retries
    """
    from sales.models import Sale

    sale = (
        Sale.objects
        .select_for_update()
        .select_related(
            "business",
            "branch",
            "customer",
            "cashier",
        )
        .get(
            pk=sale.pk
        )
    )

    if sale.status != "completed":
        raise ValidationError(
            "Loyalty redemption can only be committed "
            "after sale completion."
        )

    requested_points = int(
        sale.loyalty_points_redeemed or 0
    )

    redemption_value = money(
        sale.loyalty_redemption_value or ZERO
    )

    if requested_points <= 0:
        if redemption_value != ZERO:
            raise ValidationError(
                "Sale loyalty redemption snapshot "
                "is inconsistent."
            )

        return None

    if redemption_value <= ZERO:
        raise ValidationError(
            "Sale loyalty redemption snapshot "
            "is invalid."
        )

    if not sale.customer_id:
        raise ValidationError(
            "A redeemed sale must have a customer."
        )

    key = (
        f"loyalty:redeem:sale:{sale.pk}"
    )

    existing = (
        CustomerLoyaltyTransaction.objects
        .select_for_update()
        .filter(
            idempotency_key=key,
        )
        .first()
    )

    if existing:
        return existing

    account = (
        CustomerLoyaltyAccount.objects
        .select_for_update()
        .filter(
            customer_id=sale.customer_id,
            business_id=sale.business_id,
        )
        .first()
    )

    if account is None:
        raise ValidationError(
            "Customer loyalty account was not found."
        )

    # C2-B.6: re-check redemption idempotency after account lock.
    #
    # The first lookup can legitimately miss while another
    # transaction is waiting to acquire this same loyalty account
    # lock. Once this lock has been acquired, check again BEFORE
    # changing points_balance or lifetime_points_redeemed.
    existing = (
        CustomerLoyaltyTransaction.objects
        .filter(
            idempotency_key=key,
        )
        .first()
    )

    if existing:
        return existing

    # Recalculate using CURRENT authoritative rules and
    # CURRENT locked balance.
    reservation = CustomerLoyaltyReservation.objects.select_for_update().filter(sale=sale, status="active").first()
    reserved_elsewhere = CustomerLoyaltyReservation.objects.filter(
        account=account, status="active", expires_at__gt=timezone.now()
    ).exclude(sale=sale).aggregate(total=Sum("points"))["total"] or 0
    result = calculate_loyalty_redemption(
        business=sale.business,
        account=account,
        sale_total=sale.total,
        requested_points=requested_points,
        available_points=account.points_balance - reserved_elsewhere,
    )

    if money(result["value"]) != redemption_value:
        raise ValidationError(
            "Loyalty redemption rules changed before "
            "checkout completed. Review the redemption "
            "and try again."
        )

    if account.points_balance < requested_points:
        raise ValidationError(
            "The customer no longer has enough "
            "loyalty points."
        )

    account.points_balance -= requested_points
    account.lifetime_points_redeemed += requested_points

    if account.points_balance < 0:
        raise ValidationError(
            "Loyalty balance cannot become negative."
        )

    account.save(
        update_fields=[
            "points_balance",
            "lifetime_points_redeemed",
            "updated_at",
        ]
    )
    if reservation:
        reservation.status = "committed"
        reservation.save(update_fields=["status", "updated_at"])

    actor = created_by or sale.cashier

    try:
        # A nested savepoint prevents a duplicate-key race from
        # poisoning the surrounding sale-completion transaction.
        with transaction.atomic():
            return CustomerLoyaltyTransaction.objects.create(
                account=account,
                business=sale.business,
                branch=sale.branch,
                sale=sale,
                transaction_type="redeem",
                points=-requested_points,
                balance_after=account.points_balance,
                reference=f"SALE-{sale.sale_number}",
                idempotency_key=key,
                notes=(
                    f"{requested_points} loyalty points "
                    f"redeemed for value "
                    f"{redemption_value} on sale "
                    f"{sale.sale_number}."
                ),
                created_by=actor,
            )

    except IntegrityError:
        return (
            CustomerLoyaltyTransaction.objects
            .get(
                idempotency_key=key,
            )
        )


def release_sale_loyalty_reservation(sale):
    CustomerLoyaltyReservation.objects.filter(sale=sale, status="active").update(status="released")


@transaction.atomic
def restore_returned_redemption_points(*, sales_return, created_by=None):
    """Restore the proportional redeemed points for a completed return, once."""
    from sales.models import SaleReturn

    sales_return = (
        SaleReturn.objects.select_for_update()
        .select_related("sale", "sale__customer", "business", "branch")
        .prefetch_related("items")
        .get(pk=sales_return.pk)
    )
    sale = sales_return.sale
    if sales_return.status != "completed" or not sale.customer_id:
        return None
    redeemed = int(sale.loyalty_points_redeemed or 0)
    if redeemed <= 0 or money(sale.total) <= ZERO:
        return None
    key = f"loyalty:redemption-restore:return:{sales_return.pk}"
    existing = CustomerLoyaltyTransaction.objects.filter(idempotency_key=key).first()
    if existing:
        return existing

    returned_value = money(sum((item.refund_amount for item in sales_return.items.all()), ZERO))
    points = int((Decimal(redeemed) * returned_value / money(sale.total)).to_integral_value(rounding=ROUND_FLOOR))
    if returned_value >= money(sale.total):
        points = redeemed
    already_restored = CustomerLoyaltyTransaction.objects.filter(
        sale=sale, transaction_type="redemption_restore"
    ).aggregate(total=Sum("points"))["total"] or 0
    points = min(points, max(redeemed - int(already_restored), 0))
    if points <= 0:
        return None

    account = CustomerLoyaltyAccount.objects.select_for_update().get(
        customer_id=sale.customer_id, business_id=sale.business_id
    )
    account.points_balance += points
    account.save(update_fields=["points_balance", "updated_at"])
    return CustomerLoyaltyTransaction.objects.create(
        account=account, business=sale.business, branch=sales_return.branch,
        sale=sale, transaction_type="redemption_restore", points=points,
        balance_after=account.points_balance, reference=f"RETURN-{sales_return.return_number}",
        idempotency_key=key,
        notes=f"Redeemed points restored for return {sales_return.return_number}.",
        created_by=created_by or sales_return.returned_by,
    )


def get_sale_loyalty_summary(sale):
    """
    Stable receipt/API summary.

    Does not recalculate historical monetary value from
    today's BusinessSettings.
    """
    points = int(
        getattr(
            sale,
            "loyalty_points_redeemed",
            0,
        )
        or 0
    )

    value = money(
        getattr(
            sale,
            "loyalty_redemption_value",
            ZERO,
        )
        or ZERO
    )

    return {
        "points_redeemed": points,
        "redemption_value": value,
        "payable_total": get_sale_payable_total(
            sale
        ),
    }


@transaction.atomic
def expire_loyalty_points_for_account(*, account, as_of=None):
    """Expire unspent earned-point lots using FIFO consumption."""
    account = CustomerLoyaltyAccount.objects.select_for_update().select_related("business").get(pk=account.pk)
    settings = get_business_loyalty_settings(account.business)
    days = int(settings.loyalty_points_expiry_days or 0)
    if not settings.loyalty_enabled or days <= 0 or account.points_balance <= 0:
        return None
    as_of = as_of or timezone.now()
    key = f"loyalty:expiry:account:{account.pk}:{as_of.date().isoformat()}"
    existing = CustomerLoyaltyTransaction.objects.filter(idempotency_key=key).first()
    if existing:
        return existing

    lots = []
    for entry in account.transactions.order_by("created_at", "id"):
        if entry.transaction_type == "earn" and entry.points > 0:
            lots.append({"remaining": int(entry.points), "expires": entry.created_at + timedelta(days=days)})
        elif entry.points < 0:
            consume = abs(int(entry.points))
            for lot in lots:
                used = min(lot["remaining"], consume)
                lot["remaining"] -= used
                consume -= used
                if consume <= 0:
                    break
    expired = sum(lot["remaining"] for lot in lots if lot["expires"] <= as_of)
    expired = min(expired, int(account.points_balance))
    if expired <= 0:
        return None
    account.points_balance -= expired
    account.save(update_fields=["points_balance", "updated_at"])
    return CustomerLoyaltyTransaction.objects.create(
        account=account, business=account.business, transaction_type="expiry",
        points=-expired, balance_after=account.points_balance,
        reference=f"EXPIRY-{as_of.date().isoformat()}", idempotency_key=key,
        notes=f"{expired} loyalty points expired after {days} days.",
    )


def process_loyalty_expiry(*, as_of=None):
    processed = 0
    expired_points = 0
    queryset = CustomerLoyaltyAccount.objects.filter(
        is_active=True, business__settings__loyalty_enabled=True,
        business__settings__loyalty_points_expiry_days__gt=0,
    )
    for account in queryset.iterator():
        entry = expire_loyalty_points_for_account(account=account, as_of=as_of)
        if entry:
            processed += 1
            expired_points += abs(entry.points)
    return {"accounts": processed, "points": expired_points}


def get_loyalty_expiry_preview(account, *, as_of=None, within_days=30):
    settings = get_business_loyalty_settings(account.business)
    days = int(settings.loyalty_points_expiry_days or 0)
    if days <= 0:
        return {"points": 0, "expires_at": None}
    as_of = as_of or timezone.now()
    lots = []
    for entry in account.transactions.order_by("created_at", "id"):
        if entry.transaction_type == "earn" and entry.points > 0:
            lots.append({"remaining": int(entry.points), "expires": entry.created_at + timedelta(days=days)})
        elif entry.points < 0:
            consume = abs(int(entry.points))
            for lot in lots:
                used = min(lot["remaining"], consume)
                lot["remaining"] -= used
                consume -= used
                if consume <= 0:
                    break
    cutoff = as_of + timedelta(days=within_days)
    upcoming = [lot for lot in lots if lot["remaining"] > 0 and as_of < lot["expires"] <= cutoff]
    return {
        "points": sum(lot["remaining"] for lot in upcoming),
        "expires_at": min((lot["expires"] for lot in upcoming), default=None),
    }
