"""Pages de la console. Chaque action sensible passe par un POST confirmé."""

from __future__ import annotations

from django.contrib import messages
from django.db.models import Avg, Count, Q
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
import json

from django.http import HttpResponse, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from urllib.parse import urlencode
from django.utils import timezone

from hub.console.access import render_console, staff_console
from hub.console.actions import (
    add_category,
    confirm_receipt,
    correct_application,
    add_photo,
    assign_application,
    assign_plan_and_confirm,
    create_account,
    create_application,
    delete_ad,
    delete_application,
    delete_photo,
    delete_category,
    delete_filter,
    delete_sort,
    delete_user,
    publish_application,
    recheck_payment,
    renew_subscription,
    save_ad,
    save_filter,
    save_sort,
    set_ad_active,
    set_annual_fee,
    set_filter_active,
    set_sort_active,
    set_user_active,
    suspend_application,
    update_account,
    update_application,
    update_category,
)
from hub.console.forms import (
    AccountForm,
    AdForm,
    ApplicationCreateForm,
    ApplicationEditForm,
    AssignForm,
    AssignPlanForm,
    PhotoForm,
    CategoryForm,
    FeeForm,
    ListingPlanForm,
    PioneerForm,
    FilterForm,
    SortForm,
    HubSettingsForm,
    ManualPayForm,
    NoteForm,
)
from hub.console.queries import (
    annotate_audience,
    application_queryset,
    chart_figure,
    daily_counts,
    decorate_app,
    filter_applications,
    filter_users,
    kpis,
    payment_label,
    recent_activity,
    unread_notices,
    user_queryset,
)
from hub.metrics import audience_chart
from hub.models import AdminNotice, Advertisement, Application, ApplicationPhoto, BoostOffer, CatalogueFilter, CatalogueSort, Category, HomeSection, HubAppearance, ListingPlan, LoginEvent, Payment, SectionApp, UserProfile
from hub.sections import live_filter, place, unique_slug, unplace


def _page(request, qs, per: int = 20):
    try:
        number = int(request.GET.get("page") or 1)
    except ValueError:
        number = 1
    return Paginator(qs, per).get_page(number)


def _ads_back(request):
    """Revient à la même page de publicités après une action."""
    query = QueryDict(request.POST.get("next") or "")
    params = {key: query.get(key) for key in ("q", "page") if query.get(key)}
    target = reverse("console:ads")
    return redirect(f"{target}?{urlencode(params)}" if params else target)


def _filters(request) -> str:
    query = request.GET.copy()
    query.pop("page", None)
    return query.urlencode()


def _guard(request, allowed: bool):
    if not allowed:
        return render(request, "console/forbidden.html", status=403)
    return None


def _run(request, callback, ok: str):
    try:
        callback()
    except PermissionDenied:
        messages.error(request, "Vous n'avez pas le droit d'effectuer cette action.")
        return False
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
        return False
    messages.success(request, ok)
    return True


def _hx(request):
    return request.headers.get("HX-Request") == "true"


def _hx_trigger(response, request, *, close_sheet=False):
    notes = [{"text": str(message), "ok": "error" not in message.tags} for message in messages.get_messages(request)]
    payload = {}
    if notes:
        payload["hubToast"] = notes[-1]
    if close_sheet:
        payload["hubSheetClose"] = True
    if payload:
        response["HX-Trigger"] = json.dumps(payload)
    return response


def _hx_toast(request, status=204):
    return _hx_trigger(HttpResponse(status=status), request)


def _hx_partial(request, template, section, extra, *, close_sheet=False, status=200):
    return _hx_trigger(render_console(request, template, section, extra, status=status), request, close_sheet=close_sheet)


def _hx_redirect(url):
    response = HttpResponse(status=204)
    response["HX-Redirect"] = url
    return response


def _decorate_section(section):
    entries = list(section.entries.select_related("application").filter(live_filter()).order_by("order", "pk"))
    section.live_entries = entries
    if section.slug == "notre-selection":
        placed = {entry.application_id for entry in entries}
        section.legacy = list(
            Application.objects.filter(is_premium=True, status=Application.Status.PUBLISHED)
            .exclude(pk__in=placed)
            .order_by("name")
        )
    else:
        section.legacy = []
    return section


@staff_console
def dashboard(request):
    user = request.user
    if user.has_perm("hub.view_application"):
        points = daily_counts(Application.objects.all(), "created_at")
        title = "Nouvelles applications"
    elif user.has_perm("auth.view_user"):
        points = daily_counts(get_user_model().objects.all(), "date_joined")
        title = "Nouveaux comptes"
    else:
        points = []
        title = "Activité"
    return render_console(request, "console/dashboard.html", "apercu", {
        "kpis": kpis(user),
        "chart_title": title,
        "chart_svg": chart_figure(points),
        "chart_peak": max((point["value"] for point in points), default=0),
        "chart_start": points[0]["label"] if points else "",
        "chart_end": points[-1]["label"] if points else "",
        "activity": recent_activity() if (user.is_superuser or user.has_perm("hub.view_application")) else [],
    })


