---
name: sec-agents
description: Agent containment rules for Idea Factory (AGT-001 to AGT-006). Use when editing Strands agents, tools, URL fetch, web research, task execution, consortiums, file creation, or assistant actions. Keep credentials out of prompts, treat model output as untrusted, and require a person to approve consequential writes.
---

# Agent containment (AGT-001 – AGT-006)

`sec-ai` covers prompts and outputs. This skill covers what an agent process can reach.

## AGT-001 — Credentials stay outside the model
- API keys stay in env. Never put `OPENAI_API_KEY`, AWS keys, or Google tokens in a system prompt, task description, or tool result.
- Agents do not receive raw DB credentials. Django code loads company data and passes text context.

## AGT-002 — Code decides tool use
- Tools are registered in Python (`apps/agents/tools.py`, assistant tools). The model picks a tool and arguments, never the company, user, or storage key.
- Bound loops: consortium caps (4 invited, 2 specialists), ticker task caps, assistant char budgets.
- A schema mismatch or tool failure is a failure, not a guessed success.

## AGT-003 — Egress is narrow
- Fetch model- or user-influenced URLs through `apps/agents/safe_fetch.py` (https, public hosts only, capped redirects and size).
- Do not add a second ad-hoc `requests.get(user_url)` path.

## AGT-004 — Block the exits
- After reading company data, agents must not send that data to an arbitrary URL.
- Render model text as text. Assistant Markdown goes through `assistant_markdown` allowlisting. Do not mark model HTML safe.

## AGT-005 — Untrusted files
- User uploads and idea PDFs are untrusted. Validate extension and size. Extract text in app code; do not execute file contents.
- Agent-created files are text only and stored under the company/task prefix.

## AGT-006 — A person confirms consequential actions
- Company assistant proposed actions stay pending until the owner/admin approves.
- Consortium specialists and file writes are recorded on the task; they do not change billing, users, or other companies.
