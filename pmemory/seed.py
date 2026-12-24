"""Seed Erik's real standards/decisions. Every record cites its source file;
nothing invented. Sources verified 2026-12-24 in ~/MEMORY.md and agent trees.
"""
from .store import Datapack


def seed_erik(path: str) -> Datapack:
    pack = Datapack.init(path, project="Erik projects (Sentenial-X et al.)")
    S = "~/MEMORY.md (standing rules, verified 2026-12-24)"
    pack.add_standard(
        "Everything built is REAL: 100% correct apps with real-world value, no simulations or placeholders, always launch ready. Where a part needs Erik's key/account/tap, name that exact gate instead of faking it.",
        title="Real, not simulated", severity="critical", tags=["quality", "launch"],
        forbidden_patterns=[r"\bTODO:\s*implement\b", r"fake[_ ]pass", r"mock_auth"],
        rationale="Erik, 2026-11-11 / 2026-12-06", source=S)
    pack.add_standard(
        "Secrets never go in chat or in .md files. MCP secrets come from env/.env, never hardcoded.",
        title="No secrets in chat, markdown, or code", severity="critical",
        scope=["**/*.md", "**/*.py", "**/*.js", "**/*.ts"],
        forbidden_patterns=[r"(?i)(api[_-]?key|secret|password)\s*=\s*['\"][A-Za-z0-9_\-]{16,}['\"]"],
        tags=["security", "secrets"], source=S)
    pack.add_standard(
        "Security code fails closed: missing operator key, webhook secret, or attestation means refuse (401/503), never allow.",
        title="Fail closed", severity="critical", tags=["security", "sentenial-x"],
        rationale="Sentenial-X production pattern: operator-gated reads, webhook fail-closed pending WEBHOOK_SECRET",
        source="~/MEMORY.md Sentenial-X production state")
    pack.add_standard(
        "Pi cannot be first in a Pi app's name; use Pi at the end or absent (e.g. Plinko-on-Pi).",
        title="Pi naming rule", severity="high", tags=["pi", "naming"], source=S)
    pack.add_standard(
        "Pi apps stay separate: Pi is for Pi. Do not fold Pi apps into the AI ecosystem/platform or other non-Pi products.",
        title="Pi apps separate", severity="high", tags=["pi", "architecture"],
        rationale="Erik, 2026-12-15", source=S)
    pack.add_standard(
        "Distinct products stay distinct, including data and accounts: separate databases/payment accounts per product; combine only on Erik's explicit say-so.",
        title="Separate products, databases, accounts", severity="high",
        tags=["architecture", "data"],
        rationale="Revenue Rescue separation 2026-12-18; separate Atlas databases 2026-12-20",
        source=S)
    pack.add_standard(
        "Mode-gated modules: passive mode never triggers auth testing or exploitation; scope is enforced by the platform, dry-run means zero network traffic.",
        title="Mode gating and dry-run discipline", severity="high",
        tags=["security", "x-vector", "pentest"],
        rationale="X-Vector Pro 2026.1 spec Erik pasted 2026-12-23, audited/built same day",
        source="~/workspace/your_files/x-vector-pro-audit-2026-12-23.md")
    pack.add_standard(
        "Tests required: every fix ships with tests; run the full suite before calling it done, report the count.",
        title="Tests with every change", severity="medium", tags=["quality", "tests"],
        rationale="Sentenial-X hardening loop pattern (suite 686/686, 2026-12-23)", source=S)
    pack.add_decision(
        "Sentenial-X is the sole goal until 100% production and sellable",
        context="Many open projects competing for attention; income is the driver.",
        decision="Superseding focus (2026-12-17): Sentenial-X 24/7 until full production/sellable; other projects wait unless Erik redirects or a deadline/money/security item forces a ping.",
        consequences="Explicit redirects still get built, then return to Sentenial-X.",
        tags=["priority", "sentenial-x"], source=S)
    pack.add_decision(
        "Vendor-neutral project memory over Meko/Alfred",
        context="ContextCon hackathon problem shape: agents start from zero, rules drift. Erik skipped the hackathon 2026-12-21, then asked for his own agent 2026-12-24.",
        decision="Build vendor-neutral datapack + adapters; no Meko/Alfred dependency, no hackathon submission.",
        consequences="Works with Claude Code, Cursor, Codex, Gemini from one source.",
        tags=["agents", "memory"], source="Erik, 2026-12-24 chat")
    pack.add_lesson(
        "Empty search proves nothing",
        broke="Bare Gmail CLI searches missed Erik's main mailbox; real UPS hire mail was withheld three times as 'fabricated' (2026-12-14).",
        fix="Always pass explicit --account; re-search the explicit source before calling a record nonexistent.",
        guardrail="Never call mail/a record nonexistent from a bare or empty result; say unverified until the explicit source is checked.",
        agent="Flint", tags=["gmail", "verification"], source="~/AGENTS.md lessons")
    pack.add_lesson(
        "Root .env in a public repo is a live credential leak",
        broke="Palace of Quests backend/.env with verified live credentials in a public repo; Pi wallet seed compromised (2026-12-11). X-Vector-Pro root .env found 2026-12-23.",
        fix="Rotate first, then purge/untrack; check every repo root for .env by name only, never read values.",
        guardrail="Never commit .env; scan repos for .env presence before push.",
        agent="Flint", tags=["security", "secrets", "git"],
        forbidden_patterns=[r"^\.env$"], source=S)
    pack.add_convention(
        "Report state honestly: local / staged / launch-mode / live are different words; name the exact gate that remains.",
        title="Honest state labels", tags=["reporting"], source=S)
    return pack
