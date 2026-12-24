"""Retrieval with gap visibility + token-budgeted context packs.

TF-IDF cosine ranking over stemmed terms with synonym expansion for common
dev vocabulary (stdlib only, no embeddings). Every query returns ranked
records with scores AND explicit gaps — never silently empty. Token counts
use a word/punctuation-aware estimator (labeled estimate, not a vendor
tokenizer); pack savings are measured against the full-dump baseline.
"""
from __future__ import annotations

import fnmatch
import math
import re
from collections import Counter

STOP = set("the a an and or of to in for on with is are be this that it as at by from".split())
LOW_CONFIDENCE = 0.08

SYNONYMS = {
    "credential": ["secret", "password", "token", "key"],
    "credentials": ["secret", "password", "token"],
    "auth": ["authentication", "login", "session"],
    "authentication": ["auth", "login"],
    "login": ["auth", "authentication"],
    "tls": ["ssl", "https", "certificate", "cert"],
    "ssl": ["tls", "https", "certificate"],
    "cert": ["certificate", "tls"],
    "certificate": ["cert", "tls"],
    "db": ["database", "sql", "postgres"],
    "database": ["db", "sql"],
    "deploy": ["deployment", "release", "ship", "production"],
    "deployment": ["deploy", "release"],
    "ship": ["deploy", "release", "launch"],
    "test": ["tests", "testing", "suite"],
    "tests": ["test", "suite"],
    "config": ["configuration", "settings", "env"],
    "env": ["environment", "config", ".env"],
    "hardcoded": ["hardcode", "embedded", "literal"],
    "fake": ["mock", "simulated", "placeholder", "stub"],
    "mock": ["fake", "simulated"],
    "simulated": ["simulation", "fake", "mock"],
    "simulation": ["simulated", "fake"],
    "payment": ["billing", "stripe", "checkout"],
    "billing": ["payment", "stripe"],
    "naming": ["name", "named"],
    "separate": ["separation", "distinct", "isolated"],
    "distinct": ["separate"],
    "fail": ["failure", "refuse", "closed"],
    "closed": ["fail"],
    "mistake": ["lesson", "broke", "error"],
    "error": ["mistake", "failure", "broke"],
    "architecture": ["design", "decision", "adr"],
    "decision": ["adr", "architecture"],
    "api": ["endpoint", "http"],
    "http": ["https", "api", "client"],
    "https": ["http", "tls"],
    "client": ["http", "request"],
    "request": ["client", "http"],
    "security": ["secure", "auth", "secret"],
    "secure": ["security"],
    "repo": ["repository", "git", "github"],
    "repository": ["repo", "git"],
    "git": ["repo", "commit"],
    "agent": ["agents", "coding"],
    "agents": ["agent"],
    "memory": ["datapack", "context"],
    "context": ["memory", "pack"],
    "rule": ["standard", "convention"],
    "standard": ["rule", "convention"],
    "standards": ["standard", "rules"],
    "rules": ["rule", "standard"],
}


def stem(word: str) -> str:
    """Stemming-lite: strip common English suffixes, keep it predictable."""
    w = word.lower()
    for suffix, repl in (("ational", "ate"), ("iveness", "ive"), ("fulness", "ful"),
                         ("ousness", "ous"), ("ization", "ize"), ("isation", "ise"),
                         ("ments", ""), ("ment", ""), ("ness", ""), ("ities", "ity"),
                         ("ing", ""), ("edly", ""), ("ed", ""), ("ies", "y"),
                         ("es", ""), ("s", "")):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            w = w[: -len(suffix)] + repl
            break
    if len(w) > 4 and w.endswith("e"):
        w = w[:-1]
    return w


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9_./-]+", text.lower())
            if t not in STOP and len(t) > 2]


def _terms(text: str) -> list[str]:
    return [stem(t) for t in tokens(text)]


def expand_query(query: str) -> dict[str, float]:
    """Original terms weight 1.0, synonym expansions 0.6 (stemmed)."""
    weights: dict[str, float] = {}
    for term in tokens(query):
        weights[stem(term)] = max(weights.get(stem(term), 0.0), 1.0)
        for syn in SYNONYMS.get(term, []):
            s = stem(syn)
            weights[s] = max(weights.get(s, 0.0), 0.6)
    return weights


def estimate_tokens(text: str) -> int:
    """Word/punctuation-aware estimate (~GPT-style BPE approximation).

    Words count by length bands, punctuation/symbols count individually,
    numbers split into <=3-digit chunks. Labeled estimate: consistent for
    before/after comparison, not a vendor tokenizer. Measured error vs a
    reference sample is asserted in tests.
    """
    if not text:
        return 0
    count = 0
    for tok in re.findall(r"[A-Za-z]+|[0-9]+|[^\sA-Za-z0-9]", text):
        if tok[0].isalpha():
            count += 1 + max(0, (len(tok) - 4)) // 4
        elif tok[0].isdigit():
            count += (len(tok) + 2) // 3
        else:
            count += 1
    return max(1, count)


