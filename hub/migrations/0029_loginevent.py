from django.conf import settings
from django.db import migrations, models
import django.utils.timezone


def seed_last_logins(apps, schema_editor):
    User = apps.get_model("auth", "User")
    LoginEvent = apps.get_model("hub", "LoginEvent")
    rows = [
        LoginEvent(user_id=row["id"], created_at=row["last_login"])
        for row in User.objects.exclude(last_login=None).values("id", "last_login")
    ]
    if rows:
        LoginEvent.objects.bulk_create(rows)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("hub", "0028_category_image_and_sorts"),
    ]

    operations = [
        migrations.CreateModel(
            name="LoginEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now, verbose_name="connecté le")),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True, verbose_name="adresse")),
                ("user", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="login_events", to=settings.AUTH_USER_MODEL, verbose_name="compte")),
            ],
            options={
                "verbose_name": "connexion",
                "verbose_name_plural": "connexions",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="loginevent",
            index=models.Index(fields=["user", "created_at"], name="hub_login_user_created"),
        ),
        migrations.RunPython(seed_last_logins, migrations.RunPython.noop),
    ]
