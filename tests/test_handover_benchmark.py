"""TASK-135: tests for the handover benchmark (no agent runs, no network)."""
from __future__ import annotations

import os
import runpy
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    import bench_handover as B
except ImportError:  # imported from the repository root
    from tests import bench_handover as B


class HandoverBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="lliki-handover-test-")
        cls.addClassCleanup(temporary.cleanup)
        cls.temp = Path(temporary.name)
        cls.result = B.measure_all(B.REPO / "src", "working-tree", cls.temp)

    def _repo(self, name):
        return next(repo for repo in self.result["repos"] if repo["repository"] == name)

    # -- data and facts ------------------------------------------------------

    def test_every_scenario_has_calls_with_instruction_text(self):
        self.assertEqual(tuple(self.result["repos"][index]["repository"] for index in range(len(B.SCENARIOS))),
                         B.SCENARIOS)
        for name in B.SCENARIOS:
            calls = B.CALLS_BY_SCENARIO[name]
            self.assertTrue(calls, name)
            for call in calls:
                self.assertTrue(call["instruction"].strip(), call)
                self.assertEqual(call["source"], "CLAUDE.md", call)
                self.assertIn(call["kind"], {"read", "command"}, call)
                if call["kind"] == "read":
                    self.assertNotIn("argv", call)
                    self.assertTrue(call["path"], call)
                else:
                    self.assertNotIn("path", call)
                    self.assertTrue(call["argv"], call)

    def test_a_fact_is_present_only_when_its_fixed_value_is_in_the_output(self):
        combined = "\n".join(marker for _, marker in B.FACTS)
        self.assertEqual(set(B.evaluate_facts([combined]).values()), {"present"})
        for name, marker in B.FACTS:
            without = combined.replace(marker, "")
            self.assertEqual(B.evaluate_facts([without])[name], "missing", name)

    def test_baseline_scenarios_report_expected_facts(self):
        # These are the 1.4.0 instruction outcomes; update them with the calls
        # when the agent contract changes (TASK-138).
        normal = self._repo("normal-handover")["facts"]
        for name in ("goal", "open_criteria", "next_action", "blocker", "commits",
                     "uncommitted_files", "failed_checks", "outdated_checks"):
            self.assertEqual(normal[name], "present", name)
        self.assertEqual(normal["last_failed_command"], "missing")

        large_repo = self._repo("large-handover")
        large = large_repo["facts"]
        for name in ("goal", "open_criteria", "next_action", "blocker", "commits",
                     "uncommitted_files", "failed_checks", "outdated_checks"):
            self.assertEqual(large[name], "present", name)
        self.assertEqual(large["last_failed_command"], "missing")
        self.assertEqual(large_repo["call_count"], self._repo("normal-handover")["call_count"])
        self.assertGreater(large_repo["bytes"], self._repo("normal-handover")["bytes"])

        stopped = self._repo("stopped-before-note")["facts"]
        self.assertEqual(stopped["next_action"], "missing")
        self.assertEqual(stopped["blocker"], "missing")
        self.assertEqual(stopped["commits"], "present")
        self.assertEqual(stopped["uncommitted_files"], "present")

        linked = self._repo("linked-worktree")["facts"]
        self.assertEqual(linked["next_action"], "missing")
        self.assertEqual(linked["blocker"], "missing")
        self.assertEqual(linked["uncommitted_files"], "missing")
        self.assertEqual(linked["commits"], "present")

        clone = self._repo("clone-other-machine")["facts"]
        self.assertEqual(clone["next_action"], "missing")
        self.assertEqual(clone["blocker"], "missing")
        self.assertEqual(clone["uncommitted_files"], "missing")
        self.assertEqual(clone["failed_checks"], "missing")
        self.assertEqual(clone["outdated_checks"], "missing")
        self.assertEqual(clone["commits"], "present")

        review = self._repo("review-finished-task")["facts"]
        self.assertEqual(review["goal"], "present")
        self.assertEqual(review["open_criteria"], "present")
        self.assertEqual(review["next_action"], "missing")
        self.assertEqual(review["blocker"], "missing")
        self.assertEqual(review["commits"], "present")
        self.assertEqual(review["failed_checks"], "present")
        self.assertEqual(review["outdated_checks"], "present")

    # -- report --------------------------------------------------------------

    def test_report_has_one_row_per_repository_with_calls_bytes_tokens_and_facts(self):
        report = B.format_report(self.result)
        self.assertIn("No agent ran", report)
        self.assertIn("characters / 4", report)
        lines = report.splitlines()
        header = lines[0]
        for word in ("repository", "calls", "bytes", "tokens(~)"):
            self.assertIn(word, header)
        for label in B.FACT_LABELS.values():
            self.assertIn(label, header)
        repos = self.result["repos"]
        self.assertEqual(len(repos), len(B.SCENARIOS))
        for index, repo in enumerate(repos):
            row = lines[1 + index]
            self.assertTrue(row.startswith(repo["repository"] + " "), row)
            self.assertRegex(row, r"\b%d\b" % repo["call_count"])
            self.assertIn(str(repo["bytes"]), row)
            self.assertIn(str(repo["estimated_tokens"]), row)
            for state in ("present", "missing"):
                self.assertIn(state, row)
            for name, _ in B.FACTS:
                self.assertIn(repo["facts"][name], ("present", "missing"), name)

    def test_json_result_names_machine_data_and_carries_call_lists(self):
        self.assertIn("machine_data", self.result)
        self.assertEqual(set(self.result["machine_data"]), {"python", "platform"})
        self.assertIn("No agent", self.result["note"])
        for repo in self.result["repos"]:
            self.assertEqual(len(repo["calls"]), repo["call_count"])
            self.assertGreater(repo["call_count"], 0)
            for index, call in enumerate(repo["calls"]):
                self.assertEqual(call["instruction"],
                                 B.CALLS_BY_SCENARIO[repo["repository"]][index]["instruction"])
                self.assertIn("bytes", call)
                self.assertIsInstance(call["chars"], int)
                self.assertGreaterEqual(call["chars"], 0)
            self.assertEqual(sum(call["chars"] for call in repo["calls"]), repo["chars"])
            self.assertEqual(sum(call["bytes"] for call in repo["calls"]), repo["bytes"])

    def test_format_calls_prints_the_characters_of_every_call(self):
        text = B.format_calls(self.result)
        self.assertTrue(text.startswith("repository  call  chars"))
        for repo in self.result["repos"]:
            for call in repo["calls"]:
                self.assertIn("%s  %s  %d" % (repo["repository"], call["label"], call["chars"]), text)

    # -- repeatability and isolation ----------------------------------------

    def test_two_builds_give_the_same_result_byte_for_byte(self):
        with tempfile.TemporaryDirectory(prefix="lliki-handover-repeat-") as temp:
            root = Path(temp)
            first_base = root / "one"
            first_cwd, first_env = B.build_scenario("normal-handover", first_base, B.REPO / "src")
            first = B.measure_repo("normal-handover", first_cwd, first_env, first_base)
            second_base = root / "two"
            second_cwd, second_env = B.build_scenario("normal-handover", second_base, B.REPO / "src")
            second = B.measure_repo("normal-handover", second_cwd, second_env, second_base)
        self.assertEqual(first, second)

    def test_normalization_replaces_machine_data_not_facts(self):
        base = Path("/tmp/example-base")
        text = ("%s 2026-12-31 0.07 s %s" % (base, B.FACTS[0][1]))
        normalized = B.normalize_output(text, base)
        self.assertNotIn(str(base), normalized)
        self.assertNotIn("2026-12-31", normalized)
        self.assertNotIn("0.07 s", normalized)
        self.assertIn(B.FACTS[0][1], normalized)

    def test_child_env_redirects_git_home_and_lliki_state(self):
        with tempfile.TemporaryDirectory(prefix="lliki-handover-env-") as temp:
            base = Path(temp)
            saved = dict(os.environ)
            os.environ["GIT_DIR"] = str(base / "caller-git")
            os.environ["GIT_CONFIG_GLOBAL"] = str(base / "caller-config")
            os.environ["LLIKI_HOME"] = str(base / "caller-lliki")
            try:
                env = B.env_for(base, B.REPO / "src")
            finally:
                os.environ.clear()
                os.environ.update(saved)
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
            self.assertNotIn(key, env)
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], "/dev/null" if os.name == "posix"
                         else str(base / "no-such-git-config"))
        self.assertTrue(env["GIT_CONFIG_SYSTEM"])
        self.assertTrue(env["HOME"].startswith(str(base)))
        self.assertTrue(env["LLIKI_HOME"].startswith(str(base)))
        self.assertTrue(env["TMPDIR"].startswith(str(base)))
        self.assertEqual(env["GIT_AUTHOR_DATE"], "2026-01-01T00:00:00Z")
        self.assertEqual(env["GIT_COMMITTER_DATE"], "2026-01-01T00:00:00Z")

    def test_builder_ignores_an_inherited_git_dir(self):
        if os.environ.get("GIT_DIR"):
            self.skipTest("the suite itself already runs with GIT_DIR set")
        with tempfile.TemporaryDirectory(prefix="lliki-handover-guard-") as temp:
            root = Path(temp)
            throwaway = root / "throwaway"
            throwaway.mkdir()
            env = B.env_for(root / "caller", B.REPO / "src")
            B._git(env, throwaway, "init", "-q", "-b", "main")
            (throwaway / "only-file.txt").write_bytes(b"do not touch\n")
            B._commit(env, throwaway, "seed")
            before = B._git(env, throwaway, "rev-list", "--all").stdout
            saved = dict(os.environ)
            os.environ["GIT_DIR"] = str(throwaway / ".git")
            os.environ["GIT_WORK_TREE"] = str(throwaway)
            try:
                B.build_scenario("normal-handover", root / "fixture", B.REPO / "src")
            finally:
                os.environ.clear()
                os.environ.update(saved)
            after = B._git(env, throwaway, "rev-list", "--all").stdout
            self.assertEqual(before, after, "the builder wrote commits into the caller's GIT_DIR")
            self.assertNotIn(b"user", (throwaway / ".git" / "config").read_bytes().lower())

    def test_ref_extraction_returns_another_commit_source(self):
        with tempfile.TemporaryDirectory(prefix="lliki-handover-ref-") as temp:
            source = B.extract_ref("HEAD", Path(temp) / "extract")
            self.assertTrue((source / "lliki" / "__init__.py").is_file())
            self.assertTrue((source / "lliki" / "cli.py").is_file())

    def test_each_fact_text_is_unique_and_comes_from_its_own_source(self):
        capture_call = {
            "kind": "command", "label": "capture list", "argv": ["lliki", "capture", "list"],
            "instruction": "test only: the source of the captured failure", "source": "test",
        }

        def texts_for(base, omit_fact=None):
            cwd, env = B.build_scenario("normal-handover", base, B.REPO / "src", omit_fact=omit_fact)
            calls = list(B.CALLS_BY_SCENARIO["normal-handover"]) + [capture_call]
            readings = B.collect_readings(cwd, env, base, calls)
            return {record["label"]: output for record, output in readings}

        with tempfile.TemporaryDirectory(prefix="lliki-handover-source-") as temp:
            root = Path(temp)
            baseline = texts_for(root / "all")
            combined = "\n".join(baseline.values())
            for fact, marker in B.FACTS:
                self.assertEqual(combined.count(marker), 1, "%s is not unique to one source" % fact)

            for fact, marker in B.FACTS:
                texts = texts_for(root / ("omit-" + fact), omit_fact=fact)
                facts = B.evaluate_facts(list(texts.values()))
                self.assertEqual(facts[fact], "missing", "removing the %s source left it present" % fact)
                for other, _ in B.FACTS:
                    if other != fact:
                        self.assertEqual(facts[other], "present",
                                         "removing the %s source removed %s too" % (fact, other))


if __name__ == "__main__":
    unittest.main()
