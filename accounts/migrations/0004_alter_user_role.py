from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_user_commission_rate")]
    operations = [
        migrations.AlterField(
            model_name="user", name="role",
            field=models.CharField(choices=[("owner", "Owner"), ("manager", "Manager"), ("cashier", "Cashier"), ("stock_keeper", "Stock Keeper"), ("salesperson", "Salesperson")], default="cashier", max_length=30),
        ),
    ]
