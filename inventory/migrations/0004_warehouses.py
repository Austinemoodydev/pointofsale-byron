from django.db import migrations, models
import django.db.models.deletion


def create_default_warehouses(apps, schema_editor):
    Branch = apps.get_model("businesses", "Branch")
    Warehouse = apps.get_model("inventory", "Warehouse")
    Stock = apps.get_model("inventory", "Stock")
    VariantStock = apps.get_model("inventory", "VariantStock")
    StockTransaction = apps.get_model("inventory", "StockTransaction")

    for branch in Branch.objects.all().order_by("business_id", "id").iterator():
        has_warehouse = Warehouse.objects.filter(business_id=branch.business_id).exists()
        code = f"BR-{branch.id}" if has_warehouse else "MAIN"
        warehouse = Warehouse.objects.create(
            business_id=branch.business_id,
            branch_id=branch.id,
            name="Main Warehouse",
            code=code,
            address=branch.address or "",
            is_default=True,
            is_active=True,
        )
        Stock.objects.filter(branch_id=branch.id, warehouse__isnull=True).update(warehouse=warehouse)
        VariantStock.objects.filter(branch_id=branch.id, warehouse__isnull=True).update(warehouse=warehouse)
        StockTransaction.objects.filter(branch_id=branch.id, warehouse__isnull=True).update(warehouse=warehouse)


class Migration(migrations.Migration):
    dependencies = [("inventory", "0003_stocktransaction_variant_variantstock")]

    operations = [
        migrations.CreateModel(
            name="Warehouse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("code", models.CharField(max_length=30)),
                ("address", models.CharField(blank=True, max_length=255)),
                ("is_default", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("branch", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="warehouses", to="businesses.branch")),
                ("business", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="warehouses", to="businesses.business")),
            ],
            options={"ordering": ["branch__name", "name"]},
        ),
        migrations.AddConstraint(
            model_name="warehouse",
            constraint=models.UniqueConstraint(fields=("business", "code"), name="unique_warehouse_code_per_business"),
        ),
        migrations.AddField(model_name="stock", name="warehouse", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="stock_records", to="inventory.warehouse")),
        migrations.AddField(model_name="variantstock", name="warehouse", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="variant_stock_records", to="inventory.warehouse")),
        migrations.AddField(model_name="stocktransaction", name="warehouse", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="stock_transactions", to="inventory.warehouse")),
        migrations.RunPython(create_default_warehouses, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="stock", name="unique_stock_per_branch_product"),
        migrations.RemoveConstraint(model_name="variantstock", name="unique_stock_per_branch_variant"),
        migrations.AlterField(model_name="stock", name="warehouse", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="stock_records", to="inventory.warehouse")),
        migrations.AlterField(model_name="variantstock", name="warehouse", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="variant_stock_records", to="inventory.warehouse")),
        migrations.AlterField(model_name="stocktransaction", name="warehouse", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="stock_transactions", to="inventory.warehouse")),
        migrations.AddConstraint(model_name="stock", constraint=models.UniqueConstraint(fields=("warehouse", "product"), name="unique_stock_per_warehouse_product")),
        migrations.AddConstraint(model_name="variantstock", constraint=models.UniqueConstraint(fields=("warehouse", "variant"), name="unique_stock_per_warehouse_variant")),
    ]
