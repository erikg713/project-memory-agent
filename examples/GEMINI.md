<!-- GENERATED from project-memory datapack v15. Do not edit by hand; edit the datapack and regenerate. -->
# Project memory (gemini) — Erik projects (Sentenial-X et al.)

These standards, decisions and lessons are the team's shared memory.
Follow them; if a task conflicts with one, surface the conflict instead of silently breaking it.

## Standards
- [standard-real-not-simulated-d3bbe8] (critical, scope **/*) Everything built is REAL: 100% correct apps with real-world value, no simulations or placeholders, always launch ready. Where a part needs Erik's key/account/tap, name that exact gate instead of faking it.
  - Why: Erik, 2026-11-11 / 2026-12-06
- [standard-no-secrets-in-chat-markdown-or-code-43c8ec] (critical, scope **/*.md, **/*.py, **/*.js, **/*.ts) Secrets never go in chat or in .md files. MCP secrets come from env/.env, never hardcoded.
- [standard-fail-closed-5d5b70] (critical, scope **/*) Security code fails closed: missing operator key, webhook secret, or attestation means refuse (401/503), never allow.
  - Why: Sentenial-X production pattern: operator-gated reads, webhook fail-closed pending WEBHOOK_SECRET
- [standard-pi-naming-rule-1bc02d] (high, scope **/*) Pi cannot be first in a Pi app's name; use Pi at the end or absent (e.g. Plinko-on-Pi).
- [standard-pi-apps-separate-63d8eb] (high, scope **/*) Pi apps stay separate: Pi is for Pi. Do not fold Pi apps into the AI ecosystem/platform or other non-Pi products.
  - Why: Erik, 2026-12-15
- [standard-separate-products-databases-accounts-4ca4da] (high, scope **/*) Distinct products stay distinct, including data and accounts: separate databases/payment accounts per product; combine only on Erik's explicit say-so.
  - Why: Revenue Rescue separation 2026-12-18; separate Atlas databases 2026-12-20
- [standard-mode-gating-and-dry-run-discipline-334bab] (high, scope **/*) Mode-gated modules: passive mode never triggers auth testing or exploitation; scope is enforced by the platform, dry-run means zero network traffic.
  - Why: X-Vector Pro 2026.1 spec Erik pasted 2026-12-23, audited/built same day
- [standard-tests-with-every-change-f71e22] (medium, scope **/*) Tests required: every fix ships with tests; run the full suite before calling it done, report the count.
  - Why: Sentenial-X hardening loop pattern (suite 686/686, 2026-12-23)

## Architecture decisions
- [decision-sentenial-x-is-the-sole-goal-until-100-productio-2a346c] Sentenial-X is the sole goal until 100% production and sellable: Superseding focus (2026-12-17): Sentenial-X 24/7 until full production/sellable; other projects wait unless Erik redirects or a deadline/money/security item forces a ping.
  - Consequences: Explicit redirects still get built, then return to Sentenial-X.
- [decision-vendor-neutral-project-memory-over-meko-alfred-ed659e] Vendor-neutral project memory over Meko/Alfred: Build vendor-neutral datapack + adapters; no Meko/Alfred dependency, no hackathon submission.
  - Consequences: Works with Claude Code, Cursor, Codex, Gemini from one source.

## Lessons (mistakes already paid for — do not repeat)
- [lesson-empty-search-proves-nothing-473d79] Empty search proves nothing: broke: Bare Gmail CLI searches missed Erik's main mailbox; real UPS hire mail was withheld three times as 'fabricated' (2026-12-14). fix: Always pass explicit --account; re-search the explicit source before calling a record nonexistent. guardrail: Never call mail/a record nonexistent from a bare or empty result; say unverified until the explicit source is checked.
- [lesson-root-env-in-a-public-repo-is-a-live-credential-l-6685cf] Root .env in a public repo is a live credential leak: broke: Palace of Quests backend/.env with verified live credentials in a public repo; Pi wallet seed compromised (2026-12-11). X-Vector-Pro root .env found 2026-12-23. fix: Rotate first, then purge/untrack; check every repo root for .env by name only, never read values. guardrail: Never commit .env; scan repos for .env presence before push.

## Conventions
- [convention-honest-state-labels-24ce46] Report state honestly: local / staged / launch-mode / live are different words; name the exact gate that remains.
