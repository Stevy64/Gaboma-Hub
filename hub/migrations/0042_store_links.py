from django.db import migrations, models
import hub.validators


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0041_admin_notice"),
    ]

    operations = [
        migrations.AddField(
            model_name="hubappearance",
            name="play_store_url",
            field=models.URLField(
                blank=True,
                default="",
                help_text="Lien Play Store. Utilisé si aucun APK n'est déposé, ou proposé en alternative.",
                max_length=500,
                validators=[hub.validators.validate_application_url],
                verbose_name="lien Google Play",
            ),
        ),
        migrations.AddField(
            model_name="hubappearance",
            name="app_store_url",
            field=models.URLField(
                blank=True,
                default="",
                help_text="Lien App Store Apple. Utilisé si aucun IPA n'est déposé, ou proposé en alternative.",
                max_length=500,
                validators=[hub.validators.validate_application_url],
                verbose_name="lien App Store",
            ),
        ),
    ]
