from django.db import migrations


def refresh_campaign(apps, schema_editor):
    Advertisement = apps.get_model("hub", "Advertisement")
    Advertisement.objects.filter(placement="modal").update(
        title="Rends-la visible aux Gabonais.",
        sponsor="Tu as créé une Application ?",
        modal_lead="Publie ton app avant le 31 janvier 2027. Et bénéficie de 3 mois offerts à 1000 FCFA seulement.",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0038_campaign_jan_50"),
    ]

    operations = [
        migrations.RunPython(refresh_campaign, migrations.RunPython.noop),
    ]
