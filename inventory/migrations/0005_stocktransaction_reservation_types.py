from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("inventory", "0004_warehouses")]
    operations = [
        migrations.AlterField(model_name="stocktransaction", name="transaction_type", field=models.CharField(choices=[("opening", "Opening Stock"), ("purchase", "Purchase"), ("sale", "Sale"), ("sale_return", "Sale Return"), ("purchase_return", "Purchase Return"), ("damage", "Damage"), ("adjustment", "Adjustment"), ("transfer_in", "Transfer In"), ("transfer_out", "Transfer Out"), ("reservation", "Payment Reservation"), ("reservation_release", "Reservation Release")], max_length=30)),
    ]
