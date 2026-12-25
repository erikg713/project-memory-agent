# Project Memory Agent — technical deep dive

Vendor-neutral project memory for teams running several coding agents at
once (Claude Code, Cursor, Codex, Gemini). One versioned JSON **datapack**
holds standards, architecture decisions (ADRs), lessons and conventions.
Every agent's rules file is *generated* from that datapack, retrieval
reports its own gaps, and a deterministic review engine checks changes
against the same records. No Meko/Alfred or any vendor dependency.
Python 3.12, standard library only — no database, vector store, RAG
pipeline or conversation store to run.

This README describes the implementation as it exists in `pmemory/`
(2,352 lines). Every number below comes from the code, the test suite,
or a labeled demo rerun.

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
python3 -m unittest discover -s tests -v            # 43 tests
```

All CLI output is JSON on stdout (except `export` and `review --prompt`,
which print Markdown/text), so agents and scripts can consume it directly.

## Upgrade 2026-12-25: the three problems, measured

**1. Retrieval quality paradox** — hybrid scoring (TF-IDF cosine 0.65 +
BM25 0.35, scaled by a bounded recency/authority multiplier so fresh
authoritative records win ties but never outrank clearly relevant ones),
synonym + typo-tolerant (adjacent-transposition) query expansion, and a
score breakdown on every result. `pmemory eval` runs a labeled paraphrase
set (16 answerable queries + 1 true gap) in legacy TF-IDF mode vs hybrid:
recall@1 0.8125 → 0.875, recall@3/@5/@10 0.9375 → 1.0, MRR 0.875 → 0.927
(small-n, directional — the harness is the point, rerun it on your pack).
`pmemory gaps "<query>" ...` reports asked-vs-covered with term coverage %.
`pmemory advise "<task>" --current-budget N` evaluates budgets by relevance
mass captured and flags too-small (<70% captured) / too-large with evidence;
smallest budget at >=90% is recommended.

**2. Context silos** — `pmemory sync --root <repo> [--watch N --interval S]`
polls the datapack and all four rules files, regenerates drifted files, and
reports events. `pmemory capture lesson|decision|standard|convention
"<title>" --text ... --agent "Cursor" --session <id> [--root <repo>]` records
a session decision once, with provenance, and syncs every agent.
`pmemory registry add|list|remove` tracks multiple project datapacks.
`pmemory merge base ours theirs [--strategy report|ours|theirs] [--out f]`
three-way merges team edits by record id; both-modified and
delete-vs-modify are named conflicts, never silent (report mode never
deletes).

**3. Infrastructure inefficiency** — still one JSON datapack + stdlib.
`pmemory export-bundle` / `import-bundle` move memory as a single
checksummed file (tamper = refusal). Incremental index re-indexes only
changed records; cache invalidates on datapack version bump.
`pmemory cost "<task>" ... [--price-per-1k X]` reports naive full-dump vs
packed tokens (Sentenial-X pack, 3 tasks @800 budget: 4,401 → 1,442
estimated tokens, 67.2% saved). `pmemory verify-local` scans the package
imports and proves the claim: stdlib only, zero network modules, no DB /
vector store / RAG pipeline / conversation store to run or pay for
(optional guarded `langchain_core` import reported, not hidden).

**Sentenial-X datapack (staged):** `init --seed-sentenial-x` seeds 15 cited
records (fail-closed, defensive-only boundary, auth-every-route, scan
boundary, pricing/gates, audit lessons) into `datapack-sentenial-x/`, with
generated rules files in `examples/sentenial-x/` (drift-verified in sync).
Nothing is pushed to the Sentenial-X repo — that stays Erik's call.


## Architecture

```
                        ┌─────────────────────────────────────────────┐
   human / any agent ──▶│  cli.py  (argparse, exit codes 0/1/2)       │
                        └──────┬───────────────┬──────────────┬───────┘
                               │               │              │
                    ┌──────────▼─────┐  ┌──────▼───────┐  ┌───▼────────────┐
                    │  store.py      │  │ retrieval.py │  │  review.py     │
                    │  Datapack      │  │ TF-IDF search│  │ pattern + AST  │
                    │  lock/atomic/  │  │ gaps, packs, │  │ checks, waivers│
                    │  versioned     │  │ token est.   │  │ diff parsing   │
                    └──────┬─────────┘  └──────┬───────┘  └───┬────────────┘
                           │                   │              │
                    ┌──────▼───────────────────▼──────────────▼───────┐
                    │        datapack.json  (schema v1, versioned)    │
                    │  standards · decisions · lessons · conventions  │
                    └──────┬──────────────────────────────┬───────────┘
                           │ adapters.py                  │ lifecycle.py
              ┌────────────▼─────────────┐      ┌─────────▼──────────────┐
              │ CLAUDE.md                │      │ Feature state machine  │
              │ .cursor/rules/*.mdc      │      │ design→code→review→    │
              │ AGENTS.md   GEMINI.md    │      │ merge + merge gate     │
              │ + drift_check            │      │ Metrics JSONL log      │
              └──────────────────────────┘      └────────────────────────┘

   langchain_tools.py ── 5 tools over the same modules (plain functions
                         if langchain_core is absent)
   seed.py ───────────── Erik's 13 cited records
   demo.py ───────────── learn-once proof, real measured numbers
```

Design invariant: **the datapack is the only source of truth.** Rules
files are renderings, never sources; review rules come from datapack
records (plus a small always-on AST check set); retrieval reads the same
records. A lesson recorded once therefore propagates to every consumer
with no copy step — that is the whole point of the system.

## Module map

| Module | Lines | Responsibility |
|---|---|---|
| `pmemory/store.py` | 262 | Datapack schema, validation, secret refusal, locking, atomic writes, version conflicts, migration, Markdown export |
| `pmemory/retrieval.py` | 239 | Tokenizer, stemming-lite, synonym expansion, TF-IDF cosine search, gap detection, context packs, token estimator |
| `pmemory/review.py` | 223 | Pattern-spec checks, Python AST checks, waivers, severity filter, unified-diff review, LLM prompt pack |
| `pmemory/cli.py` | 152 | argparse CLI, JSON output, exit-code contract |
| `pmemory/lifecycle.py` | 147 | `Feature` stage state machine + merge gate, `Metrics` append-only JSONL |
| `pmemory/demo.py` | 85 | Learn-once end-to-end proof with measured numbers |
| `pmemory/adapters.py` | 82 | Rules-file generation for 4 agents, drift detection |
| `pmemory/seed.py` | 77 | Erik's 13 real, source-cited records |
| `pmemory/langchain_tools.py` | 66 | 5 LangChain tools + system prompt |
| `pmemory/__main__.py` | 2 | `python3 -m pmemory` entry point |

## Datapack schema (v1)

Top level:

```json
{
  "schema_version": 1,
  "project": "Erik projects (Sentenial-X et al.)",
  "version": 14,
  "created": "2026-12-24",
  "standards": [], "decisions": [], "lessons": [], "conventions": []
}
```

`version` increments on every write and is the optimistic-concurrency
token (see *Store concurrency*). Record ids are
`<kind-singular>-<slug-of-title, ≤48 chars>-<6 hex chars>`; on collision a
4-hex suffix is appended. Every record gets `id` and `created`
(ISO date) automatically. `all_records()` flattens the four lists and
tags each record with `kind` (`standard`/`decision`/`lesson`/`convention`).

### Record fields

**Standard** (`add_standard`): `title` (defaults to first 60 chars of
text), `text` (required, non-empty), `severity`
(`critical|high|medium|low|info`, default `medium`), `scope` (list of
fnmatch globs, default `["**/*"]`), `rationale`,
`forbidden_patterns`, `required_patterns`, `tags`, `source`.