@staff_console
def applications(request):
    denied = _guard(request, request.user.has_perm("hub.view_application"))
    if denied:
        return denied
    q = (request.GET.get("q") or "").strip()
    status = request.GET.get("status") or ""
    pay = request.GET.get("pay") or ""
    qs = filter_applications(application_queryset(), q, status, pay)
    page = _page(request, qs)
    for app in page.object_list:
        decorate_app(app)
    return render_console(request, "console/applications.html", "applications", {
        "page": page,
        "filters": _filters(request),
        "q": q,
        "status": status,
        "pay": pay,
        "statuses": Application.Status.choices,
        "total": qs.count(),
    })


def _blockers(app: Application) -> list[dict[str, str]]:
    """Ce qui empêche encore une fiche d'être complète et publiable."""
    gaps: list[dict[str, str]] = []
    if not app.logo:
        gaps.append({"text": "Logo manquant", "href": "#fiche"})
    if not app.banner:
        gaps.append({"text": "Bannière manquante", "href": "#fiche"})
    if not app.website_url:
        gaps.append({"text": "Adresse web manquante", "href": "#fiche"})
    if not app.is_admin_added and not app.paid:
        gaps.append({"text": "Paiement non confirmé", "href": "#abonnement"})
    if app.payments.filter(status=Payment.Status.PENDING).exists():
        gaps.append({"text": "Un paiement attend une confirmation", "href": "#paiements"})
    if app.status != Application.Status.PUBLISHED:
        gaps.append({"text": f"{app.get_status_display()} : pas encore publiée", "href": "#decision"})
    return gaps


@staff_console
def application_create(request):
    denied = _guard(request, request.user.has_perm("hub.add_application"))
    if denied:
        return denied
    form = ApplicationCreateForm()
    if request.method == "POST":
        form = ApplicationCreateForm(request.POST, request.FILES)
        created: dict = {}
        if form.is_valid():
            def go():
                created["app"] = create_application(request.user, form)
            _run(request, go, "Application ajoutée.")
            if created.get("app"):
                return redirect("console:application", pk=created["app"].pk)
        else:
            messages.error(request, "L'application n'a pas été créée. Vérifiez les champs signalés.")
    return render_console(request, "console/application_add.html", "applications", {"form": form})


