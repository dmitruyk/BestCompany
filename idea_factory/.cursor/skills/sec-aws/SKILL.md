---
name: sec-aws
description: GCS/S3, Docker, and runtime credential rules for Idea Factory (SEC-010 to SEC-012). Use when editing file storage, object keys, downloads, Dockerfile, docker-compose, or cloud env vars. Generate keys server-side, check company ownership before download, and keep host credentials out of images.
---

# S3 and runtime credentials (SEC-010 – SEC-012)

## SEC-010 — Least privilege
- The app needs S3 read/write on the configured bucket prefix only. Do not add broad `s3:*` on `*`.
- Runtime credentials come from env or the instance role, not from committed files.

## SEC-011 — S3 object access
- Build keys with `build_storage_key` under `companies/<company_id>/<slug>/`.
- GCS objects use the `idea-factory/` prefix in the shared bucket.
- Validate filename, extension, and size before save (`apps/ideas/file_storage.py`).
- Download only after company + task/report ownership checks. Never accept a raw storage key from the user.
- Soft delete marks the row; it does not make the object world-readable.
- Keep the GCS JSON in `secrets/` (gitignored). Do not commit it.

## SEC-012 — Container credentials
- Do not `COPY` real `.env` secrets into a public image. The current Dockerfile copies `.env` for this private deploy path — never push that image to a public registry.
- Do not mount `~/.aws` into the container.
- Local media fallback is for development when `AWS_STORAGE_BUCKET_NAME` is empty.
