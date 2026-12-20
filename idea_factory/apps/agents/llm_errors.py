"""Classify LLM provider failures and build user-facing pipeline errors."""
from __future__ import annotations

QUOTA_MARKERS = (
    "no credits remaining",
    "insufficient_quota",
    "credit_balance_exhausted",
    "exceeded your current quota",
    "billing_hard_limit",
)

OPENAI_QUOTA_USER_MESSAGE = (
    "OpenAI has no credits remaining. Add credits in OpenAI billing, "
    "or switch this request to Ollama in LLM settings with a reachable host "
    "and an installed model, then rerun."
)


def _exception_text(exc: BaseException) -> str:
    parts = [str(exc), type(exc).__name__]
    cause = getattr(exc, "__cause__", None)
    if cause is not None:
        parts.append(str(cause))
        parts.append(type(cause).__name__)
    return " ".join(parts).lower()


def is_openai_quota_exhausted(exc: BaseException) -> bool:
    """True when OpenAI rejected the call because the account has no remaining quota."""
    text = _exception_text(exc)
    return any(marker in text for marker in QUOTA_MARKERS)


def user_facing_pipeline_error(exc: BaseException) -> str:
    """Return a short error for AgentRun.error without stack traces."""
    if is_openai_quota_exhausted(exc):
        return OPENAI_QUOTA_USER_MESSAGE
    return str(exc)
