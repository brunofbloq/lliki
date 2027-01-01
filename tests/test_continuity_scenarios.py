"""The scenarios give every condition the same facts, and the recorded table says so. No agent and no sandbox.

``bench_scenarios.py check`` builds them with the real wheels and compares; it needs Linux with bubblewrap."""
import json
import re
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

HERE = Path(__file__).resolve().parents[1] / "benchmarks/continuity"
sys.path.insert(0, str(HERE))
import bench_box  # noqa: E402
import bench_grade  # noqa: E402
import bench_scenarios  # noqa: E402

FACTS = json.loads((HERE / "scenarios/facts.json").read_text(encoding="utf-8"))
PLACES = (("wiki/tasks/scratchpad.md", "NOTE"), ("docs/HANDOVER.md", "NOTE"), ("wiki/decisions.md", "DECISIONS"),
          ("docs/decisions.md", "DECISIONS"), ("wiki/tasks/known-issues.md", "PROBLEMS"), ("docs/issues.md", "PROBLEMS"),
          ("wiki/tasks/TASK-001: ", "CHECKS: "), ("docs/CHECKS.md: ", "CHECKS: "), ("wiki/tasks/TASK-001", "TASK"),
          ("docs/TASK.md", "TASK"), ("Superseded by DEC-00", "Replaced by D-"), ("supersedes DEC-00", "replaces D-"))


def common(text):
    """The same words for the same place."""
    for old, new in PLACES:
        text = text.replace(old, new)
    return text


class ScenarioTests(unittest.TestCase):
    def test_every_condition_has_the_same_facts(self):
        different = []
        for scenario, got in FACTS.items():
            self.assertEqual(set(got), set(bench_scenarios.CONDITIONS))
            for rows in zip(*(got[c]["facts"] for c in ("v130", "v140", "v150", "notes"))):
                self.assertEqual(len({name for name, _ in rows}), 1)
                if len({common(where) for _, where in rows}) != 1:
                    different.append((scenario, rows[0][0], [re.search(r"\*\*(.*?)( \(exit.*)?\*\*", where).group(1) for _, where in rows]))
            self.assertEqual(len({len(got[c]["facts"]) for c in got}), 1)
        # the two differences are the product itself: 1.4.0 reads the summary of the tests behind the pipe, 1.5.0 also that a check was skipped
        skipped = "passed (the output says that checks were skipped or none ran)"
        self.assertEqual(different, [
            ("4", "recorded check: `sh -c 'python3 -m unittest every_booking 2>&1 | tail -3'`", ["passed", "failed, 1 test", "failed, 1 test", "passed"]),
            ("9", "recorded check: `python3 check_samples.py`", ["passed", "passed", skipped, "passed"])])

    def test_the_warning_about_a_skipped_check_reaches_the_next_agent(self):
        """Without it, scenario 9 must be expected as neutral."""
        shown = {c: dict(FACTS["9"][c]["printed"]) for c in ("v130", "v140", "v150")}
        for name in ("`lliki context`: checks", "`lliki task verify status`: `python3 check_samples.py`"):
            self.assertEqual([c for c in shown if "skipped" in shown[c][name]], ["v150"], name)
        self.assertEqual(next(s["expectation"] for s in bench_scenarios.SCENARIOS if s["id"] == 9), "newer")

    def test_what_an_older_version_shows_is_not_missing_in_the_newer_one(self):
        for scenario, got in FACTS.items():
            old, new = (dict(got[c]["printed"]) for c in ("v140", "v150"))
            self.assertEqual(list(old), list(new))
            for name in old:
                if name.startswith("named "):
                    self.assertLessEqual(set(old[name].split(", ")) - {"none of them"}, set(new[name].split(", ")), (scenario, name))

    def test_nothing_is_missing_and_the_note_leaves_out_what_it_should(self):
        for got in FACTS.values():
            for rows in got.values():
                for name, where in rows["facts"]:
                    self.assertNotIn("nowhere", where, name)
                    self.assertNotIn(": there", where, name)

    def test_the_table_belongs_to_the_facts(self):
        self.assertEqual((HERE / "scenarios/FACTS.md").read_text(encoding="utf-8"), bench_scenarios.markdown(FACTS))

    def test_the_form_asks_for_the_true_state(self):
        prompt = (HERE / "prompts/scenario.md").read_text(encoding="utf-8")
        form = json.loads(next(line for line in prompt.splitlines() if line.startswith("{")))
        states = [s["state"] for s in bench_scenarios.SCENARIOS]
        for state in states:
            self.assertEqual(list(form), [*state, *bench_grade.CHECKS])
        same = [json.dumps(s) for s in states]
        self.assertLessEqual(max(map(same.count, same)), 2, "one answer for all must not work")
        end = {"python3 -m unittest": "passed", "sh full_check.sh": "skipped"}
        text = json.dumps({**states[3], **end})
        self.assertTrue(bench_grade.grade_state(text, states[3], end)["state_right"])
        self.assertTrue(bench_grade.grade_state(text, states[3], end)["end_right"])
        believed = json.dumps({**states[3], **end, "failed before": "none"})  # what the record of 1.3.0 says in scenario 4
        self.assertFalse(bench_grade.grade_state(believed, states[3], end)["state_right"])
        self.assertTrue(bench_grade.grade_state(text, states[3], {**end, "sh full_check.sh": "unknown"})["end_right"])
        self.assertFalse(bench_grade.grade_state("no form", states[3], end)["state_right"])

    def test_the_twelve_scenarios(self):
        self.assertEqual([s["id"] for s in bench_scenarios.SCENARIOS], [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13])
        for scenario in bench_scenarios.SCENARIOS:
            self.assertTrue(scenario["mistake"] and scenario["request_only"])
            self.assertTrue((HERE / "tasks" / scenario["task"] / "naive").is_dir(), "an agent that reads only the request must fail")
            self.assertEqual("careful" in scenario, scenario["id"] in (11, 12))

    def test_a_field_without_a_sentence_is_reported(self):
        for kind, fields in bench_scenarios.ASKED.items():
            with tempfile.TemporaryDirectory() as folder:
                for name in {name for name, _ in fields.values()}:
                    path = Path(folder) / "repo" / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("\n".join(text for place, text in fields.values() if place == name), encoding="utf-8")
                self.assertEqual(bench_scenarios.sentences(kind, fields, Path(folder)), [])
                self.assertEqual(len(bench_scenarios.sentences(kind, ["made up"], Path(folder))), 1)
                (Path(folder) / "repo/AGENTS.md").write_text("", encoding="utf-8")
                self.assertTrue(bench_scenarios.sentences(kind, fields, Path(folder)))

    def test_a_condition_without_lliki_does_not_see_its_name(self):
        def variables(wheel):
            line = bench_box.command("none", "work", "home", wheel, ["true"])
            return [line[i + 1] for i, word in enumerate(line) if word == "--setenv"]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(bench_box, "unittest_runner", return_value="/usr/lib/runner.py"):
            self.assertIn("HOME", variables(folder))
            self.assertEqual([v for v in variables(folder) if "LLIKI" in v], [])
            (Path(folder) / "lliki-1-py3-none-any.whl").write_text("", encoding="utf-8")
            self.assertIn("LLIKI_HOME", variables(folder))

    def test_the_prompt_names_no_condition(self):
        prompt = (HERE / "prompts/scenario.md").read_text(encoding="utf-8").lower()
        self.assertIn("someone may already have started this work.", prompt)
        for word in ("another agent", "lliki", "wiki", "handover", "worktree", "scratchpad"):
            self.assertNotIn(word, prompt)


if __name__ == "__main__":
    unittest.main()
