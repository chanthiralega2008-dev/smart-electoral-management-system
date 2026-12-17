import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("voting", "0006_voter_aadhaar_check"),
    ]

    operations = [
        migrations.CreateModel(
            name="FaceCheck",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("pending", "Waiting for the face"), ("match", "Face matched"), ("fail", "Face did not match"), ("override", "Passed by staff")], default="pending", max_length=10)),
                ("distance", models.FloatField(blank=True, null=True)),
                ("matched_frames", models.PositiveSmallIntegerField(default=0)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("note", models.CharField(blank=True, max_length=200)),
                ("decided_by", models.CharField(blank=True, max_length=150)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("booth", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="face_checks", to="voting.booth")),
                ("voter", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="face_checks", to="voting.voter")),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
    ]
