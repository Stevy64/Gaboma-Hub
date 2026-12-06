"""Accès staff et rendu commun de la console."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.contrib.auth.views import redirect_to_login
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse

from hub.models import SubmissionNotice


def staff_console(view: Callable) -> Callable:
    """Staff uniquement. Un visiteur anonyme est renvoyé vers la connexion."""

    @wraps(view)
    def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), login_url=reverse("login"))
        if not request.user.is_staff:
            return render(request, "console/forbidden.html", status=403)
        return view(request, *args, **kwargs)

    return wrapped


def abilities(user) -> dict[str, bool]:
    return {
        "can_apps": user.has_perm("hub.view_application"),
        "can_add_apps": user.has_perm("hub.add_application"),
        "can_edit_apps": user.has_perm("hub.change_application"),
        "can_delete_apps": user.has_perm("hub.delete_application"),
        "can_pay": user.has_perm("hub.view_payment"),
        "can_edit_pay": user.has_perm("hub.change_payment"),
        "can_users": user.has_perm("auth.view_user"),
        "can_add_users": user.has_perm("auth.add_user"),
        "can_edit_users": user.has_perm("auth.change_user"),
        "can_delete_users": user.has_perm("auth.delete_user"),
        "can_settings": user.has_perm("hub.change_hubappearance") or user.has_perm("hub.view_hubappearance"),
        "can_edit_settings": user.has_perm("hub.change_hubappearance"),
        "can_categories": user.has_perm("hub.view_category"),
        "can_edit_categories": user.has_perm("hub.change_category") or user.has_perm("hub.add_category"),
        "can_change_categories": user.has_perm("hub.change_category"),
        "can_add_categories": user.has_perm("hub.add_category"),
        "can_delete_categories": user.has_perm("hub.delete_category"),
        "can_sorts": user.has_perm("hub.view_cataloguesort"),
        "can_edit_sorts": user.has_perm("hub.change_cataloguesort") or user.has_perm("hub.add_cataloguesort"),
        "can_delete_sorts": user.has_perm("hub.delete_cataloguesort"),
        "can_filters": user.has_perm("hub.view_cataloguefilter"),
        "can_edit_filters": user.has_perm("hub.change_cataloguefilter") or user.has_perm("hub.add_cataloguefilter"),
        "can_delete_filters": user.has_perm("hub.delete_cataloguefilter"),
        "can_ads": user.has_perm("hub.view_advertisement"),
        "can_edit_ads": user.has_perm("hub.change_advertisement") or user.has_perm("hub.add_advertisement"),
        "can_delete_ads": user.has_perm("hub.delete_advertisement"),
        "can_journal": user.is_superuser or user.has_perm("hub.view_application"),
    }


def render_console(request: HttpRequest, template: str, section: str, extra: dict | None = None, status: int = 200) -> HttpResponse:
    user = request.user
    context: dict[str, Any] = {
        "section": section,
        "workspace": "Gaboma Hub",
        "unread": SubmissionNotice.objects.filter(seen_at__isnull=True).count() if user.has_perm("hub.view_application") else 0,
    }
    context.update(abilities(user))
    if extra:
        context.update(extra)
    return render(request, template, context, status=status)
