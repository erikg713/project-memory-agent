# Project Memory Agent

Vendor-neutral project memory for teams running several coding agents at once
(Claude Code, Cursor, Codex, Gemini). One datapack holds standards, architecture
decisions, lessons and conventions; every agent's rules file is *generated*
from it, so they cannot drift apart. No Meko/Alfred or any vendor dependency.
Python stdlib only.

## The three problems, addressed

1. **Retrieval quality paradox** — queries return ranked records with scores
   *and explicit gaps* (terms/scopes with no record, low-confidence matches).
   Never silently empty. Context packs are token-budgeted and report tokens
   used vs the naive full-dump baseline, so savings are measured.
2. **Context silos** — a lesson recorded from one agent's session immediately
   appears in all four generated rules files and in review checks. Learn once,
   apply everywhere (proven by `demo`).
3. **Infrastructure inefficiency** — one versioned JSON datapack + CLI.
   No database, vector store, RAG pipeline or conversation store to run.

## Quick start

```bash
cd ~/workspace/project-memory-agent
python3 -m pmemory --datapack datapack/datapack.json init --seed-erik   # Erik's real standards, cited
python3 -m pmemory demo          # learn-once proof with real numbers
python3 -m pmemory search "secrets hardcoded"
python3 -m pmemory pack "add HTTPS client" --budget 800
python3 -m pmemory generate --root /path/to/repo    # CLAUDE.md, Cursor rules, AGENTS.md, GEMINI.md
python3 -m pmemory drift --root /path/to/repo       # divergence report
python3 -m pmemory review src/app.py
python3 -m pmemory review --diff change.diff        # or --prompt for LLM review pack
python3 -m pmemory add-lesson "Title" --broke ... --fix ... --guardrail ... --agent "Claude Code" --forbid 'verify\s*=\s*False'
python3 -m pmemory export        # datapack as Markdown
```

## How each agent connects

- **Claude Code** reads generated `CLAUDE.md`; **Cursor** reads
  `.cursor/rules/project-memory.mdc`; **Codex** reads `AGENTS.md`;
  **Gemini** reads `GEMINI.md`. Same rule ids in all four.
- Rules files carry a GENERATED header: edit the datapack, regenerate.
  `drift` reports missing files, missing rule ids, stale/hand-edited files.
- LangChain agents use `pmemory/langchain_tools.py` (context_pack,
  search_memory, record_lesson, review_diff, drift_check) + `SYSTEM_PROMPT.md`.

## Lifecycle and measurement

`feature` tracks design → code → review → merge per feature (JSON state);
each stage pulls a context pack; merge gate requires a clean review or
waivers recorded with reasons. `metrics` logs violations found, rework
rounds, repeated prompts and tokens packed vs baseline, with a
before/after report.

## Demo numbers (real run, 2026-12-24, labeled demo)

Seeded with Erik's 13 cited records. Before the lesson existed, datapack-rule
review caught **0** `verify=False` violations (built-in AST check caught 1,
counted separately); after Agent A recorded it once, Agent B's review caught
**1** by lesson rule id, the lesson was present in all **4** agent files,
drift in sync, context pack **611 tokens vs 1002 baseline (391 saved,
39.0%)**, merge gate blocked the dirty review, feature merged after clean
review. (Rerun 2026-12-24 after retrieval/token-estimator upgrades.)

## What's hardened (2026-12-24)

- Retrieval: TF-IDF cosine + stemming-lite + dev synonym expansion
  (paraphrase queries hit); gaps still explicit, never silently empty.
- Review: pattern specs with flags/multiline/per-pattern severity, waivers
  with mandatory reasons (reported, not dropped), min-severity filter, and
  built-in Python AST checks (verify=False, eval/exec, bare except,
  shell=True, hardcoded secret literals).
- Token counts: word/punctuation-aware estimator, error-bounded in tests;
  still an estimate, not a vendor tokenizer.
- Store: fcntl file locking, atomic write-rename, concurrent writers merge
  (tested: 4 processes x 8 adds, zero loss), stale-save version conflict,
  secret-shaped values refused on add, scope path-traversal refused,
  schema v0 migration, future-schema/corrupt-file clean errors.
- CLI: clean error messages, exit codes 0 clean / 1 violations-or-blocked /
  2 input error. Tests: 26/26.

## Honest limits

- Retrieval is TF-IDF + synonyms, not embeddings; deep paraphrase can still
  miss (gaps are reported so misses are visible, not silent).
- Deterministic review covers machine-checkable patterns + Python AST
  checks; other languages/semantics need the LLM prompt pack.
- Token counts are estimates, consistent for before/after comparison.
- Single-file JSON with locking: safe for a team datapack, not a
  high-throughput multi-writer DB.
- Seeded standards are Erik's real ones with sources cited per record;
  add your team's the same way.

## License

MIT — see LICENSE.
