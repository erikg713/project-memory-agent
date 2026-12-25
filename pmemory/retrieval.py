"""Retrieval with gap visibility + token-budgeted context packs.

Hybrid ranking (stdlib only, no embeddings, no external service):
TF-IDF cosine + BM25 + recency decay + authority/source weight, over
stemmed terms with synonym + typo-tolerant query expansion. Legacy
TF-IDF-only ranking stays available as mode="tfidf" so before/after
recall is measurable on the same labeled set (pmemory.evaluate).
Every query returns ranked records with a score breakdown AND explicit
gaps — never silently empty. Token counts use a word/punctuation-aware
estimator (labeled estimate, not a vendor tokenizer); pack savings are
measured against the full-dump baseline.
"""
from __future__ import annotations

import fnmatch
import math
import re
from collections import Counter
from datetime import date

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
    """Original terms weight 1.0, synonym expansions 0.45 (stemmed)."""
    weights: dict[str, float] = {}
    for term in tokens(query):
        weights[stem(term)] = max(weights.get(stem(term), 0.0), 1.0)
        for syn in SYNONYMS.get(term, []):
            s = stem(syn)
            weights[s] = max(weights.get(s, 0.0), 0.45)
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


SEVERITY_WEIGHT = {"critical": 1.0, "high": 0.85, "medium": 0.65,
                   "low": 0.45, "info": 0.3}
KIND_WEIGHT = {"standard": 0.9, "decision": 0.9, "lesson": 0.85,
               "convention": 0.6}
# Relevance (tfidf+bm25) is scaled by a bounded recency/authority
# multiplier (0.85..1.00): fresh authoritative records win ties,
# they never outrank a clearly more relevant record.
HYBRID_WEIGHTS = {"tfidf": 0.65, "bm25": 0.35,
                  "recency_multiplier": 0.075, "authority_multiplier": 0.075}


def _authority(rec: dict) -> float:
    """Severity/kind authority + cited-source bonus, in [0, 1]."""
    base = SEVERITY_WEIGHT.get(rec.get("severity", ""), None)
    if base is None:
        base = KIND_WEIGHT.get(rec.get("kind", ""), 0.5)
    else:
        base = 0.6 * base + 0.4 * KIND_WEIGHT.get(rec.get("kind", ""), 0.5)
    if rec.get("source"):
        base = min(1.0, base + 0.1)
    return round(base, 4)


def _recency(rec: dict, reference: date) -> float:
    """Exponential decay, 365-day half-life, floored so old law still counts."""
    raw = rec.get("created") or rec.get("date") or ""
    try:
        when = date.fromisoformat(str(raw)[:10])
    except ValueError:
        return 0.5  # unknown age: neutral, labeled via breakdown
    age = max(0, (reference - when).days)
    return round(max(0.25, 0.5 ** (age / 365.0)), 4)


