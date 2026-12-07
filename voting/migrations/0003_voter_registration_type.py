from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("voting", "0002_adminactivity_scanalert"),
    ]

    operations = [
        migrations.AddField(
            model_name="voter",
            name="registration_type",
            field=models.CharField(
                choices=[("new", "New voter"), ("existing", "Existing voter ID")],
                default="new", max_length=10,
                help_text="Existing voter ID = the voter already holds a voter ID and registered with it (age not re-checked).",
            ),
        ),
    ]
