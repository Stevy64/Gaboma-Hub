"""Balises publiques, sitemap et robots.txt.

Les fiches non publiées, les pages de compte et les filtres de recherche
ne sont pas proposés à l'indexation. Le domaine canonique est PUBLIC_BASE_URL.
"""
import json
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET

from .models import Application

PRIVATE_PREFIXES = (
    "/admin/",
    "/compte/",
    "/mon-espace/",
    "/mes-applications/",
    "/paiements/",
    "/inscription/",
    "/soumettre/",
    "/favoris/",
    "/health/",
    "/repertoire/",
)
NOINDEX_PARAMS = frozenset({"q", "vue", "tri", "page", "affichage", "recherche", "modal", "tab"})
PAGE_COPY = {
    "faq": (
        "FAQ · Gaboma Hub",
        "Réponses sur le compte, la publication d'une application et le paiement sur Gaboma Hub.",
    ),
    "terms": (
        "Conditions d'utilisation · Gaboma Hub",
        "Règles d'utilisation de Gaboma Hub : compte, fiches d'applications, paiement et responsabilités.",
    ),
    "submit": (
        "Le répertoire des créateurs gabonais.",
        "Le répertoire des créateurs gabonais.",
    ),
}


def clip(value, limit):
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    trimmed = text[: limit - 1].rstrip(" ,.;:-")
    return f"{trimmed}…"


def public_base():
    return (settings.PUBLIC_BASE_URL or "").rstrip("/")


def absolute(path):
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{public_base()}{path}"


def ensure_public_site():
    """Aligne django.contrib.sites sur PUBLIC_BASE_URL, sans domaine example.com."""
    from django.contrib.sites.models import Site
    from django.db.utils import OperationalError, ProgrammingError

    parsed = urlparse(public_base() or "http://localhost")
    domain = (parsed.netloc or "localhost")[:100]
    try:
        Site.objects.update_or_create(pk=settings.SITE_ID, defaults={"domain": domain, "name": "Gaboma Hub"})
    except (OperationalError, ProgrammingError):
        return


def request_is_noindex(request):
    path = request.path or "/"
    if any(path == prefix.rstrip("/") or path.startswith(prefix) for prefix in PRIVATE_PREFIXES):
        return True
    if any(key in request.GET for key in NOINDEX_PARAMS):
        return True
    name = getattr(getattr(request, "resolver_match", None), "url_name", "") or ""
    return name in {"catalogue", "login", "signup"}


def media_url(path):
    if not path:
        return ""
    if path.startswith(("http://", "https://")):
        return path
    return absolute(path)


def default_share_image(appearance):
    logo = getattr(appearance, "logo", None)
    if logo:
        try:
            return media_url(logo.url)
        except ValueError:
            pass
    return media_url(static("hub/images/gaboma-hero-creator.jpg"))


def dumps(data):
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def website_graph(description, image):
    base = public_base()
    return [
        {
            "@type": "WebSite",
            "name": "Gaboma Hub",
            "url": f"{base}/",
            "description": description,
            "inLanguage": "fr-FR",
        },
        {
            "@type": "Organization",
            "name": "Gaboma Hub",
            "url": f"{base}/",
            "logo": image,
        },
    ]


