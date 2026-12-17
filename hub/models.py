import re
import uuid
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from .validators import validate_application_url
from .images import application_image_path, editorial_image_path, native_package_path, advertisement_video_path, profile_photo_path
from django.core.validators import MinValueValidator, MaxValueValidator

class HubAppearance(models.Model):
    logo = models.ImageField("logo du Hub", upload_to=editorial_image_path, blank=True)
    hero_background = models.ImageField("image de fond du Hero", upload_to=editorial_image_path, blank=True)
    hero_background_enabled = models.BooleanField("activer l'image de fond", default=True)
    submission_fee = models.PositiveIntegerField("abonnement annuel (FCFA)", default=5000, validators=[MinValueValidator(1), MaxValueValidator(1000000)], help_text="Montant d'une année de référencement. Il s'applique aux nouvelles souscriptions et aux renouvellements. Un paiement déjà confirmé reste valable un an, pour le montant encaissé.")
    hero_badge = models.CharField("accroche", max_length=80, default="LE GABON NUMÉRIQUE.")
    hero_title = models.CharField("titre d'accueil", max_length=80, default="Les meilleures")
    hero_subtitle = models.CharField("titre mis en couleur", max_length=100, default="Apps du Gabon.")
    hero_description = models.CharField("description d'accueil", max_length=240, default="Commerce, santé, mobilité, services… Toutes les applications créées par les talents gabonais pour votre quotidien.")
    hero_primary_label = models.CharField("bouton principal", max_length=40, blank=True, default="Explorer le catalogue")
    hero_secondary_label = models.CharField("bouton créateur", max_length=40, blank=True, default="Ajouter mon app")
    territory_line = models.CharField("bandeau local", max_length=120, blank=True, default="Vos applications 100% Gaboma")
    art_caption = models.CharField("légende de l'illustration", max_length=80, blank=True, default="Vos apps, un seul endroit.")
    site_name = models.CharField("nom du site", max_length=80, blank=True, default="Gaboma Hub")
    document_title = models.CharField("titre des pages", max_length=140, blank=True, default="Gaboma Hub · Le répertoire des créateurs gabonais.")
    meta_description = models.CharField("description SEO", max_length=220, blank=True, default="Découvrez les applications des créateurs gabonais : services, commerce, outils et nouveautés. Partagez vos avis sur Gaboma Hub.")
    catalogue_kicker = models.CharField("sur-titre du répertoire", max_length=40, blank=True, default="Le répertoire")
    catalogue_title = models.CharField("titre du répertoire", max_length=80, blank=True, default="Trouvez votre prochaine app.")
    catalogue_note = models.CharField("note du répertoire", max_length=120, blank=True, default="À chaque besoin, de nouvelles possibilités.")
    rail_new_title = models.CharField("rail nouveautés — titre", max_length=80, blank=True, default="Nouvellement ajoutées")
    rail_new_subtitle = models.CharField("rail nouveautés — sous-titre", max_length=140, blank=True, default="Des apps à ouvrir, dès maintenant.")
    rail_follow_title = models.CharField("rail projets — titre", max_length=80, blank=True, default="Les projets à suivre")
    rail_follow_subtitle = models.CharField("rail projets — sous-titre", max_length=140, blank=True, default="Les projets dont le lien reste à compléter.")
    rail_rated_title = models.CharField("rail avis — titre", max_length=80, blank=True, default="Appréciées par la communauté")
    rail_rated_subtitle = models.CharField("rail avis — sous-titre", max_length=140, blank=True, default="Le classement selon vos avis.")
    creator_kicker = models.CharField("bandeau créateurs — sur-titre", max_length=40, blank=True, default="POUR LES CRÉATEURS")
    creator_title = models.CharField("bandeau créateurs — titre", max_length=80, blank=True, default="Une idée, une app.")
    creator_emphasis = models.CharField("bandeau créateurs — accent", max_length=80, blank=True, default="un public.")
    creator_text = models.CharField("bandeau créateurs — texte", max_length=240, blank=True, default="Donnez à votre projet sa place dans le paysage numérique gabonais.")
    footer_lead = models.CharField("pied de page", max_length=160, blank=True, default="Le répertoire des créateurs gabonais.")
    footer_colophon = models.CharField("signature du pied de page", max_length=160, blank=True, default="Des idées locales. Par des talents locaux.")
    support_email = models.EmailField("e-mail de contact", blank=True, default="")
    support_phone = models.CharField("téléphone de contact", max_length=32, blank=True, default="")
    whatsapp_number = models.CharField("numéro WhatsApp", max_length=32, blank=True, default="", help_text="Ex. 077000000 ou +24177000000. Vide : le lien n'apparaît pas.")
    facebook_url = models.URLField("Facebook", max_length=500, blank=True, default="", validators=[validate_application_url])
    instagram_url = models.URLField("Instagram", max_length=500, blank=True, default="", validators=[validate_application_url])
    tiktok_url = models.URLField("TikTok", max_length=500, blank=True, default="", validators=[validate_application_url])
    linkedin_url = models.URLField("LinkedIn", max_length=500, blank=True, default="", validators=[validate_application_url])
    x_url = models.URLField("X", max_length=500, blank=True, default="", validators=[validate_application_url])
    android_app = models.FileField("application Android", upload_to=native_package_path, blank=True, help_text="Fichier .apk, 80 Mo maximum. Proposé sur les téléphones Android. Sans fichier, le Hub s'installe comme application web.")
    play_store_url = models.URLField("lien Google Play", max_length=500, blank=True, default="", validators=[validate_application_url], help_text="Lien Play Store. Utilisé si aucun APK n'est déposé, ou proposé en alternative.")
    ios_app = models.FileField("application Apple", upload_to=native_package_path, blank=True, help_text="Fichier .ipa, 80 Mo maximum. Proposé sur iPhone. Sans fichier, le Hub explique l'ajout à l'écran d'accueil.")
    app_store_url = models.URLField("lien App Store", max_length=500, blank=True, default="", validators=[validate_application_url], help_text="Lien App Store Apple. Utilisé si aucun IPA n'est déposé, ou proposé en alternative.")
    showcase_enabled = models.BooleanField("afficher la vitrine", default=True)
    discovery_enabled = models.BooleanField("afficher les carrousels de découverte", default=True)
    listing_mode = models.CharField("mode de publication", max_length=8, choices=[("paid", "Automatique"), ("free", "Manuel")], default="paid")
    free_until = models.DateTimeField("publication gratuite jusqu'au", null=True, blank=True)
    pioneer_enabled = models.BooleanField("offre pionniers", default=True)
    pioneer_slots = models.PositiveSmallIntegerField("places pionniers", default=5)
    pioneer_percent = models.PositiveSmallIntegerField("réduction pionniers (%)", default=50)
    updated_at = models.DateTimeField("mise à jour", auto_now=True)
    class Meta:
        verbose_name = "paramètres du Hub"
        verbose_name_plural = "paramètres du Hub"
        constraints = [models.CheckConstraint(condition=models.Q(pk=1), name="single_hub_appearance"), models.CheckConstraint(condition=models.Q(submission_fee__gte=1, submission_fee__lte=1000000), name="hub_fee_valid_range")]
    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
    def __str__(self): return "Accueil, vitrine et abonnement"

    @classmethod
    def current(cls):
        return cls.objects.first() or cls()

    def is_manual(self):
        return self.listing_mode == "free"

    def publication_is_free(self):
        return False

    def pioneer_remaining_percent(self):
        if not self.pioneer_enabled or not self.pioneer_slots:
            return 100
        published = Application.objects.filter(is_admin_added=False, status=Application.Status.PUBLISHED).count()
        if published >= self.pioneer_slots:
            return 100
        return max(10, 100 - min(90, int(self.pioneer_percent or 0)))

    def whatsapp_href(self, text=""):
        from .phones import whatsapp_href
        return whatsapp_href(self.whatsapp_number, text or "Bonjour, je souhaite contacter l'équipe Gaboma Hub.")

    def contact_links(self):
        links = []
        if self.support_email:
            links.append(("E-mail", f"mailto:{self.support_email}"))
        if self.support_phone:
            links.append(("Téléphone", f"tel:{re.sub(r'[^0-9+]', '', self.support_phone)}"))
        if self.whatsapp_href():
            links.append(("WhatsApp", self.whatsapp_href()))
        for label, url in (("Facebook", self.facebook_url), ("Instagram", self.instagram_url), ("TikTok", self.tiktok_url), ("LinkedIn", self.linkedin_url), ("X", self.x_url)):
            if url:
                links.append((label, url))
        return links