**Decision / ADR** (`add_decision`): `title` (required), `context`,
`decision`, `consequences`, `date`, `supersedes` (id of the decision it
replaces, or `null`), `tags`, `source`.

**Lesson** (`add_lesson`): `title` (required), `broke`, `fix`,
`guardrail`, `agent` (which agent/session learned it), `tags`,
`severity` (default `high`), `forbidden_patterns`, `source`. Lessons are
the learn-once vehicle: give one a `forbidden_patterns` entry and it
becomes an enforceable review rule, not just prose.

**Convention** (`add_convention`): `title`, `text` (required), `scope`,
`tags`, `source`. Conventions carry no patterns, so they inform agents
via rules files and retrieval but are not machine-checked.

### Pattern specs

`forbidden_patterns` / `required_patterns` entries are either a plain
regex string or a dict:

```json
{"pattern": "verify\\s*=\\s*False", "flags": "i", "multiline": false, "severity": "critical"}
```

- `flags`: any of `i` (IGNORECASE), `m` (MULTILINE), `s` (DOTALL),
  `x` (VERBOSE); unknown letters are ignored.
- `multiline: true` additionally forces `re.M | re.S` and matches against
  the whole file text (line number derived from match offset) instead of
  line-by-line.
- `severity`: per-pattern override; falls back to the record's severity.

