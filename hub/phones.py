import re
from django.core.exceptions import ValidationError

# 8 chiffres d'abonné, premier chiffre 1 à 7 (plan de numérotation du Gabon).
GABON_SUBSCRIBER_RE = re.compile(r"^([1-7]\d{7})$")
# 9 chiffres nationaux, avec le 0 initial : 0XX XX XX XX.
GABON_NATIONAL_RE = re.compile(r"^(0[1-7]\d{7})$")

PHONE_HINT = (
    "Format (+241) 0XX XX XX XX. "
    "Avec l'indicatif : +241 puis 8 chiffres (ex. +241 74 12 34 56). "
    "Sans indicatif : 9 chiffres (ex. 074 12 34 56)."
)


def normalize_phone_number(raw: str) -> str:
    """Ramène un numéro gabonais à la clé unique « +241 » + 8 chiffres.

    Deux saisies sont acceptées :
      - « +241 74 12 34 56 » (indicatif, puis exactement 8 chiffres)
      - « 074 12 34 56 » (exactement 9 chiffres, sans indicatif)
    """
    value = (raw or "").strip()
    if not value:
        raise ValidationError("Veuillez renseigner votre numéro de téléphone.")

    cleaned = re.sub(r"[\s.\-()]+", "", value)
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]

    if not re.fullmatch(r"\+?\d+", cleaned):
        raise ValidationError(PHONE_HINT)

    if cleaned.startswith("+"):
        if not cleaned.startswith("+241"):
            raise ValidationError("Seul un numéro gabonais est accepté. " + PHONE_HINT)
        match = GABON_SUBSCRIBER_RE.fullmatch(cleaned[4:])
        if not match:
            raise ValidationError(PHONE_HINT)
        return f"+241{match.group(1)}"

    if cleaned.startswith("241") and len(cleaned) == 11:
        match = GABON_SUBSCRIBER_RE.fullmatch(cleaned[3:])
        if match:
            return f"+241{match.group(1)}"

    match = GABON_NATIONAL_RE.fullmatch(cleaned)
    if match:
        return f"+241{match.group(1)[1:]}"

    raise ValidationError(PHONE_HINT)


def whatsapp_href(raw: str, text: str = "") -> str:
    """Lien wa.me. Un 0 initial gabonais devient l'indicatif 241."""
    from urllib.parse import quote

    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0"):
        digits = "241" + digits[1:]
    if not digits:
        return ""
    url = f"https://wa.me/{digits}"
    if text:
        url += "?text=" + quote(text)
    return url


def format_phone_number(canonical: str) -> str:
    """Formate « +24174123456 » en « (+241) 074 12 34 56 »."""
    value = (canonical or "").strip()
    if value.startswith("+241") and len(value) == 12 and value[4:].isdigit():
        local = value[4:]
        return f"(+241) 0{local[0:2]} {local[2:4]} {local[4:6]} {local[6:8]}"
    return value
