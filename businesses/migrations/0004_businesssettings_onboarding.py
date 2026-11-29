from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("businesses", "0003_businesssettings_receiptsettings_taxsettings")]

    operations = [
        migrations.AddField(
            model_name="businesssettings",
            name="onboarding_completed",
            field=models.BooleanField(default=True),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="businesssettings",
            name="onboarding_completed",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="businesssettings",
            name="onboarding_step",
            field=models.PositiveSmallIntegerField(default=1),
        ),
    ]
