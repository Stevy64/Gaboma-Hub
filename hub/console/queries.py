"""Lectures de la console. Aucune écriture ici."""

from __future__ import annotations

from datetime import timedelta
from typing import TypedDict

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.db.models import Count, Exists, F, Max, OuterRef, Q, QuerySet
from django.db.models.functions import TruncDate
from django.utils import timezone

from hub.models import AdminNotice, Application, HubVisitor, Payment, covering_payments


class Point(TypedDict):
    label: str
    value: int


class Activity(TypedDict):
    when: str
    actor: str
    action: str
    target: str


def daily_counts(qs: QuerySet, field: str, days: int = 30) -> list[Point]:
    """Série journalière continue, y compris les jours à zéro."""
    start = timezone.localdate() - timedelta(days=days - 1)
    rows = qs.filter(**{f"{field}__date__gte": start}).annotate(day=TruncDate(field)).values("day").annotate(n=Count("pk"))
    found = {row["day"]: row["n"] for row in rows}
    return [
        {"label": (start + timedelta(days=index)).strftime("%d/%m"), "value": found.get(start + timedelta(days=index), 0)}
        for index in range(days)
    ]


def chart_line(points: list[Point]) -> str:
    """Polyline SVG normalisée dans un viewBox 0 0 640 160."""
    if not points:
        return ""
    peak = max((point["value"] for point in points), default=0) or 1
    last = max(len(points) - 1, 1)
    coords = []
    for index, point in enumerate(points):
        x = round(index / last * 640, 1)
        y = round(140 - (point["value"] / peak) * 124, 1)
        coords.append(f"{x},{y}")
    return " ".join(coords)


def chart_figure(points: list[Point]) -> str:
    """Graphe avec les dates et les quantités en texte HTML, donc lisibles sur téléphone."""
    from django.utils.html import escape
    from django.utils.safestring import mark_safe

    if not points:
        return ""
    width, height = 640, 160
    peak = max(point["value"] for point in points) or 1
    last = max(len(points) - 1, 1)
    ticks = []
    for value in (peak, peak / 2 if peak > 1 else None, 0):
        if value is None:
            continue
        label = int(round(value))
        if label not in ticks:
            ticks.append(label)
    y_html = "".join(f"<span>{label}</span>" for label in ticks)
    lines = []
    for label in ticks:
        y = 1 + (1 - (label / peak)) * (height - 2)
        lines.append(f'<line x1="0" y1="{y:.1f}" x2="{width}" y2="{y:.1f}" stroke="#e6dfd6" stroke-width="1"></line>')
    coords = []
    for index, point in enumerate(points):
        x = index / last * width
        y = 1 + (1 - (point["value"] / peak)) * (height - 2)
        coords.append(f"{x:.1f},{y:.1f}")
    marks = {0, last}
    step = max(1, round(last / 4))
    index = 0
    while index < last:
        marks.add(index)
        index += step
    x_html = "".join(f"<span>{escape(points[index]['label'])}</span>" for index in sorted(marks))
    svg = (
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="Évolution sur 30 jours">'
        + "".join(lines)
        + f'<polyline fill="none" stroke="#163056" stroke-width="2.5" points="{" ".join(coords)}"></polyline>'
        + "</svg>"
    )
    return mark_safe(
        '<div class="metric-graph">'
        f'<div class="metric-y" aria-hidden="true">{y_html}</div>'
        f'<div class="metric-canvas">{svg}<div class="metric-x">{x_html}</div></div>'
        "</div>"
    )


def annotate_audience(qs: QuerySet) -> QuerySet:
    """Consultations, ouvertures, favoris, avis et fin d'abonnement, sans requête par fiche."""
    return qs.annotate(
        like_count=Count("favorite", distinct=True),
        review_total=Count("reviews", filter=Q(reviews__is_visible=True), distinct=True),
        covered_until=Max(
            "payments__valid_until",
            filter=Q(
                payments__status=Payment.Status.SUCCESS,
                payments__currency="XAF",
                payments__verified_at__isnull=False,
                payments__valid_until__gt=timezone.now(),
                payments__amount=F("fee_amount"),
            ),
        ),
    )


def application_queryset() -> QuerySet:
    return (
        annotate_audience(Application.objects.select_related("category", "submitted_by"))
        .annotate(
            covered=Exists(covering_payments(OuterRef("pk"), OuterRef("fee_amount"))),
            waiting_payment=Exists(Payment.objects.filter(application=OuterRef("pk"), status=Payment.Status.PENDING)),
        )
        .order_by("-created_at")
    )


