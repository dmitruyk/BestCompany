---
name: secure-coding-review
description: Security-review a Idea Factory diff or PR against SEC, LOG, SDL, AI, DEL, TEN, and AGT rules. Use when the user asks for a security review, secure-coding check, or PR security sign-off. Report findings by rule ID with severity, file, and fix.
---

# Secure coding review

Audit the current diff against [checklist.md](checklist.md). Assume input is hostile, company IDs are guessable, and model output is attacker-influenced.

## How to review
1. Read the checklist.
2. Inspect `git diff` and `git diff --staged`. If both are empty, review `main...HEAD` or the files the user named.
3. Walk each changed file. Confirm auth, company scope, and audit coverage in surrounding code when a hunk is ambiguous.
4. Severity: **Critical** (auth bypass, cross-company read, secret leak, SSRF to metadata, prompt injection that writes another company), **High**, **Medium**, **Low**.

## Output
First line: **PASS**, **PASS WITH NOTES**, or **CHANGES REQUESTED**.

Then a table: Severity | Rule | File | Finding | Fix

End with residual risk and tests that should exist (especially a two-company access test).
