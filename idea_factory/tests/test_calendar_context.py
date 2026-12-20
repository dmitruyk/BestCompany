"""Tests for shared calendar LLM context."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.ideas.calendar_context import (
    build_assistant_calendar_context,
    build_calendar_context,
    get_company_start_date,
)
from apps.ideas.models import (
    ActionProposal,
    CompanyAgent,
    CompanyCalendarAction,
    DirectorDiscussion,
)


@pytest.mark.django_db
def test_get_company_start_date(company):
    assert get_company_start_date(company) == timezone.localtime(company.created_at).date()


@pytest.mark.django_db
def test_build_calendar_context_empty(company):
    assert "No calendar actions" in build_calendar_context(company)


@pytest.mark.django_db
def test_build_calendar_context_lists_actions(company):
    today = timezone.localdate()
    CompanyCalendarAction.objects.create(
        company=company,
        action_date=today,
        title="Ship beta",
        status=CompanyCalendarAction.ActionStatus.PLANNED,
    )
    text = build_calendar_context(company)
    assert "Ship beta" in text
    assert today.isoformat() in text


@pytest.mark.django_db
def test_build_assistant_calendar_context_marks_overdue(company, full_agent_fleet):
    today = timezone.localdate()
    yesterday = today - timedelta(days=2)
    CompanyCalendarAction.objects.create(
        company=company,
        action_date=yesterday,
        title="Establish Metrics",
        description="Define KPIs for revenue and engagement.",
        status=CompanyCalendarAction.ActionStatus.PLANNED,
    )
    CompanyCalendarAction.objects.create(
        company=company,
        action_date=today,
        title="Define Success Metrics",
        status=CompanyCalendarAction.ActionStatus.PLANNED,
    )
    text = build_assistant_calendar_context(company)
    assert "Overdue (scheduled before today, still open): 1" in text
    assert "OVERDUE" in text
    assert "Establish Metrics" in text
    assert "DUE TODAY" in text
    assert "Define Success Metrics" in text
    assert "do not describe them as upcoming" in text
    assert "Description: Define KPIs" in text


@pytest.mark.django_db
def test_build_assistant_calendar_context_includes_proposal_link(
    company, full_agent_fleet
):
    director = next(a for a in full_agent_fleet if a.role == CompanyAgent.Role.DIRECTOR)
    today = timezone.localdate()
    discussion = DirectorDiscussion.objects.create(
        company=company,
        topic="MVP metrics",
        status=DirectorDiscussion.Status.COMPLETED,
    )
    proposal = ActionProposal.objects.create(
        discussion=discussion,
        proposed_by=director,
        action_type="Establish Metrics",
        description="Define clear financial metrics.",
        status=ActionProposal.ActionStatus.SELECTED,
        rationale="Needed for tracking.",
    )
    CompanyCalendarAction.objects.create(
        company=company,
        action_date=today,
        title="Establish Metrics",
        description="Define clear financial metrics.",
        action_proposal=proposal,
        status=CompanyCalendarAction.ActionStatus.PLANNED,
    )
    text = build_assistant_calendar_context(company)
    assert "From discussion: MVP metrics" in text
    assert "Proposal rationale: Needed for tracking." in text
    assert str(proposal.pk) in text

