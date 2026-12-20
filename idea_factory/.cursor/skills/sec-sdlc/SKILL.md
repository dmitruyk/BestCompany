---
name: sec-sdlc
description: Dependency, Docker, environment, and release hygiene for Idea Factory (SDL-001 to SDL-004). Use when editing requirements.txt, Dockerfile, docker-compose, settings, .env.example, or preparing a release. Pin dependencies, keep DEBUG off in production, and do not bake live secrets into public images.
---

# Secure development lifecycle (SDL-001 – SDL-004)

## SDL-001 — Baseline
- No `eval`/`exec`, `pickle`, `yaml.load`, `shell=True`, or disabled TLS verification.
- Use Django auth, CSRF, and the ORM.

## SDL-002 — Dependencies
- Add packages to `requirements.txt` with a minimum version. Prefer maintained libraries (`boto3`, `pypdf`, `ddgs`).
- Do not vendor unreviewed code.

## SDL-003 — Environments
- `DJANGO_DEBUG`, DB, and API keys come from env. Do not sniff the hostname to decide production.
- Tests use synthetic data, not production dumps.

## SDL-004 — Release
- Production: `DJANGO_DEBUG=false`, real `DJANGO_SECRET_KEY`, no default admin password left unchanged.
- The private registry image may contain `.env`; never push it to a public registry.
- Migrations are created locally and applied on container start; do not run `makemigrations` in production.
