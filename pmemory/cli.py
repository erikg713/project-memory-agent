"""CLI: python3 -m pmemory <command> --datapack datapack/datapack.json ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adapters import drift_check, generate_all
from .demo import run_demo
from .lifecycle import Feature, Metrics
from .retrieval import context_pack, search
from .review import review_diff, review_files, review_prompt_pack
from .seed import seed_erik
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

    args = ap.parse_args(argv)
    out = None
    if args.cmd == "init":
        pack = seed_erik(args.datapack) if args.seed_erik else Datapack.init(args.datapack, args.project)
        out = {"datapack": args.datapack, "records": len(pack.all_records())}
    elif args.cmd == "demo":
        out = run_demo()
    elif args.cmd == "metrics":
        out = Metrics(args.path).report()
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
            r = search(pack, args.query, scope_path=args.scope)
            out = {"results": [{"id": x["record"]["id"], "score": x["score"],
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


if __name__ == "__main__":
    raise SystemExit(main())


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
