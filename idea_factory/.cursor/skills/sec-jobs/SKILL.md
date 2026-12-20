---
name: sec-jobs
description: Background job and high-impact action rules for Idea Factory (SEC-016 to SEC-018). Use when editing the ticker, management commands, autonomous loop, task execution, planning, or admin-only bulk actions. Keep jobs authenticated or process-local, idempotent, and audited.
---

# Jobs and high-risk actions (SEC-016 – SEC-018)

## SEC-016 — Fragile controls
- Staff/admin checks use `is_app_admin` / `user.is_staff`, not hardcoded user ids or emails.
- Do not commit real user PII as fixtures.

## SEC-017 — Ticker and commands
- `run_company_ticker`, task execution, and planning run as management commands / Docker ticker, not as public unauthenticated URLs.
- Jobs must be safe to retry: task execution re-checks runnable state under lock; discussions honor `cancelled`.
- Log start, skip, and failure with company/task ids, not secrets.

## SEC-018 — High-impact actions
- Soft delete, restore, escalate, assistant action approve, and autonomous mode toggles require the right owner/staff check and a history/audit row.
- Users cannot trigger ticker work for another company's arbitrary ids.
