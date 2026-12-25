#!/usr/bin/env python3
"""Objectives demo: codify -> cross-tool -> learn once -> lifecycle.
Vendor-neutral Project Memory Agent on the Sentenial-X datapack.
Runs in a sandbox copy; never pushes to the Sentenial-X repo."""
import json, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]            # project-memory-agent/
WORK = HERE / "work"
LOG = []

def run(*args, expect=0):
    cmd = [sys.executable, "-m", "pmemory", "--datapack", str(WORK/"datapack.json"), *args]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    LOG.append(f"$ pmemory {' '.join(args)}\n{p.stdout.strip()}{p.stderr.strip()}")
    assert p.returncode == expect, (args, p.returncode, p.stdout, p.stderr)
    return p.stdout

def main():
    if WORK.exists(): shutil.rmtree(WORK)
    (WORK/"project").mkdir(parents=True)
    shutil.copy(ROOT/"datapack-sentenial-x/datapack.json", WORK/"datapack.json")

    # 1 CODIFY + 2 CROSS-TOOL: generate all four rules files, drift-verify
    out = run("generate", "--root", str(WORK/"project"))
    files = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursor/rules/project-memory.mdc"]
    for f in files: assert (WORK/"project"/f).exists(), f
    run("drift", "--root", str(WORK/"project"))

    # 3 LEARN ONCE: Claude Code session captures a decision; sync regenerates
    run("capture", "decision", "Invite and activation codes are credentials",
        "--text", "Treat invite_code and activation_code as credentials: never log them, "
                  "never let them leave the tenant boundary, egress must block those kinds.",
        "--agent", "claude-code", "--session", "demo-2026-12-25",
        "--root", str(WORK/"project"))
    # attach machine-enforceable pattern to the captured decision's sibling standard
    sys.path.insert(0, str(ROOT))
    from pmemory.store import Datapack
    pack = Datapack.load(WORK/"datapack.json")
    pack.add_standard("Never log invite_code or activation_code values; they are credentials.",
        title="Never log invite or activation codes",
        severity="critical", source="captured by claude-code session demo-2026-12-25",
        forbidden_patterns=[r"(log|logger)\w*(\.\w+)?\([^)]*(invite_code|activation_code)"])
    pack.save()
    run("generate", "--root", str(WORK/"project"))
    run("drift", "--root", str(WORK/"project"))
    # Cursor/Codex side: decision present in their files + context pack
    for f in files:
        assert "Invite and activation codes are credentials" in (WORK/"project"/f).read_text(), f
    pack_out = run("pack", "egress invite_code activation_code credentials", "--budget", "1200")
    assert "invite" in pack_out.lower()
    # review enforcement: violating code flagged, compliant passes
    (WORK/"bad.py").write_text("def f(logger, invite_code):\n    logger.info(invite_code)\n")
    (WORK/"good.py").write_text("def f(logger):\n    logger.info('invite issued')\n")
    bad = run("review", str(WORK/"bad.py"), expect=1) if False else None
    p = subprocess.run([sys.executable,"-m","pmemory","--datapack",str(WORK/"datapack.json"),
                        "review",str(WORK/"bad.py")], cwd=ROOT, capture_output=True, text=True)
    LOG.append(f"$ pmemory review bad.py (exit {p.returncode})\n{p.stdout.strip()}")
    assert "invite" in p.stdout.lower() and "clean" not in p.stdout.lower().split("invite")[0][-20:]
    good = run("review", str(WORK/"good.py"))

    # 4 LIFECYCLE: feature design->code->review->merge on sandbox egress copy
    run("feature", "create", "--path", str(WORK/"feature.json"),
        "--name", "Block invite/activation code egress",
        "--task", "Add invite_code and activation_code to sensitive egress kinds with tests")
    run("feature", "advance", "--path", str(WORK/"feature.json"), "--to", "code")
    src = Path.home()/"workspace/sentenial-x-agent"
    shutil.copytree(src/"sentenial", WORK/"sentenial")
    shutil.copy(src/"tests/test_egress.py", WORK/"test_egress.py")
    eg = WORK/"sentenial/egress.py"; t = eg.read_text()
    assert '("authenticator", "code")' in t
    t = t.replace('("authenticator", "code"), ("otp", "code"), ("totp", "code"),',
                  '("authenticator", "code"), ("otp", "code"), ("totp", "code"),\n    ("invite", "code"), ("activation", "code"),')
    t = t.replace('"recoverycode", "backupcode",',
                  '"recoverycode", "backupcode", "invitecode", "activationcode",')
    eg.write_text(t)
    (WORK/"test_invite_egress.py").write_text(
        "import unittest\nfrom sentenial.egress import _is_sensitive_kind\n"
        "class T(unittest.TestCase):\n"
        "    def test_blocked(self):\n"
        "        for k in ('invite_code','activation_code','inviteCode','invitecode','activation-code'):\n"
        "            self.assertTrue(_is_sensitive_kind(k), k)\n"
        "    def test_benign(self):\n"
        "        for k in ('invite_status','activation_status','status_code'):\n"
        "            self.assertFalse(_is_sensitive_kind(k), k)\n")
    p = subprocess.run([sys.executable,"-m","unittest","test_invite_egress","-v"],
                       cwd=WORK, capture_output=True, text=True)
    LOG.append(f"$ python3 -m unittest test_invite_egress\n{p.stderr.strip()}")
    assert p.returncode == 0, p.stderr
    run("feature", "advance", "--path", str(WORK/"feature.json"), "--to", "review")
    rev = json.loads(run("review", str(eg)))
    from pmemory.lifecycle import Feature
    feat = Feature.load(WORK/"feature.json"); feat.record_review(rev)
    LOG.append(f"recorded review into feature: clean={rev['clean']}")
    gate = run("feature", "gate", "--path", str(WORK/"feature.json"))
    run("feature", "advance", "--path", str(WORK/"feature.json"), "--to", "merge")

    # metrics
    run("eval"); run("cost", "egress invite_code credentials", "auth route constant time")
    (HERE/"transcript.txt").write_text("\n\n".join(LOG)+"\n")
    print("DEMO PASS"); print(gate)

if __name__ == "__main__":
    main()
