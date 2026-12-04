from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import TenantAccount


@transaction.atomic
def start_tenant_trial(*, business):
    account, _ = TenantAccount.objects.select_for_update().get_or_create(
        business=business,
    )
    if account.status != "trial" or account.trial_started_at:
        return account

    account.trial_started_at = timezone.now()
    account.trial_ends_at = account.trial_started_at + timedelta(days=14)
    account.grace_ends_at = account.trial_ends_at + timedelta(days=7)
    account.save(
        update_fields=[
            "trial_started_at",
            "trial_ends_at",
            "grace_ends_at",
            "updated_at",
        ],
    )
    return account
