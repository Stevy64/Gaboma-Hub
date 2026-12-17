import json
import uuid
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q, Avg, Count, Exists, F, OuterRef, Sum
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from django.utils import timezone
from .forms import ApplicationForm, SignupForm, ReviewForm, ProfilePhotoForm
from .metrics import audience_chart, bump_daily
from .models import Application, ApplicationPhoto, BoostOffer, BoostOrder, CatalogueSort, Category, Favorite, HomeSection, ListingPlan, Payment, PaymentEvent, Review, HubAppearance, Advertisement, SectionApp, UserProfile
from .payments.services import PaymentUnavailable, checkout_url_is_safe, normalize_reference, start_boost_checkout, start_checkout, verify_boost, verify_payment
from .ranking import for_you_order, plan_rank, ranked_ids
from .sections import curated_ids, grant_free_boost
from .seo import page_metadata
from .visitors import CAMPAIGN_SKIN, mark_campaign_seen, visitor_stats, set_visitor_cookie
from .payments.singpay import singpay_service

CATALOGUE_PAGE_SIZE = 12
RAIL_SIZE = 12
LIST_DEFER = ("about", "moderation_note")

def published_apps():
    return Application.objects.filter(status=Application.Status.PUBLISHED).select_related("category").prefetch_related("photos").defer(*LIST_DEFER)

def with_card_stats(apps):
    visible = Q(reviews__is_visible=True)
    live_boost = SectionApp.objects.filter(application_id=OuterRef("pk"), ends_at__gt=timezone.now())
    return apps.annotate(
        average_rating=Avg("reviews__rating", filter=visible),
        review_count=Count("reviews", filter=visible),
        is_boosted_flag=Exists(live_boost),
    )

def with_studio_boost(apps):
    live_boost = SectionApp.objects.filter(application_id=OuterRef("pk"), ends_at__gt=timezone.now())
    return apps.annotate(is_boosted_flag=Exists(live_boost))

def catalogue_filters(request, apps):
    query = request.GET.get("q", "").strip()[:120]
    category = request.GET.get("categorie", "")[:60]
    favorites_only = request.GET.get("vue") == "favoris"
    requested = (request.GET.get("tri") or "recent")[:20]
    allowed = set(CatalogueSort.active().values_list("key", flat=True)) or {"recent", "rating"}
    sort = requested if requested in allowed else "recent"
    if query:
        apps = apps.filter(Q(name__icontains=query) | Q(description__icontains=query) | Q(category__name__icontains=query))
    if category:
        apps = apps.filter(category__slug=category)
    if favorites_only:
        apps = apps.filter(favorite__user=request.user) if request.user.is_authenticated else apps.none()
    return apps, query, category, favorites_only, sort

def requested_page(request):
    try:
        number = int(request.GET.get("page") or 1)
    except (TypeError, ValueError):
        number = 1
    return max(1, number)

def catalogue_window(apps, request, sort, boost_leaders=False):
    """Une page du répertoire, sans noter toute la table."""
    number = requested_page(request)
    start = (number - 1) * CATALOGUE_PAGE_SIZE
    stop = start + CATALOGUE_PAGE_SIZE + 1
    if sort == "rating":
        ordered = with_card_stats(apps).order_by("-average_rating", "-review_count", "name", "pk")
        window = list(ordered[start:stop])
        return window[:CATALOGUE_PAGE_SIZE], len(window) > CATALOGUE_PAGE_SIZE, number
    if sort == "name":
        ids = list(apps.order_by("name", "pk").values_list("pk", flat=True)[start:stop])
        has_next = len(ids) > CATALOGUE_PAGE_SIZE
        ids = ids[:CATALOGUE_PAGE_SIZE]
        rows = with_card_stats(published_apps().filter(pk__in=ids)) if ids else []
        by_id = {app.pk: app for app in rows}
        return [by_id[pk] for pk in ids if pk in by_id], has_next, number
    if sort == "popular":
        ordered = with_card_stats(apps).annotate(hearts=Count("favorite")).order_by("-hearts", "-view_count", "-open_count", "name", "pk")
        window = list(ordered[start:stop])
        return window[:CATALOGUE_PAGE_SIZE], len(window) > CATALOGUE_PAGE_SIZE, number
    if sort == "for_you":
        ordered = for_you_order(with_card_stats(apps))
        window = list(ordered[start:stop])
        return window[:CATALOGUE_PAGE_SIZE], len(window) > CATALOGUE_PAGE_SIZE, number
    if boost_leaders:
        apps = apps.annotate(plan_rank=plan_rank(leaders_only=True))
        ids = list(apps.order_by("-plan_rank", "-created_at", "pk").values_list("pk", flat=True)[start:stop])
    else:
        ids = list(apps.order_by("-created_at", "pk").values_list("pk", flat=True)[start:stop])
    has_next = len(ids) > CATALOGUE_PAGE_SIZE
    ids = ids[:CATALOGUE_PAGE_SIZE]
    rows = with_card_stats(published_apps().filter(pk__in=ids)) if ids else []
    by_id = {app.pk: app for app in rows}
    return [by_id[pk] for pk in ids if pk in by_id], has_next, number

