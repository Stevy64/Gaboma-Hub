"""Notifications internes pour la console d'administration."""

from __future__ import annotations

from django.urls import reverse

from hub.models import AdminNotice


def notify_admin(*, kind: str, title: str, message: str = "", application=None, account=None, payment=None, link: str = "") -> AdminNotice:
    """Enregistre une alerte visible dans /admin/notifications/."""
    if not link:
        if application is not None and getattr(application, "pk", None):
            link = reverse("console:application", args=[application.pk])
        elif payment is not None and getattr(payment, "application_id", None):
            link = reverse("console:application", args=[payment.application_id])
        elif account is not None and getattr(account, "pk", None):
            link = reverse("console:user_action", args=[account.pk])
    return AdminNotice.objects.create(
        kind=kind,
        title=(title or "")[:160],
        message=(message or "")[:280],
        link=(link or "")[:240],
        application=application,
        account=account,
        payment=payment,
    )


def notice_account_created(user) -> AdminNotice:
    return notify_admin(
        kind=AdminNotice.Kind.ACCOUNT,
        title=f"Nouveau compte · {user.get_username()}",
        message="Un créateur vient de s'inscrire sur Gaboma Hub.",
        account=user,
    )


def notice_submission_created(app) -> AdminNotice:
    who = app.submitted_by.get_username() if app.submitted_by_id else "Sans déposant"
    return notify_admin(
        kind=AdminNotice.Kind.SUBMISSION,
        title=f"Nouvelle soumission · {app.name}",
        message=f"{who} a déposé une fiche ({app.category}).",
        application=app,
        account=app.submitted_by,
    )


def notice_submission_review(app) -> AdminNotice:
    who = app.submitted_by.get_username() if app.submitted_by_id else "Créateur"
    return notify_admin(
        kind=AdminNotice.Kind.REVIEW,
        title=f"Modifications à valider · {app.name}",
        message=f"{who} a mis à jour une fiche déjà publiée.",
        application=app,
        account=app.submitted_by,
    )


def notice_published(app) -> AdminNotice:
    who = app.submitted_by.get_username() if app.submitted_by_id else "Équipe"
    return notify_admin(
        kind=AdminNotice.Kind.PUBLISHED,
        title=f"Publication confirmée · {app.name}",
        message=f"{who} a publié l'application sur le répertoire.",
        application=app,
        account=app.submitted_by,
    )


def notice_payment_pending(payment) -> AdminNotice:
    return notify_admin(
        kind=AdminNotice.Kind.PAYMENT_PENDING,
        title=f"Paiement en attente · {payment.application.name}",
        message=f"{payment.amount} FCFA · {payment.reference}",
        application=payment.application,
        account=payment.user,
        payment=payment,
    )


def notice_payment_success(payment) -> AdminNotice:
    return notify_admin(
        kind=AdminNotice.Kind.PAYMENT_SUCCESS,
        title=f"Paiement confirmé · {payment.application.name}",
        message=f"{payment.amount} FCFA · {payment.reference}",
        application=payment.application,
        account=payment.user,
        payment=payment,
    )


def notice_payment_failed(payment) -> AdminNotice:
    return notify_admin(
        kind=AdminNotice.Kind.PAYMENT_FAILED,
        title=f"Paiement échoué · {payment.application.name}",
        message=f"{payment.amount} FCFA · {payment.reference}",
        application=payment.application,
        account=payment.user,
        payment=payment,
    )


def notice_boost_success(order) -> AdminNotice:
    return notify_admin(
        kind=AdminNotice.Kind.BOOST,
        title=f"Boost confirmé · {order.application.name}",
        message=f"{order.amount} FCFA · {order.offer.title}",
        application=order.application,
        account=order.user,
        link=reverse("console:application", args=[order.application_id]),
    )
