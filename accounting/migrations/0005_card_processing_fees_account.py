from django.db import migrations


def create_fee_account(apps, schema_editor):
    Account = apps.get_model("accounting", "Account")
    Business = apps.get_model("businesses", "Business")
    for business in Business.objects.all().iterator():
        Account.objects.get_or_create(
            business=business,
            code="6105",
            defaults={"name": "Card Processing Fees", "account_type": "expense", "is_active": True, "is_system": True},
        )


class Migration(migrations.Migration):
    dependencies = [("accounting", "0004_card_and_cheque_accounts")]
    operations = [migrations.RunPython(create_fee_account, migrations.RunPython.noop)]
