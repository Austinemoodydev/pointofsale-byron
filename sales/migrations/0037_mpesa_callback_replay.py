from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("sales", "0036_mpesa_configuration_operations")]
    operations = [
        migrations.AddField(model_name="mpesacallbacklog", name="configuration", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="callback_logs", to="sales.mpesaconfiguration")),
        migrations.AddField(model_name="mpesacallbacklog", name="replayed_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="mpesacallbacklog", name="replayed_by", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="replayed_mpesa_callbacks", to="accounts.user")),
    ]
