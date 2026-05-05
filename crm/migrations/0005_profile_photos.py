from django.db import migrations, models

import crm.models


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0004_sync_user_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="client",
            name="photo",
            field=models.ImageField(blank=True, null=True, upload_to=crm.models.client_photo_upload_to),
        ),
        migrations.AddField(
            model_name="user",
            name="photo",
            field=models.ImageField(blank=True, null=True, upload_to=crm.models.trainer_photo_upload_to),
        ),
    ]
