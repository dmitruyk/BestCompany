"""Lead-agent consortium: invite fleet agents or spawn specialists to solve a task."""
from __future__ import annotations

import json
import logging
from decimal import Decimal

from django.utils import timezone

from apps.agents.openai_catalog import estimate_cost_usd
from apps.ideas.company_history import record_history
from apps.ideas.models import (
    CompanyAgent,
    CompanyHistoryEntry,
    CompanyTask,
    TaskAgentRun,
    TaskConsortium,
    TaskConsortiumMessage,
    TaskConsortiumParticipant,
)
from apps.ideas.task_files import save_agent_task_file, task_file_context

logger = logging.getLogger(__name__)

MAX_INVITED_AGENTS = 4
MAX_NEW_SPECIALISTS = 2
PROMPT_SNAPSHOT_CHARS = 4000


def consortium_enabled() -> bool:
    from apps.ideas.activity_checks import _env_bool

    return _env_bool("TICKER_TASK_CONSORTIUM", True)


def maybe_run_task_consortium(
    task: CompanyTask,
    lead: CompanyAgent,
    idea,
    context: str,
):
    """
    Optionally convene a consortium. Returns CompanyTaskExecutionOutput-like
    synthesis, or None to fall back to single-agent execution.
    """
    if not consortium_enabled():
        return None
    if task.execution_mode != CompanyTask.ExecutionMode.STANDARD:
        return None

    from apps.agents.agents import _run_agent
    from apps.agents.providers import get_model_for_idea, get_model_id_for_idea
    from apps.agents.schemas import TaskConsortiumPlanOutput
    from apps.agents.llm_settings import get_llm_settings_for_idea

    company = task.company
    fleet_lines = _fleet_roster(company, exclude_id=lead.pk)
    files_ctx = task_file_context(task)
    plan_system = (
        f"{lead.system_prompt or f'You are {lead.name}.'}\n\n"
        "You are the lead agent for a company task. Decide whether you can finish "
        "alone or should convene a consortium. Invite existing agents by id or role, "
        "or create at most 2 new specialists with a focused system_prompt. "
        "Use a consortium for cross-functional, ambiguous, or high-risk work. "
        "Skip it for simple, well-scoped tasks. Output valid JSON."
    )
    plan_user = (
        f"Task: {task.title}\nDescription:\n{task.description or '(none)'}\n\n"
        f"Company context:\n{context}\n\n"
        f"Available agents:\n{fleet_lines}\n"
    )
    if files_ctx:
        plan_user += f"\n{files_ctx}\n"

    cfg = get_llm_settings_for_idea(idea)
    plan_model_id = get_model_id_for_idea(idea, "route")
    try:
        plan_model = get_model_for_idea(idea, "route")
        plan, metrics = _run_agent(
            plan_model,
            f"{lead.role}_consortium_plan",
            plan_system,
            plan_user,
            TaskConsortiumPlanOutput,
            tools=None,
        )
    except Exception as e:
        logger.exception("Consortium plan failed for task %s", task.pk)
        _record_run(
            task,
            None,
            lead,
            TaskAgentRun.Purpose.PLAN,
            cfg.provider,
            plan_model_id,
            plan_system,
            plan_user,
            {},
            error=str(e),
        )
        return None

    _record_run(
        task,
        None,
        lead,
        TaskAgentRun.Purpose.PLAN,
        cfg.provider,
        plan_model_id,
        plan_system,
        plan_user,
        metrics,
        output=plan,
    )

    if not isinstance(plan, TaskConsortiumPlanOutput) or not plan.needs_consortium:
        if isinstance(plan, TaskConsortiumPlanOutput):
            TaskConsortium.objects.create(
                task=task,
                company=company,
                lead_agent=lead,
                status=TaskConsortium.Status.SKIPPED,
                rationale=(plan.rationale or "Lead agent will complete this task alone.")[:4000],
                complexity=(plan.complexity or "simple")[:20],
            )
        return None

    consortium = TaskConsortium.objects.create(
        task=task,
        company=company,
        lead_agent=lead,
        status=TaskConsortium.Status.ACTIVE,
        rationale=(plan.rationale or "")[:4000],
        complexity=(plan.complexity or "moderate")[:20],
    )
    try:
        return _run_consortium(consortium, task, lead, idea, context, plan, files_ctx)
    except Exception:
        logger.exception("Consortium failed for task %s", task.pk)
        consortium.status = TaskConsortium.Status.FAILED
        consortium.save(update_fields=["status", "updated_at"])
        return None


