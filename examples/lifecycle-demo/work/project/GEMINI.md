<!-- GENERATED from project-memory datapack v19. Do not edit by hand; edit the datapack and regenerate. -->
# Project memory (gemini) — Sentenial-X

These standards, decisions and lessons are the team's shared memory.
Follow them; if a task conflicts with one, surface the conflict instead of silently breaking it.

## Standards
- [standard-fail-closed-no-fallback-secrets-095d50] (critical, scope **/*) Security code fails closed: missing operator key, webhook secret, or attestation means refuse (401/503), never allow. Unset env must never fall back to a known credential.
  - Why: 2026-12-25 audit found three hardcoded fallback secrets; unset env was a known credential, not fail-closed.
- [standard-defensive-only-product-boundary-7e475f] (critical, scope **/*) Defensive only: Sentenial-X finds what an AI attacker finds first, then Premium applies fixes/honeypots/quarantine. No exploit execution, no run-exploit-against-target endpoints, no WormGPT branding in the sellable product — adversary-emulation planning and vuln/KEV inventory are the defensive equivalents.
  - Why: Erik 2026-12-17 add-ons; audit reframing 2026-12-25.
- [standard-auth-on-every-route-constant-time-compare-2df7a8] (critical, scope **/*) Every registered route requires auth. Middleware that is defined but never added, or unimportable, is no auth. Compare keys with compare_digest, never !=. Debug/status dumps are operator-gated.
  - Why: 2026-12-25 audit: no auth on any registered route; orchestrator execute and /debug/status were open.
- [standard-no-secrets-in-repo-or-chat-rotate-on-exposure-58502b] (critical, scope **/*.md, **/*.py, **/*.js, **/*.ts) Secrets never in chat, markdown, code, or committed env files. Check repo roots for .env presence by name only, never read values. A committed env file means rotate everything in it first.
  - Why: .env.development committed at Sentenial-X repo root (872 B, values unread), found 2026-12-25.
- [standard-authorized-target-scan-boundary-a8fd05] (critical, scope **/*) Scan boundary: only Erik's LAN (10.0.0.0/24), his own servers, and registered/authorized targets, with the authorized target written into the command itself. Unconfirmed ranges are not scanned.
- [standard-real-launch-ready-honest-state-labels-9135fb] (critical, scope **/*) Everything built is REAL and launch ready: no simulations, placeholders, mock auth, or fabricated metrics. Where a part needs Erik's key/account/tap, name that exact gate instead of faking it. Report state honestly: local / staged / launch-mode / live.
  - Why: Erik 2026-11-11 / 2026-12-06; audit found fabricated mock metrics (1,337 threats blocked) in api/server.py.
- [standard-separate-database-and-payment-account-per-produc-105abe] (high, scope **/*) Distinct products stay distinct, including data and accounts: Sentenial-X has its own Atlas database/cluster/user and its own Stripe account. Key, webhook secret, and prices must all come from the Sentenial-X Stripe account, never Rat Trap's.
  - Why: Separate Atlas databases ordered 2026-12-20; Stripe account mismatch found in production state.
- [standard-tests-with-every-change-report-the-count-6d8988] (high, scope **/*) Tests with every change: run the full suite before calling it done and report the count. Hardening fixes ship with regression tests; the local agent suite was 689/689 on 2026-12-24.
- [standard-never-log-invite-or-activation-codes-005dfe] (critical, scope **/*) Never log invite_code or activation_code values; they are credentials.

## Architecture decisions
- [decision-sentenial-x-is-the-sole-goal-until-100-productio-52335d] Sentenial-X is the sole goal until 100% production and sellable: Superseding focus 2026-12-17: stop/slow AI attacks by finding what an AI attacker finds first, for everyone (home/phone/Wi-Fi/SMB/enterprise), licensable, Premium apply-fixes/honeypots/quarantine. Other projects wait unless Erik redirects or a deadline/money/security item forces a ping.
  - Consequences: Explicit redirects still get built, then return to Sentenial-X.
- [decision-pricing-free-home-29-95-10-endpoints-business-6--cad446] Pricing: Free / Home $29.95 (<=10 endpoints) / Business $6.99 per endpoint (min 10) / Enterprise custom: Approved by Erik 2026-12-19. Checkout stays off until STRIPE_SECRET_KEY + STRIPE_WEBHOOK_SECRET from the Sentenial-X Stripe account are set in Vercel Production by Erik (paste-only, never chat), then redeploy/verify/test.
  - Consequences: Billing verified false until that gate; never claim checkout is open before it.
- [decision-premium-enforcement-is-dry-run-until-gated-infra-7c8c18] Premium enforcement is dry-run until gated infrastructure exists: Premium runs dry-run; live blocking waits on enforcement IPv4 + allowlist. Agent webhook stays fail-closed pending WEBHOOK_SECRET.
  - Consequences: No claim of live blocking before the gate is met.
- [decision-invite-and-activation-codes-are-credentials-338cbf] Invite and activation codes are credentials: Treat invite_code and activation_code as credentials: never log them, never let them leave the tenant boundary, egress must block those kinds.

## Lessons (mistakes already paid for — do not repeat)
- [lesson-readme-described-an-api-that-did-not-exist-5344c5] README described an API that did not exist: broke: 2026-12-25 audit: api/server.py was a shell heredoc saved as the file (quickstart/Docker could not run), documented endpoints did not exist at those paths, auth middleware was never added and unimportable. fix: Audit docs against the real tree before deploy/sell claims; contract-test every documented endpoint. guardrail: Never call an API production-grade from its README; verify entrypoint, auth, and endpoints in code.
- [lesson-empty-search-proves-nothing-820ffa] Empty search proves nothing: broke: Bare Gmail CLI searches missed Erik's main mailbox; real UPS hire mail was withheld three times as 'fabricated' (2026-12-14). fix: Always pass explicit --account; re-search the explicit source before calling a record nonexistent. guardrail: Never call a record nonexistent from a bare/empty result; say unverified until the explicit source is checked.
- [lesson-github-file-reads-can-be-stale-without-a-ref-e3ffdc] GitHub file reads can be stale without a ref: broke: Ref-less get_file_contents after a merge showed pre-merge content, causing a redundant re-push (2026-12-12). fix: Verify post-push/merge contents at the full 40-char commit SHA. guardrail: Abbreviated SHAs fail as refs; pin verification reads.

## Conventions
- [convention-name-the-exact-remaining-gate-a2621e] Name the exact gate that remains (key, account, tap, host) in every status report; 'done' without the gate named is not done.