class HeroSlide(models.Model):
    appearance = models.ForeignKey(HubAppearance, on_delete=models.CASCADE, related_name="slides", verbose_name="paramètres")
    image = models.ImageField("image", upload_to=editorial_image_path)
    alt = models.CharField("légende", max_length=120, blank=True)
    order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("affichée dans le carrousel", default=True)
    class Meta:
        verbose_name = "image du hero"
        verbose_name_plural = "images du hero"
        ordering = ["order", "pk"]
    def __str__(self):
        return self.alt or f"Image {self.pk or ''}".strip()

class Advertisement(models.Model):
    class Placement(models.TextChoices):
        HERO = "hero", "Cartes paysage — haut du catalogue"
        DISCOVERY = "discovery", "Rangée d'icônes — dans le catalogue"
        CATALOGUE = "catalogue", "Section sous les catégories"
        MODAL = "modal", "Affiche exceptionnelle — popup promo"
    title = models.CharField("titre", max_length=100)
    sponsor = models.CharField("annonceur", max_length=100, blank=True)
    section_title = models.CharField("titre de section", max_length=80, blank=True, help_text="Ex. Offres partenaires. Vide : Partenaires (icônes) ou À la une (cartes paysage). Les sections de base du catalogue (Applications pour vous, Premium, Nouveautés, Populaires) restent à part.")
    image = models.ImageField("visuel publicitaire", upload_to=editorial_image_path, blank=True)
    video = models.FileField("vidéo publicitaire", upload_to=advertisement_video_path, blank=True, help_text="MP4 ou WebM · 20 Mo maximum. L'image sert d'affiche si les deux sont fournis.")
    target_url = models.URLField("lien de destination", max_length=500, blank=True, validators=[validate_application_url])
    placement = models.CharField("emplacement", max_length=12, choices=Placement.choices, default=Placement.DISCOVERY)
    is_active = models.BooleanField("activée", default=False)
    starts_at = models.DateTimeField("début de diffusion", null=True, blank=True)
    ends_at = models.DateTimeField("fin de diffusion", null=True, blank=True)
    order = models.PositiveSmallIntegerField("ordre d'affichage", default=0)
    modal_lead = models.CharField(
        "message de campagne", max_length=320, blank=True,
        help_text="Texte principal affiché dans la modale plein écran.",
    )
    modal_quota = models.PositiveSmallIntegerField(
        "objectif (modale)", null=True, blank=True,
        help_text="Objectif d'applications publiées. Le compteur compare aux fiches publiées par les créateurs.",
    )
    modal_deadline = models.DateField("date limite (modale)", null=True, blank=True)
    class Meta:
        verbose_name = "publicité"
        ordering = ["order", "pk"]
        constraints = [models.CheckConstraint(condition=models.Q(starts_at__isnull=True) | models.Q(ends_at__isnull=True) | models.Q(ends_at__gt=models.F("starts_at")), name="ad_end_after_start")]
    @classmethod
    def live(cls):
        now = timezone.now()
        return cls.objects.filter(is_active=True).filter(
            models.Q(starts_at__isnull=True) | models.Q(starts_at__lte=now)
        ).filter(models.Q(ends_at__isnull=True) | models.Q(ends_at__gte=now))
    @property
    def rail_layout(self):
        return "icons" if self.placement == self.Placement.DISCOVERY else "banners"
    @property
    def rail_title(self):
        title = (self.section_title or "").strip()
        if title:
            return title
        return "Partenaires" if self.rail_layout == "icons" else "À la une"
    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "La fin doit être postérieure au début de diffusion."})
        if self.placement == self.Placement.MODAL:
            if not (self.modal_lead or "").strip() and not self.image and not self.video:
                raise ValidationError("La modale requiert un message de campagne ou un visuel.")
            return
        if not self.image and not self.video:
            raise ValidationError("Ajoutez une image ou une vidéo pour cette section publicitaire.")

    def modal_slots_used(self):
        return Application.objects.filter(
            status=Application.Status.PUBLISHED,
            is_admin_added=False,
        ).count()

    def __str__(self): return self.title

