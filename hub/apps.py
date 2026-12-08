from django.apps import AppConfig

class HubConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "hub"
    verbose_name = "Gaboma Hub"

    def ready(self):
        from django.db.models.signals import post_migrate
        post_migrate.connect(_sync_public_site, sender=self)
        from . import signals  # noqa: F401


def _sync_public_site(**kwargs):
    from .seo import ensure_public_site
    ensure_public_site()