def _run_consortium(consortium, task, lead, idea, context, plan, files_ctx):
    from apps.agents.agents import _run_agent
    from apps.agents.llm_settings import get_llm_settings_for_idea
    from apps.agents.providers import get_model_for_idea, get_model_id_for_idea
    from apps.agents.schemas import (
        ConsortiumContributionOutput,
        ConsortiumSynthesisOutput,
    )

    company = task.company
    participants = _assemble_participants(consortium, task, lead, plan)
    cfg = get_llm_settings_for_idea(idea)
    prior: list[str] = []
    names = ", ".join(
        f"{p.agent.name} ({p.agent.get_role_display()})"
        for p in participants
        if p.agent_id
    )

    for participant in participants:
        agent = participant.agent
        if agent is None or agent.pk == lead.pk:
            continue
        workload = "contribution"
        model_id = get_model_id_for_idea(idea, workload)
        system = (
            f"You are {agent.name}, {agent.get_role_display()}. {agent.system_prompt}\n"
            "You are in a task consortium. Discuss the problem and propose a concrete "
            "solution from your expertise. Output valid JSON with a message field."
        )
        user = (
            f"Task: {task.title}\n{task.description or ''}\n\n"
            f"Company context:\n{context}\n\n"
            f"Consortium: {names}\n"
            f"Lead rationale: {consortium.rationale}\n"
        )
        if files_ctx:
            user += f"\n{files_ctx}\n"
        if prior:
            user += "Prior contributions:\n" + "\n\n".join(prior) + "\n"
        try:
            model = get_model_for_idea(idea, workload)
            out, metrics = _run_agent(
                model,
                agent.name,
                system,
                user,
                ConsortiumContributionOutput,
                tools=None,
            )
        except Exception as e:
            logger.exception("Consortium contribution failed: %s", agent.pk)
            _record_run(
                task,
                consortium,
                agent,
                TaskAgentRun.Purpose.CONTRIBUTION,
                cfg.provider,
                model_id,
                system,
                user,
                {},
                error=str(e),
            )
            continue
        message = (out.message if out else "").strip() or "(No contribution generated.)"
        TaskConsortiumMessage.objects.create(
            consortium=consortium, agent=agent, content=message
        )
        prior.append(f"{agent.name} ({agent.get_role_display()}):\n{message}")
        _record_run(
            task,
            consortium,
            agent,
            TaskAgentRun.Purpose.CONTRIBUTION,
            cfg.provider,
            model_id,
            system,
            user,
            metrics,
            output=out,
        )

    synth_workload = "hard_reasoning" if consortium.complexity == "complex" else "synthesis"
    synth_model_id = get_model_id_for_idea(idea, synth_workload)
    synth_system = (
        f"{lead.system_prompt or f'You are {lead.name}.'}\n\n"
        "You lead this task consortium. Synthesize the discussion into a task result. "
        "If files would help the owner, include them in files with filename and content. "
        "Set needs_human=true only if a person must act. Output valid JSON."
    )
    transcript = "\n\n".join(prior) if prior else "(No other contributions.)"
    synth_user = (
        f"Task: {task.title}\n{task.description or ''}\n\n"
        f"Company context:\n{context}\n\n"
        f"Consortium transcript:\n{transcript}\n"
    )
    if files_ctx:
        synth_user += f"\n{files_ctx}\n"

    model = get_model_for_idea(idea, synth_workload)
    synth, metrics = _run_agent(
        model,
        f"{lead.name}_synthesis",
        synth_system,
        synth_user,
        ConsortiumSynthesisOutput,
        tools=None,
    )
    _record_run(
        task,
        consortium,
        lead,
        TaskAgentRun.Purpose.SYNTHESIS,
        cfg.provider,
        synth_model_id,
        synth_system,
        synth_user,
        metrics,
        output=synth,
    )
    if not synth:
        consortium.status = TaskConsortium.Status.FAILED
        consortium.save(update_fields=["status", "updated_at"])
        return None

    for file_spec in (synth.files or [])[:5]:
        save_agent_task_file(
            company=company,
            task=task,
            agent=lead,
            filename=file_spec.filename,
            content=file_spec.content,
            content_type=file_spec.content_type or "text/markdown",
        )

    consortium.synthesis = (synth.decision_summary or synth.result_summary or "")[:8000]
    consortium.status = TaskConsortium.Status.COMPLETED
    consortium.estimated_cost_usd = _consortium_cost(consortium)
    consortium.save(
        update_fields=["synthesis", "status", "estimated_cost_usd", "updated_at"]
    )
    record_history(
        company,
        CompanyHistoryEntry.EntryType.CONSORTIUM_COMPLETED,
        task.title,
        summary=consortium.synthesis[:500],
        related_task=task,
        metadata={
            "consortium_id": str(consortium.pk),
            "estimated_cost_usd": str(consortium.estimated_cost_usd),
        },
    )
    return synth