class HomeSection(models.Model):
    """Rail de l'accueil : composé à la main, ou rempli par le classement."""

    class Kind(models.TextChoices):
        CURATED = "curated", "Choisie"
        RANKED = "ranked", "Automatique"

    slug = models.SlugField("identifiant", max_length=40, unique=True)
    title = models.CharField("titre", max_length=80)
    kind = models.CharField("type", max_length=12, choices=Kind.choices, default=Kind.CURATED)
    rank_key = models.CharField("classement", max_length=20, blank=True)
    order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("affichée", default=True)
    is_builtin = models.BooleanField("intégrée", default=False)

    class Meta:
        verbose_name = "section d'accueil"
        verbose_name_plural = "sections d'accueil"
        ordering = ["order", "title"]

    def __str__(self):
        return self.title


class ListingPlan(models.Model):
    """Offre d'abonnement choisie à la soumission. Les montants se règlent dans la console."""

    code = models.SlugField("code", max_length=20, unique=True)
    name = models.CharField("nom", max_length=40)
    pitch = models.CharField("accroche", max_length=240)
    audience = models.CharField("cible", max_length=180, blank=True)
    annual_price = models.PositiveIntegerField("tarif annuel (FCFA)", default=10000)
    monthly_price = models.PositiveIntegerField("tarif 3 mois (FCFA)", default=1500)
    month_price = models.PositiveIntegerField("tarif 1 mois (FCFA)", default=2000)
    monthly_enabled = models.BooleanField("proposer le paiement mensuel", default=False)
    app_limit = models.PositiveSmallIntegerField("applications incluses", default=1)
    perks = models.TextField("avantages", blank=True, help_text="Un avantage par ligne.")
    badge = models.CharField("badge", max_length=24, blank=True)
    highlighted = models.BooleanField("mise en avant", default=False)
    order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("proposée", default=True)

    class Meta:
        verbose_name = "offre d'abonnement"
        verbose_name_plural = "offres d'abonnement"
        ordering = ["order", "pk"]

    def __str__(self):
        return self.name

    def perk_lines(self):
        return [line.strip() for line in (self.perks or "").splitlines() if line.strip()]

    def annual_due(self, remaining_percent):
        ratio = max(10, min(100, int(remaining_percent or 100)))
        if ratio >= 100:
            return self.annual_price
        return max(1, self.annual_price * ratio // 100)

    def quarter_due(self):
        """Tarif des 3 mois, enregistré dans le champ du tarif court."""
        return max(1, int(self.monthly_price or 0))

    def month_due(self):
        """Tarif d'un mois, unique, par application."""
        return max(1, int(self.month_price or 2000))

    def quote(self, billing):
        """Montant, durée couverte (jours, mois offerts compris) et libellé."""
        key = (billing or "").strip().lower()
        if key in {"month", "mois"}:
            return self.month_due(), 30, "mois"
        if key in {"quarter", "3mois"}:
            return self.quarter_due(), 120, "3 mois"
        return max(1, int(self.annual_price or 0)), 425, "an"

    def whatsapp_text(self, app_name, price, url="", per="an"):
        link = f" {url}" if url else ""
        return (
            f"Bonjour, je souhaite l'offre {self.name} ({price} FCFA/{per}) "
            f"pour référencer « {app_name} » sur Gaboma Hub.{link}"
        )


class BoostOffer(models.Model):
    """Offre payante pour apparaître dans une ou deux sections."""

    class Code(models.TextChoices):
        VITRINE = "vitrine", "Notre Sélection et En ce moment"
        CUSTOM = "custom", "Section personnalisée"

    code = models.CharField("offre", max_length=12, choices=Code.choices)
    title = models.CharField("titre", max_length=80)
    price = models.PositiveIntegerField("prix FCFA", default=5000)
    days = models.PositiveSmallIntegerField("durée en jours", default=30)
    section = models.ForeignKey(HomeSection, null=True, blank=True, on_delete=models.CASCADE, related_name="offers", verbose_name="section")
    is_active = models.BooleanField("proposée", default=True)

    class Meta:
        verbose_name = "offre de visibilité"
        verbose_name_plural = "offres de visibilité"
        ordering = ["code", "title"]

    def __str__(self):
        return self.title


class SectionApp(models.Model):
    section = models.ForeignKey(HomeSection, on_delete=models.CASCADE, related_name="entries", verbose_name="section")
    application = models.ForeignKey("Application", on_delete=models.CASCADE, related_name="section_entries", verbose_name="application")
    order = models.PositiveSmallIntegerField("ordre", default=0)
    ends_at = models.DateTimeField("visible jusqu'au", null=True, blank=True)

    class Meta:
        verbose_name = "application en section"
        constraints = [models.UniqueConstraint(fields=["section", "application"], name="hub_section_app_once")]
        ordering = ["order", "pk"]

    def __str__(self):
        return f"{self.section} · {self.application}"


class BoostOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        SUCCESS = "success", "Confirmé"
        FAILED = "failed", "Échoué"
        CANCELLED = "cancelled", "Annulé"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    application = models.ForeignKey("Application", on_delete=models.CASCADE, related_name="boost_orders", verbose_name="application")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="payeur")
    offer = models.ForeignKey(BoostOffer, on_delete=models.PROTECT, related_name="orders", verbose_name="offre")
    amount = models.PositiveIntegerField("montant FCFA")
    reference = models.CharField(max_length=70, unique=True)
    status = models.CharField("état", max_length=12, choices=Status.choices, default=Status.PENDING)
    checkout_url = models.URLField(max_length=1000, blank=True)
    provider_transaction_id = models.CharField("identifiant Paiement Mobile", max_length=160, unique=True, null=True, blank=True)
    verified_at = models.DateTimeField("confirmation", null=True, blank=True)
    verification_message = models.CharField("dernier contrôle", max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "boost de visibilité"
        ordering = ["-created_at"]

    def __str__(self):
        return self.reference


class Category(models.Model):
    name = models.CharField("nom", max_length=60, unique=True)
    slug = models.SlugField(unique=True)
    image = models.ImageField("image", upload_to=editorial_image_path, blank=True)
    order = models.PositiveSmallIntegerField("ordre", default=0)
    class Meta:
        verbose_name = "catégorie"
        ordering = ["order", "name"]
    def __str__(self): return self.name

class CatalogueFilter(models.Model):
    ICONS = [("wallet", "Portefeuille"), ("user", "Personne"), ("sparkles", "Étoile filante"), ("shield", "Bouclier"), ("message", "Message"), ("grid", "Grille"), ("star", "Étoile"), ("heart", "Cœur"), ("search", "Recherche"), ("clock", "Horloge"), ("pin", "Lieu"), ("link", "Lien"), ("image", "Image"), ("mail", "Courrier")]
    TONES = [("mint", "Menthe"), ("blue", "Bleu"), ("gold", "Or"), ("ice", "Givre")]
    label = models.CharField("libellé", max_length=40)
    category = models.ForeignKey(Category, verbose_name="catégorie filtrée", on_delete=models.PROTECT, related_name="directory_filters")
    icon = models.CharField("icône", max_length=20, choices=ICONS, default="grid")
    image = models.ImageField("image ou icône", upload_to=editorial_image_path, blank=True, help_text="Optionnelle. JPG, PNG ou WebP. Remplace l'icône dessinée dans les filtres.")
    tone = models.CharField("teinte", max_length=12, choices=TONES, default="blue")
    order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("affichée sur l'accueil", default=True)
    class Meta:
        verbose_name = "filtre d'accueil"
        verbose_name_plural = "filtres d'accueil"
        ordering = ["order", "label"]
    def __str__(self): return self.label

class CatalogueSort(models.Model):
    """Ordre proposé dans la recherche du répertoire : nouveautés, notes, nom, popularité."""

    class Key(models.TextChoices):
        RECENT = "recent", "Nouveautés"
        RATING = "rating", "Mieux notées"
        NAME = "name", "Ordre alphabétique"
        POPULAR = "popular", "Les plus ouvertes"

    label = models.CharField("libellé", max_length=40)
    key = models.CharField("mode", max_length=20, choices=Key.choices, unique=True)
    hint = models.CharField("précision", max_length=80, blank=True)
    icon = models.CharField("icône", max_length=20, choices=CatalogueFilter.ICONS, default="sparkles")
    image = models.ImageField("image", upload_to=editorial_image_path, blank=True)
    order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("proposé dans la recherche", default=True)

    class Meta:
        verbose_name = "tri du catalogue"
        verbose_name_plural = "tris du catalogue"
        ordering = ["order", "label"]

    def __str__(self):
        return self.label

    @classmethod
    def active(cls):
        if not cls.objects.exists():
            seeds = (
                ("recent", "Les nouveautés", "Les dernières arrivées", "sparkles", 0),
                ("rating", "Les mieux notées", "Selon les avis", "star", 1),
            )
            for key, label, hint, icon, order in seeds:
                cls.objects.get_or_create(
                    key=key,
                    defaults={"label": label, "hint": hint, "icon": icon, "order": order, "is_active": True},
                )
        return cls.objects.filter(is_active=True).order_by("order", "pk")

class Application(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "À finaliser"
        REVIEW = "review", "En validation"
        PUBLISHED = "published", "Publiée"
        REJECTED = "rejected", "À corriger"
        ARCHIVED = "archived", "Archivée"
    class Color(models.TextChoices):
        WHITE = "white", "Blanc"
        SKY = "sage", "Bleu ciel"
        AZURE = "purple", "Bleu azur"
        BLUE = "blue", "Bleu profond"
        ORANGE = "sand", "Orange"
        INDIGO = "forest", "Bleu indigo"
    ICONS = [(x, x) for x in ["custom", "market", "chart", "fallaman", "cube", "pass", "event"]]
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField("nom de l'application", max_length=60)
    slug = models.SlugField(max_length=100, unique=True)
    category = models.ForeignKey(Category, verbose_name="catégorie", on_delete=models.PROTECT)
    description = models.CharField("description courte", max_length=240)
    about = models.TextField("présentation complète", max_length=6000, blank=True)
    creator_name = models.CharField("créateur ou équipe", max_length=100, blank=True)
    creator_city = models.CharField("ville du créateur", max_length=80, blank=True)
    logo = models.ImageField("logo", upload_to=application_image_path, blank=True)
    banner = models.ImageField("bannière", upload_to=application_image_path, blank=True)
    website_url = models.URLField("adresse web", max_length=500, blank=True, validators=[validate_application_url])
    color = models.CharField("couleur", max_length=12, choices=Color.choices, default=Color.WHITE)
    icon = models.CharField("icône", max_length=15, choices=ICONS, default="custom")
    is_premium = models.BooleanField("sélection Premium", default=False, help_text="Affiche l'application dans La sélection Premium sur l'accueil.")
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="submissions", verbose_name="déposant")
    is_admin_added = models.BooleanField("ajout gratuit par l'administration", default=False, editable=False)
    fee_amount = models.PositiveIntegerField("tarif de soumission en FCFA", default=2000, editable=False)
    plan_code = models.SlugField("offre choisie", max_length=20, blank=True)
    status = models.CharField("état", max_length=12, choices=Status.choices, default=Status.DRAFT)
    moderation_note = models.TextField("retour de modération", blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_applications", verbose_name="modérateur")
    reviewed_at = models.DateTimeField("date de décision", null=True, blank=True)
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    view_count = models.PositiveIntegerField("consultations", default=0)
    open_count = models.PositiveIntegerField("ouvertures", default=0)
    class Meta:
        verbose_name = "application"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="hub_app_status_created"),
            models.Index(fields=["status", "category", "created_at"], name="hub_app_status_cat_created"),
        ]
    def __str__(self): return self.name

    def subscription_badge(self, short=False):
        # Cartes : seuls Croissance et Ndoss portent un badge. Découverte reste sans marque.
        labels = {
            "decouverte": ("Découverte", ""),
            "croissance": ("Croissance", "Croissance"),
            "leader": ("Éditeur vérifié", "Ndoss"),
        }
        full, tiny = labels.get(self.plan_code or "", ("", ""))
        return tiny if short else full

    @property
    def subscription_mark(self):
        return self.subscription_badge(short=True)

    @property
    def is_boosted(self):
        """True tant qu'une mise en avant payée/offerte est encore active."""
        if hasattr(self, "is_boosted_flag"):
            return bool(self.is_boosted_flag)
        if not self.pk:
            return False
        return self.section_entries.filter(ends_at__gt=timezone.now()).exists()

    def plan_inclusions(self):
        return {
            "decouverte": [
                "1 application",
                "Fiche standard : logo, description et lien",
                "Classement habituel dans sa catégorie",
                "Nombre de vues de la fiche",
            ],
            "croissance": [
                "Jusqu'à 2 applications",
                "Fiche enrichie et possibilité de booster la visibilité de votre app",
                "2 boosts gratuits par mois",
                "Présence dans Applications pour vous",
                "Vues et clics vers l'application",
                "1 partage sur les réseaux de Gaboma Hub",
            ],
            "leader": [
                "Jusqu'à 5 applications",
                "Badge Éditeur vérifié",
                "Tête de liste dans sa catégorie et carrousel d'accueil",
                "Statistiques détaillées et rapport trimestriel",
                "Article, relais sur les réseaux et newsletter",
            ],
        }.get(self.plan_code or "", [])

    def free_boosts_used_this_month(self):
        if not self.pk:
            return 0
        now = timezone.now()
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return self.boost_orders.filter(amount=0, status=BoostOrder.Status.SUCCESS, created_at__gte=start).count()

    def free_boosts_left(self):
        if self.plan_code != "croissance":
            return 0
        return max(0, 2 - self.free_boosts_used_this_month())

    def get_absolute_url(self): return reverse("hub:detail", kwargs={"slug": self.slug})
    @property
    def initials(self): return self.name[:2].upper()
    @property
    def gallery_json(self):
        import json
        items = []
        if self.banner:
            items.append({"url": self.banner.url, "caption": self.name})
        for photo in self.photos.all():
            if photo.image:
                items.append({"url": photo.image.url, "caption": photo.caption or self.name})
        return json.dumps(items, ensure_ascii=False)
    @property
    def paid(self):
        return bool(self.pk and covering_payments(self.pk, self.fee_amount).exists())
    @property
    def coverage_until(self):
        if not self.pk:
            return None
        return covering_payments(self.pk, self.fee_amount).order_by("-valid_until").values_list("valid_until", flat=True).first()

    @property
    def fee_period_label(self):
        """Durée du tarif figé, d'après le dernier paiement confirmé correspondant."""
        if not self.pk:
            return ""
        days = (
            covering_payments(self.pk, self.fee_amount)
            .order_by("-valid_until")
            .values_list("term_days", flat=True)
            .first()
        )
        if not days:
            days = (
                self.payments.filter(status="success", amount=self.fee_amount)
                .order_by("-verified_at")
                .values_list("term_days", flat=True)
                .first()
            )
        days = int(days or 0)
        if days <= 0:
            return ""
        if days <= 35:
            return "mois"
        if days <= 150:
            return "3 mois"
        return "an"

    @property
    def can_publish(self): return self.is_admin_added or self.paid
    def clean(self):
        super().clean()
        if self.status == self.Status.PUBLISHED and not self.can_publish:
            raise ValidationError({"status": "Un paiement Paiement Mobile confirmé est requis pour une soumission utilisateur."})
        if not self.is_admin_added and not self.website_url:
            raise ValidationError({"website_url": "Renseignez une adresse web publique pour votre soumission."})
    def approve(self, reviewer):
        if not self.can_publish:
            raise ValidationError("Paiement non confirmé : publication impossible.")
        self.status = self.Status.PUBLISHED
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.moderation_note = ""
        self.full_clean()
        self.save(update_fields=["status", "reviewed_by", "reviewed_at", "moderation_note", "updated_at"])
    def publish_by_creator(self):
        if self.is_admin_added:
            raise ValidationError("Cette fiche a été ajoutée par l'administration.")
        if self.status == self.Status.ARCHIVED:
            raise ValidationError("Une fiche archivée ne peut pas être publiée depuis cet espace.")
        if self.status == self.Status.PUBLISHED:
            raise ValidationError("Cette application est déjà publiée.")
        if self.status == self.Status.REVIEW:
            raise ValidationError("Vos modifications sont en cours de validation par l'équipe Gaboma Hub.")
        if self.status not in (self.Status.DRAFT, self.Status.REJECTED):
            raise ValidationError("Cette fiche ne peut pas être confirmée.")
        if not self.paid:
            raise ValidationError("Confirmez d'abord le paiement de l'abonnement.")
        self.status = self.Status.PUBLISHED
        self.reviewed_by = None
        self.reviewed_at = timezone.now()
        self.moderation_note = ""
        self.full_clean()
        self.save(update_fields=["status", "reviewed_by", "reviewed_at", "moderation_note", "updated_at"])
        from hub.notices import notice_published
        notice_published(self)

