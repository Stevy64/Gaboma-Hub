from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from .models import Application, Review, UserProfile
from .images import ApplicationImagesMixin, PublicImageField
from .phones import normalize_phone_number

class SignupForm(UserCreationForm):
    phone_number = forms.CharField(
        label="Numéro WhatsApp",
        max_length=24,
        widget=forms.TextInput(attrs={
            "type": "tel",
            "inputmode": "tel",
            "autocomplete": "tel",
            "placeholder": "074 12 34 56",
            "aria-describedby": "phone-format-hint",
        }),
        help_text="Votre numéro WhatsApp, pour créer le compte et être contacté. (+241) 0XX XX XX XX — avec +241, saisissez 8 chiffres (ex. +241 74 12 34 56). Sans indicatif, saisissez 9 chiffres (ex. 074 12 34 56).",
    )
    accept_terms = forms.BooleanField(label="J'accepte les conditions générales d'utilisation.")
    class Meta:
        model = User
        fields = ["username", "phone_number", "password1", "password2"]
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("username", "password1", "password2"):
            self.fields[name].help_text = ""
        self.fields["password2"].label = "Confirmation"
    def clean_username(self):
        username = super().clean_username().strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ce nom d'utilisateur est déjà utilisé.")
        try:
            as_phone = normalize_phone_number(username)
        except ValidationError:
            as_phone = ""
        if as_phone and UserProfile.objects.filter(phone_number=as_phone).exists():
            raise forms.ValidationError("Ce numéro est déjà associé à un autre compte.")
        return username
    def clean_phone_number(self):
        phone = normalize_phone_number(self.cleaned_data.get("phone_number", ""))
        if UserProfile.objects.filter(phone_number=phone).exists():
            raise forms.ValidationError("Ce numéro de téléphone est déjà associé à un compte. Connectez-vous avec ce numéro.")
        return phone
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = ""
        phone = self.cleaned_data["phone_number"]
        if not commit:
            return user
        try:
            with transaction.atomic():
                user.save()
                UserProfile.objects.update_or_create(user=user, defaults={"phone_number": phone})
        except IntegrityError as exc:
            raise forms.ValidationError("Ce numéro de téléphone est déjà utilisé.") from exc
        return user

class ProfilePhotoForm(forms.ModelForm):
    photo = PublicImageField(
        label="Photo de profil",
        required=True,
        help_text="JPG, PNG ou WebP · 5 Mo maximum.",
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp", "data-profile-photo": "1"}),
    )
    class Meta:
        model = UserProfile
        fields = ["photo"]

class ApplicationForm(ApplicationImagesMixin, forms.ModelForm):
    logo = ApplicationImagesMixin.logo
    banner = ApplicationImagesMixin.banner
    confirmation = forms.BooleanField(label="Je suis autorisé à présenter cette application, la fiche est exacte, et j'accepte les conditions d'utilisation.")
    class Meta:
        model = Application
        fields = ["name", "category", "creator_name", "creator_city", "description", "about", "website_url", "logo", "banner", "color"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "website_url": forms.URLInput(attrs={"placeholder": "https://", "inputmode": "url", "autocapitalize": "off", "spellcheck": "false"})}
    def clean_website_url(self):
        url = self.cleaned_data.get("website_url", "").strip()
        if not url: raise forms.ValidationError("L'adresse de l'application est obligatoire.")
        return url
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["logo"].required = not bool(self.instance.logo)
        self.fields["banner"].required = not bool(self.instance.banner)
        self.fields["creator_name"].required = True
        self.fields["category"].empty_label = "Choisir une catégorie"
        self.fields["about"].widget = forms.Textarea(attrs={"rows": 5, "placeholder": "À quoi sert votre app ? À qui s'adresse-t-elle ?"})

class StarRating(forms.RadioSelect):
    option_template_name = "hub/widgets/star_option.html"

class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(label="Votre note", coerce=int, choices=[(i, f"{i} sur 5") for i in range(1, 6)], widget=StarRating)
    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 4, "placeholder": "Qu'avez-vous aimé ? Que pourrait-on améliorer ?", "maxlength": 2000})}
