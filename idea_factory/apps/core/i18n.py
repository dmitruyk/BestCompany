"""Language codes and helpers for English / Ukrainian UI switching."""
from __future__ import annotations

from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext as _

SUPPORTED_LANGUAGE_CODES = frozenset({"en", "uk"})
DEFAULT_LANGUAGE_CODE = "en"


def normalize_language_code(value: str | None) -> str:
    """Return a supported language code, defaulting to English."""
    if not value:
        return DEFAULT_LANGUAGE_CODE
    code = value.strip().lower().replace("_", "-")
    if code.startswith("uk"):
        return "uk"
    if code.startswith("en"):
        return "en"
    return DEFAULT_LANGUAGE_CODE


def is_supported_language(value: str | None) -> bool:
    if not value:
        return False
    prefix = value.strip().lower().replace("_", "-").split("-")[0]
    return prefix in SUPPORTED_LANGUAGE_CODES


def language_from_request(request) -> str:
    """Resolve the active UI language from the request."""
    cookie_name = getattr(settings, "LANGUAGE_COOKIE_NAME", "django_language")
    cookie_lang = request.COOKIES.get(cookie_name)
    if cookie_lang:
        return normalize_language_code(cookie_lang)
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return language_for_user(user)
    return normalize_language_code(getattr(request, "LANGUAGE_CODE", None) or translation.get_language())


def persist_user_language(user, language_code: str) -> None:
    """Save the chosen language on the authenticated user's profile."""
    if user is None or not getattr(user, "is_authenticated", False):
        return
    from apps.core.models import UserProfile

    profile, _created = UserProfile.objects.get_or_create(user=user)
    normalized = normalize_language_code(language_code)
    if profile.preferred_language == normalized:
        user.profile = profile
        return
    profile.preferred_language = normalized
    profile.save(update_fields=["preferred_language", "updated_at"])
    user.profile = profile


def language_for_user(user) -> str:
    """Language used for background agent replies for a company owner."""
    if user is None or not getattr(user, "pk", None):
        return DEFAULT_LANGUAGE_CODE
    from apps.core.models import UserProfile

    preferred = (
        UserProfile.objects.filter(user_id=user.pk)
        .values_list("preferred_language", flat=True)
        .first()
    )
    return normalize_language_code(preferred)


def activate_user_language(user) -> str:
    """Activate gettext for a user outside a request, such as a subprocess."""
    code = language_for_user(user)
    translation.activate(code)
    return code


def response_language_instruction(language_code: str | None = None) -> str:
    """Instruction appended to interactive agent prompts."""
    code = normalize_language_code(language_code or translation.get_language())
    if code == "uk":
        return (
            "Write the entire reply in Ukrainian. Keep product names, URLs, "
            "and metric identifiers unchanged."
        )
    return (
        "Write the entire reply in English. Keep product names, URLs, "
        "and metric identifiers unchanged."
    )


def language_choices():
    return (
        ("en", _("English")),
        ("uk", _("Ukrainian")),
    )
