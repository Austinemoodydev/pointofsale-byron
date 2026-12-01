import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0008_cashpossettings_allow_multiple_shifts_per_day"),
        ("products", "0008_taxclassification_product_tax_classification_and_more"),
        ("sales", "0055_alter_cashierclosing_options_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Promotion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("discount_type", models.CharField(choices=[("percentage", "Percentage"), ("fixed", "Amount per item")], max_length=20)),
                ("discount_value", models.DecimalField(decimal_places=2, max_digits=12)),
                ("starts_at", models.DateTimeField(blank=True, null=True)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("branch", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="promotions", to="businesses.branch")),
                ("business", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="promotions", to="businesses.business")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_promotions", to=settings.AUTH_USER_MODEL)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="promotions", to="products.product")),
            ],
            options={"ordering": ["name", "id"]},
        ),
        migrations.AddIndex(
            model_name="promotion",
            index=models.Index(fields=["business", "is_active", "starts_at", "ends_at"], name="sales_promo_active_idx"),
        ),
    ]