def _assemble_participants(consortium, task, lead, plan) -> list[TaskConsortiumParticipant]:
    company = task.company
    created: list[TaskConsortiumParticipant] = []
    created.append(
        TaskConsortiumParticipant.objects.create(
            consortium=consortium,
            agent=lead,
            origin=TaskConsortiumParticipant.Origin.LEAD,
            sort_order=0,
            system_prompt_snapshot=(lead.system_prompt or "")[:PROMPT_SNAPSHOT_CHARS],
        )
    )
    invited = _resolve_invitees(company, lead, plan)
    order = 1
    for agent in invited[:MAX_INVITED_AGENTS]:
        created.append(
            TaskConsortiumParticipant.objects.create(
                consortium=consortium,
                agent=agent,
                origin=TaskConsortiumParticipant.Origin.INVITED,
                sort_order=order,
                system_prompt_snapshot=(agent.system_prompt or "")[:PROMPT_SNAPSHOT_CHARS],
            )
        )
        order += 1
    for spec in (plan.new_specialists or [])[:MAX_NEW_SPECIALISTS]:
        prompt = (spec.system_prompt or "").strip()
        if not prompt:
            expertise = spec.expertise or "the assigned task"
            prompt = (
                f"You are a specialist in {expertise} for {company.name}. "
                "Give concrete, scoped advice for the current task."
            )
        specialist = CompanyAgent.objects.create(
            company=company,
            role=CompanyAgent.Role.SPECIALIST,
            name=(spec.name or spec.expertise or "Task specialist")[:100],
            system_prompt=prompt[:4000],
            priority=10,
            is_ephemeral=True,
            created_for_task=task,
            created_by_agent=lead,
        )
        created.append(
            TaskConsortiumParticipant.objects.create(
                consortium=consortium,
                agent=specialist,
                origin=TaskConsortiumParticipant.Origin.CREATED,
                sort_order=order,
                system_prompt_snapshot=specialist.system_prompt[:PROMPT_SNAPSHOT_CHARS],
            )
        )
        order += 1
    return created


