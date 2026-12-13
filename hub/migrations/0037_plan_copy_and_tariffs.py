from django.db import migrations


CROISSANCE_PERKS = (
    "Jusqu'à 2 applications\n"
    "Fiche enrichie et possibilité de booster la visibilité de votre app\n"
    "2 boosts gratuits par mois\n"
    "Apparition dans « Applications pour vous »\n"
    "Vues et clics vers l'application\n"
    "1 partage sur les réseaux de Gaboma Hub"
)


def apply_plans(apps, schema_editor):
    ListingPlan = apps.get_model("hub", "ListingPlan")
    ListingPlan.objects.filter(code="decouverte").update(month_price=2500)
    ListingPlan.objects.filter(code="croissance").update(
        month_price=5000,
        monthly_price=13000,
        annual_price=50000,
        perks=CROISSANCE_PERKS,
    )
    ListingPlan.objects.filter(code="leader").update(
        name="Ndoss",
        month_price=7500,
        monthly_price=20000,
        annual_price=75000,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0036_campaign_copy"),
    ]

    operations = [
        migrations.RunPython(apply_plans, migrations.RunPython.noop),
    ]
