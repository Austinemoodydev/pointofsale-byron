from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from businesses.models import Branch, Business
from businesses.services import provision_business_settings
from sales.models import PaymentMethod
from inventory.models import Warehouse


User = get_user_model()


@transaction.atomic
def onboard_business(
    *,
    business_name,
    owner_first_name,
    owner_last_name,
    phone,
    password,
    branch_name="Main Branch",
):
    if User.objects.filter(Q(username=phone) | Q(phone=phone)).exists():
        raise ValueError("An account with this phone number already exists.")

    business = None
    try:
        business = Business.objects.create(
            name=business_name,
            phone=phone,
            currency="KES",
        )
        branch = Branch.objects.create(
            business=business,
            name=branch_name,
            phone=phone,
            is_active=True,
        )
        owner = User.objects.create_user(
            username=phone,
            phone=phone,
            password=password,
            first_name=owner_first_name,
            last_name=owner_last_name,
            role="owner",
            business=business,
            branch=branch,
        )
        warehouse = Warehouse.objects.create(
            business=business,
            branch=branch,
            name="Main Warehouse",
            code="MAIN",
            address=branch.address or "",
            is_default=True,
            is_active=True,
        )
        default_payment_methods = [
            {"name": "Cash", "method_type": "cash", "is_default": True},
            {"name": "M-PESA", "method_type": "mpesa", "is_default": False},
            {"name": "Bank", "method_type": "bank", "is_default": False},
            {"name": "Card", "method_type": "card", "is_default": False},
            {"name": "Cheque", "method_type": "cheque", "is_default": False, "requires_manager": True},
            {"name": "Credit", "method_type": "credit", "is_default": False},
        ]
        payment_methods = [
            PaymentMethod.objects.create(
                business=business,
                branch=None,
                **method,
            )
            for method in default_payment_methods
        ]
        settings = provision_business_settings(business=business)
    except Exception:
        # MyISAM ignores transaction rollbacks. Compensate explicitly until
        # production tables are migrated to a transactional engine.
        if business is not None:
            PaymentMethod.objects.filter(business=business).delete()
            User.objects.filter(business=business).delete()
            Branch.objects.filter(business=business).delete()
            business.delete()
        raise
    return {
        "business": business,
        "branch": branch,
        "owner": owner,
        "warehouse": warehouse,
        "payment_methods": payment_methods,
        **settings,
    }