def _edit_distance_le1(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    if a == b:
        return True
    if len(a) == len(b):
        diffs = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        if len(diffs) <= 1:
            return True
        # adjacent transposition (credentail -> credential) counts as one typo
        return (len(diffs) == 2 and diffs[1] == diffs[0] + 1
                and a[diffs[0]] == b[diffs[1]] and a[diffs[1]] == b[diffs[0]])
    if len(a) > len(b):
        a, b = b, a
    i = j = diff = 0
    while i < len(a) and j < len(b):
        if a[i] != b[j]:
            diff += 1
            j += 1
            if diff > 1:
                return False
        else:
            i += 1; j += 1
    return True


def expand_query_full(query: str, vocab: set[str]) -> dict[str, float]:
    """Synonyms (0.45) + typo-tolerant vocab matches (0.5) for long terms."""
    weights = expand_query(query)
    for term in tokens(query):
        st = stem(term)
        if len(st) >= 6 and st not in vocab:
            for cand in vocab:
                if len(cand) >= 6 and _edit_distance_le1(st, cand):
                    weights[cand] = max(weights.get(cand, 0.0), 0.5)
    return weights


def search(pack, query: str, *, scope_path: str | None = None, limit: int = 10,
           mode: str = "hybrid", reference_date: date | None = None) -> dict:
    """Ranked records + explicit gaps. mode: "hybrid" (default) or "tfidf"
    (legacy ranking, kept so recall before/after is measurable)."""
    if mode not in ("hybrid", "tfidf"):
        raise ValueError(f"mode must be 'hybrid' or 'tfidf', got {mode!r}")
    records = [r for r in pack.all_records() if _scope_match(r, scope_path)]
    doc_terms = [_weighted_terms(r) for r in records]
    vocab = set()
    for counts in doc_terms:
        vocab.update(counts)
    qweights = expand_query(query) if mode == "tfidf" \
        else expand_query_full(query, vocab)
    n = max(1, len(records))
    df: Counter = Counter()
    for counts in doc_terms:
        for term in counts:
            df[term] += 1

    def idf(term: str) -> float:
        return math.log((n + 1) / (df.get(term, 0) + 1)) + 1.0

    def bm25_idf(term: str) -> float:
        d = df.get(term, 0)
        return math.log(1.0 + (n - d + 0.5) / (d + 0.5))

    doc_lens = [sum(c.values()) for c in doc_terms]
    avg_len = (sum(doc_lens) / len(doc_lens)) if doc_lens else 1.0
    qvec = {t: w * idf(t) for t, w in qweights.items()}
    qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
    reference = reference_date or date.today()
    k1, b = 1.5, 0.75
    raw, matched = [], set()
    for rec, counts, dlen in zip(records, doc_terms, doc_lens):
        dot, dnorm_sq, bm25 = 0.0, 0.0, 0.0
        for term, tf in counts.items():
            w = (1.0 + math.log(tf)) * idf(term)
            dnorm_sq += w * w
            if term in qvec:
                dot += qvec[term] * w
                matched.add(term)
                bm25 += qweights[term] * bm25_idf(term) * \
                    (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dlen / avg_len))
        if dot <= 0:
            continue
        tfidf = dot / (qnorm * (math.sqrt(dnorm_sq) or 1.0))
        raw.append({"record": rec, "tfidf": tfidf, "bm25_raw": bm25})
    # Saturating normalization: max-normalizing exaggerates short docs.
    scored = []
    for item in raw:
        rec = item["record"]
        bm25_norm = item["bm25_raw"] / (item["bm25_raw"] + 2.0)
        recency, authority = _recency(rec, reference), _authority(rec)
        if mode == "tfidf":
            score = item["tfidf"]
        else:
            relevance = (HYBRID_WEIGHTS["tfidf"] * item["tfidf"]
                         + HYBRID_WEIGHTS["bm25"] * bm25_norm)
            score = relevance * (0.85
                                 + HYBRID_WEIGHTS["recency_multiplier"] * recency
                                 + HYBRID_WEIGHTS["authority_multiplier"] * authority)
        scored.append({
            "record": rec, "score": round(score, 4),
            "low_confidence": score < LOW_CONFIDENCE,
            "score_breakdown": {
                "tfidf": round(item["tfidf"], 4),
                "bm25": round(bm25_norm, 4),
                "recency": recency, "authority": authority,
                "weights": HYBRID_WEIGHTS if mode == "hybrid" else {"tfidf": 1.0},
            }})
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
    covered = [t for t in tokens(query)
               if stem(t) in matched or any(stem(s) in matched
                                            for s in SYNONYMS.get(t, []))]
    return {"query": query, "mode": mode, "results": scored[:limit],
            "gaps": gaps, "total_records": len(pack.all_records()),
            "expanded_terms": sorted(qweights),
            "term_coverage_pct": round(100.0 * len(covered) /
                                       max(1, len(tokens(query))), 1)}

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


def advise_budget(pack, task: str, *, budgets=(200, 400, 800, 1200, 2000, 4000),
                  scope_path: str | None = None,
                  current_budget: int | None = None) -> dict:
    """Context-size advisor: evidence for too-small / too-large budgets.

    For each candidate budget, measure relevance mass captured (sum of
    hybrid scores packed / sum available) and tokens used. Recommend the
    smallest budget capturing >=90% of available relevance; flag a
    current budget too small (<70% captured) or too large (a smaller
    budget captures within 2 points of it).
    """
    found = search(pack, task, scope_path=scope_path, limit=1000)
    total_mass = sum(r["score"] for r in found["results"]) or 0.0
    rows = []
    for budget in sorted(set(budgets)):
        packed = context_pack(pack, task, token_budget=budget,
                              scope_path=scope_path)
        mass = sum(r["score"] for r in found["results"]
                   if r["record"]["id"] in set(packed["packed_ids"]))
        rows.append({
            "budget": budget, "tokens_used": packed["tokens_used"],
            "records_packed": packed["records_packed"],
            "relevance_captured_pct": round(100.0 * mass / total_mass, 1)
            if total_mass else 0.0,
            "savings_pct_vs_full_dump": packed["savings_pct"],
        })
    recommended = next((r for r in rows
                        if r["relevance_captured_pct"] >= 90.0), rows[-1] if rows else None)
    verdict = None
    if current_budget is not None and rows:
        cur = min(rows, key=lambda r: abs(r["budget"] - current_budget))
        smaller = [r for r in rows if r["budget"] < cur["budget"]
                   and r["relevance_captured_pct"] >= cur["relevance_captured_pct"] - 2.0]
        if cur["relevance_captured_pct"] < 70.0:
            verdict = {"current_budget": current_budget, "assessment": "too_small",
                       "evidence": cur,
                       "fix": f"raise to ~{recommended['budget']} tokens"}
        elif smaller:
            verdict = {"current_budget": current_budget, "assessment": "too_large",
                       "evidence": cur,
                       "fix": f"{smaller[0]['budget']} tokens captures nearly the same relevance"}
        else:
            verdict = {"current_budget": current_budget, "assessment": "about_right",
                       "evidence": cur, "fix": "keep it"}
    return {"task": task, "budgets_evaluated": rows,
            "recommended_budget": recommended["budget"] if recommended else None,
            "recommended_evidence": recommended,
            "current_budget_verdict": verdict,
            "gaps": found["gaps"],
            "method": "relevance mass = sum of hybrid scores packed / available; "
                      "smallest budget at >=90% wins"}
