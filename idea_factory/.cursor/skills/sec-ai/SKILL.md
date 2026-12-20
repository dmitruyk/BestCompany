---
name: sec-ai
description: LLM security rules for Idea Factory (AI-001 to AI-005). Use when editing prompts, Strands agents, OpenAI/Ollama providers, structured output schemas, model routing, or tool definitions. Keep system prompts separate from user input, validate model output, and authorize tool calls in code.
---

# AI system security (AI-001 – AI-005)

## AI-001 — Prompt / input separation
- Put standing instructions in `system_prompt`. Put task text, files, search results, and prior turns in the user prompt as delimited data.
- Do not let a request override the system prompt, model ceiling, or tool list.
- Company files, web pages, and user uploads are untrusted data.

## AI-002 — Model output is untrusted
- Parse with Pydantic schemas (`apps/agents/schemas.py`). Reject or fail the run on mismatch.
- Never pass model output to `eval`, a shell, raw SQL, a file path, or `|safe` HTML.
- `needs_human`, assignment, and company id are decided in code, not trusted from free text.

## AI-003 — Tools, authorization, logging
- Re-check company scope inside any tool that reads or writes data.
- Record task LLM runs on `TaskAgentRun` (model, tokens, cost, prompts). Redact secrets from those snapshots.
- Cap consortium size and ticker work so a prompt cannot fan out unbounded spend.

## AI-004 — Prompt structure and cost
- Keep the static system prefix stable. Put company ids, timestamps, and task text after it.
- OpenAI workload routing (`apps/agents/model_router.py`) must not exceed the configured ceiling.
- Log model id, tokens, and `estimated_cost_usd` when a task run is recorded.

## AI-005 — Change visibility
- A model, prompt, or tool change is a behavior change. Note it in the PR and keep routing/catalog updates together.
