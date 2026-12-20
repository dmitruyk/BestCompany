# Idea Factory secure-coding checklist

Cite the rule ID. PERF rules are out of scope here; use the `performance` skill in normal review.

## SEC
- **SEC-001** Login required; staff gates fail closed.
- **SEC-002** `get_company_for_user` / ownership before read or write. UUID is not authorization.
- **SEC-003** Identity from `request.user`, never from the client.
- **SEC-004** Session auth stays centralized. OAuth tokens are not identity.
- **SEC-005** No committed secrets.
- **SEC-006** No tokens, passwords, or file bytes in logs.
- **SEC-007** Outbound URL fetch blocks private/metadata hosts.
- **SEC-008** OAuth state and redirect URIs are server-controlled.
- **SEC-009** ORM only; escaped templates; upload allowlists.
- **SEC-010** Least-privilege AWS use.
- **SEC-011** Server-built S3 keys; ownership before download.
- **SEC-012** No host cloud credentials in images.
- **SEC-013** CSRF on; no wildcard CORS on auth views.
- **SEC-014** Caches keyed by company/user.
- **SEC-015** Generic client errors.
- **SEC-016** No hardcoded admin allowlists.
- **SEC-017** Ticker/commands are not public unauthenticated endpoints.
- **SEC-018** High-impact actions authorized and audited.

## LOG / SDL / AI / DEL / TEN / AGT
- **LOG-001–006** Structured logs, actor/outcome, no secret payloads.
- **SDL-001–004** Safe APIs, pinned deps, env separation, release hygiene.
- **AI-001–005** System/user separation, schema-validated output, authorized tools, cost/model logging.
- **DEL-001–003** Soft delete, restore, history without PII, new stores covered.
- **TEN-001–006** Company from verified access, prefixed object keys, two-company tests.
- **AGT-001–006** No credentials in prompts, capped tools, safe fetch/parse, human approval for consequential actions.
