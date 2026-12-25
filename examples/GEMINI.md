<!-- GENERATED from project-memory datapack v14. Do not edit by hand; edit the datapack and regenerate. -->
# Project memory (gemini) — Erik projects (Sentenial-X et al.)

These standards, decisions and lessons are the team's shared memory.
Follow them; if a task conflicts with one, surface the conflict instead of silently breaking it.

## Standards
- [standard-real-not-simulated-91115a] (critical, scope **/*) Everything built is REAL: 100% correct apps with real-world value, no simulations or placeholders, always launch ready. Where a part needs Erik's key/account/tap, name that exact gate instead of faking it.
  - Why: Erik, 2026-11-11 / 2026-12-06
- [standard-no-secrets-in-chat-markdown-or-code-f3b9b9] (critical, scope **/*.md, **/*.py, **/*.js, **/*.ts) Secrets never go in chat or in .md files. MCP secrets come from env/.env, never hardcoded. A hardcoded API key or secret value in code is a leak, not configuration.
- [standard-fail-closed-3d0f88] (critical, scope **/*) Security code fails closed: missing operator key, webhook secret, or attestation means refuse (401/503), never allow.
  - Why: Sentenial-X production pattern: operator-gated reads, webhook fail-closed pending its secret
- [standard-pi-naming-rule-76efc6] (high, scope **/*) Pi cannot be first in a Pi app's name; use Pi at the end or absent (e.g. Plinko-on-Pi).
- [standard-pi-apps-separate-3c1b7b] (high, scope **/*) Pi apps stay separate: Pi is for Pi. Do not fold Pi apps into the AI ecosystem/platform or other non-Pi products.
  - Why: Erik, 2026-12-15
- [standard-separate-products-databases-accounts-658418] (high, scope **/*) Distinct products stay distinct, including data and accounts: separate databases/payment accounts per product; combine only on Erik's explicit say-so.
  - Why: Owner separation rules for distinct products and databases
- [standard-mode-gating-and-dry-run-discipline-59a2b9] (high, scope **/*) Mode-gated modules: passive mode never triggers auth testing or exploitation; scope is enforced by the platform, dry-run means zero network traffic.
  - Why: X-Vector Pro 2026.1 spec Erik pasted 2026-12-23, audited/built same day
- [standard-tests-with-every-change-4a0f08] (medium, scope **/*) Tests required: every fix ships with tests; run the full suite before calling it done, report the count.
  - Why: Sentenial-X hardening loop pattern

## Architecture decisions
- [decision-sentenial-x-is-the-sole-goal-until-100-productio-3ef102] Sentenial-X is the sole goal until 100% production and sellable: Superseding focus (2026-12-17): Sentenial-X 24/7 until full production/sellable; other projects wait unless Erik redirects or a deadline/money/security item forces a ping.
  - Consequences: Explicit redirects still get built, then return to Sentenial-X.
- [decision-vendor-neutral-project-memory-over-meko-alfred-a9b32c] Vendor-neutral project memory over Meko/Alfred: Build vendor-neutral datapack + adapters; no Meko/Alfred dependency, no hackathon submission.
  - Consequences: Works with Claude Code, Cursor, Codex, Gemini from one source.

## Lessons (mistakes already paid for — do not repeat)
- [lesson-empty-search-proves-nothing-ef4204] Empty search proves nothing: broke: Bare mail searches missed the main mailbox; real mail was withheld as 'fabricated'. fix: Always pass explicit --account; re-search the explicit source before calling a record nonexistent. guardrail: Never call mail/a record nonexistent from a bare or empty result; say unverified until the explicit source is checked.
- [lesson-root-env-in-a-public-repo-is-a-live-credential-l-400280] Root .env in a public repo is a live credential leak: broke: A backend .env with verified live credentials was found in a public repo; wallet seed compromised. Another public repo root .env was found later. fix: Rotate first, then purge/untrack; check every repo root for .env by name only, never read values. guardrail: Never commit .env; scan repos for .env presence before push.

## Conventions
- [convention-honest-state-labels-0eb757] Report state honestly: local / staged / launch-mode / live are different words; name the exact gate that remains.
