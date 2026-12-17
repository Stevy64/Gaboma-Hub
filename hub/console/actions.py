"""Écritures sensibles : publication, suspension, suppression, tarif, journal."""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, Q
from django.utils import timezone
from django.utils.text import slugify

from hub.models import Advertisement, Application, ApplicationPhoto, CatalogueFilter, CatalogueSort, Category, HubAppearance, ListingPlan, Payment, UserProfile
from hub.payments.manual import confirm_manual_payment
from hub.payments.services import verify_payment
from hub.phones import normalize_phone_number


def record(user, obj, flag: int, message: str) -> None:
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(obj).pk,
        object_id=str(obj.pk),
        object_repr=str(obj)[:200],
        action_flag=flag,
        change_message=message,
    )


def publish_application(user, app: Application) -> None:
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    with transaction.atomic():
        locked = Application.objects.select_for_update().get(pk=app.pk)
        locked.approve(user)
    record(user, app, CHANGE, "Publication depuis la console.")


def correct_application(user, app: Application, note: str) -> None:
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    text = (note or "").strip() or "Merci de corriger la fiche avant une nouvelle soumission."
    Application.objects.filter(pk=app.pk).update(
        status=Application.Status.REJECTED,
        reviewed_by=user,
        reviewed_at=timezone.now(),
        moderation_note=text,
    )
    record(user, app, CHANGE, f"Demande de correction : {text}")


def suspend_application(user, app: Application) -> None:
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    Application.objects.filter(pk=app.pk).update(
        status=Application.Status.ARCHIVED,
        reviewed_by=user,
        reviewed_at=timezone.now(),
    )
    record(user, app, CHANGE, "Application suspendue (archivée).")


def _unique_slug(name: str) -> str:
    base = (slugify(name) or "application")[:80]
    slug, index = base, 2
    while Application.objects.filter(slug=slug).exists():
        suffix = f"-{index}"
        slug = f"{base[:80 - len(suffix)]}{suffix}"
        index += 1
    return slug


def create_application(user, form) -> Application:
    if not user.has_perm("hub.add_application"):
        raise PermissionDenied
    app = form.save(commit=False)
    app.is_admin_added = True
    app.fee_amount = HubAppearance.current().submission_fee
    app.slug = (form.cleaned_data.get("slug") or "").strip() or _unique_slug(app.name)
    if Application.objects.filter(slug=app.slug).exists():
        raise ValidationError("Cette adresse publique est déjà utilisée.")
    if not app.submitted_by_id:
        app.submitted_by = user
    if app.status == Application.Status.PUBLISHED:
        app.reviewed_by = user
        app.reviewed_at = timezone.now()
        app.moderation_note = ""
    app.full_clean()
    app.save()
    for order, upload in enumerate(form.cleaned_data.get("showcase") or []):
        ApplicationPhoto.objects.create(application=app, image=upload, order=order)
    record(user, app, ADDITION, "Application offerte créée depuis la console.")
    return app


def assign_application(user, app: Application, owner) -> Application:
    """Donne la fiche à un créateur. Il confirme et publie lui-même pour l'expérience de soumission."""
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    if owner is None or not getattr(owner, "is_active", False):
        raise ValidationError("Choisissez un compte actif.")
    if app.status == Application.Status.ARCHIVED:
        raise ValidationError("Une fiche archivée ne peut pas être transférée.")
    with transaction.atomic():
        locked = Application.objects.select_for_update().get(pk=app.pk)
        keep_coverage = locked.status == Application.Status.PUBLISHED or locked.paid
        plan_code = locked.plan_code if keep_coverage else ""
        locked.submitted_by = owner
        locked.is_admin_added = False
        locked.status = Application.Status.DRAFT
        locked.plan_code = plan_code
        locked.moderation_note = ""
        locked.reviewed_by = None
        locked.reviewed_at = None
        locked.save(update_fields=[
            "submitted_by", "is_admin_added", "status", "plan_code",
            "moderation_note", "reviewed_by", "reviewed_at", "updated_at",
        ])
        if keep_coverage and not locked.paid:
            Payment.objects.create(
                application=locked,
                user=owner,
                reference="HUB-GIFT-" + uuid.uuid4().hex.upper(),
                amount=max(1, int(locked.fee_amount or 1)),
                currency="XAF",
                status=Payment.Status.SUCCESS,
                verified_at=timezone.now(),
                term_days=365,
                manual_reference=("GIFT-" + uuid.uuid4().hex[:12]).upper(),
                manual_note="Couverture conservée lors du transfert. Le créateur publie ensuite lui-même.",
                manual_confirmed_by=user,
                verification_message="Couverture offerte après transfert ; publication à confirmer par le créateur.",
            )
    record(user, locked, CHANGE, f"Fiche transférée à {owner.get_username()} pour confirmation et publication.")
    return locked


