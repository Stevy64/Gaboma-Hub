"""Enregistre chaque connexion réussie, sans empêcher l'accès si l'écriture échoue."""

import ipaddress

from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .models import LoginEvent


def _client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or ""
    raw = forwarded.split(",")[0].strip()
    if not raw:
        return None
    try:
        ipaddress.ip_address(raw)
    except ValueError:
        return None
    return raw


@receiver(user_logged_in, dispatch_uid="hub.record_login")
def record_login(sender, request, user, **kwargs):
    try:
        LoginEvent.objects.create(user=user, ip_address=_client_ip(request))
    except Exception:
        return
