---
name: coding-standards
description: Python and Django coding conventions for Idea Factory. Use when adding modules, views, models, tests, or reviewing readability. Prefer clear names, early returns, Django ORM, and pytest-django tests next to the change.
---

# Coding standards

- Python 3.11, Django apps under `apps/core`, `apps/ideas`, `apps/agents`, `apps/web`.
- Descriptive names. Early returns in views and helpers.
- Business logic lives in `apps/ideas/` or `apps/agents/`, not in templates.
- New models get a migration committed with the code. Default managers hide soft-deleted rows.
- Access checks go through `apps/core/access.py`.
- Tests live in `tests/test_*.py` and use pytest-django fixtures from `tests/conftest.py`.
- Do not add drive-by refactors. Match the surrounding module style.
