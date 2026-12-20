"""Google Calendar integration settings for company owners."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from django.utils.translation import gettext as _

from apps.core.forms import GoogleCalendarSettingsForm
from apps.core.google_calendar import (
    build_oauth_authorization_url,
    clear_google_calendar_credentials,
    portal_calendar_display_name,
    remove_all_owner_google_events,
    default_reminder_minutes,
    exchange_code_for_tokens,
    is_google_calendar_configured,
    profile_has_google_credentials,
    save_tokens_to_profile,
    sync_all_owner_calendar_actions,
)
from apps.core.models import UserProfile


def _get_profile(user) -> UserProfile:
    profile, _created = UserProfile.objects.get_or_create(user=user)
    return profile


@login_required
@require_http_methods(["GET", "POST"])
def google_calendar_settings(request: HttpRequest) -> HttpResponse:
    """Connect Google Calendar and configure reminders for scheduled company actions."""
    profile = _get_profile(request.user)
    configured = is_google_calendar_configured()
    connected = profile_has_google_credentials(profile)

    if request.method == "POST":
        form = GoogleCalendarSettingsForm(request.POST, instance=profile)
        if form.is_valid():
            saved = form.save(commit=False)
            if not connected:
                saved.google_calendar_sync_enabled = False
            enabling_sync = (
                saved.google_calendar_sync_enabled
                and connected
                and not profile.google_calendar_sync_enabled
            )
            saved.save()
            if enabling_sync:
                bulk = sync_all_owner_calendar_actions(request.user)
                messages.success(request, _("Google Calendar preferences saved."))
                if bulk.synced or bulk.failed:
                    _message_bulk_sync_result(request, bulk)
            else:
                messages.success(request, _("Google Calendar preferences saved."))
            return redirect("google_calendar_settings")
    else:
        if not profile.google_calendar_reminder_minutes:
            profile.google_calendar_reminder_minutes = ",".join(
                str(m) for m in default_reminder_minutes()
            )
        form = GoogleCalendarSettingsForm(instance=profile)

    return render(
        request,
        "web/google_calendar_settings.html",
        {
            "form": form,
            "configured": configured,
            "connected": connected,
            "connected_at": profile.google_calendar_connected_at,
            "default_reminders": default_reminder_minutes(),
            "sync_enabled": profile.google_calendar_sync_enabled,
            "remove_events_on_disconnect": profile.google_calendar_remove_events_on_disconnect,
            "portal_calendar_name": portal_calendar_display_name(),
            "calendar_id_display": (profile.google_calendar_id or "").strip()
            or f"Auto ({portal_calendar_display_name()})",
        },
    )


@login_required
@require_http_methods(["GET"])
def google_calendar_connect(request: HttpRequest) -> HttpResponse:
    if not is_google_calendar_configured():
        messages.error(
            request,
            _(
                "Google Calendar is not configured on this server. Ask an administrator to set "
                "GOOGLE_CALENDAR_CLIENT_ID and GOOGLE_CALENDAR_CLIENT_SECRET."
            ),
        )
        return redirect("google_calendar_settings")
    return redirect(build_oauth_authorization_url(request))


@login_required
@require_http_methods(["GET"])
def google_calendar_callback(request: HttpRequest) -> HttpResponse:
    error = request.GET.get("error")
    if error:
        messages.error(
            request,
            _("Google sign-in was cancelled or failed: %(error)s") % {"error": error},
        )
        return redirect("google_calendar_settings")

    code = request.GET.get("code", "").strip()
    if not code:
        messages.error(request, _("No authorization code received from Google."))
        return redirect("google_calendar_settings")

    try:
        token_payload = exchange_code_for_tokens(request, code)
    except Exception:
        messages.error(
            request,
            _("Could not complete Google sign-in. Check server credentials and redirect URI."),
        )
        return redirect("google_calendar_settings")

    profile = _get_profile(request.user)
    save_tokens_to_profile(profile, token_payload)
    messages.success(
        request,
        _(
            "Google Calendar connected. New and updated company calendar actions will sync "
            "to your calendar with reminders."
        ),
    )
    bulk = sync_all_owner_calendar_actions(request.user)
    if bulk.synced or bulk.failed:
        _message_bulk_sync_result(request, bulk)
    return redirect("google_calendar_settings")


def _message_bulk_sync_result(request: HttpRequest, bulk) -> None:
    if bulk.synced and bulk.failed:
        messages.warning(
            request,
            _(
                "Synced %(synced)s calendar action(s) to Google; "
                "%(failed)s could not be synced. Check server logs."
            )
            % {"synced": bulk.synced, "failed": bulk.failed},
        )
    elif bulk.synced:
        messages.success(
            request,
            _("Synced %(synced)s existing calendar action(s) to Google Calendar.")
            % {"synced": bulk.synced},
        )
    elif bulk.failed:
        messages.error(
            request,
            _("Could not sync calendar actions to Google. Check server logs and your connection."),
        )
    else:
        messages.info(request, _("No calendar actions to sync for your companies."))


@login_required
@require_POST
def google_calendar_sync_existing(request: HttpRequest) -> HttpResponse:
    """Manually push all existing company calendar actions to Google Calendar."""
    profile = _get_profile(request.user)
    if not is_google_calendar_configured():
        messages.error(
            request,
            _("Google Calendar is not configured on this server."),
        )
        return redirect("google_calendar_settings")
    if not profile_has_google_credentials(profile):
        messages.error(request, _("Connect Google Calendar before syncing events."))
        return redirect("google_calendar_settings")
    if not profile.google_calendar_sync_enabled:
        messages.error(
            request,
            _("Enable sync on this page before syncing existing events."),
        )
        return redirect("google_calendar_settings")

    bulk = sync_all_owner_calendar_actions(request.user)
    _message_bulk_sync_result(request, bulk)
    return redirect("google_calendar_settings")


@login_required
@require_POST
def google_calendar_disconnect(request: HttpRequest) -> HttpResponse:
    profile = _get_profile(request.user)
    if (
        profile.google_calendar_remove_events_on_disconnect
        and profile_has_google_credentials(profile)
    ):
        bulk = remove_all_owner_google_events(request.user)
        clear_google_calendar_credentials(profile)
        if bulk.synced and bulk.failed:
            messages.warning(
                request,
                _(
                    "Google Calendar disconnected. Removed %(synced)s synced event(s) "
                    "from Google; %(failed)s could not be deleted."
                )
                % {"synced": bulk.synced, "failed": bulk.failed},
            )
        elif bulk.synced:
            messages.success(
                request,
                _(
                    "Google Calendar disconnected and %(synced)s synced event(s) "
                    "removed from Google."
                )
                % {"synced": bulk.synced},
            )
        elif bulk.failed:
            messages.warning(
                request,
                _(
                    "Google Calendar disconnected, but some synced events could not be "
                    "removed from Google. Delete them manually if needed."
                ),
            )
        else:
            messages.success(request, _("Google Calendar disconnected."))
    else:
        clear_google_calendar_credentials(profile)
        messages.success(
            request,
            _("Google Calendar disconnected. Synced events were left on your Google Calendar."),
        )
    return redirect("google_calendar_settings")
