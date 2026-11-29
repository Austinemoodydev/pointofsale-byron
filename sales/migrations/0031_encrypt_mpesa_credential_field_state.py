from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sales", "0030_mpesaconfiguration"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.RemoveField(
                    model_name="mpesaconfiguration",
                    name="consumer_key",
                ),
                migrations.RemoveField(
                    model_name="mpesaconfiguration",
                    name="consumer_secret",
                ),
                migrations.RemoveField(
                    model_name="mpesaconfiguration",
                    name="passkey",
                ),
                migrations.AddField(
                    model_name="mpesaconfiguration",
                    name="_consumer_key",
                    field=models.TextField(db_column="consumer_key"),
                ),
                migrations.AddField(
                    model_name="mpesaconfiguration",
                    name="_consumer_secret",
                    field=models.TextField(db_column="consumer_secret"),
                ),
                migrations.AddField(
                    model_name="mpesaconfiguration",
                    name="_passkey",
                    field=models.TextField(
                        blank=True,
                        db_column="passkey",
                        null=True,
                    ),
                ),
            ],
        ),
    ]