Patterns are regex-compiled at add time; an invalid regex is refused
with a clean error before anything is stored.

## Retrieval

`search(pack, query, scope_path=None, limit=10)` returns ranked records
with scores **and** explicit gaps. It never returns a silently empty
result — that is the answer to the retrieval quality paradox: if memory
doesn't cover a term, the caller is told, by term.

### Tokenization and stemming

- Tokens: `[a-z0-9_./-]+` on lowercased text, stopwords removed
  (`the a an and or of to in for on with is are be this that it as at by
  from`), minimum length 3.
- Stemming-lite: one suffix rule from a fixed table (`ational→ate`,
  `iveness→ive`, `fulness→ful`, `ousness→ous`, `ization→ize`,
  `isation→ise`, `ments/ment/ness→∅`, `ities→ity`, `ing/edly/ed→∅`,
  `ies→y`, `es/s→∅`), applied only when the remaining stem is >3 chars,
  then a trailing `e` is dropped if length >4. Predictable beats clever:
  `testing`/`tests`/`test` conflate, and the behavior is unit-tested.

### Synonym expansion

Query terms expand through a built-in dev-vocabulary map (52 keys:
`credentials→secret/password/token`, `cert→certificate/tls`,
`fake→mock/simulated/placeholder/stub`, `db→database/sql/postgres`,
`deploy→deployment/release/ship/production`, …). Original terms weigh
**1.0**, expansions **0.6**, so a paraphrase query ("credentials
hardcoded") hits the secrets standard without outranking exact matches.

### Scoring

Field-weighted TF-IDF cosine similarity, computed per query over the
(scope-filtered) record set — no persisted index, which is fine at
datapack scale and means the index can never be stale:

- Document term counts: **title ×3, tags ×2, body ×1** (body = title,
  text, decision, context, broke, fix, guardrail, rationale,
  consequences, tags).
- Term weight: `(1 + ln(tf)) · idf`, where
  `idf = ln((N+1)/(df+1)) + 1` (smoothed; never zero or negative).
- Query vector: `expansion_weight · idf`.
- Score: cosine similarity, rounded to 3 decimals. Scores below
  **0.08** are flagged `low_confidence: true` rather than hidden.
- Scope filter: a record applies to `scope_path` if any of its globs
  fnmatches the path (with a `**/`-stripped fallback so `**/*.py` also
  matches a bare `app.py`).

### Gap types

| Gap | Meaning |
|---|---|
| `no_record_for_term` | A query term (and all its synonyms) matched nothing — memory has no record covering it |
| `no_coverage_for_scope` | Scope path given and zero results — nothing covers that path |
| `only_low_confidence_matches` | Results exist but every score < 0.08 |
| `empty_result` | No results at all; carries a note to record a standard/decision/lesson |

### Context packs and the token estimator

`context_pack(pack, task, token_budget=2000, scope_path=None)`:

1. Searches with `limit=1000` (effectively all matches, ranked).
2. Greedily packs rendered records (`[id] (kind) title` + body fields)
   in rank order while `used + cost ≤ budget`. A record that doesn't fit
   is skipped, not fatal — smaller lower-ranked records can still pack.
   The first record always packs even if it alone exceeds the budget,
   so a pack is never empty when matches exist.
3. Measures the **baseline**: every record in the datapack rendered and
   estimated — the naive full-dump an agent would otherwise get.
   Reports `tokens_used`, `baseline_tokens`, `tokens_saved`,
   `savings_pct`, `packed_ids`, and the search `gaps`.

`estimate_tokens` is a word/punctuation-aware estimator, not chars/4:
alphabetic runs cost `1 + max(0, len-4)//4`, digit runs split into
≤3-digit chunks, each punctuation/symbol costs 1. It is labeled an
estimate in pack output (`token_estimate` field); a test asserts its
error stays within 35% of reference samples. It is consistent enough
for before/after comparison, which is what savings claims rest on.

## Adapters and drift

`adapters.TARGETS`:

| Agent | Generated file |
|---|---|
| Claude Code | `CLAUDE.md` |
| Cursor | `.cursor/rules/project-memory.mdc` |
| Codex | `AGENTS.md` |
| Gemini | `GEMINI.md` |

`render_rules(pack, agent)` renders standards (id, severity, scope, text,
rationale), decisions (id, title, decision, consequences), lessons (id,
title, broke/fix/guardrail) and conventions (id, text), under a header:

```
<!-- GENERATED from project-memory datapack v{version}. Do not edit by hand; edit the datapack and regenerate. -->
```

The same record ids appear in all four files — a test asserts a rule
present in one is present in all. `generate_all` resolves each
destination and refuses any path that escapes the target root, writes via
temp file + rename, and creates parent directories (`.cursor/rules/`).

`drift_check(pack, root)` compares on-disk files against freshly
rendered output and reports per agent:

- `missing` — file absent (all record ids listed as missing)
- `stale_or_edited` — content differs and some record ids are absent
- `edited_but_complete` — content differs but every id is present
  (hand-edited; regenerate to resync)
- `in_sync` — byte-identical to generated output

plus a top-level `in_sync` boolean across all four. Drift is a report,
not an auto-fix: regeneration is an explicit `generate` call.

## Review engine

`review_files(pack, paths)`, `review_diff(pack, diff_text)` and
`review_text(pack, path, text)` return:

```json
{"files_reviewed": 1, "violations": [...], "waived": [...],
 "clean": false, "by_severity": {"critical": 1, "high": 0, "...": 0}}
```

Each violation: `rule_id`, `kind`, `severity`, `file`, `line`,
`pattern`, `excerpt` (≤160 chars), `rule` (the standard text or lesson
guardrail). Only records with patterns are machine-checked, and only
when their scope globs match the file path.

- **Forbidden patterns**: line-by-line by default (real line numbers);
  `multiline` specs match whole-text with offset-derived line numbers.
- **Required patterns**: violation at line 0 if absent from the file.
- **Invalid pattern in datapack** (e.g. hand-edited JSON): reported as a
  medium-severity violation, never a crash. Review fails closed.
- **Diff mode**: parses unified diffs, checks **added lines only**
  (`+` lines, excluding `+++` headers), and remaps violation line
  numbers back to real file lines using the `@@ +N` hunk offsets.
  Removed/context lines are never flagged.
- **Waivers**: `waivers=[{"rule_id": ..., "reason": ...}]`. A waiver
  without a non-empty reason raises `ValueError`. Waived violations move
  to the `waived` list — reported separately, never silently dropped,
  and they don't affect `clean`.
- **Severity filter**: `min_severity` keeps violations at or above the
  cutoff in `critical > high > medium > low > info` order.
- **LLM prompt pack**: `review_prompt_pack(pack, diff, token_budget=3000)`
  builds a structured reviewer prompt — context pack for the diff
  (first 2,000 chars as the query), gap list, output contract
  (`rule_id | severity | file:line | what broke | fix`, or `CLEAN`),
  and an explicit "do not invent rules" instruction — for the semantic
  checks deterministic patterns can't do.

### Built-in Python AST checks

Always on for `.py` files, independent of datapack content (rule ids
`ast-*`). Parsed with `ast.parse`; a syntax error is itself a
high-severity violation (`ast-syntax-error`), not an exception.

| Rule id | Severity | Trigger |
|---|---|---|
| `ast-eval-exec` | critical | Any `eval(...)` / `exec(...)` call (name or attribute) |
| `ast-tls-verify-false` | critical | `verify=False` keyword on any call |
| `ast-hardcoded-secret` | critical | Assignment to a name/attribute ending `api_key`/`secret`/`password`/`passwd`/`token` (case-insensitive) of a string literal ≥16 chars |
| `ast-shell-true` | high | `shell=True` keyword on any call |
| `ast-bare-except` | medium | `except:` with no exception type |

These are deliberately narrow, high-precision checks. They complement,
and are counted separately from, datapack rules — the demo reports both
so learn-once gains aren't inflated by built-ins.

## Store concurrency and durability

Single-file JSON, hardened for concurrent agent writers:

- **Locking**: every write path takes an exclusive `fcntl.flock` on
  `<datapack>.json.lock` (created alongside the datapack).
- **Atomic writes**: serialize to a temp file in the same directory,
  `flush` + `os.fsync`, then `os.replace` over the datapack. A crash
  mid-write leaves either the old or the new file, never a torn one;
  the temp file is unlinked on failure.
- **Merge-on-add**: `_add` reloads the datapack from disk *under the
  lock* before appending, so concurrent writers merge instead of
  clobbering. Tested: 4 processes × 8 adds = 32/32 records, zero loss.
- **Version conflict**: `save()` compares the on-disk `version` against
  the version loaded; a stale copy raises `VersionConflict` instead of
  overwriting newer data (`force=True` overrides, explicitly).
- **Schema migration**: v0 files (no `schema_version`) are migrated in
  memory (`schema_version=1`, defaults for `version`/`project`, empty
  kind lists). A future schema version, corrupt JSON, or a non-object
  root raises a clean `DatapackError` naming the file — never a
  traceback to the user.
- **Validation on add**: non-empty title/text, severity enum, regex
  compile check, scope traversal refusal (absolute paths and `..`
  segments rejected).

## Security model

- **Secrets are refused, not stored.** Every field of every record
  (except pattern/id/created fields, which legitimately contain
  secret-*shaped* regexes) is scanned against four shapes before add:
  `api_key|secret|password|passwd|token|private_key [: =] <16+ chars>`,
  known token prefixes (`sk-`, `ghp-`, `gho-`, `xox[baprs]-`, `AKIA-`
  + 16 chars), PEM private-key headers, and bare 64-hex strings.
  A match raises `DatapackError` telling the caller to reference the
  env var name instead. Project memory gets committed to repos and
  pasted into agent contexts; it must never become a secret store.
- **Path traversal guards**: scope globs can't be absolute or contain
  `..`; adapter generation refuses destinations outside the target root.
- **Fail closed**: invalid datapack patterns become violations, corrupt
  metrics lines are skipped (report still produced), unknown lifecycle
  stages and out-of-order transitions raise, merge gate defaults to
  blocked.
- **No network, no subprocess, no eval** anywhere in the package.
  Stdlib only; the only optional import is `langchain_core` for tool
  wrapping, and its absence degrades to plain functions.

## Lifecycle and merge gate

`Feature` tracks one feature's design → code → review → merge flow in a
JSON file (`name`, `task`, `stage`, `history` with UTC timestamps,
`review`, `waivers`), saved atomically (temp + rename).

- Transitions are **strictly sequential**: `advance(to)` only accepts
  the immediate next stage; skipping or going backward raises.
- `stage_context(pack, token_budget=2000)` pulls a context pack for
  `"<name> <task> <stage>"` so each stage starts from team memory.
- `record_review(result)` stores the review outcome (`clean`,
  `violations`, timestamp).
- **Merge gate** (`merge_gate()`, enforced by `advance("merge")`):
  blocked if no review recorded; allowed if review is clean; allowed
  if every violation's rule id has a waiver; otherwise blocked with
  the unwaived rule ids named. Waivers require a reason (and record
  `by` + timestamp).
- Loading validates the stage value and JSON shape; corrupt files
  raise clean errors.

## Metrics

`Metrics(path)` is an append-only JSONL log. Each event:
`{"event": ..., "at": <UTC ISO>, ...fields}`. `report()` aggregates
`violations`, `rework_rounds`, `repeated_prompts`, `tokens_used`,
`tokens_saved` across all events, plus a `before_vs_after` split on
`phase: "before"|"after"` for the three quality counters. Corrupt or
blank lines are skipped, never fatal. This is the measurement surface
for the before/after claim: rule violations caught, rework rounds,
repeated prompts, tokens packed vs full-dump baseline.

## CLI reference

Global: `--datapack PATH` (default `datapack/datapack.json`), before the
subcommand. Exit codes: **0** ok/clean, **1** review violations or
blocked merge gate, **2** usage/input error (clean `error: ...` on
stderr, no traceback).

| Command | Arguments / flags | Output |
|---|---|---|
| `init` | `--project NAME`, `--seed-erik` | `{datapack, records}` |
| `add-standard` | `text`, `--severity`, `--scope` (repeatable), `--rationale`, `--forbid` (repeatable), `--require` (repeatable), `--tag` (repeatable) | created record |
| `add-decision` | `title`, `--context`, `--decision`, `--consequences`, `--supersedes` | created record |
| `add-lesson` | `title`, `--broke`, `--fix`, `--guardrail`, `--agent`, `--forbid` (repeatable) | created record |
| `list` | — | `[{id, kind, title}]` |
| `search` | `query`, `--scope PATH` | `{results: [{id, score, low_confidence}], gaps}` |
| `pack` | `task`, `--budget N` (default 2000), `--scope PATH` | context pack dict incl. savings + gaps |
| `generate` | `--root DIR` (default `.`) | `{agent: written_path}` |
| `drift` | `--root DIR` (default `.`) | per-agent drift report + `in_sync` |
| `review` | `files...`, `--diff PATH\|-`, `--prompt`, `--waive RULE_ID:REASON` (repeatable), `--min-severity` | review result; exit 1 if not clean |
| `feature` | `create\|advance\|gate\|waive`, `--path` (default `feature.json`), `--name`, `--task`, `--to`, `--rule`, `--reason` | feature state / gate result; exit 1 if gate blocked |
| `metrics` | `--path` (default `metrics.jsonl`) | metrics report |
| `export` | — | datapack as Markdown |
| `demo` | — | learn-once demo report (below) |

Note: the CLI `feature` command covers create/advance/gate/waive;
recording a review result into a feature is currently a library call
(`Feature.record_review`), as the demo does.

## LangChain tools

`pmemory/langchain_tools.py` exposes five tools over the same modules,
reading the datapack path from `PMEMORY_DATAPACK` (default
`datapack/datapack.json`). If `langchain_core` is importable they are
wrapped with `@tool`; otherwise they remain plain functions returning
JSON strings (same pattern as Erik's Firefly / Rekit Advisor agents).

| Tool | Signature | Wraps |
|---|---|---|
| `context_pack_tool` | `(task, token_budget=2000)` | `retrieval.context_pack` |
| `search_memory_tool` | `(query)` | `retrieval.search` (ids/scores/titles + gaps) |
| `record_lesson_tool` | `(title, broke, fix, guardrail, agent="")` | `Datapack.add_lesson` |
| `review_diff_tool` | `(diff_text)` | `review.review_diff` |
| `drift_check_tool` | `(root=".")` | `adapters.drift_check` |

`SYSTEM_PROMPT` (also in `SYSTEM_PROMPT.md`) instructs the agent to
search memory before architecture changes, start from a context pack and
report gaps instead of guessing, record lessons immediately, review
against memory citing rule ids, never hand-edit generated files, and
never invent a standard — a missing record is a gap to record, not fill.

## Seed data

`init --seed-erik` loads 13 records from `seed.py`, each citing its
source (verified 2026-12-24 against Erik's standing rules): 8 standards
(real-not-simulated, no secrets in chat/markdown/code, fail closed, Pi
naming, Pi apps separate, separate products/databases/accounts, mode
gating + dry-run discipline, tests with every change), 2 decisions
(Sentenial-X sole focus; vendor-neutral memory over Meko/Alfred),
2 lessons (empty search proves nothing; root `.env` in a public repo),
1 convention (honest state labels). Two standards and one lesson carry
machine-checkable forbidden patterns, so review works out of the box.
`examples/` contains the four rules files generated from this seed;
`datapack/datapack.json` is the seeded datapack itself.

## Demo (real run, labeled demo)

`python3 -m pmemory demo` runs the full loop in a temp directory:
seed → review `verify=False` code **before** any lesson exists →
Agent A records the lesson once → all 4 rules files regenerate →
Agent B's review flags the same mistake → lifecycle gate blocks a dirty
review, then merges after a clean one. Rerun 2026-12-24:

- Records: 14 (13 seed + 1 demo lesson)
- Datapack-rule violations caught: **0 before → 1 after**
  (`client.py:2`, lesson rule id, severity high)
- Built-in AST violations before: 1 (counted separately, honestly)
- Lesson present in all **4** agent files; drift `in_sync: true`
- Context pack: **612 tokens used vs 1,007 baseline — 395 saved
  (39.2%)** at an 800-token budget; gaps reported for `add`, `external`
- Merge gate blocked the dirty review; feature reached `merge`
- Metrics before/after logged from the run (rework 1→0, repeated
  prompts 1→0 — demo-scripted phases, labeled as such)

## Testing

43 tests, `python3 -m unittest discover -s tests`, stdlib `unittest`,
no fixtures beyond temp dirs:

- `tests/test_pmemory.py` (10): seed round-trip + citations, add all
  record kinds, ranking + gaps, pack budget/savings math, same rule in
  all 4 files + drift detection, violation detection, diff added-lines
  only, merge gate + waiver, metrics before/after, learn-once flow.
- `tests/test_gaps_fixed.py` (16): paraphrase/synonym hit, stemming hit,
  gaps still explicit after upgrades, token-estimator measured error,
  AST checks (incl. verify=False + hardcoded secret), pattern-dict
  flags/multiline/severity, waiver reason + reporting, min-severity
  filter, concurrent writers no loss (4 procs × 8 adds), version
  conflict on stale save, secret refusal, validation + traversal,
  schema migration + future-schema refusal, clean errors + exit codes,
  corrupt metrics line tolerated.

## Extension points

- **New agent target**: add one entry to `adapters.TARGETS`; generation,
  drift and the demo pick it up automatically.
- **New synonym clusters**: extend `retrieval.SYNONYMS` (query-side only;
  no reindex needed since scoring is per-query).
- **New AST checks**: add a branch in `review._ast_violations` with a
  stable `ast-*` rule id and severity; waivers/filters apply for free.
- **Embeddings retrieval**: `search()`'s return contract
  (`results` with scores + `gaps`) is the seam — a vector backend can
  replace TF-IDF scoring without touching packs, CLI or tools, as long
  as gap reporting is preserved.
- **Record kinds**: `store.KINDS` drives storage, `all_records()`,
  export and adapters; a new kind needs an `add_*` method and a render
  section.
- **Schema evolution**: bump `SCHEMA_VERSION` and add a step in
  `_migrate`; older files upgrade in memory, newer files refuse cleanly.

## Honest limits

- Retrieval is hybrid TF-IDF/BM25/recency/authority + synonyms/typos, not embeddings; deep paraphrase can
  still miss — but misses surface as gaps, not silence.
- Deterministic review covers machine-checkable patterns + Python AST
  checks. Other languages and semantic rules need the LLM prompt pack
  (`review --prompt`), whose output is only as good as the reviewing
  model.
- Token counts are estimates (error-bounded in tests), consistent for
  before/after comparison, not a vendor tokenizer.
- Single-file JSON with locking: safe for a team datapack with
  occasional concurrent writers, not a high-throughput multi-writer DB.
  Scoring is O(records × terms) per query with no persisted index —
  right-sized for hundreds of records, not millions.
- Scope matching is fnmatch, not full gitignore semantics.
- `supersedes` is recorded but not enforced: a superseded decision still
  renders and retrieves until removed. Treat it as documentation, or
  delete the old record.
- Seeded standards are Erik's real ones with sources cited per record;
  add your team's the same way.

## License

MIT — see LICENSE.
