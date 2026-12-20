---
name: data-lifecycle
description: Soft-delete and retention rules for Idea Factory tasks, files, and idea attachments (DEL-001 to DEL-003). Use when editing delete/restore views, file storage, admin querysets, or any new store of user or company data. Soft-delete by default, keep admin visibility, and register new stores in the deletion path.
---

# Data deletion and lifecycle (DEL-001 – DEL-003)

## DEL-001 — Deletion semantics
- Tasks, `CompanyStoredFile`, `CompanyAnalyticsReport`, and `IdeaAttachment` use `deleted_at` / `deleted_by`. Default managers hide deleted rows.
- Staff use `all_objects` and can restore. Do not hard-delete from the product UI.
- Soft delete is idempotent: deleting twice leaves the same tombstone.
- A new table or S3 prefix that stores user/company data needs a delete path in the same change.

## DEL-002 — Credentials
- Disconnecting Google Calendar revokes or clears tokens per the existing calendar settings.
- Soft-deleting a task does not leave a public download URL for its files.

## DEL-003 — Evidence
- Record `TASK_DELETED`, `TASK_RESTORED`, `FILE_DELETED` history without file contents.
- Admin must still be able to see deleted requests, tasks, and files.