def page_metadata(request, appearance, application=None):
    name = getattr(getattr(request, "resolver_match", None), "url_name", "") or ""
    if application is not None:
        site_url = (getattr(application, "website_url", "") or "").strip()
        zone_hint = "gabomazone" in site_url.lower() or "gaboma" in site_url.lower()
        if zone_hint and site_url:
            title = clip(f"{application.name} · Gaboma Hub & Gabomazone", 60)
            description = clip(
                f"{application.description} Retrouvez {application.name} sur Gaboma Hub, "
                f"le répertoire des applications gabonaises, et sur {site_url}.",
                160,
            )
        else:
            title = clip(f"{application.name} · Gaboma Hub", 60)
            description = clip(
                f"{application.description} Fiche officielle sur Gaboma Hub, répertoire des applications gabonaises.",
                160,
            )
        image = default_share_image(appearance)
        if application.banner:
            image = media_url(application.banner.url)
        elif application.logo:
            image = media_url(application.logo.url)
        graph = website_graph(description, image)
        url = absolute(application.get_absolute_url())
        software = {
            "@type": "SoftwareApplication",
            "name": application.name,
            "description": description,
            "url": url,
            "applicationCategory": str(application.category),
            "operatingSystem": "Web",
            "image": image,
        }
        if application.creator_name:
            software["author"] = {"@type": "Organization", "name": application.creator_name}
        if site_url:
            software["sameAs"] = site_url
            if zone_hint:
                software["keywords"] = f"{application.name}, Gaboma Hub, Gabomazone, application gabonaise"
        graph.extend([
            {
                "@type": "WebPage",
                "name": title,
                "description": description,
                "url": url,
                "isPartOf": {"@type": "WebSite", "name": "Gaboma Hub", "url": f"{public_base()}/"},
                "about": software,
            },
            software,
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Accueil", "item": f"{public_base()}/"},
                    {"@type": "ListItem", "position": 2, "name": application.name, "item": url},
                ],
            },
        ])
    else:
        next_target = (request.GET.get("next") or "").strip()
        # /soumettre/ exige une connexion : Facebook suit vers login?next=/soumettre/.
        share_submit = name == "submit" or "/soumettre" in next_target or (request.path or "").startswith("/soumettre")
        if share_submit:
            title, description = PAGE_COPY["submit"]
        else:
            title, description = PAGE_COPY.get(name, (
                clip(getattr(appearance, "document_title", "") or "Gaboma Hub", 60),
                clip(getattr(appearance, "meta_description", "") or "Découvrez les applications des créateurs gabonais.", 160),
            ))
        # Remplace l'ancien titre de partage s'il est encore en base.
        if "Les talents du Gabon, les apps de demain" in title:
            title = "Gaboma Hub · Le répertoire des créateurs gabonais."
        image = default_share_image(appearance)
        graph = website_graph(description, image)
    noindex = request_is_noindex(request)
    return {
        "seo_title": title,
        "seo_description": description,
        "seo_canonical": absolute(request.path or "/"),
        "seo_image": image,
        "seo_noindex": noindex,
        "seo_json": "" if noindex else dumps({"@context": "https://schema.org", "@graph": graph}),
    }


class StaticViewSitemap(Sitemap):
    changefreq = "weekly"

    def items(self):
        return ["hub:home", "hub:faq", "hub:terms"]

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return 1.0 if item == "hub:home" else 0.4


class ApplicationSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return Application.objects.filter(status=Application.Status.PUBLISHED).only("slug", "updated_at")

    def lastmod(self, item):
        return item.updated_at


SITEMAPS = {
    "pages": StaticViewSitemap,
    "applications": ApplicationSitemap,
}


@require_GET
@cache_page(60 * 15)
def sitemap_xml(request):
    ensure_public_site()
    return sitemap(request, SITEMAPS)


@require_GET
def robots_txt(request):
    lines = ["User-agent: *"]
    if settings.DEBUG:
        lines.append("Disallow: /")
    else:
        lines.append("Allow: /")
        for prefix in PRIVATE_PREFIXES:
            lines.append(f"Disallow: {prefix}")
        for param in ("q", "vue", "tri", "page", "affichage", "recherche"):
            lines.append(f"Disallow: /*?{param}=")
        sitemap_url = request.build_absolute_uri("/sitemap.xml")
        public_host = urlparse(public_base()).netloc
        if public_host and public_host != request.get_host():
            sitemap_url = f"{public_base()}/sitemap.xml"
        lines.append(f"Sitemap: {sitemap_url}")
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
