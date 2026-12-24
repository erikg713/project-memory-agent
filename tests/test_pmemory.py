import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pmemory.adapters import TARGETS, drift_check, generate_all
from pmemory.demo import run_demo
from pmemory.lifecycle import Feature, Metrics
from pmemory.retrieval import context_pack, search
from pmemory.review import review_diff, review_text
from pmemory.seed import seed_erik
from pmemory.store import Datapack


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = seed_erik(str(self.root / "datapack.json"))

    def tearDown(self):
        self.tmp.cleanup()


class TestStore(Base):
    def test_round_trip_and_seed_cited(self):
        loaded = Datapack.load(self.root / "datapack.json")
        self.assertEqual(len(loaded.all_records()), len(self.pack.all_records()))
        self.assertTrue(all(r.get("source") for r in loaded.all_records()))
        titles = " ".join(r["title"] for r in loaded.all_records())
        self.assertIn("Pi naming", titles)
        self.assertIn("Fail closed", titles)

    def test_add_records(self):
        s = self.pack.add_standard("No print debugging", severity="low")
        d = self.pack.add_decision("Use JSON datapack", decision="one file")
        l = self.pack.add_lesson("Broke X", broke="b", fix="f", guardrail="g", agent="A")
        self.assertTrue(s["id"] and d["id"] and l["id"])


class TestRetrieval(Base):
    def test_ranking_and_gaps(self):
        r = search(self.pack, "secrets hardcoded api key security")
        self.assertTrue(r["results"])
        self.assertIn("secrets", r["results"][0]["record"]["title"].lower())
        r2 = search(self.pack, "kubernetes helm chart")
        self.assertEqual(r2["results"], [])
        self.assertTrue(any(g["type"] == "empty_result" for g in r2["gaps"]))

    def test_pack_budget_and_savings_math(self):
        p = context_pack(self.pack, "security secrets fail closed", token_budget=300)
        self.assertLessEqual(p["tokens_used"], 300 + 200)  # first record may exceed alone
        self.assertEqual(p["tokens_saved"], max(0, p["baseline_tokens"] - p["tokens_used"]))
        self.assertGreater(p["baseline_tokens"], p["tokens_used"])


class TestAdapters(Base):
    def test_same_rule_all_files_and_drift(self):
        written = generate_all(self.pack, self.root / "repo")
        self.assertEqual(set(written), set(TARGETS))
        rule_id = self.pack.data["standards"][0]["id"]
        for path in written.values():
            self.assertIn(rule_id, Path(path).read_text())
        self.assertTrue(drift_check(self.pack, self.root / "repo")["in_sync"])
        # hand-edit one file: drift must be reported
        agents = self.root / "repo" / "AGENTS.md"
        agents.write_text(agents.read_text().replace(rule_id, "removed"))
        report = drift_check(self.pack, self.root / "repo")
        self.assertFalse(report["in_sync"])
        self.assertIn(rule_id, report["codex"]["missing_ids"])


class TestReview(Base):
    def test_violation_detection(self):
        v = review_text(self.pack, "app.py", 'api_key = "abcdef0123456789xyz"\n')
        self.assertTrue(v)
        self.assertEqual(v[0]["severity"], "critical")
        self.assertEqual(v[0]["line"], 1)

    def test_diff_only_added_lines(self):
        diff = ("+++ b/app.py\n@@ -1,2 +1,3 @@\n context\n"
                '+api_key = "abcdef0123456789xyz"\n')
        r = review_diff(self.pack, diff)
        self.assertFalse(r["clean"])
        self.assertEqual(r["violations"][0]["line"], 2)


class TestLifecycle(Base):
    def test_gate_and_waiver(self):
        f = Feature.create(self.root / "f.json", "feat", "task")
        f.advance("code"); f.advance("review")
        self.assertFalse(f.merge_gate()["allowed"])  # no review yet
        f.record_review({"clean": False, "violations": [{"rule_id": "r1"}]})
        self.assertFalse(f.merge_gate()["allowed"])
        with self.assertRaises(ValueError):
            f.advance("merge")
        f.add_waiver("r1", "accepted risk, ticket 123", by="Erik")
        self.assertTrue(f.merge_gate()["allowed"])
        f.advance("merge")
        self.assertEqual(f.data["stage"], "merge")

    def test_metrics_before_after(self):
        m = Metrics(self.root / "m.jsonl")
        m.log("review", phase="before", violations=0, rework_rounds=2, repeated_prompts=3)
        m.log("review", phase="after", violations=4, rework_rounds=0, repeated_prompts=0)
        m.log("context_pack", tokens_used=100, tokens_saved=400)
        r = m.report()
        self.assertEqual(r["tokens_saved_vs_full_dump"], 400)
        self.assertEqual(r["before_vs_after"]["before"]["rework_rounds"], 2)


class TestDemo(unittest.TestCase):
    def test_learn_once_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_demo(Path(tmp) / "demo")
        self.assertEqual(result["before_violations_caught"], 0)
        self.assertEqual(result["after_violations_caught"], 1)
        self.assertTrue(result["lesson_in_all_4_agent_files"])
        self.assertTrue(result["drift_in_sync"])
        self.assertGreater(result["tokens_saved"], 0)
        self.assertTrue(result["merge_gate_blocked_dirty_review"])
        self.assertEqual(result["feature_final_stage"], "merge")


if __name__ == "__main__":
    unittest.main()
