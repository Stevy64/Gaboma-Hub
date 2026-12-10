from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe
register = template.Library()

@register.filter
def fcfa(value):
    return f"{int(value):,}".replace(",", "\u202f") + " FCFA"

@register.filter
def compact_int(value):
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        number = 0
    return f"{number:,}".replace(",", "\u202f")

def _short_unit(number, unit):
    scaled = number / unit
    if scaled >= 10 or scaled == int(scaled):
        return str(int(scaled))
    return f"{scaled:.1f}".replace(".", ",")

@register.filter
def short_count(value):
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        number = 0
    sign = "-" if number < 0 else ""
    number = abs(number)
    if number < 1000:
        return f"{sign}{number}"
    if number < 1_000_000:
        return f"{sign}{_short_unit(number, 1000)}K"
    if number < 1_000_000_000:
        return f"{sign}{_short_unit(number, 1_000_000)}M"
    return f"{sign}{_short_unit(number, 1_000_000_000)}B"

# Tracés locaux partagés : aucun script ni téléchargement d'icônes externe.
ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
    "user": '<circle cx="12" cy="8" r="3.5"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m3 7 9 6 9-6"/>',
    "phone": '<path d="M7 3h4l1 4-2 1a12 12 0 0 0 6 6l1-2 4 1v4a2 2 0 0 1-2 2A16 16 0 0 1 5 5a2 2 0 0 1 2-2Z"/>',
    "whatsapp": '<path d="M20 11.5A8.5 8.5 0 0 1 7.2 18L4 19.5l1.4-3.2A8.5 8.5 0 1 1 20 11.5Z"/><path d="M10 9.2h2l.5 2-1 .5a6 6 0 0 0 3 3l.5-1 2 .5v2a1 1 0 0 1-1 1 8 8 0 0 1-7-7 1 1 0 0 1 1-1Z"/>',
    "download": '<path d="M12 4v10m0 0 4-4m-4 4-4-4M5 19h14"/>',
    "link": '<path d="m10 13 4-4m-6 7-1 1a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0m2 0 1-1a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0" transform="translate(1 1)"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="8" cy="8" r="1.5"/><path d="m3 17 5-5 4 4 4-6 5 7"/>',
    "text": '<path d="M4 5h16M4 10h16M4 15h12M4 20h8"/>',
    "pin": '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 0 1 14 0Z"/><circle cx="12" cy="10" r="2"/>',
    "palette": '<circle cx="8" cy="9" r=".7"/><circle cx="12" cy="6" r=".7"/><circle cx="16" cy="9" r=".7"/><path d="M12 3a9 9 0 1 0 0 18h2a2 2 0 0 0 1-4c-2-1-1-3 1-3h2a3 3 0 0 0 3-3 9 9 0 0 0-9-8Z"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "shield": '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z"/><path d="m8 12 3 3 5-6"/>',
    "heart": '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z"/>',
    "stats": '<path d="M4 19V5M4 19h16"/><path d="M8 16v-4M12 16V8M16 16v-7"/>',
    "star": '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3l-5.6 2.9 1.1-6.2L3 9.6l6.2-.9Z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "arrow": '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    "back": '<path d="M19 12H5m6-6-6 6 6 6"/>',
    "external": '<path d="M7 17 17 7M7 7h10v10"/>',
    "chevron-left": '<path d="m15 5-7 7 7 7"/>',
    "chevron-right": '<path d="m9 5 7 7-7 7"/>',
    "chevron-down": '<path d="m5 9 7 7 7-7"/>',
    "logout": '<path d="M9 4H5v16h4m1-8h11m-4-4 4 4-4 4"/>',
    "power": '<path d="M12 3v8"/><path d="M8.1 5.6a6.8 6.8 0 1 0 7.8 0"/>',
    "login": '<path d="M15 4h4v16h-4M3 12h11m-4-4 4 4-4 4"/>',
    "refresh": '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 12-1l2 6M4 12l2 6a7 7 0 0 0 12-1"/>',
    "wallet": '<path d="M19 7V4H6a3 3 0 0 0 0 6h15v10H6a3 3 0 0 1-3-3V7m18 6h-5v4h5"/>',
    "cash": '<rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.2"/><path d="M6 8.5c.9.7 1.5 1.8 1.5 3.5s-.6 2.8-1.5 3.5M18 8.5c-.9.7-1.5 1.8-1.5 3.5s.6 2.8 1.5 3.5"/>',
    "edit": '<path d="m15 4 5 5M4 20l5-1L21 7a2 2 0 0 0-5-4L4 15Z"/>',
    "message": '<path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2Z"/><path d="M7 9h10M7 13h6"/>',
    "trash": '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
    "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "filter": '<path d="M3 5h18M6 12h12M10 19h4"/>',
    "sparkles": '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "search": '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><polygon points="15.8 8.2 13.8 13.8 8.2 15.8 10.2 10.2 15.8 8.2"/>',
    "bell": '<path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16Z"/><path d="M10 19a2 2 0 0 0 4 0"/>',
    "rocket": '<path d="M4.5 16.5c-1.5 1.5-2 4.5-2 4.5s3-.5 4.5-2a2.1 2.1 0 0 0-2.5-2.5Z"/><path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2Z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>',
}

@register.simple_tag
def ui_icon(name):
    return format_html('<svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{}</svg>', mark_safe(ICONS.get(name, ICONS["grid"])))

MODEL_ICONS = {
    "Application": "grid",
    "Category": "filter",
    "Favorite": "heart",
    "Payment": "wallet",
    "PaymentEvent": "clock",
    "Review": "star",
    "HubAppearance": "palette",
    "CatalogueFilter": "filter",
    "Advertisement": "image",
    "HubVisitor": "eye",
    "User": "user",
    "Group": "shield",
}

@register.simple_tag
def model_icon(object_name):
    return ui_icon(MODEL_ICONS.get(object_name, "chevron-right"))

@register.simple_tag
def field_icon(name):
    mapping = {"username": "user", "email": "mail", "phone_number": "whatsapp", "name": "grid", "category": "grid", "creator_name": "user", "creator_city": "pin", "description": "text", "about": "text", "website_url": "link", "logo": "image", "banner": "image", "showcase": "image", "color": "palette", "confirmation": "shield", "comment": "message", "rating": "star"}
    return ui_icon("lock" if "password" in name else mapping.get(name, "text"))


@register.filter
def payment_label(value):
    return str(value).replace("SingPay", "Paiement Mobile").replace("SINGPAY", "PAIEMENT MOBILE")


@register.filter
def compact_count(value):
    """Compact lower bound, never round up to an unreached threshold."""
    number = max(0, int(value or 0))
    for divisor, suffix in ((1000000000, 'Md'), (1000000, 'M'), (1000, 'k')):
        if number >= divisor:
            tenths = number * 10 // divisor
            whole, decimal = divmod(tenths, 10)
            label = str(whole) + (',' + str(decimal) if decimal else '')
            return label + ' ' + suffix + '+'
    return str(number) + '+'
