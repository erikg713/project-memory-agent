# Lifecycle demo — design → merged code with context throughout

Vendor-neutral Project Memory Agent (no Meko/Alfred branding or submission).
Run: `python3 examples/lifecycle-demo/run_demo.py` → `DEMO PASS`, full
commands/outputs in `transcript.txt`. Sandbox copy only; nothing pushed to
the Sentenial-X repo.

## Supporting setup (objectives 1–3, minimal)
- Codify: Sentenial-X datapack, 15 cited records (8 standards, 3 decisions,
  3 lessons, 1 convention) → CLAUDE.md + AGENTS.md + GEMINI.md +
  .cursor/rules/project-memory.mdc generated, drift `in_sync: true` ×4.
- Cross-tool / learn once: Claude Code session captured decision
  "Invite and activation codes are credentials" (`pmemory capture decision
  --agent claude-code`); regenerated rules files contain it in all 4 tools'
  files (grep count 1 each); context pack for the egress task packed it
  first (447 vs 1,580 naive tokens, 71.7% saved, gaps: []).
  Review enforcement: `logger.info(invite_code)` flagged critical;
  compliant code clean.

## Objective 4 — lifecycle (the demo)
Feature: **Block invite/activation code egress** (real hardening gap:
`invite_code`/`activation_code` kinds were not sensitive in egress.py).

1. **Design** — `pmemory feature create`; stage context pack carried the
   captured decision + fail-closed/no-secrets standards.
2. **Code** — sandbox copy of `sentenial/egress.py`: added
   `("invite","code")`, `("activation","code")` sensitive pairs and
   `invitecode`/`activationcode` compounds (`egress-invite-code.patch`).
   New tests (`test_invite_egress.py`): invite_code, activation_code,
   inviteCode, invitecode, activation-code blocked; invite_status,
   activation_status, status_code benign — pass.
3. **Review** — `pmemory review egress.py` clean, recorded into feature.
   Gate before recording correctly blocked: `allowed:false, no review recorded`.
4. **Merge** — gate `allowed:true, review clean`; feature advanced to
   `merge` stage (`feature.json`, full stage history with timestamps).
   Merge-ready verdict only — applying the patch to the real Sentenial-X
   tree/repo is Erik's call, not done here.

## Metrics
- Context pack: 447/1,580 tokens (71.7% saved); second task 492/1,580 (68.9%).
- Agent test suite: 43/43 pass.
- Honest limit: `pmemory eval` labels are built for the demo pack, not the
  Sentenial-X pack (recall@3 0.5 there) — not claimed as Sentenial-X recall.
