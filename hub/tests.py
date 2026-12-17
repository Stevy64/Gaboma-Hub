import hashlib
import hmac
import json
import time
import tempfile
from io import BytesIO
from pathlib import Path
from datetime import timedelta
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch
from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .admin import ApplicationAdmin, AppearanceAdmin
from .forms import ApplicationForm
from .models import Application, AppDailyStat, AdminNotice, CatalogueFilter, Category, Favorite, HeroSlide, HomeSection, LoginEvent, Payment, PaymentEvent, Review, HubAppearance, HubVisitor, Advertisement, SubmissionNotice
from .payments.services import PaymentUnavailable, checkout_url_is_safe, exact_amount, start_checkout, verify_payment
from .payments.singpay import SingPayService

CONFIG = {"SINGPAY_API_KEY": "test-key", "SINGPAY_API_SECRET": "test-secret", "SINGPAY_MERCHANT_ID": "test-wallet",
          "SINGPAY_DISBURSEMENT_ID": "test-disbursement", "SINGPAY_WEBHOOK_SECRET": "test-webhook", "PUBLIC_BASE_URL": "http://testserver"}

@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class HubTestCase(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory(prefix="gaboma-hub-tests-")
        assert Path(media.name).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        self.addCleanup(media.cleanup)
        media_setting = override_settings(MEDIA_ROOT=media.name)
        media_setting.enable()
        self.addCleanup(media_setting.disable)
        self.user = User.objects.create_user("alice", email="alice@example.test", password="MotDePasseDeTest789!")
        self.other = User.objects.create_user("bob", password="AutreMotDePasse789!")
        self.admin = User.objects.create_superuser("admin-test", email="admin@example.test", password="AdminDeTest789!")
        self.category = Category.objects.create(name="Productivité", slug="productivite")
        self.app = Application.objects.create(name="Application externe", slug="application-externe", category=self.category,
            description="Un outil d'un autre éditeur.", website_url="https://example.com", submitted_by=self.user, fee_amount=2000)
    def image_upload(self, name="image.png"):
        output = BytesIO()
        Image.new("RGB", (64, 32), "blue").save(output, format="PNG")
        return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")
    def payment(self, **kwargs):
        defaults = {"application": self.app, "user": self.user, "amount": 2000, "reference": "HUB-TEST-REFERENCE"}
        defaults.update(kwargs)
        return Payment.objects.create(**defaults)
    def remote(self, **kwargs):
        data = {"status": "success", "amount": 2000, "order_id": "REF-HUB-TEST-REFERENCE", "transaction_id": "provider-test-id", "raw": {"currency": "XAF", "portefeuille": "test-wallet"}}
        data.update(kwargs)
        return data

class HomepageOptionsTests(HubTestCase):
    def test_home_uses_dual_modes_without_discovery_rails(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        response = self.client.get("/")
        self.assertEqual(response.context["discovery_rails"], [])
        self.assertContains(response, 'data-home-mode="hero"')
        self.assertContains(response, 'data-home-mode="search"')
        self.assertContains(response, 'data-search-ocean')
        self.assertNotContains(response, 'class="app-rail"')
        self.assertNotContains(response, 'class="territory-strip"')
        self.assertNotContains(response, 'class="creator-banner"')
    def test_search_and_favorites_open_engine_without_hero(self):
        for params in [{"q": "inexistant"}, {"vue": "favoris"}, {"categorie": "productivite"}, {"tri": "rating"}]:
            response = self.client.get("/", params)
            self.assertEqual(response.context["discovery_rails"], [])
            self.assertEqual(response.context["browse_rails"], [])
            self.assertTrue(response.context["is_filtered"])
            self.assertNotContains(response, 'data-home-mode="hero"')
            self.assertContains(response, 'data-ocean-open="true"')
            self.assertContains(response, "is-filtered-results")
            if params.get("vue") != "favoris":
                self.assertContains(response, "is-feed-grid")
            self.assertNotContains(response, 'class="app-rail"')

    def test_filtered_grid_progressive_infinite_pagination(self):
        from hub.views import CATALOGUE_PAGE_SIZE
        for index in range(CATALOGUE_PAGE_SIZE + 5):
            app = Application.objects.create(
                name=f"Flux App {index:02d}", slug=f"flux-app-{index:02d}",
                category=self.category, description="Application paginée.",
                website_url="https://example.com", is_admin_added=True,
            )
            app.approve(self.admin)
        page1 = self.client.get("/", {"categorie": self.category.slug})
        self.assertTrue(page1.context["is_filtered"])
        self.assertEqual(len(page1.context["applications"]), CATALOGUE_PAGE_SIZE)
        self.assertEqual(page1.context["total"], CATALOGUE_PAGE_SIZE + 5)
        self.assertContains(page1, "is-feed-grid")
        self.assertContains(page1, "is-feed-sentinel")
        self.assertIn(f"categorie={self.category.slug}", page1.context["catalogue_next"])
        self.assertIn("page=2", page1.context["catalogue_next"])
        page2 = self.client.get(page1.context["catalogue_next"])
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context["applications"]), 5)
        self.assertEqual(page2.context["catalogue_next"], "")
    def test_layout_choice_preserves_filters_and_persists_in_session(self):
        response = self.client.get("/", {"affichage": "grid", "q": "outil", "categorie": "productivite", "vue": "favoris", "tri": "rating"})
        self.assertEqual(response.context["layout"], "grid")
        self.assertIn("q=outil", response.context["layout_urls"]["list"])
        self.assertIn("vue=favoris", response.context["layout_urls"]["list"])
        self.assertIn("tri=rating", response.context["layout_urls"]["list"])
        self.assertEqual(self.client.get("/").context["layout"], "grid")
        self.assertEqual(self.client.get("/", {"affichage": "list"}).context["layout"], "list")
        self.assertEqual(self.client.get("/", {"affichage": "bad"}).context["layout"], "list")
    def test_default_layout_is_grid_and_buttons_are_accessible(self):
        response = self.client.get("/")
        self.assertEqual(response.context["layout"], "grid")
        self.assertContains(response, 'aria-label="Affichage des applications"')
        self.assertContains(response, 'class="app-grid layout-grid is-pending"')
        self.assertContains(response, 'name="affichage" value="grid"')
    def test_hero_background_can_be_enabled_disabled_and_removed(self):
        appearance = HubAppearance.objects.create(hero_background="editorial/hero.webp")
        self.assertContains(self.client.get("/"), 'class="hero-background-image"')
        appearance.hero_background_enabled = False
        appearance.save()
        self.assertNotContains(self.client.get("/"), 'class="hero-background-image"')
        appearance.hero_background_enabled = True
        appearance.hero_background = ""
        appearance.save()
        self.assertContains(self.client.get("/"), "hub/images/libreville-damas.jpg")
    def test_home_shows_admin_advertising_sections(self):
        now = timezone.now()
        base = {"image": "editorial/ad.webp", "is_active": True}
        Advertisement.objects.create(title="Annonce visible", sponsor="Équipe de test", section_title="Recommandé pour vous", target_url="https://example.com", **base)
        Advertisement.objects.create(title="Annonce expirée", ends_at=now-timedelta(seconds=1), **base)
        Advertisement.objects.create(title="Sous catalogue", placement="catalogue", section_title="Nouveautés", **base)
        response = self.client.get("/")
        self.assertEqual(len(response.context["discovery_ads"]), 1)
        self.assertEqual(len(response.context["catalogue_ads"]), 1)
        self.assertContains(response, "Annonce visible")
        self.assertContains(response, "Sous catalogue")
        self.assertContains(response, "Recommandé pour vous")
        self.assertContains(response, "Nouveautés")
        self.assertContains(response, 'class="promo-card')
        self.assertContains(response, 'class="promo-hit"')
        self.assertContains(response, 'href="https://example.com"')
        self.assertContains(response, 'class="submit-invite"')
        self.assertContains(response, "Soumettre une app")
        self.assertNotContains(response, "Annonce expirée")
        self.assertNotContains(response, 'id="hero-showcase"')
        self.assertContains(response, 'data-home-back')
        self.assertContains(response, 'data-stay-phone-sub')
        self.assertContains(response, 'data-stay-clear')
        self.assertContains(response, 'data-stay-seg="category"')
        self.assertContains(response, 'data-stay-seg="sort"')
        self.assertContains(response, 'class="mobile-nav"')
        self.assertContains(response, ">Connexion<")
    def test_authenticated_home_offers_hold_logout_on_account_button(self):
        self.client.force_login(self.user)
        response = self.client.get("/")
        self.assertContains(response, 'data-account-hold-logout')
        self.assertContains(response, 'id="hub-logout-confirm"')
        self.assertContains(response, "Revenez à tout moment")
        self.assertContains(response, ">Annuler<")
        self.assertContains(response, reverse("logout"))
        self.assertNotContains(response, 'class="header-logout"')
        self.assertNotContains(response, 'aria-label="Se déconnecter"')
    def test_ads_stay_out_of_search_engine_mode(self):
        Advertisement.objects.create(title="Sous catalogue", image="editorial/ad.webp", is_active=True, placement="catalogue")
        response = self.client.get("/", {"q": "test"})
        self.assertEqual(response.context["catalogue_sections"], [])
        self.assertEqual(response.context["promo_sections"], [])
        self.assertNotContains(response, "Sous catalogue")
    def test_bad_ad_dates_and_unsafe_target_rejected(self):
        ad = Advertisement(title="Test", image="editorial/ad.webp", target_url="javascript:alert(1)", starts_at=timezone.now(), ends_at=timezone.now()-timedelta(days=1))
        with self.assertRaises(ValidationError): ad.full_clean()
    def test_admin_can_upload_hero_and_ad_using_image_validation(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:hub_hubappearance_add"), {"hero_background": self.image_upload(), "hero_background_enabled": "on", "submission_fee": 2500, "hero_badge": "Gabon", "hero_title": "Nos apps", "hero_subtitle": "À découvrir", "hero_description": "Les créations locales", "showcase_enabled": "on", "discovery_enabled": "on", "slides-TOTAL_FORMS": "0", "slides-INITIAL_FORMS": "0", "slides-MIN_NUM_FORMS": "0", "slides-MAX_NUM_FORMS": "1000", "_save": "Enregistrer"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(HubAppearance.objects.get().hero_background.name.endswith(".webp"))
        self.assertFalse(AppearanceAdmin(HubAppearance, AdminSite()).has_delete_permission(RequestFactory().get('/')))
        response = self.client.post(reverse("admin:hub_advertisement_add"), {"title": "Campagne test", "image": self.image_upload(), "placement": "discovery", "order": 0, "is_active": "on", "_save": "Enregistrer"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Advertisement.objects.get().image.name.endswith(".webp"))
        home = self.client.get("/")
        self.assertEqual(len(home.context["discovery_ads"]), 1)
        self.assertContains(home, "Campagne test")
        self.assertContains(home, 'class="promo-card')
    def test_regular_user_cannot_change_ad_or_hero_settings(self):
        self.client.force_login(self.user)
        for name in ["hub_hubappearance_add", "hub_advertisement_add"]:
            self.assertEqual(self.client.post(reverse(f"admin:{name}"), {}).status_code, 302)
        self.assertFalse(HubAppearance.objects.exists())
        self.assertFalse(Advertisement.objects.exists())

class CommunityTests(HubTestCase):
    def publish(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
    def test_images_are_required_and_non_images_rejected(self):
        data = {"name": "App", "category": self.category.pk, "creator_name": "Créateur", "description": "Une app", "website_url": "https://example.com", "color": "blue", "confirmation": "on"}
        form = ApplicationForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn("logo", form.errors)
        self.assertIn("banner", form.errors)
        form = ApplicationForm(data=data, files={"logo": SimpleUploadedFile("fake.png", b"<script>alert(1)</script>"), "banner": self.image_upload()})
        self.assertFalse(form.is_valid())
        self.assertIn("logo", form.errors)
    def test_uploaded_images_saved_as_webp_and_existing_images_kept(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("hub:submit"), {"name": "Nouvelle app", "category": self.category.pk, "creator_name": "Équipe", "description": "Présentation", "about": "Texte complet", "website_url": "https://example.com", "color": "blue", "confirmation": "on", "logo": self.image_upload(), "banner": self.image_upload(), "showcase": [self.image_upload("une.png"), self.image_upload("deux.png")]})
        self.assertEqual(response.status_code, 302)
        app = Application.objects.get(name="Nouvelle app")
        self.assertTrue(app.logo.name.endswith(".webp"))
        self.assertTrue(app.banner.name.endswith(".webp"))
        self.assertEqual(app.photos.count(), 2)
        self.assertEqual(app.color, "white")
        with app.logo.open("rb") as stream:
            self.assertEqual(Image.open(stream).format, "WEBP")
        form = ApplicationForm(instance=app)
        self.assertFalse(form.fields["logo"].required)
        app.is_admin_added = True
        app.approve(self.admin)
        self.assertContains(self.client.get(app.get_absolute_url()), app.banner.url)
        self.assertContains(self.client.get("/"), app.logo.url)
    def test_image_size_limit(self):
        from .images import PublicImageField
        with self.assertRaises(ValidationError):
            PublicImageField().clean(SimpleUploadedFile("large.png", b"0" * (5 * 1024 * 1024 + 1)))
    def test_review_login_post_and_csrf_required(self):
        self.publish()
        url = reverse("hub:review", args=[self.app.slug])
        self.assertEqual(self.client.post(url, {"rating": 5}).status_code, 302)
        self.assertFalse(Review.objects.exists())
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 405)
        secured = Client(enforce_csrf_checks=True)
        secured.force_login(self.other)
        self.assertEqual(secured.post(url, {"rating": 5}).status_code, 403)
    def test_review_updates_one_per_person_and_escapes_comments(self):
        self.publish()
        self.client.force_login(self.other)
        url = reverse("hub:review", args=[self.app.slug])
        self.client.post(url, {"rating": 4, "comment": "Très utile"})
        self.client.post(url, {"rating": 5, "comment": "<script>alert('x')</script>"})
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(Review.objects.get().rating, 5)
        page = self.client.get(self.app.get_absolute_url())
        self.assertNotContains(page, "<script>alert('x')</script>")
        self.assertContains(page, "&lt;script&gt;")
    def test_invalid_ratings_and_long_comments_rejected(self):
        self.publish()
        self.client.force_login(self.other)
        url = reverse("hub:review", args=[self.app.slug])
        for rating in [0, 6, "4.5", "bad"]:
            self.client.post(url, {"rating": rating})
        self.client.post(url, {"rating": 5, "comment": "x" * 2001})
        self.assertEqual(Review.objects.count(), 0)
    def test_hidden_review_excluded_and_cannot_be_republished(self):
        self.publish()
        Review.objects.create(application=self.app, user=self.other, rating=1, comment="Masqué", is_visible=False)
        Review.objects.create(application=self.app, user=self.user, rating=5, comment="Visible")
        page = self.client.get(self.app.get_absolute_url())
        self.assertEqual(page.context["review_stats"]["average"], 5)
        self.assertEqual(page.context["review_stats"]["count"], 1)
        self.assertNotContains(page, "Masqué")
        self.client.force_login(self.other)
        self.client.post(reverse("hub:review", args=[self.app.slug]), {"rating": 5, "is_visible": True})
        self.assertFalse(Review.objects.get(user=self.other).is_visible)
    def test_delete_review_only_affects_own_review(self):
        self.publish()
        Review.objects.create(application=self.app, user=self.user, rating=4)
        Review.objects.create(application=self.app, user=self.other, rating=2)
        self.client.force_login(self.other)
        self.client.post(reverse("hub:delete-review", args=[self.app.slug]), {"user": self.user.pk})
        self.assertEqual(Review.objects.get().user, self.user)
    def test_draft_apps_cannot_receive_reviews(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("hub:review", args=[self.app.slug]), {"rating": 5}).status_code, 404)
    def test_rating_sort_excludes_hidden_ratings(self):
        self.publish()
        Review.objects.create(application=self.app, user=self.other, rating=4)
        Review.objects.create(application=self.app, user=self.user, rating=1, is_visible=False)
        page = self.client.get("/", {"tri": "rating"})
        result = list(page.context["applications"])[0]
        self.assertEqual(result.average_rating, 4)
        self.assertEqual(result.review_count, 1)

class CatalogueTests(HubTestCase):
    def test_only_published_apps_visible(self):
        response = self.client.get(reverse("hub:home"))
        self.assertNotContains(response, self.app.name)
        self.assertEqual(self.client.get(self.app.get_absolute_url()).status_code, 404)
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        self.assertContains(self.client.get(reverse("hub:home")), self.app.name)
    def test_seed_is_idempotent_and_preserves_edits(self):
        call_command("seed_hub", verbosity=0)
        call_command("seed_hub", verbosity=0)
        self.assertEqual(Application.objects.filter(is_admin_added=True).count(), 19)
        app = Application.objects.get(slug="zanalyze")
        app.description = "Texte personnalisé"
        app.save()
        call_command("seed_hub", verbosity=0)
        app.refresh_from_db()
        self.assertEqual(app.description, "Texte personnalisé")
    def test_catalogue_loads_the_next_page_when_the_directory_grows(self):
        from hub.views import CATALOGUE_PAGE_SIZE
        for index in range(CATALOGUE_PAGE_SIZE + 1):
            app = Application.objects.create(name=f"Lot {index:02d}", slug=f"lot-{index:02d}", category=self.category, description="Une application du lot.", website_url="https://example.com", is_admin_added=True)
            app.approve(self.admin)
        first = self.client.get("/")
        self.assertEqual(len(first.context["applications"]), CATALOGUE_PAGE_SIZE)
        self.assertContains(first, 'class="catalogue-sentinel"')
        second = self.client.get(reverse("hub:catalogue"), {"page": 2})
        self.assertEqual(len(second.context["applications"]), 1)
        self.assertNotContains(second, "<html")
        self.assertEqual(len(self.client.get(reverse("hub:catalogue"), {"page": "9999"}).context["applications"]), 0)
    def test_catalogue_stays_paged_when_the_directory_grows(self):
        from hub.views import CATALOGUE_PAGE_SIZE
        for index in range(CATALOGUE_PAGE_SIZE + 4):
            app = Application.objects.create(name=f"Rail {index:02d}", slug=f"rail-{index:02d}", category=self.category, description="Une application du rail.", website_url="https://example.com", is_admin_added=True)
            app.approve(self.admin)
        home = self.client.get("/")
        self.assertEqual(home.context["discovery_rails"], [])
        self.assertEqual(len(home.context["applications"]), CATALOGUE_PAGE_SIZE)
        self.assertContains(home, 'class="catalogue-sentinel"')
        self.assertIn("about", home.context["applications"][0].get_deferred_fields())
    def test_search_and_category_filters(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        self.assertContains(self.client.get("/", {"q": "externe"}), self.app.name)
        self.assertNotContains(self.client.get("/", {"q": "introuvable"}), self.app.name)
        self.assertNotContains(self.client.get("/", {"categorie": "absente"}), self.app.name)
        self.assertEqual(self.client.get("/", {"q": "externe"}).context["total"], 1)
        self.assertEqual(self.client.get("/", {"q": "introuvable"}).context["total"], 0)
        self.assertEqual(self.client.get("/", {"categorie": "absente"}).context["total"], 0)
        self.assertEqual(self.client.get("/", {"vue": "favoris"}).context["total"], 0)
    def test_favorites_require_login_and_post(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        url = reverse("hub:favorite", args=[self.app.public_id])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertTrue(Favorite.objects.filter(user=self.user, application=self.app).exists())
        self.assertContains(self.client.get("/", {"vue": "favoris"}), self.app.name)
        self.client.post(url)
        self.assertFalse(Favorite.objects.filter(user=self.user).exists())
    def test_favorite_next_is_not_an_open_redirect(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        self.client.force_login(self.user)
        response = self.client.post(reverse("hub:favorite", args=[self.app.public_id]), {"next": "https://evil.example/"})
        self.assertEqual(response.url, "/")
    def test_favorite_toggle_answers_without_a_reload(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        self.client.force_login(self.user)
        url = reverse("hub:favorite", args=[self.app.public_id])
        liked = self.client.post(url, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(liked.status_code, 200)
        self.assertEqual(liked.json()["liked"], True)
        removed = self.client.post(url, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(removed.json()["liked"], False)
        self.assertFalse(Favorite.objects.filter(user=self.user, application=self.app).exists())
    def test_dashboard_shows_audience_and_locked_phone(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        self.client.force_login(self.other)
        self.client.get(self.app.get_absolute_url())
        self.client.get(self.app.get_absolute_url())
        opened = self.client.get(reverse("hub:open-app", args=[self.app.slug]))
        self.assertEqual(opened.status_code, 302)
        self.assertEqual(opened.url, "https://example.com")
        self.app.refresh_from_db()
        self.assertEqual(self.app.view_count, 2)
        self.assertEqual(self.app.open_count, 1)
        self.client.force_login(self.user)
        self.client.get(self.app.get_absolute_url())
        self.client.get(reverse("hub:open-app", args=[self.app.slug]))
        self.app.refresh_from_db()
        self.assertEqual(self.app.view_count, 3)
        self.assertEqual(self.app.open_count, 2)
        home = self.client.get("/")
        self.assertContains(home, f'data-open="{reverse("hub:open-app", args=[self.app.slug])}"')
        dash = self.client.get(reverse("hub:dashboard"), {"vue": "audience"})
        self.assertContains(dash, "data-metric-chart")
        self.assertContains(dash, "Consultations")
        self.assertContains(dash, "Ouvertures")
        self.assertNotContains(dash, ">Clics<")
        self.assertContains(dash, "Favoris")
        self.assertContains(dash, "Avis")
        self.assertContains(dash, "non modifiable")
        self.assertContains(dash, 'data-studio-tab="compte"')
        self.assertContains(dash, ">Profile</span>")
        self.assertNotContains(dash, ">Compte</span>")
        self.assertContains(self.client.get(reverse("hub:dashboard"), {"vue": "compte"}), "studio-setting-cta")
        self.assertNotContains(dash, "Espace créateur</p>")
        self.assertContains(dash, "Bonjour alice")
        self.assertContains(self.client.get(reverse("hub:dashboard")), "studio-stats")
        detail = self.client.get(reverse("hub:dashboard"), {"vue": "audience", "app": self.app.public_id})
        self.assertContains(detail, "data-metric-chart")
        self.assertContains(detail, "Publiée le")
        self.assertContains(detail, "Créée le")
        self.assertContains(detail, self.app.name)
        self.assertEqual(AppDailyStat.objects.filter(application=self.app).aggregate(total=Sum("views"))["total"], 3)
        self.assertEqual(AppDailyStat.objects.filter(application=self.app).aggregate(total=Sum("opens"))["total"], 2)
        self.client.force_login(self.other)
        hidden = self.client.get(reverse("hub:dashboard"), {"vue": "audience", "app": self.app.public_id})
        self.assertNotContains(hidden, "Publiée le")
        self.assertNotContains(hidden, self.app.name)
        self.client.force_login(self.admin)
        staff = self.client.get(reverse("console:application", args=[self.app.pk]))
        self.assertContains(staff, "data-metric-chart")
        self.assertContains(staff, "tone-ok")
        editor = self.client.get(reverse("console:user_action", args=[self.user.pk]))
        self.assertContains(editor, "Toutes ses applications")
        self.assertContains(editor, self.app.name)
        self.client.force_login(self.user)
    def test_console_color_choice_defaults_to_white(self):
        self.assertEqual(self.app.color, "white")
        self.client.force_login(self.admin)
        url = reverse("console:application", args=[self.app.pk])
        page = self.client.get(url)
        self.assertContains(page, "Couleurs")
        self.assertContains(page, 'name="use_color"')
        self.assertContains(page, 'value="no"')
        self.assertNotContains(page, ">Icône<")
        self.assertContains(page, 'id="result"')
        self.assertContains(page, 'class="skeleton"')
        created = self.client.get(reverse("console:application_add"))
        self.assertContains(created, "Couleurs")
        self.assertNotContains(created, ">Icône<")
        payload = {
            "action": "update",
            "name": self.app.name,
            "category": self.category.pk,
            "description": self.app.description,
            "about": "",
            "creator_name": "",
            "creator_city": "",
            "website_url": self.app.website_url,
            "color": "sand",
            "use_color": "no",
        }
        saved = self.client.post(url, payload)
        self.assertEqual(saved.status_code, 302)
        self.app.refresh_from_db()
        self.assertEqual(self.app.color, "white")
        payload["use_color"] = "yes"
        colored = self.client.post(url, payload)
        self.assertEqual(colored.status_code, 302)
        self.app.refresh_from_db()
        self.assertEqual(self.app.color, "sand")
        follow = self.client.get(url)
        self.assertContains(follow, "Fiche enregistrée.")
        self.assertContains(follow, 'value="yes" required id="id_use_color_0" checked')
    def test_login_history_is_visible_to_staff(self):
        self.client.force_login(self.user)
        self.assertTrue(LoginEvent.objects.filter(user=self.user).exists())
        self.client.force_login(self.admin)
        page = self.client.get(reverse("console:logins"))
        self.assertContains(page, self.user.username)
        self.assertContains(page, "Connexions")
        account = self.client.get(reverse("console:user_action", args=[self.user.pk]))
        self.assertContains(account, "Dernière connexion")
    def test_dashboard_accepts_a_profile_photo(self):
        from .models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={"phone_number": "+24177009988"})
        self.client.force_login(self.user)
        response = self.client.post(reverse("hub:dashboard"), {"photo": self.image_upload("profil.png")})
        self.assertEqual(response.status_code, 302)
        self.user.profile.refresh_from_db()
        self.assertTrue(self.user.profile.photo)
        dash = self.client.get(reverse("hub:dashboard"), {"vue": "compte"})
        self.assertContains(dash, self.user.profile.photo.url)
        self.assertContains(dash, "data-profile-photo")
    def test_foreign_submission_and_payment_are_private(self):
        payment = self.payment()
        self.client.force_login(self.other)
        for name, value in [("submission", self.app.public_id), ("edit", self.app.public_id), ("payment-return", payment.public_id)]:
            self.assertEqual(self.client.get(reverse(f"hub:{name}", args=[value])).status_code, 404)
        self.assertEqual(self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"accept": "yes"}).status_code, 404)
    def test_submission_ignores_forged_admin_fields(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("hub:submit"), {"name": "App d'un tiers", "category": self.category.pk,
            "creator_name": "Équipe de test", "logo": self.image_upload("logo.png"), "banner": self.image_upload("banner.png"),
            "description": "Un service public utile", "website_url": "https://example.org", "color": "blue", "confirmation": "on",
            "status": "published", "is_admin_added": "true", "fee_amount": 0, "submitted_by": self.other.pk})
        self.assertEqual(response.status_code, 302)
        app = Application.objects.get(name="App d'un tiers")
        self.assertEqual(app.status, Application.Status.DRAFT)
        self.assertEqual(app.fee_amount, 5000)
        self.assertEqual(app.submitted_by, self.user)
        self.assertFalse(app.is_admin_added)
    def test_unsafe_urls_are_rejected(self):
        for url in ["javascript:alert(1)", "https://user:password@example.com"]:
            form = ApplicationForm(data={"name": "Mauvais lien", "category": self.category.pk, "description": "Description",
                "website_url": url, "color": "blue", "confirmation": "on"})
            self.assertFalse(form.is_valid())
    def test_unpaid_user_application_cannot_be_published(self):
        with self.assertRaises(ValidationError): self.app.approve(self.admin)
        self.app.status = Application.Status.PUBLISHED
        with self.assertRaises(ValidationError): self.app.full_clean()
    def test_admin_can_add_without_payment(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        self.assertEqual(self.app.status, Application.Status.PUBLISHED)
        self.assertFalse(Payment.objects.exists())
    def test_administration_is_not_available_to_regular_user(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
    def test_regular_submission_post_requires_csrf(self):
        secured = Client(enforce_csrf_checks=True)
        secured.force_login(self.user)
        self.assertEqual(secured.post(reverse("hub:submit"), {}).status_code, 403)
    def test_signup_and_auth_pages_work(self):
        for url in ["/inscription/", "/compte/login/", "/compte/password_reset/"]:
            self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post("/inscription/", {"username": "nouveau", "phone_number": "074 12 34 56",
            "password1": "LongMotDePasseInattendu789!", "password2": "LongMotDePasseInattendu789!", "accept_terms": "on"})
        self.assertEqual(response.status_code, 302)
        welcome = self.client.get(reverse("hub:dashboard"))
        self.assertContains(welcome, 'id="hub-welcome-confirm"')
        self.assertContains(welcome, "Votre compte est créé")
        self.assertContains(welcome, "Bienvenue dans le hub")
        self.assertNotContains(welcome, 'class="flash-message')
        self.assertNotContains(self.client.get(reverse("hub:dashboard")), 'id="hub-welcome-confirm"')
        created = User.objects.get(username="nouveau")
        self.assertEqual(created.profile.phone_number, "+24174123456")
        # Une variante du même numéro ne peut pas créer un second compte
        self.client.logout()
        dup = self.client.post("/inscription/", {"username": "autre_compte", "phone_number": "+241 74 12 34 56",
            "password1": "LongMotDePasseInattendu789!", "password2": "LongMotDePasseInattendu789!", "accept_terms": "on"})
        self.assertEqual(dup.status_code, 200)
        self.assertFalse(User.objects.filter(username="autre_compte").exists())
        # Connexion possible par numéro de téléphone (format local ou +241)
        login_phone = self.client.post("/compte/login/", {
            "username": "074123456", "password": "LongMotDePasseInattendu789!", "next": "/?recherche=1",
        })
        self.assertEqual(login_phone.status_code, 302)
        self.assertEqual(login_phone["Location"], reverse("hub:dashboard"))
        already = self.client.get("/compte/login/")
        self.assertEqual(already.status_code, 302)
        self.assertEqual(already["Location"], reverse("hub:dashboard"))
        dash = self.client.get(reverse("hub:dashboard"))
        self.assertContains(dash, "(+241) 074 12 34 56")
        self.client.logout()
        for raw in ("+241 074 12 34 56", "74123456", "+33612345678"):
            rejected = self.client.post("/inscription/", {"username": "format_refuse", "phone_number": raw,
                "password1": "LongMotDePasseInattendu789!", "password2": "LongMotDePasseInattendu789!", "accept_terms": "on"})
            self.assertEqual(rejected.status_code, 200, raw)
        self.assertFalse(User.objects.filter(username="format_refuse").exists())
        self.assertNotContains(dash, 'class="header-logout"')
        self.assertNotContains(dash, "Mes favoris</a><form")
        self.assertContains(dash, 'data-account-hold-logout')
        self.assertContains(dash, 'id="hub-logout-confirm"')
        self.assertContains(dash, 'data-logout-open')
        self.assertContains(dash, 'data-studio-tab="compte"')
        self.assertContains(dash, "non modifiable")
        self.assertContains(dash, "Statistiques")
        self.assertContains(dash, "Revenez à tout moment")
        self.assertContains(dash, ">Annuler<")
        self.client.logout()
        signup_page = self.client.get("/inscription/")
        self.assertContains(signup_page, "Numéro WhatsApp")
        self.assertContains(signup_page, "(+241) 0XX XX XX XX")
        self.assertNotContains(signup_page, 'name="email"')
    def test_login_modal_fragment_and_home_dialog(self):
        home = self.client.get("/")
        self.assertContains(home, 'id="hub-campaign-modal"')
        self.assertContains(home, "Rends-la visible aux Gabonais.")
        self.assertContains(home, "Tu as créé une Application ?")
        self.assertContains(home, "1000 FCFA seulement.")
        self.assertContains(home, "visibilité sur nos réseaux")
        self.assertContains(home, " / 50")
        self.assertContains(home, "31 Jan 2027")
        self.assertContains(home, "Réserver ma place")
        dismiss = self.client.post(reverse("hub:campaign-dismiss"), {"id": Advertisement.objects.get(placement="modal").pk, "skin": "6"})
        self.assertEqual(dismiss.status_code, 200)
        self.assertIn("hub_campaign", dismiss.cookies)
        again = self.client.get("/")
        self.assertNotContains(again, 'id="hub-campaign-modal"')
        self.assertContains(home, 'id="hub-auth"')
        self.assertContains(home, "is-guest")
        modal = self.client.get("/compte/login/", {"modal": "1"})
        self.assertContains(modal, "Connexion")
        self.assertContains(modal, "Inscription")
        self.assertContains(modal, "auth-card")
        self.assertContains(modal, 'data-auth-tab="signup"')
        self.assertNotContains(modal, 'class="skip-link"')
        signup_modal = self.client.get("/compte/login/", {"modal": "1", "tab": "signup"})
        self.assertContains(signup_modal, 'data-auth-mode="signup"')
    def test_home_rails_offer_voir_tout_to_full_pool(self):
        page = self.client.get("/")
        self.assertContains(page, 'aria-label="Voir tout le catalogue"')
        self.assertContains(page, "stay-more")
        self.assertContains(page, "?tri=for_you#applications")
        pool = self.client.get("/", {"tri": "for_you"})
        self.assertTrue(pool.context["is_filtered"])
        self.assertContains(pool, "is-feed-grid")
        self.assertContains(pool, "Toutes les applications")
    def test_console_ads_exposes_campaign_popup_settings(self):
        campaign = Advertisement.objects.get(placement="modal")
        self.client.force_login(self.admin)
        page = self.client.get(reverse("console:ads"))
        self.assertContains(page, "Affiche exceptionnelle")
        self.assertContains(page, "Paramétrer le popup")
        self.assertContains(page, campaign.title)
        self.assertContains(page, "Message principal du popup")
        edit = self.client.get(reverse("console:ads"), {"edit": campaign.pk})
        self.assertContains(edit, 'data-ad-form')
        self.assertContains(edit, campaign.modal_lead)
        fresh = self.client.get(reverse("console:ads"), {"sheet": "1", "placement": "modal"})
        self.assertContains(fresh, 'value="modal" selected')
    def test_admin_add_form_publishes_free_app(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:hub_application_add"), {"name": "App administrateur", "slug": "app-admin",
            "logo": self.image_upload("logo.png"), "banner": self.image_upload("banner.png"),
            "category": self.category.pk, "description": "Application ajoutée gratuitement", "website_url": "https://example.net",
            "color": "sand", "icon": "custom", "status": "published", "moderation_note": "",
            "photos-TOTAL_FORMS": "0", "photos-INITIAL_FORMS": "0", "photos-MIN_NUM_FORMS": "0", "photos-MAX_NUM_FORMS": "1000",
            "_save": "Enregistrer"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Application.objects.get(slug="app-admin").is_admin_added)

@override_settings(**CONFIG)
class PaymentTests(HubTestCase):
    def test_checkout_amount_is_server_side_and_repeated_click_reuses_pending(self):
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/payment/provider-test-id", "transaction_id": "provider-test-id"})) as init:
            first = start_checkout(self.app, self.user)
            second = start_checkout(self.app, self.user)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(init.call_count, 1)
        self.assertEqual(init.call_args.kwargs["amount"], 2000)
        self.assertEqual(Payment.objects.count(), 1)
    @override_settings(SINGPAY_API_KEY="")
    def test_missing_credentials_never_grant_free_publication(self):
        with self.assertRaises(PaymentUnavailable): start_checkout(self.app, self.user)
        self.assertFalse(Payment.objects.exists())
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, Application.Status.DRAFT)
    def test_uncertain_initialization_does_not_create_another_charge(self):
        with patch("hub.payments.services.singpay_service.init_payment", side_effect=TimeoutError) as init:
            payment = start_checkout(self.app, self.user)
            retry = start_checkout(self.app, self.user)
        self.assertEqual(payment.pk, retry.pk)
        self.assertEqual(init.call_count, 1)
        self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_provider_checkout_url_is_validated(self):
        for url in ["https://evil.example/pay", "http://gateway.singpay.ga/pay", "https://gateway.singpay.ga.evil.example/", "https://user:password@gateway.singpay.ga/"]:
            self.assertFalse(checkout_url_is_safe(url))
        self.assertTrue(checkout_url_is_safe("https://gateway.singpay.ga/payment/abc"))
    def test_exact_fcfa_parsing(self):
        for value in [None, True, "2000.9", "NaN", "Infinity", "invalid"]: self.assertIsNone(exact_amount(value))
        self.assertEqual(exact_amount("2000.00"), 2000)
    def test_paid_requires_server_verification_and_moderation(self):
        payment = self.payment()
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote())):
            verify_payment(payment)
        payment.refresh_from_db(); self.app.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        self.assertIsNotNone(payment.verified_at)
        self.assertEqual(self.app.status, Application.Status.DRAFT)
        self.assertNotContains(self.client.get("/"), self.app.name)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("hub:confirm", args=[self.app.public_id]), {"confirm": "yes"}).status_code, 404)
        self.client.force_login(self.user)
        self.client.post(reverse("hub:confirm", args=[self.app.public_id]), {})
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, Application.Status.DRAFT)
        published = self.client.post(reverse("hub:confirm", args=[self.app.public_id]), {"confirm": "yes"})
        self.assertEqual(published.status_code, 302)
        self.assertIn("published=1", published["Location"])
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, Application.Status.PUBLISHED)
        self.assertContains(self.client.get(published["Location"]), "Félicitations")
        self.assertContains(self.client.get("/"), self.app.name)
        notice = AdminNotice.objects.get(application=self.app, kind=AdminNotice.Kind.PUBLISHED)
        self.assertIsNone(notice.seen_at)
        self.assertTrue(notice.is_unread)
    def test_repeated_verified_callback_is_idempotent(self):
        payment = self.payment()
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote())) as verify:
            verify_payment(payment)
            before = Payment.objects.get(pk=payment.pk).verified_at
            verify_payment(payment)
        self.assertEqual(verify.call_count, 1)
        self.assertEqual(Payment.objects.get(pk=payment.pk).verified_at, before)
    def test_missing_or_wrong_amount_never_confirms(self):
        payment = self.payment()
        for amount in [None, "", 1999, 2001, "2000.01", True]:
            with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote(amount=amount))): verify_payment(payment)
            payment.refresh_from_db()
            self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_missing_or_wrong_reference_never_confirms(self):
        payment = self.payment()
        for ref in [None, "", "REF-OTHER-ORDER"]:
            with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote(order_id=ref))): verify_payment(payment)
            payment.refresh_from_db()
            self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_wrong_currency_or_wallet_never_confirms(self):
        payment = self.payment()
        for raw in [{"currency": "USD"}, {"portefeuille": "other-wallet"}]:
            with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote(raw=raw))): verify_payment(payment)
            payment.refresh_from_db()
            self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_provider_id_is_not_reusable(self):
        self.payment(status=Payment.Status.SUCCESS, verified_at=timezone.now(), provider_transaction_id="reused", reference="ALREADY-PAID")
        payment = self.payment(reference="SECOND")
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote(order_id="REF-SECOND", transaction_id="reused"))): verify_payment(payment)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_a_late_payment_does_not_restore_archived_app(self):
        payment = self.payment()
        self.app.status = Application.Status.ARCHIVED; self.app.save()
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote())): verify_payment(payment)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, Application.Status.ARCHIVED)
    def test_failed_result_cannot_downgrade_success(self):
        payment = self.payment(status=Payment.Status.SUCCESS, verified_at=timezone.now())
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote(status="failed"))) as remote:
            verify_payment(payment)
        self.assertFalse(remote.called)
        payment.refresh_from_db(); self.assertEqual(payment.status, Payment.Status.SUCCESS)
    def test_browser_return_is_not_proof(self):
        payment = self.payment()
        self.client.force_login(self.user)
        self.client.get(reverse("hub:payment-return", args=[payment.public_id]), {"status": "success", "amount": "2000", "transaction_id": "someone-elses-payment"})
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertIsNone(payment.provider_transaction_id)
    def test_dev_bypass_flag_does_not_skip_singpay(self):
        self.client.force_login(self.user)
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/pay/test", "transaction_id": "provider-bypass"})) as init:
            response = self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"accept": "yes", "dev_bypass": "yes"})
        self.assertTrue(init.called)
        self.assertEqual(response.status_code, 302)
        payment = Payment.objects.get()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertFalse((payment.provider_transaction_id or "").startswith("DEV-"))
    def test_manual_mode_does_not_grant_a_free_payment(self):
        HubAppearance.objects.create(listing_mode="free", whatsapp_number="077000000")
        self.client.force_login(self.user)
        with patch("hub.payments.services.singpay_service.init_payment") as init:
            response = self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"accept": "yes"})
        self.assertFalse(init.called)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Payment.objects.exists())
        page = self.client.get(reverse("hub:submission", args=[self.app.public_id]))
        self.assertContains(page, "Découverte")
        self.assertContains(page, "Croissance")
        self.assertContains(page, "Ndoss")
        self.assertContains(page, "Vous relirez la fiche avant de continuer.")
        from .models import ListingPlan
        plan = ListingPlan.objects.get(code="croissance")
        chosen = self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"plan": plan.pk})
        self.assertFalse(Payment.objects.exists())
        self.assertIn("wa.me/24177000000", chosen["Location"])
        from urllib.parse import quote, unquote
        from hub.refs import decode_app_ref
        location = unquote(chosen["Location"])
        self.assertNotIn("/admin/", location)
        self.assertNotIn(f"/applications/{self.app.pk}/", location)
        self.assertIn("/r/", location)
        token = location.split("/r/")[1].split("/")[0].split("&")[0]
        self.assertEqual(decode_app_ref(token), self.app.pk)
        self.assertIn(quote("FCFA/an"), chosen["Location"])
        self.client.logout()
        guest = self.client.get(reverse("hub:app-ref", args=[token]))
        self.assertEqual(guest.status_code, 302)
        self.assertIn("/compte/login/", guest["Location"])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("hub:app-ref", args=[token])).status_code, 404)
        self.client.force_login(self.admin)
        staff = self.client.get(reverse("hub:app-ref", args=[token]))
        self.assertEqual(staff.status_code, 302)
        self.assertEqual(staff["Location"], reverse("console:application", args=[self.app.pk]))
        self.app.refresh_from_db()
        self.assertEqual(self.app.plan_code, "croissance")
        self.assertContains(page, "1 mois, 3 mois ou annuel")
        self.assertContains(page, "Fiche enrichie et possibilité de booster la visibilité de votre app")
        self.assertContains(page, "Arrêt automatique à l'échéance.")
        self.assertContains(page, "vous arrêtez quand vous voulez")
    def test_forged_checkout_amount_ignored(self):
        self.client.force_login(self.user)
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/pay/test"})) as init:
            self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"amount": "1", "accept": "yes"})
        self.assertEqual(init.call_args.kwargs["amount"], 2000)
    def test_checkout_charges_the_selected_plan(self):
        from .models import ListingPlan
        HubAppearance.objects.create(pioneer_enabled=False)
        plan = ListingPlan.objects.get(code="decouverte")
        self.client.force_login(self.user)
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/pay/test"})) as init:
            self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"accept": "yes", "plan": plan.pk, "billing": "year"})
        self.assertEqual(init.call_args.kwargs["amount"], 10000)
        self.app.refresh_from_db()
        self.assertEqual(self.app.plan_code, "decouverte")
        self.assertEqual(self.app.fee_amount, 10000)
        self.assertEqual(Payment.objects.get().term_days, 425)
    def test_checkout_charges_a_unique_month(self):
        from .models import ListingPlan
        HubAppearance.objects.create(pioneer_enabled=False)
        plan = ListingPlan.objects.get(code="decouverte")
        self.client.force_login(self.user)
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/pay/test"})) as init:
            self.client.post(reverse("hub:checkout", args=[self.app.public_id]), {"accept": "yes", "plan": plan.pk, "billing": "month"})
        self.assertEqual(init.call_args.kwargs["amount"], 2500)
        self.app.refresh_from_db()
        self.assertEqual(self.app.fee_amount, 2500)
        self.assertEqual(Payment.objects.get().term_days, 30)
    def test_quarter_subscription_includes_a_gift_month(self):
        from .models import ListingPlan
        plan = ListingPlan.objects.get(code="decouverte")
        amount, days, per = plan.quote("quarter")
        self.assertEqual(amount, plan.monthly_price)
        self.assertEqual(days, 120)
        self.assertEqual(per, "3 mois")
        self.assertEqual(plan.quote("year")[1], 425)
    def test_admin_can_assign_an_offered_app_to_a_creator(self):
        offered = Application.objects.create(
            name="Fiche à transférer", slug="fiche-a-transferer", category=self.category,
            description="Une fiche créée par l'équipe.", website_url="https://example.com/transfert",
            is_admin_added=True, status=Application.Status.PUBLISHED, submitted_by=self.admin, fee_amount=2000,
        )
        self.client.force_login(self.admin)
        page = self.client.get(reverse("console:application", args=[offered.pk]))
        self.assertContains(page, "Transférer au créateur")
        self.assertContains(page, "publie lui-même")
        response = self.client.post(reverse("console:application", args=[offered.pk]), {"action": "assign", "owner": self.user.pk})
        self.assertEqual(response.status_code, 302)
        offered.refresh_from_db()
        self.assertEqual(offered.submitted_by, self.user)
        self.assertFalse(offered.is_admin_added)
        self.assertEqual(offered.status, Application.Status.DRAFT)
        self.assertTrue(offered.paid)
        self.client.force_login(self.user)
        follow = self.client.get(reverse("hub:submission", args=[offered.public_id]))
        self.assertEqual(follow.status_code, 200)
        self.assertNotContains(follow, "Choisissez votre option.")
        self.assertContains(follow, "Confirmer et publier")
        space = self.client.get(reverse("hub:dashboard"))
        self.assertContains(space, "Fiche à transférer")
    def test_admin_assigns_a_payment_option_and_confirms(self):
        from .models import ListingPlan
        draft = Application.objects.create(
            name="Soumission manuelle", slug="soumission-manuelle", category=self.category,
            description="À régler depuis la console.", website_url="https://example.com/manuel",
            submitted_by=self.user, fee_amount=2000, status=Application.Status.DRAFT,
        )
        plan = ListingPlan.objects.get(code="croissance")
        self.client.force_login(self.admin)
        page = self.client.get(reverse("console:application", args=[draft.pk]))
        self.assertContains(page, "Confirmer l'option")
        response = self.client.post(reverse("console:application", args=[draft.pk]), {
            "action": "assign-plan",
            "plan": plan.pk,
            "billing": "quarter",
            "receipt": "RECU-CONSOLE-1",
            "note": "Paiement reçu sur WhatsApp.",
        })
        self.assertEqual(response.status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.plan_code, "croissance")
        self.assertEqual(draft.fee_amount, plan.monthly_price)
        self.assertTrue(draft.paid)
        payment = Payment.objects.get(application=draft, status=Payment.Status.SUCCESS)
        self.assertEqual(payment.term_days, 120)
        self.assertEqual(payment.amount, plan.monthly_price)
    def test_console_offers_are_editable(self):
        from .models import ListingPlan
        self.client.force_login(self.admin)
        page = self.client.get(reverse("console:payments"))
        self.assertContains(page, "Automatique")
        self.assertContains(page, "Manuel")
        self.assertContains(page, "modal-mascot")
        plan = ListingPlan.objects.get(code="croissance")
        response = self.client.post(reverse("console:payments"), {
            "action": "plan",
            "plan": plan.pk,
            "name": "Croissance",
            "pitch": plan.pitch,
            "audience": plan.audience,
            "annual_price": 26000,
            "monthly_price": plan.monthly_price,
            "month_price": 2000,
            "app_limit": plan.app_limit,
            "perks": plan.perks,
            "badge": plan.badge,
            "highlighted": "on",
            "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.annual_price, 26000)
    def test_pending_payment_still_allows_edits(self):
        self.payment()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("hub:edit", args=[self.app.public_id])).status_code, 200)
    def test_published_edit_waits_for_team_review(self):
        self.app.status = Application.Status.REVIEW
        self.app.save(update_fields=["status"])
        with self.assertRaises(ValidationError):
            self.app.publish_by_creator()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("hub:edit", args=[self.app.public_id])).status_code, 200)
    def test_signed_webhook_still_requires_api_check(self):
        payment = self.payment()
        payload = {"reference": "REF-HUB-TEST-REFERENCE", "status": "success", "amount": 2000}
        body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        timestamp = str(int(time.time()))
        signature = hmac.new(b"test-webhook", (timestamp + body).encode(), hashlib.sha256).hexdigest()
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(False, {})):
            result = self.client.post(reverse("hub:singpay-callback"), data=body, content_type="application/json", HTTP_X_SIGNATURE=signature, HTTP_X_TIMESTAMP=timestamp)
        self.assertEqual(result.status_code, 503)
        payment.refresh_from_db(); self.assertEqual(payment.status, Payment.Status.PENDING)
    def test_unsigned_webhook_is_rejected(self):
        self.payment()
        result = self.client.post(reverse("hub:singpay-callback"), data=json.dumps({"reference": "HUB-TEST-REFERENCE", "status": "success"}), content_type="application/json")
        self.assertEqual(result.status_code, 400)
        self.assertFalse(PaymentEvent.objects.get().signature_valid)
    def test_verified_signed_webhook_moves_to_review(self):
        self.payment()
        body = json.dumps({"reference": "REF-HUB-TEST-REFERENCE"}, sort_keys=True, separators=(",", ":"))
        timestamp = str(int(time.time()))
        signature = hmac.new(b"test-webhook", (timestamp + body).encode(), hashlib.sha256).hexdigest()
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, self.remote())):
            result = self.client.post(reverse("hub:singpay-callback"), data=body, content_type="application/json", HTTP_X_SIGNATURE=signature, HTTP_X_TIMESTAMP=timestamp)
        self.assertEqual(result.status_code, 200)
        self.app.refresh_from_db(); self.assertEqual(self.app.status, Application.Status.DRAFT)
    def test_stale_signature_is_rejected(self):
        body = "{}"; timestamp = str(int(time.time()) - 1000)
        signature = hmac.new(b"test-webhook", (timestamp + body).encode(), hashlib.sha256).hexdigest()
        self.assertFalse(SingPayService().verify_webhook_signature(body, signature, timestamp))
    def test_raw_array_and_ambiguous_search(self):
        service = SingPayService()
        self.assertEqual(service._unwrap_transaction({"data": [{"reference": "x"}]}), {"reference": "x"})
        self.assertEqual(service._unwrap_transaction({"data": [{"reference": "x"}, {"reference": "y"}]}), {})


