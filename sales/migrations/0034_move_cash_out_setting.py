from django.db import migrations


def copy_cash_thresholds(apps, schema_editor):
    ReturnPolicy = apps.get_model("sales", "ReturnPolicy")
    CashPOSSettings = apps.get_model("businesses", "CashPOSSettings")
    for policy in ReturnPolicy.objects.all().iterator():
        CashPOSSettings.objects.update_or_create(
            business_id=policy.business_id,
            defaults={"cash_out_approval_threshold": policy.cash_out_approval_limit},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0005_business_logo_receipt_header_cash_pos_settings"),
        ("sales", "0033_paymentmethod"),
    ]

    operations = [
        migrations.RunPython(copy_cash_thresholds, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="returnpolicy",
            name="cash_out_approval_limit",
        ),
    ]
