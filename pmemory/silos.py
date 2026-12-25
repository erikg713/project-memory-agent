"""Anti-silo tooling: live sync watch, one-command session capture,
multi-project registry, and three-way datapack merge for team edits.

The datapack is the team's memory, not any one tool's. Rules files are
renderings; when one drifts (hand edit, stale checkout, another agent),
sync regenerates it from the datapack and reports the event.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .adapters import TARGETS, drift_check, generate_all
from .store import KINDS, Datapack, DatapackError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _file_hash(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sync_once(pack, root, *, auto_fix: bool = True) -> dict:
    """One drift check; regenerate drifted rules files when auto_fix."""
    before = drift_check(pack, root)
    drifted = [a for a, v in before.items()
               if isinstance(v, dict) and v["status"] != "in_sync"]
    regenerated = {}
    if drifted and auto_fix:
        regenerated = generate_all(pack, root)
    after = drift_check(pack, root)
    return {"checked_at": _now(), "drifted_agents": drifted,
            "regenerated": sorted(regenerated) if drifted and auto_fix else [],
            "in_sync": after["in_sync"], "detail": after}


def sync_watch(pack, root, *, iterations: int = 10, interval_seconds: float = 5.0,
               auto_fix: bool = True, sleep=time.sleep,
               on_event=None) -> dict:
    """Poll rules files + datapack; regenerate on drift. Bounded by
    iterations so it is testable and never an unbounded daemon by default;
    pass a large iteration count for a long-running watcher."""
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    events = []
    last_pack_hash = _file_hash(Path(pack.path))
    for i in range(iterations):
        pack_hash = _file_hash(Path(pack.path))
        pack_changed = pack_hash != last_pack_hash
        if pack_changed:
            pack = Datapack.load(pack.path)  # teammate/session updated memory
            last_pack_hash = pack_hash
        result = sync_once(pack, root, auto_fix=auto_fix)
        if result["drifted_agents"] or pack_changed:
            event = {"iteration": i, "datapack_changed": pack_changed, **result}
            events.append(event)
            if on_event:
                on_event(event)
        if i < iterations - 1:
            sleep(interval_seconds)
    return {"iterations": iterations, "events": events,
            "final_in_sync": drift_check(pack, root)["in_sync"],
            "targets": TARGETS}


def capture(pack, kind: str, title: str, *, text: str = "", agent: str = "",
            session: str = "", source: str = "", tags=None,
            severity: str = "high") -> dict:
    """One-command session capture with provenance. kind: lesson|decision|
    standard|convention. This is how a decision made in one agent's
    session reaches every other agent: record it once, regenerate."""
    provenance = source or (f"captured {_now()}"
                            + (f" by {agent}" if agent else "")
                            + (f" session {session}" if session else ""))
    tags = list(tags or []) + (["captured"] if "captured" not in (tags or []) else [])
    if kind == "lesson":
        rec = pack.add_lesson(title, broke=text, agent=agent, tags=tags,
                              source=provenance, severity=severity)
    elif kind == "decision":
        rec = pack.add_decision(title, decision=text, tags=tags, source=provenance)
    elif kind == "standard":
        rec = pack.add_standard(text or title, title=title, severity=severity,
                                tags=tags, source=provenance)
    elif kind == "convention":
        rec = pack.add_convention(text or title, title=title, tags=tags,
                                  source=provenance)
    else:
        raise DatapackError(f"kind must be lesson|decision|standard|convention, got {kind!r}")
    return {"captured": rec, "provenance": provenance,
            "next": "run `pmemory sync` (or generate) so every agent's rules file inherits it"}


class Registry:
    """Multi-project datapack registry: one JSON file, name -> datapack path."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = {"projects": {}}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise DatapackError(f"registry is not valid JSON: {exc}") from exc
            self.data.setdefault("projects", {})

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def register(self, name: str, datapack_path) -> dict:
        if not name.strip():
            raise DatapackError("project name must be non-empty")
        pack = Datapack.load(datapack_path)  # validates; raises cleanly
        entry = {"datapack": str(Path(datapack_path).resolve()),
                 "project": pack.data.get("project", name),
                 "records": len(pack.all_records()),
                 "datapack_version": pack.data.get("version"),
                 "registered_at": _now()}
        self.data["projects"][name] = entry
        self._save()
        return entry

    def list(self) -> dict:
        out = {}
        for name, entry in self.data["projects"].items():
            live = dict(entry)
            try:
                pack = Datapack.load(entry["datapack"])
                live.update(records=len(pack.all_records()),
                            datapack_version=pack.data.get("version"),
                            status="ok")
            except DatapackError as exc:
                live.update(status=f"unavailable: {exc}")
            out[name] = live
        return out

    def resolve(self, name: str) -> Datapack:
        entry = self.data["projects"].get(name)
        if not entry:
            raise DatapackError(
                f"unknown project {name!r}; registered: {sorted(self.data['projects'])}")
        return Datapack.load(entry["datapack"])

    def remove(self, name: str) -> dict:
        if name not in self.data["projects"]:
            raise DatapackError(f"unknown project {name!r}")
        removed = self.data["projects"].pop(name)
        self._save()
        return {"removed": name, "was": removed}


