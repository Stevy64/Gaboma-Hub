from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0031_home_sections_and_listing_mode"),
    ]

    operations = [
        migrations.AlterField(
            model_name="application",
            name="color",
            field=models.CharField(
                choices=[
                    ("white", "Blanc"),
                    ("sage", "Bleu ciel"),
                    ("purple", "Bleu azur"),
                    ("blue", "Bleu profond"),
                    ("sand", "Orange"),
                    ("forest", "Bleu indigo"),
                ],
                default="white",
                max_length=12,
                verbose_name="couleur",
            ),
        ),
    ]
