"""Tests for multi-agent market investigation and web research tasks."""
from unittest.mock import MagicMock, patch

import pytest

from apps.agents.schemas import CompanyTaskExecutionOutput
from apps.ideas.market_investigation import create_market_investigation
from apps.ideas.models import CompanyAgent, CompanyTask, CompanyTaskDependency
from apps.ideas.task_execution import execute_company_task, is_task_runnable


@pytest.mark.django_db
def test_create_market_investigation_tasks(company, full_agent_fleet):
    del full_agent_fleet
    group_id, created = create_market_investigation(
        company, "AI note-taking apps for enterprises"
    )
    assert len(created) == 4
    research = [t for t in created if t.execution_mode == CompanyTask.ExecutionMode.WEB_RESEARCH]
    synth = [t for t in created if t.execution_mode == CompanyTask.ExecutionMode.RESEARCH_SYNTHESIS]
    assert len(research) == 3
    assert len(synth) == 1
    assert all(t.investigation_group_id == group_id for t in created)
    assert CompanyTaskDependency.objects.filter(task=synth[0]).count() == 3
    roles = {t.assigned_agent.role for t in research if t.assigned_agent_id}
    assert len(roles) >= 1


@pytest.mark.django_db
def test_synthesis_blocked_until_research_done(company, full_agent_fleet):
    del full_agent_fleet
    _group_id, created = create_market_investigation(company, "CRM market")
    synth = next(
        t for t in created if t.execution_mode == CompanyTask.ExecutionMode.RESEARCH_SYNTHESIS
    )
    assert is_task_runnable(synth) is False


@pytest.mark.django_db
def test_execute_web_research_task(company, full_agent_fleet):
    del full_agent_fleet
    agent = company.agents.filter(role=CompanyAgent.Role.MARKETER).first()
    task = CompanyTask.objects.create(
        company=company,
        title="Competitors: test market",
        description="Find competitors",
        status=CompanyTask.Status.TODO,
        assignee_type=CompanyTask.AssigneeType.AGENT,
        assigned_agent=agent,
        execution_mode=CompanyTask.ExecutionMode.WEB_RESEARCH,
    )
    mock_out = CompanyTaskExecutionOutput(
        result_summary="Found 3 competitors in the space.",
        result_notes="Source: example.com",
        progress_percent=100,
        outcome_assessment="success",
        needs_human=False,
    )
    with patch(
        "apps.ideas.task_web_research.web_search_available", return_value=True
    ), patch(
        "apps.ideas.task_web_research.generate_search_queries",
        return_value=["test market competitors"],
    ), patch(
        "apps.ideas.task_web_research.gather_web_search_results",
        return_value='[{"title": "Co", "link": "https://example.com"}]',
    ), patch(
        "apps.agents.agents._run_agent", return_value=(mock_out, None)
    ), patch("apps.agents.providers.validate_provider_config", return_value=None), patch(
        "apps.agents.providers.get_model_for_idea", return_value=MagicMock()
    ):
        outcome = execute_company_task(task)
    assert outcome == "completed"
    task.refresh_from_db()
    assert task.status == CompanyTask.Status.DONE
    assert "competitors" in task.result_summary.lower()


@pytest.mark.django_db
def test_execute_research_synthesis_after_peers(company, full_agent_fleet):
    del full_agent_fleet
    import uuid

    group_id = uuid.uuid4()
    agent = company.agents.filter(role=CompanyAgent.Role.PLANNER).first()
    peer = CompanyTask.objects.create(
        company=company,
        title="Research A",
        status=CompanyTask.Status.DONE,
        assignee_type=CompanyTask.AssigneeType.AGENT,
        assigned_agent=agent,
        execution_mode=CompanyTask.ExecutionMode.WEB_RESEARCH,
        investigation_group_id=group_id,
        result_summary="Market growing 15% YoY.",
    )
    synth = CompanyTask.objects.create(
        company=company,
        title="Synthesize",
        status=CompanyTask.Status.TODO,
        assignee_type=CompanyTask.AssigneeType.AGENT,
        assigned_agent=agent,
        execution_mode=CompanyTask.ExecutionMode.RESEARCH_SYNTHESIS,
        investigation_group_id=group_id,
    )
    CompanyTaskDependency.objects.create(task=synth, depends_on=peer)
    mock_out = CompanyTaskExecutionOutput(
        result_summary="Combined: strong growth, 2 main competitors.",
        progress_percent=100,
        outcome_assessment="success",
    )
    with patch("apps.agents.agents._run_agent", return_value=(mock_out, None)), patch(
        "apps.agents.providers.validate_provider_config", return_value=None
    ), patch("apps.agents.providers.get_model_for_idea", return_value=MagicMock()):
        outcome = execute_company_task(synth)
    assert outcome == "completed"
    synth.refresh_from_db()
    assert synth.status == CompanyTask.Status.DONE
