from django.db import migrations, models

import hub.images


def seed_sorts(apps, schema_editor):
    Sort = apps.get_model("hub", "CatalogueSort")
    seeds = (
        ("recent", "Les nouveautés", "Les dernières arrivées", "sparkles", 0),
        ("rating", "Les mieux notées", "Selon les avis", "star", 1),
    )
    for key, label, hint, icon, order in seeds:
        Sort.objects.get_or_create(
            key=key,
            defaults={"label": label, "hint": hint, "icon": icon, "order": order, "is_active": True},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0027_userprofile_photo"),
    ]

    operations = [
        migrations.AddField(
            model_name="category",
            name="image",
            field=models.ImageField(blank=True, upload_to=hub.images.editorial_image_path, verbose_name="image"),
        ),
        migrations.CreateModel(
            name="CatalogueSort",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("label", models.CharField(max_length=40, verbose_name="libellé")),
                ("key", models.CharField(choices=[("recent", "Nouveautés"), ("rating", "Mieux notées"), ("name", "Ordre alphabétique"), ("popular", "Les plus ouvertes")], max_length=20, unique=True, verbose_name="mode")),
                ("hint", models.CharField(blank=True, max_length=80, verbose_name="précision")),
                ("icon", models.CharField(choices=[("wallet", "Portefeuille"), ("user", "Personne"), ("sparkles", "Étoile filante"), ("shield", "Bouclier"), ("message", "Message"), ("grid", "Grille"), ("star", "Étoile"), ("heart", "Cœur"), ("search", "Recherche"), ("clock", "Horloge"), ("pin", "Lieu"), ("link", "Lien"), ("image", "Image"), ("mail", "Courrier")], default="sparkles", max_length=20, verbose_name="icône")),
                ("image", models.ImageField(blank=True, upload_to=hub.images.editorial_image_path, verbose_name="image")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ordre")),
                ("is_active", models.BooleanField(default=True, verbose_name="proposé dans la recherche")),
            ],
            options={
                "verbose_name": "tri du catalogue",
                "verbose_name_plural": "tris du catalogue",
                "ordering": ["order", "label"],
            },
        ),
        migrations.RunPython(seed_sorts, migrations.RunPython.noop),
    ]
