from django.db import migrations, models


def seed_plans(apps, schema_editor):
    ListingPlan = apps.get_model("hub", "ListingPlan")
    rows = (
        (
            "decouverte", "Découverte",
            "L'essentiel pour exister dans le paysage numérique gabonais. Idéal pour référencer votre projet et recevoir vos premiers avis utilisateurs.",
            "Développeurs indépendants, projets étudiants, MVP",
            10000, 1500, 1, "", False, 0,
            "1 application\nFiche standard : logo, description et lien\nClassement standard dans sa catégorie\nNombre de vues de la fiche",
        ),
        (
            "croissance", "Croissance",
            "Boostez votre visibilité. Gagnez en visibilité auprès des visiteurs qualifiés et mesurez l'intérêt réel pour votre application.",
            "Startups actives, apps en phase d'acquisition",
            25000, 3000, 2, "Recommandé", True, 1,
            "Jusqu'à 2 applications\nFiche enrichie : captures et vidéo de démonstration\nApparition dans « Applications pour vous »\nVues et clics vers l'application\n1 partage sur les réseaux de Gaboma Hub",
        ),
        (
            "leader", "Leader",
            "Imposez votre marque comme une référence au Gabon. Profitez d'une visibilité maximale en page d'accueil et d'un accompagnement promotionnel.",
            "Entreprises établies, FinTechs, agences",
            60000, 7000, 5, "", False, 2,
            "Jusqu'à 5 applications\nFiche complète et badge Éditeur vérifié\nTête de liste dans sa catégorie et carrousel d'accueil\nStatistiques détaillées et rapport trimestriel\nArticle dédié, réseaux sociaux et newsletter",
        ),
    )
    for code, name, pitch, audience, annual, monthly, limit, badge, highlighted, order, perks in rows:
        ListingPlan.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "pitch": pitch,
                "audience": audience,
                "annual_price": annual,
                "monthly_price": monthly,
                "app_limit": limit,
                "badge": badge,
                "highlighted": highlighted,
                "order": order,
                "perks": perks,
                "monthly_enabled": False,
                "is_active": True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0032_application_default_white"),
    ]

    operations = [
        migrations.AddField(
            model_name="hubappearance",
            name="pioneer_enabled",
            field=models.BooleanField(default=True, verbose_name="offre pionniers"),
        ),
        migrations.AddField(
            model_name="hubappearance",
            name="pioneer_percent",
            field=models.PositiveSmallIntegerField(default=50, verbose_name="réduction pionniers (%)"),
        ),
        migrations.AddField(
            model_name="hubappearance",
            name="pioneer_slots",
            field=models.PositiveSmallIntegerField(default=5, verbose_name="places pionniers"),
        ),
        migrations.AlterField(
            model_name="hubappearance",
            name="listing_mode",
            field=models.CharField(
                choices=[("paid", "Automatique"), ("free", "Manuel")],
                default="paid",
                max_length=8,
                verbose_name="mode de publication",
            ),
        ),
        migrations.AddField(
            model_name="application",
            name="plan_code",
            field=models.SlugField(blank=True, max_length=20, verbose_name="offre choisie"),
        ),
        migrations.AddField(
            model_name="payment",
            name="term_days",
            field=models.PositiveSmallIntegerField(blank=True, null=True, verbose_name="durée couverte en jours"),
        ),
        migrations.CreateModel(
            name="ListingPlan",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.SlugField(max_length=20, unique=True, verbose_name="code")),
                ("name", models.CharField(max_length=40, verbose_name="nom")),
                ("pitch", models.CharField(max_length=240, verbose_name="accroche")),
                ("audience", models.CharField(blank=True, max_length=180, verbose_name="cible")),
                ("annual_price", models.PositiveIntegerField(default=10000, verbose_name="tarif annuel (FCFA)")),
                ("monthly_price", models.PositiveIntegerField(default=1500, verbose_name="tarif mensuel (FCFA)")),
                ("monthly_enabled", models.BooleanField(default=False, verbose_name="proposer le paiement mensuel")),
                ("app_limit", models.PositiveSmallIntegerField(default=1, verbose_name="applications incluses")),
                ("perks", models.TextField(blank=True, help_text="Un avantage par ligne.", verbose_name="avantages")),
                ("badge", models.CharField(blank=True, max_length=24, verbose_name="badge")),
                ("highlighted", models.BooleanField(default=False, verbose_name="mise en avant")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ordre")),
                ("is_active", models.BooleanField(default=True, verbose_name="proposée")),
            ],
            options={
                "verbose_name": "offre d'abonnement",
                "verbose_name_plural": "offres d'abonnement",
                "ordering": ["order", "pk"],
            },
        ),
        migrations.RunPython(seed_plans, migrations.RunPython.noop),
    ]
