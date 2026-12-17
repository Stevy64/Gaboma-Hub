"""Formulaires de la console. Les images passent par le réencodage public."""

from __future__ import annotations

from django import forms
from django.contrib.auth import get_user_model

from hub.forms import MultipleImageInput, ShowcaseField
from hub.images import PublicImageField
from hub.models import Advertisement, Application, ApplicationPhoto, CatalogueFilter, CatalogueSort, Category, HubAppearance, ListingPlan


def dress(form: forms.BaseForm) -> None:
    """Pose une classe commune, sans toucher aux cases à cocher."""
    for field in form.fields.values():
        if isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
            continue
        field.widget.attrs.setdefault("class", "control")


class Dressed:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        dress(self)


class HubSettingsForm(Dressed, forms.ModelForm):
    logo = PublicImageField(
        label="Logo",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    android_app = forms.FileField(
        label="Application Android (APK)",
        required=False,
        widget=forms.FileInput(attrs={"accept": ".apk,application/vnd.android.package-archive"}),
    )
    ios_app = forms.FileField(
        label="Application Apple (IPA)",
        required=False,
        widget=forms.FileInput(attrs={"accept": ".ipa"}),
    )

    class Meta:
        model = HubAppearance
        fields = [
            "logo", "site_name", "hero_badge", "hero_title", "hero_subtitle", "hero_description", "territory_line",
            "footer_lead", "footer_colophon", "support_email", "support_phone", "whatsapp_number",
            "android_app", "play_store_url", "ios_app", "app_store_url",
            "showcase_enabled", "discovery_enabled",
        ]

    def _native_file(self, upload, extension, label):
        if not upload:
            return upload
        name = (getattr(upload, "name", "") or "").lower()
        if not name.endswith(extension):
            raise forms.ValidationError(f"Déposez un fichier {label} ({extension}).")
        size = getattr(upload, "size", 0) or 0
        if size > 80 * 1024 * 1024:
            raise forms.ValidationError("Le fichier doit peser au maximum 80 Mo.")
        return upload

    def clean_android_app(self):
        return self._native_file(self.cleaned_data.get("android_app"), ".apk", "Android")

    def clean_ios_app(self):
        return self._native_file(self.cleaned_data.get("ios_app"), ".ipa", "Apple")

    def save(self, commit=True):
        # Un champ fichier vide ne doit pas effacer le fichier déjà en place.
        keep = {}
        if self.instance.pk:
            for field in ("logo", "android_app", "ios_app"):
                if not self.files.get(field):
                    keep[field] = (
                        HubAppearance.objects.filter(pk=self.instance.pk).values_list(field, flat=True).first() or ""
                    )
        saved = super().save(commit=False)
        for field, value in keep.items():
            if value:
                setattr(saved, field, value)
        if commit:
            saved.save()
        return saved


class FeeForm(Dressed, forms.Form):
    submission_fee = forms.IntegerField(min_value=1, max_value=1_000_000, label="Abonnement annuel (FCFA)")


class PioneerForm(Dressed, forms.Form):
    pioneer_enabled = forms.BooleanField(required=False, label="Offre Pionniers")
    pioneer_slots = forms.IntegerField(min_value=0, max_value=100, label="Places")
    pioneer_percent = forms.IntegerField(min_value=0, max_value=90, label="Réduction (%)")


class ListingPlanForm(Dressed, forms.ModelForm):
    class Meta:
        model = ListingPlan
        fields = [
            "name", "pitch", "audience", "annual_price", "monthly_price", "month_price",
            "app_limit", "perks", "badge", "highlighted", "is_active",
        ]
        widgets = {
            "pitch": forms.Textarea(attrs={"rows": 2}),
            "perks": forms.Textarea(attrs={"rows": 4}),
        }


class CategoryForm(Dressed, forms.Form):
    name = forms.CharField(max_length=60, label="Nom de la catégorie")
    order = forms.IntegerField(min_value=0, max_value=999, required=False, label="Ordre")
    image = PublicImageField(
        label="Image",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )


class AdForm(Dressed, forms.ModelForm):
    image = PublicImageField(
        label="Visuel",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    video = forms.FileField(
        label="Vidéo",
        required=False,
        widget=forms.FileInput(attrs={"accept": "video/mp4,video/webm"}),
    )

    class Meta:
        model = Advertisement
        fields = [
            "title", "sponsor", "section_title", "placement", "target_url",
            "modal_lead", "modal_quota", "modal_deadline",
            "image", "video", "is_active", "order",
        ]
        widgets = {
            "modal_lead": forms.Textarea(attrs={"rows": 3}),
            "modal_deadline": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["order"].required = False
        self.fields["placement"].help_text = "Choisissez « Affiche exceptionnelle » pour le popup de promotion à l'accueil."
        self.fields["sponsor"].label = "Accroche"
        self.fields["sponsor"].help_text = "Petite ligne au-dessus du titre (ex. Campagne créateurs)."
        self.fields["section_title"].label = "Avantage mis en avant"
        self.fields["section_title"].help_text = "Pour le popup : un atout clé. Pour le catalogue : titre de section."
        self.fields["modal_lead"].label = "Message principal du popup"
        self.fields["modal_quota"].label = "Objectif de places"
        self.fields["modal_deadline"].label = "Date limite du popup"
        self.fields["modal_deadline"].input_formats = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"]
        self.fields["target_url"].label = "Lien du bouton"
        self.fields["target_url"].help_text = "Vide = bouton vers « Soumettre une app »."
        if not self.is_bound and not self.instance.pk:
            self.fields["is_active"].initial = True

    def clean_order(self):
        return self.cleaned_data.get("order") or 0

    def clean(self):
        cleaned = super().clean()
        video = self.files.get("video")
        if video is not None and getattr(video, "size", 0) > 20 * 1024 * 1024:
            self.add_error("video", "La vidéo doit peser au maximum 20 Mo.")
        if video is not None:
            suffix = (getattr(video, "name", "") or "").rsplit(".", 1)[-1].lower()
            if suffix not in {"mp4", "webm"}:
                self.add_error("video", "Utilisez une vidéo MP4 ou WebM.")
        return cleaned

    def save(self, commit=True):
        previous = self._kept_files()
        saved = super().save(commit=False)
        for key, value in previous.items():
            setattr(saved, key, value)
        if commit:
            saved.save()
        return saved

    def _kept_files(self) -> dict[str, str]:
        if not self.instance.pk:
            return {}
        row = Advertisement.objects.filter(pk=self.instance.pk).values("image", "video").first() or {}
        kept = {}
        for key in ("image", "video"):
            if not self.files.get(key) and row.get(key):
                kept[key] = row[key]
        return kept


class FilterForm(Dressed, forms.ModelForm):
    category = forms.ModelChoiceField(queryset=Category.objects.order_by("name"), empty_label="Choisir une catégorie", label="Catégorie")
    image = PublicImageField(
        label="Image",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )

    class Meta:
        model = CatalogueFilter
        fields = ["label", "category", "icon", "tone", "image", "order", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["order"].required = False

    def clean_order(self):
        return self.cleaned_data.get("order") or 0

    def save(self, commit=True):
        previous = ""
        if self.instance.pk and not self.files.get("image"):
            previous = CatalogueFilter.objects.filter(pk=self.instance.pk).values_list("image", flat=True).first() or ""
        saved = super().save(commit=False)
        if previous:
            saved.image = previous
        if commit:
            saved.save()
        return saved


class ColorChoiceMixin:
    """Oui ouvre le choix de couleur. Non enregistre le blanc."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        color = getattr(self.instance, "color", "") or ""
        custom = bool(getattr(self.instance, "pk", None) and color and color != Application.Color.WHITE)
        self.fields["use_color"] = forms.ChoiceField(
            label="Couleurs",
            choices=(("yes", "Oui"), ("no", "Non")),
            widget=forms.RadioSelect,
            initial="yes" if custom else "no",
        )
        if not custom:
            self.fields["color"].initial = Application.Color.WHITE

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("use_color") != "yes":
            cleaned["color"] = Application.Color.WHITE
        return cleaned


class ApplicationCreateForm(ColorChoiceMixin, Dressed, forms.ModelForm):
    """Nouvelle fiche offerte par l'administration. Le slug vide est généré ensuite."""

    slug = forms.SlugField(required=False, label="Adresse publique")
    logo = PublicImageField(
        label="Logo",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    banner = PublicImageField(
        label="Bannière",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    showcase = ShowcaseField(
        label="Captures",
        required=False,
        help_text="Images de présentation de l'application. JPG, PNG ou WebP · 5 Mo maximum chacune.",
        widget=MultipleImageInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    status = forms.ChoiceField(
        label="Publication",
        choices=[
            (Application.Status.PUBLISHED, "Publier tout de suite"),
            (Application.Status.DRAFT, "Garder en brouillon"),
        ],
        initial=Application.Status.PUBLISHED,
    )

    class Meta:
        model = Application
        fields = [
            "name", "slug", "category", "description", "about", "creator_name", "creator_city",
            "website_url", "color", "is_premium", "logo", "banner", "status",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "about": forms.Textarea(attrs={"rows": 4}),
        }

    def clean(self):
        # La validation du modèle exige ce drapeau avant d'accepter une publication.
        self.instance.is_admin_added = True
        cleaned = super().clean()
        slug = (cleaned.get("slug") or "").strip()
        if not slug and cleaned.get("name"):
            from hub.console.actions import _unique_slug
            cleaned["slug"] = _unique_slug(cleaned["name"])
        return cleaned


class AssignForm(Dressed, forms.Form):
    """Transfert d'une fiche vers un créateur."""

    owner = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        label="Créateur",
        empty_label="Choisir un compte",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        User = get_user_model()
        self.fields["owner"].queryset = User.objects.filter(is_active=True).order_by("username")


class AssignPlanForm(Dressed, forms.Form):
    """Choix d'offre + durée + confirmation de règlement depuis la console."""

    plan = forms.ModelChoiceField(
        queryset=ListingPlan.objects.none(),
        label="Offre",
        empty_label="Choisir une offre",
    )
    billing = forms.ChoiceField(
        label="Durée",
        choices=(
            ("month", "1 mois"),
            ("quarter", "3 mois"),
            ("year", "Annuel"),
        ),
        initial="quarter",
    )
    receipt = forms.CharField(label="Référence du reçu", max_length=160)
    note = forms.CharField(label="Motif", max_length=2000, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from hub.models import ListingPlan
        self.fields["plan"].queryset = ListingPlan.objects.filter(is_active=True).order_by("order", "pk")


class PhotoForm(Dressed, forms.ModelForm):
    image = PublicImageField(
        label="Capture",
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )

    class Meta:
        model = ApplicationPhoto
        fields = ["image", "caption"]


class ApplicationEditForm(ColorChoiceMixin, Dressed, forms.ModelForm):
    """Fiche éditable sans toucher au tarif figé, au slug ni à l'état de modération."""

    logo = PublicImageField(
        label="Logo",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    banner = PublicImageField(
        label="Bannière",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )
    plan_code = forms.ChoiceField(label="Offre", required=False)

    class Meta:
        model = Application
        fields = [
            "name", "category", "description", "about", "creator_name", "creator_city",
            "website_url", "color", "plan_code", "is_premium", "logo", "banner",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "about": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from hub.models import ListingPlan
        choices = [("", "Aucune")]
        codes = set()
        for plan in ListingPlan.objects.filter(is_active=True):
            choices.append((plan.code, plan.name))
            codes.add(plan.code)
        current = (self.instance.plan_code or "") if self.instance is not None else ""
        if current and current not in codes:
            choices.append((current, current))
        self.fields["plan_code"].choices = choices

    def save(self, commit=True):
        previous = {}
        if self.instance.pk:
            row = Application.objects.filter(pk=self.instance.pk).values("logo", "banner").first() or {}
            for key in ("logo", "banner"):
                if not self.files.get(key) and row.get(key):
                    previous[key] = row[key]
        saved = super().save(commit=False)
        for key, value in previous.items():
            setattr(saved, key, value)
        if commit:
            saved.save()
        return saved


class AccountForm(Dressed, forms.Form):
    username = forms.CharField(max_length=150, label="Identifiant")
    first_name = forms.CharField(max_length=150, required=False, label="Prénom")
    last_name = forms.CharField(max_length=150, required=False, label="Nom")
    email = forms.EmailField(required=False, label="E-mail")
    phone = forms.CharField(
        max_length=32,
        required=False,
        label="WhatsApp",
        widget=forms.TextInput(attrs={"placeholder": "074 12 34 56", "inputmode": "tel"}),
    )
    password = forms.CharField(
        required=False,
        label="Mot de passe",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    is_staff = forms.BooleanField(required=False, label="Membre de l'équipe")
    is_active = forms.BooleanField(required=False, label="Compte actif")


class SortForm(Dressed, forms.ModelForm):
    image = PublicImageField(
        label="Image",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )

    class Meta:
        model = CatalogueSort
        fields = ["label", "key", "hint", "icon", "image", "order", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["order"].required = False
        self.fields["hint"].required = False

    def clean_order(self):
        return self.cleaned_data.get("order") or 0

    def clean_key(self):
        key = self.cleaned_data["key"]
        taken = CatalogueSort.objects.filter(key=key)
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError("Ce mode de tri est déjà utilisé.")
        return key

    def save(self, commit=True):
        previous = ""
        if self.instance.pk and not self.files.get("image"):
            previous = CatalogueSort.objects.filter(pk=self.instance.pk).values_list("image", flat=True).first() or ""
        saved = super().save(commit=False)
        if previous:
            saved.image = previous
        if commit:
            saved.save()
        return saved


class NoteForm(Dressed, forms.Form):
    note = forms.CharField(label="Motif", required=False, max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))


class ManualPayForm(Dressed, forms.Form):
    receipt = forms.CharField(label="Référence du reçu", max_length=160)
    amount = forms.IntegerField(label="Montant reçu (FCFA)", min_value=1)
    note = forms.CharField(label="Motif", max_length=2000, widget=forms.Textarea(attrs={"rows": 2}))
