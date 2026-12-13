import datetime

from django.db import migrations


def refresh_campaign(apps, schema_editor):
    Advertisement = apps.get_model("hub", "Advertisement")
    Advertisement.objects.filter(placement="modal").update(
        title="Rends visible ton App.",
        sponsor="Tu as créé une app ?",
        section_title="3 mois d'abonnement + visibilité sur nos réseaux",
        modal_lead="Publiez votre app avant le 31 janvier 2027. 3 mois offerts à 1000 FCFA pour les 50 premières apps",
        modal_quota=50,
        modal_deadline=datetime.date(2027, 1, 31),
        target_url="/soumettre/",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0037_plan_copy_and_tariffs"),
    ]

    operations = [
        migrations.RunPython(refresh_campaign, migrations.RunPython.noop),
    ]
