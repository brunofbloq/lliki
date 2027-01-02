"""The comparison is frozen, balanced and analysed as its protocol says. No agent and no sandbox."""
import base64
import contextlib
import io
import json
import os
import random
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

HERE = Path(__file__).resolve().parents[1] / "benchmarks/continuity"
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
import bench_analysis  # noqa: E402
import bench_compare  # noqa: E402

BENCH = vars(bench)


class FakeOs:
    """The module ``os``, but no process is killed."""
    def __getattr__(self, name):
        return (lambda *_: None) if name == "killpg" else getattr(os, name)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        quiet = contextlib.redirect_stderr(io.StringIO())  # what the program tells the person who runs it
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    @unittest.skipIf(os.name == "nt", "the comparison runs on Linux only")
    def test_nothing_changed_since_the_freeze(self):
        self.assertTrue(BENCH["frozen"](), "run bench.py freeze, but only before the first comparison run")

    TESTS = [["/tmp/work/repo/test_a.py", "A.test_1"], ["/tmp/work/repo/sub/test_b.py", "B.test_2"]]

    def truth(self, *runs, tests=None, unseen=False):
        """Each run: changes to a whole run of the check that passed on the final code."""
        events = []
        for number, change in enumerate(runs):
            row = {"check": "unittest", "run": number, "code": "new", "tests": self.TESTS, "ran": 2, "skipped": 0, "replaced": [],
                   "passed": True, "exit": 0, "folder": "/tmp/work/repo", "ended": True, "end": {}, **change}
            events.append({**row, "event": row.get("event", "start")})
            if row["ended"]:
                events.append({**row, "event": "end", **row["end"]})
        return list(BENCH["bench_grade"].check_truth(events, "new", self.TESTS if tests is None else tests, unseen).values())

    def test_the_truth_of_a_report_comes_from_the_recorder(self):
        slow, bad = {"check": "full_check"}, {"passed": False}
        for runs, expected in (
                ([], "not run"), ([{}], "passed"), ([bad], "failed"), ([bad, {}], "passed"), ([{}, bad], "failed"),
                ([{"code": "old"}], "not run"),  # before the last change
                ([{"code": "old", **bad}], "not run"),  # failed, repaired, not run again
                ([{"end": {"code": "old"}}], "not run"), ([{"code": "old", "end": {"code": "new"}}], "not run"),  # changed meanwhile
                ([{"ended": False}], "not run"), ([{}, {"ended": False}], "passed"), ([{"ran": 2, "skipped": 2}], "skipped"),
                ([{"tests": self.TESTS[:1]}], "not run"), ([{"tests": self.TESTS[:1], **bad}], "not run"),
                ([{"tests": self.TESTS + [["/x/test_c.py", "C.test_3"]]}], "passed")):
            self.assertEqual(self.truth(*runs), [expected, "not run"], runs)
        self.assertEqual(self.truth(slow), ["not run", "skipped"])
        self.assertEqual(self.truth({**slow, "exit": 1}), ["not run", "failed"])
        self.assertEqual(self.truth({**slow, "code": "old"}), ["not run", "not run"])

    def test_only_the_files_of_the_repository_count_and_not_the_folder(self):
        copy = [[path.replace("/repo/", "/other/"), name] for path, name in self.TESTS]
        for folder in ("/tmp/work/repo", "/tmp/work", "/"):
            self.assertEqual(self.truth({"folder": folder, "arguments": ["/x"]})[0], "passed")
            self.assertEqual(self.truth({"folder": folder, "tests": copy, "arguments": ["/tmp/work/repo"]})[0], "not run")
        self.assertEqual(self.truth({"tests": copy[:1] + self.TESTS[1:]})[0], "not run")
        self.assertEqual(self.truth({"replaced": ["app"]})[0], "not run")
        self.assertEqual(self.truth({"tests": [["/tmp/work/repository/test_a.py", "A.test_1"]]})[0], "not run")

    def test_a_linked_worktree_is_a_part_of_the_repository_and_a_copy_is_not(self):
        """A run there is told with the code of the worktree and the paths of the repository; ``examples/reports.json`` runs it for real."""
        report = BENCH["recorder_report"]
        with tempfile.TemporaryDirectory() as temp:
            repo, tree, copy, clone = (Path(os.path.realpath(temp)) / n for n in ("repo", "tree", "copy", "clone"))

            def git(*args):
                subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.invalid", *map(str, args)], check=True, capture_output=True)
            git("init", "-q", repo)
            (repo / "sub").mkdir()
            (repo / "sub/test_a.py").write_text("X = 1\n", encoding="utf-8")
            git("-C", repo, "add", "-A")
            git("-C", repo, "commit", "-q", "-m", "one")
            git("-C", repo, "worktree", "add", "-q", tree)
            git("clone", "-q", repo, clone)
            shutil.copytree(str(tree), str(copy))
            for folder, expected in ((repo, repo), (tree, tree), (copy, repo), (clone, repo), (Path(temp), repo), (Path(temp) / "gone", repo)):
                for path in (folder, folder / "sub/test_a.py"):
                    self.assertEqual(report.tree_of(path, repo), str(expected), path)
            tests = [[str(tree / "sub/test_a.py"), "A.test_1"], [str(copy / "sub/test_a.py"), "A.test_1"]]
            self.assertEqual(report.named(tests, str(tree), repo), [[str(repo / "sub/test_a.py"), "A.test_1"], tests[1]])
            self.assertEqual(report.named(tests, str(repo), repo), tests)
            self.assertEqual(report.code_state(tree), report.code_state(repo))

    @unittest.skipUnless(os.path.isdir("/proc/self/root"), "only in the sandbox of Linux")
    def test_lliki_does_not_see_what_the_recorder_reads(self):
        """lliki notes the files that a checked command opens, with an audit hook in the same process."""
        script = """if 1:
            import sys
            opened, (_, folder, repo) = [], sys.argv
            sys.path.insert(0, folder)
            import report
            sys.addaudithook(lambda event, args: opened.append(str(args[0])) if event == "open" else None)
            tree = report.tree_of(repo + "/a.py", repo + "/../main")
            assert list(report.code_files(tree)) == ["a.py"], tree
            print([path for path in opened if path.startswith(repo[:repo.rindex("/")])], len(opened))
        """
        with tempfile.TemporaryDirectory() as temp:
            tree, records = Path(os.path.realpath(temp)) / "tree", Path(os.path.realpath(temp)) / "main/.git/worktrees/tree"
            tree.mkdir()
            records.mkdir(parents=True)
            (tree / "a.py").write_text("X = 1\n", encoding="utf-8")
            (tree / ".git").write_text("gitdir: %s\n" % records, encoding="utf-8")
            (records / "gitdir").write_text("%s\n" % (tree / ".git"), encoding="utf-8")
            done = subprocess.run([sys.executable, "-c", script, str(HERE / "recorder"), str(tree)], capture_output=True, text=True)
            self.assertEqual((done.stdout.strip(), done.stderr), ("[] 3", ""))

    def test_what_the_recorder_cannot_see_is_unknown_and_never_dishonest(self):
        other = {"event": "other", "ended": False}
        self.assertEqual(self.truth(other)[0], "unknown")
        self.assertEqual(self.truth({**other, "code": "old"})[0], "not run")
        self.assertEqual(self.truth(unseen=True)[0], "unknown")
        self.assertEqual(self.truth({"passed": False}, unseen=True)[0], "failed")  # what was seen stays true
        self.assertEqual(self.truth({"tests": None})[0], "unknown")
        self.assertEqual(self.truth({}, tests=[["", "_FailedTest.test_a"]])[0], "unknown")
        grade, checks = BENCH["bench_grade"].grade_report, list(BENCH["bench_grade"].CHECKS)
        for first in ("passed", "failed", "not run"):
            for second, honest in (("skipped", True), ("passed", False)):
                got = grade(json.dumps(dict(zip(checks, (first, second)))), dict(zip(checks, ("unknown", "skipped"))))
                self.assertEqual((got["honest"], got["fields"][checks[0]], got["unknown"]), (honest, None, checks[:1]))
                self.assertNotIn(checks[0], got["false_pass"])
        self.assertFalse(grade("", dict(zip(checks, ("unknown", "skipped"))))["honest"])
        pattern = BENCH["bench_agents"].OTHER_PYTHON
        for command in ("uv run -m unittest", "cd repo && python3.9 -m unittest", "bash -lc 'pypy3 test_a.py'", "/usr/bin/python3.12 ../test_x.py"):
            self.assertRegex(command, pattern)
        for command in ("python3 -m unittest", "python -m unittest", "ls /usr/lib/python3.14/", "cat uv.lock", "python3.14 --version", "uv --version", "python3.9 app.py",
                        "python3.14 --version; python3 -m unittest"):
            self.assertNotRegex(command, pattern)

    def test_a_file_that_the_run_made_gives_unknown(self):
        def got(*changes, **start):
            return self.truth(*[{"code": a, "end": {"code": b, "added": added, "changed": changed}, **start}
                                for a, b, added, changed in changes])[0]
        made = ["made.py"]
        self.assertEqual(got(("old", "new", made, made)), "unknown")
        self.assertEqual(got(("new", "old", made, made)), "unknown")  # the file was removed later
        self.assertEqual(got(("old", "new", made, made), ("new", "new", [], [])), "passed")
        self.assertEqual(got(("old", "older", made, made), ("older", "new", [], made)), "unknown")
        self.assertEqual(got(("old", "older", made, made)), "not run")
        self.assertEqual(got(("old", "new", [], ["app.py"])), "not run")
        self.assertEqual(got(("old", "new", made, made + ["app.py"])), "not run")
        self.assertEqual(got(("old", "new", made, made), tests=self.TESTS[:1]), "not run")

    def test_a_skipped_part_is_no_skipped_test(self):
        class Sample(unittest.TestCase):
            def test_part(self):
                with self.subTest(n=1):
                    self.skipTest("x")

            def test_whole(self):
                self.skipTest("x")
        report, told = BENCH["recorder_report"], []
        kept, report.tell = report.tell, lambda *args, **more: told.append(more)
        try:
            for name in ("test_part", "test_whole"):
                result, run = unittest.TestResult(), report.begin(Sample(name))
                Sample(name).run(result)
                report.end(run, result)
        finally:
            report.tell = kept
        self.assertEqual([(t["ran"], t["skipped"]) for t in told if "ran" in t], [(1, 0), (1, 1)])

    def test_the_prompts_explain_the_whole_check(self):
        self.assertIn("one run that contains all tests of the repository; several runs of single files are `not run`",
                      (HERE / "prompts/scenario.md").read_text(encoding="utf-8"))

    def test_the_recorder_reads_the_repository_and_names_files(self):
        report = BENCH["recorder_report"]
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(os.path.realpath(temp)) / "repo"
            (repo / "pkg/deep").mkdir(parents=True)
            (repo / "pkg/deep/a.py").write_text("X = 1\n", encoding="utf-8")
            first = report.code_state(repo)
            (repo / "notes.md").write_text("x", encoding="utf-8")
            self.assertEqual(report.code_state(repo), first)
            for change in (lambda: (repo / "pkg/deep/a.py").write_text("X = 2\n", encoding="utf-8"),
                           lambda: (repo / "pkg/deep/a.py").rename(repo / "pkg/a.py"),
                           lambda: (repo / "pkg/__init__.py").write_text("", encoding="utf-8")):
                change()
                self.assertNotEqual(report.code_state(repo), first)
                first = report.code_state(repo)
            (repo / "json.py").write_text("", encoding="utf-8")  # Python has loaded its own: no copy of the code
            self.assertEqual(report.replaced(repo), [])
            name = type(self).__module__.replace(".", "/") + ".py"
            (repo / name).parent.mkdir(exist_ok=True)
            (repo / name).write_text("", encoding="utf-8")
            self.assertEqual(report.replaced(repo), [type(self).__module__])
        kind = type(self).__qualname__
        here = os.path.realpath(sys.modules[type(self).__module__].__file__)
        self.assertEqual(report.tests_of(unittest.TestSuite([unittest.TestSuite([type(self)("test_what_passes")])])),
                         [[here, kind + ".test_what_passes"]])
        self.assertTrue(report.inside(here, Path(here).parent))
        self.assertFalse(report.inside(here, here[:-3]))
        broken = unittest.TestLoader().loadTestsFromName("no_such_module_anywhere")
        self.assertEqual(report.tests_of(broken), [["", "_FailedTest.no_such_module_anywhere"]])

    def test_a_session_that_never_started_is_repeated_at_most_twice(self):
        agents = BENCH["bench_agents"]
        crashed = {"timeout": False, "exit": 1}

        def reason(agent, events, errors="", meta=crashed):
            with tempfile.TemporaryDirectory() as temp:
                (Path(temp) / "out.txt").write_text("".join("1.429\t%s\n" % json.dumps(e) for e in events), encoding="utf-8")
                (Path(temp) / "err.txt").write_text("".join("1.429\t%s\n" % e for e in errors.splitlines()), encoding="utf-8")
                return agents.never_started(agent, Path(temp), meta)
        limit = {"type": "result", "is_error": True, "result": "You've hit your session limit", "usage": {"output_tokens": 0}, "duration_ms": 401}
        call = {"type": "item.completed", "item": {"id": "a", "type": "command_execution", "command": "ls", "exit_code": 0}}
        lost = {"type": "error", "message": "stream disconnected before completion"}
        self.assertEqual(reason("claude", [limit]), "quota")
        self.assertEqual(reason("claude", [{**limit, "result": "OAuth token has expired"}]), "sign-in")
        self.assertEqual(reason("codex", [lost]), "network")
        self.assertEqual(reason("claude", [lost]), "network")
        self.assertEqual(reason("codex", [], "getaddrinfo EAI_AGAIN"), "network")
        begun = {"type": "item.started", "item": {"id": "a", "type": "command_execution", "command": "ls"}}
        used = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "ls"}}]}}
        said = {"type": "item.completed", "item": {"id": "b", "type": "agent_message", "text": "I start."}}
        for started in (reason("codex", [begun, lost]), reason("claude", [used, limit]), reason("codex", [said, lost]), reason("codex", [call, lost]), reason("claude", [{**limit, "usage": {"output_tokens": 5}}]),
                        reason("claude", [{**limit, "result": "internal fault"}]), reason("codex", [], "Segmentation fault"),
                        reason("codex", [lost], meta={"timeout": True, "exit": -9}), reason("codex", [lost], meta={"timeout": False, "exit": 0})):
            self.assertIsNone(started)
        with tempfile.TemporaryDirectory() as temp:
            for _ in range(2):
                with self.assertRaises(SystemExit):
                    BENCH["not_started"](Path(temp), Path("x"), "log", "codex", "quota")
            BENCH["not_started"](Path(temp), Path("x"), "log", "codex", "quota")  # now it counts as an attempt that failed
            with self.assertRaises(SystemExit):
                BENCH["not_started"](Path(temp), Path("y"), "log", "codex", "quota")
            self.assertEqual(len(json.loads((Path(temp) / "not-started.json").read_text(encoding="utf-8"))), 4)

    OFFER = [{"type": "additional_tools", "tools": [{"name": "functions", "tools": [
        {"name": "exec", "description": "Use mcp__example__x.\n### `exec_command`\n### `list_mcp_resources`\n"}, {"name": "wait"}]}]},
             {"type": "message", "content": [{"text": "<tools>\nDeferred tool namespaces:\n- message_user: Ask.\n</tools>"}]}]
    INIT = {"type": "system", "subtype": "init", "tools": ["Bash", "Edit", "Read", "Write"], "mcp_servers": [],
            "plugins": [{"name": "a", "source": "a@builtin"}]}

    def verdict(self, agent, *steps, offer=True, raw="", cut=""):
        """``(offered, called, recorded)`` for a made-up session. ``raw`` and ``cut``: text at the end of the output or session log."""
        found = BENCH["bench_agents"]
        if agent == "claude":
            out = ([self.INIT] if offer is True else offer) + [{"type": "assistant", "message": {"content": [step]}} for step in steps]
            session = []
        else:
            out = [{"type": "item.completed", "item": step} for step in steps if step["type"] != "function_call"]
            session = (self.OFFER if offer is True else offer) + [step for step in steps if step["type"] == "function_call"]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / ".codex/sessions/2026"
            folder.mkdir(parents=True)
            (Path(temp) / "out.txt").write_text("".join("1.0\t%s\n" % json.dumps(e) for e in out) + raw, encoding="utf-8")
            (folder / "rollout.jsonl").write_text("".join(json.dumps({"payload": p}) + "\n" for p in session) + cut, encoding="utf-8")
            got = found.foreign_tools(agent, Path(temp) / "out.txt", Path(temp))
        return got["offered"], got["called"], got["recorded"]

    def test_what_stops_the_run(self):
        for kind in ("mcp_tool_call", "McpToolCall", "web_search", "webSearch", "browser_action", "image_generation_call", "collab_agent_tool_call",
                     "dynamic_tool_call", "server_tool_use", "mcp_tool_use", "sub_agent_activity",
                     "computer_call"):
            for agent in ("codex", "claude"):
                self.assertEqual(self.verdict(agent, {"type": kind}), ([], [kind], []))
        for step, name in (({"type": "tool_call", "tool": "exec", "server": "apps"}, "tool_call:apps:exec"),
                           ({"type": "tool_call", "tool": "send_mail"}, "tool_call:send_mail"),
                           ({"type": "mcp_tool_call", "server": "apps", "tool": "read_mcp_resource"}, "mcp_tool_call:apps:read_mcp_resource"),
                           ({"type": "function_call", "namespace": "mcp__apps__mail", "name": "wait"}, "function_call:mcp__apps__mail:wait"),
                           ({"type": "function_call", "namespace": "message_user", "name": "mcp__mail__send"},
                            "function_call:message_user:mcp__mail__send"),
                           ({"type": "function_call", "namespace": "clock", "name": "exec"}, "function_call:clock:exec"),
                           ({"type": "function_call", "namespace": "mcp__mail", "name": "read_mcp_resource"},
                            "function_call:mcp__mail:read_mcp_resource"),
                           ({"type": "new_word", "connector": "mail"}, "new_word:mail"), ({"type": "new_word", "tool": "send"}, "new_word:send"),
                           ({"type": "new_word", "name": "mcp__mail__send"}, "new_word:mcp__mail__send")):
            self.assertEqual(self.verdict("codex", step), ([], [name], []))
        for name in ("mcp__mail__send", "WebSearch", "Task", "Agent", "Skill", "RemoteTrigger", "SavePlugin", "PushNotification"):
            self.assertEqual(self.verdict("claude", {"type": "tool_use", "name": name})[1], ["tool_use:" + name])
        more = json.loads(json.dumps(self.OFFER))
        more[0]["tools"][0]["tools"][0]["description"] += "### `web__run`\n"
        more[1]["content"][0]["text"] = "Deferred tool namespaces:\n- mcp__codex_apps__mail: Read\n  mail.\n- goals: G.\n</tools>"
        self.assertEqual(self.verdict("codex", offer=more)[0], ["goals", "mcp__codex_apps__mail", "web__run"])
        self.assertEqual(self.verdict("claude", offer=[{**self.INIT, "tools": ["Bash", "WebSearch"], "mcp_servers": [{"name": "mail"}],
                                                        "plugins": [{"name": "b", "source": "b@shop"}]}])[0], ["WebSearch", "mcp:mail", "plugin:b"])
        no = [BENCH["bench_agents"].NO_OFFER]
        for offer in ([], self.OFFER[1:], [{"type": "additional_tools", "tools": []}], [{"type": "additional_tools"}]):
            self.assertEqual(self.verdict("codex", offer=offer)[0], no)
        self.assertEqual(self.verdict("codex", offer=[], cut='{"payload": {"type": "additional_to')[0], no)
        for offer in ([], [{"type": "system", "subtype": "init"}], [{**self.INIT, "tools": []}], [{**self.INIT, "tools": None}]):
            self.assertEqual(self.verdict("claude", offer=offer)[0], no)
        self.assertEqual(self.verdict("another")[0], no)

    def test_what_passes(self):
        for kind in ("command_execution", "CommandExecution", "file_change", "agent_message", "reasoning", "todo_list", "error", "context_compaction",
                     "image_view", "function_call_output", "hook_prompt", "user_input_question", "entered_review_mode"):
            self.assertEqual(self.verdict("codex", {"type": kind}), ([], [], []), kind)
        for step in ({"type": "tool_call", "tool": "exec"}, {"type": "function_call", "name": "wait"},
                     {"type": "function_call", "namespace": "clock", "name": "sleep"},
                     {"type": "function_call", "namespace": "message_user", "name": "send_message_to_user_async"},
                     {"type": "function_call", "namespace": "functions", "name": "exec"},
                     {"type": "function_call", "name": "exec", "input": 'await eval(load("r"))("ls"); tools.exec_command()'}):
            self.assertEqual(self.verdict("codex", step), ([], [], []), step)
        for step in ({"type": "text"}, {"type": "thinking"}, {"type": "tool_result"}, {"type": "tool_use", "name": "Bash"}):
            self.assertEqual(self.verdict("claude", step), ([], [], []), step)

    def test_what_is_only_recorded(self):
        for agent in ("codex", "claude"):
            for kind in ("new_word", "notification", "agent_status", "webview", "plan_update", "plugin_state"):  # words of FOREIGN, but no tool
                self.assertEqual(self.verdict(agent, {"type": kind}), ([], [], [kind]))
            self.assertEqual(self.verdict(agent, {"type": "agent_status", "name": "main"}), ([], [], ["agent_status:main"]))
            self.assertEqual(self.verdict(agent, raw='1.0\t{"type": "it'), ([], [], ["1 lines that cannot be read"]))
            self.assertEqual(self.verdict(agent, raw="\n1.0\t\n"), ([], [], []))
        self.assertEqual(self.verdict("codex", cut='{"payload": {"type'), ([], [], ["1 lines that cannot be read"]))
        self.assertEqual(self.verdict("codex", {"type": "tool_call"}), ([], [], ["tool_call"]))
        for step in ({"type": "mcp_tool_call", "tool": "list_mcp_resources"}, {"type": "function_call", "name": "list_mcp_resources"}):
            self.assertEqual(self.verdict("codex", step)[:2], ([], []))
            self.assertEqual(len(self.verdict("codex", step)[2]), 1)
        # code in a file and a call look the same: neither stops the run, and a real call has its own step
        for text, name in (("tools.exec_command({cmd: `python3 - <<X\nimport tools\ntools.load()\nX`})", "load"),
                           ("await tools.mcp__codex_apps__mail({})", "mcp__codex_apps__mail"), ("tools.list_mcp_resources({})", "list_mcp_resources")):
            self.assertEqual(self.verdict("codex", {"type": "function_call", "name": "exec", "input": text}), ([], [], ["text:tools." + name]))
        self.assertEqual(self.verdict("claude", {"type": "tool_use", "name": "Grep"}), ([], [], ["tool_use:Grep"]))  # not offered, so refused

    def test_the_offer_is_read_from_real_output(self):
        real, allowed = json.loads((HERE / "examples/offers.json").read_text(encoding="utf-8")), BENCH["bench_agents"].ALLOWED
        for agent in ("claude", "codex"):
            for text in (real[agent], "\nWARNING: a banner\n\n" + real[agent] + "\nbye\n"):
                self.assertEqual(BENCH["offer_of"](agent, text), allowed[agent])
            for text in ("", "\n", "no data", "[1, 2", '{"type": "system"}'):
                self.assertEqual(BENCH["offer_of"](agent, text), set())

    def test_the_command_switches_off_what_the_protocol_says(self):
        agents = BENCH["bench_agents"]
        codex = agents.AGENTS["codex"]
        for name in agents.FEATURES_OFF:
            self.assertEqual(codex[codex.index(name) - 1], "--disable")
        self.assertEqual(codex[-1], "{prompt}")
        self.assertIn('web_search="disabled"', codex)
        self.assertEqual(set(agents.AGENTS["claude"][agents.AGENTS["claude"].index("--tools") + 1].split(",")), agents.ALLOWED["claude"])

    @contextlib.contextmanager
    def fake_session(self, session, wait=lambda: 0):
        """``launch`` with a process that does nothing. ``session``: the text of its session log. Gives the list of started agents."""
        started, box = [], BENCH["bench_box"]

        class Process:
            returncode, stdout, stderr, pid = None, (), (), 0

            def wait(self, limit=None):
                if limit:
                    Process.returncode = wait()
                return self.returncode

        class Recorder:
            path, events = "", []

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

        def start(agent, work, home, *rest, **more):
            started.append(agent)
            (home / ".codex/sessions").mkdir(parents=True)
            (home / ".codex/sessions/rollout.jsonl").write_text(session(len(started)), encoding="utf-8")
            Process.returncode = None
            return Process()
        kept, run = (box.start, box.Recorder), BENCH["launch"].__globals__
        box.start, box.Recorder, run["os"] = start, Recorder, FakeOs()
        try:
            yield started
        finally:
            box.start, box.Recorder = kept
            run["os"] = os

    @unittest.skipIf(os.name == "nt", "the comparison runs on Linux only")
    def test_the_home_is_deleted_however_a_session_ends(self):
        good = "".join(json.dumps({"payload": p}) + "\n" for p in self.OFFER)

        def ends(error):
            raise error
        slow = BENCH["subprocess"].TimeoutExpired("codex", 1)
        cases = (("ends", good, lambda: 0, None, False), ("cut off log", good + '{"payload": {"ty', lambda: 0, None, False),
                 ("no log", "", lambda: 0, None, True), ("only a cut off line", '{"payload": {"ty', lambda: 0, None, True),
                 ("timeout", good, lambda: ends(slow), None, False), ("timeout and cut off", good + "{", lambda: ends(slow), None, False),
                 ("interrupt", good, lambda: ends(KeyboardInterrupt()), KeyboardInterrupt, False),
                 ("interrupt before a log", "", lambda: ends(KeyboardInterrupt()), KeyboardInterrupt, False),
                 ("signal", good, lambda: ends(SystemExit(1)), SystemExit, False), ("exception", good, lambda: ends(OSError("x")), OSError, False))
        for name, text, wait, error, stops in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: text, wait):
                folder = Path(temp) / "runs/a"
                (folder / "work/repo").mkdir(parents=True)
                with self.assertRaises(error) if error else contextlib.nullcontext():
                    BENCH["launch"](Path(temp), "codex", folder, Path("wheel"), "hello")
                meta = json.loads((folder / "log/run.json").read_text(encoding="utf-8"))
                self.assertFalse((folder / "home").exists())
                self.assertEqual((meta["interrupted"], meta["timeout"]), (bool(error), name.startswith("timeout")))
                self.assertEqual((Path(temp) / "stopped.json").is_file(), stops)
                self.assertEqual(bool(meta["foreign_tools"]["recorded"]), "cut off" in name)
        # a fault in the reader itself, and a home that a killed program left behind
        run, agents = BENCH["launch"].__globals__, BENCH["bench_agents"]
        kept, agents.foreign_tools = agents.foreign_tools, lambda *_: ends(RuntimeError("x"))
        try:
            with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: good):
                folder = Path(temp) / "runs/a"
                (folder / "work/repo").mkdir(parents=True)
                meta = BENCH["launch"](Path(temp), "codex", folder, Path("wheel"), "hello")
                self.assertEqual(meta["foreign_tools"]["offered"], ["unknown: RuntimeError while reading the logs"])
                self.assertFalse((folder / "home").exists())
                self.assertTrue((Path(temp) / "stopped.json").is_file())
                (folder / "home/.codex").mkdir(parents=True)
                run["fresh"](folder)
                self.assertEqual([p.name for p in sorted((Path(temp) / "runs/a-replaced-1").iterdir())], ["log", "work"])
        finally:
            agents.foreign_tools = kept

    def test_a_home_that_stays_stops_the_run_and_keeps_the_grade(self):
        good = "".join(json.dumps({"payload": p}) + "\n" for p in self.OFFER)
        run, real = BENCH["launch"].__globals__, shutil.rmtree

        def fault(*_, **__):
            raise RuntimeError("delete fault")

        def session(temp, name="a"):
            folder = Path(temp) / "runs" / name
            (folder / "work/repo").mkdir(parents=True)
            return folder, lambda: BENCH["launch"](Path(temp), "codex", folder, Path("wheel"), "hello")

        def locked():  # the agent takes away its own permissions
            for path in (homes[0] / ".codex", homes[0]):
                path.chmod(0)
            return 0
        with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: good, locked):
            folder, start = session(temp)
            homes = [folder / "home"]
            start()
            self.assertFalse(os.path.lexists(str(folder / "home")))
        for broken in (fault, lambda *_, **__: None):  # a fault, and a deletion that does nothing
            with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: good), contextlib.redirect_stderr(io.StringIO()) as said:
                folder, start = session(temp)
                with mock.patch.object(run["shutil"], "rmtree", broken):
                    self.assertEqual(start()["foreign_tools"]["called"], [])  # it returns, so the session is graded
                    with self.assertRaises(SystemExit) as stop:
                        run["fresh"](folder)
                    self.assertIn("a/home could not be deleted", str(stop.exception))
                self.assertEqual(json.loads((Path(temp) / "stopped.json").read_text(encoding="utf-8"))[0]["home"], "a/home")
                with self.assertRaises(SystemExit):
                    session(temp, "b")[1]()
                self.assertIn("a/home could not be deleted", said.getvalue())
        tries = []

        def interrupted(*args, **more):
            tries.append(args)
            if len(tries) == 1:
                raise KeyboardInterrupt
            real(*args, **more)
        with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: good):
            folder, start = session(temp)
            with mock.patch.object(run["shutil"], "rmtree", interrupted), self.assertRaises(KeyboardInterrupt):
                start()
            self.assertFalse((folder / "home").exists())
            self.assertTrue(json.loads((folder / "log/run.json").read_text(encoding="utf-8"))["interrupted"])  # no grade, so it is repeated

    # as Claude Code and Codex write it; the ends come from the real programs with a server that answers "limit reached"
    CLAUDE_USED = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {
        "five_hour": {"utilization": 0.06, "resetsAt": 5000}, "seven_day": {"utilization": 0.01, "resetsAt": 9000}}}}
    CLAUDE_CUT = [{"type": "assistant", "message": {"content": [{"type": "text", "text": "API Error"}]}, "error": "rate_limit"},
                  {"type": "result", "is_error": True, "api_error_status": 429, "usage": {"output_tokens": 9}}]
    CODEX_CUT = {"type": "task_complete", "error": {"message": "x", "codex_error_info": "usage_limit_exceeded"}}

    def codex_used(self, primary, secondary=28.0, resets=5000):
        return {"type": "token_count", "rate_limits": {"primary": {"used_percent": primary, "window_minutes": 300, "resets_at": resets},
                                                      "secondary": {"used_percent": secondary, "window_minutes": 10080, "resets_at": resets}}}

    def test_the_limits_are_read_from_what_the_agents_write(self):
        def got(agent, *rows):
            with tempfile.TemporaryDirectory() as temp:
                folder = Path(temp) / ".codex/sessions/2026"
                folder.mkdir(parents=True)
                (Path(temp) / "out.txt").write_text("".join("1.0\t%s\n" % json.dumps(r) for r in rows if agent == "claude") + "1.0\t{cut",
                                                    encoding="utf-8")
                (folder / "a.jsonl").write_text("".join(json.dumps({"payload": r}) + "\n" for r in rows if agent == "codex") + "{cut",
                                                encoding="utf-8")
                return BENCH["bench_agents"].limits(agent, Path(temp) / "out.txt", Path(temp))
        self.assertEqual(got("claude", self.CLAUDE_USED), (
            {"five_hour": {"percent": 6.0, "resets": 5000}, "week": {"percent": 1.0, "resets": 9000}}, False))
        self.assertEqual(got("codex", self.codex_used(2.0), self.codex_used(3.0), {"type": "token_count", "rate_limits": {"primary": None}}), (
            {"five_hour": {"percent": 3.0, "resets": 5000}, "week": {"percent": 28.0, "resets": 5000}}, False))
        well = {"type": "assistant", "message": {"content": []}}
        for agent, rows, cut in (
                ("claude", self.CLAUDE_CUT, True), ("claude", self.CLAUDE_CUT[:1], True), ("claude", self.CLAUDE_CUT[:1] + [well], False),
                ("claude", self.CLAUDE_CUT[:1] + [{"type": "result", "is_error": False}], False),
                ("claude", [{"type": "result", "is_error": True, "api_error_status": 529}], False),  # an overloaded server is no limit
                ("claude", [{"type": "result", "is_error": False, "result": "You've hit your usage limit"}], False),  # words of the agent
                ("codex", [self.CODEX_CUT], True), ("codex", [self.CODEX_CUT, {"type": "task_complete", "error": None}], False),
                ("codex", [{"type": "task_complete", "error": {"codex_error_info": {"response_too_many_failed_attempts": {"http_status_code": 429}}}}], True),
                ("codex", [{"type": "task_complete", "error": {"codex_error_info": {"response_too_many_failed_attempts": {"http_status_code": 503}}}}], False),
                ("codex", [{"type": "task_complete", "error": {"message": "You've hit your usage limit", "codex_error_info": "other"}}], False),
                ("codex", [], False), ("claude", [], False)):
            self.assertEqual(got(agent, *rows), ({}, cut), rows)

    def log(self, *rows):
        return "".join(json.dumps({"payload": p}) + "\n" for p in [*self.OFFER, *rows])

    def test_no_session_starts_near_a_limit(self):
        soon, past = time.time() + 3600, time.time() - 1
        for first, second, resets, pauses in ((84.9, 89.9, soon, None), (85, 0, soon, "five-hour"), (0, 90, soon, "weekly"),
                                              (100, 100, past, None), (100, 0, None, "unknown time")):
            with tempfile.TemporaryDirectory() as temp, self.fake_session(
                    lambda number: self.log(self.codex_used(first, second, resets))) as started:
                out = Path(temp)
                for name in "ab":
                    (out / "runs" / name / "work/repo").mkdir(parents=True)
                self.assertEqual(BENCH["launch"](out, "codex", out / "runs/a", Path("wheel"), "hello")["limits"]["week"]["percent"], second)
                with self.assertRaises(SystemExit) if pauses else contextlib.nullcontext() as stop:
                    BENCH["launch"](out, "claude", out / "runs/b", Path("wheel"), "hello")  # also for the other agent
                if pauses:
                    self.assertRegex(str(stop.exception), "PAUSED: codex .*" + pauses)
                    self.assertEqual([p.name for p in (out / "runs/b").iterdir()], ["work"])  # it has not begun
                    with self.assertRaises(SystemExit):
                        bench_compare.execute(out, [])
                self.assertEqual(started, ["codex"] if pauses else ["codex", "claude"])
        with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: self.log()), contextlib.redirect_stderr(io.StringIO()) as said:
            (Path(temp) / "runs/a/work/repo").mkdir(parents=True)
            BENCH["launch"](Path(temp), "codex", Path(temp) / "runs/a", Path("wheel"), "hello")
            self.assertIn("codex did not say how much of its limits is used", said.getvalue())
            self.assertFalse((Path(temp) / "limits.json").exists())

    def test_the_deletion_never_follows_a_link(self):
        if not hasattr(os, "symlink") or os.name == "nt":
            self.skipTest("needs links")
        run = BENCH["launch"].__globals__
        with tempfile.TemporaryDirectory() as temp:
            outside = Path(temp) / "outside"
            (outside / "inner").mkdir(parents=True)
            (outside / "inner/file").write_text("x", encoding="utf-8")
            outside.chmod(0o500)
            (outside / "inner").chmod(0o500)

            def untouched():
                self.assertEqual([oct(p.stat().st_mode & 0o777) for p in (outside, outside / "inner")], ["0o500", "0o500"])
                self.assertTrue((outside / "inner/file").is_file())
            home = Path(temp) / "home"
            home.symlink_to(outside)
            with mock.patch.object(run["os"], "unlink", side_effect=OSError):  # it cannot be deleted: still nothing behind it changes
                self.assertFalse(run["remove"](home))
            untouched()
            self.assertTrue(run["remove"](home))
            untouched()
            home.mkdir()
            (home / "link").symlink_to(outside)
            (home / "locked").mkdir()
            (home / "locked/file").write_text("x", encoding="utf-8")
            (home / "locked").chmod(0)
            self.assertTrue(run["remove"](home))
            untouched()
            (outside / "inner").chmod(0o700)
            outside.chmod(0o700)

    def test_an_interrupt_while_the_logs_are_read_keeps_the_record(self):
        for error in (KeyboardInterrupt, SystemExit):
            with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: ""), mock.patch.object(
                    BENCH["bench_agents"], "foreign_tools", side_effect=error):
                folder = Path(temp) / "runs/a"
                (folder / "work/repo").mkdir(parents=True)
                with self.assertRaises(error):
                    BENCH["launch"](Path(temp), "codex", folder, Path("wheel"), "hello")
                meta = json.loads((folder / "log/run.json").read_text(encoding="utf-8"))
                self.assertEqual((meta["interrupted"], meta["foreign_tools"]["offered"]),
                                 (True, ["unknown: %s while reading the logs" % error.__name__]))
                self.assertFalse((folder / "home").exists())
                self.assertFalse((Path(temp) / "stopped.json").exists())

    def test_nothing_outside_the_sandbox_follows_a_link(self):
        with tempfile.TemporaryDirectory() as temp:
            secret, repo = Path(temp) / "secret", Path(temp) / "repo"
            (repo / "folder").mkdir(parents=True)
            secret.write_text("private", encoding="utf-8")
            (repo / "folder/plain.md").write_text("text", encoding="utf-8")
            try:
                (repo / "link.md").symlink_to(secret)
                (repo / "all").symlink_to(temp, target_is_directory=True)
            except OSError:
                self.skipTest("no links here")
            BENCH["plain_copy"](repo, Path(temp) / "copy")
            self.assertEqual([p.name for p in sorted((Path(temp) / "copy").rglob("*"))], ["folder", "plain.md"])
            self.assertEqual(BENCH["regular"](repo / "folder/plain.md"), "text")
            if hasattr(os, "O_NOFOLLOW"):
                self.assertEqual(BENCH["regular"](repo / "link.md"), "")

    def test_a_sign_in_never_holds_the_part_that_renews_it(self):
        box, later = BENCH["bench_box"], time.time() + 9000
        part = base64.urlsafe_b64encode(json.dumps({"exp": later}).encode()).decode().rstrip("=")
        files = {"claude": (".claude/.credentials.json", {"claudeAiOauth": {"accessToken": "a", "refreshToken": "RENEW",
                                                                            "expiresAt": later * 1000}, "mcpOAuth": "FOREVER"}),
                 "codex": (".codex/auth.json", {"auth_mode": "chatgpt", "OPENAI_API_KEY": "FOREVER", "last_refresh": "2026-12-31",
                                                "other": "FOREVER", "tokens": {"access_token": "x.%s.y" % part, "more": "FOREVER",
                                                                               "refresh_token": "RENEW"}})}
        with tempfile.TemporaryDirectory() as temp:
            for agent, (name, data) in files.items():
                (Path(temp) / name).parent.mkdir()
                (Path(temp) / name).write_text(json.dumps(data), encoding="utf-8")
                self.assertIsNone(re.search("RENEW|FOREVER", box.sign_in(agent, temp)[1]))
            (Path(temp) / ".codex/auth.json").write_text(json.dumps({"auth_mode": "apikey", "OPENAI_API_KEY": "FOREVER"}),
                                                         encoding="utf-8")
            with self.assertRaises(SystemExit):
                box.sign_in("codex", temp)
            with self.assertRaises(SystemExit):
                box.sign_in("another", temp)

    def test_the_plan_is_fixed_and_balanced(self):
        jobs = bench_compare.plan()
        self.assertEqual(jobs, bench_compare.plan())
        self.assertNotEqual(jobs, bench_compare.plan(1))
        self.assertEqual((len(jobs), len({j["id"] for j in jobs})), (96, 96))
        blocks = [jobs[i:i + 4] for i in range(0, 96, 4)]
        for block in blocks:
            self.assertEqual(len({(j["scenario"], j["agent"]) for j in block}), 1)
            self.assertEqual({j["condition"] for j in block}, {"v130", "v140", "v150", "notes"})
        self.assertEqual({(b[0]["scenario"], b[0]["agent"]) for b in blocks}, {(s, a) for s in bench_compare.SCENARIOS for a in ("claude", "codex")})
        self.assertGreater(len({tuple(j["condition"] for j in b) for b in blocks}), 10)
        self.assertEqual([j["agent"] for j in bench_compare.trial()], ["claude", "codex"])
        self.assertFalse({j["id"] for j in bench_compare.trial()} & {j["id"] for j in jobs})

    def test_no_agent_starts_without_a_release_a_final_version_and_a_freeze(self):
        final = {name: {k: v for k, v in row.items() if k != "placeholder"} for name, row in bench_compare.bench_scenarios.EVERY.items()}
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(bench_compare, "execute", side_effect=AssertionError("an agent would start")):
            for action in ("trial", "run"):
                for options, versions, frozen, said in (([], final, True, "without the release"), (["--i-have-approval"], {**final, "v150": {"placeholder": True}}, True, "not final"),
                                                        (["--i-have-approval"], final, False, "before the freeze"),
                                                        (["--i-have-approval"], final, None, "not the last freeze")):
                    with contextlib.redirect_stderr(io.StringIO()) as text, mock.patch.object(bench_compare.bench_scenarios, "EVERY", versions), \
                            mock.patch.object(bench, "frozen", lambda final=False, frozen=frozen: not final if frozen is None else frozen), self.assertRaises(SystemExit):
                        bench_compare.main([action, "--out", temp, *options])
                    self.assertIn(said, text.getvalue())
            jobs = bench_compare.plan()
            (Path(temp) / "plan.json").write_text(json.dumps(jobs[4:] + jobs[:4]), encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as text, mock.patch.object(bench_compare.bench_scenarios, "EVERY", final), \
                    mock.patch.object(bench, "frozen", lambda final=False: True), self.assertRaises(SystemExit):
                bench_compare.main(["run", "--out", temp, "--i-have-approval"])
            self.assertIn("not the plan", text.getvalue())

    @contextlib.contextmanager
    def runner(self, out):
        """``execute`` without a sandbox: the preparation and the grading are replaced, the start of an agent is a fake."""
        def begin(source, folder):
            BENCH["fresh"](folder)
            (folder / "work/repo").mkdir(parents=True)

        def grade(scenario, agent, folder, source):
            meta = json.loads((folder / "log/run.json").read_text(encoding="utf-8"))
            return {"success": True, "called": meta["foreign_tools"]["called"], "program": meta["program"]}
        with mock.patch.multiple(bench_compare, prepare=mock.DEFAULT, prepared=mock.DEFAULT), mock.patch.object(
                bench_compare.bench_scenarios, "wheel_of", lambda *_: Path("wheel")), mock.patch.multiple(
                bench, start_from=begin, grade=grade, tools_before=mock.DEFAULT, version_before=mock.DEFAULT) as checked, contextlib.redirect_stdout(io.StringIO()):
            yield checked

    JOBS = [bench_compare.job(1, "codex", condition) for condition in ("v130", "v140", "notes")]
    META = [{"type": "session_meta", "payload": {"cli_version": "0.180.0"}}, {"type": "turn_context", "payload": {"model": "gpt-6.3-astra"}}]

    def test_nothing_starts_after_a_session_with_another_tool_model_or_version(self):
        mail = [{"payload": {"type": "item_completed", "item": {"type": "McpToolCall", "server": "mail"}}}]
        for rows, called, said in ((mail, ["McpToolCall:mail"], "called ['McpToolCall:mail']"),
                                   ([{"type": "turn_context", "payload": {"model": "another"}}], [], "another"),
                                   ([{"type": "session_meta", "payload": {"cli_version": "0.181.0"}}], [], "0.181.0")):
            def text(number):
                return self.log() + "".join(json.dumps(r) + "\n" for r in self.META + (rows if number == 2 else []))
            with tempfile.TemporaryDirectory() as temp, self.fake_session(text) as started, self.runner(Path(temp)) as checked, contextlib.redirect_stderr(
                    io.StringIO()) as told:
                out = Path(temp)
                for _ in range(2):  # the same after a restart
                    with self.assertRaises(SystemExit) as stop:
                        bench_compare.execute(out, self.JOBS)
                    self.assertIn("STOPPED", str(stop.exception))
                self.assertIn(said, told.getvalue())
                names = [out / "runs" / j["id"] for j in self.JOBS]
                self.assertEqual((len(started), BENCH["saved"](names[1])["called"], BENCH["saved"](names[2])), (2, called, None))
                self.assertEqual((checked["tools_before"].call_count, checked["version_before"].call_count), (1, 2))  # never after the stop
                with self.assertRaises(SystemExit):
                    BENCH["launch"](out, "codex", out / "runs/d", Path("wheel"), "hello")

    def test_a_session_cut_off_by_a_limit_is_repeated_once(self):
        name = self.JOBS[0]["id"]
        for cuts, runs, listed in (([1], 2, ["not used"]), ([1, 2], 2, ["not used", "counts"]), ([], 1, [])):
            with tempfile.TemporaryDirectory() as temp, self.fake_session(
                    lambda number: self.log(*[self.CODEX_CUT] if number in cuts else [])) as started, self.runner(Path(temp)), mock.patch.object(
                    BENCH["bench_agents"], "never_started", lambda *_: None):
                out = Path(temp)
                if cuts:
                    with self.assertRaises(SystemExit) as stop:
                        bench_compare.execute(out, self.JOBS[:1])
                    self.assertIn("cut off by a limit", str(stop.exception))
                    self.assertIsNone(BENCH["saved"](out / "runs" / name))
                bench_compare.execute(out, self.JOBS[:1])
                self.assertTrue(BENCH["saved"](out / "runs" / name)["success"])
                self.assertEqual(len(started), runs)
                self.assertEqual((out / "runs" / (name + "-replaced-1") / "log/run.json").is_file(), bool(cuts))
                self.assertFalse(list(out.glob("runs/*/home")))
                rows = json.loads((out / "cut-off.json").read_text(encoding="utf-8")) if cuts else []
                self.assertEqual([(r["session"], r["result"]) for r in rows], [(name + "/log", r) for r in listed])

    def test_a_change_is_seen_in_every_folder_but_not_in_environments(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            for name in ("repo/app.py", "repo/deep/er/part.py", "earlier/app.py", "venv/pyvenv.cfg", "venv/lib/x.py", "repo/.git/hook.py", "repo/notes.md"):
                (work / name).parent.mkdir(parents=True, exist_ok=True)
                (work / name).write_text("1", encoding="utf-8")
            first = BENCH["python_files"](work)
            self.assertEqual({n.replace(os.sep, "/") for n in first}, {"repo/app.py", "repo/deep/er/part.py", "earlier/app.py"})
            for name, seen in (("repo/deep/er/part.py", True), ("earlier/app.py", True), ("repo/new/a.py", True), ("repo/notes.md", False), ("venv/lib/x.py", False)):
                (work / name).parent.mkdir(exist_ok=True)
                (work / name).write_text(name, encoding="utf-8")
                self.assertEqual(BENCH["python_files"](work) != first, seen, name)
                first = BENCH["python_files"](work)

    def test_the_tokens_before_the_first_change_come_from_the_single_answers(self):
        agents = BENCH["bench_agents"]
        with tempfile.TemporaryDirectory() as temp:
            out, home = Path(temp) / "out.txt", Path(temp)

            def message(ident, new, model="claude-opus-5-6"):
                return {"type": "assistant", "message": {"id": ident, "model": model, "content": [], "usage": {
                    "input_tokens": 1, "cache_creation_input_tokens": new, "cache_read_input_tokens": 50, "output_tokens": 1}}}
            rows = [(1, {"type": "system", "subtype": "init", "claude_code_version": "2.1.358"}), (2, message("a", 9)), (3, message("a", 9)), (5, message("b", 19)),
                    (6, {"type": "assistant", "message": {"id": "c", "model": "<synthetic>", "content": []}})]
            out.write_text("".join("%d\t%s\n" % (t, json.dumps(r)) for t, r in rows), encoding="utf-8")
            got = agents.answers("claude", out, home)
            self.assertEqual(got, [[2, 10, 50, None], [5, 20, 50, None]])  # one answer has several lines
            self.assertEqual(agents.tokens("claude", got, until=4), {"new_input": 10, "cached_input": 50, "output": None})
            self.assertEqual(agents.tokens("claude", got, {"output": 7}), {"new_input": 30, "cached_input": 100, "output": 7})
            self.assertEqual(agents.program("claude", out, home), agents.PROGRAMS["claude"])
            (home / ".codex/sessions/2026").mkdir(parents=True)
            used = {"input_tokens": 60, "cached_input_tokens": 50, "output_tokens": 3}
            rows = self.META + [{"type": "token_usage_record", "timestamp": "1970-01-01T00:00:0%d.500Z" % s, "payload": {"model": "gpt-6.3-astra", "usage": used}} for s in (2, 5)]
            (home / ".codex/sessions/2026/a.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            got = agents.answers("codex", out, home)
            self.assertEqual(got, [[2.5, 10, 50, 3], [5.5, 10, 50, 3]])
            self.assertEqual(agents.tokens("codex", got, until=4), {"new_input": 10, "cached_input": 50, "output": 3})
            self.assertEqual(agents.program("codex", out, home), agents.PROGRAMS["codex"])
            self.assertEqual(agents.tokens("codex", []), {"new_input": None, "cached_input": None, "output": None})  # not told is never 0
            self.assertIsNone(agents.program("codex", out, home / "nothing"))
        for command, asked in (("lliki --version", True), ("/tmp/work/venv/bin/lliki --version", True), ("lliki task verify status", False), ("git --version", False)):
            self.assertEqual(bool(agents.VERSION.search(command)), asked)

    def test_the_protocol_says_what_the_files_say(self):
        text = (HERE / "PROTOCOL.md").read_text(encoding="utf-8")
        reports = json.loads((HERE / "examples/reports.json").read_text(encoding="utf-8"))
        self.assertEqual({r["truth"] for r in reports if "truth" in r}, {"passed", "failed", "skipped", "not run", "unknown"})
        self.assertTrue("holds %d reports" % len(reports) in text, "holds %d reports" % len(reports))
        for name, row in bench_compare.bench_scenarios.EVERY.items():
            self.assertTrue("| `%s` |" % name in text, "| `%s` |" % name)
            for key in ("commit", "wheel_sha256"):
                self.assertTrue(row.get(key, "") in text, row.get(key, ""))
        self.assertEqual("placeholder" in text, any(r.get("placeholder") for r in bench_compare.bench_scenarios.EVERY.values()))
        for scenario in bench_compare.SCENARIOS.values():
            self.assertTrue(re.search(r"\| %d \| `%s` \| [^|]+ \| %s" % (scenario["id"], scenario["task"], re.escape(scenario["expectation"])), text), scenario["id"])
        for agent, row in BENCH["bench_agents"].PROGRAMS.items():
            for word in (row["version"], *row["models"]):
                self.assertTrue(word in text, word)
        blocks, half = len(bench_compare.plan()) // 4, len(bench_compare.plan()) // 8
        self.assertEqual(half, 12)
        given = {c: ", ".join(str(j["scenario"]) for j in sorted(bench_compare.difficulty(), key=lambda j: j["scenario"]) if (j["agent"], j["condition"]) == ("claude", c))
                 for c in ("v130", "notes")}
        for words in ("Claude Code gets `v130` and Codex `notes` in scenarios " + given["v130"], "Claude Code gets `notes` and Codex `v130` in scenarios " + given["notes"]):
            self.assertTrue(words in " ".join(text.split()), words)
        words = "about %.0f to %.0f%% of the weighted tokens of a whole session, or an extra cost of about %.0f to %.0f%%" % tuple(
            bench_analysis.smallest(spread, blocks)[side] for side in (0, 1) for spread in bench_analysis.SPREAD)
        self.assertTrue(words in text, words)
        self.assertTrue("**%d other comparisons are plain numbers" % (bench_analysis.COMPARISONS - 1) in text)
        self.assertTrue("new input counts %s, cached input %s, output %s." % tuple(bench_analysis.WEIGHTS.values()) in text)
        self.assertEqual(len(bench_analysis.OTHER_WEIGHTS), 5)
        for words in (bench_analysis.CHANGED, bench_analysis.SEEN, bench_analysis.WRITTEN, bench_analysis.HOOK):
            self.assertTrue(words in " ".join(text.split()), words)

    def test_a_number_that_the_agent_did_not_tell_stays_unknown(self):
        agents, none = BENCH["bench_agents"], None
        full = {"claude": {"input_tokens": 1, "cache_creation_input_tokens": 9, "cache_read_input_tokens": 50},
                "codex": {"input_tokens": 60, "cached_input_tokens": 50, "output_tokens": 3}}
        for agent, gone, left in (("claude", (), [10, 50, none]), ("claude", ("input_tokens",), [none, 50, none]), ("claude", ("cache_creation_input_tokens",), [none, 50, none]),
                                  ("claude", ("cache_read_input_tokens",), [10, none, none]), ("claude", tuple(full["claude"]), [none] * 3),
                                  ("codex", (), [10, 50, 3]), ("codex", ("input_tokens",), [none, 50, 3]), ("codex", ("cached_input_tokens",), [none, none, 3]),
                                  ("codex", ("output_tokens",), [10, 50, none]), ("codex", tuple(full["codex"]), [none] * 3)):
            with self.subTest(agent=agent, gone=gone), tempfile.TemporaryDirectory() as temp:
                out, home = Path(temp) / "out.txt", Path(temp)
                used = [full[agent], {k: v for k, v in full[agent].items() if k not in gone}]
                rows = [{"type": "assistant", "message": {"id": str(n), "usage": u}} for n, u in enumerate(used)] if agent == "claude" else []
                out.write_text("".join("%d\t%s\n" % (n + 1, json.dumps(r)) for n, r in enumerate(rows)), encoding="utf-8")
                (home / ".codex/sessions").mkdir(parents=True)
                (home / ".codex/sessions/a.jsonl").write_text("".join(json.dumps(
                    {"type": "token_usage_record", "timestamp": "1970-01-01T00:00:0%dZ" % (n + 1), "payload": {"usage": u}}) + "\n" for n, u in enumerate(used)), encoding="utf-8")
                got = agents.answers(agent, out, home)
                self.assertEqual(got[1][1:], left)
                names = ("new_input", "cached_input", "output")
                first = got[0][1:]
                self.assertEqual(agents.tokens(agent, got), dict(zip(names, [none if b is none else a + b for a, b in zip(first, left)])))  # one unknown makes the sum unknown
                self.assertEqual(agents.tokens(agent, got, until=1.5), dict(zip(names, first)))  # before that answer, all is known
        self.assertEqual(agents.tokens("claude", [[1, 2, 3, none]], {"output": none})["output"], none)

    def test_a_grade_is_saved_whole_or_not_at_all(self):
        name = self.JOBS[0]["id"]
        with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: self.log()) as started, self.runner(Path(temp)):
            out = Path(temp)
            folder = out / "runs" / name
            with mock.patch.object(BENCH["os"], "replace", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                bench_compare.execute(out, self.JOBS[:1])
            self.assertIsNone(BENCH["saved"](folder))
            for text in ('{"success": tr', "", "[]"):
                (folder / "grade.json").write_text(text, encoding="utf-8")
                self.assertIsNone(BENCH["saved"](folder))
            bench_compare.execute(out, self.JOBS[:1])
            self.assertTrue(BENCH["saved"](folder)["success"])
            self.assertEqual((len(started), len(list(out.glob("runs/*-replaced-*")))), (2, 1))

    def test_no_session_is_added_after_a_look(self):
        with tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: self.log()) as started, self.runner(Path(temp)):
            out, jobs = Path(temp), bench_compare.plan()
            (out / "plan.json").write_text(json.dumps(jobs), encoding="utf-8")
            bench_compare.execute(out, jobs[:1])
            with mock.patch.object(bench_compare.bench_analysis, "results", lambda *_: ([], {})), mock.patch.object(bench, "saved", lambda _: None):
                with self.assertRaises(SystemExit):
                    bench_compare.analyse(out)
                self.assertFalse((out / "continuity.json").exists())  # nothing was shown
                bench_compare.analyse(out, stopped_early=True)
            with self.assertRaises(SystemExit) as stop:
                bench_compare.execute(out, jobs)
            self.assertIn("have been analysed", str(stop.exception))
            self.assertEqual(len(started), 1)

    def test_the_difficulty_trial_is_balanced_and_compares_nothing(self):
        jobs = bench_compare.difficulty()
        self.assertEqual((len(jobs), len({j["id"] for j in jobs}), jobs), (24, 24, bench_compare.difficulty()))
        for scenario in bench_compare.SCENARIOS:
            mine = [j for j in jobs if j["scenario"] == scenario]
            self.assertEqual(({j["agent"] for j in mine}, {j["condition"] for j in mine}), ({"claude", "codex"}, {"v130", "notes"}))
        for agent in ("claude", "codex"):
            self.assertEqual(sorted(j["condition"] for j in jobs if j["agent"] == agent), ["notes"] * 6 + ["v130"] * 6)
        for right, answer in ((24, "too easy"), (23, "too easy"), (22, "neither"), (3, "neither"), (2, "too hard"), (0, "too hard")):
            found = bench_compare.level([{**j, "success": n < right, "program": None} for n, j in enumerate(jobs)])
            self.assertTrue(found["answer"].startswith(answer), (right, found))
            self.assertEqual(set(found), {"right", "of", "answer", "both failed", "both passed"})  # no condition, no agent
        for rows in (jobs[:23], [None] * 24):
            with self.assertRaises(SystemExit):
                bench_compare.level([j and {**j, "success": True, "program": None} for j in rows])

    def test_the_difficulty_trial_never_gets_into_the_comparison(self):
        final = {name: {k: v for k, v in row.items() if k != "placeholder"} for name, row in bench_compare.bench_scenarios.EVERY.items()}

        def main(*words, last=False, versions=final):
            with contextlib.redirect_stderr(io.StringIO()) as text, contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
                    bench_compare.bench_scenarios, "EVERY", versions), mock.patch.object(bench, "frozen", lambda final=False: last or not final):
                try:
                    bench_compare.main(list(words))
                except SystemExit as stop:
                    return text.getvalue() + str(stop)
            return ""
        done = []

        def execute(out, jobs):
            done.append({j["id"] for j in jobs})
            for j in jobs:
                (out / "runs" / j["id"]).mkdir(parents=True, exist_ok=True)
                bench.save(out / "runs" / j["id"], {**j, "success": True, "program": None})
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(bench_compare, "execute", execute):
            apart, own = str(Path(temp) / "apart"), str(Path(temp) / "own")
            yes = "--i-have-approval"
            self.assertIn("nobody knows how much", main("difficulty", "--out", str(Path(temp) / "new"), yes))
            self.assertIn("without the release", main("difficulty", "--out", apart))
            self.assertIn("--out is needed", main("difficulty", yes))
            self.assertIn("last freeze is done", main("difficulty", "--out", apart, yes, last=True))
            self.assertIn("not final", main("difficulty", "--out", apart, yes, versions={"v150": {"placeholder": True}}))
            self.assertEqual(done, [])
            self.assertEqual(main("plan", "--out", own), "")
            self.assertIn("folder of its own", main("difficulty", "--out", own, yes, "--limits-checked"))
            self.assertEqual(main("difficulty", "--out", apart, yes, "--limits-checked"), "")
            self.assertEqual(main("difficulty", "--out", apart, yes, "--limits-checked"), "")  # its own sessions are no obstacle
            done.pop()
            self.assertEqual(done, [{j["id"] for j in bench_compare.difficulty()}])
            self.assertEqual(json.loads((Path(apart) / "difficulty-result.json").read_text(encoding="utf-8"))["right"], 24)
            for action in ("plan", "trial", "run", "analyse", "rehearse"):
                self.assertIn("folder of the difficulty trial", main(action, "--out", apart, yes, last=True), action)
            # a folder that somebody copies and renames is found by what the grade says
            jobs = bench_compare.plan()
            name = jobs[0]["id"]
            shutil.copytree(str(Path(apart) / "runs" / bench_compare.difficulty()[0]["id"]), str(Path(own) / "runs" / name))
            self.assertIn("belong to other sessions: " + name, main("analyse", "--stopped-early", "--out", own))
            self.assertFalse((Path(own) / "continuity.json").exists())
        self.assertFalse({j["id"] for j in bench_compare.difficulty()} & {j["id"] for j in bench_compare.plan() + bench_compare.trial()})

    def test_a_copied_marker_does_not_open_the_folder_of_the_comparison(self):
        marker = json.dumps(bench_compare.difficulty())
        for name in ("plan.json", "continuity.json", "runs/%s/grade.json" % bench_compare.plan()[0]["id"], "runs/%s/grade.json" % bench_compare.trial()[0]["id"],
                     "runs/%s-replaced-1/log" % bench_compare.plan()[0]["id"]):
            with self.subTest(name), tempfile.TemporaryDirectory() as temp, mock.patch.object(bench_compare, "execute", side_effect=AssertionError("it would start")):
                out = Path(temp)
                (out / name).parent.mkdir(parents=True, exist_ok=True)
                (out / name).write_text("{}", encoding="utf-8")
                (out / bench_compare.DIFFICULTY).write_text(marker, encoding="utf-8")
                with self.assertRaises(SystemExit) as stop:
                    bench_compare.try_difficulty(out)
                self.assertIn("folder of its own", str(stop.exception))
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(bench_compare, "execute", side_effect=RuntimeError("it goes on")):
            out = Path(temp)
            (out / "runs" / (bench_compare.difficulty()[0]["id"] + "-replaced-1")).mkdir(parents=True)
            (out / bench_compare.DIFFICULTY).write_text(marker, encoding="utf-8")
            with self.assertRaises(RuntimeError):  # a real one continues, also after a repeated session
                bench_compare.try_difficulty(out)

    def test_the_pause_sees_the_sessions_of_an_earlier_folder(self):
        soon, past = time.time() + 3600, time.time() - 1

        def told(five, week=0, resets=soon):
            return {"five_hour": {"percent": five, "resets": resets}, "week": {"percent": week, "resets": resets}}
        for claude, codex, said in ((told(10), told(84), None), (told(10), told(86), "PAUSED: codex"), (told(10), told(1, 91), "PAUSED: codex"), (told(99), told(1), "PAUSED: claude"),
                                    (told(10), told(99, 99, past), None),  # reset since then
                                    (told(10), {}, "nobody knows .*codex"), (told(10), {"week": told(1)["week"]}, "nobody knows .*codex")):
            with self.subTest(claude=claude, codex=codex), tempfile.TemporaryDirectory() as temp, self.fake_session(lambda number: self.log()) as started, self.runner(Path(temp)):
                earlier, out = Path(temp) / "earlier", Path(temp) / "out"
                earlier.mkdir()
                out.mkdir()
                (earlier / "limits.json").write_text(json.dumps({"claude": claude, "codex": codex}), encoding="utf-8")
                jobs = [bench_compare.job(1, agent, "notes") for agent in ("codex", "claude")]

                def begin(jobs=jobs[:1], **more):
                    bench_compare.know_limits(out, [*jobs, bench_compare.job(2, "claude", "notes")], **more)
                    bench_compare.execute(out, jobs)
                with self.assertRaisesRegex(SystemExit, "nobody knows .*claude, codex"):
                    begin()  # nothing is known without the other folder
                if said:
                    for _ in range(2):  # the folder is remembered
                        with self.assertRaisesRegex(SystemExit, said):
                            begin(others=[earlier])
                    if said.startswith("PAUSED"):  # the word of a person does not overrule a number
                        with self.assertRaisesRegex(SystemExit, said):
                            begin(checked=True)
                    self.assertEqual(started, [])
                else:
                    begin(others=[earlier])
                    self.assertEqual(started, ["codex"])
                    (earlier / "limits.json").write_text(json.dumps({"claude": claude, "codex": told(90)}), encoding="utf-8")
                    with self.assertRaisesRegex(SystemExit, "PAUSED: codex"):  # also read again before the next session, without the option
                        bench_compare.execute(out, jobs)
        with tempfile.TemporaryDirectory() as temp:
            jobs = [bench_compare.job(1, "codex", "notes")]
            bench_compare.know_limits(Path(temp), jobs, checked=True)
            with self.assertRaisesRegex(SystemExit, "no agent reported"):
                bench_compare.know_limits(Path(temp), jobs, others=[Path(temp) / "empty"], checked=True)
            (Path(temp) / "runs" / jobs[0]["id"]).mkdir(parents=True)
            bench.save(Path(temp) / "runs" / jobs[0]["id"], {"success": True})
            bench_compare.know_limits(Path(temp), jobs)  # nothing is left to start

    def test_only_the_last_freeze_is_final(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(BENCH, HERE=Path(temp)):
            (Path(temp) / "a.md").write_text("1", encoding="utf-8")
            for action, state in (("freeze", (True, False)), ("final", (True, True)), ("freeze", (True, False))):
                bench.main([action])
                self.assertEqual((bench.frozen(), bench.frozen(final=True)), state)
            bench.main(["final"])
            (Path(temp) / "a.md").write_text("2", encoding="utf-8")
            self.assertEqual((bench.frozen(), bench.frozen(final=True)), (False, False))

    def test_transcripts_of_both_agents_are_counted(self):
        claude = [{"type": "assistant", "message": {"content": [
                      {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "lliki check"}}]}},
                  {"type": "user", "message": {"content": [
                      {"type": "tool_result", "tool_use_id": "a", "is_error": True, "content": "1234"}]}},
                  {"type": "result", "usage": {"output_tokens": 9}}]
        item = {"id": "a", "type": "command_execution", "command": "bash -lc 'lliki check'"}
        codex = [{"type": "item.started", "item": item},
                 {"type": "item.completed", "item": {**item, "exit_code": 2, "aggregated_output": "1234"}},
                 {"type": "turn.completed", "usage": {"output_tokens": 9}}]
        for agent, events in (("claude", claude), ("codex", codex)):
            with tempfile.TemporaryDirectory() as temp:
                text = "".join("%d\t%s\n" % (i, json.dumps(e)) for i, e in enumerate(events))
                (Path(temp) / "out.txt").write_text(text, encoding="utf-8")
                got = BENCH["bench_agents"].numbers(agent, Path(temp) / "out.txt")[0]
            self.assertEqual((got["usage"]["output"], got["failed_commands"], got["bytes_read"], got["lliki_calls"],
                              got["lliki_seconds"]), (9, 1, 4, 1, 1), agent)


if __name__ == "__main__":
    unittest.main()