def ad_sections(ads):
    groups = []
    index = {}
    for ad in ads:
        key = (ad.rail_title, ad.rail_layout)
        if key not in index:
            slug = slugify(ad.rail_title) or ad.rail_layout
            index[key] = {"title": ad.rail_title, "layout": ad.rail_layout, "slug": f"{slug}-{len(groups)+1}", "ads": []}
            groups.append(index[key])
        index[key]["ads"].append(ad)
    return groups

def _rail_from_ids(title, slug, ids):
    if not ids:
        return None
    rows = with_card_stats(published_apps().filter(pk__in=ids))
    by_id = {app.pk: app for app in rows}
    apps = [by_id[pk] for pk in ids if pk in by_id]
    if not apps:
        return None
    return {"title": title, "slug": slug, "apps": apps, "layout": "square", "more_url": f"{reverse('hub:home')}?section={slug}#applications"}

def home_flow(limit=8):
    """Blocs de l'accueil, dans l'ordre enregistré depuis la console."""
    blocks = []
    for section in HomeSection.objects.filter(is_active=True).order_by("order", "pk"):
        if section.rank_key == "for_you":
            blocks.append({"kind": "catalogue", "title": section.title, "slug": section.slug})
            continue
        if section.kind == HomeSection.Kind.CURATED:
            ids = curated_ids(section, limit + 1)
        else:
            ids = ranked_ids(section.rank_key or "recent", limit + 1)
        rail = _rail_from_ids(section.title, section.slug, ids[:limit])
        if rail:
            rail["kind"] = "rail"
            rail["has_more"] = len(ids) > limit
            blocks.append(rail)
    return blocks

def favorite_ids_for(user, applications):
    if not user.is_authenticated:
        return set()
    ids = [app.pk for app in applications]
    if not ids:
        return set()
    return set(Favorite.objects.filter(user=user, application_id__in=ids).values_list("application_id", flat=True))

def take_ids(apps, limit=RAIL_SIZE):
    found = list(apps.order_by("-created_at", "-pk").values_list("pk", flat=True)[: limit + 1])
    return found[:limit], len(found) > limit

def discovery_rails_for(appearance):
    base = published_apps()
    available_ids, available_more = take_ids(base.exclude(website_url=""))
    upcoming_ids, upcoming_more = take_ids(base.filter(website_url=""))
    rated_ids = list(
        Review.objects.filter(is_visible=True, application__status=Application.Status.PUBLISHED)
        .values("application_id").annotate(score=Avg("rating"), votes=Count("id"))
        .order_by("-score", "-votes", "application_id")
        .values_list("application_id", flat=True)[: RAIL_SIZE + 1])
    rated_more = len(rated_ids) > RAIL_SIZE
    rated_ids = rated_ids[:RAIL_SIZE]
    wanted = list(dict.fromkeys([*available_ids, *upcoming_ids, *rated_ids]))
    by_id = {app.pk: app for app in with_card_stats(base.filter(pk__in=wanted))} if wanted else {}
    def pack(rail_id, title, subtitle, icon, ids, more):
        apps = [by_id[pk] for pk in ids if pk in by_id]
        if not apps:
            return None
        return {"id": rail_id, "title": title, "subtitle": subtitle, "icon": icon, "apps": apps, "more": more}
    rails = [pack("available-apps", appearance.rail_new_title or "Nouvellement ajoutées", appearance.rail_new_subtitle or "Des apps à ouvrir, dès maintenant.", "sparkles", available_ids, available_more)]
    rails.append(pack("rated-apps", appearance.rail_rated_title or "Appréciées par la communauté", appearance.rail_rated_subtitle or "Le classement selon vos avis.", "star", rated_ids, rated_more))
    rails.append(pack("upcoming-apps", appearance.rail_follow_title or "Les projets à suivre", appearance.rail_follow_subtitle or "Les projets dont le lien reste à compléter.", "clock", upcoming_ids, upcoming_more))
    return [rail for rail in rails if rail], [by_id[pk] for pk in available_ids[:3] if pk in by_id]

def catalogue_url(request, number, fragment=False):
    params = request.GET.copy()
    if number:
        params["page"] = number
    else:
        params.pop("page", None)
    base = reverse("hub:catalogue") if fragment else reverse("hub:home")
    query = params.urlencode()
    return f"{base}?{query}" if fragment else f"{'?' + query if query else ''}#applications"

class CataloguePage:
    def __init__(self, number, has_next):
        self.number = number
        self.has_next = has_next
    def next_page_number(self):
        return self.number + 1