class SubmissionNotice(models.Model):
    """Ancienne notification de publication — conservée pour historique, remplacée par AdminNotice."""
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="notices", verbose_name="application")
    created_at = models.DateTimeField("confirmée le", auto_now_add=True)
    seen_at = models.DateTimeField("lue le", null=True, blank=True)
    class Meta:
        ordering = ["-created_at"]
        verbose_name = "notification de publication"
        verbose_name_plural = "notifications de publication"
        indexes = [models.Index(fields=["seen_at", "created_at"], name="hub_notice_seen_created")]
    def __str__(self): return self.application.name


class AdminNotice(models.Model):
    class Kind(models.TextChoices):
        ACCOUNT = "account", "Nouveau compte"
        SUBMISSION = "submission", "Nouvelle soumission"
        REVIEW = "review", "Modifications à valider"
        PUBLISHED = "published", "Publication confirmée"
        PAYMENT_PENDING = "payment_pending", "Paiement en attente"
        PAYMENT_SUCCESS = "payment_success", "Paiement confirmé"
        PAYMENT_FAILED = "payment_failed", "Paiement échoué"
        BOOST = "boost", "Boost confirmé"

    kind = models.CharField("type", max_length=20, choices=Kind.choices, db_index=True)
    title = models.CharField("titre", max_length=160)
    message = models.CharField("détail", max_length=280, blank=True)
    link = models.CharField("lien console", max_length=240, blank=True)
    application = models.ForeignKey(
        "Application", null=True, blank=True, on_delete=models.CASCADE,
        related_name="admin_notices", verbose_name="application",
    )
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
        related_name="admin_notices", verbose_name="compte",
    )
    payment = models.ForeignKey(
        "Payment", null=True, blank=True, on_delete=models.CASCADE,
        related_name="admin_notices", verbose_name="paiement",
    )
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    seen_at = models.DateTimeField("lue le", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "notification admin"
        verbose_name_plural = "notifications admin"
        indexes = [
            models.Index(fields=["seen_at", "created_at"], name="hub_admin_notice_seen"),
            models.Index(fields=["kind", "created_at"], name="hub_admin_notice_kind"),
        ]

    def __str__(self):
        return self.title

    @property
    def is_unread(self):
        return self.seen_at is None


class ApplicationPhoto(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="photos", verbose_name="application")
    image = models.ImageField("capture ou visuel", upload_to=application_image_path)
    caption = models.CharField("légende", max_length=120, blank=True)
    order = models.PositiveSmallIntegerField("ordre", default=0)
    class Meta:
        ordering = ["order", "pk"]
        verbose_name = "capture d'application"
        verbose_name_plural = "captures d'application"
    def __str__(self):
        return self.caption or f"Capture {self.pk or ''} · {self.application.name}".strip()

class Review(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="reviews", verbose_name="application")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="auteur")
    rating = models.PositiveSmallIntegerField("note", validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField("avis", max_length=2000, blank=True)
    is_visible = models.BooleanField("visible", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        verbose_name = "avis"
        verbose_name_plural = "avis"
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["user", "application"], name="one_review_per_user_app"),
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="rating_between_one_five")]
        indexes = [models.Index(fields=["application", "is_visible"], name="hub_review_app_visible")]
    @property
    def stars(self): return "★" * self.rating + "☆" * (5 - self.rating)
    def __str__(self): return f"{self.application} · {self.rating}/5"

