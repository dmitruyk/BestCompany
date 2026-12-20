"""OpenAI quota detection and pipeline fallback."""
from unittest.mock import patch

import pytest

from apps.agents.llm_errors import (
    OPENAI_QUOTA_USER_MESSAGE,
    is_openai_quota_exhausted,
    user_facing_pipeline_error,
)
from apps.agents.schemas import (
    CritiqueOutput,
    EstimateOutput,
    EvaluatorOutput,
    ExecutorOutput,
    IdeaSetOutput,
    IdeaItem,
    InternetExplorerOutput,
    OverviewOutput,
)
from apps.ideas.models import AgentRun, IdeaRequest


QUOTA_ERROR = Exception(
    "Error code: 429 - You have no credits remaining. "
    "Add credits to continue using the API."
)


def test_detects_openai_quota_exhaustion() -> None:
    assert is_openai_quota_exhausted(QUOTA_ERROR) is True
    wrapped = Exception("throttled")
    wrapped.__cause__ = QUOTA_ERROR
    assert is_openai_quota_exhausted(wrapped) is True
    assert is_openai_quota_exhausted(Exception("timeout talking to model")) is False


def test_quota_error_maps_to_actionable_message() -> None:
    assert user_facing_pipeline_error(QUOTA_ERROR) == OPENAI_QUOTA_USER_MESSAGE
    assert user_facing_pipeline_error(Exception("schema mismatch")) == "schema mismatch"


def test_ollama_model_match_accepts_latest_tag() -> None:
    from apps.agents.providers import ollama_model_is_installed

    assert ollama_model_is_installed("llama3", ["llama3:latest", "gpt-oss:20b"]) is True
    assert ollama_model_is_installed("qwen3", ["llama3:latest", "gpt-oss:20b"]) is False
    assert ollama_model_is_installed("gpt-oss:20b", ["gpt-oss:20b"]) is True


def _idea_set() -> IdeaSetOutput:
    ideas = [
        IdeaItem(
            name=f"Farm intel {i}",
            description="Market reports for Ukrainian farms",
            target_users="agronomists",
            differentiation="local machinery demand",
            feasibility_score=0.7,
        )
        for i in range(3)
    ]
    return IdeaSetOutput(ideas=ideas, top_3_indices=[0, 1, 2], confidence=0.7)


def _pipeline_steps(**overrides):
    from apps.agents.orchestration import PIPELINE_STEPS

    patched = []
    for role, ctx_key, schema, run_fn in PIPELINE_STEPS:
        patched.append((role, ctx_key, schema, overrides.get(role, run_fn)))
    return patched


