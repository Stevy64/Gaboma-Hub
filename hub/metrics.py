"""Séries d'audience et enregistrement du jour."""

from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F, Sum, Value
from django.db.models.functions import Greatest
from django.utils import timezone

from hub.models import AppDailyStat

FIELDS = ("views", "opens", "favorites", "reviews")
WINDOW = 30
SERIES = (
    ("views", "Consultations", "#163056"),
    ("opens", "Ouvertures", "#e07a2f"),
    ("favorites", "Favoris", "#c0392b"),
    ("reviews", "Avis", "#1f8a4c"),
)


def bump_daily(application_id, field, delta=1, day=None):
    """Ajoute ou retire un événement sur le jour demandé."""
    if field not in FIELDS or not delta or not application_id:
        return
    day = day or timezone.localdate()
    with transaction.atomic():
        try:
            stat, _created = AppDailyStat.objects.get_or_create(application_id=application_id, day=day)
        except IntegrityError:
            stat = AppDailyStat.objects.get(application_id=application_id, day=day)
        AppDailyStat.objects.filter(pk=stat.pk).update(**{field: Greatest(F(field) + delta, Value(0))})


def audience_chart(application_ids, totals):
    """Quatre séries sur 30 jours, plus un barreau « Avant » pour le plus ancien."""
    today = timezone.localdate()
    start = today - timedelta(days=WINDOW - 1)
    days = [start + timedelta(days=offset) for offset in range(WINDOW)]
    found = {day: {key: 0 for key, _label, _color in SERIES} for day in days}
    before = {key: 0 for key, _label, _color in SERIES}
    rows = (
        AppDailyStat.objects.filter(application_id__in=application_ids)
        .values("day")
        .annotate(
            views=Sum("views"),
            opens=Sum("opens"),
            favorites=Sum("favorites"),
            reviews=Sum("reviews"),
        )
    )
    for row in rows:
        bucket = found.get(row["day"])
        target = bucket if bucket is not None else before
        for key, _label, _color in SERIES:
            target[key] += row[key] or 0
    metrics = []
    has_before = False
    for key, label, color in SERIES:
        points = []
        if before[key]:
            has_before = True
            points.append({"label": "Avant", "value": before[key]})
        points.extend({"label": day.strftime("%d/%m"), "value": found[day][key]} for day in days)
        metrics.append({
            "key": key,
            "label": label,
            "total": int(totals.get(key) or 0),
            "color": color,
            "points": points,
        })
    return {
        "note": "30 derniers jours. Avant rassemble les jours plus anciens.",
        "has_before": has_before,
        "metrics": metrics,
    }