class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    application = models.ForeignKey(Application, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        verbose_name = "favori"
        constraints = [models.UniqueConstraint(fields=["user", "application"], name="unique_user_favorite")]

class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente de confirmation"
        SUCCESS = "success", "Confirmé"
        FAILED = "failed", "Échoué"
        CANCELLED = "cancelled", "Annulé"
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    application = models.ForeignKey(Application, on_delete=models.PROTECT, related_name="payments", verbose_name="application")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="payeur")
    reference = models.CharField(max_length=70, unique=True, editable=False)
    amount = models.PositiveIntegerField("montant FCFA")
    currency = models.CharField("devise", default="XAF", max_length=3)
    status = models.CharField("état", choices=Status.choices, default=Status.PENDING, max_length=12)
    provider_transaction_id = models.CharField("identifiant Paiement Mobile", max_length=160, unique=True, null=True, blank=True)
    manual_reference = models.CharField("référence du justificatif manuel", max_length=160, unique=True, null=True, blank=True)
    manual_note = models.TextField("motif de validation manuelle", blank=True)
    manual_confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="manually_confirmed_payments", verbose_name="validé manuellement par")
    checkout_url = models.URLField(max_length=1000, blank=True)
    verified_at = models.DateTimeField("confirmation serveur", null=True, blank=True)
    valid_until = models.DateTimeField("valable jusqu'au", null=True, blank=True)
    term_days = models.PositiveSmallIntegerField("durée couverte en jours", null=True, blank=True)
    verification_message = models.CharField("dernier contrôle", max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        verbose_name = "Paiement Mobile"
        verbose_name_plural = "Paiements mobiles"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["application"], condition=models.Q(status="pending"), name="one_pending_payment_per_app"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="positive_payment_amount"),
        ]
    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if self.status == self.Status.SUCCESS and self.verified_at and not self.valid_until:
            self.valid_until = self.verified_at + timedelta(days=self.term_days or SUBSCRIPTION_DAYS)
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"valid_until"}
        super().save(*args, **kwargs)

    @property
    def term_label(self):
        """Libellé de durée aligné sur les offres (1 mois, 3 mois, an)."""
        days = int(self.term_days or 0)
        if days <= 0:
            return ""
        if days <= 35:
            return "mois"
        if days <= 150:
            return "3 mois"
        return "an"

    def __str__(self): return f"{self.reference} · {self.amount} FCFA"


