---
name: sec-auth
description: Authentication and authorization rules for Idea Factory (SEC-001 to SEC-004). Use when editing Django views, URL routes, access helpers, login/session code, staff gates, or any company/task/file ownership check. Verify login by default, check company ownership before every access, and never trust client-supplied identity.
---

# Auth and authorization (SEC-001 – SEC-004)

Cite the SEC ID on each finding. Access helpers live in `apps/core/access.py`.

## SEC-001 — Authentication
- Every app view requires `@login_required` unless it is an explicit public page (`login`, favicon).
- Staff-only pages use `user_passes_test` / `is_app_admin`. Fail closed when the user is anonymous.
- Management commands and the ticker are not public HTTP endpoints.

## SEC-002 — Authorization / ownership / IDOR
- After login, load companies with `get_company_for_user` and ideas with `get_idea_for_user`. Never `get_object_or_404(Company, pk=...)` without the access queryset.
- Tasks, files, discussions, and assistant threads must belong to that company. A UUID in the URL is not proof of access.
- Return 404 (via the access helper) when the caller cannot see the resource. Staff may see soft-deleted rows; other users may not.
- Task updates use `user_can_update_task` / `user_can_reassign_task` / `user_can_manage_company`.

## SEC-003 — User-controlled identity
- Derive user, role, company, and staff status from `request.user` and server-side membership, never from POST/query/header values.
- Do not accept `owner_id`, `company_id`, or `is_staff` from the client as authorization.

## SEC-004 — Tokens
- This app uses Django sessions, not JWTs. Keep session auth centralized. Google Calendar OAuth tokens stay on `UserProfile` and are never accepted from the browser as identity.
