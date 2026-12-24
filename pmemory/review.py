"""Review agent: deterministic checks from machine-checkable standards/lessons
+ built-in Python AST checks + structured prompt pack for LLM review.

Pattern specs may be plain regex strings or dicts:
  {"pattern": "...", "flags": "imsx", "multiline": true, "severity": "high"}
Waivers: pass waivers=[{"rule_id": ..., "reason": ...}] — waived violations
are reported separately, never silently dropped. A waiver without a reason
is refused. Violations carry rule id, severity, file:line.
"""
from __future__ import annotations

import ast
import fnmatch
import re
from pathlib import Path

SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")
_FLAG_MAP = {"i": re.I, "m": re.M, "s": re.S, "x": re.X}


def _applies(rec: dict, path: str) -> bool:
    scopes = rec.get("scope") or ["**/*"]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(path, p.replace("**/", ""))
               for p in scopes)


def _checkable(pack) -> list[dict]:
    return [r for r in pack.all_records()
            if r.get("forbidden_patterns") or r.get("required_patterns")]


def _compile(spec) -> tuple[re.Pattern, dict]:
    if isinstance(spec, dict):
        flags = 0
        for ch in str(spec.get("flags", "")):
            flags |= _FLAG_MAP.get(ch, 0)
        if spec.get("multiline"):
            flags |= re.M | re.S
        return re.compile(spec["pattern"], flags), spec
    return re.compile(spec), {}


def _violation(rec, path, line, pattern, excerpt, severity=None):
    return {"rule_id": rec["id"], "kind": rec["kind"],
            "severity": severity or rec.get("severity", "high"),
            "file": path, "line": line, "pattern": pattern,
            "excerpt": excerpt[:160],
            "rule": rec.get("text") or rec.get("guardrail") or rec.get("title", "")}


# -- built-in Python AST checks (always on for .py, rule ids ast-*) ----------
def _ast_violations(path: str, text: str) -> list[dict]:
    if not path.endswith(".py"):
        return []
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [{"rule_id": "ast-syntax-error", "kind": "ast", "severity": "high",
                 "file": path, "line": exc.lineno or 0, "pattern": "ast.parse",
                 "excerpt": f"SyntaxError: {exc.msg}", "rule": "Python must parse"}]
    lines = text.splitlines()
    out = []

    def add(rule_id, severity, node, rule):
        line = getattr(node, "lineno", 0)
        out.append({"rule_id": rule_id, "kind": "ast", "severity": severity,
                    "file": path, "line": line, "pattern": rule_id,
                    "excerpt": lines[line - 1].strip()[:160] if 0 < line <= len(lines) else "",
                    "rule": rule})

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else (
                func.attr if isinstance(func, ast.Attribute) else "")
            if name in ("eval", "exec"):
                add("ast-eval-exec", "critical", node,
                    "eval/exec on any input is forbidden (code injection)")
            for kw in node.keywords:
                if kw.arg == "verify" and isinstance(kw.value, ast.Constant) \
                        and kw.value.value is False:
                    add("ast-tls-verify-false", "critical", node,
                        "verify=False disables TLS verification (MITM exposure)")
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) \
                        and kw.value.value is True:
                    add("ast-shell-true", "high", node,
                        "shell=True with any interpolated input is command injection")
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            add("ast-bare-except", "medium", node,
                "bare except swallows KeyboardInterrupt/SystemExit and hides bugs")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                tname = target.id if isinstance(target, ast.Name) else (
                    target.attr if isinstance(target, ast.Attribute) else "")
                if re.search(r"(?i)(api[_-]?key|secret|password|passwd|token)$", tname) \
                        and isinstance(node.value, ast.Constant) \
                        and isinstance(node.value.value, str) \
                        and len(node.value.value) >= 16:
                    add("ast-hardcoded-secret", "critical", node,
                        "hardcoded secret-shaped literal; secrets come from env")
    return out


def review_text(pack, path: str, text: str, *, waivers: list[dict] | None = None,
                min_severity: str | None = None) -> list[dict]:
    violations, _waived = _review(pack, path, text, waivers=waivers,
                                   min_severity=min_severity)
    return violations


