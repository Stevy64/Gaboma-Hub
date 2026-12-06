from io import BytesIO
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont
from hub.models import Advertisement, Application, CatalogueFilter, Category

PREMIUM_SLUGS = {"fallaman", "gab-event", "zanalyze", "mbolo-pay", "lambarene-sante", "gabomapass"}

ADS = [
    ("Airtel Money", "Airtel", "Le choix des partenaires", "discovery", 0, (226, 6, 19), (92, 92), "AM", "https://www.airtel.ga"),
    ("Moov Money", "Moov Africa", "Le choix des partenaires", "discovery", 1, (0, 153, 68), (92, 92), "MM", "https://www.moov-africa.ga"),
    ("MTN MoMo", "MTN", "Le choix des partenaires", "discovery", 2, (255, 204, 0), (92, 92), "MT", "https://www.mtn.ga"),
    ("BGFI Mobile", "BGFI Bank", "Le choix des partenaires", "discovery", 3, (0, 82, 147), (92, 92), "BG", "https://www.bgfi.com"),
    ("UBA Gabon", "UBA", "Le choix des partenaires", "discovery", 4, (204, 0, 0), (92, 92), "UB", "https://www.ubagroup.com"),
    ("TotalEnergies", "TotalEnergies", "Le choix des partenaires", "discovery", 5, (219, 37, 26), (92, 92), "TE", ""),
    ("Canal+ Gabon", "Canal+", "En ce moment", "hero", 0, (18, 18, 18), (640, 360), "CANAL+", "https://www.canalplus.com"),
    ("GAB Telecom", "Gabon Télécom", "En ce moment", "hero", 1, (0, 90, 170), (640, 360), "GABON TELECOM", "https://www.gabontelecom.ga"),
    ("TV+", "TV+", "En ce moment", "hero", 2, (232, 74, 39), (640, 360), "TV+", ""),
    ("Jumia Market", "Jumia", "À découvrir aussi", "catalogue", 0, (246, 146, 30), (640, 360), "JUMIA", "https://www.jumia.ga"),
    ("Glovo Libreville", "Glovo", "À découvrir aussi", "catalogue", 1, (0, 201, 167), (640, 360), "GLOVO", "https://glovoapp.com"),
]

FILTER_COLORS = {
    "Commerce": (19, 147, 103),
    "Services": (40, 118, 201),
    "Découvertes": (194, 139, 78),
    "Administration": (22, 48, 86),
}