@require_GET
def home(request):
    visitor_count = getattr(request, "visitor_count", None)
    visitor_token = None
    if visitor_count is None:
        visitor_count, visitor_token = visitor_stats(request)
    available_count = Application.objects.filter(status=Application.Status.PUBLISHED).exclude(website_url="").count()
    appearance = request.hub_appearance = HubAppearance.current()
    apps, query, category, favorites_only, sort = catalogue_filters(request, published_apps())
    discovery_rails, spotlight = [], []
    section = (request.GET.get("section") or "")[:40]
    home_section = HomeSection.objects.filter(slug=section, is_active=True).first() if section else None
    if home_section is None:
        section = ""
    elif home_section.kind == HomeSection.Kind.CURATED:
        apps = apps.filter(pk__in=curated_ids(home_section, 200) or [0])
    elif home_section.rank_key == "popular":
        sort = "popular"
    elif home_section.rank_key == "for_you":
        sort = "for_you"
    else:
        sort = "recent"
    if not section and not query and not category and not favorites_only and "tri" not in request.GET:
        sort = "for_you"
    is_filtered = bool(section or query or category or favorites_only or "tri" in request.GET or "q" in request.GET or "categorie" in request.GET)
    browsing = not is_filtered
    categories = list(Category.objects.all())
    selected_category_name = next((cat.name for cat in categories if cat.slug == category), "")
    live_ads = list(Advertisement.live())
    discovery_ads = [ad for ad in live_ads if ad.placement in {Advertisement.Placement.DISCOVERY, Advertisement.Placement.HERO}]
    catalogue_ads = [ad for ad in live_ads if ad.placement == Advertisement.Placement.CATALOGUE]
    promo_sections = ad_sections(discovery_ads) if browsing else []
    catalogue_sections = ad_sections(catalogue_ads) if browsing else []
    layout = request.GET.get("affichage")
    if layout in {"grid", "list"}:
        request.session["catalogue_layout"] = layout
    else:
        layout = request.session.get("catalogue_layout", "grid")
    layout_urls = {}
    for mode in ["grid", "list"]:
        params = request.GET.copy()
        params["affichage"] = mode
        layout_urls[mode] = f"?{params.urlencode()}#applications"
    applications, has_next, number = catalogue_window(apps, request, sort, boost_leaders=bool(category))
    catalogue_page = CataloguePage(number, has_next)
    next_number = catalogue_page.next_page_number() if has_next else None
    flow = home_flow() if browsing else []
    browse_rails = [block for block in flow if block["kind"] == "rail"]
    rail_apps = [app for rail in browse_rails for app in rail["apps"]]
    response = render(request, "hub/home.html", {"visitor_count": visitor_count, "available_count": available_count,"applications": applications, "catalogue_page": catalogue_page, "catalogue_next": catalogue_url(request, next_number, fragment=True) if next_number else "", "catalogue_more": catalogue_url(request, next_number) if next_number else "", "total": apps.count(), "favorite_ids": favorite_ids_for(request.user, [*applications, *rail_apps]), "browse_rails": browse_rails, "home_flow": flow,
        "is_filtered": is_filtered, "section": section, "section_title": home_section.title if home_section else "", "selected_category_name": selected_category_name,
        "query": query, "selected_category": category, "favorites_only": favorites_only, "categories": categories, "spotlight": spotlight, "sort": sort,
        "layout": layout, "layout_urls": layout_urls, "appearance": appearance, "discovery_rails": discovery_rails,
        "hero_slides": list(appearance.slides.filter(is_active=True)) if appearance.pk else [],
        "showcase_ads": [], "discovery_ads": discovery_ads, "catalogue_ads": catalogue_ads,
        "promo_sections": promo_sections, "catalogue_sections": catalogue_sections})
    return set_visitor_cookie(response, visitor_token)

@require_GET
def section_more(request, slug):
    """Suite d'une section, renvoyée au rail sans recharger l'accueil."""
    section = get_object_or_404(HomeSection, slug=slug, is_active=True)
    try:
        offset = max(0, min(int(request.GET.get("offset") or 0), 400))
    except ValueError:
        offset = 0
    page = 8
    if section.rank_key == "for_you":
        ids = []
    elif section.kind == HomeSection.Kind.CURATED:
        ids = curated_ids(section, offset + page + 1)
    else:
        ids = ranked_ids(section.rank_key or "recent", offset + page + 1)
    chunk = ids[offset:offset + page]
    apps = []
    if chunk:
        rows = with_card_stats(published_apps().filter(pk__in=chunk))
        by_id = {app.pk: app for app in rows}
        apps = [by_id[pk] for pk in chunk if pk in by_id]
    return render(request, "hub/_rail_more.html", {
        "applications": apps,
        "favorite_ids": favorite_ids_for(request.user, apps),
        "has_more": len(ids) > offset + page,
        "section_slug": section.slug,
        "next_offset": offset + page,
    })


@require_GET
def catalogue(request):
    apps, _query, category, _favorites_only, sort = catalogue_filters(request, published_apps())
    applications, has_next, number = catalogue_window(apps, request, sort, boost_leaders=bool(category))
    next_number = number + 1 if has_next else None
    return render(request, "hub/_catalogue_page.html", {
        "applications": applications, "favorite_ids": favorite_ids_for(request.user, applications),
        "catalogue_next": catalogue_url(request, next_number, fragment=True) if next_number else ""})

