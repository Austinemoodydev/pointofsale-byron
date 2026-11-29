from django.db import migrations


def convert_to_innodb(apps, schema_editor):
    if schema_editor.connection.vendor != "mysql":
        return
    quote = schema_editor.connection.ops.quote_name
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            "SELECT TABLE_NAME FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = DATABASE() AND ENGINE = 'MyISAM'"
        )
        tables = [row[0] for row in cursor.fetchall()]
        for table in tables:
            cursor.execute(f"ALTER TABLE {quote(table)} ENGINE=InnoDB")


class Migration(migrations.Migration):
    atomic = False

    dependencies = [("customers", "0011_alter_customerloyaltytransaction_transaction_type_and_more")]

    operations = [migrations.RunPython(convert_to_innodb, migrations.RunPython.noop)]
