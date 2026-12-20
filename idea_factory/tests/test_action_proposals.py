"""Owner select/reject flows for director action proposals."""
import pytest
from django.urls import reverse

from apps.ideas.models import (
    ActionProposal,
    CompanyAgent,
    CompanyCalendarAction,
    DirectorDiscussion,
)


@pytest.mark.django_db
def test_owner_can_reject_selected_action(company) -> None:
    director = CompanyAgent.objects.create(
        company=company,
        role=CompanyAgent.Role.DIRECTOR,
        name="Dir",
        system_prompt="Lead",
        priority=90,
    )
    discussion = DirectorDiscussion.objects.create(
        company=company,
        topic="Launch",
        status=DirectorDiscussion.Status.AWAITING_SELECTION,
    )
    action = ActionProposal.objects.create(
        discussion=discussion,
        proposed_by=director,
        action_type="Email campaign",
        description="Send intro emails",
        status=ActionProposal.ActionStatus.SELECTED,
    )
    assert action.owner_can_reject() is True
    assert action.owner_can_select() is False


@pytest.mark.django_db
def test_owner_cannot_reject_done_calendar_action(company) -> None:
    director = CompanyAgent.objects.create(
        company=company,
        role=CompanyAgent.Role.DIRECTOR,
        name="Dir",
        system_prompt="Lead",
        priority=90,
    )
    discussion = DirectorDiscussion.objects.create(company=company, topic="Launch")
    action = ActionProposal.objects.create(
        discussion=discussion,
        proposed_by=director,
        action_type="Ship",
        description="Release",
        status=ActionProposal.ActionStatus.SELECTED,
    )
    CompanyCalendarAction.objects.create(
        company=company,
        action_proposal=action,
        action_date="2026-05-01",
        title=action.action_type,
        description=action.description,
        status=CompanyCalendarAction.ActionStatus.DONE,
    )
    assert action.owner_can_reject() is False


@pytest.mark.django_db
def test_action_reject_selected_via_post(client, user, company) -> None:
    director = CompanyAgent.objects.create(
        company=company,
        role=CompanyAgent.Role.DIRECTOR,
        name="Dir",
        system_prompt="Lead",
        priority=90,
    )
    discussion = DirectorDiscussion.objects.create(
        company=company,
        topic="Launch",
        status=DirectorDiscussion.Status.AWAITING_SELECTION,
    )
    action = ActionProposal.objects.create(
        discussion=discussion,
        proposed_by=director,
        action_type="Ads",
        description="Run ads",
        status=ActionProposal.ActionStatus.SELECTED,
    )
    company.owner = user
    company.save()
    client.force_login(user)
    url = reverse(
        "action_reject",
        kwargs={"company_pk": company.pk, "action_pk": action.pk},
    )
    response = client.post(url, follow=True)
    assert response.status_code == 200
    action.refresh_from_db()
    assert action.status == ActionProposal.ActionStatus.REJECTED


@pytest.mark.django_db
def test_discussion_detail_shows_reject_for_selected(client, user, company) -> None:
    director = CompanyAgent.objects.create(
        company=company,
        role=CompanyAgent.Role.DIRECTOR,
        name="Dir",
        system_prompt="Lead",
        priority=90,
    )
    discussion = DirectorDiscussion.objects.create(
        company=company,
        topic="Launch",
        status=DirectorDiscussion.Status.AWAITING_SELECTION,
    )
    action = ActionProposal.objects.create(
        discussion=discussion,
        proposed_by=director,
        action_type="Ads",
        description="Run ads",
        status=ActionProposal.ActionStatus.SELECTED,
    )
    company.owner = user
    company.save()
    client.force_login(user)
    url = reverse(
        "director_discussion_detail",
        kwargs={"company_pk": company.pk, "discussion_pk": discussion.pk},
    )
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Reject" in content
    assert reverse("action_reject", kwargs={"company_pk": company.pk, "action_pk": action.pk}) in content
