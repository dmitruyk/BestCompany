"""Switch the UI language and remember it for the signed-in user."""
from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import check_for_language
from django.views.decorators.http import require_POST
from django.views.i18n import set_language as django_set_language

from apps.core.i18n import is_supported_language, persist_user_language


@require_POST
def set_language(request: HttpRequest) -> HttpResponse:
    """Set the language cookie and persist the choice on the user profile."""
    language = request.POST.get("language", "")
    if not is_supported_language(language) or not check_for_language(language):
        next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/"
        if not url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            next_url = "/"
        return HttpResponseRedirect(next_url)

    persist_user_language(request.user, language)
    return django_set_language(request)
