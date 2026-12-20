"""Web search support for company task execution (market research, competitors)."""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from apps.agents.schemas import CompanyTaskExecutionOutput, SearchQueriesOutput
from apps.agents.tools import get_web_search_tool, run_web_searches

if TYPE_CHECKING:
    from strands.models.model import Model

    from apps.ideas.models import CompanyAgent, CompanyTask

logger = logging.getLogger(__name__)

DEFAULT_RESEARCH_QUERIES = [
    "{topic} market size trends 2025",
    "{topic} competitors companies",
    "{topic} pricing positioning industry",
]


def web_search_available() -> bool:
    return get_web_search_tool() is not None


def _messages_from_prompt(user_prompt: str) -> list:
    return [{"role": "user", "content": [{"text": user_prompt}]}]


def generate_search_queries(
    model: Model,
    task_title: str,
    task_description: str,
    company_context: str,
) -> list[str]:
    """LLM-generated queries tailored to the task; falls back to templates."""
    topic = f"{task_title}. {task_description}".strip()[:400]
    if not web_search_available():
        return [q.format(topic=topic[:80]) for q in DEFAULT_RESEARCH_QUERIES]

    system = (
        "Output 2-5 specific web search queries for market/competitor/pricing research. "
        "JSON with 'queries' array of strings."
    )
    user = (
        f"Company context:\n{company_context[:1500]}\n\n"
        f"Research task:\n{topic}\n\n"
        "Output web search queries as JSON."
    )

    async def _get_queries() -> list[str]:
        queries: list[str] = []
        async for event in model.structured_output(
            SearchQueriesOutput,
            _messages_from_prompt(user),
            system_prompt=system,
        ):
            if "output" in event:
                queries = event["output"].queries
        return queries

    try:
        queries = asyncio.run(_get_queries())
        if queries:
            return queries[:5]
    except Exception:
        logger.exception("Failed to generate search queries for task")

    short = topic[:80] or "market"
    return [
        f"{short} market size trends",
        f"{short} competitors",
        f"{short} pricing industry",
    ]


def gather_web_search_results(queries: list[str]) -> str:
    """Run DuckDuckGo searches server-side; safe for Ollama (no tool loop)."""
    if not queries:
        return '{"error": "No queries", "results": []}'
    return run_web_searches(queries[:5], max_results_per_query=5)


def heuristic_search_queries(question: str, company_name: str = "") -> list[str]:
    """Fallback search queries when LLM query generation is skipped or fails."""
    topic = question.strip()[:120] or company_name or "market"
    prefix = company_name.strip() if company_name else ""
    base = f"{prefix} {topic}".strip() if prefix else topic
    return [
        f"{base} market competitors",
        f"{base} market size trends",
        f"{base} industry analysis",
    ][:4]


def format_search_results_for_prompt(raw_json: str, *, max_chars: int = 12_000) -> str:
    """Turn JSON search results into readable text for the assistant LLM."""
    import json

    lines = ["Web search results (external; cite title and URL when used):"]
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        return (raw_json or "No search results.")[:max_chars]

    if isinstance(data, dict) and data.get("error"):
        lines.append(f"Search error: {data['error']}")
        return "\n".join(lines)[:max_chars]

    items = data if isinstance(data, list) else data.get("results", [])
    if not items:
        lines.append("No results returned.")
        return "\n".join(lines)[:max_chars]

    for idx, item in enumerate(items[:25], start=1):
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or "").strip() or "(no title)"
        link = (item.get("link") or item.get("href") or "").strip()
        snippet = (item.get("snippet") or item.get("body") or "").strip()
        query = (item.get("query") or "").strip()
        header = f"{idx}. {title}"
        if query:
            header += f" [query: {query}]"
        lines.append(header)
        if link:
            lines.append(f"   URL: {link}")
        if snippet:
            lines.append(f"   {snippet[:400]}")
    text = "\n".join(lines)
    if len(text) > max_chars:
        return text[:max_chars] + "\n...[search results truncated]"
    return text


def gather_web_search_for_assistant(
    model: Model,
    company,
    question: str,
    *,
    max_chars: int = 12_000,
) -> str:
    """
    Run web search for a company assistant question (server-side, no Strands tool loop).
    """
    from apps.ideas.planning_context import build_strategic_planning_context

    if not web_search_available():
        return (
            "Web search is not available on this server (install the ddgs package). "
            "Answer from workspace tools only, or suggest starting a Market investigation task."
        )

    brief = build_strategic_planning_context(company, max_task_lines=8)
    queries = generate_search_queries(
        model,
        question[:300],
        "",
        brief,
    )
    if not queries:
        queries = heuristic_search_queries(question, company.name)

    raw = gather_web_search_results(queries)
    header = f"Queries used: {'; '.join(queries[:5])}\n\n"
    body = format_search_results_for_prompt(raw, max_chars=max(500, max_chars - len(header)))
    return (header + body)[:max_chars]


