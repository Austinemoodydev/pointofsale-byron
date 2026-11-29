from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("sales", "0035_mpesa_payment_reservation")]
    operations = [
        migrations.AddField(model_name="mpesaconfiguration", name="connection_verified_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="mpesaconfiguration", name="production_activated_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="mpesaconfiguration", name="credentials_rotated_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.CreateModel(
            name="MpesaConfigurationAuditLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("created", "Created"), ("updated", "Updated"), ("credentials_rotated", "Credentials Rotated"), ("connection_verified", "Connection Verified"), ("production_activated", "Production Activated")], max_length=30)),
                ("changed_fields", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="accounts.user")),
                ("business", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="businesses.business")),
                ("configuration", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="audit_logs", to="sales.mpesaconfiguration")),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
