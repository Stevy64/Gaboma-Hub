from unittest.mock import patch
from django.test import TestCase, override_settings

@override_settings(SECURE_SSL_REDIRECT=True)
class HealthTests(TestCase):
    def test_live_is_available_over_internal_http(self):
        self.assertEqual(self.client.get('/health/live/').status_code, 200)

    def test_ready_checks_dependencies(self):
        self.assertEqual(self.client.get('/health/ready/').status_code, 200)

    @patch('config.health.cache.get', side_effect=ConnectionError('secret-host'))
    def test_failure_does_not_expose_connection_details(self, mocked):
        response = self.client.get('/health/ready/')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b'secret-host', response.content)


class PwaTests(TestCase):
    def test_manifest_and_scoped_worker(self):
        manifest = self.client.get('/manifest.webmanifest').json()
        self.assertEqual(manifest['display'], 'standalone')
        self.assertEqual(len(manifest['icons']), 3)
        response = self.client.get('/sw.js')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Service-Worker-Allowed'], '/')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertNotIn(b'__ASSETS__', response.content)
        self.assertNotIn(b'__REVISION__', response.content)

    def test_retired_offline_endpoints_are_unavailable(self):
        self.assertEqual(self.client.get('/hors-ligne/').status_code, 404)
        self.assertEqual(self.client.get('/pwa/catalogue.json').status_code, 404)

    def test_install_page_is_retired_and_native_files_are_absent_by_default(self):
        self.assertEqual(self.client.get('/installer/').status_code, 404)
        self.assertEqual(self.client.get('/applications-natives/android/').status_code, 404)
        self.assertEqual(self.client.get('/applications-natives/ios/').status_code, 404)
        home = self.client.get('/')
        self.assertContains(home, 'data-install-hub')
        self.assertContains(home, 'data-legal="terms"')
        self.assertNotContains(home, '/installer/')