def _by_id(data: dict) -> dict:
    out = {}
    for kind in KINDS:
        for rec in data.get(kind, []):
            out[rec["id"]] = (kind, rec)
    return out


def merge_datapacks(base: dict, ours: dict, theirs: dict, *,
                    strategy: str = "report") -> dict:
    """Three-way merge by record id. strategy: report (conflicts listed,
    ours kept), ours, theirs. Additions from either side always merge;
    deletions merge only when the other side did not modify the record;
    both-modified and delete-vs-modify are conflicts, never silent."""
    if strategy not in ("report", "ours", "theirs"):
        raise ValueError(f"strategy must be report|ours|theirs, got {strategy!r}")
    b, o, t = _by_id(base), _by_id(ours), _by_id(theirs)
    merged, conflicts, stats = {}, [], {"added": 0, "updated": 0,
                                        "deleted": 0, "unchanged": 0}
    for rid in sorted(set(b) | set(o) | set(t)):
        in_b, in_o, in_t = rid in b, rid in o, rid in t
        if in_o and in_t and o[rid][1] == t[rid][1]:
            merged[rid] = o[rid]; stats["unchanged"] += 1; continue
        if not in_b:  # added on one or both sides
            if in_o and in_t:
                conflicts.append({"id": rid, "type": "both_added_differently",
                                  "ours_title": o[rid][1].get("title"),
                                  "theirs_title": t[rid][1].get("title")})
                merged[rid] = t[rid] if strategy == "theirs" else o[rid]
            else:
                merged[rid] = o[rid] if in_o else t[rid]
            stats["added"] += 1; continue
        if in_o and in_t:
            o_changed, t_changed = o[rid][1] != b[rid][1], t[rid][1] != b[rid][1]
            if o_changed and t_changed:
                conflicts.append({"id": rid, "type": "both_modified",
                                  "ours_title": o[rid][1].get("title"),
                                  "theirs_title": t[rid][1].get("title")})
                merged[rid] = t[rid] if strategy == "theirs" else o[rid]
            elif t_changed:
                merged[rid] = t[rid]; stats["updated"] += 1
            elif o_changed:
                merged[rid] = o[rid]; stats["updated"] += 1
            else:
                merged[rid] = o[rid]; stats["unchanged"] += 1
            continue
        # deleted on one side
        survivor = o.get(rid) or t.get(rid)
        if survivor and survivor[1] != b[rid][1]:
            conflicts.append({"id": rid, "type": "delete_vs_modify",
                              "survivor_title": survivor[1].get("title")})
            if strategy != "report":
                keep = (strategy == "ours" and in_o) or (strategy == "theirs" and in_t)
                if keep:
                    merged[rid] = survivor
                else:
                    stats["deleted"] += 1
            else:
                merged[rid] = survivor  # report mode never silently deletes
        else:
            stats["deleted"] += 1
    data = {k: ours.get(k) for k in ("schema_version", "project", "created")}
    data["version"] = max(int(ours.get("version", 0)),
                          int(theirs.get("version", 0))) + 1
    for kind in KINDS:
        data[kind] = [rec for rid, (k, rec) in sorted(merged.items()) if k == kind]
    return {"data": data, "conflicts": conflicts, "stats": stats,
            "strategy": strategy,
            "records_merged": sum(len(data[k]) for k in KINDS)}
