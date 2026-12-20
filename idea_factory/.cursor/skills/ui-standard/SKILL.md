---
name: ui-standard
description: Django template and Tailwind UI rules for Idea Factory. Use when editing apps/web/templates/web, company task pages, forms, or navigation. Reuse base.html component classes, keep CSRF and accessibility attributes, and handle empty and error states.
---

# UI standard

This app uses Django templates and Tailwind (CDN) in `apps/web/templates/web/`.

## Before writing markup
- Extend `base.html`. Reuse `.form-control`, `.btn-primary`, `.btn-secondary`, `.link-nav`, `.link-back`, `.table-scroll`.
- Copy patterns from nearby company pages (`company_task_detail.html`, `company_tasks.html`) instead of inventing a new card style.

## While writing
- Every POST form includes `{% csrf_token %}`.
- Labels, `aria-label`, and visible focus styles stay on controls.
- Show empty states ("No files on this task yet.") and permission denials in the template.
- Staff-only controls (`Deleted`, Restore) stay behind `can_view_deleted` / `is_app_admin`.
- Model or user text is escaped. Do not add `|safe` for agent output.

## After writing
- Check the changed page and any page that shares the same state (task board + task detail + my tasks).
- Confirm keyboard access on new buttons and file inputs.