@staff_console
def application_detail(request, pk: int):
    denied = _guard(request, request.user.has_perm("hub.view_application"))
    if denied:
        return denied
    app = get_object_or_404(application_queryset(), pk=pk)
    decorate_app(app)
    edit_form = ApplicationEditForm(instance=app)
    photo_form = PhotoForm()
    assign_form = AssignForm(initial={"owner": app.submitted_by_id})
    current_plan = ListingPlan.objects.filter(code=app.plan_code, is_active=True).first() if app.plan_code else None
    plan_form = AssignPlanForm(initial={"plan": current_plan, "billing": "quarter"} if current_plan else {"billing": "quarter"})
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update":
            edit_form = ApplicationEditForm(request.POST, request.FILES, instance=app)
            if edit_form.is_valid():
                _run(request, lambda: update_application(request.user, edit_form), "Fiche enregistrée.")
                return redirect("console:application", pk=pk)
            messages.error(request, "La fiche n'a pas été enregistrée. Vérifiez les champs signalés.")
        elif action == "publish":
            _run(request, lambda: publish_application(request.user, app), f"{app.name} est publiée.")
            return redirect("console:application", pk=pk)
        elif action == "correct":
            form = NoteForm(request.POST)
            if form.is_valid():
                _run(request, lambda: correct_application(request.user, app, form.cleaned_data["note"]), "Demande de correction envoyée.")
            else:
                messages.error(request, "Le motif n'est pas valide.")
            return redirect("console:application", pk=pk)
        elif action == "suspend":
            _run(request, lambda: suspend_application(request.user, app), f"{app.name} est suspendue.")
            return redirect("console:application", pk=pk)
        elif action == "delete":
            _run(request, lambda: delete_application(request.user, app), f"{app.name} a été supprimée.")
            if not Application.objects.filter(pk=pk).exists():
                return redirect("console:applications")
            return redirect("console:application", pk=pk)
        elif action == "confirm":
            _run(
                request,
                lambda: confirm_receipt(request.user, app.pk, request.POST.get("receipt", ""), app.fee_amount, request.POST.get("note", "")),
                f"Règlement confirmé pour {app.name}.",
            )
            return redirect("console:application", pk=pk)
        elif action == "renew":
            plan_form = AssignPlanForm(request.POST)
            if plan_form.is_valid():
                data = plan_form.cleaned_data
                _run(
                    request,
                    lambda: renew_subscription(
                        request.user, app, data["plan"], data["billing"], data["receipt"], data["note"],
                    ),
                    f"Abonnement de {app.name} renouvelé ({data['plan'].name}).",
                )
            else:
                messages.error(request, "Choisissez l'offre, la durée, la référence et le motif.")
            return redirect("console:application", pk=pk)
        elif action == "verify":
            payment = get_object_or_404(Payment, pk=request.POST.get("payment"), application=app)
            _run(request, lambda: recheck_payment(request.user, payment), "Contrôle du paiement lancé.")
            return redirect("console:application", pk=pk)
        elif action == "photo":
            photo_form = PhotoForm(request.POST, request.FILES)
            if photo_form.is_valid():
                _run(request, lambda: add_photo(request.user, app, photo_form), "Capture ajoutée.")
                return redirect("console:application", pk=pk)
            messages.error(request, "La capture n'a pas été ajoutée.")
        elif action == "drop-photo":
            photo = get_object_or_404(ApplicationPhoto, pk=request.POST.get("photo"), application=app)
            _run(request, lambda: delete_photo(request.user, photo), "Capture retirée.")
            return redirect("console:application", pk=pk)
        elif action == "assign":
            assign_form = AssignForm(request.POST)
            if assign_form.is_valid():
                owner = assign_form.cleaned_data["owner"]
                keep_coverage = app.status == Application.Status.PUBLISHED or app.paid
                _run(
                    request,
                    lambda: assign_application(request.user, app, owner),
                    (
                        f"{app.name} est maintenant gérée par {owner.get_username()}. Il doit relire et publier la fiche."
                        if keep_coverage
                        else f"{app.name} est maintenant gérée par {owner.get_username()}. Le créateur doit choisir un abonnement et soumettre la fiche."
                    ),
                )
            else:
                messages.error(request, "Choisissez le compte auquel transférer la fiche.")
            return redirect("console:application", pk=pk)
        elif action == "assign-plan":
            plan_form = AssignPlanForm(request.POST)
            if plan_form.is_valid():
                data = plan_form.cleaned_data
                _run(
                    request,
                    lambda: assign_plan_and_confirm(
                        request.user, app, data["plan"], data["billing"], data["receipt"], data["note"],
                    ),
                    f"Offre {data['plan'].name} confirmée pour {app.name}.",
                )
            else:
                messages.error(request, "Choisissez l'offre, la durée, la référence et le motif.")
            return redirect("console:application", pk=pk)
        else:
            messages.error(request, "Action inconnue.")
            return redirect("console:application", pk=pk)
    rating_avg = app.reviews.filter(is_visible=True).aggregate(avg=Avg("rating"))["avg"]
    latest_payment = app.payments.filter(status=Payment.Status.SUCCESS, verified_at__isnull=False).order_by("-verified_at").first()
    metric_chart = audience_chart([app.pk], {
        "views": app.view_count,
        "opens": app.open_count,
        "favorites": app.like_count,
        "reviews": app.review_total,
    })
    return render_console(request, "console/application.html", "applications", {
        "app": app,
        "metric_chart": metric_chart,
        "rating_avg": rating_avg,
        "latest_payment": latest_payment,
        "edit_form": edit_form,
        "note_form": NoteForm(),
        "payments": app.payments.select_related("user").order_by("-created_at")[:12],
        "photos": app.photos.all(),
        "photo_form": photo_form,
        "assign_form": AssignForm(initial={"owner": app.submitted_by_id}),
        "plan_form": plan_form,
        "blockers": _blockers(app),
    })


@staff_console
def users(request):
    denied = _guard(request, request.user.has_perm("auth.view_user"))
    if denied:
        return denied
    q = (request.GET.get("q") or "").strip()
    state = request.GET.get("state") or ""
    account_form = AccountForm(initial={"is_active": True})
    if request.method == "POST" and request.POST.get("action") == "add":
        account_form = AccountForm(request.POST)
        created: dict = {}
        if account_form.is_valid():
            def go():
                created["account"] = create_account(request.user, account_form.cleaned_data)
            _run(request, go, "Compte créé.")
            if created.get("account"):
                return redirect("console:user_action", pk=created["account"].pk)
        else:
            messages.error(request, "Le compte n'a pas été créé. Vérifiez les champs signalés.")
    qs = filter_users(user_queryset(), q, state)
    return render_console(request, "console/users.html", "comptes", {
        "page": _page(request, qs),
        "filters": _filters(request),
        "q": q,
        "state": state,
        "total": qs.count(),
        "account_form": account_form,
    })


def _account_form(account) -> AccountForm:
    phone = ""
    profile = UserProfile.objects.filter(user=account).first()
    if profile:
        phone = profile.formatted_phone
    return AccountForm(initial={
        "username": account.get_username(),
        "first_name": account.first_name,
        "last_name": account.last_name,
        "email": account.email,
        "phone": phone,
        "is_staff": account.is_staff,
        "is_active": account.is_active,
    })


