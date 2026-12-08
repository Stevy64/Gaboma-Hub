from collections import defaultdict

from django.db import migrations, models
from django.utils import timezone


def seed_daily_stats(apps, schema_editor):
    Application = apps.get_model("hub", "Application")
    Favorite = apps.get_model("hub", "Favorite")
    Review = apps.get_model("hub", "Review")
    AppDailyStat = apps.get_model("hub", "AppDailyStat")
    buckets = defaultdict(lambda: {"views": 0, "opens": 0, "favorites": 0, "reviews": 0})
    for favorite in Favorite.objects.all().iterator():
        day = timezone.localtime(favorite.created_at).date()
        buckets[(favorite.application_id, day)]["favorites"] += 1
    for review in Review.objects.filter(is_visible=True).iterator():
        day = timezone.localtime(review.created_at).date()
        buckets[(review.application_id, day)]["reviews"] += 1
    for app in Application.objects.all().iterator():
        moment = app.reviewed_at or app.created_at
        day = timezone.localtime(moment).date()
        if app.view_count:
            buckets[(app.pk, day)]["views"] += app.view_count
        if app.open_count:
            buckets[(app.pk, day)]["opens"] += app.open_count
    rows = [
        AppDailyStat(application_id=app_id, day=day, **counts)
        for (app_id, day), counts in buckets.items()
        if any(counts.values())
    ]
    if rows:
        AppDailyStat.objects.bulk_create(rows)


class Migration(migrations.Migration):

    dependencies = [
        ("hub", "0029_loginevent"),
    ]

    operations = [
        migrations.CreateModel(
            name="AppDailyStat",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField(verbose_name="jour")),
                ("views", models.PositiveIntegerField(default=0, verbose_name="consultations")),
                ("opens", models.PositiveIntegerField(default=0, verbose_name="ouvertures")),
                ("favorites", models.PositiveIntegerField(default=0, verbose_name="favoris")),
                ("reviews", models.PositiveIntegerField(default=0, verbose_name="avis")),
                ("application", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="daily_stats", to="hub.application", verbose_name="application")),
            ],
            options={
                "verbose_name": "statistique quotidienne",
                "verbose_name_plural": "statistiques quotidiennes",
                "ordering": ["-day"],
            },
        ),
        migrations.AddIndex(
            model_name="appdailystat",
            index=models.Index(fields=["day"], name="hub_daily_day"),
        ),
        migrations.AddConstraint(
            model_name="appdailystat",
            constraint=models.UniqueConstraint(fields=("application", "day"), name="hub_daily_app_day"),
        ),
        migrations.RunPython(seed_daily_stats, migrations.RunPython.noop),
    ]
