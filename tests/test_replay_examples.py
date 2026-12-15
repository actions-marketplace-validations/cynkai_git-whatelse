"""Check the public benchmark snapshot without external clones or network access."""

import hashlib
import json
import unittest

from scripts.replay_examples import PROJECTS, ROOT, SNAPSHOT, TRIALS, encode, trial
from whatelse.analysis import REPLAY_STATUSES


class ReplayExamplesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.projects = json.loads(SNAPSHOT.read_bytes())

    def test_snapshot_matches_the_published_sample_and_ranking_budgets(self) -> None:
        self.assertEqual(
            [(p["repo"], p["revision"]) for p in self.projects], list(PROJECTS.items())
        )
        self.assertEqual(
            encode(self.projects).decode(), SNAPSHOT.read_text(encoding="utf-8")
        )
        benchmark = (ROOT / "docs" / "benchmark.md").read_text(encoding="utf-8")
        for project in self.projects:
            self.assertIn(
                f"https://github.com/{project['repo']}/commit/{project['revision']}",
                benchmark,
            )
            self.assertEqual(len(project["trials"]), TRIALS)
        rows = [row for project in self.projects for row in project["trials"]]
        self.assertEqual(len(rows), 420)
        for method, hits, suggestions in (
            ("standard", 119, 274),
            ("broader", 204, 758),
            ("frequency", 105, 1260),
        ):
            self.assertEqual(sum(row["hidden"] in row[method] for row in rows), hits)
            self.assertEqual(sum(len(row[method]) for row in rows), suggestions)

    def test_every_trial_retains_the_hidden_file_and_paired_results(self) -> None:
        for project in self.projects:
            newer = set()
            for row in project["trials"]:
                oid, hidden, visible = row["oid"], row["hidden"], row["visible"]
                with self.subTest(repo=project["repo"], commit=oid):
                    self.assertRegex(oid, r"^[0-9a-f]{40}$")
                    self.assertNotIn(oid, newer)
                    newer.add(oid)
                    paths = sorted([hidden, *visible])
                    self.assertEqual(len(set(paths)), len(paths))
                    self.assertTrue(2 <= len(paths) <= 25)
                    digest = hashlib.sha256(oid.encode("ascii")).hexdigest()
                    self.assertEqual(paths[int(digest, 16) % len(paths)], hidden)
                    for method in ("standard", "broader", "frequency"):
                        ranked = row[method]
                        self.assertLessEqual(len(ranked), 3)
                        self.assertEqual(len(set(ranked)), len(ranked))
                        self.assertTrue(set(visible).isdisjoint(ranked))
                    self.assertEqual(
                        row["broader"][: len(row["standard"])], row["standard"]
                    )
                    for method, key in (
                        ("standard", "status"),
                        ("broader", "broader_status"),
                    ):
                        self.assertIn(row[key], REPLAY_STATUSES)
                        self.assertEqual(
                            hidden in row[method], row[key] == "recommended"
                        )
                    if "broader_pair" in row:
                        self.assertNotEqual(row["broader_pair"], row["pair"])
                    for key, pair in (
                        ("status", row["pair"]),
                        ("broader_status", row.get("broader_pair", row["pair"])),
                    ):
                        if pair is None:
                            self.assertIn(
                                row[key], ("unseen_in_history", "no_cochanges")
                            )
                            continue
                        self.assertIn(pair["trigger"], visible)
                        self.assertTrue(
                            0 < pair["together"] <= pair["trigger_commits"] <= 150
                        )
                        self.assertEqual(
                            len(set(pair["evidence"])), min(3, pair["together"])
                        )
                        for commit in pair["evidence"]:
                            self.assertRegex(commit, r"^[0-9a-f]{40}$")
                            self.assertNotIn(commit, newer)

    def test_only_differing_pair_evidence_needs_a_broader_override(self) -> None:
        standard = {
            "trigger": "a",
            "together": 1,
            "trigger_commits": 2,
            "evidence": ["abcdef"],
        }
        row = {
            "oid": "123456",
            "hidden": "test",
            "visible": ["a", "b"],
            "training_commits": 150,
            "baseline_frequency": ["a.py"],
            "variant_frequency": ["a.py"],
            "baseline_suggestions": [],
            "variant_suggestions": [],
            "baseline_hidden_status": "below_threshold",
            "variant_hidden_status": "below_threshold",
            "baseline_hidden_evidence": {"suggestion": standard},
        }
        self.assertIsNone(trial(row)["broader_pair"])
        row["variant_hidden_evidence"] = {"suggestion": standard}
        self.assertNotIn("broader_pair", trial(row))
        alternate = dict(standard, trigger="b")
        row["variant_hidden_evidence"] = {"suggestion": alternate}
        self.assertEqual(trial(row)["pair"], standard)
        self.assertEqual(trial(row)["broader_pair"], alternate)
