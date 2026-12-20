"""Tests for OpenAI catalog cost estimates and workload routing."""
from decimal import Decimal

import pytest

from apps.agents.model_router import route_openai_model
from apps.agents.openai_catalog import estimate_cost_usd, get_model_spec, openai_chat_params
from apps.core.models import ServiceLLMConfig


def test_estimate_cost_usd_for_luna() -> None:
    cost = estimate_cost_usd("gpt-6-luna", 1_000_000, 1_000_000)
    assert cost == Decimal("0.600000")


def test_unknown_model_cost_is_zero() -> None:
    assert estimate_cost_usd("not-a-model", 100, 100) == Decimal("0")


def test_catalog_has_flagship_and_economy() -> None:
    assert get_model_spec("gpt-6.3-astra").tier == "flagship"
    assert get_model_spec("gpt-6-luna").tier == "economy"


def test_gpt6_luna_uses_max_completion_tokens() -> None:
    params = openai_chat_params("gpt-6-luna")
    assert params == {"max_completion_tokens": 4096}
    assert "max_tokens" not in params
    assert "temperature" not in params


def test_legacy_openai_model_keeps_max_tokens() -> None:
    params = openai_chat_params("gpt-4o-mini")
    assert params["max_tokens"] == 4096
    assert params["temperature"] == 0.7
    assert "max_completion_tokens" not in params


@pytest.mark.django_db
def test_route_stays_on_legacy_ceiling() -> None:
    cfg = ServiceLLMConfig.load()
    cfg.openai_auto_route = True
    cfg.save()
    assert route_openai_model("gpt-4o-mini", "hard_reasoning") == "gpt-4o-mini"


@pytest.mark.django_db
def test_route_gpt6_ceiling_by_workload() -> None:
    cfg = ServiceLLMConfig.load()
    cfg.openai_auto_route = True
    cfg.save()
    assert route_openai_model("gpt-6.3-astra", "route") == "gpt-6-luna"
    assert route_openai_model("gpt-6.3-astra", "contribution") == "gpt-6.1-terra"
    assert route_openai_model("gpt-6.3-astra", "synthesis") == "gpt-6.2-sol"
    assert route_openai_model("gpt-6.3-astra", "hard_reasoning") == "gpt-6.3-astra"
    assert route_openai_model("gpt-6-luna", "hard_reasoning") == "gpt-6-luna"


@pytest.mark.django_db
def test_route_disabled_keeps_ceiling() -> None:
    cfg = ServiceLLMConfig.load()
    cfg.openai_auto_route = False
    cfg.save()
    assert route_openai_model("gpt-6.3-astra", "route") == "gpt-6.3-astra"
