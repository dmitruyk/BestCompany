---
name: performance
description: ORM and request-path performance rules for Idea Factory (PERF-001 to PERF-006). Use when editing querysets, task boards, assistant tools, ticker loops, or S3/LLM client construction. Avoid N+1, bound list reads, and do not open a new client or query per row.
---

# Performance (PERF-001 – PERF-006)

Cite the PERF ID on each finding.

## PERF-001 — Indexes and query shape
- Filter and join with `select_related` / `prefetch_related` on task boards, dependencies, and consortium participants.
- Index fields used in company, status, and `deleted_at` filters.

## PERF-002 — Bounded reads
- Paginate or cap lists (assistant tools already cap rows and chars). Do not load every historical task into a prompt.
- Ticker work is capped (`TICKER_TASK_MAX_PER_COMPANY`). Do not run unbounded per-company LLM loops in a request.

## PERF-003 — Query budget
- A company board or assistant turn should stay a small, countable set of queries. An unbounded history dump is a finding.

## PERF-004 — Clients
- Build S3/boto3 and LLM clients once per call path, not once per file or message in a tight loop.

## PERF-005 — Request path
- Assistant tools already run in parallel; keep new tool I/O off the request thread when it can take seconds (existing subprocess pattern).

## PERF-006 — No N+1
- A loop that queries or calls S3 once per task on a company board is an N+1 finding.
