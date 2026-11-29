from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sales", "0034_move_cash_out_setting")]
    operations = [
        migrations.AlterField(model_name="sale", name="status", field=models.CharField(choices=[("draft", "Draft"), ("payment_pending", "Payment Pending"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="draft", max_length=20)),
        migrations.AlterField(model_name="mpesastkrequest", name="status", field=models.CharField(choices=[("pending", "Pending"), ("success", "Success"), ("failed", "Failed"), ("cancelled", "Cancelled"), ("timed_out", "Timed Out"), ("manual_review", "Manual Review")], default="pending", max_length=20)),
        migrations.AddField(model_name="mpesastkrequest", name="reservation_reference", field=models.CharField(blank=True, max_length=120, null=True)),
        migrations.AddField(model_name="mpesastkrequest", name="reservation_released", field=models.BooleanField(default=False)),
    ]
