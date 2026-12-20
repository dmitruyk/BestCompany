---
name: sec-input
description: Injection and unsafe input rules for Idea Factory (SEC-009). Use when editing forms, ORM queries, file uploads, JSON payloads, templates, or shell/management commands. Validate with allowlists, use the Django ORM, and never concatenate user input into queries, commands, or HTML.
---

# Injection and unsafe input (SEC-009)

- Validate uploads with extension and size allowlists. Parse JSON only after size and type checks.
- Use the Django ORM. No string-built SQL.
- Escape template output. Model or user text is not `|safe` unless it went through the assistant Markdown allowlist.
- Do not pass user or model strings to `os.system`, `subprocess` with `shell=True`, or `eval`.
- Management command arguments are untrusted; validate UUIDs before lookup.
