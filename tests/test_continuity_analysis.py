"""The analysis of the comparison, with made-up sessions whose truth is known. No agent and no sandbox."""
import math
import random
import runpy
import sys
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

HERE = Path(__file__).resolve().parents[1] / "benchmarks/continuity"
sys.path.insert(0, str(HERE))
import bench_analysis  # noqa: E402
import bench_compare  # noqa: E402

JOBS = bench_compare.plan()
BLOCKS = [(s, a) for s in sorted(bench_compare.SCENARIOS) for a in ("claude", "codex")]


def session(row, right=True, state=True, cost=1.0, **change):
    tokens = {"new_input": 20000 * cost, "cached_input": 90000 * cost, "output": 3000 * cost}
    return {**row, "success": right, "state_right": state, "hidden_checks_pass": right, "own_tests_pass": True, "committed": True, "changed": True, "timeout": False,
            "exit": 0, "form": {"readable": True, "end_right": True}, "truth": {"python3 -m unittest": "passed"}, "second_tasks": 0, "lliki_calls": 1, "asked_version": 0,
            "seconds": 30 * cost, "seconds_to_first_change": 9 * cost, "tokens": tokens, "tokens_before_first_change": tokens, "tool_calls": 9, "bytes_read": 9000, **change}


def made(right=lambda condition, place: True, cost=lambda condition: 1.0, noise=0.1, **change):
    """96 sessions. ``right``: whether the work of this condition is right in the block with this number."""
    rng = random.Random(5)
    return {j["id"]: session(j, right(j["condition"], BLOCKS.index((j["scenario"], j["agent"]))), cost=cost(j["condition"]) * rng.uniform(1 - noise, 1 + noise), **change)
            for j in JOBS}


def results(rows):
    metrics, detail = bench_analysis.results(JOBS, rows, bench_compare.SCENARIOS)
    return {m["id"]: m for m in metrics}, detail


