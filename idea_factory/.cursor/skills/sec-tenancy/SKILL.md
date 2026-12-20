---
name: sec-tenancy
description: Company-isolation rules for Idea Factory (TEN-001 to TEN-006). Use when editing company, task, file, agent, discussion, assistant, or S3 code. The company id comes from verified access, object keys stay under the company prefix, and a user of company A must not read company B.
---

# Company isolation (TEN-001 – TEN-006)

Idea Factory isolates data by `Company`, not by PostgreSQL RLS. One compromised view must reach one company.

## TEN-001 — Company comes from a verified source
- Resolve the company with `get_company_for_user(request.user, company_pk)`.
- Never take `company_id` from a form body, query string, or model output as the tenant boundary.
- Unknown or foreign companies answer 404.

## TEN-002 — Every company row stays scoped
- Query through `company.tasks`, `company.agents`, `company.stored_files`, or `filter(company=company)`.
- Soft-deleted tasks/files use `all_objects` only for staff.
- Do not add a cross-company list for non-staff users.

## TEN-003 — Secrets
- `OPENAI_API_KEY`, DB password, AWS keys, and Google OAuth secrets stay in env / `.env`. They are service secrets, not per-company secrets.
- Never put a company owner's Google refresh token in logs, templates, or agent prompts.

## TEN-004 — Objects and files
- Storage keys are `companies/<company_id>/<slug>/...` from `build_storage_key`. Reject `..` and user-supplied keys.
- Download views re-check company + task ownership before reading S3 or local media.

## TEN-005 — Caches and process state
- Do not keep company rows, file bytes, or tokens in module-level dicts keyed only by id.
- Assistant tool context is built per request for that company and user.

## TEN-006 — Two-company test
- A new company-scoped view or file path needs a test: user A cannot open company B's task, file, or download URL.
