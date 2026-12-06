from django.db import migrations, models
import hub.images


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0018_advertisement_sections"),
    ]

    operations = [
        migrations.AddField(
            model_name="application",
            name="is_premium",
            field=models.BooleanField(
                default=False,
                help_text="Affiche l'application dans La sélection Premium sur l'accueil.",
                verbose_name="sélection Premium",
            ),
        ),
        migrations.AddField(
            model_name="cataloguefilter",
            name="image",
            field=models.ImageField(
                blank=True,
                help_text="Optionnelle. JPG, PNG ou WebP. Remplace l'icône dessinée dans les filtres.",
                upload_to=hub.images.editorial_image_path,
                verbose_name="image ou icône",
            ),
        ),
        migrations.AlterField(
            model_name="advertisement",
            name="section_title",
            field=models.CharField(
                blank=True,
                help_text="Ex. Offres partenaires. Vide : Partenaires (icônes) ou À la une (cartes paysage). Les sections de base du catalogue (Applications pour vous, Premium, Nouveautés, Populaires) restent à part.",
                max_length=80,
                verbose_name="titre de section",
            ),
        ),
    ]
