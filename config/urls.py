from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

from config.health import live, ready
from hub import pwa
from hub.seo import robots_txt, sitemap_xml
from hub.views import HubLoginView

urlpatterns = [path("robots.txt", robots_txt, name="robots"), path("sitemap.xml", sitemap_xml, name="sitemap"), path("sw.js", pwa.worker), path("manifest.webmanifest", pwa.manifest), path("applications-natives/<slug:platform>/", pwa.native, name="native-app"), path("health/live/", live), path("health/ready/", ready), path("admin/systeme/", admin.site.urls), path("admin/", include("hub.console.urls")), path("compte/login/", HubLoginView.as_view(), name="login"), path("compte/", include("django.contrib.auth.urls")), path("", include("hub.urls"))]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
