"""Visiteur anonyme et campagne : cookie signé, sans IP ni historique."""
import hashlib
import uuid

from django.conf import settings

from .models import HubVisitor

VISITOR_COOKIE = "hub_visitor"
VISITOR_SALT = "hub.visitor.v1"
VISITOR_SESSION = "_hub_visitor"
CAMPAIGN_COOKIE = "hub_campaign"
CAMPAIGN_SALT = "hub.campaign.v1"
CAMPAIGN_SKIN = "6"
# Alias historiques utilisés ailleurs.
COOKIE = VISITOR_COOKIE
SALT = VISITOR_SALT


def _uuid_or_none(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def visitor_stats(request):
    """Un seul enregistrement par navigateur (cookie) ou, à défaut, par session Django."""
    token = _uuid_or_none(request.get_signed_cookie(VISITOR_COOKIE, default="", salt=VISITOR_SALT, max_age=31536000))
    if not token:
        token = _uuid_or_none(request.session.get(VISITOR_SESSION))
    if not token:
        token = str(uuid.uuid4())
    if request.session.get(VISITOR_SESSION) != token:
        request.session[VISITOR_SESSION] = token
    agent = request.headers.get("User-Agent", "").lower()
    excluded = request.user.is_staff or any(
        word in agent for word in ("bot", "crawler", "spider", "headless", "uptime")
    )
    if not excluded:
        HubVisitor.objects.get_or_create(fingerprint=hashlib.sha256(token.encode()).hexdigest())
    return HubVisitor.objects.count(), None if excluded else token


def set_visitor_cookie(response, token):
    if token:
        response.set_signed_cookie(
            VISITOR_COOKIE,
            token,
            salt=VISITOR_SALT,
            max_age=31536000,
            httponly=True,
            secure=settings.SESSION_COOKIE_SECURE,
            samesite="Lax",
        )
    return response


def campaign_cookie_value(campaign_id, skin):
    return f"{campaign_id}:{skin}"


def campaign_already_seen(request, campaign_id, skin="1"):
    raw = request.get_signed_cookie(CAMPAIGN_COOKIE, default="", salt=CAMPAIGN_SALT)
    return raw == campaign_cookie_value(campaign_id, skin)


def mark_campaign_seen(response, campaign_id, skin="1"):
    """Cookie de session navigateur : une fois vue, pas de nouvelle modale jusqu'à fermeture du navigateur."""
    response.set_signed_cookie(
        CAMPAIGN_COOKIE,
        campaign_cookie_value(campaign_id, skin),
        salt=CAMPAIGN_SALT,
        max_age=None,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="Lax",
    )
    return response
