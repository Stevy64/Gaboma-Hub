from django.db import migrations, models


def seed_month_price(apps, schema_editor):
    ListingPlan = apps.get_model("hub", "ListingPlan")
    ListingPlan.objects.all().update(month_price=2000)


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0034_advertisement_modal"),
    ]

    operations = [
        migrations.AddField(
            model_name="listingplan",
            name="month_price",
            field=models.PositiveIntegerField(default=2000, verbose_name="tarif 1 mois (FCFA)"),
        ),
        migrations.AlterField(
            model_name="listingplan",
            name="monthly_price",
            field=models.PositiveIntegerField(default=1500, verbose_name="tarif 3 mois (FCFA)"),
        ),
        migrations.RunPython(seed_month_price, migrations.RunPython.noop),
    ]
