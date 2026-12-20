"""English / Ukrainian UI language switching."""
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import translation

from apps.agents.schemas import ChatResponse
from apps.core.i18n import (
    activate_user_language,
    normalize_language_code,
    response_language_instruction,
)
from apps.core.models import UserProfile
from apps.ideas.company_assistant_runner import run_company_assistant_response


def test_normalize_language_code_maps_ukrainian_and_english() -> None:
    assert normalize_language_code("uk") == "uk"
    assert normalize_language_code("uk-UA") == "uk"
    assert normalize_language_code("en-us") == "en"
    assert normalize_language_code("fr") == "en"


def test_response_language_instruction_follows_ukrainian() -> None:
    assert "Ukrainian" in response_language_instruction("uk")
    assert "English" in response_language_instruction("en")


@pytest.mark.django_db
def test_activate_user_language_uses_profile(user) -> None:
    profile, _created = UserProfile.objects.get_or_create(user=user)
    profile.preferred_language = "uk"
    profile.save(update_fields=["preferred_language", "updated_at"])
    assert activate_user_language(user) == "uk"


@pytest.mark.django_db
def test_assistant_prompt_asks_for_ukrainian_when_profile_is_uk(company, user) -> None:
    profile, _created = UserProfile.objects.get_or_create(user=user)
    profile.preferred_language = "uk"
    profile.save(update_fields=["preferred_language", "updated_at"])
    mock_out = ChatResponse(response="Готово.")
    with patch(
        "apps.ideas.company_assistant_runner.validate_llm_settings", return_value=None
    ), patch(
        "apps.ideas.company_assistant_runner.get_model_for_assistant", return_value="mock"
    ), patch(
        "apps.ideas.company_assistant_runner.execute_assistant_tools", return_value="data"
    ), patch(
        "apps.ideas.company_assistant_runner._run_structured_output_direct",
        return_value=(mock_out, {}),
    ) as mock_run:
        run_company_assistant_response(company, user, "Який статус?")
    system_prompt = mock_run.call_args[0][2]
    assert "Ukrainian" in system_prompt


@pytest.mark.django_db
def test_login_page_defaults_to_english(client) -> None:
    response = client.get(reverse("app_login"))
    assert response.status_code == 200
    assert b"Sign in" in response.content
    assert b"EN" in response.content
    assert b"UK" in response.content


@pytest.mark.django_db
def test_language_switch_renders_ukrainian_login(client) -> None:
    response = client.post(
        reverse("set_language"),
        {"language": "uk", "next": reverse("app_login")},
    )
    assert response.status_code == 302
    login_page = client.get(reverse("app_login"))
    assert login_page.status_code == 200
    assert "Увійти".encode() in login_page.content
    assert b'lang="uk"' in login_page.content


@pytest.mark.django_db
def test_authenticated_language_switch_persists_on_profile(client, user) -> None:
    UserProfile.objects.get_or_create(user=user)
    client.force_login(user)
    response = client.post(
        reverse("set_language"),
        {"language": "uk", "next": reverse("home")},
    )
    assert response.status_code == 302
    user.profile.refresh_from_db()
    assert user.profile.preferred_language == "uk"

    home = client.get(reverse("home"))
    assert home.status_code == 200
    assert "Запити на ідеї".encode() in home.content


@pytest.mark.django_db
def test_saved_profile_language_applies_without_cookie(client, user) -> None:
    profile, _created = UserProfile.objects.get_or_create(user=user)
    profile.preferred_language = "uk"
    profile.save(update_fields=["preferred_language", "updated_at"])
    client.force_login(user)
    home = client.get(reverse("home"))
    assert home.status_code == 200
    assert b'lang="uk"' in home.content


@pytest.mark.django_db
def test_unsupported_language_is_ignored(client) -> None:
    response = client.post(
        reverse("set_language"),
        {"language": "de", "next": reverse("app_login")},
    )
    assert response.status_code == 302
    login_page = client.get(reverse("app_login"))
    assert b"Sign in" in login_page.content
    with translation.override("en"):
        assert translation.gettext("Sign in") == "Sign in"
