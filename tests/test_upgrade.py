"""Upgrade tests: hybrid retrieval, silos, infra, Sentenial-X seed."""
import copy
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pmemory.adapters import generate_all
from pmemory.cli import main as cli_main
from pmemory.evaluate import compare_modes, evaluate, gap_report
from pmemory.infra import (IncrementalIndex, PackCache, cost_report,
                           export_bundle, import_bundle, verify_zero_external)
from pmemory.retrieval import advise_budget, search
from pmemory.seed import seed_erik
from pmemory.seed_sentenial import seed_sentenial_x
from pmemory.silos import Registry, capture, merge_datapacks, sync_once, sync_watch
from pmemory.store import Datapack, DatapackError


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = seed_erik(str(self.root / "datapack.json"))

    def tearDown(self):
        self.tmp.cleanup()


class TestHybridRetrieval(Base):
    def test_breakdown_and_coverage(self):
        r = search(self.pack, "secrets hardcoded api key")
        top = r["results"][0]
        self.assertIn("secrets", top["record"]["title"].lower())
        for key in ("tfidf", "bm25", "recency", "authority"):
            self.assertIn(key, top["score_breakdown"])
        self.assertGreater(r["term_coverage_pct"], 0)

    def test_typo_expansion_hybrid_only(self):
        hybrid = search(self.pack, "credentails hardcodde")
        titles = " ".join(x["record"]["title"] for x in hybrid["results"])
        self.assertIn("credential leak", titles)
        legacy = search(self.pack, "credentails hardcodde", mode="tfidf")
        legacy_titles = " ".join(x["record"]["title"] for x in legacy["results"])
        self.assertNotIn("credential leak", legacy_titles)

    def test_recency_and_authority_break_ties_not_relevance(self):
        pack = Datapack.init(self.root / "tie.json", "tie")
        pack.add_convention("widget frobnication guide", title="old convention")
        pack.data["conventions"][0]["created"] = "2020-01-01"
        pack.save(force=True)
        pack = Datapack.load(self.root / "tie.json")
        pack.add_standard("widget frobnication guide", title="new critical",
                          severity="critical", source="test")
        r = search(pack, "widget frobnication",
                   reference_date=date(2026, 12, 25))
        self.assertEqual(r["results"][0]["record"]["title"], "new critical")
        self.assertGreater(r["results"][0]["score_breakdown"]["authority"],
                           r["results"][1]["score_breakdown"]["authority"])

    def test_eval_recall_before_after(self):
        c = compare_modes(self.pack)
        self.assertGreaterEqual(c["after_hybrid"]["recall_at_k"]["recall@3"],
                                c["before_tfidf"]["recall_at_k"]["recall@3"])
        self.assertEqual(c["after_hybrid"]["gap_queries_correctly_flagged"], 1)
        self.assertGreater(c["after_hybrid"]["mrr"], 0.8)

    def test_gap_report_coverage(self):
        g = gap_report(self.pack, ["secrets hardcoded",
                                   "kubernetes helm chart"])
        self.assertEqual(g["queries_total"], 2)
        self.assertIn("kubernetes helm chart", g["uncovered_queries"])
        self.assertLess(g["term_coverage_pct"], 100.0)

    def test_advise_budget_too_small_and_recommendation(self):
        a = advise_budget(self.pack, "security secrets fail closed",
                          current_budget=200)
        self.assertIsNotNone(a["recommended_budget"])
        self.assertEqual(a["current_budget_verdict"]["assessment"], "too_small")
        big = advise_budget(self.pack, "security secrets fail closed",
                            current_budget=4000)
        self.assertEqual(big["current_budget_verdict"]["assessment"], "too_large")


class TestSilos(Base):
    def test_sync_regenerates_drift(self):
        repo = self.root / "repo"
        generate_all(self.pack, repo)
        (repo / "CLAUDE.md").write_text("hand edited, rules gone\n")
        result = sync_once(self.pack, repo)
        self.assertIn("claude", result["drifted_agents"])
        self.assertTrue(result["in_sync"])
        self.assertIn("GENERATED", (repo / "CLAUDE.md").read_text())

    def test_sync_watch_bounded_and_fixes_mid_watch(self):
        repo = self.root / "repo"
        generate_all(self.pack, repo)
        calls = {"n": 0}

        def fake_sleep(_):
            calls["n"] += 1
            if calls["n"] == 1:
                (repo / "AGENTS.md").write_text("drifted\n")

        result = sync_watch(self.pack, repo, iterations=3,
                            interval_seconds=0, sleep=fake_sleep)
        self.assertTrue(result["final_in_sync"])
        self.assertTrue(any("codex" in e["drifted_agents"]
                            for e in result["events"]))

    def test_capture_with_provenance_then_sync(self):
        repo = self.root / "repo"
        generate_all(self.pack, repo)
        out = capture(self.pack, "decision", "Use one datapack",
                      text="team memory, not tool memory",
                      agent="Cursor", session="s1")
        self.assertIn("Cursor", out["provenance"])
        pack = Datapack.load(self.root / "datapack.json")
        result = sync_once(pack, repo)
        self.assertTrue(result["in_sync"])
        self.assertIn(out["captured"]["id"], (repo / "GEMINI.md").read_text())

    def test_registry_multi_project(self):
        other = seed_sentenial_x(str(self.root / "sx.json"))
        reg = Registry(self.root / "registry.json")
        reg.register("erik", self.root / "datapack.json")
        reg.register("sentenial-x", self.root / "sx.json")
        listing = reg.list()
        self.assertEqual(listing["sentenial-x"]["records"],
                         len(other.all_records()))
        self.assertEqual(reg.resolve("erik").data["project"],
                         self.pack.data["project"])
        with self.assertRaises(DatapackError):
            reg.resolve("nope")

    def test_merge_additions_and_conflicts(self):
        base = copy.deepcopy(self.pack.data)
        ours = copy.deepcopy(base)
        theirs = copy.deepcopy(base)
        ours["conventions"].append({"id": "convention-ours-1", "title": "ours",
                                    "text": "o", "scope": ["**/*"], "tags": []})
        theirs["conventions"].append({"id": "convention-theirs-1",
                                      "title": "theirs", "text": "t",
                                      "scope": ["**/*"], "tags": []})
        # both modify the same standard differently
        ours["standards"][0]["text"] = "ours edit"
        theirs["standards"][0]["text"] = "theirs edit"
        # theirs deletes a convention ours modified
        conv_id = base["conventions"][0]["id"]
        ours["conventions"][0]["text"] = "modified by ours"
        theirs["conventions"] = [c for c in theirs["conventions"]
                                 if c["id"] != conv_id]
        result = merge_datapacks(base, ours, theirs)
        ids = {r["id"] for kind in ("standards", "decisions", "lessons",
                                    "conventions")
               for r in result["data"][kind]}
        self.assertIn("convention-ours-1", ids)
        self.assertIn("convention-theirs-1", ids)
        self.assertIn(conv_id, ids)  # report mode never silently deletes
        types = {c["type"] for c in result["conflicts"]}
        self.assertEqual(types, {"both_modified", "delete_vs_modify"})
        resolved = merge_datapacks(base, ours, theirs, strategy="theirs")
        std_id = base["standards"][0]["id"]
        std = next(r for r in resolved["data"]["standards"]
                   if r["id"] == std_id)
        self.assertEqual(std["text"], "theirs edit")