def filter_applications(qs: QuerySet, q: str, status: str, pay: str) -> QuerySet:
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(slug__icontains=q) | Q(creator_name__icontains=q) | Q(submitted_by__username__icontains=q))
    if status in dict(Application.Status.choices):
        qs = qs.filter(status=status)
    if pay == "offert":
        qs = qs.filter(is_admin_added=True)
    elif pay == "jour":
        qs = qs.filter(covered=True)
    elif pay == "attente":
        qs = qs.filter(waiting_payment=True)
    elif pay == "regler":
        qs = qs.filter(is_admin_added=False, covered=False).exclude(waiting_payment=True)
    return qs


def payment_label(app: Application) -> str:
    if app.is_admin_added:
        return "Offert"
    if getattr(app, "covered", False) or app.paid:
        return "À jour"
    if getattr(app, "waiting_payment", False):
        return "En attente"
    return "À régler"


def decorate_app(app: Application) -> Application:
    """Pastilles de lecture : vert, orange ou rouge, avec une icône."""
    app.pay_label = payment_label(app)
    status_meta = {
        "published": ("ok", "check"),
        "review": ("wait", "clock"),
        "draft": ("wait", "pencil"),
        "rejected": ("bad", "eye-off"),
        "archived": ("muted", "eye"),
    }
    pay_meta = {
        "À jour": ("ok", "check"),
        "Offert": ("ok", "sparkles"),
        "En attente": ("wait", "clock"),
        "À régler": ("bad", "card"),
    }
    app.status_tone, app.status_icon = status_meta.get(app.status, ("muted", "eye"))
    app.pay_tone, app.pay_icon = pay_meta.get(app.pay_label, ("muted", "card"))
    until = getattr(app, "covered_until", None)
    now = timezone.now()
    if app.is_admin_added:
        app.cover_tone, app.cover_icon, app.cover_label = "ok", "check", "Offert"
    elif until and until > now + timedelta(days=30):
        app.cover_tone, app.cover_icon = "ok", "check"
        app.cover_label = f"jusqu'au {timezone.localtime(until):%d/%m/%Y}"
    elif until and until > now:
        app.cover_tone, app.cover_icon = "wait", "clock"
        app.cover_label = f"jusqu'au {timezone.localtime(until):%d/%m/%Y}"
    else:
        app.cover_tone, app.cover_icon, app.cover_label = "bad", "eye-off", "Aucun"
    return app


def user_queryset():
    User = get_user_model()
    return User.objects.select_related("profile").annotate(app_count=Count("submissions")).order_by("-date_joined")


def filter_users(qs: QuerySet, q: str, state: str) -> QuerySet:
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(profile__phone_number__icontains=q))
    if state == "actifs":
        qs = qs.filter(is_active=True)
    elif state == "suspendus":
        qs = qs.filter(is_active=False)
    return qs


def recent_activity(limit: int = 8) -> list[Activity]:
    rows: list[Activity] = []
    entries = LogEntry.objects.select_related("user", "content_type").order_by("-action_time")[:limit]
    flags = {1: "Ajout", 2: "Modification", 3: "Suppression"}
    for entry in entries:
        rows.append({
            "when": timezone.localtime(entry.action_time).strftime("%d/%m/%Y %H:%M"),
            "actor": entry.user.get_username() if entry.user_id else "Système",
            "action": flags.get(entry.action_flag, "Action"),
            "target": f"{entry.content_type.name} · {entry.object_repr}" if entry.content_type_id else entry.object_repr,
        })
    return rows


def kpis(user) -> list[dict[str, str]]:
    """Quatre indicateurs maximum, seulement ceux que le compte a le droit de voir."""
    cards: list[dict[str, str]] = []
    if user.is_staff:
        cards.append({"label": "Visiteurs", "value": f"{HubVisitor.objects.count()}", "hint": "Navigateurs distincts", "href": "", "icon": "eye"})
    if user.has_perm("hub.view_application"):
        published = Application.objects.filter(status=Application.Status.PUBLISHED).count()
        cards.append({"label": "Applications publiées", "value": f"{published}", "hint": "Visibles sur le Hub", "href": "/admin/applications/?status=published", "icon": "grid"})
    if user.has_perm("hub.view_payment"):
        pending = Payment.objects.filter(status=Payment.Status.PENDING).count()
        cards.append({"label": "Paiements en attente", "value": f"{pending}", "hint": "À confirmer", "href": "/admin/paiements/?status=pending", "icon": "card"})
    if user.has_perm("auth.view_user"):
        User = get_user_model()
        cards.append({"label": "Comptes", "value": f"{User.objects.count()}", "hint": "Créateurs et équipe", "href": "/admin/comptes/", "icon": "user"})
    return cards[:4]


def unread_notices():
    return AdminNotice.objects.select_related("application", "application__category", "account", "payment").filter(seen_at__isnull=True)
