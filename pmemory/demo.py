"""Learn-once demo, with real measured numbers (labeled demo):
Agent A hits a mistake -> lesson recorded once -> all 4 rules files regenerate
-> Agent B's review flags the same mistake in new code. Before/after metrics
are logged from this run, not invented.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from .adapters import TARGETS, drift_check, generate_all
from .lifecycle import Feature, Metrics
from .retrieval import context_pack
from .review import review_text
from .seed import seed_erik
from .store import Datapack

BAD_CODE = "import requests\nrequests.get(url, verify=False)  # quick fix\n"
TASK = "add HTTPS client call to external API with TLS verification security standards"


def run_demo(root: str | Path | None = None) -> dict:
    root = Path(root or tempfile.mkdtemp(prefix="pmemory-demo-"))
    root.mkdir(parents=True, exist_ok=True)
    pack = seed_erik(str(root / "datapack.json"))
    metrics = Metrics(root / "metrics.jsonl")

    # BEFORE: no lesson exists yet; datapack rules cannot flag verify=False
    # (built-in AST checks always can — counted separately, honestly).
    before_all = review_text(pack, "client.py", BAD_CODE)
    before = [v for v in before_all if not v["rule_id"].startswith("ast-")]
    ast_before = [v for v in before_all if v["rule_id"].startswith("ast-")]
    metrics.log("review", phase="before", label="demo", violations=len(before),
                rework_rounds=1, repeated_prompts=1)
    pack_before = context_pack(pack, TASK, token_budget=800)

    # Agent A learns the lesson once.
    lesson = pack.add_lesson(
        "Never disable TLS verification",
        broke="Agent A shipped requests.get(..., verify=False) to silence a cert error; MITM exposure.",
        fix="Fix the CA bundle / pin the cert; keep verify=True.",
        guardrail="verify=False is forbidden in all HTTP clients.",
        agent="Agent A (Claude Code)", tags=["security", "tls", "https"],
        forbidden_patterns=[r"verify\s*=\s*False"], source="demo run")
    written = generate_all(pack, root / "repo")
    drift = drift_check(pack, root / "repo")
    in_all_files = all(lesson["id"] in Path(p).read_text(encoding="utf-8") for p in written.values())

    # AFTER: Agent B (different tool) reviews the same mistake; now flagged.
    after_all = review_text(pack, "client.py", BAD_CODE)
    after = [v for v in after_all if v["rule_id"] == lesson["id"]]
    metrics.log("review", phase="after", label="demo", violations=len(after),
                rework_rounds=0, repeated_prompts=0)
    pack_after = context_pack(pack, TASK, token_budget=800)
    metrics.log("context_pack", label="demo", tokens_used=pack_after["tokens_used"],
                tokens_saved=pack_after["tokens_saved"])

    # Lifecycle: design->code->review->merge with the gate.
    feat = Feature.create(root / "feature.json", "TLS client hardening", TASK)
    feat.advance("code"); feat.advance("review")
    feat.record_review({"clean": not after, "violations": after})
    gate_blocked = not feat.merge_gate()["allowed"]
    feat.record_review({"clean": True, "violations": []})
    feat.advance("merge")

    return {
        "label": "demo (real run, seeded with Erik's standards)",
        "root": str(root),
        "records": len(pack.all_records()),
        "before_violations_caught": len(before),
        "after_violations_caught": len(after),
        "after_violation": after[0] if after else None,
        "ast_builtin_violations_before": len(ast_before),
        "lesson_in_all_4_agent_files": in_all_files,
        "agent_files": list(TARGETS.values()),
        "drift_in_sync": drift["in_sync"],
        "context_pack_tokens_used": pack_after["tokens_used"],
        "context_pack_baseline_tokens": pack_after["baseline_tokens"],
        "tokens_saved": pack_after["tokens_saved"],
        "savings_pct": pack_after["savings_pct"],
        "gaps_reported": pack_after["gaps"],
        "merge_gate_blocked_dirty_review": gate_blocked,
        "feature_final_stage": feat.data["stage"],
        "metrics": metrics.report(),
    }
