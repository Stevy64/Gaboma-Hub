from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0025_userprofile"),
    ]

    operations = [
        migrations.AddField(
            model_name="application",
            name="view_count",
            field=models.PositiveIntegerField("consultations", default=0),
        ),
        migrations.AddField(
            model_name="application",
            name="open_count",
            field=models.PositiveIntegerField("ouvertures", default=0),
        ),
    ]