def assign_plan_and_confirm(user, app: Application, plan: ListingPlan, billing: str, receipt: str, note: str) -> Payment:
    """Applique une offre (durée comprise) et confirme le règlement depuis la console."""
    if not user.has_perm("hub.change_payment"):
        raise PermissionDenied
    if app.is_admin_added:
        raise ValidationError("Cette fiche est offerte. Transférez-la d'abord à un créateur, ou publiez-la sans abonnement.")
    if app.status == Application.Status.ARCHIVED:
        raise ValidationError("Une fiche archivée ne peut pas recevoir d'abonnement.")
    if app.paid:
        raise ValidationError("Ce dossier est déjà couvert. Utilisez le renouvellement.")
    if plan is None or not plan.is_active:
        raise ValidationError("Choisissez une offre active.")
    amount, term_days, per = plan.quote(billing)
    receipt, note = (receipt or "").strip().upper(), (note or "").strip()
    if not receipt or not note:
        raise ValidationError("Renseignez la référence du reçu et le motif.")
    with transaction.atomic():
        locked = Application.objects.select_for_update().get(pk=app.pk)
        if locked.paid:
            raise ValidationError("Ce dossier est déjà couvert.")
        locked.plan_code = plan.code
        locked.fee_amount = amount
        locked.save(update_fields=["plan_code", "fee_amount", "updated_at"])
        if Payment.objects.filter(Q(manual_reference__iexact=receipt) | Q(provider_transaction_id__iexact=receipt)).exists():
            raise ValidationError("Cette référence est déjà utilisée.")
        payment = locked.payments.select_for_update().filter(status=Payment.Status.PENDING).first()
        if payment is None:
            payment = Payment(
                application=locked,
                user=locked.submitted_by or user,
                reference="HUB-MANUAL-" + uuid.uuid4().hex.upper(),
            )
        payment.amount = amount
        payment.currency = "XAF"
        payment.status = Payment.Status.SUCCESS
        payment.verified_at = timezone.now()
        payment.term_days = term_days
        payment.manual_reference = receipt
        payment.manual_note = note
        payment.manual_confirmed_by = user
        payment.verification_message = f"Offre {plan.name} ({per}) confirmée depuis la console."
        try:
            payment.save()
        except IntegrityError as exc:
            raise ValidationError("Cette référence est déjà utilisée.") from exc
    record(user, locked, CHANGE, f"Offre {plan.name} ({amount} FCFA / {per}) assignée et confirmée.")
    record(user, payment, ADDITION, f"Règlement confirmé : {amount} FCFA / {per}.")
    from hub.notices import notice_payment_success
    notice_payment_success(payment)
    return payment


def add_photo(user, app: Application, form) -> ApplicationPhoto:
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    photo = form.save(commit=False)
    photo.application = app
    photo.save()
    record(user, app, CHANGE, "Capture ajoutée.")
    return photo


def delete_photo(user, photo: ApplicationPhoto) -> None:
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    app = photo.application
    photo.delete()
    record(user, app, CHANGE, "Capture retirée.")


def update_application(user, form) -> Application:
    if not user.has_perm("hub.change_application"):
        raise PermissionDenied
    saved = form.save()
    record(user, saved, CHANGE, "Fiche mise à jour depuis la console.")
    return saved


def delete_application(user, app: Application) -> None:
    if not user.has_perm("hub.delete_application"):
        raise PermissionDenied
    label = str(app)
    pk = app.pk
    try:
        app.delete()
    except ProtectedError as exc:
        raise ValidationError("Impossible de supprimer : des paiements sont encore liés à cette fiche.") from exc
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(Application).pk,
        object_id=str(pk),
        object_repr=label[:200],
        action_flag=DELETION,
        change_message="Suppression depuis la console.",
    )


