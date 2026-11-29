from django.db import migrations


def create_clearing_accounts(apps, schema_editor):
    Account = apps.get_model("accounting", "Account")
    Business = apps.get_model("businesses", "Business")
    for business in Business.objects.all().iterator():
        for code, name in (("1030", "Card Clearing"), ("1110", "Cheques Receivable")):
            Account.objects.get_or_create(
                business=business,
                code=code,
                defaults={
                    "name": name,
                    "account_type": "asset",
                    "is_active": True,
                    "is_system": True,
                },
            )


class Migration(migrations.Migration):
    dependencies = [("accounting", "0003_journalentry_reversal_reason_and_more")]
    operations = [migrations.RunPython(create_clearing_accounts, migrations.RunPython.noop)]