def _font(size):
    for name in ("arial.ttf", "segoeui.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_visual(size, color, mark):
    image = Image.new("RGB", size, color)
    draw = ImageDraw.Draw(image)
    width, height = size
    overlay = (0, 0, 0) if sum(color) > 420 else (255, 255, 255)
    draw.ellipse((-40, -40, width * 0.55, height * 0.7), fill=tuple(min(255, c + 28) for c in color))
    font = _font(22 if width < 200 else 36)
    bbox = draw.textbbox((0, 0), mark, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((width - tw) / 2, (height - th) / 2 - 4), mark, fill=overlay, font=font)
    buffer = BytesIO()
    image.save(buffer, format="WEBP", quality=86)
    return ContentFile(buffer.getvalue(), name="seed.webp")


class Command(BaseCommand):
    help = "Initialise le catalogue sans créer de compte ni modifier des fiches existantes."
    def handle(self, *args, **options):
        entries = [
            ("gabomamarket", "GabomaMarket", "Commerce", "commerce", "Votre espace GabomaMarket, à retrouver en un instant.", "", "sage", "market"),
            ("zanalyze", "Zanalyze", "Analyses sportives", "analyses", "Retrouvez les analyses de matchs et suivez vos compétitions.", "https://gabomazone.pythonanywhere.com", "purple", "chart"),
            ("fallaman", "Fallaman", "Services & talents", "services", "Trouvez quelqu'un. Trouvez du travail. La mise en relation au Gabon.", "https://fallaman.gabomazone.com", "blue", "fallaman"),
            ("gabomazone-saas", "Gabomazone SaaS", "Gestion & SaaS", "saas", "Un accès direct à votre espace Gabomazone SaaS.", "", "sand", "cube"),
            ("gabomapass", "GabomaPass", "Accès & services", "acces", "Votre application GabomaPass, toujours à portée de main.", "", "forest", "pass"),
            ("gab-event", "Gab Event", "Événements", "evenements", "Créez vos invitations et gérez vos événements en toute simplicité.", "https://steevy64.pythonanywhere.com", "sand", "event"),
            ("owendo-marche", "Owendo Marché", "Commerce", "commerce", "Commandez au marché d'Owendo et faites-vous livrer en ville.", "https://example.com/owendo", "sand", "market"),
            ("mbolo-pay", "Mbolo Pay", "Commerce", "commerce", "Payez vos courses et transferts du quotidien en quelques taps.", "https://example.com/mbolo", "sage", "cube"),
            ("libreville-go", "Libreville Go", "Services & talents", "services", "Réservez un trajet, un livreur ou un coup de main près de chez vous.", "https://example.com/lgo", "blue", "fallaman"),
            ("port-gentil-jobs", "Port-Gentil Jobs", "Services & talents", "services", "Les offres d'emploi du Grand Libreville au Port-Gentil.", "https://example.com/pgjobs", "forest", "custom"),
            ("loango-guide", "Loango Guide", "Découvertes", "decouvertes", "Parcs, plages et lodges : les sorties à ne pas manquer.", "https://example.com/loango", "purple", "event"),
            ("akanda-maps", "Akanda Maps", "Découvertes", "decouvertes", "Itinéraires, marées et points d'intérêt autour d'Akanda.", "https://example.com/akanda", "sage", "custom"),
            ("nyanga-waves", "Nyanga Waves", "Découvertes", "decouvertes", "Surf, pirogues et météo côtière pour le sud du Gabon.", "", "blue", "chart"),
            ("mairie-connect", "Mairie Connect", "Administration", "administration", "Rendez-vous, actes et démarches de votre mairie, sans file d'attente.", "https://example.com/mairie", "forest", "pass"),
            ("impots-faciles", "Impôts Faciles", "Administration", "administration", "Suivez vos déclarations et reçus fiscaux depuis le téléphone.", "", "purple", "cube"),
            ("stade-plus", "Stade Plus", "Analyses sportives", "analyses", "Scores, compositions et replays des clubs gabonais.", "https://example.com/stade", "sand", "chart"),
            ("invitation-plus", "Invitation Plus", "Événements", "evenements", "Faire-part, RSVP et plan de table pour les fêtes de famille.", "https://example.com/invitation", "sage", "event"),
            ("okoume-docs", "Okoumé Docs", "Gestion & SaaS", "saas", "Factures, stocks et relances pour les TPE de Libreville.", "", "blue", "cube"),
            ("lambarene-sante", "Lambaréné Santé", "Accès & services", "acces", "Trouvez un cabinet, un horaire de garde ou une pharmacie ouverte.", "https://example.com/sante", "forest", "pass"),
        ]
        added = 0
        for index, (slug, name, label, category_slug, description, url, color, icon) in enumerate(entries):
            category, _ = Category.objects.get_or_create(slug=category_slug, defaults={"name": label, "order": index})
            _, created = Application.objects.get_or_create(slug=slug, defaults={"name": name, "category": category, "description": description,
                "website_url": url, "color": color, "icon": icon, "is_admin_added": True, "status": Application.Status.PUBLISHED,
                "is_premium": slug in PREMIUM_SLUGS})
            added += int(created)
        Application.objects.filter(slug__in=PREMIUM_SLUGS).update(is_premium=True)
        Category.objects.get_or_create(slug="productivite", defaults={"name": "Productivité", "order": 6})
        Category.objects.get_or_create(slug="autres", defaults={"name": "Autres applications", "order": 7})
        ads_added = 0
        for title, sponsor, section, placement, order, color, size, mark, url in ADS:
            existing = Advertisement.objects.filter(title=title).first()
            if existing:
                if url and not existing.target_url:
                    existing.target_url = url
                    existing.save(update_fields=["target_url"])
                continue
            ad = Advertisement(title=title, sponsor=sponsor, section_title=section, placement=placement, order=order, is_active=True, target_url=url)
            ad.image.save(f"{title.lower().replace(' ', '-')}.webp", make_visual(size, color, mark), save=False)
            ad.save()
            ads_added += 1
        for filt in CatalogueFilter.objects.filter(image=""):
            color = FILTER_COLORS.get(filt.label, (22, 48, 86))
            filt.image.save(f"filtre-{filt.pk}.webp", make_visual((128, 128), color, filt.label[:2].upper()), save=False)
            filt.save(update_fields=["image"])
        self.stdout.write(self.style.SUCCESS(
            f"Catalogue prêt : {added} nouvelle(s) application(s), {ads_added} publicité(s). Aucun compte par défaut créé."
        ))
