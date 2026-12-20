"""Create multi-agent market investigations with web search and synthesis."""
from __future__ import annotations

import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.ideas.company_history import record_history
from apps.ideas.models import (
    Company,
    CompanyAgent,
    CompanyHistoryEntry,
    CompanyTask,
    CompanyTaskDependency,
)
from apps.ideas.task_web_research import web_search_available

DEFAULT_RESEARCH_ROLES = (
    CompanyAgent.Role.MARKETER,
    CompanyAgent.Role.PRODUCT,
    CompanyAgent.Role.DIRECTOR,
)

RESEARCH_ANGLES = (
    (
        "Competitors and alternatives",
        "Identify direct and indirect competitors, their positioning, strengths, and weaknesses.",
    ),
    (
        "Market size and trends",
        "Research market size, growth rate, key trends, and demand drivers.",
    ),
    (
        "Pricing and positioning",
        "Analyze typical pricing models, positioning, and gaps in the market.",
    ),
)


def pick_research_agents(
    company: Company,
    roles: tuple[str, ...] | None = None,
) -> list[CompanyAgent]:
    """Select up to 3 agents for parallel research by role priority."""
    wanted = roles or DEFAULT_RESEARCH_ROLES
    picked: list[CompanyAgent] = []
    for role in wanted:
        agent = company.agents.filter(role=role).order_by("-priority").first()
        if agent and agent not in picked:
            picked.append(agent)
    if len(picked) < len(RESEARCH_ANGLES):
        for agent in company.agents.order_by("-priority", "name"):
            if agent not in picked:
                picked.append(agent)
            if len(picked) >= len(RESEARCH_ANGLES):
                break
    return picked[: len(RESEARCH_ANGLES)]


def pick_synthesis_agent(company: Company) -> CompanyAgent | None:
    return (
        company.agents.filter(role=CompanyAgent.Role.PLANNER).order_by("-priority").first()
        or company.agents.filter(role=CompanyAgent.Role.FOUNDER_ASSISTANT)
        .order_by("-priority")
        .first()
        or company.agents.filter(role=CompanyAgent.Role.FOUNDER).order_by("-priority").first()
    )


@transaction.atomic
def create_market_investigation(
    company: Company,
    topic: str,
    *,
    roles: tuple[str, ...] | None = None,
) -> tuple[uuid.UUID, list[CompanyTask]]:
    """
    Create parallel web_research tasks (one per agent angle) and a synthesis task
    that depends on all of them. Returns (investigation_group_id, created tasks).
    """
    topic = topic.strip()
    if not topic:
        raise ValueError("Investigation topic is required")

    group_id = uuid.uuid4()
    agents = pick_research_agents(company, roles)
    if not agents:
        raise ValueError("No AI agents available for market investigation")

    synth_agent = pick_synthesis_agent(company)
    today = timezone.localdate()
    target_research = today + timedelta(days=3)
    target_synthesis = today + timedelta(days=5)
    created: list[CompanyTask] = []
    research_tasks: list[CompanyTask] = []

    for idx, (angle_title, angle_desc) in enumerate(RESEARCH_ANGLES):
        agent = agents[idx % len(agents)]
        task = CompanyTask.objects.create(
            company=company,
            title=f"{angle_title}: {topic[:120]}",
            description=(
                f"Web research for market investigation.\n\n"
                f"Topic: {topic}\n\n"
                f"Focus: {angle_desc}\n\n"
                f"Use web search to find current competitors, market data, and trends. "
                f"Summarize findings for company planning."
            ),
            execution_mode=CompanyTask.ExecutionMode.WEB_RESEARCH,
            investigation_group_id=group_id,
            assignee_type=CompanyTask.AssigneeType.AGENT,
            assigned_agent=agent,
            target_date=target_research,
            sort_order=idx,
        )
        research_tasks.append(task)
        created.append(task)
        record_history(
            company,
            CompanyHistoryEntry.EntryType.TASK_CREATED,
            task.title,
            summary=f"Market investigation (web research) — group {group_id}",
            related_task=task,
        )

    synth_title = f"Synthesize market investigation: {topic[:100]}"
    synthesis = CompanyTask.objects.create(
        company=company,
        title=synth_title,
        description=(
            f"Combine all agent research for: {topic}\n\n"
            "Produce unified conclusions on market state, competitors, and "
            "recommendations. This feeds the next planning session."
        ),
        execution_mode=CompanyTask.ExecutionMode.RESEARCH_SYNTHESIS,
        investigation_group_id=group_id,
        assignee_type=CompanyTask.AssigneeType.AGENT,
        assigned_agent=synth_agent,
        target_date=target_synthesis,
        sort_order=len(RESEARCH_ANGLES),
    )
    if synth_agent is None:
        synthesis.assignee_type = CompanyTask.AssigneeType.UNASSIGNED
        synthesis.save(update_fields=["assignee_type", "updated_at"])

    for rt in research_tasks:
        CompanyTaskDependency.objects.get_or_create(
            task=synthesis,
            depends_on=rt,
        )

    created.append(synthesis)
    record_history(
        company,
        CompanyHistoryEntry.EntryType.TASK_CREATED,
        synthesis.title,
        summary=f"Market investigation synthesis — group {group_id}",
        related_task=synthesis,
    )

    return group_id, created


def investigation_status_message(company: Company, group_id: uuid.UUID) -> str:
    """Short status for UI after creating an investigation."""
    from django.utils.translation import gettext as _

    qs = company.tasks.filter(investigation_group_id=group_id)
    research = qs.filter(execution_mode=CompanyTask.ExecutionMode.WEB_RESEARCH)
    synth = qs.filter(execution_mode=CompanyTask.ExecutionMode.RESEARCH_SYNTHESIS).first()
    done = research.filter(status=CompanyTask.Status.DONE).count()
    total = research.count()
    search_note = ""
    if not web_search_available():
        search_note = _(" Install ddgs for web search.")
    message = _(
        "Created market investigation (%(total)s research tasks + synthesis). "
        "Research progress: %(done)s/%(total)s done.%(note)s"
    ) % {"total": total, "done": done, "note": search_note}
    if synth:
        message += " " + _("Synthesis: %(status)s.") % {
            "status": synth.get_status_display()
        }
    return message
