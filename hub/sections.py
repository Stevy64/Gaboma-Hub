"""Sections composées à la main et offres de visibilité."""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from hub.models import Application, BoostOffer, HomeSection, SectionApp


def live_filter():
    now = timezone.now()
    return Q(ends_at__isnull=True) | Q(ends_at__gt=now)


def curated_ids(section, limit=8):
    ids = list(
        SectionApp.objects.filter(section=section, application__status=Application.Status.PUBLISHED)
        .filter(live_filter())
        .order_by("order", "pk")
        .values_list("application_id", flat=True)[:limit]
    )
    if section.slug == "notre-selection":
        extra = list(
            Application.objects.filter(status=Application.Status.PUBLISHED, is_premium=True)
            .exclude(pk__in=ids)
            .order_by("-updated_at", "pk")
            .values_list("pk", flat=True)[:limit]
        )
        ids = (ids + extra)[:limit]
    return ids


def place(section, application, ends_at=None):
    entry, _created = SectionApp.objects.get_or_create(section=section, application=application)
    if ends_at and (entry.ends_at is None or ends_at > entry.ends_at):
        entry.ends_at = ends_at
        entry.save(update_fields=["ends_at"])
    if section.slug == "notre-selection":
        Application.objects.filter(pk=application.pk).update(is_premium=True)
    return entry


def unplace(entry):
    application_id = entry.application_id
    slug = entry.section.slug
    entry.delete()
    if slug == "notre-selection":
        still = SectionApp.objects.filter(section__slug="notre-selection", application_id=application_id).filter(live_filter()).exists()
        Application.objects.filter(pk=application_id).update(is_premium=still)


def activate_boost(order):
    until = timezone.now() + timedelta(days=order.offer.days or 30)
    if order.offer.code == BoostOffer.Code.VITRINE:
        sections = HomeSection.objects.filter(slug__in=["notre-selection", "en-ce-moment"], kind=HomeSection.Kind.CURATED)
    elif order.offer.section_id:
        sections = HomeSection.objects.filter(pk=order.offer.section_id)
    else:
        sections = HomeSection.objects.none()
    for section in sections:
        place(section, order.application, ends_at=until)


def unique_slug(title):
    base = (slugify(title) or "section")[:28]
    slug = base
    index = 2
    while HomeSection.objects.filter(slug=slug).exists():
        slug = f"{base}-{index}"
        index += 1
    return slug
