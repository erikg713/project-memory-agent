"""Seed a Sentenial-X datapack from the owner's cited records.

Public-safe edition: standards and boundaries are kept, but specific
pricing, payment-account gates, audit dates/findings, network ranges,
and other owner-private specifics are generalized. Private detail
stays in the owner's local records, never in this public seed.
Generating rules files from this pack does not push anything to the
Sentenial-X repo — that is the owner's call.
"""
from .store import Datapack

M = "owner records (private, cited locally)"
AUDIT = "owner security audit (private, cited locally)"


def seed_sentenial_x(path: str) -> Datapack:
    pack = Datapack.init(path, project="Sentenial-X")
    pack.add_standard(
        "Security code fails closed: missing operator key, webhook secret, or "
        "attestation means refuse (401/503), never allow. Unset env must never "
        "fall back to a known credential.",
        title="Fail closed, no fallback secrets", severity="critical",
        tags=["security", "auth", "sentenial-x"],
        forbidden_patterns=[r"(?i)(api[_-]?key|secret|password)\s*=\s*os\.environ\.get\([^,]+,\s*['\"][^'\"]+['\"]\)"],
        rationale="A security audit found hardcoded fallback secrets; "
                  "unset env was a known credential, not fail-closed.",
        source=AUDIT)
    pack.add_standard(
        "Defensive only: Sentenial-X finds what an AI attacker finds first, then "
        "Premium applies fixes/honeypots/quarantine. No exploit execution, no "
        "run-exploit-against-target endpoints, no offensive branding in the "
        "sellable product — adversary-emulation planning and vuln/KEV "
        "inventory are the defensive equivalents.",
        title="Defensive-only product boundary", severity="critical",
        tags=["security", "product", "sentenial-x"],
        rationale="Owner product direction; audit reframing.",
        source=M)
    pack.add_standard(
        "Every registered route requires auth. Middleware that is defined but "
        "never added, or unimportable, is no auth. Compare keys with "
        "compare_digest, never !=. Debug/status dumps are operator-gated.",
        title="Auth on every route, constant-time compare", severity="critical",
        tags=["security", "auth", "api"],
        rationale="A security audit found registered routes without auth "
                  "and an open debug/status surface.",
        source=AUDIT)
    pack.add_standard(
        "Secrets never in chat, markdown, code, or committed env files. Check "
        "repo roots for .env presence by name only, never read values. A "
        "committed env file means rotate everything in it first.",
        title="No secrets in repo or chat; rotate on exposure", severity="critical",
        scope=["**/*.md", "**/*.py", "**/*.js", "**/*.ts"],
        forbidden_patterns=[r"(?i)(api[_-]?key|secret|password)\s*=\s*['\"][A-Za-z0-9_\-]{16,}['\"]"],
        rationale="A committed env file was found at a repo root "
                  "(values unread) during audit.",
        source=AUDIT)
    pack.add_standard(
        "Scan boundary: only the owner's own network, the owner's own "
        "servers, and registered/authorized targets, with the authorized "
        "target written into the command itself. Unconfirmed ranges are "
        "not scanned.",
        title="Authorized-target scan boundary", severity="critical",
        tags=["security", "scanning", "authorization"], source=M)
    pack.add_standard(
        "Everything built is REAL and launch ready: no simulations, "
        "placeholders, mock auth, or fabricated metrics. Where a part needs "
        "the owner's key/account/action, name that exact gate instead of "
        "faking it. Report state honestly: local / staged / launch-mode / live.",
        title="Real, launch-ready, honest state labels", severity="critical",
        tags=["quality", "launch", "reporting"],
        forbidden_patterns=[r"\bTODO:\s*implement\b", r"fake[_ ]pass", r"mock_auth"],
        rationale="Owner standing rule; an audit found fabricated mock "
                  "metrics in a server entrypoint.",
        source=M)
    pack.add_standard(
        "Distinct products stay distinct, including data and accounts: "
        "each product has its own database/cluster/user and its own "
        "payment account. API key, webhook secret, and prices must all "
        "come from the same product's payment account, never another "
        "product's.",
        title="Separate database and payment account per product",
        severity="high", tags=["architecture", "data", "billing"],
        rationale="Separate databases ordered by the owner; a payment "
                  "account mismatch was found in production state.",
        source=M)
    pack.add_standard(
        "Tests with every change: run the full suite before calling it done "
        "and report the count. Hardening fixes ship with regression tests.",
        title="Tests with every change, report the count", severity="high",
        tags=["quality", "tests"], source=M)
    pack.add_decision(
        "Sentenial-X is the sole goal until 100% production and sellable",
        context="Many open projects; income is the driver.",
        decision="Superseding focus: stop/slow AI attacks by finding what "
                 "an AI attacker finds first, for everyone "
                 "(home/phone/Wi-Fi/SMB/enterprise), licensable, Premium "
                 "apply-fixes/honeypots/quarantine. Other projects wait "
                 "unless the owner redirects or a deadline/money/security "
                 "item forces a ping.",
        consequences="Explicit redirects still get built, then return to Sentenial-X.",
        tags=["priority", "product"], source=M)
    pack.add_decision(
        "Pricing: tiered plans approved; checkout gated on payment setup",
        context="Checkout-first sequence to afford the team. Specific "
                "prices are owner-private and live in the payment "
                "provider, not in this public datapack.",
        decision="Tiered pricing is owner-approved. Checkout stays off "
                 "until the payment-provider credentials for this "
                 "product's own account are set in production by the "
                 "owner (paste-only, never chat), then redeploy/verify/test.",
        consequences="Billing is verified off until that gate; never claim "
                     "checkout is open before it.",
        tags=["pricing", "billing", "gate"], source=M)
    pack.add_decision(
        "Premium enforcement is dry-run until gated infrastructure exists",
        context="Apply-fixes/honeypots/quarantine and network blocking "
                "need a real enforcement point.",
        decision="Premium runs dry-run; live blocking waits on a real "
                 "enforcement point plus an allowlist. The agent webhook "
                 "stays fail-closed pending its secret.",
        consequences="No claim of live blocking before the gate is met.",
        tags=["premium", "enforcement", "gate"], source=M)
    pack.add_lesson(
        "README described an API that did not exist",
        broke="An audit found the documented entrypoint could not run, "
              "documented endpoints did not exist at those paths, and "
              "auth middleware was never added and unimportable.",
        fix="Audit docs against the real tree before deploy/sell claims; "
            "contract-test every documented endpoint.",
        guardrail="Never call an API production-grade from its README; "
                  "verify entrypoint, auth, and endpoints in code.",
        agent="assistant", tags=["api", "docs", "verification"], source=AUDIT)
    pack.add_lesson(
        "Empty search proves nothing",
        broke="Bare mail searches missed the main mailbox; real mail was "
              "withheld as 'fabricated'.",
        fix="Always search the explicit account/source; re-search before "
            "calling a record nonexistent.",
        guardrail="Never call a record nonexistent from a bare/empty result; "
                  "say unverified until the explicit source is checked.",
        agent="assistant", tags=["verification", "mail"],
        source="owner lessons (private, cited locally)")
    pack.add_lesson(
        "GitHub file reads can be stale without a ref",
        broke="A ref-less file read after a merge showed pre-merge "
              "content, causing a redundant re-push.",
        fix="Verify post-push/merge contents at the full 40-char commit SHA.",
        guardrail="Abbreviated SHAs fail as refs; pin verification reads.",
        agent="assistant", tags=["github", "verification"],
        source="owner lessons (private, cited locally)")
    pack.add_convention(
        "Name the exact gate that remains (key, account, action, host) in "
        "every status report; 'done' without the gate named is not done.",
        title="Name the exact remaining gate", tags=["reporting"], source=M)
    return pack
