from django.db import migrations, models
import django.core.validators
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("businesses", "0004_businesssettings_onboarding")]

    operations = [
        migrations.AddField(
            model_name="business",
            name="logo_url",
            field=models.URLField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="receiptsettings",
            name="receipt_header",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.CreateModel(
            name="CashPOSSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("require_open_shift", models.BooleanField(default=True)),
                ("allow_negative_stock", models.BooleanField(default=False)),
                ("cash_out_approval_threshold", models.DecimalField(decimal_places=2, default=5000, max_digits=14, validators=[django.core.validators.MinValueValidator(0)])),
                ("require_cash_out_approval", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("business", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="cash_pos_settings", to="businesses.business")),
            ],
        ),
    ]
