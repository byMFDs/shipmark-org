"""Перевіряє добровільно вказану публічну контактну адресу."""
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.utils.translation import gettext_lazy as _

MAX_LENGTH = 200
web_address = URLValidator(schemes=["http", "https"])


# Нормалізує схему та відхиляє неоднозначні адреси й заголовки mailto.
def clean_contact(value):
    value = (value or "").strip(" ")
    if not value:
        return ""
    if len(value) > MAX_LENGTH:
        raise ValidationError(_("The address is too long (200 characters at most)."), code="too_long")
    try:
        if any(ch.isspace() or not ch.isprintable() for ch in value) or "\\" in value:
            raise ValueError
        parts = urlsplit(value)
        if parts.scheme == "mailto":
            if any(ch in value[7:] for ch in "?#%/\\,") or parts.netloc:
                raise ValueError
            validate_email(parts.path)
            return f"mailto:{parts.path}"
        if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc:
            raise ValueError
        web_address(value)
        if parts.port == 0:
            raise ValueError
        return parts.geturl()
    except (ValueError, ValidationError) as exc:
        raise ValidationError(_("Enter a valid mailto:, http:// or https:// address."), code="invalid") from exc


# Застосовує ті самі правила під час перевірки моделі.
def validate_contact(value):
    clean_contact(value)


# Повертає перевірену адресу навіть для записів, змінених поза формою.
def public_contact(user):
    try:
        return clean_contact(user.contact_url)
    except ValidationError:
        return ""
