---
name: sec-logging
description: Logging and audit rules for Idea Factory (LOG-001 to LOG-006). Use when editing loggers, company history, task agent runs, ticker logs, or security-relevant handlers. Log actor, action, and outcome; never log secrets or full prompts that contain credentials.
---

# Logging and audit (LOG-001 – LOG-006)

Cite the LOG ID on each finding. SEC-006 covers what must never be logged.

## LOG-001 / LOG-002 — Format and schema
- Use `logging.getLogger(__name__)`.
- Pass values as `%s` args or structured extras so user text cannot forge a new log line.
- Security-relevant events carry actor, object id, operation, and outcome.

## LOG-003 — Events that must be logged
- Login failure, access denied, task delete/restore, file delete, assistant action approve, LLM settings change.
- A caught failure on those paths still records outcome=failure.

## LOG-005 — Integrity
- `CompanyHistoryEntry` and `TaskAgentRun` are the product audit trail for company work. Keep them append-only from app code.

## LOG-006 — Levels
- No `print` on production paths.
- Do not log API keys, session cookies, Google tokens, or full uploaded file bytes.
- Production stays at INFO unless diagnosing; DEBUG must not dump prompts that include secrets.
