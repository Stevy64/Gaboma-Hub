from django.db import migrations


def refresh_campaign(apps, schema_editor):
    Advertisement = apps.get_model("hub", "Advertisement")
    Advertisement.objects.filter(placement="modal").update(
        modal_lead="Publie ton app avant le 31 janvier 2027 et bénéficie de 3 mois offerts à 1000 FCFA seulement.",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0039_campaign_copy_jan"),
    ]

    operations = [
        migrations.RunPython(refresh_campaign, migrations.RunPython.noop),
    ]