def build_research_user_prompt(
    task: CompanyTask,
    company_context: str,
    search_results: str,
) -> str:
    return f"""Complete this web research company task using ONLY the search results below.
Do not invent URLs or statistics not supported by the results.

Task: {task.title}
Description:
{task.description or '(no description)'}

Company context:
{company_context}

Web search results (JSON):
{search_results[:24000]}

Produce:
- result_summary: 2-4 sentences of findings for the next planning cycle (competitors, market state, trends).
- result_notes: bullet list of sources (title + URL from results), key data points, and gaps.
- progress_percent: 100 if sufficient data was found, lower if partial.
- outcome_assessment: success, partial, or blocked
- needs_human: true only if research cannot proceed without a human (e.g. paid database access)
"""


def build_synthesis_user_prompt(
    task: CompanyTask,
    company_context: str,
    peer_summaries: list[tuple[str, str, str]],
) -> str:
    sections = []
    for title, agent_name, summary in peer_summaries:
        sections.append(f"### {title} ({agent_name})\n{summary}")
    research_block = "\n\n".join(sections) if sections else "(No completed research tasks yet.)"

    return f"""Synthesize a combined market investigation report from the agent research below.

Task: {task.title}
Description:
{task.description or '(no description)'}

Company context:
{company_context}

Individual agent research results:
{research_block}

Produce:
- result_summary: unified conclusions for the next planning cycle (market state, top competitors, opportunities, risks). This is the primary input for weekly planning.
- result_notes: structured sections — Market overview, Competitors, Trends, Recommendations, Sources — merging all prior research.
- progress_percent: 100 when synthesis is complete
- outcome_assessment: success unless peer research was empty
- needs_human: false unless critical gaps require founder input
"""


def execute_web_research_task(
    task: CompanyTask,
    agent: CompanyAgent,
    model: Model,
    company_context: str,
) -> tuple[CompanyTaskExecutionOutput | None, str]:
    """
    Run web search then structured task output.
    Returns (output, error_message). error_message non-empty on hard failure.
    """
    from apps.agents.agents import _run_agent

    if not web_search_available():
        fallback = CompanyTaskExecutionOutput(
            result_summary=(
                "Web search unavailable. Install ddgs or duckduckgo-search package."
            ),
            result_notes="",
            progress_percent=0,
            outcome_assessment="blocked",
            needs_human=False,
        )
        return fallback, ""

    queries = generate_search_queries(
        model, task.title, task.description or "", company_context
    )
    search_results = gather_web_search_results(queries)
    user_prompt = build_research_user_prompt(task, company_context, search_results)

    system = agent.system_prompt or f"You are {agent.name}, role {agent.get_role_display()}."
    system += (
        "\n\nYou are executing a web research task. Base conclusions on the provided "
        "search results only. Cite real URLs from the results in result_notes."
    )

    try:
        output, _ = _run_agent(
            model,
            agent.role,
            system,
            user_prompt,
            CompanyTaskExecutionOutput,
            tools=None,
        )
        if output:
            notes = (output.result_notes or "").strip()
            query_line = "Search queries: " + "; ".join(queries[:5])
            output.result_notes = f"{query_line}\n\n{notes}"[:8000]
        return output, ""
    except Exception:
        logger.exception("Web research task LLM failed for task %s", task.pk)
        return None, "llm_failed"


def execute_research_synthesis_task(
    task: CompanyTask,
    agent: CompanyAgent,
    model: Model,
    company_context: str,
) -> tuple[CompanyTaskExecutionOutput | None, str]:
    """Combine completed web_research tasks in the same investigation group."""
    from apps.agents.agents import _run_agent
    from apps.ideas.models import CompanyTask

    peers = []
    if task.investigation_group_id:
        peer_qs = (
            CompanyTask.objects.filter(
                company_id=task.company_id,
                investigation_group_id=task.investigation_group_id,
                execution_mode=CompanyTask.ExecutionMode.WEB_RESEARCH,
                status=CompanyTask.Status.DONE,
            )
            .exclude(pk=task.pk)
            .select_related("assigned_agent")
            .order_by("sort_order", "created_at")
        )
        for p in peer_qs:
            agent_name = p.assigned_agent.name if p.assigned_agent_id else "Agent"
            peers.append((p.title, agent_name, p.result_summary or "(no summary)"))

    if not peers:
        return (
            CompanyTaskExecutionOutput(
                result_summary="Waiting for research tasks to complete before synthesis.",
                progress_percent=0,
                outcome_assessment="partial",
                needs_human=False,
            ),
            "",
        )

    user_prompt = build_synthesis_user_prompt(task, company_context, peers)
    system = agent.system_prompt or f"You are {agent.name}, role {agent.get_role_display()}."
    system += (
        "\n\nYou are synthesizing multiple agents' market research into one report "
        "for company planning. Resolve contradictions, note confidence, and give "
        "actionable combined conclusions."
    )

    try:
        output, _ = _run_agent(
            model,
            agent.role,
            system,
            user_prompt,
            CompanyTaskExecutionOutput,
            tools=None,
        )
        return output, ""
    except Exception:
        logger.exception("Research synthesis LLM failed for task %s", task.pk)
        return None, "llm_failed"
