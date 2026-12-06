from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError

from .models import UserProfile
from .phones import normalize_phone_number


class PhoneOrUsernameBackend(ModelBackend):
    """Autorise la connexion par nom d'utilisateur ou numéro de téléphone normalisé."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        UserModel = get_user_model()
        identifier = (username or kwargs.get(UserModel.USERNAME_FIELD) or "").strip()
        if not identifier or password is None:
            return None
        # L'e-mail n'est plus un identifiant de connexion : le téléphone (ou le nom d'utilisateur) fait foi.
        if "@" in identifier:
            UserModel().set_password(password)
            return None

        user = None
        # 1. Recherche par nom d'utilisateur (exact puis insensible à la casse)
        user = UserModel._default_manager.filter(username=identifier).first()
        if user is None:
            matches = list(UserModel._default_manager.filter(username__iexact=identifier)[:2])
            if len(matches) == 1:
                user = matches[0]

        # 2. Recherche par numéro de téléphone normalisé (E.164)
        if user is None:
            try:
                canonical = normalize_phone_number(identifier)
            except ValidationError:
                canonical = ""
            if canonical:
                profile = UserProfile.objects.select_related("user").filter(phone_number=canonical).first()
                if profile is not None:
                    user = profile.user

        if user is None:
            UserModel().set_password(password)
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
