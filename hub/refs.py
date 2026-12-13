"""Références opaques pour WhatsApp : aucun chemin /admin/ exposé."""
from django.conf import settings
from django.core import signing
from django.urls import reverse

SALT = "hub.app.ref.v1"
MAX_AGE = 60 * 60 * 24 * 120  # 120 jours


def encode_app_ref(app_id):
    """Jeton signé, sûr pour une URL (sans ':' )."""
    return signing.dumps({"a": int(app_id)}, salt=SALT).replace(":", ".")


def decode_app_ref(token, max_age=MAX_AGE):
    raw = (token or "").replace(".", ":")
    data = signing.loads(raw, salt=SALT, max_age=max_age)
    return int(data["a"])


def app_ref_url(app):
    path = reverse("hub:app-ref", kwargs={"token": encode_app_ref(app.pk)})
    return f"{settings.PUBLIC_BASE_URL}{path}"
