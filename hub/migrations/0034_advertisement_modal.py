import datetime

from django.db import migrations, models


def seed_launch_modal(apps, schema_editor):
    Advertisement = apps.get_model("hub", "Advertisement")
    if Advertisement.objects.filter(placement="modal").exists():
        return
    Advertisement.objects.create(
        title="Publiez votre application sur Gaboma Hub",
        sponsor="Développeurs et start-up gabonais",
        section_title="1 an d'abonnement offert + visibilité sur nos réseaux sociaux",
        modal_lead=(
            "Rejoignez le répertoire des créateurs gabonais. Les 100 premières applications publiées "
            "bénéficient d'un abonnement annuel gratuit et d'une mise en avant sur nos réseaux sociaux."
        ),
        placement="modal",
        target_url="/soumettre/",
        modal_quota=100,
        modal_deadline=datetime.date(2026, 12, 31),
        is_active=True,
        order=0,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0033_listing_plans"),
    ]

    operations = [
        migrations.AlterField(
            model_name="advertisement",
            name="placement",
            field=models.CharField(
                choices=[
                    ("hero", "Cartes paysage — haut du catalogue"),
                    ("discovery", "Rangée d'icônes — dans le catalogue"),
                    ("catalogue", "Section sous les catégories"),
                    ("modal", "Modale plein écran — campagne"),
                ],
                default="discovery",
                max_length=12,
                verbose_name="emplacement",
            ),
        ),
        migrations.AddField(
            model_name="advertisement",
            name="modal_deadline",
            field=models.DateField(blank=True, null=True, verbose_name="date limite (modale)"),
        ),
        migrations.AddField(
            model_name="advertisement",
            name="modal_lead",
            field=models.CharField(
                blank=True,
                help_text="Texte principal affiché dans la modale plein écran.",
                max_length=320,
                verbose_name="message de campagne",
            ),
        ),
        migrations.AddField(
            model_name="advertisement",
            name="modal_quota",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Objectif d'applications publiées. Le compteur compare aux fiches publiées par les créateurs.",
                null=True,
                verbose_name="objectif (modale)",
            ),
        ),
        migrations.RunPython(seed_launch_modal, migrations.RunPython.noop),
    ]