class AdminConsoleTests(TestCase):
    def test_console_requires_staff_and_hides_metrics_without_permissions(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user('limited', password='test-only', is_staff=True)
        self.assertEqual(self.client.get('/admin/').status_code, 302)
        self.client.force_login(user)
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Applications publiées')
        self.assertNotContains(response, 'Paiements confirmés')

    @override_settings(DEBUG=False)
    def test_demo_admin_command_refuses_production(self):
        from django.core.management import call_command, CommandError
        with self.assertRaises(CommandError):
            call_command('create_local_admin')

    def test_submission_steps_reflect_real_state(self):
        from django.contrib.auth import get_user_model
        from hub.models import Application, Category
        from django.urls import reverse
        user=get_user_model().objects.create_user('creator')
        cat=Category.objects.create(name='Test',slug='test')
        app=Application.objects.create(name='Test',slug='test',category=cat,submitted_by=user)
        self.client.force_login(user)
        response=self.client.get(reverse('hub:submission',args=[app.public_id]))
        self.assertContains(response, 'Étape terminée :', count=1)
        app.is_admin_added=True
        app.status='published'
        app.save()
        response=self.client.get(reverse('hub:submission',args=[app.public_id]))
        self.assertContains(response, 'Étape terminée :', count=3)


class ManualPaymentTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from hub.models import Application, Category
        self.admin = get_user_model().objects.create_superuser('moderator', password='test')
        self.category = Category.objects.create(name='Tools', slug='tools')
        self.app = Application.objects.create(name='Test app', description='Une application de test.', slug='workflow-test', category=self.category, website_url='https://example.com', submitted_by=self.admin)

    def test_manual_confirmation_records_the_receipt_once(self):
        from django.core.exceptions import PermissionDenied, ValidationError
        from django.contrib.auth import get_user_model
        from hub.models import Application
        from hub.payments.manual import confirm_manual_payment
        payment = confirm_manual_payment(self.app.pk, self.admin, 'RECU-001', 2000, 'Relevé vérifié', True)
        self.app.refresh_from_db()
        self.assertEqual(payment.status, 'success')
        self.assertEqual(payment.manual_reference, 'RECU-001')
        self.assertTrue(self.app.paid)
        self.assertEqual(self.app.payments.count(), 1)
        with self.assertRaises(ValidationError):
            confirm_manual_payment(self.app.pk, self.admin, 'RECU-002', 100, 'Mauvais montant', True)
        other = Application.objects.create(name='Autre', description='Test', slug='autre-manual', category=self.category)
        with self.assertRaises(ValidationError):
            confirm_manual_payment(other.pk, self.admin, 'recu-001', 2000, 'Relevé vérifié', True)
        reader = get_user_model().objects.create_user('manual-reader', is_staff=True)
        with self.assertRaises(PermissionDenied):
            confirm_manual_payment(other.pk, reader, 'RECU-003', 2000, 'Relevé vérifié', True)

    def test_application_list_honours_page_size(self):
        self.client.force_login(self.admin)
        listing = self.client.get('/admin/systeme/hub/application/?per_page=100')
        self.assertEqual(listing.context['cl'].list_per_page, 100)
        self.assertEqual(self.client.get('/admin/systeme/hub/application/?per_page=9999').context['cl'].list_per_page, 50)


class ConsoleSurfaceTests(TestCase):
    def test_superuser_can_open_the_live_console(self):
        from django.contrib.auth import get_user_model
        from hub.models import Application, Category
        admin = get_user_model().objects.create_superuser("console", password="test")
        self.client.force_login(admin)
        for path in [
            "/admin/", "/admin/applications/", "/admin/comptes/", "/admin/paiements/",
            "/admin/journal/", "/admin/parametres/", "/admin/categories/",
            "/admin/filtres/", "/admin/tris/", "/admin/publicites/", "/admin/notifications/", "/admin/recherche/?q=carte",
        ]:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        category = Category.objects.create(name="Outils", slug="outils")
        app = Application.objects.create(name="Carte", slug="carte", category=category, description="Une carte.", status="published", is_admin_added=True)
        self.assertContains(self.client.get(f"/admin/applications/{app.pk}/"), "Carte")
        self.assertContains(self.client.get("/admin/"), "Visiteurs")
        suspended = self.client.post(f"/admin/applications/{app.pk}/", {"action": "suspend"})
        self.assertEqual(suspended.status_code, 302)
        app.refresh_from_db()
        self.assertEqual(app.status, "archived")
        created = self.client.post("/admin/categories/", {"action": "add", "name": "Santé"})
        self.assertEqual(created.status_code, 302)
        self.assertTrue(Category.objects.filter(name="Santé").exists())
        self.assertEqual(self.client.get("/admin/systeme/").status_code, 200)

    def test_console_edits_ads_filters_apps_and_accounts(self):
        from io import BytesIO
        from PIL import Image
        from django.contrib.auth import get_user_model
        from django.core.files.uploadedfile import SimpleUploadedFile
        from hub.models import Advertisement, Application, CatalogueFilter, Category, Payment
        admin = get_user_model().objects.create_superuser("console2", password="test")
        self.client.force_login(admin)
        category = Category.objects.create(name="Outils", slug="outils")
        created_filter = self.client.post("/admin/filtres/", {
            "action": "add", "label": "Outils", "category": category.pk,
            "icon": "grid", "tone": "blue", "order": "", "is_active": "on",
        })
        self.assertEqual(created_filter.status_code, 302)
        self.assertTrue(CatalogueFilter.objects.filter(label="Outils", category=category).exists())
        renamed = self.client.post("/admin/categories/", {"action": "add", "name": "Santé", "order": ""})
        self.assertEqual(renamed.status_code, 302)
        self.assertTrue(Category.objects.filter(name="Santé").exists())
        buffer = BytesIO()
        Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
        image = SimpleUploadedFile("spot.png", buffer.getvalue(), content_type="image/png")
        created_ad = self.client.post("/admin/publicites/", {
            "action": "add", "title": "Spot", "sponsor": "Airtel", "section_title": "",
            "placement": "discovery", "target_url": "", "order": "", "is_active": "on", "image": image,
        })
        self.assertEqual(created_ad.status_code, 302, created_ad.content[:400] if created_ad.status_code != 302 else "")
        ad = Advertisement.objects.get(title="Spot")
        self.assertTrue(ad.image)
        self.assertTrue(ad.is_active)
        app = Application.objects.create(
            name="Dossier", slug="dossier", category=category, description="Une soumission.",
            website_url="https://app.example.ga", status="draft", fee_amount=5000,
        )
        edited = self.client.post(f"/admin/applications/{app.pk}/", {
            "action": "update", "name": "Dossier public", "category": category.pk,
            "description": "Une soumission.", "about": "Détail", "creator_name": "Cabinet",
            "creator_city": "Libreville", "website_url": "https://app.example.ga",
            "color": "sage", "use_color": "yes", "icon": "custom", "plan_code": "",
        })
        self.assertEqual(edited.status_code, 302)
        app.refresh_from_db()
        self.assertEqual(app.name, "Dossier public")
        self.assertEqual(app.slug, "dossier")
        from hub.models import ListingPlan
        plan = ListingPlan.objects.get(code="decouverte")
        paid = self.client.post(f"/admin/applications/{app.pk}/", {
            "action": "assign-plan",
            "plan": plan.pk,
            "billing": "year",
            "receipt": "RECU-1",
            "note": "Espèces au bureau",
        })
        self.assertEqual(paid.status_code, 302)
        app.refresh_from_db()
        self.assertTrue(app.paid)
        renewed = self.client.post(f"/admin/applications/{app.pk}/", {
            "action": "renew",
            "plan": plan.pk,
            "billing": "quarter",
            "receipt": "RECU-2",
            "note": "Renouvellement 3 mois",
        })
        self.assertEqual(renewed.status_code, 302)
        self.assertEqual(Payment.objects.filter(application=app, status="success").count(), 2)
        page = self.client.get(f"/admin/applications/{app.pk}/")
        self.assertContains(page, "Abonnement")
        self.assertContains(page, "Renouveler selon l'offre")
        self.assertContains(page, "Durée")
        account = self.client.post("/admin/comptes/", {
            "action": "add", "username": "alice", "email": "alice@example.com",
            "password": "MotDePasse-Console-1", "first_name": "Alice", "is_active": "on",
        })
        self.assertEqual(account.status_code, 302)
        person = get_user_model().objects.get(username="alice")
        detail = self.client.get(f"/admin/comptes/{person.pk}/")
        self.assertContains(detail, "Alice")
        saved = self.client.post(f"/admin/comptes/{person.pk}/", {
            "action": "update", "username": "alice", "email": "alice@example.com",
            "first_name": "Alicia", "last_name": "", "phone": "074123456", "is_active": "on",
        })
        self.assertEqual(saved.status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.first_name, "Alicia")
        self.assertEqual(person.profile.phone_number, "+24174123456")
        added = self.client.post("/admin/applications/nouvelle/", {
            "name": "Offerte", "slug": "", "category": category.pk,
            "description": "Ajoutée depuis la console.", "about": "",
            "creator_name": "Équipe", "creator_city": "Libreville",
            "website_url": "https://offerte.example.ga",
            "color": "sage", "use_color": "yes", "icon": "custom", "status": "published",
        })
        self.assertEqual(added.status_code, 302)
        offered = Application.objects.get(name="Offerte")
        self.assertTrue(offered.is_admin_added)
        self.assertEqual(offered.status, "published")
        self.assertTrue(offered.slug)
        detail = self.client.get(f"/admin/applications/{app.pk}/")
        self.assertContains(detail, "À finaliser")
        self.assertContains(detail, "Logo manquant")
        self.assertEqual(self.client.get("/admin/systeme/hub/application/add/").status_code, 302)


class HeroStatisticsTests(TestCase):
    def test_visitors_are_persistent_and_refreshes_do_not_increase_count(self):
        from hub.models import HubVisitor
        from django.test import Client
        first=self.client.get('/')
        self.assertEqual(first.context['visitor_count'],1)
        self.assertTrue(first.cookies['hub_visitor']['httponly'])
        self.assertEqual(self.client.get('/?tri=rating').context['visitor_count'],1)
        self.assertEqual(Client().get('/').context['visitor_count'],2)
        self.assertEqual(HubVisitor.objects.count(),2)
        # Même session Django sans cookie visiteur : pas de doublon.
        lonely = Client()
        lonely.get('/')
        lonely.cookies.pop('hub_visitor', None)
        lonely.get('/?tri=name')
        self.assertEqual(HubVisitor.objects.count(),3)

    def test_only_published_apps_with_links_are_available(self):
        from hub.models import Application, Category
        category=Category.objects.create(name='Stats',slug='stats')
        for slug,status,url in [('live','published','https://example.com'),('future','published',''),('draft','draft','https://example.com')]:
            Application.objects.create(name=slug,slug=slug,category=category,status=status,website_url=url,is_admin_added=True)
        response=self.client.get('/')
        self.assertEqual(response.context['available_count'],1)
        self.assertContains(response,'Visiteur')

    def test_staff_and_known_crawlers_are_not_counted(self):
        from django.contrib.auth import get_user_model
        from hub.models import HubVisitor
        user=get_user_model().objects.create_user('stats-admin',is_staff=True)
        self.client.force_login(user)
        self.client.get('/')
        self.client.logout()
        self.client.get('/',HTTP_USER_AGENT='Googlebot')
        self.assertEqual(HubVisitor.objects.count(),0)
