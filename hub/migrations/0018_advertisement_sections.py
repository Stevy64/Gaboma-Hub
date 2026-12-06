from django.db import migrations, models
import hub.images


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0017_colophon"),
    ]

    operations = [
        migrations.AddField(
            model_name="advertisement",
            name="section_title",
            field=models.CharField(
                blank=True,
                help_text="Ex. Recommandé pour vous, Nouveautés. Vide : un titre par défaut selon l'emplacement.",
                max_length=80,
                verbose_name="titre de section",
            ),
        ),
        migrations.AddField(
            model_name="advertisement",
            name="video",
            field=models.FileField(
                blank=True,
                help_text="MP4 ou WebM · 20 Mo maximum. L'image sert d'affiche si les deux sont fournis.",
                upload_to=hub.images.advertisement_video_path,
                verbose_name="vidéo publicitaire",
            ),
        ),
        migrations.AlterField(
            model_name="advertisement",
            name="image",
            field=models.ImageField(blank=True, upload_to=hub.images.editorial_image_path, verbose_name="visuel publicitaire"),
        ),
        migrations.AlterField(
            model_name="advertisement",
            name="placement",
            field=models.CharField(
                choices=[
                    ("hero", "Cartes paysage — haut du catalogue"),
                    ("discovery", "Rangée d'icônes — dans le catalogue"),
                    ("catalogue", "Section sous les catégories"),
                ],
                default="discovery",
                max_length=12,
                verbose_name="emplacement",
            ),
        ),
    ]
