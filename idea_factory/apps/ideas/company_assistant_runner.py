"""Run company assistant: tool calls populate context, then structured answer."""
from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser

from apps.agents.agents import _run_structured_output_direct
from apps.agents.llm_settings import get_llm_settings_for_assistant, validate_llm_settings
from apps.agents.providers import get_model_for_assistant
from apps.agents.schemas import ChatResponse
from apps.core.i18n import activate_user_language, response_language_instruction
from apps.core.public_urls import public_site_base
from apps.ideas.company_assistant_context import COMPANY_ASSISTANT_SYSTEM
from apps.ideas.company_assistant_config import ASSISTANT_WEB_SEARCH_MAX_CHARS
from apps.ideas.company_assistant_tools import (
    execute_assistant_tools,
    select_tools_for_question,
)
from apps.ideas.models import Company
from apps.ideas.task_web_research import gather_web_search_for_assistant

logger = logging.getLogger(__name__)

def _assistant_error_user_message() -> str:
    from django.utils.translation import gettext as _

    return _(
        "Sorry, I could not generate an answer right now. "
        "Check LLM settings or try again in a moment."
    )


def _bootstrap_context(company: Company) -> str:
    """Minimal metadata only — entity data comes from parallel tool calls (no duplication)."""
    parts = [f"Company id: {company.pk}"]
    base = public_site_base()
    if base:
        parts.append(f"Public site base URL for links: {base}")
    return "\n\n".join(parts)


def _system_prompt(*, has_history: bool, language_code: str | None = None) -> str:
    prompt = (
        COMPANY_ASSISTANT_SYSTEM
        + "\n\nContext is loaded via read-only tools (already run server-side). "
        "When search_web results are present, you may use them for external market or "
        "competitor facts — cite source titles and URLs from those results. "
        "Answer using the tool results below — do not invent data."
        + "\n\n"
        + response_language_instruction(language_code)
    )
    if has_history:
        prompt += (
            "\n\nThe user is continuing an existing thread. "
            "Use the prior conversation for follow-up context."
        )
    return prompt


def _user_facing_error(exc: BaseException, *, provider: str) -> str:
    from django.utils.translation import gettext as _

    text = str(exc).lower()
    if "connection" in text or "connect" in text or "refused" in text:
        if provider == "ollama":
            return _(
                "Cannot reach Ollama. Check that Ollama is running and OLLAMA_HOST "
                "is reachable from the app server (LLM settings)."
            )
        return _(
            "Cannot reach the OpenAI API. Check OPENAI_API_KEY and network access "
            "(LLM settings)."
        )
    if "timeout" in text or "timed out" in text:
        return _("The LLM request timed out. Try a shorter question or try again.")
    if (
        "rate limit" in text
        or "429" in text
        or "throttl" in text
        or type(exc).__name__ == "ModelThrottledException"
    ):
        return _(
            "OpenAI rate limit reached for this API key. "
            "Wait a minute and try again, or switch the Assistant to Ollama in LLM settings."
        )
    if settings.DEBUG:
        return f"{_assistant_error_user_message()} ({type(exc).__name__}: {exc})"
    return _assistant_error_user_message()


def run_company_assistant_response(
    company: Company,
    user: AbstractBaseUser,
    user_content: str,
    *,
    conversation_history: str = "",
) -> str:
    """
    Answer using server-side tool gathering, then one structured LLM call.

    Works for both Ollama and OpenAI (native tool-calling + structured output is unreliable).
    """
    language_code = activate_user_language(user)
    llm_cfg = get_llm_settings_for_assistant(company.idea_request)
    config_err = validate_llm_settings(llm_cfg)
    if config_err:
        from django.utils.translation import gettext as _

        return _("Unable to connect to AI. %(error)s") % {"error": config_err}

    model = get_model_for_assistant(company.idea_request)
    if model is None:
        from django.utils.translation import gettext as _

        return _("Unable to connect to AI. Check provider configuration in LLM settings.")

    system = _system_prompt(
        has_history=bool(conversation_history),
        language_code=language_code,
    )
    bootstrap = _bootstrap_context(company)
    history_block = f"\n\n{conversation_history}\n\n" if conversation_history else "\n\n"

    try:
        tool_names = select_tools_for_question(user_content)
        use_web = "search_web" in tool_names
        db_tool_names = [n for n in tool_names if n != "search_web"]
        gathered = execute_assistant_tools(company, user, db_tool_names)
        if use_web:
            web_block = gather_web_search_for_assistant(
                model,
                company,
                user_content,
                max_chars=ASSISTANT_WEB_SEARCH_MAX_CHARS,
            )
            gathered = (
                f"{gathered}\n\n### search_web\n{web_block}".strip()
                if gathered
                else f"### search_web\n{web_block}"
            )
        logger.info(
            "company_assistant prompt company=%s tools=%s web_search=%s context_chars=%s history_chars=%s",
            company.pk,
            tool_names,
            use_web,
            len(gathered),
            len(conversation_history),
        )
        user_prompt = (
            f"{bootstrap}"
            f"{history_block}"
            f"--- Tool results (use only this data) ---\n{gathered}\n\n"
            f"Current user question: {user_content}"
        )
        from django.utils.translation import gettext as _

        out, _usage = _run_structured_output_direct(
            model,
            "company_assistant",
            system,
            user_prompt,
            ChatResponse,
        )

        if out and hasattr(out, "response"):
            return out.response or _("No response generated.")
        return str(out) if out else _("No response generated.")
    except Exception as exc:
        logger.exception("Company assistant failed for company %s", company.pk)
        return _user_facing_error(exc, provider=llm_cfg.provider)