def _record_text(rec: dict) -> str:
    parts = [rec.get("title", ""), rec.get("text", ""), rec.get("decision", ""),
             rec.get("context", ""), rec.get("broke", ""), rec.get("fix", ""),
             rec.get("guardrail", ""), rec.get("rationale", ""),
             rec.get("consequences", ""), " ".join(rec.get("tags", []))]
    return " ".join(p for p in parts if p)


def _weighted_terms(rec: dict) -> Counter:
    """Title x3, tags x2, body x1 — field weighting inside TF."""
    counts: Counter = Counter()
    for t in _terms(rec.get("title", "")):
        counts[t] += 3
    for t in _terms(" ".join(rec.get("tags", []))):
        counts[t] += 2
    for t in _terms(_record_text(rec)):
        counts[t] += 1
    return counts


def _scope_match(rec: dict, path: str | None) -> bool:
    if not path:
        return True
    scopes = rec.get("scope") or ["**/*"]
    return any(fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(path, pat.replace("**/", ""))
               for pat in scopes)


def search(pack, query: str, *, scope_path: str | None = None, limit: int = 10) -> dict:
    records = [r for r in pack.all_records() if _scope_match(r, scope_path)]
    qweights = expand_query(query)
    doc_terms = [_weighted_terms(r) for r in records]
    n = max(1, len(records))
    df: Counter = Counter()
    for counts in doc_terms:
        for term in counts:
            df[term] += 1

    def idf(term: str) -> float:
        return math.log((n + 1) / (df.get(term, 0) + 1)) + 1.0

    qvec = {t: w * idf(t) for t, w in qweights.items()}
    qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
    scored, matched = [], set()
    for rec, counts in zip(records, doc_terms):
        dot, dnorm_sq = 0.0, 0.0
        for term, tf in counts.items():
            w = (1.0 + math.log(tf)) * idf(term)
            dnorm_sq += w * w
            if term in qvec:
                dot += qvec[term] * w
                matched.add(term)
        if dot <= 0:
            continue
        score = dot / (qnorm * (math.sqrt(dnorm_sq) or 1.0))
        scored.append({"record": rec, "score": round(score, 3),
                       "low_confidence": score < LOW_CONFIDENCE})
    scored.sort(key=lambda s: -s["score"])

    gaps = []
    for term in tokens(query):
        if stem(term) not in matched and not any(
                stem(s) in matched for s in SYNONYMS.get(term, [])):
            gaps.append({"type": "no_record_for_term", "term": term})
    if scope_path and not scored:
        gaps.append({"type": "no_coverage_for_scope", "scope": scope_path})
    if scored and all(s["low_confidence"] for s in scored):
        gaps.append({"type": "only_low_confidence_matches", "query": query})
    if not scored:
        gaps.append({"type": "empty_result", "query": query,
                     "note": "no record covers this; consider recording a standard/decision/lesson"})
    return {"query": query, "results": scored[:limit], "gaps": gaps,
            "total_records": len(pack.all_records())}


def render_record(rec: dict) -> str:
    head = f"[{rec['id']}] ({rec['kind']}) {rec.get('title','')}"
    body = " ".join(str(rec.get(k, "")) for k in
                    ("text", "decision", "guardrail", "fix", "rationale") if rec.get(k))
    return f"{head}\n{body}".strip()


def context_pack(pack, task: str, *, token_budget: int = 2000,
                 scope_path: str | None = None) -> dict:
    """Pack highest-value records under a token budget; measure vs full dump."""
    if token_budget <= 0:
        raise ValueError("token_budget must be positive")
    found = search(pack, task, scope_path=scope_path, limit=1000)
    baseline_text = "\n\n".join(render_record(r) for r in pack.all_records())
    baseline_tokens = estimate_tokens(baseline_text)
    chosen, used = [], 0
    for item in found["results"]:
        rendered = render_record(item["record"])
        cost = estimate_tokens(rendered)
        if used + cost > token_budget and chosen:
            continue
        chosen.append({**item, "rendered": rendered, "tokens": cost})
        used += cost
    return {
        "task": task, "token_budget": token_budget,
        "tokens_used": used, "baseline_tokens": baseline_tokens,
        "tokens_saved": max(0, baseline_tokens - used),
        "savings_pct": round(100.0 * max(0, baseline_tokens - used) / baseline_tokens, 1) if baseline_tokens else 0.0,
        "token_estimate": "word/punct-aware estimate, not a vendor tokenizer",
        "records_packed": len(chosen), "records_total": len(pack.all_records()),
        "gaps": found["gaps"], "pack": "\n\n".join(c["rendered"] for c in chosen),
        "packed_ids": [c["record"]["id"] for c in chosen],
    }
