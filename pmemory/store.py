"""Versioned datapack store: standards, decisions (ADRs), lessons, conventions.

One JSON file is the single source of truth. Writes are file-locked (fcntl)
and atomic (temp + rename); adds reload under the lock so concurrent writers
merge instead of clobbering, and a stale copy saving over a newer disk
version raises VersionConflict. Secret-shaped values are refused on add.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

SCHEMA_VERSION = 1
KINDS = ("standards", "decisions", "lessons", "conventions")
SEVERITIES = ("critical", "high", "medium", "low", "info")

_SECRET_SHAPES = [
    re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|token|private[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-/+]{16,}"),
    re.compile(r"\b(sk|ghp|gho|xox[baprs]|AKIA)[-_][A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\b[0-9a-fA-F]{64}\b"),
]


class DatapackError(ValueError):
    """Clean, user-facing datapack error (bad file, bad input, secret)."""


class VersionConflict(DatapackError):
    """Disk version moved past the loaded copy; reload before saving."""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "record"


def _today() -> str:
    return date.today().isoformat()


def _check_no_secrets(record: dict) -> None:
    for key, value in record.items():
        if key in ("forbidden_patterns", "required_patterns", "id", "created"):
            continue
        text = value if isinstance(value, str) else (json.dumps(value) if value else "")
        for rx in _SECRET_SHAPES:
            if rx.search(text):
                raise DatapackError(
                    f"refusing to store secret-shaped value in field '{key}'; "
                    "project memory must never hold secrets — reference the env var name instead")


def _check_scope(scope: list[str]) -> list[str]:
    for pat in scope:
        if not isinstance(pat, str) or not pat.strip():
            raise DatapackError(f"invalid scope pattern: {pat!r}")
        if pat.startswith("/") or ".." in Path(pat).parts:
            raise DatapackError(f"scope pattern escapes the repo (path traversal refused): {pat!r}")
    return scope


def _check_patterns(patterns: list) -> list:
    for pat in patterns:
        spec = pat.get("pattern") if isinstance(pat, dict) else pat
        if not isinstance(spec, str) or not spec:
            raise DatapackError(f"invalid pattern: {pat!r}")
        try:
            re.compile(spec)
        except re.error as exc:
            raise DatapackError(f"invalid regex pattern {spec!r}: {exc}") from exc
    return patterns


def _require(text: str, field_name: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise DatapackError(f"{field_name} must be a non-empty string")
    return text.strip()


def _migrate(data: dict) -> dict:
    version = data.get("schema_version", 0)
    if version == 0:
        data["schema_version"] = 1
        data.setdefault("version", 1)
        data.setdefault("project", "project")
        version = 1
    if version != SCHEMA_VERSION:
        raise DatapackError(
            f"unsupported datapack schema: {version} (this build supports {SCHEMA_VERSION}); "
            "upgrade pmemory or migrate the file")
    for kind in KINDS:
        if not isinstance(data.setdefault(kind, []), list):
            raise DatapackError(f"datapack field '{kind}' must be a list")
    return data


@dataclass
class Datapack:
    path: Path
    data: dict = field(default_factory=dict)
    _loaded_version: int = field(default=0, repr=False)

    @contextlib.contextmanager
    def _locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        with open(lock_path, "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def _read_disk(self) -> dict | None:
        if not self.path.exists():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise DatapackError(f"datapack is not valid JSON ({self.path}): {exc}") from exc
        if not isinstance(raw, dict):
            raise DatapackError(f"datapack must be a JSON object ({self.path})")
        return _migrate(raw)

    def _write_atomic(self) -> None:
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent),
                                   prefix=self.path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(self.data, indent=2) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise

    @classmethod
    def init(cls, path: str | Path, project: str = "project") -> "Datapack":
        pack = cls(Path(path), {
            "schema_version": SCHEMA_VERSION, "project": project, "version": 0,
            "created": _today(),
            "standards": [], "decisions": [], "lessons": [], "conventions": []})
        with pack._locked():
            pack.data["version"] = 1
            pack._write_atomic()
            pack._loaded_version = 1
        return pack

    @classmethod
    def load(cls, path: str | Path) -> "Datapack":
        p = Path(path)
        if not p.exists():
            raise DatapackError(f"datapack not found: {p} (run `pmemory init` first)")
        pack = cls(p)
        pack.data = pack._read_disk()
        pack._loaded_version = int(pack.data.get("version", 0))
        return pack

    def save(self, *, force: bool = False) -> None:
        with self._locked():
            disk = self._read_disk()
            disk_version = int(disk.get("version", 0)) if disk else 0
            if disk and disk_version != self._loaded_version and not force:
                raise VersionConflict(
                    f"datapack changed on disk (loaded v{self._loaded_version}, "
                    f"disk v{disk_version}); reload before saving")
            self.data["version"] = disk_version + 1
            self._write_atomic()
            self._loaded_version = self.data["version"]

    def _add(self, kind: str, record: dict) -> dict:
        _check_no_secrets(record)
        record.setdefault("id", f"{kind[:-1]}-{_slug(record.get('title') or record.get('text',''))}-{uuid.uuid4().hex[:6]}")
        record.setdefault("created", _today())
        with self._locked():
            disk = self._read_disk()
            if disk is not None:
                self.data = disk
            if any(r.get("id") == record["id"] for r in self.data[kind]):
                record["id"] = f"{record['id']}-{uuid.uuid4().hex[:4]}"
            self.data[kind].append(record)
            self.data["version"] = int(self.data.get("version", 0)) + 1
            self._write_atomic()
            self._loaded_version = self.data["version"]
        return record

    def add_standard(self, text: str, *, title: str = "", severity: str = "medium",
                     scope: list[str] | None = None, rationale: str = "",
                     forbidden_patterns: list | None = None,
                     required_patterns: list | None = None,
                     tags: list[str] | None = None, source: str = "") -> dict:
        text = _require(text, "standard text")
        if severity not in SEVERITIES:
            raise DatapackError(f"severity must be one of {SEVERITIES}")
        return self._add("standards", {
            "title": title or text[:60], "text": text, "severity": severity,
            "scope": _check_scope(scope or ["**/*"]), "rationale": rationale,
            "forbidden_patterns": _check_patterns(forbidden_patterns or []),
            "required_patterns": _check_patterns(required_patterns or []),
            "tags": tags or [], "source": source})

    def add_decision(self, title: str, *, context: str = "", decision: str = "",
                     consequences: str = "", supersedes: str | None = None,
                     tags: list[str] | None = None, source: str = "") -> dict:
        return self._add("decisions", {
            "title": _require(title, "decision title"), "context": context,
            "decision": decision, "consequences": consequences, "date": _today(),
            "supersedes": supersedes, "tags": tags or [], "source": source})

    def add_lesson(self, title: str, *, broke: str = "", fix: str = "",
                   guardrail: str = "", agent: str = "", tags: list[str] | None = None,
                   forbidden_patterns: list | None = None, source: str = "",
                   severity: str = "high") -> dict:
        if severity not in SEVERITIES:
            raise DatapackError(f"severity must be one of {SEVERITIES}")
        return self._add("lessons", {
            "title": _require(title, "lesson title"), "broke": broke, "fix": fix,
            "guardrail": guardrail, "agent": agent, "tags": tags or [],
            "severity": severity,
            "forbidden_patterns": _check_patterns(forbidden_patterns or []),
            "source": source})

    def add_convention(self, text: str, *, title: str = "", scope: list[str] | None = None,
                       tags: list[str] | None = None, source: str = "") -> dict:
        text = _require(text, "convention text")
        return self._add("conventions", {
            "title": title or text[:60], "text": text,
            "scope": _check_scope(scope or ["**/*"]), "tags": tags or [], "source": source})

    def all_records(self) -> list[dict]:
        out = []
        for kind in KINDS:
            for rec in self.data.get(kind, []):
                out.append({**rec, "kind": kind[:-1]})
        return out

    def export_markdown(self) -> str:
        lines = [f"# Project memory datapack: {self.data.get('project','project')}",
                 f"Version {self.data.get('version')} · schema {SCHEMA_VERSION} · {len(self.all_records())} records", ""]
        for kind in KINDS:
            lines.append(f"## {kind.title()}")
            for rec in self.data.get(kind, []):
                lines.append(f"### [{rec['id']}] {rec.get('title','')}")
                for key in ("text", "context", "decision", "consequences", "broke", "fix", "guardrail", "rationale"):
                    if rec.get(key):
                        lines.append(f"- **{key}:** {rec[key]}")
                if rec.get("source"):
                    lines.append(f"- **source:** {rec['source']}")
                lines.append("")
            if not self.data.get(kind):
                lines.append("(none yet)\n")
        return "\n".join(lines)
