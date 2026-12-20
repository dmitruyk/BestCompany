---
name: sec-data-handling
description: Secrets, PII, cache, and error-disclosure rules for Idea Factory (SEC-005, SEC-006, SEC-014, SEC-015). Use when editing settings, .env handling, logs, error pages, Google tokens, or any code that touches credentials or personal data.
---

# Secrets, logs, cache, errors (SEC-005, SEC-006, SEC-014, SEC-015)

## SEC-005 — Secrets
- Load `OPENAI_API_KEY`, `DB_PASSWORD`, AWS keys, and Google client secrets from the environment.
- Never commit real keys. `.env.example` uses placeholders only.
- Tests must not embed live credential shapes as one literal.

## SEC-006 — Sensitive data in logs
- Redact tokens, passwords, and OAuth responses. Do not log full request bodies or uploaded files.

## SEC-014 — Cache isolation
- If you cache company or user data, key by company and user and set a TTL. Do not use a process-global cache of assistant answers across users.

## SEC-015 — Errors
- Users see generic messages. Details go to the log with secrets redacted.
- `DEBUG=false` in production. Do not return stack traces or SQL to the browser.
