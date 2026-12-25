"""CLI: python3 -m pmemory <command> --datapack datapack/datapack.json ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adapters import drift_check, generate_all
from .demo import run_demo
from .evaluate import compare_modes, evaluate, gap_report
from .infra import (IncrementalIndex, cost_report, export_bundle,
                    import_bundle, verify_zero_external)
from .lifecycle import Feature, Metrics
from .retrieval import advise_budget, context_pack, search
from .review import review_diff, review_files, review_prompt_pack
from .seed import seed_erik
from .seed_sentenial import seed_sentenial_x
from .silos import Registry, capture, merge_datapacks, sync_once, sync_watch
from .store import Datapack, DatapackError

DEFAULT = "datapack/datapack.json"


def _pack(args) -> Datapack:
    return Datapack.load(args.datapack)


def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pmemory")
    ap.add_argument("--datapack", default=DEFAULT)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("--project", default="project")
    p.add_argument("--seed-erik", action="store_true")
    p.add_argument("--seed-sentenial-x", action="store_true")
    p = sub.add_parser("add-standard"); p.add_argument("text")
    p.add_argument("--severity", default="medium"); p.add_argument("--scope", action="append")
    p.add_argument("--rationale", default=""); p.add_argument("--forbid", action="append", default=[])
    p.add_argument("--require", action="append", default=[]); p.add_argument("--tag", action="append", default=[])
    p = sub.add_parser("add-decision"); p.add_argument("title")
    p.add_argument("--context", default=""); p.add_argument("--decision", default="")
    p.add_argument("--consequences", default=""); p.add_argument("--supersedes")
    p = sub.add_parser("add-lesson"); p.add_argument("title")
    p.add_argument("--broke", default=""); p.add_argument("--fix", default="")
    p.add_argument("--guardrail", default=""); p.add_argument("--agent", default="")
    p.add_argument("--forbid", action="append", default=[])
    sub.add_parser("list")
    p = sub.add_parser("search"); p.add_argument("query"); p.add_argument("--scope")
    p.add_argument("--mode", default="hybrid", choices=["hybrid", "tfidf"])
    p = sub.add_parser("pack"); p.add_argument("task")
    p.add_argument("--budget", type=int, default=2000, help="token budget (>0)"); p.add_argument("--scope")
    p = sub.add_parser("generate"); p.add_argument("--root", default=".")
    p = sub.add_parser("drift"); p.add_argument("--root", default=".")
    p = sub.add_parser("review"); p.add_argument("files", nargs="*")
    p.add_argument("--diff", help="path to unified diff file, or - for stdin")
    p.add_argument("--prompt", action="store_true", help="emit LLM review prompt pack")
    p.add_argument("--waive", action="append", default=[], metavar="RULE_ID:REASON",
                   help="waive a rule with a reason (repeatable)")
    p.add_argument("--min-severity", choices=["critical","high","medium","low","info"])
    p = sub.add_parser("feature"); p.add_argument("action", choices=["create", "advance", "gate", "waive"])
    p.add_argument("--path", default="feature.json"); p.add_argument("--name", default="")
    p.add_argument("--task", default=""); p.add_argument("--to", default="")
    p.add_argument("--rule", default=""); p.add_argument("--reason", default="")
    p = sub.add_parser("metrics"); p.add_argument("--path", default="metrics.jsonl")
    sub.add_parser("export")
    sub.add_parser("demo")
    p = sub.add_parser("eval"); p.add_argument("--mode", default="compare",
                                               choices=["compare", "hybrid", "tfidf"])
    p = sub.add_parser("gaps"); p.add_argument("queries", nargs="+")
    p = sub.add_parser("advise"); p.add_argument("task")
    p.add_argument("--current-budget", type=int)
    p = sub.add_parser("capture"); p.add_argument("kind",
                        choices=["lesson", "decision", "standard", "convention"])
    p.add_argument("title"); p.add_argument("--text", default="")
    p.add_argument("--agent", default=""); p.add_argument("--session", default="")
    p.add_argument("--source", default=""); p.add_argument("--tag", action="append", default=[])
    p.add_argument("--root", help="also regenerate rules files under this root")
    p = sub.add_parser("sync"); p.add_argument("--root", default=".")
    p.add_argument("--watch", type=int, default=1, help="iterations (1 = once)")
    p.add_argument("--interval", type=float, default=5.0)
    p.add_argument("--no-fix", action="store_true")
    p = sub.add_parser("registry"); p.add_argument("action",
                        choices=["add", "list", "remove"])
    p.add_argument("--registry", default="registry.json")
    p.add_argument("--name", default=""); p.add_argument("--path", default="")
    p = sub.add_parser("merge"); p.add_argument("base"); p.add_argument("ours")
    p.add_argument("theirs"); p.add_argument("--strategy", default="report",
                        choices=["report", "ours", "theirs"])
    p.add_argument("--out", help="write merged datapack here")
    p = sub.add_parser("export-bundle"); p.add_argument("path")
    p = sub.add_parser("import-bundle"); p.add_argument("path")
    p.add_argument("--force", action="store_true")
    sub.add_parser("index-stats")
    p = sub.add_parser("cost"); p.add_argument("tasks", nargs="+")
    p.add_argument("--budget", type=int, default=800)
    p.add_argument("--price-per-1k", type=float)
    sub.add_parser("verify-local")

    args = ap.parse_args(argv)
    out = None
    if args.cmd == "init":
        if args.seed_sentenial_x:
            pack = seed_sentenial_x(args.datapack)
        elif args.seed_erik:
            pack = seed_erik(args.datapack)
        else:
            pack = Datapack.init(args.datapack, args.project)
        out = {"datapack": args.datapack, "records": len(pack.all_records())}
    elif args.cmd == "demo":
        out = run_demo()
    elif args.cmd == "metrics":
        out = Metrics(args.path).report()
    elif args.cmd == "verify-local":
        out = verify_zero_external()
    elif args.cmd == "registry":
        reg = Registry(args.registry)
        if args.action == "add":
            out = reg.register(args.name, args.path or args.datapack)
        elif args.action == "remove":
            out = reg.remove(args.name)
        else:
            out = reg.list()
    elif args.cmd == "merge":
        result = merge_datapacks(Datapack.load(args.base).data,
                                 Datapack.load(args.ours).data,
                                 Datapack.load(args.theirs).data,
                                 strategy=args.strategy)
        if args.out:
            merged = Datapack(Path(args.out), result["data"])
            merged._write_atomic()
            result = {**result, "written": args.out}
        out = {k: v for k, v in result.items() if k != "data"} | {
            "records_merged": result["records_merged"]}
    elif args.cmd == "import-bundle":
        out = import_bundle(args.path, args.datapack, force=args.force)
    else:
        pack = _pack(args)
        if args.cmd == "add-standard":
            out = pack.add_standard(args.text, severity=args.severity, scope=args.scope,
                                    rationale=args.rationale, forbidden_patterns=args.forbid,
                                    required_patterns=args.require, tags=args.tag)
        elif args.cmd == "add-decision":
            out = pack.add_decision(args.title, context=args.context, decision=args.decision,
                                    consequences=args.consequences, supersedes=args.supersedes)
        elif args.cmd == "add-lesson":
            out = pack.add_lesson(args.title, broke=args.broke, fix=args.fix,
                                  guardrail=args.guardrail, agent=args.agent,
                                  forbidden_patterns=args.forbid)
        elif args.cmd == "list":
            out = [{"id": r["id"], "kind": r["kind"], "title": r.get("title", "")}
                   for r in pack.all_records()]
        elif args.cmd == "search":
            r = search(pack, args.query, scope_path=args.scope, mode=args.mode)
            out = {"mode": r["mode"], "term_coverage_pct": r["term_coverage_pct"],
                   "results": [{"id": x["record"]["id"], "score": x["score"],
                                "score_breakdown": x["score_breakdown"],
                                "low_confidence": x["low_confidence"]} for x in r["results"]],
                   "gaps": r["gaps"]}
        elif args.cmd == "pack":
            out = context_pack(pack, args.task, token_budget=args.budget, scope_path=args.scope)
        elif args.cmd == "generate":
            out = generate_all(pack, args.root)
        elif args.cmd == "drift":
            out = drift_check(pack, args.root)
        elif args.cmd == "review":
            if args.diff:
                diff = sys.stdin.read() if args.diff == "-" else Path(args.diff).read_text(encoding="utf-8")
                if args.prompt:
                    print(review_prompt_pack(pack, diff)); return 0
                out = review_diff(pack, diff, waivers=_parse_waivers(args.waive),
                                  min_severity=args.min_severity)
            elif args.files:
                out = review_files(pack, args.files, waivers=_parse_waivers(args.waive),
                                   min_severity=args.min_severity)
            else:
                raise DatapackError("review needs files or --diff")
        elif args.cmd == "eval":
            out = compare_modes(pack) if args.mode == "compare" else evaluate(pack, mode=args.mode)
        elif args.cmd == "gaps":
            out = gap_report(pack, args.queries)
        elif args.cmd == "advise":
            out = advise_budget(pack, args.task, current_budget=args.current_budget)
        elif args.cmd == "capture":
            out = capture(pack, args.kind, args.title, text=args.text,
                          agent=args.agent, session=args.session,
                          source=args.source, tags=args.tag)
            if args.root:
                out["synced"] = sync_once(Datapack.load(args.datapack), args.root)
        elif args.cmd == "sync":
            if args.watch > 1:
                out = sync_watch(pack, args.root, iterations=args.watch,
                                 interval_seconds=args.interval,
                                 auto_fix=not args.no_fix)
            else:
                out = sync_once(pack, args.root, auto_fix=not args.no_fix)
        elif args.cmd == "export-bundle":
            out = export_bundle(pack, args.path)
        elif args.cmd == "index-stats":
            idx = IncrementalIndex()
            first = idx.update(pack)
            second = idx.update(pack)
            out = {"first_update": first, "second_update_no_changes": second,
                   "full_dump_tokens": idx.full_dump_tokens()}
        elif args.cmd == "cost":
            out = cost_report(pack, args.tasks, token_budget=args.budget,
                              price_per_1k_tokens=args.price_per_1k)
        elif args.cmd == "export":
            print(pack.export_markdown()); return 0
        elif args.cmd == "feature":
            if args.action == "create":
                out = Feature.create(args.path, args.name, args.task).data
            else:
                feat = Feature.load(args.path)
                if args.action == "advance":
                    out = feat.advance(args.to)
                elif args.action == "gate":
                    out = feat.merge_gate()
                elif args.action == "waive":
                    feat.add_waiver(args.rule, args.reason); out = feat.merge_gate()
    print(json.dumps(out, indent=2, default=str))
    if args.cmd == "review" and isinstance(out, dict) and not out.get("clean", True):
        return 1
    if args.cmd == "feature" and args.action == "gate" and isinstance(out, dict) \
            and not out.get("allowed", True):
        return 1
    return 0


def _parse_waivers(specs: list[str]) -> list[dict]:
    out = []
    for spec in specs:
        rule, sep, reason = spec.partition(":")
        if not sep or not reason.strip():
            raise DatapackError(f"--waive needs RULE_ID:REASON with a reason, got {spec!r}")
        out.append({"rule_id": rule.strip(), "reason": reason.strip()})
    return out


def main(argv=None) -> int:
    """Exit codes: 0 ok/clean, 1 review violations or blocked gate, 2 usage/input error."""
    try:
        return _main(argv)
    except (DatapackError, ValueError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
