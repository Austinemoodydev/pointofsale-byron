from django.db import migrations, models


def normalize_business_types(apps, schema_editor):
    Business = apps.get_model("businesses", "Business")
    Business.objects.exclude(business_type="general_retail").update(
        business_type="general_retail"
    )


class Migration(migrations.Migration):

    dependencies = [
        ("businesses", "0009_business_business_type"),
    ]

    operations = [
        migrations.RunPython(normalize_business_types, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="business",
            name="business_type",
            field=models.CharField(
                choices=[("general_retail", "Product-based retail")],
                default="general_retail",
                max_length=30,
            ),
        ),
    ]
