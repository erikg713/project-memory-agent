<!-- GENERATED from project-memory datapack v19. Do not edit by hand; edit the datapack and regenerate. -->
# Project memory (gemini) — Sentenial-X

These standards, decisions and lessons are the team's shared memory.
Follow them; if a task conflicts with one, surface the conflict instead of silently breaking it.

## Standards
- [standard-fail-closed-no-fallback-secrets-f974c6] (critical, scope **/*) Security code fails closed: missing operator key, webhook secret, or attestation means refuse (401/503), never allow. Unset env must never fall back to a known credential.
  - Why: A security audit found hardcoded fallback secrets; unset env was a known credential, not fail-closed.
- [standard-defensive-only-product-boundary-f092e7] (critical, scope **/*) Defensive only: Sentenial-X finds what an AI attacker finds first, then Premium applies fixes/honeypots/quarantine. No exploit execution, no run-exploit-against-target endpoints, no offensive branding in the sellable product — adversary-emulation planning and vuln/KEV inventory are the defensive equivalents.
  - Why: Owner product direction; audit reframing.
- [standard-auth-on-every-route-constant-time-compare-ede79b] (critical, scope **/*) Every registered route requires auth. Middleware that is defined but never added, or unimportable, is no auth. Compare keys with compare_digest, never !=. Debug/status dumps are operator-gated.
  - Why: A security audit found registered routes without auth and an open debug/status surface.
- [standard-no-secrets-in-repo-or-chat-rotate-on-exposure-06d8c0] (critical, scope **/*.md, **/*.py, **/*.js, **/*.ts) Secrets never in chat, markdown, code, or committed env files. Check repo roots for .env presence by name only, never read values. A committed env file means rotate everything in it first.
  - Why: A committed env file was found at a repo root (values unread) during audit.
- [standard-authorized-target-scan-boundary-7ce845] (critical, scope **/*) Scan boundary: only the owner's own network, the owner's own servers, and registered/authorized targets, with the authorized target written into the command itself. Unconfirmed ranges are not scanned.
- [standard-real-launch-ready-honest-state-labels-53cc7a] (critical, scope **/*) Everything built is REAL and launch ready: no simulations, placeholders, mock auth, or fabricated metrics. Where a part needs the owner's key/account/action, name that exact gate instead of faking it. Report state honestly: local / staged / launch-mode / live.
  - Why: Owner standing rule; an audit found fabricated mock metrics in a server entrypoint.
- [standard-separate-database-and-payment-account-per-produc-1ebae3] (high, scope **/*) Distinct products stay distinct, including data and accounts: each product has its own database/cluster/user and its own payment account. API key, webhook secret, and prices must all come from the same product's payment account, never another product's.
  - Why: Separate databases ordered by the owner; a payment account mismatch was found in production state.
- [standard-tests-with-every-change-report-the-count-48f097] (high, scope **/*) Tests with every change: run the full suite before calling it done and report the count. Hardening fixes ship with regression tests.
- [standard-never-log-invite-or-activation-codes-8152b5] (critical, scope **/*) Never log invite_code or activation_code values; they are credentials.

## Architecture decisions
- [decision-sentenial-x-is-the-sole-goal-until-100-productio-017538] Sentenial-X is the sole goal until 100% production and sellable: Superseding focus: stop/slow AI attacks by finding what an AI attacker finds first, for everyone (home/phone/Wi-Fi/SMB/enterprise), licensable, Premium apply-fixes/honeypots/quarantine. Other projects wait unless the owner redirects or a deadline/money/security item forces a ping.
  - Consequences: Explicit redirects still get built, then return to Sentenial-X.
- [decision-pricing-tiered-plans-approved-checkout-gated-on--9ef27f] Pricing: tiered plans approved; checkout gated on payment setup: Tiered pricing is owner-approved. Checkout stays off until the payment-provider credentials for this product's own account are set in production by the owner (paste-only, never chat), then redeploy/verify/test.
  - Consequences: Billing is verified off until that gate; never claim checkout is open before it.
- [decision-premium-enforcement-is-dry-run-until-gated-infra-e55b6d] Premium enforcement is dry-run until gated infrastructure exists: Premium runs dry-run; live blocking waits on a real enforcement point plus an allowlist. The agent webhook stays fail-closed pending its secret.
  - Consequences: No claim of live blocking before the gate is met.
- [decision-invite-and-activation-codes-are-credentials-afd205] Invite and activation codes are credentials: Treat invite_code and activation_code as credentials: never log them, never let them leave the tenant boundary, egress must block those kinds.

## Lessons (mistakes already paid for — do not repeat)
- [lesson-readme-described-an-api-that-did-not-exist-53f069] README described an API that did not exist: broke: An audit found the documented entrypoint could not run, documented endpoints did not exist at those paths, and auth middleware was never added and unimportable. fix: Audit docs against the real tree before deploy/sell claims; contract-test every documented endpoint. guardrail: Never call an API production-grade from its README; verify entrypoint, auth, and endpoints in code.
- [lesson-empty-search-proves-nothing-da8fa1] Empty search proves nothing: broke: Bare mail searches missed the main mailbox; real mail was withheld as 'fabricated'. fix: Always search the explicit account/source; re-search before calling a record nonexistent. guardrail: Never call a record nonexistent from a bare/empty result; say unverified until the explicit source is checked.
- [lesson-github-file-reads-can-be-stale-without-a-ref-4ee6e5] GitHub file reads can be stale without a ref: broke: A ref-less file read after a merge showed pre-merge content, causing a redundant re-push. fix: Verify post-push/merge contents at the full 40-char commit SHA. guardrail: Abbreviated SHAs fail as refs; pin verification reads.

## Conventions
- [convention-name-the-exact-remaining-gate-7f91c4] Name the exact gate that remains (key, account, action, host) in every status report; 'done' without the gate named is not done.