def _phone_number(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    return normalize_phone_number(text)


def _store_phone(account, number: str) -> None:
    if not number:
        return
    if UserProfile.objects.filter(phone_number=number).exclude(user=account).exists():
        raise ValidationError("Ce numéro de téléphone est déjà utilisé.")
    try:
        profile = account.profile
    except UserProfile.DoesNotExist:
        profile = None
    if profile is None:
        UserProfile.objects.create(user=account, phone_number=number)
        return
    profile.phone_number = number
    profile.save(update_fields=["phone_number", "updated_at"])


def create_account(actor, data: dict):
    if not actor.has_perm("auth.add_user"):
        raise PermissionDenied
    User = get_user_model()
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip()
    password = data.get("password") or ""
    if User.objects.filter(username__iexact=username).exists():
        raise ValidationError("Ce nom d'utilisateur existe déjà.")
    if email and User.objects.filter(email__iexact=email).exists():
        raise ValidationError("Cet e-mail est déjà utilisé.")
    if not password:
        raise ValidationError("Indiquez un mot de passe pour le nouveau compte.")
    number = _phone_number(data.get("phone") or "")
    if number and UserProfile.objects.filter(phone_number=number).exists():
        raise ValidationError("Ce numéro de téléphone est déjà utilisé.")
    account = User(
        username=username,
        email=email,
        first_name=(data.get("first_name") or "").strip(),
        last_name=(data.get("last_name") or "").strip(),
        is_active=bool(data.get("is_active")),
        is_staff=bool(data.get("is_staff")) and actor.is_superuser,
    )
    validate_password(password, account)
    account.set_password(password)
    account.full_clean()
    account.save()
    _store_phone(account, number)
    record(actor, account, ADDITION, "Compte créé depuis la console.")
    from hub.notices import notice_account_created
    notice_account_created(account)
    return account


def update_account(actor, account, data: dict):
    if not actor.has_perm("auth.change_user"):
        raise PermissionDenied
    User = get_user_model()
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip()
    if User.objects.filter(username__iexact=username).exclude(pk=account.pk).exists():
        raise ValidationError("Ce nom d'utilisateur existe déjà.")
    if email and User.objects.filter(email__iexact=email).exclude(pk=account.pk).exists():
        raise ValidationError("Cet e-mail est déjà utilisé.")
    active = bool(data.get("is_active"))
    if account.pk == actor.pk and not active:
        raise ValidationError("Vous ne pouvez pas suspendre votre propre compte.")
    number = _phone_number(data.get("phone") or "")
    if number and UserProfile.objects.filter(phone_number=number).exclude(user=account).exists():
        raise ValidationError("Ce numéro de téléphone est déjà utilisé.")
    account.username = username
    account.email = email
    account.first_name = (data.get("first_name") or "").strip()
    account.last_name = (data.get("last_name") or "").strip()
    account.is_active = active
    if actor.is_superuser and account.pk != actor.pk:
        account.is_staff = bool(data.get("is_staff"))
    password = data.get("password") or ""
    if password:
        validate_password(password, account)
        account.set_password(password)
    account.full_clean()
    account.save()
    _store_phone(account, number)
    record(actor, account, CHANGE, "Compte mis à jour depuis la console.")
    return bool(password)


def set_user_active(actor, account, active: bool) -> None:
    if not actor.has_perm("auth.change_user"):
        raise PermissionDenied
    if account.pk == actor.pk and not active:
        raise ValidationError("Vous ne pouvez pas suspendre votre propre compte.")
    account.is_active = active
    account.save(update_fields=["is_active"])
    record(actor, account, CHANGE, "Compte réactivé." if active else "Compte suspendu.")


def delete_user(actor, account) -> None:
    if not actor.has_perm("auth.delete_user"):
        raise PermissionDenied
    if account.pk == actor.pk:
        raise ValidationError("Vous ne pouvez pas supprimer votre propre compte.")
    if account.is_superuser and get_user_model().objects.filter(is_superuser=True).count() <= 1:
        raise ValidationError("Le dernier super-administrateur ne peut pas être supprimé.")
    label, pk = str(account), account.pk
    try:
        account.delete()
    except ProtectedError as exc:
        raise ValidationError("Impossible de supprimer : des paiements sont encore liés à ce compte.") from exc
    LogEntry.objects.log_action(
        user_id=actor.pk,
        content_type_id=ContentType.objects.get_for_model(account).pk,
        object_id=str(pk),
        object_repr=label[:200],
        action_flag=DELETION,
        change_message="Suppression du compte depuis la console.",
    )


def set_annual_fee(user, amount: int) -> HubAppearance:
    if not user.has_perm("hub.change_hubappearance"):
        raise PermissionDenied
    appearance = HubAppearance.objects.first() or HubAppearance()
    appearance.submission_fee = amount
    appearance.save()
    record(user, appearance, CHANGE, f"Abonnement annuel fixé à {amount} FCFA.")
    return appearance


def add_category(user, name: str, order: int = 0, image=None) -> Category:
    if not user.has_perm("hub.add_category"):
        raise PermissionDenied
    cleaned = name.strip()
    if Category.objects.filter(name__iexact=cleaned).exists():
        raise ValidationError("Cette catégorie existe déjà.")
    base = (slugify(cleaned) or "categorie")[:50]
    slug, index = base, 2
    while Category.objects.filter(slug=slug).exists():
        slug = f"{base[:46]}-{index}"
        index += 1
    category = Category.objects.create(name=cleaned, slug=slug, order=order or 0)
    if image:
        category.image = image
        category.save(update_fields=["image"])
    record(user, category, ADDITION, "Catégorie créée depuis la console.")
    return category


def update_category(user, category: Category, name: str, order: int, image=None) -> None:
    if not user.has_perm("hub.change_category"):
        raise PermissionDenied
    cleaned = name.strip()
    if Category.objects.filter(name__iexact=cleaned).exclude(pk=category.pk).exists():
        raise ValidationError("Cette catégorie existe déjà.")
    category.name = cleaned
    category.order = order or 0
    fields = ["name", "order"]
    if image:
        category.image = image
        fields.append("image")
    category.save(update_fields=fields)
    record(user, category, CHANGE, "Catégorie mise à jour.")


def delete_category(user, category: Category) -> None:
    if not user.has_perm("hub.delete_category"):
        raise PermissionDenied
    apps = category.application_set.count()
    filters = category.directory_filters.count()
    if apps or filters:
        raise ValidationError(
            f"Cette catégorie est utilisée par {apps} application(s) et {filters} filtre(s). "
            "Déplacez-les avant de la supprimer."
        )
    label, pk = str(category), category.pk
    category.delete()
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(Category).pk,
        object_id=str(pk),
        object_repr=label[:200],
        action_flag=DELETION,
        change_message="Catégorie supprimée depuis la console.",
    )