SUBSCRIPTION_DAYS = 365


def covering_payments(application_ref, amount_ref):
    return Payment.objects.filter(
        application=application_ref,
        status=Payment.Status.SUCCESS,
        amount=amount_ref,
        currency="XAF",
        verified_at__isnull=False,
        valid_until__gt=timezone.now(),
    )

class PaymentEvent(models.Model):
    received_at = models.DateTimeField(auto_now_add=True)
    reference = models.CharField(max_length=100, blank=True)
    signature_valid = models.BooleanField(default=False)
    result = models.CharField(max_length=120)
    class Meta:
        verbose_name = "notification de paiement"
        verbose_name_plural = "notifications de paiement"
        ordering = ["-received_at"]


class HubVisitor(models.Model):
    fingerprint = models.CharField(max_length=64, unique=True, editable=False)
    first_seen = models.DateTimeField(auto_now_add=True)
    class Meta:
        verbose_name = "visiteur anonyme"


class LoginEvent(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="login_events",
        verbose_name="compte",
    )
    created_at = models.DateTimeField("connecté le", default=timezone.now, db_index=True)
    ip_address = models.GenericIPAddressField("adresse", null=True, blank=True)

    class Meta:
        verbose_name = "connexion"
        verbose_name_plural = "connexions"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "created_at"], name="hub_login_user_created")]

    def __str__(self):
        return f"{self.user} · {self.created_at:%d/%m/%Y %H:%M}"


