from .models import Advertisement, CatalogueFilter, CatalogueSort, HubAppearance
from .seo import page_metadata
from .visitors import CAMPAIGN_SKIN, campaign_already_seen

def hub_context(request):
    sections = {
        "password_reset": ("Votre compte", "Récupérer l'accès"),
        "password_reset_done": ("Votre compte", "Récupérer l'accès"),
        "password_reset_confirm": ("Votre compte", "Nouveau mot de passe"),
        "password_reset_complete": ("Votre compte", "Accès rétabli"),
        "password_change": ("Votre compte", "Mot de passe"),
        "password_change_done": ("Votre compte", "Mot de passe"),
        "dashboard": ("Espace créateur", "Vue d'ensemble"),
        "submit": ("Espace créateur", "Présenter une application"),
        "edit": ("Espace créateur", "Modifier la fiche"),
        "submission": ("Espace créateur", "Suivi de publication"),
        "detail": ("Le répertoire", "Application"),
        "review": ("La communauté", "Votre avis"),
        "payment-return": ("Espace créateur", "Suivi du paiement"),
    }
    name = getattr(request.resolver_match, "url_name", "")
    appearance = getattr(request, "hub_appearance", None) or HubAppearance.current()
    filters = CatalogueFilter.objects.filter(is_active=True).select_related("category").order_by("order", "label")
    path = request.path or "/"
    campaign_modal = None
    if not path.startswith("/admin/"):
        campaign_modal = (
            Advertisement.live()
            .filter(placement=Advertisement.Placement.MODAL)
            .order_by("order", "pk")
            .first()
        )
        if campaign_modal and campaign_already_seen(request, campaign_modal.pk, CAMPAIGN_SKIN):
            campaign_modal = None
    return {
        "appearance": appearance,
        "submission_fee": appearance.submission_fee,
        "page_section": sections.get(name),
        "directory_filters": filters,
        "catalogue_sorts": CatalogueSort.active(),
        "campaign_modal": campaign_modal,
        "campaign_skin": CAMPAIGN_SKIN,
        **page_metadata(request, appearance),
    }
