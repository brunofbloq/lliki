"""TASK-135: tests for the handover benchmark (no agent runs, no network)."""
from __future__ import annotations

import contextlib
import io
import os
import runpy
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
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
        cls.commit = B.resolve_ref("HEAD")
        cls.result = B.measure_all(B.REPO / "src", cls.commit, "working-tree", cls.temp, workers=4)

    def _repo(self, name):
        return next(repo for repo in self.result["repos"] if repo["repository"] == name)

    def _needs(self, ref):
        """Skip where the history is cut off, as in the checkout of the hosted tests."""
        try:
            B.resolve_ref(ref)
        except B.BenchError:
            self.skipTest("commit %s is not in this clone" % ref)

    # -- data and facts ------------------------------------------------------

    def test_every_scenario_has_calls_with_instruction_text(self):
        self.assertEqual(tuple(self.result["repos"][index]["repository"] for index in range(len(B.SCENARIOS))),
                         B.SCENARIOS)
        for name in B.SCENARIOS:
            calls = B.CALLS_BY_SCENARIO[name]
            self.assertTrue(calls, name)
            for call in calls:
                self.assertEqual(call["source"], "CLAUDE.md", call)
                self.assertIn(call["kind"], {"read", "command"}, call)
                if call.get("assumed"):
                    self.assertEqual(call["instruction"], "", call)
                    self.assertTrue(call["assumed_reason"].strip(), call)
                else:
                    self.assertTrue(call["instruction"].strip(), call)
                if call["kind"] == "read":
                    self.assertNotIn("argv", call)
                    self.assertTrue(call["path"], call)
                else:
                    self.assertNotIn("path", call)
                    self.assertTrue(call["argv"], call)

    def test_new_work_and_review_use_new_work_sentences_and_mark_assumed_calls(self):
        for name in ("linked-worktree", "clone-other-machine", "review-finished-task"):
            calls = B.CALLS_BY_SCENARIO[name]
            self.assertTrue(calls[0]["instruction"].startswith("For new work,"), name)
            assumed = [call for call in calls if call.get("assumed")]
            self.assertEqual([call["label"] for call in assumed], ["git log", "git status"], name)
        self.assertEqual([call["label"] for call in B.CALLS_BY_SCENARIO["linked-worktree"]],
                         ["read the contract", "read the wiki index", "read the tasks index", "read the task",
                          "read the focus doc", "git log", "git status", "check status"])
        self.assertNotIn("read the scratchpad", [call["label"] for call in B.CALLS_BY_SCENARIO["review-finished-task"]])
        self.assertIn("review-finished-task", B.SCENARIO_NOTES)
        self.assertIn("scratchpad", B.SCENARIO_NOTES["review-finished-task"].lower())
        self.assertIn("indexes", B.SCENARIO_NOTES["review-finished-task"].lower())

    def test_a_fact_is_present_only_when_its_fixed_value_is_in_the_output(self):
        lines = []
        for name, marker in B.FACTS:
            if name in B.CHECK_STATES:
                lines.append("%s %s" % (B.CHECK_STATES[name], marker))
            else:
                lines.append(marker)
        combined = "\n".join(lines)
        self.assertEqual(set(B.evaluate_facts([combined]).values()), {"present"})
        for name, marker in B.FACTS:
            without = combined.replace(marker, "")
            self.assertEqual(B.evaluate_facts([without])[name], "missing", name)

    def test_check_facts_need_marker_and_state_on_the_same_line(self):
        not_a_check = ("- Files changed: `src/OUTDATED-135-KILO.py` @ abc\n"
                       "abc123 src/OUTDATED-135-KILO.py\n"
                       "- path FAILED-CHECK-135-GOLF with no state\n")
        facts = B.evaluate_facts([not_a_check])
        self.assertEqual(facts["outdated_checks"], "missing")
        self.assertEqual(facts["failed_checks"], "missing")
        verdict = ("1  outdated  python -c \"print('check passed')\"  [passed; changed since: "
                   "src/OUTDATED-135-KILO.py]\n"
                   "2  failed    python -c \"print('FAILED-CHECK-135-GOLF')\"  [failed]\n")
        facts = B.evaluate_facts([verdict])
        self.assertEqual(facts["outdated_checks"], "present")
        self.assertEqual(facts["failed_checks"], "present")

    def test_the_1_4_0_contract_take_over_calls_and_facts(self):
        # The contract of 1.4.0: one `lliki context --no-json` view, then the task file and the
        # focus page it names. The review of a finished task reads the task and the summary.
        for name in B.SCENARIOS:
            repo = self._repo(name)
            expected = (3, 2, 5) if name == "review-finished-task" else (4, 0, 4)
            self.assertEqual((repo["asked_calls"], repo["assumed_calls"], repo["call_count"]), expected, name)
            reads = [call for call in repo["calls"] if call["kind"] == "read"]
            self.assertEqual(len(reads), 2 if name == "review-finished-task" else 3, name)
        for name in ("normal-handover", "large-handover", "linked-worktree"):
            self.assertEqual(set(self._repo(name)["facts"].values()), {"present"}, name)
        self.assertGreater(self._repo("large-handover")["bytes"], self._repo("normal-handover")["bytes"])
        normal = self._repo("normal-handover")
        self.assertLess(normal["estimated_tokens"], 8000)

        stopped = self._repo("stopped-before-note")["facts"]
        self.assertEqual(stopped["next_action"], "missing")
        self.assertEqual(stopped["blocker"], "missing")
        for fact in ("goal", "open_criteria", "commits", "uncommitted_files", "failed_checks",
                     "outdated_checks", "last_failed_command"):
            self.assertEqual(stopped[fact], "present", fact)

        clone = self._repo("clone-other-machine")
        for fact in ("goal", "open_criteria", "commits", "failed_checks"):
            self.assertEqual(clone["facts"][fact], "present", fact)
        for fact in ("next_action", "blocker", "uncommitted_files", "outdated_checks", "last_failed_command"):
            self.assertEqual(clone["facts"][fact], "missing", fact)

        review = self._repo("review-finished-task")
        for fact in ("goal", "open_criteria", "commits", "failed_checks", "outdated_checks"):
            self.assertEqual(review["facts"][fact], "present", fact)
        for fact in ("next_action", "blocker", "uncommitted_files"):
            self.assertEqual(review["facts"][fact], "not applicable", fact)
        self.assertEqual(review["facts"]["last_failed_command"], "present")  # the summary lists it (TASK-139)
        self.assertIn("note", review)

    # -- report --------------------------------------------------------------

    def test_report_has_one_row_per_repository_with_calls_bytes_tokens_and_facts(self):
        report = B.format_report(self.result)
        self.assertIn("No agent ran", report)
        self.assertIn("characters / 4", report)
        self.assertIn("asked + assumed", report)
        lines = report.splitlines()
        header = lines[0]
        for word in ("repository", "calls (asked+assumed)", "bytes", "tokens(~)"):
            self.assertIn(word, header)
        for label in B.FACT_LABELS.values():
            self.assertIn(label, header)
        repos = self.result["repos"]
        self.assertEqual(len(repos), len(B.SCENARIOS))
        for index, repo in enumerate(repos):
            row = lines[1 + index]
            self.assertTrue(row.startswith(repo["repository"] + " "), row)
            calls = "%d (%d+%d)" % (repo["call_count"], repo["asked_calls"], repo["assumed_calls"])
            self.assertIn(calls, row)
            self.assertIn(str(repo["bytes"]), row)
            self.assertIn(str(repo["estimated_tokens"]), row)
            for name, _ in B.FACTS:
                self.assertIn(repo["facts"][name], ("present", "missing", "not applicable"), name)

    def test_json_result_names_machine_data_commit_and_call_lists(self):
        self.assertIn("machine_data", self.result)
        self.assertEqual(set(self.result["machine_data"]), {"python", "platform"})
        self.assertEqual(self.result["lliki_commit"], self.commit)
        self.assertEqual(self.result["lliki_ref"], "working-tree")
        self.assertIsInstance(self.result["uncommitted_changes"], bool)
        self.assertEqual(self.result["contract"], "1.4.0")
        self.assertIn("No agent", self.result["note"])
        for repo in self.result["repos"]:
            self.assertEqual(len(repo["calls"]), repo["call_count"])
            self.assertEqual(repo["asked_calls"] + repo["assumed_calls"], repo["call_count"])
            self.assertGreater(repo["call_count"], 0)
            for index, call in enumerate(repo["calls"]):
                self.assertEqual(call["instruction"],
                                 B.CALLS_140[repo["repository"]][index]["instruction"])
                self.assertIn("assumed", call)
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
                label = call["label"] + (" (assumed)" if call["assumed"] else "")
                self.assertIn("%s  %s  %d" % (repo["repository"], label, call["chars"]), text)

    # -- sizes, validation and repeatability --------------------------------

    def test_sizes_at_8c7993e_match_the_large_fixture_constants(self):
        self._needs("8c7993e")
        sizes = B.measure_sizes("8c7993e")
        self.assertTrue(sizes["commit"].startswith("8c7993e"))
        self.assertEqual(sizes["tasks"]["files"], 72)
        self.assertEqual(sizes["tasks"]["p75_bytes"], B.LARGE_TASK_BYTES)
        self.assertEqual(sizes["docs"]["files"], B.LARGE_DOCS_FILES)
        self.assertEqual(sizes["docs"]["bytes"], B.LARGE_DOCS_BYTES)
        self.assertEqual(sizes["docs"]["median_bytes"], B.LARGE_DOCS_MEDIAN_BYTES)
        self.assertEqual(sizes["decisions"]["bytes"], B.LARGE_DECISIONS_BYTES)
        self.assertEqual(sizes["decisions"]["headings"], B.LARGE_DECISIONS_ENTRIES)

    def test_validation_stops_on_an_unknown_command_or_a_missing_sentence(self):
        source = B.REPO / "src"
        with self.assertRaises(B.BenchError):
            B._validate_command(["lliki", "task", "verfy", "status", "TASK-001"], source)
        with self.assertRaises(B.BenchError):
            B._validate_command(["git", "stat", "--short"], source)
        contract = B.contract_text(source)
        with self.assertRaises(B.BenchError):
            B.validate_profile(B.CALL_PROFILES[0],
                               contract.replace("summarise a change for its reviewer", "summarise a change"),
                               source)
        with self.assertRaises(B.BenchError):
            B.choose_profile("no known contract sentences here")

    def test_the_1_4_0_contract_meets_the_token_goal_and_loses_no_fact(self):
        self._needs("8c7993e")
        with tempfile.TemporaryDirectory(prefix="lliki-handover-dev-") as temp:
            root = Path(temp)
            source = B.extract_ref(B.resolve_ref("8c7993e"), root / "source")
            (root / "work").mkdir()
            before = B.measure_all(source, "8c7993e", "8c7993e", root / "work", workers=4)
        self.assertEqual(before["contract"], "1.4.0-dev")
        self.assertEqual(self.result["contract"], "1.4.0")
        for old, new in zip(before["repos"], self.result["repos"]):
            name = new["repository"]
            with self.subTest(name):
                self.assertLessEqual(new["estimated_tokens"], old["estimated_tokens"])
                lost = [fact for fact, state in old["facts"].items()
                        if state == "present" and new["facts"][fact] != "present"]
                self.assertEqual(lost, [])
                if name != "review-finished-task":
                    self.assertLessEqual(new["call_count"], 1 + 3)  # the instructions, then at most three
                    view = next(call for call in new["calls"] if call["label"] == "context view")
                    self.assertEqual(view["exit"], 0)
                    self.assertLess(view["chars"] / 4, 1000)

    def test_agent_profile_context_json_is_larger_so_the_contract_names_no_json(self):
        with tempfile.TemporaryDirectory(prefix="lliki-handover-agent-") as temp:
            base = Path(temp)
            cwd, env = B.build_scenario("normal-handover", base, B.REPO / "src")
            text = B._call_paths(env, cwd, ["lliki", "context"])
            agent_env = dict(env)
            agent_env["LLIKI_AGENT"] = "1"
            agent_default = B._call_paths(agent_env, cwd, ["lliki", "context"])
            agent_no_json = B._call_paths(agent_env, cwd, ["lliki", "context", "--no-json"])
        self.assertEqual(text.returncode, 0)
        self.assertEqual(agent_no_json.returncode, 0)
        self.assertEqual(agent_no_json.stdout, text.stdout)
        self.assertGreater(len(agent_default.stdout), len(text.stdout))
        self.assertIn("`lliki context --no-json`", B.contract_text(B.REPO / "src"))

    def test_unknown_ref_is_one_line_without_a_traceback(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = B.main(["--ref", "no-such-ref-for-bench-135"])
        self.assertEqual(code, 2)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("unknown ref", lines[0])
        self.assertNotIn("Traceback", err.getvalue())

    def test_ref_without_capture_is_one_line_without_a_traceback(self):
        self._needs("v1.3.0")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = B.main(["--ref", "v1.3.0"])
        self.assertEqual(code, 2)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("no capture command", lines[0])
        self.assertNotIn("Traceback", err.getvalue())

    def test_a_nonzero_call_stops_and_names_the_call(self):
        failing = {
            "kind": "command", "label": "broken call", "argv": ["lliki", "task", "verify", "status", "TASK-999"],
            "instruction": "", "source": "CLAUDE.md", "assumed": True, "assumed_reason": "test only",
        }
        original_calls = B.CALLS_140["normal-handover"]
        original_build = B.build_scenario
        with tempfile.TemporaryDirectory(prefix="lliki-handover-fail-") as temp:
            base = Path(temp)
            env = B.env_for(base, B.REPO / "src")
            B.CALLS_140["normal-handover"] = [failing]
            B.build_scenario = lambda name, base, source, omit_fact=None: (
                (Path(base).mkdir(parents=True, exist_ok=True), Path(base))[1], env)
            try:
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    code = B.main(["--ref", "HEAD"])
            finally:
                B.CALLS_140["normal-handover"] = original_calls
                B.build_scenario = original_build
        self.assertEqual(code, 2)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("broken call", lines[0])
        self.assertIn("exit", lines[0])
        self.assertNotIn("Traceback", err.getvalue())

    def test_working_tree_uncommitted_is_reported(self):
        with tempfile.TemporaryDirectory(prefix="lliki-handover-dirty-") as temp:
            root = Path(temp)
            env = B.env_for(root / "base", B.REPO / "src")
            B._git(env, root, "init", "-q", "-b", "main")
            B._write(root, "file.txt", "one\n")
            B._commit(env, root, "seed")
            self.assertFalse(B.working_tree_uncommitted(root))
            B._write(root, "file.txt", "two\n")
            self.assertTrue(B.working_tree_uncommitted(root))
        message = B.format_source({"uncommitted_changes": True, "lliki_commit": "a" * 40})
        self.assertIn("uncommitted changes", message)
        self.assertIn("a" * 12, message)
        self.assertEqual(B.format_source({"uncommitted_changes": False, "lliki_commit": "a" * 40}), "")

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
            source = B.extract_ref(self.commit, Path(temp) / "extract")
            self.assertTrue((source / "lliki" / "__init__.py").is_file())
            self.assertTrue((source / "lliki" / "cli.py").is_file())

    def test_each_fact_source_removed_on_every_repository(self):
        baseline = {repo["repository"]: repo["facts"] for repo in self.result["repos"]}
        jobs = [(name, fact) for name in B.SCENARIOS for fact, _ in B.FACTS
                if baseline[name][fact] == "present"]
        self.assertEqual({name for name, _ in jobs}, set(B.SCENARIOS))
        with tempfile.TemporaryDirectory(prefix="lliki-handover-source-") as temp:
            root = Path(temp)

            def run(job):
                name, fact = job
                base = root / ("omit-%s-%s" % (name, fact))
                cwd, env = B.build_scenario(name, base, B.REPO / "src", omit_fact=fact)
                measured = B.measure_repo(name, cwd, env, base)
                return job, measured["facts"]

            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(run, jobs))
        for (name, fact), facts in results:
            self.assertEqual(facts[fact], "missing", "removing the %s source of %s left it present" % (fact, name))
            for other, _ in B.FACTS:
                if other != fact:
                    self.assertEqual(facts[other], baseline[name][other],
                                     "removing the %s source of %s changed %s" % (fact, name, other))


if __name__ == "__main__":
    unittest.main()
