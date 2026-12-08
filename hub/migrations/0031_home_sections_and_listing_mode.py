from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import uuid


def seed_sections(apps, schema_editor):
    HomeSection = apps.get_model("hub", "HomeSection")
    BoostOffer = apps.get_model("hub", "BoostOffer")
    SectionApp = apps.get_model("hub", "SectionApp")
    Application = apps.get_model("hub", "Application")
    rows = (
        ("pour-vous", "Applications pour vous", "ranked", "for_you", 0),
        ("en-ce-moment", "En ce moment", "curated", "", 10),
        ("notre-selection", "Notre Sélection", "curated", "", 20),
        ("nouveautes", "Nouveautés", "ranked", "recent", 30),
        ("populaires", "Les plus populaires", "ranked", "popular", 40),
    )
    created = {}
    for slug, title, kind, rank_key, order in rows:
        created[slug] = HomeSection.objects.create(
            slug=slug, title=title, kind=kind, rank_key=rank_key, order=order, is_builtin=True,
        )
    BoostOffer.objects.create(
        code="vitrine", title="Notre Sélection et En ce moment", price=5000, days=30, is_active=True,
    )
    selection = created["notre-selection"]
    for app_id in Application.objects.filter(is_premium=True).values_list("pk", flat=True):
        SectionApp.objects.create(section=selection, application_id=app_id)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("hub", "0030_appdailystat"),
    ]

    operations = [
        migrations.AddField(
            model_name="hubappearance",
            name="listing_mode",
            field=models.CharField(choices=[("paid", "Payant"), ("free", "Gratuit")], default="paid", max_length=8, verbose_name="mode de publication"),
        ),
        migrations.AddField(
            model_name="hubappearance",
            name="free_until",
            field=models.DateTimeField(blank=True, null=True, verbose_name="publication gratuite jusqu'au"),
        ),
        migrations.CreateModel(
            name="HomeSection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(max_length=40, unique=True, verbose_name="identifiant")),
                ("title", models.CharField(max_length=80, verbose_name="titre")),
                ("kind", models.CharField(choices=[("curated", "Choisie"), ("ranked", "Automatique")], default="curated", max_length=12, verbose_name="type")),
                ("rank_key", models.CharField(blank=True, max_length=20, verbose_name="classement")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ordre")),
                ("is_active", models.BooleanField(default=True, verbose_name="affichée")),
                ("is_builtin", models.BooleanField(default=False, verbose_name="intégrée")),
            ],
            options={"verbose_name": "section d'accueil", "verbose_name_plural": "sections d'accueil", "ordering": ["order", "title"]},
        ),
        migrations.CreateModel(
            name="BoostOffer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(choices=[("vitrine", "Notre Sélection et En ce moment"), ("custom", "Section personnalisée")], max_length=12, verbose_name="offre")),
                ("title", models.CharField(max_length=80, verbose_name="titre")),
                ("price", models.PositiveIntegerField(default=5000, verbose_name="prix FCFA")),
                ("days", models.PositiveSmallIntegerField(default=30, verbose_name="durée en jours")),
                ("is_active", models.BooleanField(default=True, verbose_name="proposée")),
                ("section", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="offers", to="hub.homesection", verbose_name="section")),
            ],
            options={"verbose_name": "offre de visibilité", "verbose_name_plural": "offres de visibilité", "ordering": ["code", "title"]},
        ),
        migrations.CreateModel(
            name="SectionApp",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ordre")),
                ("ends_at", models.DateTimeField(blank=True, null=True, verbose_name="visible jusqu'au")),
                ("application", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="section_entries", to="hub.application", verbose_name="application")),
                ("section", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="entries", to="hub.homesection", verbose_name="section")),
            ],
            options={"verbose_name": "application en section", "ordering": ["order", "pk"]},
        ),
        migrations.AddConstraint(
            model_name="sectionapp",
            constraint=models.UniqueConstraint(fields=("section", "application"), name="hub_section_app_once"),
        ),
        migrations.CreateModel(
            name="BoostOrder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("amount", models.PositiveIntegerField(verbose_name="montant FCFA")),
                ("reference", models.CharField(max_length=70, unique=True)),
                ("status", models.CharField(choices=[("pending", "En attente"), ("success", "Confirmé"), ("failed", "Échoué"), ("cancelled", "Annulé")], default="pending", max_length=12, verbose_name="état")),
                ("checkout_url", models.URLField(blank=True, max_length=1000)),
                ("provider_transaction_id", models.CharField(blank=True, max_length=160, null=True, unique=True, verbose_name="identifiant Paiement Mobile")),
                ("verified_at", models.DateTimeField(blank=True, null=True, verbose_name="confirmation")),
                ("verification_message", models.CharField(blank=True, max_length=240, verbose_name="dernier contrôle")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("application", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="boost_orders", to="hub.application", verbose_name="application")),
                ("offer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="orders", to="hub.boostoffer", verbose_name="offre")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL, verbose_name="payeur")),
            ],
            options={"verbose_name": "boost de visibilité", "ordering": ["-created_at"]},
        ),
        migrations.RunPython(seed_sections, migrations.RunPython.noop),
    ]
