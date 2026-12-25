"""Retrieval self-evaluation: recall@k, precision@k, MRR, gap coverage.

Labeled queries name the record title(s) a good ranking must surface.
This is the instrument for the retrieval quality paradox: instead of
guessing whether context is too small or too large, measure recall at
several k / budgets and look at exactly which queries miss and why.
"""
from __future__ import annotations

from .retrieval import search

# Expected = title substrings (case-insensitive) that must appear in top-k.
# Queries are paraphrases on purpose: real agents rarely reuse exact words.
DEFAULT_LABELED = [
    {"query": "where do credentials belong", "expect": ["secrets"]},
    {"query": "hardcoded api key in code", "expect": ["secrets"]},
    {"query": "missing operator key refuse or allow", "expect": ["fail closed"]},
    {"query": "mock auth placeholder simulation shipped", "expect": ["real, not simulated"]},
    {"query": "name for a new pi app", "expect": ["pi naming"]},
    {"query": "fold pi apps into the ai platform", "expect": ["pi apps separate"]},
    {"query": "separate database per product accounts", "expect": ["separate products"]},
    {"query": "dry run zero network traffic passive mode", "expect": ["mode gating"]},
    {"query": "run full test suite before done", "expect": ["tests with every change"]},
    {"query": "which project is the priority focus", "expect": ["sole goal"]},
    {"query": "vendor neutral memory no lock in", "expect": ["vendor-neutral"]},
    {"query": "empty search result mailbox missing", "expect": ["empty search"]},
    {"query": "env file committed public repo leak", "expect": ["root .env"]},
    {"query": "report local staged live honestly gate", "expect": ["honest state"]},
    {"query": "credentails hardcodde", "expect": ["credential leak"]},  # typos
    {"query": "authentcation operator refuse", "expect": ["fail closed"]},  # typo
    {"query": "kubernetes helm chart deployment", "expect": []},  # true gap
]


def _hit_titles(results) -> list[str]:
    return [r["record"].get("title", "").lower() for r in results]


def evaluate(pack, labeled=None, *, ks=(1, 3, 5, 10), mode="hybrid") -> dict:
    labeled = labeled if labeled is not None else DEFAULT_LABELED
    per_query, recalls = [], {k: [] for k in ks}
    precisions, rrs = [], []
    gap_queries = gap_correct = 0
    for item in labeled:
        query, expect = item["query"], [e.lower() for e in item.get("expect", [])]
        found = search(pack, query, limit=max(ks), mode=mode)
        titles = _hit_titles(found["results"])
        if not expect:
            gap_queries += 1
            ok = not titles or all(r["low_confidence"] for r in found["results"]) \
                or bool(found["gaps"])
            gap_correct += int(ok and bool(found["gaps"]))
            per_query.append({"query": query, "expect": [], "top": titles[:3],
                              "gap_reported": bool(found["gaps"]), "ok": ok})
            continue
        ranks = [i + 1 for i, t in enumerate(titles)
                 if any(e in t for e in expect)]
        for k in ks:
            recalls[k].append(sum(1 for e in expect
                                  if any(e in t for t in titles[:k])) / len(expect))
        precisions.append((sum(1 for t in titles[:5]
                               if any(e in t for e in expect)) / 5) if titles else 0.0)
        rrs.append(1.0 / ranks[0] if ranks else 0.0)
        per_query.append({"query": query, "expect": expect, "top": titles[:3],
                          "first_hit_rank": ranks[0] if ranks else None,
                          "gaps": found["gaps"]})
    n = max(1, len(rrs))
    return {
        "mode": mode,
        "queries": len(labeled),
        "answerable_queries": len(rrs),
        "recall_at_k": {f"recall@{k}": round(sum(v) / max(1, len(v)), 4)
                        for k, v in recalls.items()},
        "precision@5": round(sum(precisions) / n, 4),
        "mrr": round(sum(rrs) / n, 4),
        "gap_queries": gap_queries,
        "gap_queries_correctly_flagged": gap_correct,
        "per_query": per_query,
        "note": "labeled paraphrase set; small-n, directional not a benchmark claim",
    }


def compare_modes(pack, labeled=None) -> dict:
    """Before/after instrument: legacy TF-IDF-only vs hybrid, same labels."""
    before = evaluate(pack, labeled, mode="tfidf")
    after = evaluate(pack, labeled, mode="hybrid")
    delta = {k: round(after["recall_at_k"][k] - before["recall_at_k"][k], 4)
             for k in before["recall_at_k"]}
    return {"before_tfidf": before, "after_hybrid": after,
            "recall_delta": delta,
            "mrr_delta": round(after["mrr"] - before["mrr"], 4)}


def gap_report(pack, queries) -> dict:
    """What was asked vs what memory covers, per query and overall."""
    rows, covered_terms, total_terms = [], 0, 0
    for query in queries:
        found = search(pack, query, limit=10)
        missing = [g["term"] for g in found["gaps"]
                   if g["type"] == "no_record_for_term"]
        terms = [t for t in query.lower().split() if len(t) > 2]
        total_terms += len(terms)
        covered_terms += max(0, len(terms) - len(missing))
        rows.append({
            "query": query,
            "results": len(found["results"]),
            "top_score": found["results"][0]["score"] if found["results"] else 0.0,
            "missing_terms": missing,
            "gaps": found["gaps"],
            "covered": bool(found["results"]) and not missing,
        })
    return {
        "queries": rows,
        "term_coverage_pct": round(100.0 * covered_terms / total_terms, 1)
        if total_terms else 0.0,
        "queries_fully_covered": sum(1 for r in rows if r["covered"]),
        "queries_total": len(rows),
        "uncovered_queries": [r["query"] for r in rows if not r["covered"]],
        "action": "record a standard/decision/lesson for each uncovered query; "
                  "that is the gap list, not a guess",
    }