class AppDailyStat(models.Model):
    """Activité d'une application, jour par jour."""

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="daily_stats", verbose_name="application")
    day = models.DateField("jour")
    views = models.PositiveIntegerField("consultations", default=0)
    opens = models.PositiveIntegerField("ouvertures", default=0)
    favorites = models.PositiveIntegerField("favoris", default=0)
    reviews = models.PositiveIntegerField("avis", default=0)

    class Meta:
        verbose_name = "statistique quotidienne"
        verbose_name_plural = "statistiques quotidiennes"
        ordering = ["-day"]
        constraints = [models.UniqueConstraint(fields=["application", "day"], name="hub_daily_app_day")]
        indexes = [models.Index(fields=["day"], name="hub_daily_day")]

    def __str__(self):
        return f"{self.application} · {self.day:%d/%m/%Y}"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="utilisateur",
    )
    phone_number = models.CharField(
        "numéro de téléphone",
        max_length=20,
        unique=True,
        db_index=True,
        help_text="Format canonique E.164 (ex : +24174123456).",
    )
    photo = models.ImageField("photo de profil", upload_to=profile_photo_path, blank=True)
    created_at = models.DateTimeField("créé le", auto_now_add=True)
    updated_at = models.DateTimeField("mis à jour le", auto_now=True)

    class Meta:
        verbose_name = "profil utilisateur"
        verbose_name_plural = "profils utilisateurs"

    def clean(self):
        from .phones import normalize_phone_number
        self.phone_number = normalize_phone_number(self.phone_number)

    def save(self, *args, **kwargs):
        from .phones import normalize_phone_number
        if self.phone_number:
            self.phone_number = normalize_phone_number(self.phone_number)
        return super().save(*args, **kwargs)

    @property
    def formatted_phone(self):
        from .phones import format_phone_number
        return format_phone_number(self.phone_number)

    @property
    def whatsapp_href(self):
        from .phones import whatsapp_href
        return whatsapp_href(self.phone_number, "Bonjour, l'équipe Gaboma Hub vous contacte.")

    def __str__(self):
        return f"{self.user.get_username()} · {self.formatted_phone}"