def _review(pack, path, text, *, waivers=None, min_severity=None):
    waived_ids = set()
    for w in waivers or []:
        if not str(w.get("reason", "")).strip():
            raise ValueError(f"waiver for {w.get('rule_id')} requires a reason")
        waived_ids.add(w["rule_id"])
    violations = []
    lines = text.splitlines()
    for rec in _checkable(pack):
        if not _applies(rec, path):
            continue
        for spec in rec.get("forbidden_patterns", []):
            try:
                rx, meta = _compile(spec)
            except re.error as exc:
                violations.append(_violation(
                    rec, path, 0, str(spec), f"(invalid pattern in datapack: {exc})", "medium"))
                continue
            pat_text = meta.get("pattern", spec) if isinstance(spec, dict) else spec
            if meta.get("multiline"):
                for m in rx.finditer(text):
                    line_no = text.count("\n", 0, m.start()) + 1
                    violations.append(_violation(
                        rec, path, line_no, pat_text,
                        lines[line_no - 1].strip() if line_no <= len(lines) else m.group(0),
                        meta.get("severity")))
            else:
                for i, line in enumerate(lines, 1):
                    if rx.search(line):
                        violations.append(_violation(
                            rec, path, i, pat_text, line.strip(), meta.get("severity")))
        for spec in rec.get("required_patterns", []):
            try:
                rx, meta = _compile(spec)
            except re.error as exc:
                violations.append(_violation(
                    rec, path, 0, str(spec), f"(invalid pattern in datapack: {exc})", "medium"))
                continue
            if not rx.search(text):
                pat_text = meta.get("pattern", spec) if isinstance(spec, dict) else spec
                violations.append(_violation(
                    rec, path, 0, pat_text, "(required pattern absent)",
                    meta.get("severity") or rec.get("severity", "medium")))
    violations.extend(_ast_violations(path, text))
    if min_severity:
        if min_severity not in SEVERITY_ORDER:
            raise ValueError(f"min_severity must be one of {SEVERITY_ORDER}")
        cutoff = SEVERITY_ORDER.index(min_severity)
        violations = [v for v in violations
                      if SEVERITY_ORDER.index(v["severity"]) <= cutoff]
    kept = [v for v in violations if v["rule_id"] not in waived_ids]
    waived = [v for v in violations if v["rule_id"] in waived_ids]
    return kept, waived


def _result(files_reviewed: int, violations: list[dict], waived: list[dict]) -> dict:
    return {"files_reviewed": files_reviewed, "violations": violations,
            "waived": waived, "clean": not violations,
            "by_severity": {s: sum(1 for v in violations if v["severity"] == s)
                            for s in SEVERITY_ORDER}}


def review_files(pack, paths: list[str], *, waivers=None, min_severity=None) -> dict:
    violations, waived = [], []
    for p in paths:
        path = Path(p)
        if not path.exists():
            raise FileNotFoundError(f"review target not found: {p}")
        v, w = _review(pack, p, path.read_text(encoding="utf-8", errors="replace"),
                       waivers=waivers, min_severity=min_severity)
        violations.extend(v)
        waived.extend(w)
    return _result(len(paths), violations, waived)


def review_diff(pack, diff_text: str, *, waivers=None, min_severity=None) -> dict:
    """Check only added lines of a unified diff, with real file:line numbers."""
    current, lineno = None, 0
    added: dict[str, list[tuple[int, str]]] = {}
    for raw in diff_text.splitlines():
        if raw.startswith("+++ b/"):
            current = raw[6:].strip()
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            lineno = int(m.group(1)) if m else 0
        elif current and raw.startswith("+") and not raw.startswith("+++"):
            added.setdefault(current, []).append((lineno, raw[1:]))
            lineno += 1
        elif current and not raw.startswith("-"):
            lineno += 1
    violations, waived = [], []
    for path, lines in added.items():
        text = "\n".join(t for _, t in lines)
        v, w = _review(pack, path, text, waivers=waivers, min_severity=min_severity)
        for item in v + w:
            if 0 < item["line"] <= len(lines):
                item["line"] = lines[item["line"] - 1][0]
        violations.extend(v)
        waived.extend(w)
    return _result(len(added), violations, waived)


def review_prompt_pack(pack, diff_text: str, token_budget: int = 3000) -> str:
    """Structured prompt for an LLM reviewer: team memory + diff + output contract."""
    from .retrieval import context_pack
    ctx = context_pack(pack, diff_text[:2000], token_budget=token_budget)
    return (
        "You are the review agent. Check this change against the team's project memory below.\n"
        "Report each violation as: rule_id | severity | file:line | what broke | fix.\n"
        "If clean, say CLEAN. Do not invent rules not in the memory; flag memory gaps separately.\n\n"
        f"## Team memory (context pack, {ctx['tokens_used']} tokens, gaps: {ctx['gaps']})\n{ctx['pack']}\n\n"
        f"## Diff\n{diff_text}\n"
    )