def save_filter(user, form) -> CatalogueFilter:
    creating = form.instance.pk is None
    if creating and not user.has_perm("hub.add_cataloguefilter"):
        raise PermissionDenied
    if not creating and not user.has_perm("hub.change_cataloguefilter"):
        raise PermissionDenied
    saved = form.save()
    record(user, saved, ADDITION if creating else CHANGE, "Filtre du catalogue enregistré.")
    return saved


def delete_filter(user, item: CatalogueFilter) -> None:
    if not user.has_perm("hub.delete_cataloguefilter"):
        raise PermissionDenied
    label, pk = str(item), item.pk
    item.delete()
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(CatalogueFilter).pk,
        object_id=str(pk),
        object_repr=label[:200],
        action_flag=DELETION,
        change_message="Filtre du catalogue supprimé.",
    )


def save_sort(user, form) -> CatalogueSort:
    creating = form.instance.pk is None
    if creating and not user.has_perm("hub.add_cataloguesort"):
        raise PermissionDenied
    if not creating and not user.has_perm("hub.change_cataloguesort"):
        raise PermissionDenied
    saved = form.save()
    record(user, saved, ADDITION if creating else CHANGE, "Tri du catalogue enregistré.")
    return saved


def delete_sort(user, item: CatalogueSort) -> None:
    if not user.has_perm("hub.delete_cataloguesort"):
        raise PermissionDenied
    if CatalogueSort.objects.count() <= 1:
        raise ValidationError("Conservez au moins un tri pour la recherche.")
    label, pk = str(item), item.pk
    item.delete()
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(CatalogueSort).pk,
        object_id=str(pk),
        object_repr=label[:200],
        action_flag=DELETION,
        change_message="Tri du catalogue supprimé.",
    )


def set_sort_active(user, item: CatalogueSort, active: bool) -> None:
    if not user.has_perm("hub.change_cataloguesort"):
        raise PermissionDenied
    item.is_active = active
    item.save(update_fields=["is_active"])
    record(user, item, CHANGE, "Tri affiché." if active else "Tri masqué.")


def set_filter_active(user, item: CatalogueFilter, active: bool) -> None:
    if not user.has_perm("hub.change_cataloguefilter"):
        raise PermissionDenied
    item.is_active = active
    item.save(update_fields=["is_active"])
    record(user, item, CHANGE, "Filtre affiché." if active else "Filtre masqué.")


