from django.db import migrations, models
import django.db.models.deletion

def backfill_branch(apps, schema_editor):
    Transaction = apps.get_model("customers", "CustomerDebtTransaction")
    for item in Transaction.objects.filter(branch__isnull=True, sale__isnull=False).select_related("sale"):
        if item.sale.branch_id:
            item.branch_id = item.sale.branch_id
            item.save(update_fields=["branch"])

class Migration(migrations.Migration):
    dependencies = [("customers", "0006_alter_customerdebttransaction_transaction_type")]
    operations = [
        migrations.AddField(model_name="customerdebttransaction", name="branch", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="customer_debt_transactions", to="businesses.branch")),
        migrations.AddField(model_name="customerdebttransaction", name="payment_method", field=models.CharField(blank=True, choices=[("cash", "Cash"), ("mpesa", "M-PESA"), ("bank", "Bank")], max_length=20, null=True)),
        migrations.RunPython(backfill_branch, migrations.RunPython.noop),
    ]