class TestInfra(Base):
    def test_bundle_round_trip_and_tamper_refusal(self):
        bundle = self.root / "pack.bundle.json"
        out = export_bundle(self.pack, bundle)
        self.assertEqual(out["records"], len(self.pack.all_records()))
        dest = self.root / "imported.json"
        imported = import_bundle(bundle, dest)
        self.assertTrue(imported["sha256_verified"])
        self.assertEqual(imported["records"], out["records"])
        data = json.loads(bundle.read_text())
        data["datapack"]["project"] = "tampered"
        bundle.write_text(json.dumps(data))
        with self.assertRaises(DatapackError):
            import_bundle(bundle, self.root / "x.json")

    def test_incremental_index_only_changed(self):
        idx = IncrementalIndex()
        first = idx.update(self.pack)
        self.assertEqual(len(first["changed_ids"]),
                         len(self.pack.all_records()))
        second = idx.update(self.pack)
        self.assertEqual(second["changed_ids"], [])
        self.pack.add_convention("new rule", title="new")
        third = idx.update(Datapack.load(self.root / "datapack.json"))
        self.assertEqual(len(third["changed_ids"]), 1)

    def test_cache_version_invalidation(self):
        cache = PackCache(ttl_seconds=60)
        calls = {"n": 0}

        def compute():
            calls["n"] += 1
            return calls["n"]

        self.assertEqual(cache.get_or_compute(self.pack, "k", compute), 1)
        self.assertEqual(cache.get_or_compute(self.pack, "k", compute), 1)
        self.pack.add_convention("bump", title="bump")
        pack = Datapack.load(self.root / "datapack.json")
        self.assertEqual(cache.get_or_compute(pack, "k", compute), 2)
        self.assertEqual(cache.stats["invalidations"], 1)

    def test_cost_report_and_zero_external(self):
        report = cost_report(self.pack, ["security secrets fail closed"],
                             price_per_1k_tokens=0.01)
        self.assertGreater(report["tokens_saved"], 0)
        self.assertEqual(report["external_services"], [])
        self.assertIn("cost_saved", report)
        verified = verify_zero_external()
        self.assertTrue(verified["zero_external_services"], verified)
        self.assertEqual(verified["network_modules_found"], [])


class TestSentenialSeedAndCli(Base):
    def test_sentenial_seed_cited_no_secrets(self):
        pack = seed_sentenial_x(str(self.root / "sx.json"))
        self.assertGreaterEqual(len(pack.all_records()), 12)
        self.assertTrue(all(r.get("source") for r in pack.all_records()))
        titles = " ".join(r["title"] for r in pack.all_records()).lower()
        for needle in ("fail closed", "defensive-only", "sole goal",
                       "pricing", "scan boundary"):
            self.assertIn(needle, titles)
        repo = self.root / "sx-repo"
        generate_all(pack, repo)
        self.assertIn("Sentenial-X", (repo / "CLAUDE.md").read_text())

    def test_cli_new_commands(self):
        dp = str(self.root / "datapack.json")
        self.assertEqual(cli_main(["--datapack", dp, "eval"]), 0)
        self.assertEqual(cli_main(["--datapack", dp, "gaps",
                                   "secrets hardcoded"]), 0)
        self.assertEqual(cli_main(["--datapack", dp, "advise",
                                   "security secrets",
                                   "--current-budget", "200"]), 0)
        self.assertEqual(cli_main(["--datapack", dp, "capture", "lesson",
                                   "Captured lesson", "--text", "broke x",
                                   "--agent", "Codex"]), 0)
        self.assertEqual(cli_main(["--datapack", dp, "sync",
                                   "--root", str(self.root / "repo")]), 0)
        self.assertEqual(cli_main(["verify-local"]), 0)
        bundle = str(self.root / "b.json")
        self.assertEqual(cli_main(["--datapack", dp, "export-bundle",
                                   bundle]), 0)
        self.assertEqual(cli_main(["--datapack", str(self.root / "imp.json"),
                                   "import-bundle", bundle]), 0)


if __name__ == "__main__":
    unittest.main()
