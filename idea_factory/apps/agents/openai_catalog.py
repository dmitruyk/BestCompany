"""OpenAI chat models available to Idea Factory, with type and list prices.

Prices are USD per 1M tokens (standard, short context) from OpenAI's public
pricing as of December 2026. Specialized image, audio, cyber, and life-science
models are excluded because this app uses text agents.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class OpenAIModelSpec:
    """One selectable OpenAI chat model."""

    model_id: str
    label: str
    family: str
    tier: str
    model_type: str
    input_usd_per_million: Decimal
    output_usd_per_million: Decimal
    rank: int
    deprecated: bool = False
    supports_temperature: bool = True


# rank: higher = more capable / more expensive within the routing ladder
OPENAI_MODEL_SPECS: tuple[OpenAIModelSpec, ...] = (
    OpenAIModelSpec(
        "gpt-6-luna",
        "gpt-6-luna (economy, high volume)",
        "gpt-6",
        "economy",
        "efficient",
        Decimal("0.10"),
        Decimal("0.50"),
        10,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.6-luna",
        "gpt-5.6-luna (cost-sensitive)",
        "gpt-5.6",
        "economy",
        "efficient",
        Decimal("0.20"),
        Decimal("1.20"),
        12,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.4-mini",
        "gpt-5.4-mini (mini / subagents)",
        "gpt-5.4",
        "economy",
        "mini",
        Decimal("0.75"),
        Decimal("4.50"),
        20,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-4o-mini",
        "gpt-4o-mini (deprecated, still selectable)",
        "gpt-4o",
        "economy",
        "mini",
        Decimal("0.15"),
        Decimal("0.60"),
        18,
        deprecated=True,
    ),
    OpenAIModelSpec(
        "gpt-4.1-mini",
        "gpt-4.1-mini (deprecated, still selectable)",
        "gpt-4.1",
        "economy",
        "mini",
        Decimal("0.40"),
        Decimal("1.60"),
        19,
        deprecated=True,
    ),
    OpenAIModelSpec(
        "gpt-6.1-terra",
        "gpt-6.1-terra (balanced speed and quality)",
        "gpt-6",
        "balanced",
        "balanced",
        Decimal("1.00"),
        Decimal("5.00"),
        40,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.6-terra",
        "gpt-5.6-terra (balanced)",
        "gpt-5.6",
        "balanced",
        "balanced",
        Decimal("2.00"),
        Decimal("12.00"),
        42,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.4",
        "gpt-5.4 (professional work)",
        "gpt-5.4",
        "balanced",
        "general",
        Decimal("2.50"),
        Decimal("15.00"),
        44,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-4o",
        "gpt-4o (deprecated, still selectable)",
        "gpt-4o",
        "balanced",
        "general",
        Decimal("2.50"),
        Decimal("10.00"),
        38,
        deprecated=True,
    ),
    OpenAIModelSpec(
        "gpt-4.1",
        "gpt-4.1 (deprecated, still selectable)",
        "gpt-4.1",
        "balanced",
        "general",
        Decimal("2.00"),
        Decimal("8.00"),
        39,
        deprecated=True,
    ),
    OpenAIModelSpec(
        "gpt-5.2",
        "gpt-5.2 (previous flagship)",
        "gpt-5.2",
        "quality",
        "reasoning",
        Decimal("1.75"),
        Decimal("14.00"),
        50,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-6.2-sol",
        "gpt-6.2-sol (everyday agents and coding)",
        "gpt-6",
        "quality",
        "agentic",
        Decimal("2.00"),
        Decimal("10.00"),
        60,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.6-sol",
        "gpt-5.6-sol (complex professional work)",
        "gpt-5.6",
        "quality",
        "agentic",
        Decimal("5.00"),
        Decimal("30.00"),
        62,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.5",
        "gpt-5.5 (coding and professional work)",
        "gpt-5.5",
        "quality",
        "reasoning",
        Decimal("5.00"),
        Decimal("30.00"),
        58,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-6.3-astra",
        "gpt-6.3-astra (flagship, hardest tasks)",
        "gpt-6",
        "flagship",
        "flagship",
        Decimal("8.00"),
        Decimal("40.00"),
        80,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.5-pro",
        "gpt-5.5-pro (highest precision, high cost)",
        "gpt-5.5",
        "flagship",
        "pro",
        Decimal("30.00"),
        Decimal("180.00"),
        90,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.4-pro",
        "gpt-5.4-pro (high precision, high cost)",
        "gpt-5.4",
        "flagship",
        "pro",
        Decimal("30.00"),
        Decimal("180.00"),
        88,
        supports_temperature=False,
    ),
    OpenAIModelSpec(
        "gpt-5.2-pro",
        "gpt-5.2-pro (previous pro)",
        "gpt-5.2",
        "flagship",
        "pro",
        Decimal("21.00"),
        Decimal("168.00"),
        86,
        supports_temperature=False,
    ),
)

OPENAI_MODELS_BY_ID = {spec.model_id: spec for spec in OPENAI_MODEL_SPECS}

OPENAI_MODELS = [(spec.model_id, spec.label) for spec in OPENAI_MODEL_SPECS]

# Preferred model per tier when routing down from a ceiling.
TIER_DEFAULTS = {
    "economy": "gpt-6-luna",
    "balanced": "gpt-6.1-terra",
    "quality": "gpt-6.2-sol",
    "flagship": "gpt-6.3-astra",
}

WORKLOAD_TIER = {
    "route": "economy",
    "classify": "economy",
    "assistant": "balanced",
    "contribution": "balanced",
    "task_simple": "balanced",
    "task_execution": "quality",
    "synthesis": "quality",
    "analytics_report": "quality",
    "planning": "quality",
    "director": "quality",
    "hard_reasoning": "flagship",
}


def get_model_spec(model_id: str | None) -> OpenAIModelSpec | None:
    if not model_id:
        return None
    return OPENAI_MODELS_BY_ID.get(model_id.strip())


def openai_chat_params(model_id: str, max_tokens: int = 4096) -> dict:
    """Chat Completions params that the selected OpenAI model accepts."""
    spec = get_model_spec(model_id)
    params: dict = {}
    if spec is not None and not spec.supports_temperature:
        params["max_completion_tokens"] = max_tokens
        return params
    params["max_tokens"] = max_tokens
    params["temperature"] = 0.7
    return params


def estimate_cost_usd(
    model_id: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> Decimal:
    """Estimate USD cost from token counts. Unknown models return 0."""
    spec = get_model_spec(model_id)
    if spec is None:
        return Decimal("0")
    inp = Decimal(input_tokens or 0)
    out = Decimal(output_tokens or 0)
    million = Decimal("1000000")
    cost = (inp * spec.input_usd_per_million + out * spec.output_usd_per_million) / million
    return cost.quantize(Decimal("0.000001"))