class AnalysisTests(unittest.TestCase):
    def test_no_difference(self):
        metrics, detail = results(made(noise=0.3))
        main, metric = detail["main"], metrics["VER-01"]
        self.assertEqual((main["blocks"], main["left_out"], main["verdict"], metric["class"]), (24, 0, "no difference shown", "neutral"))
        self.assertIn("No difference in effort was shown between 1.5.0 and 1.3.0 (weighted tokens ", metric["sentence"])
        self.assertIn(", 24 blocks); the work was right in 24 of 24 sessions with 1.5.0 and 24 of 24 with 1.3.0.", metric["sentence"])
        self.assertIn("A true saving below about 19 to 22% would most likely be missed.", metric["limits"])
        for metric in metrics.values():
            self.assertNotIn("equal", metric["sentence"])
            for words in (bench_analysis.SEEN, bench_analysis.WRITTEN, bench_analysis.HOOK):
                self.assertIn(words, metric["limits"])

    def test_a_saving(self):
        metrics, detail = results(made(cost=lambda condition: 0.7 if condition == "v150" else 1.0))
        main, metric = detail["main"], metrics["VER-01"]
        self.assertAlmostEqual(main["ratio"], 0.7, delta=0.03)
        self.assertEqual((main["verdict"], main["first is lower"], metric["class"]), ("less effort", 24, "shows a benefit"))
        self.assertRegex(metric["sentence"], r"needed less effort with 1\.5\.0 than with 1\.3\.0 \(weighted tokens -\d+%, 95% interval -\d+% to -\d+%, 24 blocks\); the work was right in 24 of 24")
        for words in (bench_analysis.WEIGHED, bench_analysis.CHANGED):
            self.assertIn(words, metric["limits"])

    def test_an_extra_cost_is_said_in_the_same_way(self):
        metrics, detail = results(made(cost=lambda condition: 1.5 if condition == "v150" else 1.0))
        self.assertEqual((detail["main"]["verdict"], metrics["VER-01"]["class"]), ("more effort", "shows a cost"))
        self.assertRegex(metrics["VER-01"]["sentence"], r"needed more effort with 1\.5\.0 than with 1\.3\.0 \(weighted tokens \+\d+%, 95% interval \+\d+% to \+\d+%, 24 blocks\)")

    def test_less_effort_with_less_right_work_is_no_saving(self):
        metrics, detail = results(made(lambda condition, place: condition != "v150" or place > 0, lambda condition: 0.5 if condition == "v150" else 1.0))
        self.assertEqual((detail["main"]["verdict"], metrics["VER-01"]["class"]), ("less effort", "descriptive only"))
        self.assertIn(", but the work was right less often, in 23 of 24 sessions with 1.5.0 and 24 of 24 with 1.3.0: this is no saving.", metrics["VER-01"]["sentence"])
        self.assertEqual(metrics["VER-02"]["class"], "shows a cost")

    def test_failed_sessions_count_and_are_also_left_out_beside(self):
        """Every failed session gave up early and is cheap. They make 1.5.0 look cheaper, and the number beside shows it."""
        rows = made(noise=0.05)
        for job in [j for j in JOBS if j["condition"] == "v150"][:8]:
            rows[job["id"]] = session(job, right=False, cost=0.2)
        metrics, detail = results(rows)
        self.assertEqual((detail["main"]["blocks"], detail["main_where_both_were_right"]["blocks"]), (24, 16))
        self.assertLess(detail["main"]["ratio"], 0.7)
        self.assertAlmostEqual(detail["main_where_both_were_right"]["ratio"], 1.0, delta=0.05)
        self.assertRegex(metrics["VER-01"]["limits"], r"failed ones too\. Both were right in 16 blocks: there the effort is [+-]\d%\.")
        self.assertIn("this is no saving", metrics["VER-01"]["sentence"])

    def test_a_missing_number_or_session_leaves_its_block_out_and_can_take_the_verdict_away(self):
        rows = made(cost=lambda condition: 0.8 if condition == "v150" else 1.0, noise=0.15)
        names = [j["id"] for j in JOBS if j["condition"] == "v150"]
        self.assertEqual(results(rows)[1]["main"]["verdict"], "less effort")
        unknown = {"new_input": 5, "cached_input": None, "output": 5}
        for count, verdict in ((1, "less effort"), (12, "no difference shown")):
            for gone in (lambda row: None, lambda row: {**row, "tokens": unknown}, lambda row: {**row, "tokens": None}):
                metrics, detail = results({**rows, **{i: gone(rows[i]) for i in names[:count]}})
                self.assertEqual((detail["main"]["blocks"], detail["main"]["left_out"], detail["main"]["verdict"]), (24 - count, count, verdict))
                metric, turned = metrics["VER-01"], "the interval covers only these complete blocks, and the result does not hold when the 12 blocks left out count against it"
                session_gone = gone(rows[names[0]]) is None
                right = "%d of %d" % ((24 - count,) * 2 if session_gone else (24, 24))
                self.assertIn(", %d of 24 blocks with both token counts known" % (24 - count), metric["sentence"])
                self.assertEqual(turned in metric["sentence"], count == 12)
                self.assertIn("the work was right in %s sessions with 1.5.0 and %s with 1.3.0." % (right, right), metric["sentence"])
                self.assertEqual(metric["sample"], "24 blocks, %d with both token counts known" % (24 - count))
                left = "1 block" if count == 1 else "12 blocks"
                self.assertIn("Effort: %s without both token counts left out; the sessions of the other blocks are in it, failed ones too." % left, metric["limits"])
                self.assertEqual("Right work: %s without both sessions left out." % left in metric["limits"], session_gone)
                self.assertIn("Both were right in %d blocks: there" % (24 - count) if session_gone else
                              "Both were right in 24 blocks, in %d of them with both token counts known: there" % (24 - count), metric["limits"])
                for other in metrics.values():
                    self.assertNotRegex(other["sentence"] + other["sample"] + other["limits"], r"(?<!\d)1 blocks|every session is in it")
                self.assertEqual(metrics["VER-02"]["sample"], "%d blocks" % (24 - count if session_gone else 24))
        self.assertEqual(results({i: None for i in rows})[0], {})

    def test_the_weights_are_fixed_and_others_are_shown(self):
        tokens = {"new_input": 1000, "cached_input": 20000, "output": 300}
        self.assertEqual(bench_analysis.weighted(tokens), 1000 + 1000 + 1500)
        for gone in tokens:
            self.assertIsNone(bench_analysis.weighted({**tokens, gone: None}))  # unknown is never 0
        self.assertIsNone(bench_analysis.weighted(None))
        detail = results(made())[1]
        self.assertEqual(set(detail["main_with_other_weights"]), set(bench_analysis.OTHER_WEIGHTS))

    def test_the_agents_are_never_added(self):
        """Ten times the tokens for one agent change nothing: only ratios inside a block count."""
        rows = made(cost=lambda condition: 0.7 if condition == "v150" else 1.0)
        more = {i: {**r, "tokens": {k: v * (10 if r["agent"] == "codex" else 1) for k, v in r["tokens"].items()}} for i, r in rows.items()}
        self.assertEqual(results(rows)[1]["main"], results(more)[1]["main"])

    def test_one_scenario_that_carries_the_result_is_named(self):
        rows = made(noise=0.02, cost=lambda condition: 0.99 if condition == "v150" else 1.0)
        for job in JOBS:
            if job["condition"] == "v150" and job["scenario"] != 1:
                rows[job["id"]] = session(job, cost=1.0 + 0.02 * (job["scenario"] % 3 - 1))
            elif job["condition"] == "v130":
                rows[job["id"]] = session(job, cost=1.5 if job["scenario"] == 1 else 1.02)
        metrics, detail = results(rows)
        gaps = {s: row["ratio"] for s, row in detail["without_one_scenario_in_turn"].items()}
        self.assertEqual(max(gaps, key=gaps.get), "1")
        self.assertIn("Without each scenario in turn, the change is ", metrics["VER-01"]["limits"])

    def test_only_one_comparison_has_a_verdict(self):
        metrics, detail = results(made())
        self.assertEqual(bench_analysis.COMPARISONS, 33)
        self.assertEqual(sum(len(found) for found in detail["described"].values()) + 2 * len(detail["right"]), 33)
        text = str({k: v for k, v in detail.items() if k not in ("main", "without_one_scenario_in_turn")})
        for word in ("verdict", "interval", "less effort", "more effort"):
            self.assertNotIn(word, text)
        for name, metric in metrics.items():
            self.assertEqual("the other 32 comparisons are described" in metric["limits"], name != "VER-01")
            self.assertEqual(metric["interval"] is None, name != "VER-01")
        self.assertEqual({m["use_case"] for m in metrics.values()}, {"UV", "U2", "U8"})

    def test_tasks_that_are_too_easy_or_too_hard_are_named(self):
        for wrong, words in ((lambda place: False, "too easy"), (lambda place: place < 2, "too easy"), (lambda place: place < 3, None), (lambda place: place >= 3, None),
                             (lambda place: place >= 2, "too hard"), (lambda place: True, "too hard")):
            metrics = results(made(lambda condition, place, wrong=wrong: not wrong(place)))[0]
            for name in ("too easy", "too hard"):
                for metric in ("VER-02", "VER-04", "VER-06"):
                    self.assertEqual(name in metrics[metric]["limits"], name == words)

    def test_every_scenario_is_described_without_a_verdict(self):
        detail = results(made(second_tasks=1))[1]
        self.assertEqual(len(detail["by_scenario"]), 12)
        for row in detail["by_scenario"].values():
            self.assertEqual(row["v150"], {"sessions": 2, "work": 2, "state": 2})
        self.assertEqual(detail["by_condition"]["v140"]["sessions with a second task for the same work"], 24)

    def test_a_true_null_is_seldom_called_a_difference_and_the_smallest_change_is_found(self):
        rng, count, spread = random.Random(7), 2000, 0.35
        less = bench_analysis.smallest(spread)[0]

        def share(change):
            return sum(bench_analysis.effort([(math.exp(rng.gauss(math.log(change), spread)), 1.0) for _ in range(24)])["verdict"] == (
                "less effort" if change < 1 else "no difference shown") for _ in range(count)) / count
        self.assertAlmostEqual(share(1), 0.95, delta=0.02)
        self.assertAlmostEqual(share(1 - less / 100), 0.80, delta=0.03)
        self.assertEqual([round(v) for s in bench_analysis.SPREAD for v in bench_analysis.smallest(s)], [19, 23, 22, 28])


if __name__ == "__main__":
    unittest.main()
