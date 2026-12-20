---
name: sec-network
description: SSRF, OAuth redirect, and outbound HTTP rules for Idea Factory (SEC-007, SEC-008, SEC-013). Use when editing URL fetch, web research, Google Calendar OAuth, public host settings, or any server-side HTTP client. Allowlist destinations, block internal addresses, and validate OAuth state and redirect URIs.
---

# SSRF, OAuth, and outbound HTTP (SEC-007, SEC-008, SEC-013)

## SEC-007 — SSRF
- Fetch model- or user-influenced URLs through `apps/agents/safe_fetch.py`: https only, reject localhost/private/link-local/metadata IPs, and cap redirects and body size.
- Prefer fixed provider base URLs (OpenAI, Google APIs) over user-controlled full URLs.

## SEC-008 — Redirects and OAuth
- Google Calendar connect uses a server-built redirect URI and `state` bound to the session/user.
- Do not accept `redirect_uri` or `next` from the client unless it is an allowlisted local path.
- `DJANGO_PUBLIC_HOST` and `CSRF_TRUSTED_ORIGINS` are the trusted origins.

## SEC-013 — Browser security
- Keep CSRF middleware on. Do not add wildcard CORS for authenticated views.
