import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def copy_submission_notices(apps, schema_editor):
    SubmissionNotice = apps.get_model("hub", "SubmissionNotice")
    AdminNotice = apps.get_model("hub", "AdminNotice")
    for notice in SubmissionNotice.objects.select_related("application").iterator():
        app = notice.application
        row = AdminNotice.objects.create(
            kind="published",
            title=f"Publication confirmée · {app.name}",
            message="Notification reprise de l'historique.",
            application_id=app.pk,
            account_id=app.submitted_by_id,
        )
        AdminNotice.objects.filter(pk=row.pk).update(created_at=notice.created_at, seen_at=notice.seen_at)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("hub", "0040_campaign_lead_punct"),
    ]

    operations = [
        migrations.CreateModel(
            name="AdminNotice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("account", "Nouveau compte"), ("submission", "Nouvelle soumission"), ("review", "Modifications à valider"), ("published", "Publication confirmée"), ("payment_pending", "Paiement en attente"), ("payment_success", "Paiement confirmé"), ("payment_failed", "Paiement échoué"), ("boost", "Boost confirmé")], db_index=True, max_length=20, verbose_name="type")),
                ("title", models.CharField(max_length=160, verbose_name="titre")),
                ("message", models.CharField(blank=True, max_length=280, verbose_name="détail")),
                ("link", models.CharField(blank=True, max_length=240, verbose_name="lien console")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="créée le")),
                ("seen_at", models.DateTimeField(blank=True, null=True, verbose_name="lue le")),
                ("account", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="admin_notices", to=settings.AUTH_USER_MODEL, verbose_name="compte")),
                ("application", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="admin_notices", to="hub.application", verbose_name="application")),
                ("payment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="admin_notices", to="hub.payment", verbose_name="paiement")),
            ],
            options={
                "verbose_name": "notification admin",
                "verbose_name_plural": "notifications admin",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="adminnotice",
            index=models.Index(fields=["seen_at", "created_at"], name="hub_admin_notice_seen"),
        ),
        migrations.AddIndex(
            model_name="adminnotice",
            index=models.Index(fields=["kind", "created_at"], name="hub_admin_notice_kind"),
        ),
        migrations.RunPython(copy_submission_notices, migrations.RunPython.noop),
    ]
