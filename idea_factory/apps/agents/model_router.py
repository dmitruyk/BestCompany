"""Pick an OpenAI model by workload without exceeding the configured ceiling."""
from __future__ import annotations

from apps.agents.openai_catalog import (
    OPENAI_MODEL_SPECS,
    TIER_DEFAULTS,
    WORKLOAD_TIER,
    get_model_spec,
)


def auto_route_enabled() -> bool:
    from apps.core.models import ServiceLLMConfig

    return bool(ServiceLLMConfig.load().openai_auto_route)


def route_openai_model(ceiling_model_id: str, workload: str) -> str:
    """
    Return a model at or below the configured ceiling for this workload.

    GPT-6 ceilings route across the GPT-6 ladder. Older ceilings stay on the
    configured model so accounts without newer models keep working.
    """
    ceiling_id = (ceiling_model_id or "").strip() or "gpt-4o-mini"
    if not auto_route_enabled():
        return ceiling_id

    ceiling = get_model_spec(ceiling_id)
    if ceiling is None:
        return ceiling_id
    if ceiling.family != "gpt-6":
        return ceiling.model_id

    target_tier = WORKLOAD_TIER.get(workload, "quality")
    preferred_id = TIER_DEFAULTS.get(target_tier, ceiling_id)
    preferred = get_model_spec(preferred_id)
    if preferred and preferred.rank <= ceiling.rank:
        return preferred.model_id

    affordable = [
        spec
        for spec in OPENAI_MODEL_SPECS
        if spec.family == "gpt-6" and spec.rank <= ceiling.rank
    ]
    if not affordable:
        return ceiling.model_id
    tier_matches = [s for s in affordable if s.tier == target_tier]
    pool = tier_matches or affordable
    return max(pool, key=lambda s: s.rank).model_id


def model_tier_for(model_id: str) -> str:
    spec = get_model_spec(model_id)
    return spec.tier if spec else ""
