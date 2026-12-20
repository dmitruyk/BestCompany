"""Tests for task files, soft delete, and consortium planning."""
from unittest.mock import MagicMock, patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.agents.schemas import TaskConsortiumPlanOutput
from apps.ideas.file_storage import build_storage_key
from apps.ideas.models import (
    CompanyAgent,
    CompanyStoredFile,
    CompanyTask,
    TaskConsortium,
)
from apps.ideas.task_consortium import maybe_run_task_consortium
from apps.ideas.task_execution import execute_company_task
from apps.ideas.task_files import save_agent_task_file, save_user_task_file


@pytest.mark.django_db
def test_storage_key_includes_company_and_task(company) -> None:
    task = CompanyTask.objects.create(company=company, title="Path task")
    key = build_storage_key(
        company, filename="Brief Notes.md", task=task, source="user"
    )
    assert str(company.pk) in key
    assert "test-bakery-co" in key
    assert str(task.pk) in key
    assert "/user/" in key
    assert key.endswith("Brief_Notes.md")


@pytest.mark.django_db
def test_user_and_agent_files_soft_delete(company, user, tmp_path, settings) -> None:
    settings.MEDIA_ROOT = tmp_path
    task = CompanyTask.objects.create(company=company, title="Files")
    uploaded = SimpleUploadedFile("notes.txt", b"hello task", content_type="text/plain")
    stored, err = save_user_task_file(
        company=company, task=task, uploaded=uploaded, user=user
    )
    assert err is None
    agent_file, agent_err = save_agent_task_file(
        company=company,
        task=task,
        agent=None,
        filename="plan.md",
        content="# Plan\nDo the work.",
    )
    assert agent_err is None
    assert CompanyStoredFile.objects.filter(task=task).count() == 2
    stored.soft_delete(user)
    assert CompanyStoredFile.objects.filter(task=task).count() == 1
    assert CompanyStoredFile.all_objects.filter(task=task).count() == 2
    stored.restore()
    assert CompanyStoredFile.objects.filter(pk=stored.pk).exists()
    assert agent_file.storage_key.startswith(f"companies/{company.pk}/")


@pytest.mark.django_db
def test_soft_deleted_task_hidden_from_default_manager(company, user) -> None:
    task = CompanyTask.objects.create(company=company, title="Gone")
    task.soft_delete(user)
    assert CompanyTask.objects.filter(pk=task.pk).exists() is False
    assert CompanyTask.all_objects.filter(pk=task.pk).exists() is True
    assert company.tasks.filter(pk=task.pk).exists() is False


@pytest.mark.django_db
def test_consortium_skipped_when_plan_says_no(company, full_agent_fleet) -> None:
    del full_agent_fleet
    agent = company.agents.filter(role=CompanyAgent.Role.PLANNER).first()
    task = CompanyTask.objects.create(
        company=company,
        title="Simple note",
        assignee_type=CompanyTask.AssigneeType.AGENT,
        assigned_agent=agent,
    )
    plan = TaskConsortiumPlanOutput(
        needs_consortium=False, complexity="simple", rationale="Solo is enough."
    )
    with patch("apps.agents.agents._run_agent", return_value=(plan, {})), patch(
        "apps.agents.providers.get_model_for_idea", return_value=MagicMock()
    ), patch("apps.agents.providers.validate_provider_config", return_value=None):
        result = maybe_run_task_consortium(
            task, agent, company.idea_request, "context"
        )
    assert result is None
    skipped = TaskConsortium.objects.get(task=task)
    assert skipped.status == TaskConsortium.Status.SKIPPED


@pytest.mark.django_db
def test_consortium_creates_specialist_and_completes(
    company, full_agent_fleet, tmp_path, settings
) -> None:
    del full_agent_fleet
    settings.MEDIA_ROOT = tmp_path
    lead = company.agents.filter(role=CompanyAgent.Role.PLANNER).first()
    task = CompanyTask.objects.create(
        company=company,
        title="Cross-functional launch",
        description="Need finance and a specialist",
        status=CompanyTask.Status.TODO,
        assignee_type=CompanyTask.AssigneeType.AGENT,
        assigned_agent=lead,
    )
    plan = TaskConsortiumPlanOutput(
        needs_consortium=True,
        complexity="moderate",
        invite_roles=["cpa"],
        new_specialists=[
            {
                "name": "Launch copy specialist",
                "expertise": "launch messaging",
                "system_prompt": "You write concise launch copy.",
            }
        ],
        rationale="Needs finance and copy.",
    )
    contrib = MagicMock(message="CPA: keep spend under 2k.")
    synth = MagicMock(
        result_summary="Launch brief ready.",
        result_notes="See file",
        progress_percent=100,
        outcome_assessment="success",
        needs_human=False,
        decision_summary="Proceed with a lean launch.",
        files=[
            MagicMock(
                filename="launch.md",
                content="# Launch",
                content_type="text/markdown",
            )
        ],
    )

    def fake_run(model, name, system, user, schema, tools=None):
        if schema is TaskConsortiumPlanOutput:
            return plan, {"input_tokens": 10, "output_tokens": 5, "latency_ms": 12}
        if getattr(schema, "__name__", "") == "ConsortiumContributionOutput":
            return contrib, {"input_tokens": 8, "output_tokens": 4, "latency_ms": 9}
        return synth, {"input_tokens": 20, "output_tokens": 10, "latency_ms": 15}

    with patch("apps.agents.agents._run_agent", side_effect=fake_run), patch(
        "apps.agents.providers.get_model_for_idea", return_value=MagicMock()
    ), patch("apps.agents.providers.validate_provider_config", return_value=None):
        outcome = execute_company_task(task)
    assert outcome == "completed"
    task.refresh_from_db()
    assert task.result_summary == "Launch brief ready."
    consortium = TaskConsortium.objects.get(task=task)
    assert consortium.status == TaskConsortium.Status.COMPLETED
    assert consortium.participants.count() >= 3
    assert company.agents.filter(role=CompanyAgent.Role.SPECIALIST).exists()
    assert CompanyStoredFile.objects.filter(task=task, source="agent").exists()
    assert task.agent_runs.count() >= 3


@pytest.mark.django_db
def test_task_detail_shows_consortium_and_files(client, company, user, full_agent_fleet) -> None:
    del full_agent_fleet
    agent = company.agents.first()
    task = CompanyTask.objects.create(
        company=company,
        title="Visible task",
        assigned_agent=agent,
        assignee_type=CompanyTask.AssigneeType.AGENT,
    )
    TaskConsortium.objects.create(
        task=task,
        company=company,
        lead_agent=agent,
        status=TaskConsortium.Status.COMPLETED,
        rationale="Need CPA input",
        synthesis="Agreed on budget.",
    )
    client.force_login(user)
    url = reverse(
        "company_task_detail", kwargs={"company_pk": company.pk, "task_pk": task.pk}
    )
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Agent consortium and technical runs" in content
    assert "Need CPA input" in content
    assert "Task files" in content