class ManagedShowcaseTests(HubTestCase):
    def test_showcase_schedule_order_and_disabled_items(self):
        now = timezone.now()
        for title, extra in [
            ("Second visuel", {"order": 2}), ("Premier visuel", {"order": 1}),
            ("Pas encore", {"starts_at": now + timedelta(days=1)}),
            ("Terminé", {"ends_at": now - timedelta(days=1)}),
            ("Désactivé", {"is_active": False})]:
            values = {"title": title, "image": "editorial/test.webp", "placement": "hero", "is_active": True}
            values.update(extra)
            Advertisement.objects.create(**values)
        response = self.client.get("/")
        self.assertEqual(response.context["showcase_ads"], [])
        self.assertNotContains(response, 'id="hero-showcase"')
        self.assertContains(response, "hub-hero-simple")
        self.assertNotContains(response, 'class="hub-hero-art"')
        self.assertNotContains(response, "Pas encore")
        self.assertNotContains(response, "Terminé")
        self.assertNotContains(response, "Désactivé")
        self.assertContains(response, "Premier visuel")
        self.assertContains(response, "Second visuel")

    def test_settings_control_copy_sections_and_escape_text(self):
        HubAppearance.objects.create(hero_title="<script>test</script>", site_name="Hub local", footer_lead="<b>Pied</b>", catalogue_title="Le catalogue local", support_email="aide@example.com", showcase_enabled=False, discovery_enabled=False)
        response = self.client.get("/")
        self.assertContains(response, "&lt;script&gt;test&lt;/script&gt;")
        self.assertContains(response, "Hub local")
        self.assertContains(response, "&lt;b&gt;Pied&lt;/b&gt;")
        self.assertContains(response, "Le catalogue local")
        self.assertContains(response, "mailto:aide@example.com")
        self.assertNotContains(response, 'id="hero-showcase"')
        self.assertEqual(response.context["discovery_rails"], [])

    def test_directory_cards_open_the_matching_catalogue(self):
        commerce = Category.objects.get(slug="commerce")
        Application.objects.create(name="Boutique test", slug="boutique-test", category=commerce, description="Une boutique.", website_url="https://example.com", is_admin_added=True, is_premium=True, status=Application.Status.PUBLISHED)
        Advertisement.objects.create(title="Offre test", image="editorial/test.webp", placement=Advertisement.Placement.HERO, is_active=True, section_title="À la une")
        home = self.client.get("/")
        html = home.content.decode()
        self.assertLess(html.find('data-stay-cat=""'), html.find('data-stay-cat="commerce"'))
        self.assertLess(html.find("Applications pour vous"), html.find("stay-carousel"))
        self.assertContains(home, 'data-stay-seg="category"')
        self.assertContains(home, 'data-stay-seg="sort"')
        self.assertContains(home, 'id="category-filter"')
        self.assertContains(home, 'id="sort-filter"')
        self.assertNotContains(home, 'class="stay-tabs"')
        self.assertNotContains(home, 'class="search-results-reset"')
        self.assertNotContains(home, "result-label")
        self.assertContains(home, "Notre Sélection")
        self.assertContains(home, "Nouveautés")
        self.assertContains(home, "Les plus populaires")
        self.assertContains(home, 'promo-layout-banners')
        self.assertContains(home, 'stay-rail-square')
        self.assertContains(home, 'data-stay-cat="commerce"')
        self.assertContains(home, 'data-stay-cat="administration"')
        self.assertContains(home, "<strong>Administration</strong>")
        self.assertNotContains(home, ">Communauté</span>")
        filtered = self.client.get("/", {"categorie": "commerce"})
        self.assertEqual(filtered.context["selected_category"], "commerce")
        self.assertContains(filtered, "Boutique test")
        self.assertNotContains(filtered, "Application externe")
        hidden = CatalogueFilter.objects.get(label="Administration")
        hidden.is_active = False
        hidden.save()
        self.assertNotContains(self.client.get("/"), ">Administration</span>")

    def test_published_app_lists_the_paid_boost(self):
        self.app.status = Application.Status.PUBLISHED
        self.app.save(update_fields=["status", "updated_at"])
        self.client.force_login(self.user)
        page = self.client.get(reverse("hub:boost", args=[self.app.public_id]))
        self.assertContains(page, "Notre Sélection et En ce moment")
        self.assertContains(page, "Payer 5000 FCFA")
        space = self.client.get(reverse("hub:dashboard"))
        self.assertContains(space, ">Booster<")
        self.assertContains(space, "data-spotlight-choose")
        self.assertContains(space, "spotlight-pay-character")
        self.assertContains(space, "data-pay-label")
        self.assertContains(space, "Visible dans Notre Sélection et dans En ce moment.")
        self.assertNotContains(space, "Mettre en avant")

    @override_settings(**CONFIG)
    def test_boost_choice_answers_in_place(self):
        from hub.models import BoostOffer, BoostOrder
        self.app.status = Application.Status.PUBLISHED
        self.app.save(update_fields=["status", "updated_at"])
        self.client.force_login(self.user)
        offer = BoostOffer.objects.get(code="vitrine")
        url = reverse("hub:boost", args=[self.app.public_id])
        BoostOrder.objects.filter(application=self.app).delete()
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/pay/test", "transaction_id": "boost-1"})):
            ready = self.client.post(url, {"offer": offer.pk}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json()["checkout_url"], "https://gateway.singpay.ga/pay/test")
        BoostOrder.objects.filter(application=self.app).delete()
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(False, {})):
            blocked = self.client.post(url, {"offer": offer.pk}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(blocked.status_code, 503)
        self.assertFalse(blocked.json()["ok"])
        self.assertIn("message", blocked.json())

    def test_croissance_includes_two_free_boosts_a_month(self):
        from hub.models import BoostOffer, BoostOrder, ListingPlan, SectionApp
        from hub.sections import grant_free_boost
        self.app.status = Application.Status.PUBLISHED
        self.app.plan_code = "croissance"
        self.app.save(update_fields=["status", "plan_code", "updated_at"])
        offer = BoostOffer.objects.get(code="vitrine")
        first = grant_free_boost(self.app, self.user, offer)
        second = grant_free_boost(self.app, self.user, offer)
        self.assertEqual(first.amount, 0)
        self.assertEqual(second.status, BoostOrder.Status.SUCCESS)
        self.assertEqual(self.app.free_boosts_left(), 0)
        self.assertTrue(SectionApp.objects.filter(application=self.app).exists())
        with self.assertRaises(ValidationError):
            grant_free_boost(self.app, self.user, offer)
        self.client.force_login(self.user)
        page = self.client.get(reverse("hub:boost", args=[self.app.public_id]))
        self.assertContains(page, "Payer 5000 FCFA")
        self.assertEqual(ListingPlan.objects.get(code="leader").name, "Ndoss")
        self.assertEqual(ListingPlan.objects.get(code="croissance").month_price, 5000)
        self.assertEqual(ListingPlan.objects.get(code="croissance").monthly_price, 13000)
        self.assertEqual(ListingPlan.objects.get(code="croissance").annual_price, 50000)
        self.assertEqual(ListingPlan.objects.get(code="leader").month_price, 7500)
        self.assertEqual(ListingPlan.objects.get(code="leader").monthly_price, 20000)
        self.assertEqual(ListingPlan.objects.get(code="leader").annual_price, 75000)
        self.assertEqual(ListingPlan.objects.get(code="decouverte").month_price, 2500)

    def test_cards_show_plan_and_boost_badges_only(self):
        from hub.models import BoostOffer
        from hub.sections import grant_free_boost
        plain = Application.objects.create(
            name="App Découverte",
            slug="app-decouverte-badge",
            category=self.category,
            description="Sans badge plan.",
            website_url="https://example.com/decouverte",
            is_admin_added=True,
            status=Application.Status.PUBLISHED,
            plan_code="decouverte",
        )
        growth = Application.objects.create(
            name="App Croissance",
            slug="app-croissance-badge",
            category=self.category,
            description="Badge Croissance.",
            website_url="https://example.com/croissance",
            is_admin_added=True,
            status=Application.Status.PUBLISHED,
            plan_code="croissance",
            submitted_by=self.user,
        )
        leader = Application.objects.create(
            name="App Ndoss",
            slug="app-ndoss-badge",
            category=self.category,
            description="Badge Ndoss.",
            website_url="https://example.com/ndoss",
            is_admin_added=True,
            status=Application.Status.PUBLISHED,
            plan_code="leader",
        )
        grant_free_boost(growth, self.user, BoostOffer.objects.get(code="vitrine"))
        home = self.client.get("/", {"tri": "for_you"})
        self.assertContains(home, 'plan-mark-croissance')
        self.assertContains(home, 'aria-label="Croissance"')
        self.assertContains(home, 'plan-mark-leader')
        self.assertContains(home, 'aria-label="Ndoss"')
        self.assertContains(home, 'plan-mark-boost')
        self.assertContains(home, 'aria-label="Boost"')
        self.assertNotContains(home, 'plan-mark-decouverte')
        self.assertNotContains(home, 'plan-mark-leader">Ndoss')
        self.assertFalse(plain.subscription_mark)
        self.assertEqual(growth.subscription_mark, "Croissance")
        self.assertEqual(leader.subscription_mark, "Ndoss")
        self.assertTrue(growth.is_boosted)
        self.client.force_login(self.user)
        space = self.client.get(reverse("hub:dashboard"))
        self.assertContains(space, 'plan-mark-croissance')
        self.assertContains(space, 'aria-label="Croissance"')
        self.assertContains(space, 'plan-mark-boost')
        self.assertContains(space, 'aria-label="Boost"')

    def test_admin_adds_and_retires_a_directory_filter(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:hub_cataloguefilter_add"), {"label": "Éducation", "category": self.category.pk, "icon": "star", "image": self.image_upload("filtre.png"), "tone": "gold", "order": 8, "is_active": "on", "_save": "Enregistrer"})
        self.assertEqual(response.status_code, 302)
        created = CatalogueFilter.objects.get(label="Éducation")
        self.assertTrue(created.image.name.endswith(".webp"))
        self.assertContains(self.client.get("/"), 'data-stay-cat="productivite"')
        response = self.client.post(reverse("admin:hub_cataloguefilter_change", args=[created.pk]), {"label": "Éducation", "category": self.category.pk, "icon": "star", "tone": "gold", "order": 8, "_save": "Enregistrer"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(CatalogueFilter.objects.get(pk=created.pk).is_active)
        self.assertNotContains(self.client.get("/"), ">Éducation</span>")

    def test_logo_and_hero_slides_rotate_from_hub_settings(self):
        appearance = HubAppearance.objects.create(logo="editorial/logo.webp")
        HeroSlide.objects.create(appearance=appearance, image="editorial/a.webp", alt="Libreville", order=1)
        HeroSlide.objects.create(appearance=appearance, image="editorial/b.webp", alt="Marché caché", order=0, is_active=False)
        HeroSlide.objects.create(appearance=appearance, image="editorial/c.webp", alt="Côte", order=2)
        page = self.client.get("/")
        self.assertContains(page, 'class="brand-logo"')
        self.assertContains(page, "editorial/logo.webp")
        self.assertContains(page, "Libreville")
        self.assertContains(page, "Côte")
        self.assertNotContains(page, "Marché caché")
        self.assertContains(page, "data-hero-next")

    def test_public_layout_price_visitors_and_admin_logo(self):
        self.app.is_admin_added = True
        self.app.approve(self.admin)
        Application.objects.create(
            name="Projet sans lien", slug="projet-sans-lien", category=self.category,
            description="Une fiche sans adresse.", is_admin_added=True, status=Application.Status.PUBLISHED,
        )
        home = self.client.get("/")
        self.assertEqual(home.context["submission_fee"], 5000)
        self.assertContains(home, 'data-home-mode="hero"')
        self.assertContains(home, 'class="hero-crest"')
        self.assertContains(home, "LE GABON NUMÉRIQUE.")
        self.assertContains(home, 'class="gabon-flag"')
        self.assertContains(home, 'class="hero-brand"')
        self.assertNotContains(home, "Pensé au Gabon")
        self.assertContains(home, 'class="compact-action"')
        self.assertContains(home, "Ouvrir")
        self.assertContains(home, "Voir la fiche")
        self.client.get("/")
        self.assertEqual(HubVisitor.objects.count(), 1)
        Client().get("/")
        self.assertEqual(HubVisitor.objects.count(), 2)
        login_page = self.client.get(reverse("login"))
        signup_page = self.client.get(reverse("hub:signup"))
        self.assertContains(login_page, 'class="auth-switch"')
        self.assertContains(login_page, "Inscription")
        self.assertContains(login_page, 'data-auth-tab="signup"')
        self.assertContains(signup_page, "Créer mon compte")
        self.assertContains(signup_page, 'data-auth-mode="signup"')
        self.assertContains(signup_page, 'aria-selected="true"')
        self.assertNotContains(signup_page, "L'inscription et les favoris sont gratuits")
        self.client.force_login(self.admin)
        self.client.get("/")
        self.assertEqual(HubVisitor.objects.count(), 2)
        console = self.client.get(reverse("admin:index"))
        self.assertEqual(console.status_code, 200)
        self.assertContains(console, "Gaboma Hub")
        self.assertNotContains(self.client.get(reverse("hub:dashboard")), ">Administration</a>")
        uploaded = self.client.post(reverse("admin:hub_hubappearance_logo"), {"logo": self.image_upload()})
        self.assertEqual(uploaded.status_code, 302)
        self.assertTrue(HubAppearance.objects.get().logo.name.endswith(".webp"))
        self.assertContains(self.client.get("/"), 'class="brand-logo"')

    def test_admin_uploads_hero_slide(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:hub_advertisement_add"), {"title": "Vitrine test", "image": self.image_upload(), "placement": "hero", "order": 0, "is_active": "on", "_save": "Enregistrer"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Advertisement.objects.get().image.name.endswith(".webp"))
        self.assertContains(self.client.get("/"), "Vitrine test")

    def test_price_validation_and_admin_permissions(self):
        for price in [0, -1, 1000001]:
            with self.assertRaises(ValidationError): HubAppearance(submission_fee=price).full_clean()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("admin:hub_hubappearance_add")).status_code, 302)

    @override_settings(**CONFIG)
    def test_new_fee_is_frozen_and_verified_at_checkout(self):
        config = HubAppearance.objects.create(submission_fee=3500)
        self.client.force_login(self.user)
        response = self.client.post(reverse("hub:submit"), {"name": "Tarif personnalisé", "category": self.category.pk,
            "creator_name": "Équipe", "logo": self.image_upload("logo.png"), "banner": self.image_upload("banner.png"),
            "description": "Un service", "website_url": "https://example.org", "color": "blue", "confirmation": "on", "fee_amount": 1})
        self.assertEqual(response.status_code, 302)
        app = Application.objects.get(name="Tarif personnalisé")
        self.assertEqual(app.fee_amount, 3500)
        config.submission_fee = 5000
        config.save()
        self.assertEqual(self.client.get(reverse("hub:edit", args=[app.public_id])).context["submission_fee"], 3500)
        self.assertEqual(self.client.get(reverse("hub:submit")).context["submission_fee"], 5000)
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/payment/test", "transaction_id": "provider-test-id"})) as init:
            payment = start_checkout(app, self.user)
        self.assertEqual(init.call_args.kwargs["amount"], 3500)
        remote = self.remote(amount=3500, order_id=payment.reference)
        with patch("hub.payments.services.singpay_service.find_payment_by_reference", return_value=(True, remote)):
            verify_payment(payment)
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        app.refresh_from_db()
        self.assertTrue(app.paid)
        self.assertEqual((payment.valid_until - payment.verified_at).days, 365)

    def test_expired_subscription_renews_at_the_current_annual_price(self):
        HubAppearance.objects.create(submission_fee=2500)
        payment = self.payment(status=Payment.Status.SUCCESS, verified_at=timezone.now())
        Payment.objects.filter(pk=payment.pk).update(valid_until=timezone.now() - timedelta(days=1))
        self.assertFalse(Application.objects.get(pk=self.app.pk).paid)
        with patch("hub.payments.services.singpay_service.init_payment", return_value=(True, {"payment_url": "https://gateway.singpay.ga/payment/renewal", "transaction_id": "provider-renewal"})) as init:
            renewed = start_checkout(self.app, self.user)
        self.assertNotEqual(renewed.pk, payment.pk)
        self.assertEqual(renewed.amount, 2500)
        self.assertEqual(init.call_args.kwargs["amount"], 2500)
        self.assertEqual(Application.objects.get(pk=self.app.pk).fee_amount, 2500)

    def test_payment_screen_sets_the_annual_fee(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("admin:hub_payment_changelist"))
        self.assertEqual(page.status_code, 200)
        refused = self.client.post(reverse("admin:hub_payment_changelist"), {"submission_fee": "0", "set_submission_fee": "1"})
        self.assertEqual(refused.status_code, 302)
        self.assertFalse(HubAppearance.objects.exists())
        saved = self.client.post(reverse("admin:hub_payment_changelist"), {"submission_fee": "1800", "set_submission_fee": "1"})
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(HubAppearance.objects.get().submission_fee, 1800)
        self.assertEqual(self.client.get("/").context["submission_fee"], 1800)

    def test_home_follows_the_section_order(self):
        self.app.status = Application.Status.PUBLISHED
        self.app.is_admin_added = True
        self.app.save(update_fields=["status", "is_admin_added", "updated_at"])
        sections = list(HomeSection.objects.filter(is_active=True).order_by("order", "pk"))
        popular = next(section for section in sections if section.rank_key == "popular")
        order = [popular.pk, *[section.pk for section in sections if section.pk != popular.pk]]
        self.client.force_login(self.admin)
        saved = self.client.post("/admin/sections/", {"action": "reorder", "order": ",".join(str(pk) for pk in order)}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(saved.status_code, 200)
        html = self.client.get("/").content.decode()
        self.assertLess(html.find("Les plus populaires"), html.find("Applications pour vous"))
        sections_page = self.client.get("/admin/sections/")
        self.assertContains(sections_page, "data-section-sort")
        self.assertContains(sections_page, "hx-post")
        self.assertContains(self.client.get("/admin/categories/"), "category-list")
        self.assertContains(self.client.get("/admin/applications/"), "app-icon")
        rail = next((section for section in sections if section.rank_key != "for_you"), sections[0])
        more = self.client.get(reverse("hub:section-more", args=[rail.slug]), {"offset": "0"})
        self.assertEqual(more.status_code, 200)

class TermsAndDirectoryTests(HubTestCase):
    def test_terms_are_public_and_the_directory_filters(self):
        page = self.client.get(reverse("hub:terms"))
        self.assertContains(page, "Conditions générales d'utilisation")
        self.assertContains(page, "répertoire")
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("hub:submit")), reverse("hub:terms"))
        self.client.force_login(self.admin)
        listing = self.client.get(reverse("admin:hub_application_changelist"))
        self.assertContains(listing, "Application externe")
        offered = self.client.get(reverse("admin:hub_application_changelist"), {"abonnement": "offert"})
        self.assertNotContains(offered, "Application externe")
        due = self.client.get(reverse("admin:hub_application_changelist"), {"abonnement": "regler"})
        self.assertContains(due, "Application externe")

class SeoIndexTests(HubTestCase):
    def setUp(self):
        super().setUp()
        from django.core.cache import cache
        cache.clear()
        self.public = Application.objects.create(
            name="Application publique", slug="application-publique", category=self.category,
            description="Une fiche visible dans le répertoire gabonais.", website_url="https://example.com/publique",
            status=Application.Status.PUBLISHED, is_admin_added=True, fee_amount=2000)

    def test_sitemap_lists_only_public_pages(self):
        index = self.client.get(reverse("sitemap"))
        self.assertEqual(index.status_code, 200)
        self.assertContains(index, "applications")
        pages = self.client.get(reverse("sitemap"), {"section": "pages"})
        self.assertContains(pages, reverse("hub:home"))
        self.assertContains(pages, reverse("hub:faq"))
        self.assertContains(pages, reverse("hub:terms"))
        self.assertNotContains(pages, "/compte/")
        apps = self.client.get(reverse("sitemap"), {"section": "applications"})
        self.assertContains(apps, self.public.get_absolute_url())
        self.assertNotContains(apps, self.app.get_absolute_url())
        self.assertContains(apps, "<lastmod>")

    def test_robots_blocks_everything_in_debug_and_private_routes_in_production(self):
        with override_settings(DEBUG=True):
            local = self.client.get(reverse("robots"))
        self.assertEqual(local["Content-Type"].split(";")[0], "text/plain")
        self.assertContains(local, "Disallow: /")
        self.assertNotContains(local, "Allow: /")
        self.assertNotContains(local, "Sitemap:")
        with override_settings(DEBUG=False):
            live = self.client.get(reverse("robots"))
        self.assertContains(live, "Allow: /")
        self.assertContains(live, "Disallow: /admin/")
        self.assertContains(live, "Disallow: /compte/")
        self.assertContains(live, "Disallow: /mon-espace/")
        self.assertContains(live, "Disallow: /paiements/")
        self.assertContains(live, "Sitemap:")
        self.assertContains(live, "/sitemap.xml")

    def test_public_pages_are_indexable_and_private_pages_are_not(self):
        home = self.client.get("/")
        self.assertContains(home, 'rel="canonical"')
        self.assertContains(home, "application/ld+json")
        self.assertContains(home, "index, follow")
        self.assertContains(self.client.get("/?q=test"), "noindex, nofollow")
        self.assertContains(self.client.get(reverse("login")), "noindex, nofollow")
        detail = self.client.get(self.public.get_absolute_url())
        self.assertContains(detail, "SoftwareApplication")
        self.assertContains(detail, "BreadcrumbList")
        self.assertContains(detail, "<h1>Application publique</h1>")

    def test_gabomazone_listing_is_indexed_with_hub_context(self):
        self.public.website_url = "https://ezango.gabomazone.com"
        self.public.save(update_fields=["website_url"])
        detail = self.client.get(self.public.get_absolute_url())
        self.assertContains(detail, "Gabomazone")
        self.assertContains(detail, "sameAs")
        self.assertContains(detail, "ezango.gabomazone.com")
        self.assertContains(detail, "WebPage")

    def test_submit_share_copy_uses_creators_directory_line(self):
        login = self.client.get(reverse("login"), {"next": "/soumettre/"})
        self.assertContains(login, "Le répertoire des créateurs gabonais.")
        self.assertContains(login, 'property="og:title" content="Le répertoire des créateurs gabonais."')
        self.assertNotContains(login, "Les talents du Gabon, les apps de demain")
        self.client.force_login(self.user)
        submit = self.client.get(reverse("hub:submit"))
        self.assertContains(submit, 'property="og:title" content="Le répertoire des créateurs gabonais."')

    def test_detail_shows_icon_badges_not_overflowing_plan_text(self):
        self.public.plan_code = "decouverte"
        self.public.save(update_fields=["plan_code", "updated_at"])
        page = self.client.get(self.public.get_absolute_url())
        self.assertNotContains(page, 'plan-mark-decouverte')
        self.assertNotContains(page, 'class="plan-mark plan-mark-decouverte">Découverte')
        self.public.plan_code = "leader"
        self.public.save(update_fields=["plan_code", "updated_at"])
        leader = self.client.get(self.public.get_absolute_url())
        self.assertContains(leader, 'aria-label="Ndoss"')
        self.assertNotContains(leader, ">Éditeur vérifié<")


class AdminNoticeTests(HubTestCase):
    def test_signup_and_submission_create_admin_notices(self):
        signup = self.client.post(reverse("hub:signup"), {
            "username": "nouveau-createur",
            "phone_number": "074 12 34 56",
            "password1": "LongMotDePasseInattendu789!",
            "password2": "LongMotDePasseInattendu789!",
            "accept_terms": "on",
        })
        self.assertEqual(signup.status_code, 302)
        account_notice = AdminNotice.objects.get(kind=AdminNotice.Kind.ACCOUNT)
        self.assertIn("nouveau-createur", account_notice.title)
        self.client.force_login(User.objects.get(username="nouveau-createur"))
        created = self.client.post(reverse("hub:submit"), {
            "name": "App notifiée",
            "category": self.category.pk,
            "creator_name": "Équipe",
            "description": "Présentation",
            "about": "Texte complet",
            "website_url": "https://example.com/notif",
            "color": "blue",
            "confirmation": "on",
            "logo": self.image_upload(),
            "banner": self.image_upload(),
            "showcase": [self.image_upload("une.png"), self.image_upload("deux.png")],
        })
        self.assertEqual(created.status_code, 302)
        submission = AdminNotice.objects.get(kind=AdminNotice.Kind.SUBMISSION)
        self.assertIn("App notifiée", submission.title)

    def test_admin_can_delete_notices(self):
        notice = AdminNotice.objects.create(
            kind=AdminNotice.Kind.ACCOUNT,
            title="Compte test",
            message="À supprimer",
            account=self.user,
        )
        self.client.force_login(self.admin)
        page = self.client.get(reverse("console:notices"))
        self.assertContains(page, "Compte test")
        self.assertContains(page, 'name="action" value="delete"')
        deleted = self.client.post(reverse("console:notices"), {"action": "delete", "notice": notice.pk})
        self.assertEqual(deleted.status_code, 302)
        self.assertFalse(AdminNotice.objects.filter(pk=notice.pk).exists())
