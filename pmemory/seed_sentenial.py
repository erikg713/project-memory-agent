"""Seed a Sentenial-X datapack from Erik's real, cited records.

Sources: ~/MEMORY.md and the 2026-12-25 API audit. No secrets, no
invented standards. Staged only: generating rules files from this pack
does not push anything to the Sentenial-X repo — that is Erik's call.
"""
from .store import Datapack

M = "~/MEMORY.md (verified 2026-12-24/25)"
AUDIT = "~/workspace/your_files/sentenial-x-api-audit-2026-12-25.md"


def seed_sentenial_x(path: str) -> Datapack:
    pack = Datapack.init(path, project="Sentenial-X")
    pack.add_standard(
        "Security code fails closed: missing operator key, webhook secret, or "
        "attestation means refuse (401/503), never allow. Unset env must never "
        "fall back to a known credential.",
        title="Fail closed, no fallback secrets", severity="critical",
        tags=["security", "auth", "sentenial-x"],
        forbidden_patterns=[r"(?i)(api[_-]?key|secret|password)\s*=\s*os\.environ\.get\([^,]+,\s*['\"][^'\"]+['\"]\)"],
        rationale="2026-12-25 audit found three hardcoded fallback secrets; "
                  "unset env was a known credential, not fail-closed.",
        source=AUDIT)
    pack.add_standard(
        "Defensive only: Sentenial-X finds what an AI attacker finds first, then "
        "Premium applies fixes/honeypots/quarantine. No exploit execution, no "
        "run-exploit-against-target endpoints, no WormGPT branding in the "
        "sellable product — adversary-emulation planning and vuln/KEV "
        "inventory are the defensive equivalents.",
        title="Defensive-only product boundary", severity="critical",
        tags=["security", "product", "sentenial-x"],
        rationale="Erik 2026-12-17 add-ons; audit reframing 2026-12-25.",
        source=M)
    pack.add_standard(
        "Every registered route requires auth. Middleware that is defined but "
        "never added, or unimportable, is no auth. Compare keys with "
        "compare_digest, never !=. Debug/status dumps are operator-gated.",
        title="Auth on every route, constant-time compare", severity="critical",
        tags=["security", "auth", "api"],
        rationale="2026-12-25 audit: no auth on any registered route; "
                  "orchestrator execute and /debug/status were open.",
        source=AUDIT)
    pack.add_standard(
        "Secrets never in chat, markdown, code, or committed env files. Check "
        "repo roots for .env presence by name only, never read values. A "
        "committed env file means rotate everything in it first.",
        title="No secrets in repo or chat; rotate on exposure", severity="critical",
        scope=["**/*.md", "**/*.py", "**/*.js", "**/*.ts"],
        forbidden_patterns=[r"(?i)(api[_-]?key|secret|password)\s*=\s*['\"][A-Za-z0-9_\-]{16,}['\"]"],
        rationale=".env.development committed at Sentenial-X repo root "
                  "(872 B, values unread), found 2026-12-25.",
        source=AUDIT)
    pack.add_standard(
        "Scan boundary: only Erik's LAN (10.0.0.0/24), his own servers, and "
        "registered/authorized targets, with the authorized target written "
        "into the command itself. Unconfirmed ranges are not scanned.",
        title="Authorized-target scan boundary", severity="critical",
        tags=["security", "scanning", "authorization"], source=M)
    pack.add_standard(
        "Everything built is REAL and launch ready: no simulations, "
        "placeholders, mock auth, or fabricated metrics. Where a part needs "
        "Erik's key/account/tap, name that exact gate instead of faking it. "
        "Report state honestly: local / staged / launch-mode / live.",
        title="Real, launch-ready, honest state labels", severity="critical",
        tags=["quality", "launch", "reporting"],
        forbidden_patterns=[r"\bTODO:\s*implement\b", r"fake[_ ]pass", r"mock_auth"],
        rationale="Erik 2026-11-11 / 2026-12-06; audit found fabricated mock "
                  "metrics (1,337 threats blocked) in api/server.py.",
        source=M)
    pack.add_standard(
        "Distinct products stay distinct, including data and accounts: "
        "Sentenial-X has its own Atlas database/cluster/user and its own "
        "Stripe account. Key, webhook secret, and prices must all come from "
        "the Sentenial-X Stripe account, never Rat Trap's.",
        title="Separate database and payment account per product",
        severity="high", tags=["architecture", "data", "billing"],
        rationale="Separate Atlas databases ordered 2026-12-20; Stripe "
                  "account mismatch found in production state.",
        source=M)
    pack.add_standard(
        "Tests with every change: run the full suite before calling it done "
        "and report the count. Hardening fixes ship with regression tests; "
        "the local agent suite was 689/689 on 2026-12-24.",
        title="Tests with every change, report the count", severity="high",
        tags=["quality", "tests"], source=M)
    pack.add_decision(
        "Sentenial-X is the sole goal until 100% production and sellable",
        context="Many open projects; income is the driver.",
        decision="Superseding focus 2026-12-17: stop/slow AI attacks by "
                 "finding what an AI attacker finds first, for everyone "
                 "(home/phone/Wi-Fi/SMB/enterprise), licensable, Premium "
                 "apply-fixes/honeypots/quarantine. Other projects wait "
                 "unless Erik redirects or a deadline/money/security item "
                 "forces a ping.",
        consequences="Explicit redirects still get built, then return to Sentenial-X.",
        tags=["priority", "product"], source=M)
    pack.add_decision(
        "Pricing: Free / Home $29.95 (<=10 endpoints) / Business $6.99 per "
        "endpoint (min 10) / Enterprise custom",
        context="Checkout-first sequence to afford the team.",
        decision="Approved by Erik 2026-12-19. Checkout stays off until "
                 "STRIPE_SECRET_KEY + STRIPE_WEBHOOK_SECRET from the "
                 "Sentenial-X Stripe account are set in Vercel Production "
                 "by Erik (paste-only, never chat), then redeploy/verify/test.",
        consequences="Billing verified false until that gate; never claim "
                     "checkout is open before it.",
        tags=["pricing", "billing", "gate"], source=M)
    pack.add_decision(
        "Premium enforcement is dry-run until gated infrastructure exists",
        context="Apply-fixes/honeypots/quarantine and Wi-Fi blocking need a "
                "real enforcement point.",
        decision="Premium runs dry-run; live blocking waits on enforcement "
                 "IPv4 + allowlist. Agent webhook stays fail-closed pending "
                 "WEBHOOK_SECRET.",
        consequences="No claim of live blocking before the gate is met.",
        tags=["premium", "enforcement", "gate"], source=M)
    pack.add_lesson(
        "README described an API that did not exist",
        broke="2026-12-25 audit: api/server.py was a shell heredoc saved as "
              "the file (quickstart/Docker could not run), documented "
              "endpoints did not exist at those paths, auth middleware was "
              "never added and unimportable.",
        fix="Audit docs against the real tree before deploy/sell claims; "
            "contract-test every documented endpoint.",
        guardrail="Never call an API production-grade from its README; "
                  "verify entrypoint, auth, and endpoints in code.",
        agent="Flint", tags=["api", "docs", "verification"], source=AUDIT)
    pack.add_lesson(
        "Empty search proves nothing",
        broke="Bare Gmail CLI searches missed Erik's main mailbox; real UPS "
              "hire mail was withheld three times as 'fabricated' (2026-12-14).",
        fix="Always pass explicit --account; re-search the explicit source "
            "before calling a record nonexistent.",
        guardrail="Never call a record nonexistent from a bare/empty result; "
                  "say unverified until the explicit source is checked.",
        agent="Flint", tags=["verification", "gmail"],
        source="~/AGENTS.md lessons")
    pack.add_lesson(
        "GitHub file reads can be stale without a ref",
        broke="Ref-less get_file_contents after a merge showed pre-merge "
              "content, causing a redundant re-push (2026-12-12).",
        fix="Verify post-push/merge contents at the full 40-char commit SHA.",
        guardrail="Abbreviated SHAs fail as refs; pin verification reads.",
        agent="Flint", tags=["github", "verification"],
        source="~/AGENTS.md lessons")
    pack.add_convention(
        "Name the exact gate that remains (key, account, tap, host) in every "
        "status report; 'done' without the gate named is not done.",
        title="Name the exact remaining gate", tags=["reporting"], source=M)
    return pack