@require_GET
def terms(request):
    return render(request, "hub/terms.html")

@require_GET
def faq(request):
    return render(request, "hub/faq.html")

def _record_app_view(request, app):
    Application.objects.filter(pk=app.pk).update(view_count=F("view_count") + 1)
    app.view_count = (app.view_count or 0) + 1
    bump_daily(app.pk, "views")

@require_GET
def detail(request, slug):
    app = get_object_or_404(Application.objects.select_related("category").prefetch_related("photos"), slug=slug, status=Application.Status.PUBLISHED)
    _record_app_view(request, app)
    return render(request, "hub/detail.html", detail_context(request, app))

@require_GET
def open_application(request, slug):
    app = get_object_or_404(Application, slug=slug, status=Application.Status.PUBLISHED)
    if not app.website_url:
        return redirect(app.get_absolute_url())
    Application.objects.filter(pk=app.pk).update(open_count=F("open_count") + 1)
    bump_daily(app.pk, "opens")
    return redirect(app.website_url)

def detail_context(request, app, review_form=None):
    favorite = request.user.is_authenticated and Favorite.objects.filter(user=request.user, application=app).exists()
    reviews = app.reviews.filter(is_visible=True).select_related("user")
    stats = reviews.aggregate(average=Avg("rating"), count=Count("id"))
    distribution = {row["rating"]: row["count"] for row in reviews.order_by().values("rating").annotate(count=Count("id"))}
    bars = [{"rating": i, "count": distribution.get(i, 0), "percent": round(distribution.get(i, 0) * 100 / (stats["count"] or 1))} for i in range(5, 0, -1)]
    own_review = app.reviews.filter(user=request.user).first() if request.user.is_authenticated else None
    appearance = getattr(request, "hub_appearance", None) or HubAppearance.current()
    return {"application": app, "is_favorite": favorite, **page_metadata(request, appearance, app),
        "review_stats": stats, "review_bars": bars, "review_page": Paginator(reviews, 10).get_page(request.GET.get("page")),
        "own_review": own_review, "review_form": review_form if review_form is not None else ReviewForm(instance=own_review)}

@login_required
@require_POST
def save_review(request, slug):
    app = get_object_or_404(Application, slug=slug, status=Application.Status.PUBLISHED)
    existing = Review.objects.filter(application=app, user=request.user).first()
    if existing and not existing.is_visible:
        messages.info(request, "Votre avis a été masqué par la modération. Contactez l'administration pour son réexamen.")
        return redirect(f"{app.get_absolute_url()}#avis")
    form = ReviewForm(request.POST)
    if form.is_valid():
        _review, created = Review.objects.update_or_create(application=app, user=request.user, defaults=form.cleaned_data)
        if created:
            bump_daily(app.pk, "reviews")
        messages.success(request, "Merci ! Votre avis a été enregistré.")
    else:
        return render(request, "hub/detail.html", detail_context(request, app, form), status=400)
    return redirect(f"{app.get_absolute_url()}#avis")

@login_required
@require_POST
def delete_review(request, slug):
    app = get_object_or_404(Application, slug=slug, status=Application.Status.PUBLISHED)
    review = Review.objects.filter(application=app, user=request.user).first()
    if review is not None:
        day = timezone.localtime(review.created_at).date()
        visible = review.is_visible
        review.delete()
        if visible:
            bump_daily(app.pk, "reviews", -1, day)
    messages.success(request, "Votre avis a été supprimé.")
    return redirect(f"{app.get_absolute_url()}#avis")

@login_required
@require_POST
def toggle_favorite(request, public_id):
    app = get_object_or_404(Application, public_id=public_id, status=Application.Status.PUBLISHED)
    favorite, created = Favorite.objects.get_or_create(user=request.user, application=app)
    if created:
        bump_daily(app.pk, "favorites")
    else:
        day = timezone.localtime(favorite.created_at).date()
        favorite.delete()
        bump_daily(app.pk, "favorites", -1, day)
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"liked": created})
    next_url = request.POST.get("next", reverse("hub:home"))
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()): next_url = reverse("hub:home")
    return redirect(next_url)

def prepare_auth_forms(login_form, signup_form):
    login_form.auto_id = "id_login_%s"
    signup_form.auto_id = "id_signup_%s"
    login_form.fields["username"].label = "Nom d'utilisateur ou téléphone"
    login_form.fields["username"].widget.attrs["placeholder"] = "Nom ou 074 12 34 56"
    login_form.fields["password"].widget.attrs.setdefault("placeholder", "Mot de passe")
    signup_form.fields["username"].widget.attrs.setdefault("placeholder", "Nom d'utilisateur")
    signup_form.fields["phone_number"].widget.attrs.setdefault("placeholder", "074 12 34 56")
    signup_form.fields["password1"].widget.attrs.setdefault("placeholder", "Mot de passe")
    signup_form.fields["password2"].widget.attrs.setdefault("placeholder", "Confirmer")
    return login_form, signup_form