@staff_console
def user_action(request, pk: int):
    denied = _guard(request, request.user.has_perm("auth.view_user"))
    if denied:
        return denied
    User = get_user_model()
    account = get_object_or_404(User.objects.annotate(app_count=Count("submissions")), pk=pk)
    form = _account_form(account)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update":
            form = AccountForm(request.POST)
            if form.is_valid():
                changed_password = {}

                def go():
                    changed_password["yes"] = update_account(request.user, account, form.cleaned_data)

                _run(request, go, "Compte enregistré.")
                if changed_password.get("yes") and account.pk == request.user.pk:
                    update_session_auth_hash(request, account)
                return redirect("console:user_action", pk=pk)
            messages.error(request, "Le compte n'a pas été enregistré. Vérifiez les champs signalés.")
        elif action == "suspend":
            _run(request, lambda: set_user_active(request.user, account, False), f"{account.get_username()} est suspendu.")
            return redirect("console:user_action", pk=pk)
        elif action == "restore":
            _run(request, lambda: set_user_active(request.user, account, True), f"{account.get_username()} est réactivé.")
            return redirect("console:user_action", pk=pk)
        elif action == "delete":
            _run(request, lambda: delete_user(request.user, account), f"{account.get_username()} a été supprimé.")
            if not User.objects.filter(pk=pk).exists():
                return redirect("console:users")
            return redirect("console:user_action", pk=pk)
        else:
            messages.error(request, "Action inconnue.")
            return redirect("console:user_action", pk=pk)
    apps = list(annotate_audience(account.submissions.select_related("category")).order_by("-created_at"))
    for app in apps:
        decorate_app(app)
    totals = {
        "likes": sum(app.like_count or 0 for app in apps),
        "reviews": sum(app.review_total or 0 for app in apps),
        "views": sum(app.view_count or 0 for app in apps),
        "opens": sum(app.open_count or 0 for app in apps),
    }
    metric_chart = audience_chart([app.pk for app in apps], {
        "views": totals["views"],
        "opens": totals["opens"],
        "favorites": totals["likes"],
        "reviews": totals["reviews"],
    }) if apps else None
    return render_console(request, "console/user.html", "comptes", {
        "account": account,
        "form": form,
        "apps": apps,
        "metric_chart": metric_chart,
        "audience": {
            "likes": totals["likes"],
            "reviews": totals["reviews"],
            "views": totals["views"],
            "opens": totals["opens"],
        },
        "phone": UserProfile.objects.filter(user=account).values_list("phone_number", flat=True).first() or "",
        "logins": account.login_events.all()[:8],
    })


@staff_console
def logins(request):
    denied = _guard(request, request.user.has_perm("auth.view_user"))
    if denied:
        return denied
    q = (request.GET.get("q") or "").strip()
    qs = LoginEvent.objects.select_related("user").order_by("-created_at")
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__email__icontains=q) | Q(ip_address__icontains=q))
    return render_console(request, "console/logins.html", "connexions", {
        "page": _page(request, qs),
        "filters": _filters(request),
        "q": q,
        "total": qs.count(),
    })


@staff_console
def payments(request):
    denied = _guard(request, request.user.has_perm("hub.view_payment"))
    if denied:
        return denied
    appearance = HubAppearance.current()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "fee":
            form = FeeForm(request.POST)
            if form.is_valid():
                _run(request, lambda: set_annual_fee(request.user, form.cleaned_data["submission_fee"]), "Tarif annuel enregistré.")
            else:
                messages.error(request, "Le tarif doit être compris entre 1 et 1 000 000 FCFA.")
        elif action == "verify":
            payment = get_object_or_404(Payment, pk=request.POST.get("payment"))
            _run(request, lambda: recheck_payment(request.user, payment), "Contrôle du paiement lancé.")
        elif action == "manual":
            form = ManualPayForm(request.POST)
            app = get_object_or_404(Application, pk=request.POST.get("application"))
            if form.is_valid():
                data = form.cleaned_data
                _run(
                    request,
                    lambda: confirm_receipt(request.user, app.pk, data["receipt"], data["amount"], data["note"]),
                    f"Paiement confirmé pour {app.name}.",
                )
            else:
                messages.error(request, "Complétez la référence, le montant et le motif.")
        elif action == "mode":
            chosen = request.POST.get("listing_mode")
            row = HubAppearance.objects.first() or HubAppearance()
            if chosen == "paid":
                row.listing_mode = "paid"
                row.free_until = None
                row.save()
                messages.success(request, "Mode automatique : le créateur paie en ligne.")
            elif chosen == "free":
                row.listing_mode = "free"
                row.free_until = None
                row.save()
                messages.success(request, "Mode manuel : le créateur est envoyé sur WhatsApp.")
            else:
                messages.error(request, "Choisissez le mode automatique ou le mode manuel.")
        elif action == "pioneer":
            form = PioneerForm(request.POST)
            row = HubAppearance.objects.first() or HubAppearance()
            if form.is_valid():
                row.pioneer_enabled = form.cleaned_data["pioneer_enabled"]
                row.pioneer_slots = form.cleaned_data["pioneer_slots"]
                row.pioneer_percent = form.cleaned_data["pioneer_percent"]
                row.save()
                messages.success(request, "Offre Pionniers enregistrée.")
            else:
                messages.error(request, "La réduction doit rester entre 0 et 90 %, et les places entre 0 et 100.")
        elif action == "plan":
            plan = get_object_or_404(ListingPlan, pk=request.POST.get("plan"))
            form = ListingPlanForm(request.POST, instance=plan)
            if form.is_valid():
                form.save()
                messages.success(request, f"Offre {form.instance.name} enregistrée.")
            else:
                messages.error(request, "L'offre n'a pas été enregistrée. Vérifiez les montants.")
        return redirect("console:payments")
    status = request.GET.get("status") or ""
    q = (request.GET.get("q") or "").strip()
    qs = Payment.objects.select_related("application", "user").order_by("-created_at")
    if status in dict(Payment.Status.choices):
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(application__name__icontains=q) | Q(manual_reference__icontains=q) | Q(user__username__icontains=q))
    return render_console(request, "console/payments.html", "paiements", {
        "page": _page(request, qs),
        "filters": _filters(request),
        "q": q,
        "status": status,
        "statuses": Payment.Status.choices,
        "fee_form": FeeForm(initial={"submission_fee": appearance.submission_fee}),
        "fee": appearance.submission_fee,
        "listing_mode": appearance.listing_mode or "paid",
        "plans": [
            (plan, ListingPlanForm(instance=plan))
            for plan in ListingPlan.objects.all()
        ],
        "pioneer_form": PioneerForm(initial={
            "pioneer_enabled": appearance.pioneer_enabled,
            "pioneer_slots": appearance.pioneer_slots,
            "pioneer_percent": appearance.pioneer_percent,
        }),
        "manual_form": ManualPayForm(),
        "total": qs.count(),
    })


