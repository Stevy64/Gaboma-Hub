from django.db import migrations, models
import hub.images


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0026_application_audience"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="photo",
            field=models.ImageField(
                blank=True,
                upload_to=hub.images.profile_photo_path,
                verbose_name="photo de profil",
            ),
        ),
    ]
