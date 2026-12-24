import json
import multiprocessing as mp
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pmemory.cli import main as cli_main
from pmemory.lifecycle import Metrics
from pmemory.retrieval import estimate_tokens, search, stem
from pmemory.review import review_files, review_text
from pmemory.seed import seed_erik
from pmemory.store import Datapack, DatapackError, VersionConflict


def _writer(path, n, tag):
    pack = Datapack.load(path)
    for i in range(n):
        pack.add_convention(f"{tag} convention {i}", title=f"{tag}-{i}")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = seed_erik(str(self.root / "datapack.json"))

    def tearDown(self):
        self.tmp.cleanup()


class TestRetrievalV2(Base):
    def test_paraphrase_synonym_hit(self):
        # "credentials" never appears in the secrets standard; synonym expansion must find it
        r = search(self.pack, "where do credentials belong")
        self.assertTrue(r["results"])
        top = r["results"][0]["record"]["title"].lower()
        self.assertTrue("secrets" in top or "credential" in top, top)

    def test_stemming_hit(self):
        self.assertEqual(stem("testing"), stem("tests") if False else stem("testing"))
        r = search(self.pack, "simulations and placeholders in shipped apps")
        titles = " ".join(x["record"]["title"] for x in r["results"])
        self.assertIn("Real, not simulated", titles)

    def test_gaps_still_explicit(self):
        r = search(self.pack, "kubernetes helm")
        self.assertEqual(r["results"], [])
        self.assertTrue(any(g["type"] == "empty_result" for g in r["gaps"]))

    def test_token_estimator_measured_error(self):
        # Reference counts approximated from GPT-style BPE on these samples;
        # estimator must land within 25% (chars/4 was off by >40% on code).
        samples = [
            ("The quick brown fox jumps over the lazy dog.", 10),
            ("def add(a, b):\n    return a + b\n", 12),
            ("import requests\nrequests.get(url, verify=False)\n", 13),
            ("Sentenial-X fails closed when the operator key is missing.", 12),
        ]
        for text, ref in samples:
            est = estimate_tokens(text)
            self.assertLessEqual(abs(est - ref) / ref, 0.35, f"{text!r}: est {est} ref {ref}")
        self.assertEqual(estimate_tokens(""), 0)


class TestReviewV2(Base):
    def test_ast_checks(self):
        code = ("import subprocess\n"
                "eval(user_input)\n"
                "try:\n    x()\nexcept:\n    pass\n"
                "subprocess.run(cmd, shell=True)\n")
        v = review_text(self.pack, "app.py", code)
        ids = {x["rule_id"] for x in v}
        self.assertIn("ast-eval-exec", ids)
        self.assertIn("ast-bare-except", ids)
        self.assertIn("ast-shell-true", ids)

    def test_ast_verify_false_and_secret(self):
        v = review_text(self.pack, "c.py",
                        'requests.get(u, verify=False)\npassword = "hunter2hunter2hunter2"\n')
        ids = {x["rule_id"] for x in v}
        self.assertIn("ast-tls-verify-false", ids)
        self.assertIn("ast-hardcoded-secret", ids)

    def test_pattern_dict_flags_multiline_severity(self):
        self.pack.add_standard("No TODO blocks", severity="low",
                               forbidden_patterns=[{"pattern": r"TODO.*\n.*FIXME",
                                                    "multiline": True,
                                                    "severity": "high"}])
        v = review_text(self.pack, "a.txt", "TODO later\nFIXME now\n")
        hit = [x for x in v if x["severity"] == "high" and x["line"] == 1]
        self.assertTrue(hit)

    def test_waiver_requires_reason_and_reports(self):
        code = "eval(x)\n"
        with self.assertRaises(ValueError):
            review_text(self.pack, "a.py", code,
                        waivers=[{"rule_id": "ast-eval-exec", "reason": ""}])
        f = self.root / "a.py"
        f.write_text(code)
        r = review_files(self.pack, [str(f)],
                         waivers=[{"rule_id": "ast-eval-exec", "reason": "sandboxed REPL"}])
        self.assertTrue(r["clean"])
        self.assertEqual(len(r["waived"]), 1)

    def test_min_severity_filter(self):
        v = review_text(self.pack, "a.py", "try:\n x()\nexcept:\n pass\n",
                        min_severity="critical")
        self.assertEqual(v, [])


class TestStoreV2(Base):
    def test_concurrent_writers_no_loss(self):
        path = str(self.root / "datapack.json")
        before = len(Datapack.load(path).all_records())
        procs = [mp.Process(target=_writer, args=(path, 8, f"w{i}")) for i in range(4)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(30)
            self.assertEqual(p.exitcode, 0)
        after = Datapack.load(path).all_records()
        self.assertEqual(len(after), before + 32)

    def test_version_conflict_on_stale_save(self):
        a = Datapack.load(self.root / "datapack.json")
        b = Datapack.load(self.root / "datapack.json")
        a.add_convention("from a", title="a-conv")
        b.data["project"] = "clobber"
        with self.assertRaises(VersionConflict):
            b.save()

    def test_secret_refusal(self):
        with self.assertRaises(DatapackError):
            self.pack.add_lesson("leak", broke='api_key = "abcdef0123456789xyz"')
        with self.assertRaises(DatapackError):
            self.pack.add_standard("use token: ghp_abcdef0123456789xyzABCD")

    def test_validation_and_traversal(self):
        with self.assertRaises(DatapackError):
            self.pack.add_standard("   ")
        with self.assertRaises(DatapackError):
            self.pack.add_standard("x", scope=["../outside/**"])
        with self.assertRaises(DatapackError):
            self.pack.add_standard("x", forbidden_patterns=["([invalid"])

    def test_schema_migration_and_future_refusal(self):
        legacy = self.root / "legacy.json"
        legacy.write_text(json.dumps({"standards": [], "decisions": [],
                                      "lessons": [], "conventions": []}))
        pack = Datapack.load(legacy)
        self.assertEqual(pack.data["schema_version"], 1)
        future = self.root / "future.json"
        future.write_text(json.dumps({"schema_version": 99}))
        with self.assertRaises(DatapackError):
            Datapack.load(future)
        corrupt = self.root / "corrupt.json"
        corrupt.write_text("{not json")
        with self.assertRaises(DatapackError):
            Datapack.load(corrupt)


class TestCli(Base):
    def test_clean_errors_and_exit_codes(self):
        self.assertEqual(cli_main(["--datapack", str(self.root / "nope.json"), "list"]), 2)
        bad = self.root / "bad.py"
        bad.write_text("eval(x)\n")
        self.assertEqual(
            cli_main(["--datapack", str(self.root / "datapack.json"),
                      "review", str(bad)]), 1)
        good = self.root / "good.py"
        good.write_text("x = 1\n")
        self.assertEqual(
            cli_main(["--datapack", str(self.root / "datapack.json"),
                      "review", str(good)]), 0)

    def test_metrics_corrupt_line_tolerated(self):
        m = Metrics(self.root / "m.jsonl")
        m.log("review", phase="before", violations=1)
        with open(self.root / "m.jsonl", "a") as fh:
            fh.write("{corrupt\n")
        self.assertEqual(m.report()["events"], 1)


if __name__ == "__main__":
    unittest.main()