@pytest.mark.django_db
def test_pipeline_falls_back_to_ollama_when_openai_quota_is_exhausted() -> None:
    from apps.agents.orchestration import run_pipeline

    idea = IdeaRequest.objects.create(
        title="Quota fallback",
        prompt="Build a farm intelligence product",
        status=IdeaRequest.Status.PENDING,
        provider="openai",
        model_id="gpt-4o-mini",
    )
    openai_model = object()
    ollama_model = object()

    def _ie(model, request_prompt, context, improvement_hint=None):
        if model is openai_model:
            raise QUOTA_ERROR
        return (
            InternetExplorerOutput(
                sources_checked=["https://example.com"],
                market_insights="Demand exists",
                competitor_notes="",
                pricing_trends="",
                search_available=True,
                confidence=0.6,
            ),
            {"cycles": 1, "latency_ms": 10},
        )

    def _ideas(model, request_prompt, context, improvement_hint=None):
        assert model is ollama_model
        return _idea_set(), {"cycles": 1, "latency_ms": 10}

    with patch("apps.agents.orchestration.get_model_for_idea", return_value=openai_model), patch(
        "apps.agents.orchestration.validate_provider_config", return_value=None
    ), patch(
        "apps.agents.orchestration.get_ollama_fallback_model", return_value=ollama_model
    ), patch(
        "apps.agents.orchestration.PIPELINE_STEPS",
        _pipeline_steps(
            internet_explorer=_ie,
            idea_generator=_ideas,
            estimator=lambda *args, **kwargs: (
                EstimateOutput(
                    cost_range_min_usd=1000,
                    cost_range_max_usd=2000,
                    timeline_weeks=8,
                    risks=[],
                    assumptions=[],
                    mvp_plan_summary="MVP",
                    kpis=["users"],
                    confidence=0.6,
                ),
                {"cycles": 1, "latency_ms": 10},
            ),
            critic=lambda *args, **kwargs: (
                CritiqueOutput(
                    weak_points=[],
                    failure_modes=[],
                    missing_assumptions=[],
                    legal_ops_risks=[],
                    improvements=["focus"],
                    confidence=0.6,
                ),
                {"cycles": 1, "latency_ms": 10},
            ),
            executor=lambda *args, **kwargs: (
                ExecutorOutput(
                    milestones=["MVP"],
                    mvp_backlog=["Auth"],
                    confidence=0.6,
                ),
                {"cycles": 1, "latency_ms": 10},
            ),
            overviewer=lambda *args, **kwargs: (
                OverviewOutput(
                    executive_summary="Proceed",
                    go_no_go="GO",
                    key_metrics=["users"],
                    confidence=0.6,
                ),
                {"cycles": 1, "latency_ms": 10},
            ),
        ),
    ), patch(
        "apps.agents.orchestration.run_evaluator",
        return_value=(
            EvaluatorOutput(score=0.8, is_acceptable=True, feedback="ok"),
            {"cycles": 1, "latency_ms": 10},
        ),
    ):
        run_pipeline(idea)

    idea.refresh_from_db()
    assert idea.status == IdeaRequest.Status.SUCCEEDED
    generator = idea.agent_runs.get(role=AgentRun.Role.IDEA_GENERATOR)
    assert generator.status == AgentRun.RunStatus.SUCCEEDED


@pytest.mark.django_db
def test_idea_generator_quota_failure_stores_actionable_error() -> None:
    from apps.agents.orchestration import run_pipeline

    idea = IdeaRequest.objects.create(
        title="Quota fail",
        prompt="Build a farm intelligence product",
        status=IdeaRequest.Status.PENDING,
        provider="openai",
        model_id="gpt-4o-mini",
    )
    openai_model = object()

    def _fail_generator(*args, **kwargs):
        raise QUOTA_ERROR

    with patch("apps.agents.orchestration.get_model_for_idea", return_value=openai_model), patch(
        "apps.agents.orchestration.validate_provider_config", return_value=None
    ), patch(
        "apps.agents.orchestration.get_ollama_fallback_model", return_value=None
    ), patch(
        "apps.agents.orchestration.PIPELINE_STEPS",
        _pipeline_steps(
            internet_explorer=lambda *args, **kwargs: (
                InternetExplorerOutput(
                    sources_checked=[],
                    market_insights="",
                    competitor_notes="",
                    pricing_trends="",
                    search_available=False,
                    confidence=0.1,
                ),
                {"cycles": 1, "latency_ms": 10},
            ),
            idea_generator=_fail_generator,
        ),
    ), patch(
        "apps.agents.orchestration.run_evaluator",
        return_value=(
            EvaluatorOutput(score=0.8, is_acceptable=True, feedback="ok"),
            {"cycles": 1, "latency_ms": 10},
        ),
    ):
        run_pipeline(idea)

    idea.refresh_from_db()
    assert idea.status == IdeaRequest.Status.FAILED
    generator = idea.agent_runs.get(role=AgentRun.Role.IDEA_GENERATOR, status=AgentRun.RunStatus.FAILED)
    assert generator.error == OPENAI_QUOTA_USER_MESSAGE
    assert generator.confidence == 0.0
    assert generator.cycles == 0
