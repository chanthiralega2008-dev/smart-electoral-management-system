from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("voting", "0005_voter_photo"),
    ]

    operations = [
        migrations.AddField(
            model_name="voter",
            name="aadhaar_check",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
