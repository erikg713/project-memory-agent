"""Infrastructure efficiency: one file, incremental index, cache,
cost report, and a verified zero-external-services claim.

No database, no vector store, no RAG pipeline, no conversation store:
the datapack JSON + this stdlib package is the whole stack. That claim
is checked by scanning the package's imports, not just asserted.
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
import time
from pathlib import Path

from .retrieval import context_pack, estimate_tokens, render_record
from .store import Datapack, DatapackError, _check_no_secrets

BUNDLE_FORMAT = "pmemory-bundle/1"
NETWORK_MODULES = {"socket", "urllib", "http", "requests", "httpx",
                   "websocket", "websockets", "ftplib", "smtplib", "telnetlib"}


def _canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def export_bundle(pack, path) -> dict:
    """Single-file export: datapack + manifest + SHA-256 checksum."""
    for rec in pack.all_records():
        _check_no_secrets({k: v for k, v in rec.items() if k != "kind"})
    bundle = {
        "format": BUNDLE_FORMAT,
        "project": pack.data.get("project"),
        "datapack_version": pack.data.get("version"),
        "records": len(pack.all_records()),
        "sha256": hashlib.sha256(_canonical(pack.data)).hexdigest(),
        "datapack": pack.data,
    }
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    tmp.replace(dest)
    return {"bundle": str(dest), "records": bundle["records"],
            "sha256": bundle["sha256"], "bytes": dest.stat().st_size}


def import_bundle(bundle_path, datapack_path, *, force: bool = False) -> dict:
    """Verify checksum + secret scan, then write the datapack atomically."""
    src = Path(bundle_path)
    if not src.exists():
        raise DatapackError(f"bundle not found: {src}")
    try:
        bundle = json.loads(src.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatapackError(f"bundle is not valid JSON: {exc}") from exc
    if bundle.get("format") != BUNDLE_FORMAT:
        raise DatapackError(f"unsupported bundle format: {bundle.get('format')!r}")
    data = bundle.get("datapack") or {}
    digest = hashlib.sha256(_canonical(data)).hexdigest()
    if digest != bundle.get("sha256"):
        raise DatapackError("bundle checksum mismatch; refusing to import "
                            "tampered/corrupt memory")
    dest = Path(datapack_path)
    if dest.exists() and not force:
        raise DatapackError(f"{dest} exists; pass force to overwrite")
    pack = Datapack(dest, data)
    for rec in pack.all_records():
        _check_no_secrets({k: v for k, v in rec.items() if k != "kind"})
    dest.parent.mkdir(parents=True, exist_ok=True)
    pack._write_atomic()
    loaded = Datapack.load(dest)
    return {"datapack": str(dest), "records": len(loaded.all_records()),
            "sha256_verified": True, "project": loaded.data.get("project")}


class IncrementalIndex:
    """Index records by content hash; re-index only what changed."""

    def __init__(self):
        self._hashes: dict[str, str] = {}
        self._rendered: dict[str, str] = {}
        self.stats = {"indexed": 0, "skipped_unchanged": 0, "removed": 0,
                      "updates": 0}

    @staticmethod
    def _hash(rec: dict) -> str:
        return hashlib.sha256(_canonical(rec)).hexdigest()

    def update(self, pack) -> dict:
        records = {r["id"]: r for r in pack.all_records()}
        changed = []
        for rid, rec in records.items():
            h = self._hash(rec)
            if self._hashes.get(rid) == h:
                self.stats["skipped_unchanged"] += 1
            else:
                self._hashes[rid] = h
                self._rendered[rid] = render_record(rec)
                self.stats["indexed"] += 1
                changed.append(rid)
        for rid in sorted(set(self._hashes) - set(records)):
            del self._hashes[rid], self._rendered[rid]
            self.stats["removed"] += 1
        self.stats["updates"] += 1
        return {"changed_ids": changed, "records": len(records),
                "stats": dict(self.stats)}

    def full_dump_tokens(self) -> int:
        return estimate_tokens("\n\n".join(self._rendered.values()))


class PackCache:
    """TTL cache keyed by datapack version: any datapack write (version
    bump) invalidates instantly, TTL bounds staleness otherwise."""

    def __init__(self, ttl_seconds: float = 60.0, clock=time.monotonic):
        self.ttl = ttl_seconds
        self.clock = clock
        self._entries: dict[str, tuple] = {}
        self.stats = {"hits": 0, "misses": 0, "invalidations": 0}

    def get_or_compute(self, pack, key: str, compute):
        version = pack.data.get("version")
        entry = self._entries.get(key)
        if entry and entry[0] == version and self.clock() - entry[1] < self.ttl:
            self.stats["hits"] += 1
            return entry[2]
        if entry and entry[0] != version:
            self.stats["invalidations"] += 1
        self.stats["misses"] += 1
        value = compute()
        self._entries[key] = (version, self.clock(), value)
        return value

    def invalidate(self, key: str | None = None):
        if key is None:
            self._entries.clear()
        else:
            self._entries.pop(key, None)


def cost_report(pack, tasks, *, token_budget: int = 800,
                price_per_1k_tokens: float | None = None) -> dict:
    """Tokens (and optionally dollars at a caller-supplied price, labeled
    an assumption) for naive full-dump context vs budgeted packs."""
    rows, naive_total, packed_total = [], 0, 0
    for task in tasks:
        packed = context_pack(pack, task, token_budget=token_budget)
        naive_total += packed["baseline_tokens"]
        packed_total += packed["tokens_used"]
        rows.append({"task": task, "naive_tokens": packed["baseline_tokens"],
                     "packed_tokens": packed["tokens_used"],
                     "tokens_saved": packed["tokens_saved"],
                     "savings_pct": packed["savings_pct"],
                     "gaps": packed["gaps"]})
    report = {
        "tasks": rows, "token_budget": token_budget,
        "naive_total_tokens": naive_total,
        "packed_total_tokens": packed_total,
        "tokens_saved": naive_total - packed_total,
        "savings_pct": round(100.0 * (naive_total - packed_total) / naive_total, 1)
        if naive_total else 0.0,
        "token_estimate": "word/punct-aware estimate, not a vendor tokenizer",
        "external_services": [],
        "stack": "one JSON datapack + stdlib Python; no DB/vector store/RAG service",
    }
    if price_per_1k_tokens is not None:
        report["price_assumption_per_1k_tokens"] = price_per_1k_tokens
        report["naive_cost"] = round(naive_total / 1000 * price_per_1k_tokens, 4)
        report["packed_cost"] = round(packed_total / 1000 * price_per_1k_tokens, 4)
        report["cost_saved"] = round(report["naive_cost"] - report["packed_cost"], 4)
    return report


def verify_zero_external(package_dir=None) -> dict:
    """Scan pmemory imports: stdlib + intra-package only, no network modules.
    langchain_tools may optionally import langchain_core (guarded); that is
    reported, not hidden."""
    root = Path(package_dir) if package_dir else Path(__file__).resolve().parent
    stdlib = sys.stdlib_module_names
    imports, violations, optional = set(), [], set()
    for py in sorted(root.glob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            for name in names:
                imports.add(name)
                if name in NETWORK_MODULES:
                    violations.append(f"{py.name}: network module {name}")
                elif name not in stdlib and name != "pmemory":
                    if name == "langchain_core":
                        optional.add(name)
                    else:
                        violations.append(f"{py.name}: non-stdlib import {name}")
    return {"zero_external_services": not violations,
            "network_modules_found": sorted(i for i in imports if i in NETWORK_MODULES),
            "imports": sorted(imports),
            "optional_guarded_imports": sorted(optional),
            "violations": violations,
            "claim": "datapack JSON + stdlib only; no DB, vector store, "
                     "RAG pipeline, memory or conversation service to run or pay for"}