def save_ad(user, form) -> Advertisement:
    creating = form.instance.pk is None
    if creating and not user.has_perm("hub.add_advertisement"):
        raise PermissionDenied
    if not creating and not user.has_perm("hub.change_advertisement"):
        raise PermissionDenied
    saved = form.save()
    if not saved.image and not saved.video:
        if creating:
            saved.delete()
        raise ValidationError("Ajoutez une image ou une vidéo pour cette publicité.")
    record(user, saved, ADDITION if creating else CHANGE, "Publicité enregistrée.")
    return saved


def delete_ad(user, ad: Advertisement) -> None:
    if not user.has_perm("hub.delete_advertisement"):
        raise PermissionDenied
    label, pk = str(ad), ad.pk
    ad.delete()
    LogEntry.objects.log_action(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(Advertisement).pk,
        object_id=str(pk),
        object_repr=label[:200],
        action_flag=DELETION,
        change_message="Publicité supprimée depuis la console.",
    )


def set_ad_active(user, ad: Advertisement, active: bool) -> None:
    if not user.has_perm("hub.change_advertisement"):
        raise PermissionDenied
    ad.is_active = active
    ad.save(update_fields=["is_active"])
    record(user, ad, CHANGE, "Publicité activée." if active else "Publicité masquée.")


def confirm_receipt(user, app_id: int, receipt: str, amount: int, note: str):
    return confirm_manual_payment(app_id, user, receipt, amount, note, True)


def renew_subscription(user, app: Application, plan: ListingPlan, billing: str, receipt: str, note: str) -> Payment:
    """Prolonge la couverture selon une offre plateforme (1 mois, 3 mois ou annuel)."""
    if not user.has_perm("hub.change_payment"):
        raise PermissionDenied
    if app.is_admin_added:
        raise ValidationError("Cette fiche est offerte : aucun abonnement à renouveler.")
    if app.status == Application.Status.ARCHIVED:
        raise ValidationError("Une fiche archivée ne se renouvelle pas.")
    if not app.paid:
        raise ValidationError("Confirmez d'abord le règlement en cours avant un renouvellement.")
    if plan is None or not plan.is_active:
        raise ValidationError("Choisissez une offre active.")
    amount, term_days, per = plan.quote(billing)
    receipt, note = (receipt or "").strip().upper(), (note or "").strip()
    if not receipt or not note:
        raise ValidationError("Renseignez la référence du reçu et le motif.")
    with transaction.atomic():
        locked = Application.objects.select_for_update().get(pk=app.pk)
        if not locked.paid:
            raise ValidationError("Confirmez d'abord le règlement en cours avant un renouvellement.")
        if Payment.objects.filter(Q(manual_reference__iexact=receipt) | Q(provider_transaction_id__iexact=receipt)).exists():
            raise ValidationError("Cette référence est déjà utilisée.")
        start = (
            Payment.objects.filter(
                application=locked,
                status=Payment.Status.SUCCESS,
                verified_at__isnull=False,
            )
            .order_by("-valid_until")
            .values_list("valid_until", flat=True)
            .first()
        )
        now = timezone.now()
        if start is None or start < now:
            start = now
        locked.plan_code = plan.code
        locked.fee_amount = amount
        locked.save(update_fields=["plan_code", "fee_amount", "updated_at"])
        payment = Payment(
            application=locked,
            user=locked.submitted_by or user,
            reference="HUB-RENEW-" + uuid.uuid4().hex.upper(),
            amount=amount,
            currency="XAF",
            status=Payment.Status.SUCCESS,
            verified_at=now,
            term_days=term_days,
            valid_until=start + timedelta(days=term_days),
            manual_reference=receipt,
            manual_note=note,
            manual_confirmed_by=user,
            verification_message=f"Renouvellement {plan.name} ({per}) confirmé depuis la console.",
        )
        try:
            payment.save()
        except IntegrityError as exc:
            raise ValidationError("Cette référence est déjà utilisée.") from exc
    record(user, locked, CHANGE, f"Renouvellement {plan.name} ({amount} FCFA / {per}).")
    record(user, payment, ADDITION, f"Renouvellement jusqu'au {timezone.localtime(payment.valid_until):%d/%m/%Y} ({per}).")
    from hub.notices import notice_payment_success
    notice_payment_success(payment)
    return payment


def recheck_payment(user, payment):
    if not user.has_perm("hub.change_payment"):
        raise PermissionDenied
    return verify_payment(payment)