@staff_console
def journal(request):
    denied = _guard(request, request.user.is_superuser or request.user.has_perm("hub.view_application"))
    if denied:
        return denied
    qs = LogEntry.objects.select_related("user", "content_type").order_by("-action_time")
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(object_repr__icontains=q)
    return render_console(request, "console/audit.html", "journal", {
        "page": _page(request, qs),
        "filters": _filters(request),
        "q": q,
        "total": qs.count(),
    })


@staff_console
def settings_view(request):
    denied = _guard(request, request.user.has_perm("hub.view_hubappearance") or request.user.has_perm("hub.change_hubappearance"))
    if denied:
        return denied
    appearance = HubAppearance.objects.first() or HubAppearance()
    if request.method == "POST":
        if not request.user.has_perm("hub.change_hubappearance"):
            messages.error(request, "Vous ne pouvez pas modifier les paramètres.")
            return redirect("console:settings")
        form = HubSettingsForm(request.POST, request.FILES, instance=appearance)
        if form.is_valid():
            saved = form.save()
            from hub.console.actions import record
            from django.contrib.admin.models import CHANGE
            record(request.user, saved, CHANGE, "Paramètres du Hub mis à jour.")
            messages.success(request, "Paramètres enregistrés.")
            return redirect("console:settings")
        messages.error(request, "Certains champs sont invalides.")
    else:
        form = HubSettingsForm(instance=appearance)
    return render_console(request, "console/settings.html", "parametres", {"form": form})


def _catalogue():
    return Category.objects.annotate(app_count=Count("application"), filter_count=Count("directory_filters")).order_by("order", "name")


@staff_console
def categories(request):
    denied = _guard(request, request.user.has_perm("hub.view_category"))
    if denied:
        return denied
    editing = None
    form = CategoryForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "delete":
            category = get_object_or_404(Category, pk=request.POST.get("category"))
            ok = _run(request, lambda: delete_category(request.user, category), "Catégorie supprimée.")
            if _hx(request):
                if not ok:
                    return _hx_toast(request)
                return _hx_partial(request, "console/_category_list.html", "categories", {"categories": _catalogue()})
            return redirect("console:categories")
        form = CategoryForm(request.POST, request.FILES)
        if action == "update":
            editing = get_object_or_404(Category, pk=request.POST.get("category"))
        if form.is_valid():
            name = form.cleaned_data["name"]
            order = form.cleaned_data.get("order") or 0
            image = form.cleaned_data.get("image")
            if action == "update":
                _run(request, lambda: update_category(request.user, editing, name, order, image), "Catégorie mise à jour.")
                if _hx(request):
                    return _hx_redirect(reverse("console:categories"))
            else:
                _run(request, lambda: add_category(request.user, name, order, image), "Catégorie ajoutée.")
                if _hx(request):
                    return _hx_partial(request, "console/_category_list.html", "categories", {"categories": _catalogue()}, close_sheet=True)
            return redirect("console:categories")
        messages.error(request, "Indiquez un nom de catégorie.")
        if _hx(request):
            response = _hx_partial(request, "console/_category_form.html", "categories", {"form": form, "editing": editing}, status=422)
            response["HX-Retarget"] = "#nouvelle"
            response["HX-Reswap"] = "outerHTML"
            return response
    else:
        edit_id = request.GET.get("edit")
        if edit_id and str(edit_id).isdigit():
            editing = Category.objects.filter(pk=edit_id).first()
            if editing:
                form = CategoryForm(initial={"name": editing.name, "order": editing.order})
    return render_console(request, "console/categories.html", "categories", {
        "categories": _catalogue(),
        "form": form,
        "editing": editing,
    })


