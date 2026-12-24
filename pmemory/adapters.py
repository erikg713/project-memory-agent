"""Generate every agent's rules file from the ONE datapack. No drift by design:
Claude Code, Cursor, Codex and Gemini files are renderings, never sources.
Drift check diffs what's on disk against what the datapack would generate.
"""
from __future__ import annotations

from pathlib import Path

TARGETS = {
    "claude": "CLAUDE.md",
    "cursor": ".cursor/rules/project-memory.mdc",
    "codex": "AGENTS.md",
    "gemini": "GEMINI.md",
}
HEADER = "<!-- GENERATED from project-memory datapack v{version}. Do not edit by hand; edit the datapack and regenerate. -->"


def render_rules(pack, agent: str) -> str:
    d = pack.data
    lines = [HEADER.format(version=d.get("version", 1)),
             f"# Project memory ({agent}) — {d.get('project','project')}", "",
             "These standards, decisions and lessons are the team's shared memory.",
             "Follow them; if a task conflicts with one, surface the conflict instead of silently breaking it.", ""]
    if d.get("standards",[]):
        lines.append("## Standards")
        for s in d.get("standards",[]):
            lines.append(f"- [{s['id']}] ({s['severity']}, scope {', '.join(s.get('scope',['**/*']))}) {s['text']}")
            if s.get("rationale"):
                lines.append(f"  - Why: {s['rationale']}")
        lines.append("")
    if d.get("decisions",[]):
        lines.append("## Architecture decisions")
        for a in d.get("decisions",[]):
            lines.append(f"- [{a['id']}] {a['title']}: {a['decision']}")
            if a.get("consequences"):
                lines.append(f"  - Consequences: {a['consequences']}")
        lines.append("")
    if d.get("lessons",[]):
        lines.append("## Lessons (mistakes already paid for — do not repeat)")
        for l in d.get("lessons",[]):
            lines.append(f"- [{l['id']}] {l['title']}: broke: {l['broke']} fix: {l['fix']} guardrail: {l['guardrail']}")
        lines.append("")
    if d.get("conventions",[]):
        lines.append("## Conventions")
        for c in d.get("conventions",[]):
            lines.append(f"- [{c['id']}] {c['text']}")
        lines.append("")
    return "\n".join(lines)


def generate_all(pack, root: str | Path) -> dict[str, str]:
    root = Path(root).resolve()
    written = {}
    for agent, rel in TARGETS.items():
        dest = (root / rel).resolve()
        if root not in dest.parents:
            raise ValueError(f"generated path escapes root: {rel}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_text(render_rules(pack, agent), encoding="utf-8")
        tmp.replace(dest)
        written[agent] = str(dest)
    return written


def drift_check(pack, root: str | Path) -> dict:
    """Report per-agent divergence: missing file, missing rule ids, stale version."""
    root = Path(root)
    all_ids = [r["id"] for r in pack.all_records()]
    report = {}
    for agent, rel in TARGETS.items():
        dest = root / rel
        if not dest.exists():
            report[agent] = {"file": rel, "status": "missing", "missing_ids": all_ids}
            continue
        content = dest.read_text(encoding="utf-8", errors="replace")
        missing = [rid for rid in all_ids if rid not in content]
        expected = render_rules(pack, agent)
        status = "in_sync" if content == expected else ("stale_or_edited" if missing else "edited_but_complete")
        report[agent] = {"file": rel, "status": status, "missing_ids": missing}
    report["in_sync"] = all(v["status"] == "in_sync" for v in report.values() if isinstance(v, dict))
    return report