class HubLoginView(LoginView):
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        """Toujours l'espace compte après connexion, même si un next est présent."""
        return reverse("hub:dashboard")

    def get_template_names(self):
        if self.request.GET.get("modal") == "1":
            return ["registration/login_modal.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["auth_mode"] = "signup" if self.request.GET.get("tab") == "signup" else "login"
        context["login_form"], context["signup_form"] = prepare_auth_forms(context["form"], SignupForm())
        if not context.get("next"):
            context["next"] = reverse("hub:dashboard")
        return context

def offer_quote(plan, appearance, billing):
    """Tarif et durée : 1 mois, 3 mois (+1 mois offert) ou un an (+2 mois offerts)."""
    return plan.quote(billing)

def _app_link(app):
    """Lien WhatsApp opaque : fiche publique si publiée, sinon jeton signé (pas de /admin/)."""
    from django.conf import settings

    from hub.refs import app_ref_url

    if app.status == Application.Status.PUBLISHED:
        return f"{settings.PUBLIC_BASE_URL}{app.get_absolute_url()}"
    return app_ref_url(app)

def quarterly_report(application):
    """Totaux du trimestre en cours, à partir des compteurs déjà enregistrés."""
    from datetime import date

    from hub.models import AppDailyStat

    today = timezone.localdate()
    start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)
    totals = AppDailyStat.objects.filter(application=application, day__gte=start, day__lte=today).aggregate(
        views=Sum("views"), opens=Sum("opens"), favorites=Sum("favorites"), reviews=Sum("reviews"),
    )
    return {
        "label": f"T{(today.month - 1) // 3 + 1} {today.year}",
        "views": totals["views"] or 0,
        "opens": totals["opens"] or 0,
        "favorites": totals["favorites"] or 0,
        "reviews": totals["reviews"] or 0,
    }