@staff_console
def filters_view(request):
    denied = _guard(request, request.user.has_perm("hub.view_cataloguefilter"))
    if denied:
        return denied
    editing = None
    form = FilterForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action in {"delete", "toggle"}:
            item = get_object_or_404(CatalogueFilter, pk=request.POST.get("item"))
            if action == "delete":
                ok = _run(request, lambda: delete_filter(request.user, item), "Filtre supprimé.")
            else:
                ok = _run(request, lambda: set_filter_active(request.user, item, not item.is_active), "Affichage du filtre mis à jour.")
            if _hx(request):
                if not ok:
                    return _hx_toast(request)
                return _hx_partial(request, "console/_filter_list.html", "filtres", {"items": CatalogueFilter.objects.select_related("category").order_by("order", "label")})
            return redirect("console:filters")
        instance = get_object_or_404(CatalogueFilter, pk=request.POST.get("item")) if action == "update" else None
        form = FilterForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            _run(request, lambda: save_filter(request.user, form), "Filtre enregistré.")
            if _hx(request):
                if action == "update":
                    return _hx_redirect(reverse("console:filters"))
                return _hx_partial(request, "console/_filter_list.html", "filtres", {"items": CatalogueFilter.objects.select_related("category").order_by("order", "label")}, close_sheet=True)
            return redirect("console:filters")
        editing = instance
        messages.error(request, "Le filtre n'a pas été enregistré. Vérifiez les champs.")
        if _hx(request):
            response = _hx_partial(request, "console/_filter_form.html", "filtres", {"form": form, "editing": editing}, status=422)
            response["HX-Retarget"] = "#nouvelle"
            response["HX-Reswap"] = "outerHTML"
            return response
    else:
        edit_id = request.GET.get("edit")
        if edit_id and str(edit_id).isdigit():
            editing = CatalogueFilter.objects.filter(pk=edit_id).first()
            if editing:
                form = FilterForm(instance=editing)
    return render_console(request, "console/filters.html", "filtres", {
        "items": CatalogueFilter.objects.select_related("category").order_by("order", "label"),
        "form": form,
        "editing": editing,
    })


@staff_console
def sorts_view(request):
    denied = _guard(request, request.user.has_perm("hub.view_cataloguesort"))
    if denied:
        return denied
    editing = None
    form = SortForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action in {"delete", "toggle"}:
            item = get_object_or_404(CatalogueSort, pk=request.POST.get("item"))
            if action == "delete":
                ok = _run(request, lambda: delete_sort(request.user, item), "Tri supprimé.")
            else:
                ok = _run(request, lambda: set_sort_active(request.user, item, not item.is_active), "Affichage du tri mis à jour.")
            if _hx(request):
                if not ok:
                    return _hx_toast(request)
                return _hx_partial(request, "console/_sort_list.html", "tris", {"items": CatalogueSort.objects.order_by("order", "label")})
            return redirect("console:sorts")
        instance = get_object_or_404(CatalogueSort, pk=request.POST.get("item")) if action == "update" else None
        form = SortForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            _run(request, lambda: save_sort(request.user, form), "Tri enregistré.")
            if _hx(request):
                if action == "update":
                    return _hx_redirect(reverse("console:sorts"))
                return _hx_partial(request, "console/_sort_list.html", "tris", {"items": CatalogueSort.objects.order_by("order", "label")}, close_sheet=True)
            return redirect("console:sorts")
        editing = instance
        messages.error(request, "Le tri n'a pas été enregistré. Vérifiez les champs.")
        if _hx(request):
            response = _hx_partial(request, "console/_sort_form.html", "tris", {"form": form, "editing": editing}, status=422)
            response["HX-Retarget"] = "#nouvelle"
            response["HX-Reswap"] = "outerHTML"
            return response
    else:
        edit_id = request.GET.get("edit")
        if edit_id and str(edit_id).isdigit():
            editing = CatalogueSort.objects.filter(pk=edit_id).first()
            if editing:
                form = SortForm(instance=editing)
    return render_console(request, "console/sorts.html", "tris", {
        "items": CatalogueSort.objects.order_by("order", "label"),
        "form": form,
        "editing": editing,
    })


def _ads_state(request):
    query = QueryDict(request.POST.get("next") or "") if request.method == "POST" else request.GET
    q = (query.get("q") or "").strip()
    qs = Advertisement.objects.all()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(sponsor__icontains=q) | Q(section_title__icontains=q) | Q(modal_lead__icontains=q))
    try:
        number = int(query.get("page") or 1)
    except ValueError:
        number = 1
    filters = query.copy()
    for key in ("page", "edit", "sheet", "placement"):
        filters.pop(key, None)
    campaign = (
        Advertisement.objects.filter(placement=Advertisement.Placement.MODAL, is_active=True).order_by("order", "pk").first()
        or Advertisement.objects.filter(placement=Advertisement.Placement.MODAL).order_by("order", "pk").first()
    )
    return {
        "page": Paginator(qs, 20).get_page(number),
        "q": q,
        "filters": filters.urlencode(),
        "next_query": query.urlencode(),
        "total": qs.count(),
        "campaign": campaign,
    }


