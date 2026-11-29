from django.db import migrations


def backfill_settlements(apps, schema_editor):
    SalePayment = apps.get_model("sales", "SalePayment")
    PaymentSettlement = apps.get_model("sales", "PaymentSettlement")
    payments = SalePayment.objects.filter(payment_method__in=["card", "cheque"]).select_related("sale")
    for payment in payments.iterator():
        PaymentSettlement.objects.get_or_create(
            payment=payment,
            defaults={
                "business_id": payment.sale.business_id,
                "branch_id": payment.sale.branch_id,
                "expected_amount": payment.amount,
                "status": "pending",
            },
        )


class Migration(migrations.Migration):
    dependencies = [("sales", "0047_paymentsettlement")]
    operations = [migrations.RunPython(backfill_settlements, migrations.RunPython.noop)]
