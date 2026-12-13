from django.db import migrations


def punch_copy(apps, schema_editor):
    Advertisement = apps.get_model("hub", "Advertisement")
    Advertisement.objects.filter(placement="modal").update(
        title="100 places. 1 an offert.",
        sponsor="Développeurs & start-up",
        section_title="1 an d'abonnement + visibilité sur nos réseaux",
        modal_lead="Publiez avant le 31 décembre. Les 100 premières apps sont gratuites — et on en parle.",
        target_url="/soumettre/",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0035_month_price_and_assign"),
    ]

    operations = [
        migrations.RunPython(punch_copy, migrations.RunPython.noop),
    ]