@staff_console
def ads(request):
    denied = _guard(request, request.user.has_perm("hub.view_advertisement"))
    if denied:
        return denied
    editing = None
    form = AdForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action in {"delete", "toggle"}:
            ad = get_object_or_404(Advertisement, pk=request.POST.get("ad"))
            if action == "delete":
                ok = _run(request, lambda: delete_ad(request.user, ad), "Publicité supprimée.")
            else:
                ok = _run(request, lambda: set_ad_active(request.user, ad, not ad.is_active), "Diffusion mise à jour.")
            if _hx(request):
                if not ok:
                    return _hx_toast(request)
                return _hx_partial(request, "console/_ad_list.html", "publicites", _ads_state(request))
            return _ads_back(request)
        instance = get_object_or_404(Advertisement, pk=request.POST.get("ad")) if action == "update" else None
        form = AdForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            _run(request, lambda: save_ad(request.user, form), "Publicité enregistrée.")
            if _hx(request):
                if action == "update":
                    return _hx_redirect(_ads_back(request).url)
                return _hx_partial(request, "console/_ad_list.html", "publicites", _ads_state(request), close_sheet=True)
            return _ads_back(request)
        editing = instance
        messages.error(request, "La publicité n'a pas été enregistrée. Vérifiez le visuel et les champs.")
        if _hx(request):
            extra = _ads_state(request)
            extra.update({"form": form, "editing": editing})
            response = _hx_partial(request, "console/_ad_form.html", "publicites", extra, status=422)
            response["HX-Retarget"] = "#nouvelle"
            response["HX-Reswap"] = "outerHTML"
            return response
    else:
        edit_id = request.GET.get("edit")
        if edit_id and str(edit_id).isdigit():
            editing = Advertisement.objects.filter(pk=edit_id).first()
            if editing:
                form = AdForm(instance=editing)
        elif request.GET.get("placement") == Advertisement.Placement.MODAL:
            form = AdForm(initial={"placement": Advertisement.Placement.MODAL, "is_active": True})
    extra = _ads_state(request)
    extra.update({"form": form, "editing": editing})
    if _hx(request):
        return render_console(request, "console/_ad_list.html", "publicites", extra)
    return render_console(request, "console/ads.html", "publicites", extra)


@staff_console
def notices(request):
    denied = _guard(request, request.user.has_perm("hub.view_application"))
    if denied:
        return denied
    if request.method == "POST":
        action = request.POST.get("action")
        notice_id = request.POST.get("notice")
        if action == "read":
            AdminNotice.objects.filter(pk=notice_id, seen_at__isnull=True).update(seen_at=timezone.now())
            messages.success(request, "Notification marquée comme lue.")
        elif action == "delete":
            deleted, _ = AdminNotice.objects.filter(pk=notice_id).delete()
            messages.success(request, "Notification supprimée." if deleted else "Notification introuvable.")
        elif action == "delete_read":
            deleted, _ = AdminNotice.objects.filter(seen_at__isnull=False).delete()
            messages.success(request, f"{deleted} notification(s) lue(s) supprimée(s).")
        elif action == "delete_all":
            deleted, _ = AdminNotice.objects.all().delete()
            messages.success(request, f"{deleted} notification(s) supprimée(s).")
        else:
            unread_notices().update(seen_at=timezone.now())
            messages.success(request, "Notifications marquées comme lues.")
        return redirect("console:notices")
    waiting = []
    if request.user.has_perm("hub.view_payment"):
        waiting = list(
            Payment.objects.filter(status=Payment.Status.PENDING)
            .select_related("application")
            .order_by("-created_at")[:12]
        )
    return render_console(request, "console/notices.html", "notifications", {
        "notices": AdminNotice.objects.select_related(
            "application", "application__category", "account", "payment",
        ).order_by("-created_at")[:80],
        "pending": Application.objects.filter(status=Application.Status.REVIEW).select_related("category", "submitted_by").order_by("-created_at")[:20],
        "incoming": Application.objects.filter(
            submitted_by__isnull=False,
            status__in=[Application.Status.DRAFT, Application.Status.REJECTED],
        ).select_related("category", "submitted_by").order_by("-updated_at")[:12],
        "waiting": waiting,
    })


@staff_console
def search(request):
    q = (request.GET.get("q") or "").strip()
    apps = []
    accounts = []
    if q and request.user.has_perm("hub.view_application"):
        apps = application_queryset().filter(name__icontains=q)[:8]
        for app in apps:
            app.pay_label = payment_label(app)
    if q and request.user.has_perm("auth.view_user"):
        accounts = filter_users(user_queryset(), q, "")[:8]
    return render_console(request, "console/search.html", "recherche", {"q": q, "apps": apps, "accounts": accounts})