def signup(request):
    if request.user.is_authenticated: return redirect("hub:dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        from .notices import notice_account_created
        notice_account_created(user)
        login(request, user, backend="hub.auth_backends.PhoneOrUsernameBackend")
        request.session["hub_welcome"] = True
        return redirect("hub:dashboard")
    login_form, signup_form = prepare_auth_forms(AuthenticationForm(request), form)
    return render(request, "registration/signup.html", {"auth_mode": "signup", "login_form": login_form, "signup_form": signup_form})

@login_required
def dashboard(request):
    profile = UserProfile.objects.filter(user=request.user).first()
    photo_form = ProfilePhotoForm(instance=profile) if profile else None
    tab = request.GET.get("vue") if request.GET.get("vue") in {"apps", "audience", "compte"} else "apps"
    if request.method == "POST":
        tab = "compte"
        if profile:
            photo_form = ProfilePhotoForm(request.POST, request.FILES, instance=profile)
            if photo_form.is_valid():
                photo_form.save()
                return redirect(f"{reverse('hub:dashboard')}?vue=compte")
    base = with_studio_boost(
        Application.objects.filter(submitted_by=request.user)
        .select_related("category")
        .annotate(
            like_count=Count("favorite", distinct=True),
            review_total=Count("reviews", filter=Q(reviews__is_visible=True), distinct=True),
            rating_avg=Avg("reviews__rating", filter=Q(reviews__is_visible=True)),
        )
        .order_by("-created_at")
    )
    published_rows = base.filter(status=Application.Status.PUBLISHED)
    totals = published_rows.aggregate(
        likes=Sum("like_count"),
        reviews=Sum("review_total"),
        views=Sum("view_count"),
        opens=Sum("open_count"),
    )
    app_query = request.GET.get("q", "").strip()
    app_etat = request.GET.get("etat", "")
    if app_etat not in {"draft", "review", "published", "rejected"}:
        app_etat = ""
    listed = base
    if app_query:
        listed = listed.filter(name__icontains=app_query)
    if app_etat:
        listed = listed.filter(status=app_etat)
    app_total = base.count()
    audience = {
        "likes": totals["likes"] or 0,
        "reviews": totals["reviews"] or 0,
        "views": totals["views"] or 0,
        "opens": totals["opens"] or 0,
        "published": published_rows.count(),
    }
    audience_app = None
    metric_chart = None
    focus = (request.GET.get("app") or "").strip()
    if tab == "audience" and focus:
        audience_app = published_rows.filter(public_id=focus).first()
        if audience_app is not None:
            audience_app.rating_avg = audience_app.reviews.filter(is_visible=True).aggregate(avg=Avg("rating"))["avg"]
            audience_app.recent_payments = list(audience_app.payments.order_by("-created_at")[:8])
            audience_app.quarter_report = quarterly_report(audience_app) if audience_app.plan_code == "leader" else None
            metric_chart = audience_chart([audience_app.pk], {
                "views": audience_app.view_count,
                "opens": audience_app.open_count,
                "favorites": audience_app.like_count,
                "reviews": audience_app.review_total,
            })
    elif tab == "audience" and audience["published"]:
        metric_chart = audience_chart(published_rows.values("pk"), {
            "views": audience["views"],
            "opens": audience["opens"],
            "favorites": audience["likes"],
            "reviews": audience["reviews"],
        })
    show_welcome = bool(request.session.pop("hub_welcome", False))
    return render(request, "hub/dashboard.html", {
        "applications": Paginator(listed, 24).get_page(request.GET.get("page")),
        "app_total": app_total,
        "app_query": app_query,
        "app_etat": app_etat,
        "published_apps": Paginator(published_rows, 24).get_page(request.GET.get("apage")),
        "audience": audience,
        "audience_app": audience_app,
        "metric_chart": metric_chart,
        "studio_tab": tab,
        "show_welcome": show_welcome,
        "photo_form": photo_form,
        "boost_offers": list(BoostOffer.objects.filter(is_active=True, price__gt=0).select_related("section")),
    })

@login_required
def submit_application(request):
    if request.user.is_staff:
        return redirect("console:application_add")
    form = ApplicationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        app = form.save(commit=False)
        app.submitted_by = request.user
        app.color = Application.Color.WHITE
        app.fee_amount = HubAppearance.current().submission_fee
        app.slug = f"{slugify(app.name)[:65] or 'application'}-{uuid.uuid4().hex[:10]}"
        app.status = Application.Status.DRAFT
        app.is_admin_added = False
        app.save()
        for order, upload in enumerate(form.cleaned_data.get("showcase") or []):
            ApplicationPhoto.objects.create(application=app, image=upload, order=order)
        from .notices import notice_submission_created
        notice_submission_created(app)
        return redirect("hub:submission", public_id=app.public_id)
    return render(request, "hub/submit.html", {"form": form})

@login_required
@require_GET
def submission(request, public_id):
    app = get_object_or_404(Application.objects.select_related("category"), public_id=public_id, submitted_by=request.user)
    appearance = HubAppearance.current()
    owned = Application.objects.filter(submitted_by=request.user).exclude(
        status=Application.Status.ARCHIVED,
    ).exclude(pk=app.pk).count()
    ratio = appearance.pioneer_remaining_percent()
    casts = {
        "decouverte": "hub/images/gaboma-hero-creator.jpg",
        "croissance": "hub/images/gaboma-auth-creator.jpg",
        "leader": "hub/images/gaboma-welcome-creator.png",
    }
    fallback = (
        "hub/images/gaboma-hero-creator.jpg",
        "hub/images/gaboma-auth-creator.jpg",
        "hub/images/gaboma-welcome-creator.png",
    )
    plans = []
    for plan in ListingPlan.objects.filter(is_active=True):
        plan.due = plan.annual_price
        plan.quarter = plan.quarter_due()
        plan.month = plan.month_due()
        plan.glyph = {"decouverte": "compass", "croissance": "rocket", "leader": "shield"}.get(plan.code, "sparkles")
        plan.monthly_hint = max(1, plan.due // 12)
        plan.pioneer = ratio < 100
        plan.wa = appearance.whatsapp_href(plan.whatsapp_text(app.name, plan.due)) if appearance.is_manual() else ""
        plan.blocked = owned >= plan.app_limit
        highlights = []
        for line in plan.perk_lines():
            if "application" in line.lower() and len(line) < 42:
                continue
            highlights.append(line)
            if len(highlights) == 2:
                break
        plan.highlights = highlights
        plan.cast = casts.get(plan.code) or fallback[len(plans) % 3]
        plans.append(plan)
    return render(request, "hub/submission.html", {
        "application": app, "payments": app.payments.all(), "paid": app.paid,
        "singpay_ready": singpay_service.is_configured,
        "manual_mode": appearance.is_manual(),
        "plans": plans,
        "owned_apps": owned,
    })

@login_required
@require_POST
def confirm_submission(request, public_id):
    app = get_object_or_404(Application, public_id=public_id, submitted_by=request.user)
    if request.POST.get("confirm") != "yes":
        messages.error(request, "Cochez la confirmation après avoir relu toutes les informations.")
        return redirect("hub:submission", public_id=app.public_id)
    try:
        app.publish_by_creator()
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("hub:submission", public_id=app.public_id)
    messages.success(request, "Votre application est publiée sur le Hub.")
    return redirect(f"{reverse('hub:submission', args=[app.public_id])}?published=1")

@login_required
def edit_submission(request, public_id):
    app = get_object_or_404(
        Application.objects.exclude(status=Application.Status.ARCHIVED),
        public_id=public_id, submitted_by=request.user, is_admin_added=False,
    )
    was_published = app.status == Application.Status.PUBLISHED
    form = ApplicationForm(request.POST or None, request.FILES or None, instance=app)
    if request.method == "POST" and form.is_valid():
        app = form.save(commit=False)
        if was_published:
            app.status = Application.Status.REVIEW
        elif app.status == Application.Status.REJECTED:
            app.status = Application.Status.DRAFT
        app.moderation_note = ""
        app.save()
        start = app.photos.count()
        for offset, upload in enumerate(form.cleaned_data.get("showcase") or []):
            ApplicationPhoto.objects.create(application=app, image=upload, order=start + offset)
        if was_published:
            from .notices import notice_submission_review
            notice_submission_review(app)
            messages.success(request, "Modifications envoyées. L'équipe Gaboma Hub les valide avant la remise en ligne.")
        else:
            messages.success(request, "Fiche mise à jour. Relisez-la puis confirmez la publication." if app.paid else "Fiche mise à jour.")
        return redirect("hub:submission", public_id=app.public_id)
    return render(request, "hub/submit.html", {"form": form, "editing": True, "application": app, "submission_fee": app.fee_amount})

@login_required
@require_POST
def checkout(request, public_id):
    app = get_object_or_404(Application, public_id=public_id, submitted_by=request.user)
    appearance = HubAppearance.current()
    if appearance.is_manual():
        plan = ListingPlan.objects.filter(pk=request.POST.get("plan"), is_active=True).first()
        if plan is None:
            messages.error(request, "En mode manuel, choisissez une offre pour écrire sur WhatsApp.")
            return redirect("hub:submission", public_id=app.public_id)
        owned = Application.objects.filter(submitted_by=request.user).exclude(
            status=Application.Status.ARCHIVED,
        ).exclude(pk=app.pk).count()
        if owned >= plan.app_limit:
            messages.error(request, f"L'offre {plan.name} couvre {plan.app_limit} application{'s' if plan.app_limit > 1 else ''}. Choisissez une offre supérieure.")
            return redirect("hub:submission", public_id=app.public_id)
        amount, _term_days, per = offer_quote(plan, appearance, request.POST.get("billing"))
        if app.fee_amount != amount or app.plan_code != plan.code:
            app.fee_amount = amount
            app.plan_code = plan.code
            app.save(update_fields=["fee_amount", "plan_code", "updated_at"])
        href = appearance.whatsapp_href(plan.whatsapp_text(app.name, amount, _app_link(app), per))
        if href:
            return redirect(href)
        messages.success(request, f"Offre {plan.name} enregistrée. Le numéro WhatsApp n'est pas encore configuré.")
        return redirect("hub:submission", public_id=app.public_id)
    if request.POST.get("accept") != "yes":
        messages.error(request, "Confirmez l'offre avant de continuer vers Paiement Mobile.")
        return redirect("hub:submission", public_id=app.public_id)
    plan = ListingPlan.objects.filter(pk=request.POST.get("plan"), is_active=True).first()
    term_days = None
    if plan:
        owned = Application.objects.filter(submitted_by=request.user).exclude(
            status=Application.Status.ARCHIVED,
        ).exclude(pk=app.pk).count()
        if owned >= plan.app_limit:
            messages.error(request, f"L'offre {plan.name} couvre {plan.app_limit} application{'s' if plan.app_limit > 1 else ''}. Choisissez une offre supérieure.")
            return redirect("hub:submission", public_id=app.public_id)
        amount, term_days, _per = offer_quote(plan, appearance, request.POST.get("billing"))
        if app.fee_amount != amount or app.plan_code != plan.code:
            app.fee_amount = amount
            app.plan_code = plan.code
            app.save(update_fields=["fee_amount", "plan_code", "updated_at"])
    try:
        payment = start_checkout(app, request.user, term_days=term_days)
    except PaymentUnavailable as exc:
        return render(request, "hub/payment_unavailable.html", {"application": app, "reason": str(exc)}, status=503)
    except (ValidationError, IntegrityError):
        messages.info(request, "Un paiement ou une validation existe déjà. Vérifiez son état.")
        return redirect("hub:submission", public_id=app.public_id)
    if payment.status == Payment.Status.PENDING and checkout_url_is_safe(payment.checkout_url): return redirect(payment.checkout_url)
    return redirect("hub:payment-return", public_id=payment.public_id)

@login_required
def boost_application(request, public_id):
    app = get_object_or_404(Application, public_id=public_id, submitted_by=request.user, status=Application.Status.PUBLISHED)
    offers = list(BoostOffer.objects.filter(is_active=True, price__gt=0).select_related("section"))
    if request.method == "POST":
        wants_json = request.headers.get("X-Requested-With") == "fetch"
        offer = get_object_or_404(BoostOffer, pk=request.POST.get("offer"), is_active=True, price__gt=0)
        if request.POST.get("free"):
            try:
                grant_free_boost(app, request.user, offer)
            except ValidationError as exc:
                message = " ".join(exc.messages)
                if wants_json:
                    return JsonResponse({"ok": False, "message": message}, status=400)
                messages.error(request, message)
                return redirect("hub:dashboard")
            if wants_json:
                return JsonResponse({"ok": True, "applied": True, "redirect": reverse("hub:dashboard")})
            messages.success(request, "Votre application est mise en avant.")
            return redirect("hub:dashboard")
        try:
            order = start_boost_checkout(app, request.user, offer)
        except PaymentUnavailable as exc:
            if wants_json:
                return JsonResponse({"ok": False, "message": str(exc)}, status=503)
            return render(request, "hub/payment_unavailable.html", {"application": app, "reason": str(exc)}, status=503)
        except ValidationError as exc:
            message = " ".join(exc.messages)
            if wants_json:
                return JsonResponse({"ok": False, "message": message}, status=400)
            messages.error(request, message)
            return redirect("hub:dashboard")
        if order.status == BoostOrder.Status.PENDING and checkout_url_is_safe(order.checkout_url):
            if wants_json:
                return JsonResponse({"ok": True, "checkout_url": order.checkout_url})
            return redirect(order.checkout_url)
        message = order.verification_message or "Le paiement n'a pas pu démarrer. Réessayez dans un instant."
        if wants_json:
            return JsonResponse({"ok": False, "message": message}, status=503)
        messages.error(request, message)
        return redirect("hub:dashboard")
    return render(request, "hub/boost.html", {"application": app, "offers": offers, "free_left": app.free_boosts_left()})

@login_required
@require_GET
def boost_return(request, public_id):
    order = get_object_or_404(BoostOrder.objects.select_related("offer", "application"), public_id=public_id, user=request.user)
    return render(request, "hub/boost_return.html", {"order": order})

@require_POST
def dismiss_campaign(request):
    """Enregistre en cookie de session que la modale campagne a été vue."""
    campaign = (
        Advertisement.live()
        .filter(placement=Advertisement.Placement.MODAL, pk=request.POST.get("id"))
        .first()
    )
    skin = (request.POST.get("skin") or CAMPAIGN_SKIN).strip()[:12] or CAMPAIGN_SKIN
    response = JsonResponse({"ok": True})
    if campaign:
        mark_campaign_seen(response, campaign.pk, skin)
    return response

@require_GET
def open_app_ref(request, token):
    """Ouvre une fiche côté équipe via un jeton signé. Invalide ou non-staff → 404."""
    from django.core.signing import BadSignature, SignatureExpired

    from hub.refs import decode_app_ref

    try:
        app_id = decode_app_ref(token)
    except (BadSignature, SignatureExpired, KeyError, TypeError, ValueError):
        raise Http404()
    if not request.user.is_authenticated:
        login_url = reverse("login")
        return redirect(f"{login_url}?next={request.path}")
    if not request.user.is_staff:
        raise Http404()
    if not Application.objects.filter(pk=app_id).exists():
        raise Http404()
    return redirect("console:application", pk=app_id)

@login_required
@require_GET
def payment_return(request, public_id):
    payment = get_object_or_404(Payment.objects.select_related("application"), public_id=public_id, user=request.user)
    appearance = HubAppearance.current()
    assistance_href = appearance.whatsapp_href(
        f"Bonjour, je souhaite une assistance pour le paiement {payment.reference} "
        f"de « {payment.application.name} » sur Gaboma Hub."
    )
    return render(request, "hub/payment_return.html", {"payment": payment, "assistance_href": assistance_href})

@login_required
@require_POST
def check_payment(request, public_id):
    payment = get_object_or_404(Payment, public_id=public_id, user=request.user)
    messages.info(request, verify_payment(payment))
    return redirect("hub:payment-return", public_id=payment.public_id)

@csrf_exempt
@require_POST
def singpay_callback(request):
    if len(request.body) > 65536: return JsonResponse({"ok": False}, status=413)
    try:
        raw = request.body.decode("utf-8")
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError): return JsonResponse({"ok": False}, status=400)
    if not isinstance(payload, dict): return JsonResponse({"ok": False}, status=400)
    valid = singpay_service.verify_webhook_signature(raw, request.headers.get("X-Signature", ""), request.headers.get("X-Timestamp", ""))
    ref = normalize_reference(payload.get("reference") or payload.get("order_id") or payload.get("ref"))
    event = PaymentEvent.objects.create(reference=ref[:100], signature_valid=valid, result="reçu" if valid else "signature invalide")
    if not valid: return JsonResponse({"ok": False}, status=400)
    payment = Payment.objects.filter(reference=ref).first() if ref else None
    if not payment:
        provider_id = str(payload.get("transaction_id") or payload.get("id") or payload.get("transactionId") or "").strip()
        payment = Payment.objects.filter(provider_transaction_id=provider_id).first() if provider_id else None
    if not payment:
        order = BoostOrder.objects.filter(reference=ref).first() if ref else None
        if not order and provider_id:
            order = BoostOrder.objects.filter(provider_transaction_id=provider_id).first()
        if not order:
            event.result = "transaction inconnue"
            event.save(update_fields=["result"])
            return JsonResponse({"ok": True, "matched": False})
        event.result = verify_boost(order)[:120]
        event.save(update_fields=["result"])
        order.refresh_from_db()
        pending = order.status == BoostOrder.Status.PENDING
        return JsonResponse({"ok": not pending}, status=503 if pending else 200)
    event.result = verify_payment(payment)[:120]
    event.save(update_fields=["result"])
    return JsonResponse({"ok": payment.status != Payment.Status.PENDING}, status=503 if payment.status == Payment.Status.PENDING else 200)
