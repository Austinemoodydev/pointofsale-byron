from django.db import migrations


def create_payment_methods(apps, schema_editor):
    PaymentMethod = apps.get_model("sales", "PaymentMethod")
    Business = apps.get_model("businesses", "Business")
    for business in Business.objects.all().iterator():
        for method_type, name in (("card", "Card"), ("cheque", "Cheque")):
            PaymentMethod.objects.get_or_create(
                business=business,
                branch=None,
                method_type=method_type,
                defaults={"name": name, "is_active": True, "is_default": False},
            )


class Migration(migrations.Migration):
    dependencies = [("sales", "0045_salepayment_payment_details_and_more")]
    operations = [migrations.RunPython(create_payment_methods, migrations.RunPython.noop)]
