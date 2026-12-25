"""LangChain tools over the datapack (plain functions if langchain_core absent,
same pattern as Firefly/Rekit Advisor)."""
from __future__ import annotations

import json
import os

from .adapters import drift_check
from .evaluate import compare_modes, gap_report
from .retrieval import advise_budget, context_pack, search
from .silos import capture as _capture
from .review import review_diff
from .store import Datapack

DATAPACK_PATH = os.environ.get("PMEMORY_DATAPACK", "datapack/datapack.json")

SYSTEM_PROMPT = """You are the project-memory agent. One datapack holds the team's standards,
decisions and lessons; every coding agent (Claude Code, Cursor, Codex, Gemini)
reads from it, none keeps a private copy.
- Before changing architecture, search_memory for decisions; follow them or surface the conflict.
- Start tasks from context_pack under a token budget; report gaps instead of guessing past them.
- When a mistake is fixed, record_lesson immediately so every other agent inherits the guardrail.
- Review changes with review_diff against team memory; violations cite rule ids.
- Rules files are generated; never hand-edit them, check drift_check instead.
- Measure retrieval with eval_retrieval (recall@k before/after); report gaps, never guess past them.
- Size context with advise_budget; too small starves recall, too large wastes tokens.
- Never invent a standard. If memory has no record, say so: that is a gap to record, not fill."""


def _pack() -> Datapack:
    return Datapack.load(DATAPACK_PATH)


def context_pack_tool(task: str, token_budget: int = 2000) -> str:
    return json.dumps(context_pack(_pack(), task, token_budget=token_budget), default=str)


def search_memory_tool(query: str) -> str:
    r = search(_pack(), query)
    return json.dumps({"results": [{"id": x["record"]["id"], "score": x["score"],
                                    "title": x["record"].get("title", "")} for x in r["results"]],
                       "gaps": r["gaps"]}, default=str)


def record_lesson_tool(title: str, broke: str, fix: str, guardrail: str, agent: str = "") -> str:
    rec = _pack().add_lesson(title, broke=broke, fix=fix, guardrail=guardrail, agent=agent)
    return json.dumps(rec, default=str)


def review_diff_tool(diff_text: str) -> str:
    return json.dumps(review_diff(_pack(), diff_text), default=str)


def drift_check_tool(root: str = ".") -> str:
    return json.dumps(drift_check(_pack(), root), default=str)


def eval_retrieval_tool() -> str:
    c = compare_modes(_pack())
    return json.dumps({"before_tfidf": c["before_tfidf"]["recall_at_k"],
                       "after_hybrid": c["after_hybrid"]["recall_at_k"],
                       "recall_delta": c["recall_delta"],
                       "mrr_delta": c["mrr_delta"]}, default=str)


def gap_report_tool(queries_csv: str) -> str:
    queries = [q.strip() for q in queries_csv.split(";") if q.strip()]
    return json.dumps(gap_report(_pack(), queries), default=str)


def advise_budget_tool(task: str, current_budget: int = 0) -> str:
    return json.dumps(advise_budget(_pack(), task,
                                    current_budget=current_budget or None),
                      default=str)


def capture_tool(kind: str, title: str, text: str = "", agent: str = "") -> str:
    return json.dumps(_capture(_pack(), kind, title, text=text, agent=agent),
                      default=str)


try:
    from langchain_core.tools import tool

    context_pack_tool = tool(context_pack_tool)
    search_memory_tool = tool(search_memory_tool)
    record_lesson_tool = tool(record_lesson_tool)
    review_diff_tool = tool(review_diff_tool)
    drift_check_tool = tool(drift_check_tool)
    eval_retrieval_tool = tool(eval_retrieval_tool)
    gap_report_tool = tool(gap_report_tool)
    advise_budget_tool = tool(advise_budget_tool)
    capture_tool = tool(capture_tool)
except ImportError:
    pass

TOOLS = [context_pack_tool, search_memory_tool, record_lesson_tool,
         review_diff_tool, drift_check_tool, eval_retrieval_tool,
         gap_report_tool, advise_budget_tool, capture_tool]
