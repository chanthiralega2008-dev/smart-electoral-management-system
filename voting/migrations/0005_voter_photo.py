import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('voting', '0004_changerequest_new_pincode_voter_pincode_pincode'),
    ]

    operations = [
        migrations.AddField(
            model_name='voter',
            name='photo',
            field=models.FileField(blank=True, help_text='Face photo taken for the election', upload_to='voter_photos/'),
        ),
        migrations.AddField(
            model_name='voter',
            name='face_patterns',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name='voter',
            name='photo_status',
            field=models.CharField(choices=[('none', 'Not uploaded'), ('pending', 'Waiting for admin'), ('approved', 'Verified'), ('rejected', 'Rejected')], default='none', max_length=10),
        ),
        migrations.AddField(
            model_name='voter',
            name='photo_election',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='voting.election'),
        ),
        migrations.AddField(
            model_name='voter',
            name='photo_uploaded_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='voter',
            name='photo_note',
            field=models.CharField(blank=True, max_length=200),
        ),
    ]
