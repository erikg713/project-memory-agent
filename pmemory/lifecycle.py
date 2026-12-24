"""Design -> code -> review -> merge lifecycle, each stage pulling a context
pack; merge gate = review clean or waivers recorded with reasons.
Plus the metrics log for before/after measurement.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

STAGES = ("design", "code", "review", "merge")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Feature:
    def __init__(self, path: str | Path, data: dict):
        self.path, self.data = Path(path), data

    @classmethod
    def create(cls, path: str | Path, name: str, task: str) -> "Feature":
        f = cls(path, {"name": name, "task": task, "stage": "design",
                       "history": [{"stage": "design", "at": _now()}],
                       "review": None, "waivers": []})
        f.save()
        return f

    @classmethod
    def load(cls, path: str | Path) -> "Feature":
        p = Path(path)
        if not p.exists():
            raise ValueError(f"feature file not found: {p} (create it first)")
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"feature file is not valid JSON ({p}): {exc}") from exc
        if data.get("stage") not in STAGES:
            raise ValueError(f"feature stage invalid: {data.get('stage')!r}")
        data.setdefault("waivers", []); data.setdefault("history", [])
        return cls(path, data)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(self.data, indent=2) + "\n")
            os.replace(tmp, self.path)
        except BaseException:
            try: os.unlink(tmp)
            except FileNotFoundError: pass
            raise

    def stage_context(self, pack, token_budget: int = 2000) -> dict:
        from .retrieval import context_pack
        return context_pack(pack, f"{self.data['name']} {self.data['task']} {self.data['stage']}",
                            token_budget=token_budget)

    def advance(self, to: str) -> dict:
        if to not in STAGES:
            raise ValueError(f"unknown stage {to!r}; stages are {STAGES}")
        cur = STAGES.index(self.data["stage"])
        if STAGES.index(to) != cur + 1:
            raise ValueError(f"cannot move {self.data['stage']} -> {to}; stages are sequential {STAGES}")
        if to == "merge":
            gate = self.merge_gate()
            if not gate["allowed"]:
                raise ValueError(f"merge gate blocked: {gate['reason']}")
        self.data["stage"] = to
        self.data["history"].append({"stage": to, "at": _now()})
        self.save()
        return self.data

    def record_review(self, result: dict) -> None:
        self.data["review"] = {"clean": result["clean"],
                               "violations": result["violations"], "at": _now()}
        self.save()

    def add_waiver(self, rule_id: str, reason: str, by: str = "") -> None:
        if not reason.strip():
            raise ValueError("waiver requires a reason")
        self.data["waivers"].append({"rule_id": rule_id, "reason": reason, "by": by, "at": _now()})
        self.save()

    def merge_gate(self) -> dict:
        review = self.data.get("review")
        if not review:
            return {"allowed": False, "reason": "no review recorded"}
        if review["clean"]:
            return {"allowed": True, "reason": "review clean"}
        waived = {w["rule_id"] for w in self.data["waivers"]}
        unwaived = [v for v in review["violations"] if v["rule_id"] not in waived]
        if unwaived:
            return {"allowed": False,
                    "reason": f"{len(unwaived)} unwaived violation(s): {[v['rule_id'] for v in unwaived]}"}
        return {"allowed": True, "reason": "all violations waived with reasons"}


class Metrics:
    """Append-only JSONL: violations, rework rounds, repeated prompts, tokens."""
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def log(self, event: str, **fields) -> dict:
        rec = {"event": event, "at": _now(), **fields}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec

    def report(self) -> dict:
        rows = []
        if self.path.exists():
            rows = []
            for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # corrupt line skipped, never crashes the report
        def total(key):
            return sum(r.get(key, 0) for r in rows if isinstance(r.get(key), (int, float)))
        before = [r for r in rows if r.get("phase") == "before"]
        after = [r for r in rows if r.get("phase") == "after"]
        def agg(subset, key):
            return sum(r.get(key, 0) for r in subset if isinstance(r.get(key), (int, float)))
        return {
            "events": len(rows),
            "violations_found": total("violations"),
            "rework_rounds": total("rework_rounds"),
            "repeated_prompts": total("repeated_prompts"),
            "tokens_packed": total("tokens_used"),
            "tokens_saved_vs_full_dump": total("tokens_saved"),
            "before_vs_after": {
                "before": {"violations": agg(before, "violations"),
                           "rework_rounds": agg(before, "rework_rounds"),
                           "repeated_prompts": agg(before, "repeated_prompts")},
                "after": {"violations": agg(after, "violations"),
                          "rework_rounds": agg(after, "rework_rounds"),
                          "repeated_prompts": agg(after, "repeated_prompts")},
            },
        }
