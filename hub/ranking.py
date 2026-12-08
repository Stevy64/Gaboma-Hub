"""Classement du répertoire : fraîcheur, ouvertures récentes, favoris et avis."""

from datetime import timedelta

from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from hub.models import AppDailyStat


def _recent(field, start):
    total = (
        AppDailyStat.objects.filter(application_id=OuterRef("pk"), day__gte=start)
        .values("application_id")
        .annotate(total=Sum(field))
        .values("total")[:1]
    )
    return Coalesce(Subquery(total, output_field=IntegerField()), 0)


def for_you_order(apps):
    """Mélange l'activité des 14 derniers jours et l'ancienneté."""
    start = timezone.localdate() - timedelta(days=13)
    return apps.annotate(
        recent_opens=_recent("opens", start),
        recent_views=_recent("views", start),
        hearts=Count("favorite"),
    ).order_by("-recent_opens", "-recent_views", "-hearts", "-open_count", "-created_at", "pk")


def popular_order(apps):
    return apps.annotate(hearts=Count("favorite")).order_by(
        "-open_count", "-hearts", "-view_count", "-created_at", "pk"
    )


def recent_order(apps):
    return apps.annotate(published_at=Coalesce("reviewed_at", "created_at")).order_by("-published_at", "-pk")


def ranked_ids(rank_key, limit=8, exclude=()):
    from hub.views import published_apps, with_card_stats

    apps = with_card_stats(published_apps())
    if exclude:
        apps = apps.exclude(pk__in=list(exclude))
    if rank_key == "popular":
        ordered = popular_order(apps)
    elif rank_key == "for_you":
        ordered = for_you_order(apps)
    else:
        ordered = recent_order(apps)
    return list(ordered.values_list("pk", flat=True)[:limit])