@staff_console
def home_sections(request):
    denied = _guard(request, request.user.has_perm("hub.view_application"))
    if denied:
        return denied
    if request.method == "POST" and request.user.has_perm("hub.change_application"):
        action = request.POST.get("action")
        if action == "create":
            title = (request.POST.get("title") or "").strip()[:80]
            try:
                price = int(request.POST.get("price") or 0)
                days = int(request.POST.get("days") or 30)
            except ValueError:
                price, days = 0, 30
            if not title or not 1 <= price <= 1_000_000 or not 1 <= days <= 365:
                messages.error(request, "Indiquez un titre, un prix et une durée.")
                if _hx(request):
                    return _hx_toast(request)
            else:
                last = HomeSection.objects.order_by("-order").values_list("order", flat=True).first() or 0
                section = HomeSection.objects.create(slug=unique_slug(title), title=title, kind=HomeSection.Kind.CURATED, order=last + 10)
                BoostOffer.objects.create(code=BoostOffer.Code.CUSTOM, title=title, price=price, days=days, section=section)
                messages.success(request, f"Section « {title} » créée.")
                if _hx(request):
                    return _hx_partial(request, "console/_section_card.html", "sections", {
                        "section": _decorate_section(section),
                        "published": Application.objects.filter(status=Application.Status.PUBLISHED).order_by("name"),
                    })
        elif action == "price":
            offer = get_object_or_404(BoostOffer, code=BoostOffer.Code.VITRINE)
            try:
                price = int(request.POST.get("price") or 0)
                days = int(request.POST.get("days") or 30)
            except ValueError:
                price, days = 0, 30
            if 1 <= price <= 1_000_000 and 1 <= days <= 365:
                offer.price = price
                offer.days = days
                offer.save(update_fields=["price", "days"])
                messages.success(request, "Offre Notre Sélection et En ce moment mise à jour.")
            else:
                messages.error(request, "Le prix ou la durée n'est pas valide.")
        elif action == "add":
            section = get_object_or_404(HomeSection, pk=request.POST.get("section"), kind=HomeSection.Kind.CURATED)
            app = get_object_or_404(Application, pk=request.POST.get("application"), status=Application.Status.PUBLISHED)
            place(section, app)
            messages.success(request, f"{app.name} ajoutée à {section.title}.")
            if _hx(request):
                return _hx_partial(request, "console/_section_entries.html", "sections", {"section": _decorate_section(section)})
        elif action == "remove":
            entry = get_object_or_404(SectionApp, pk=request.POST.get("entry"))
            section = entry.section
            name = entry.application.name
            unplace(entry)
            messages.success(request, f"{name} retirée de la section.")
            if _hx(request):
                return _hx_partial(request, "console/_section_entries.html", "sections", {"section": _decorate_section(section)})
        elif action == "drop-premium":
            app = get_object_or_404(Application, pk=request.POST.get("application"))
            app.is_premium = False
            app.save(update_fields=["is_premium", "updated_at"])
            messages.success(request, f"{app.name} n'est plus dans Notre Sélection.")
            if _hx(request):
                section = HomeSection.objects.filter(slug="notre-selection").first()
                if section is None:
                    return _hx_toast(request)
                return _hx_partial(request, "console/_section_entries.html", "sections", {"section": _decorate_section(section)})
        elif action == "reorder":
            raw = (request.POST.get("order") or "").split(",")
            ids = []
            for piece in raw[:40]:
                piece = piece.strip()
                if piece.isdigit():
                    ids.append(int(piece))
            known = set(HomeSection.objects.filter(pk__in=ids).values_list("pk", flat=True))
            ordered = [pk for pk in ids if pk in known]
            for index, pk in enumerate(ordered):
                HomeSection.objects.filter(pk=pk).update(order=(index + 1) * 10)
            if request.headers.get("X-Requested-With") == "fetch":
                return JsonResponse({"ok": True})
            messages.success(request, "Ordre des sections enregistré.")
        elif action == "delete":
            section = get_object_or_404(HomeSection, pk=request.POST.get("section"), is_builtin=False)
            title = section.title
            section.delete()
            messages.success(request, f"Section « {title} » supprimée.")
            if _hx(request):
                return _hx_trigger(HttpResponse(status=200), request)
        else:
            messages.error(request, "Action inconnue.")
            if _hx(request):
                return _hx_toast(request)
        return redirect("console:sections")
    sections = [_decorate_section(section) for section in HomeSection.objects.order_by("order", "pk")]
    offer = BoostOffer.objects.filter(code=BoostOffer.Code.VITRINE).first()
    published = Application.objects.filter(status=Application.Status.PUBLISHED).order_by("name")
    return render_console(request, "console/sections.html", "sections", {
        "sections": sections,
        "vitrine": offer,
        "published": published,
    })