def _resolve_invitees(company, lead, plan) -> list[CompanyAgent]:
    seen = {lead.pk}
    invited: list[CompanyAgent] = []
    id_list = [str(x).strip() for x in (plan.invite_agent_ids or []) if str(x).strip()]
    if id_list:
        for agent in company.agents.filter(pk__in=id_list, is_ephemeral=False):
            if agent.pk not in seen:
                invited.append(agent)
                seen.add(agent.pk)
    for role in plan.invite_roles or []:
        role_key = (role or "").strip().lower()
        if not role_key:
            continue
        agent = (
            company.agents.filter(role=role_key, is_ephemeral=False)
            .exclude(pk=lead.pk)
            .order_by("-priority")
            .first()
        )
        if agent and agent.pk not in seen:
            invited.append(agent)
            seen.add(agent.pk)
    return invited


def _fleet_roster(company, exclude_id=None) -> str:
    lines = []
    qs = company.agents.filter(is_ephemeral=False).order_by("-priority", "name")
    for agent in qs:
        if exclude_id and agent.pk == exclude_id:
            continue
        lines.append(
            f"- id={agent.pk} role={agent.role} name={agent.name}: "
            f"{(agent.system_prompt or '')[:180]}"
        )
    return "\n".join(lines) or "(no other fleet agents)"


def _record_run(
    task,
    consortium,
    agent,
    purpose,
    provider,
    model_id,
    system_prompt,
    user_prompt,
    metrics,
    output=None,
    error="",
) -> TaskAgentRun:
    from apps.agents.model_router import model_tier_for

    metrics = metrics or {}
    input_tokens = metrics.get("input_tokens")
    output_tokens = metrics.get("output_tokens")
    total_tokens = metrics.get("total_tokens")
    cost = Decimal("0")
    if provider == "openai":
        cost = estimate_cost_usd(model_id, input_tokens, output_tokens)
    output_json = ""
    if output is not None:
        try:
            output_json = json.dumps(
                output.model_dump() if hasattr(output, "model_dump") else str(output)
            )[:20000]
        except Exception:
            output_json = str(output)[:20000]
    run = TaskAgentRun.objects.create(
        task=task,
        consortium=consortium,
        agent=agent,
        purpose=purpose,
        provider=provider or "",
        model_id=model_id or "",
        model_tier=model_tier_for(model_id) if provider == "openai" else "",
        system_prompt=(system_prompt or "")[:PROMPT_SNAPSHOT_CHARS],
        user_prompt=(user_prompt or "")[:PROMPT_SNAPSHOT_CHARS],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        estimated_cost_usd=cost,
        duration_ms=metrics.get("latency_ms"),
        status=TaskAgentRun.RunStatus.FAILED if error else TaskAgentRun.RunStatus.SUCCEEDED,
        error=(error or "")[:4000],
        output_json=output_json,
    )
    if consortium is not None:
        consortium.estimated_cost_usd = _consortium_cost(consortium)
        consortium.updated_at = timezone.now()
        consortium.save(update_fields=["estimated_cost_usd", "updated_at"])
    return run


def record_task_execution_run(
    task,
    agent,
    idea,
    system_prompt,
    user_prompt,
    metrics,
    output=None,
    error="",
) -> None:
    from apps.agents.llm_settings import get_llm_settings_for_idea
    from apps.agents.providers import get_model_id_for_idea

    cfg = get_llm_settings_for_idea(idea)
    model_id = get_model_id_for_idea(idea, "task_execution")
    _record_run(
        task,
        None,
        agent,
        TaskAgentRun.Purpose.EXECUTION,
        cfg.provider,
        model_id,
        system_prompt,
        user_prompt,
        metrics or {},
        output=output,
        error=error,
    )


def _consortium_cost(consortium: TaskConsortium) -> Decimal:
    total = Decimal("0")
    for run in consortium.agent_runs.all():
        total += run.estimated_cost_usd or Decimal("0")
    plan_runs = TaskAgentRun.objects.filter(
        task=consortium.task, purpose=TaskAgentRun.Purpose.PLAN, consortium__isnull=True
    )
    for run in plan_runs:
        total += run.estimated_cost_usd or Decimal("0")
    return total
