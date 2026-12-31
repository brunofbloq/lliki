"""Recorded checks (DEC-058): what is watched, when a result stops counting, and
that nothing runs a stored command except ``verify run`` and ``verify rerun``."""
from __future__ import annotations

import io
import json
import os
import runpy
import sqlite3
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import localstate, verify, verifyhook

from wp03_support import IsolatedHome, git, run

PY = sys.executable
TEST = '''import sys, unittest
sys.path.insert(0, "src")
import mod

class T(unittest.TestCase):
    def test_value(self):
        self.assertEqual(mod.value(), 1)
'''


class _TTY(io.StringIO):
    """A terminal stream for the questions of ``verify``; empty input is the default answer."""

    def isatty(self) -> bool:
        return True


class VerifyCase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        for name in ("PYTHONPYCACHEPREFIX", "PYTHONDONTWRITEBYTECODE"):  # restored by IsolatedHome
            os.environ.pop(name, None)
        self.write("src/mod.py", "def value():\n    return 1\n")
        self.write("src/other.py", "x = 1\n")
        self.write("tests/__init__.py", "")
        self.write("tests/test_mod.py", TEST)
        self.write(".gitignore", (self.root / ".gitignore").read_text(encoding="utf-8") + "\n__pycache__/\n*.log\n")
        self.lliki("task", "new", "Do it", "--title", "Do it")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def lliki(self, *argv, code=0):
        root = ["--root", str(self.root)]
        at = argv.index("--") if "--" in argv else len(argv)
        got, out, err = run(*argv[:at], *root, *argv[at:])
        self.assertEqual(got, code, out + err)
        self.err = err
        return out

    def record(self, *command, options=(), code=0):
        out = self.lliki("task", "verify", "run", "TASK-001", "--json", *options, "--", *command, code=code)
        return json.loads(out)

    def suite(self, **kwargs):
        return self.record(PY, "-m", "unittest", "tests.test_mod", **kwargs)

    def states(self):
        data = json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))
        return [check["state"] for check in data["checks"]]

    def stored(self):
        return localstate.read(self.root, verify.VERIFY, "TASK-001")["checks"]


class WatchedFilesTests(VerifyCase):
    def test_python_command_watches_only_the_files_it_read(self):
        data = self.suite()
        self.assertEqual(data["warnings"], [])
        self.assertEqual(sorted(self.stored()[0]["files"]), ["src/mod.py", "tests/__init__.py", "tests/test_mod.py"])

    def test_source_is_watched_when_python_loads_its_cache(self):
        self.suite()
        self.suite()  # the second run reads __pycache__/mod.*.pyc, not mod.py
        self.assertIn("src/mod.py", self.stored()[0]["files"])

    def test_source_is_watched_with_a_separate_cache_directory(self):
        with mock.patch.dict(os.environ, {"PYTHONPYCACHEPREFIX": str(self.root.parent / "cache")}):
            self.suite()
            if self.suite()["check"]["watched"] != "every file":  # Windows
                self.assertIn("src/mod.py", self.stored()[0]["files"])

    def test_child_python_process_is_followed(self):
        self.record(PY, "-c", "import subprocess, sys; subprocess.run([sys.executable, 'src/other.py'], check=True)")
        self.assertEqual(sorted(self.stored()[0]["files"]), ["src/other.py"])

    def test_child_that_cannot_be_followed_widens_to_every_file(self):
        for child in ("[sys.executable, '-I', 'src/other.py']", "[sys.executable, 'src/other.py'], env={**os.environ, 'PYTHONPATH': ''}"):
            with self.subTest(child=child):
                data = self.record(PY, "-c", f"import os, subprocess, sys; subprocess.run({child}, check=True)")
                self.assertEqual(data["check"]["watched"], "every file")
                self.assertIn("cannot watch", data["warnings"][0])

    def test_other_command_watches_every_file_but_not_task_bookkeeping(self):
        self.assertEqual(self.record("git", "--version")["check"]["watched"], "every file")
        self.lliki("task", "new", "More", "--title", "More")
        self.write("wiki/tasks/scratchpad.md", "changed\n")
        self.assertEqual(self.states(), ["valid"])
        self.write("src/new.py", "")
        self.assertEqual(self.states(), ["outdated"])

    def test_committing_keeps_every_file_result(self):
        self.write("src/other.py", "x = 2\n")
        self.write("src/new.py", "y = 1\n")
        self.record("git", "--version")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "same content")
        self.assertEqual(self.states(), ["valid"])

    def test_watch_directory_notices_new_files_and_replaces_every_file(self):
        self.record("git", "--version", options=("--watch", "src"))
        self.write("README.md", "unrelated\n")
        self.assertEqual(self.states(), ["valid"])
        self.write("src/new.py", "")
        self.assertEqual(self.states(), ["outdated"])

    def test_watch_must_be_an_existing_repository_path(self):
        for value in ("nope", "../outside", ".git/config"):
            self.lliki("task", "verify", "run", "TASK-001", "--watch", value, "--", "git", "--version", code=2)

    def test_file_the_command_wrote_is_not_an_input(self):
        self.record(PY, "-c", "open('out.txt', 'w').write('1'); open('out.txt').read(); open('src/other.py').read()")
        self.assertEqual(sorted(self.stored()[0]["files"]), ["src/other.py"])

    def test_tracked_file_rewritten_after_it_was_read_does_not_count(self):
        """The check validated the old content, not what it left behind."""
        for code in (
            "assert open('src/other.py').read() == 'x = 1\\n'; open('src/other.py', 'w').write('x = 2\\n')",
            "f = open('src/other.py', 'r+'); assert f.read() == 'x = 1\\n'; f.seek(0); f.write('x = 2\\n')",
        ):
            with self.subTest(code=code):
                self.write("src/other.py", "x = 1\n")
                data = self.record(PY, "-c", code)
                self.assertEqual(data["check"]["state"], "outdated")
                self.assertIn("src/other.py", data["warnings"][0])

    def test_tracked_file_rewritten_with_the_same_content_still_counts(self):
        self.write("src/other.py", "x = 5\n")  # an uncommitted edit is the starting point, not a change
        code = "data = open('src/other.py', 'rb').read(); open('src/other.py', 'wb').write(data)"
        self.assertEqual(self.record(PY, "-c", code)["check"]["state"], "valid")
        self.write("src/other.py", "x = 6\n")
        self.assertEqual(self.states(), ["outdated"])

    def database(self, *rows):
        connection = sqlite3.connect(str(self.root / "d.db"))
        with connection:
            connection.execute("create table if not exists t(a)")
            connection.executemany("insert into t values (?)", [(row,) for row in rows])
        connection.close()

    def test_sqlite_database_is_watched(self):
        self.database()
        for form in ("'d.db'", "'file:d.db?mode=ro', uri=True"):
            with self.subTest(form=form):
                code = f"import sqlite3; sqlite3.connect({form}).execute('select a from t').fetchall()"
                data = self.record(PY, "-c", code)
                self.assertEqual((data["warnings"], data["check"]["state"]), ([], "valid"))
                self.assertIn("d.db", self.stored()[-1]["files"])
                self.assertNotEqual(data["check"]["watched"], "every file")
                self.database(1)
                self.assertEqual(self.states()[-1], "outdated")

    def test_database_the_check_writes(self):
        self.database()
        code = "import sqlite3; c = sqlite3.connect('d.db'); c.execute('insert into t values (1)'); c.commit(); c.close()"
        os.utime(self.root / "d.db", (1, 1))
        self.assertEqual(self.record(PY, "-c", code)["check"]["state"], "valid")  # new and not tracked: its output
        self.assertNotIn("d.db", self.stored()[0]["files"])
        git(self.root, "add", "d.db")
        git(self.root, "commit", "-qm", "database")
        self.assertEqual(self.record(PY, "-c", code)["check"]["state"], "outdated")

    def test_compiled_module_widens_to_every_file(self):
        """The import event of a module in machine code, raised here without building one."""
        event = "import sys; sys.audit('import', {!r}, {!r}, None, None, None)"
        outside = str(self.root.parent / "site" / "{}.so")
        for name, wide in (("pcbnew", True), ("lxml.etree", True), ("numpy._core.umath", False), ("ab12__mypyc", False)):
            with self.subTest(name=name):
                data = self.record(PY, "-c", event.format(name, outside.format(name)))
                self.assertEqual(data["check"]["watched"] == "every file", wide)
                if wide:
                    self.assertIn(f"it loaded {name.split('.')[0]}, compiled code", data["warnings"][0])
        self.write("README.md", "changed\n")
        self.assertEqual(self.states(), ["outdated", "outdated", "valid", "valid"])

    def test_compiled_module_with_named_files_stays_narrow(self):
        code = "import sys; sys.audit('import', 'pcbnew', '/x/pcbnew.so', None, None, None)"
        self.record(PY, "-c", code, options=("--watch", "src/other.py"))
        self.write("README.md", "changed\n")
        self.assertEqual(self.states(), ["valid"])
        self.write("src/other.py", "x = 2\n")
        self.assertEqual(self.states(), ["outdated"])

    def test_library_loaded_with_ctypes(self):
        for name, wide in (("libexample.so.1", True), ("libc.so.6", False)):
            code = f"import sys; sys.audit('ctypes.dlopen', {name!r})"
            self.assertEqual(self.record(PY, "-c", code)["check"]["watched"] == "every file", wide, name)

    def test_standard_library_does_not_widen(self):
        code = "import ctypes, decimal, hashlib, json, sqlite3, ssl, unittest, uuid, xml.etree.ElementTree, zlib"
        data = self.record(PY, "-c", code)
        self.assertEqual((data["warnings"], data["check"]["watched"]), ([], 0))

    def test_file_that_was_missing_is_watched(self):
        self.record(PY, "-c", "import os\ntry: open('settings.ini')\nexcept OSError: pass")
        self.write("settings.ini", "")
        self.assertEqual(self.states(), ["outdated"])

    def test_lockfile_is_watched(self):
        self.write("requirements.txt", "a==1\n")
        self.suite()
        self.write("requirements.txt", "a==2\n")
        self.assertEqual(self.states(), ["outdated"])

    def test_file_edited_during_the_run_makes_the_result_outdated(self):
        code = ("import subprocess, os; open('src/other.py').read(); "
                "os.utime('src/other.py', (4102444800, 4102444800))")
        data = self.record(PY, "-c", code)
        self.assertEqual(data["check"]["state"], "outdated")
        self.assertIn("changed while the check ran", data["warnings"][0])

    def test_project_sitecustomize_still_loads(self):
        self.write("site/sitecustomize.py", "import builtins\nbuiltins.FROM_PROJECT = 1\n")
        with mock.patch.dict(os.environ, {"PYTHONPATH": str(self.root / "site")}):
            self.record(PY, "-c", "assert FROM_PROJECT == 1")

    def test_recorder_loads_when_there_is_no_other_sitecustomize(self):
        """Python prints "Error in sitecustomize" in every process when this import fails."""
        folder = self.root / "hook"
        (folder / "reports").mkdir(parents=True)
        self.write("hook/sitecustomize.py", verifyhook.source(str(folder), [str(self.root) + os.sep]))
        # Only the recorder can be found, also where the system has a sitecustomize of its own.
        code = f"import sys, json, os; sys.modules.pop('sitecustomize', None); sys.path[:] = [{str(folder)!r}]; import sitecustomize"
        done = subprocess.run([PY, "-S", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertEqual((done.returncode, done.stderr), (0, b""))


class StateTests(VerifyCase):
    def test_quick_edit_of_the_same_size_is_not_hidden_by_the_python_cache(self):
        # Python's own cache check would run the old code here: same size, same second.
        source = self.root / "src" / "mod.py"
        self.suite()
        cache = next((self.root / "src" / "__pycache__").glob("mod.*.pyc"))
        second = int(source.stat().st_mtime) * 10**9
        os.utime(source, ns=(second, second))
        cache.unlink()
        self.suite()
        cache = next((self.root / "src" / "__pycache__").glob("mod.*.pyc"))
        self.write("src/mod.py", "def value():\n    return 2\n")
        os.utime(source, ns=(second + 500, second + 500))
        os.utime(cache, ns=(second + 100, second + 100))
        self.suite(code=1)

    def test_edit_revert_and_commit(self):
        self.suite()
        self.assertEqual(self.states(), ["valid"])
        self.write("src/other.py", "x = 2\n")
        self.assertEqual(self.states(), ["valid"])
        self.write("src/mod.py", "def value():\n    return 2\n")
        self.assertEqual(self.states(), ["outdated"])
        self.assertIn("src/mod.py", self.lliki("task", "verify", "status", "TASK-001"))
        self.write("src/mod.py", "def value():\n    return 1\n")
        self.assertEqual(self.states(), ["valid"])
        git(self.root, "commit", "-qam", "other")
        self.assertEqual(self.states(), ["valid"])

    def test_failure_is_kept_and_same_command_keeps_its_number(self):
        self.write("src/mod.py", "def value():\n    return 2\n")
        data = self.suite(code=1)
        self.assertIn("AssertionError", data["output_tail"])
        self.assertEqual(self.states(), ["failed"])
        self.record("git", "--version")
        self.write("src/mod.py", "def value():\n    return 1\n")
        self.assertEqual(self.suite()["check"]["number"], 1)
        self.assertEqual(self.states(), ["valid", "outdated"])

    def test_timeout_stops_the_command_and_fails(self):
        began = time.monotonic()
        data = self.record(PY, "-c", "import time; time.sleep(60)", options=("--timeout", "1"), code=1)
        self.assertLess(time.monotonic() - began, 30)
        self.assertEqual((data["check"]["result"], data["check"]["exit_code"]), ("timeout", None))

    def test_unknown_program_and_missing_command_are_errors(self):
        self.lliki("task", "verify", "run", "TASK-001", "--", "no-such-program-xyz", code=2)
        self.lliki("task", "verify", "run", "TASK-001", code=2)
        self.lliki("task", "verify", "run", "TASK-001", "--", code=2)
        self.assertIsNone(localstate.read(self.root, verify.VERIFY, "TASK-001"))

    def test_command_options_are_not_read_by_lliki(self):
        data = self.record(PY, "-c", "import sys; assert sys.argv[1:] == ['--json', '--', '--root']", "--json", "--", "--root")
        self.assertTrue(data["ok"])

    def test_status_check_and_unrecorded(self):
        self.lliki("task", "verify", "status", "TASK-001", "--check", code=1)
        self.lliki("append", "TASK-001", "--heading", "Validation", "All tests pass")
        self.assertIn("unrecorded", self.lliki("task", "verify", "status", "TASK-001"))
        self.suite()
        self.lliki("task", "verify", "status", "TASK-001", "--check")

    def test_forget(self):
        self.suite()
        self.lliki("task", "verify", "forget", "TASK-001", "9", code=2)
        self.lliki("task", "verify", "forget", "TASK-001", "1")
        self.assertEqual(self.states(), [])

    def test_status_is_fast_with_many_records(self):
        self.suite()
        check = self.stored()[0]
        many = [dict(check, number=n, command=[PY, str(n)]) for n in range(1, 51)]
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": many})
        with mock.patch.object(verify, "_blob", wraps=verify._blob) as blob:
            self.assertEqual(len(self.states()), 50)
        self.assertEqual(blob.call_count, len(check["files"]))  # each file is read once, not once per record


class SafetyTests(VerifyCase):
    def test_nothing_but_run_and_rerun_starts_a_command(self):
        self.suite()
        self.write("src/mod.py", "def value():\n    return 2\n")
        with mock.patch.object(verify, "execute", side_effect=AssertionError("a stored command was started")):
            self.assertEqual(self.states(), ["outdated"])
            self.lliki("doctor")
            self.lliki("check", "--json", code=run("check", "--json", "--root", str(self.root))[0])
            self.lliki("context", "--task", "TASK-001", "--include-private")
            self.lliki("task", "show", "TASK-001")
            self.lliki("task", "start", "TASK-001")
            for event in ("claude-session-start", "claude-task-completed", "claude-stop"):
                with mock.patch("sys.stdin", io.StringIO()):  # the hook reads it to the end
                    run("integration", "hook", event, "--root", str(self.root))
            out = self.lliki("task", "complete", "TASK-001")
        self.assertIn("recorded checks: 0 failed, 1 outdated", out)

    def test_rerun_needs_consent_and_shows_the_command(self):
        self.suite()
        self.lliki("task", "verify", "rerun", "TASK-001")  # valid: nothing to run
        self.assertIn("nothing to run", self.err)
        with mock.patch.object(verify, "execute", side_effect=AssertionError("started without consent")):
            self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--json", code=2)
            self.assertIn("tests.test_mod", self.err)
            self.lliki("task", "verify", "rerun", "TASK-001", "7", "--yes", code=2)
            with mock.patch("sys.stdin", _TTY("\n")), mock.patch.dict(os.environ, {"LLIKI_NO_INPUT": ""}):
                self.assertIn("Nothing was run", self.lliki("task", "verify", "rerun", "TASK-001", "--all"))
        self.write("src/mod.py", "def value():\n    return 2\n")
        self.lliki("task", "verify", "rerun", "TASK-001", "--yes", code=1)
        self.assertEqual(self.states(), ["failed"])

    def test_no_shell_and_no_standard_input(self):
        marker = self.root / "pwned"
        self.record(PY, "-c", "import sys; assert sys.stdin.read() == ''", f"; touch {marker}", "$(touch pwned)")
        self.assertFalse(marker.exists())

    def test_records_and_output_stay_out_of_tracked_files(self):
        self.record(PY, "-c", "print('s3cret-output'); raise SystemExit(1)", code=1)
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, "")
        self.assertNotIn("s3cret", json.dumps(self.stored()[0]["files"]) + str(self.stored()[0]["result"]))
        self.assertNotIn("output", self.stored()[0])
        out = self.lliki("context", "--task", "TASK-001")
        self.assertIn("1 recorded check: 1 failed", out)
        self.assertNotIn("s3cret", out)
        self.assertIn("s3cret", self.lliki("context", "--task", "TASK-001", "--include-private"))

    def test_shared_line_is_replaced_and_has_no_output(self):
        command = (PY, "-m", "unittest", "tests.test_mod")
        self.record(*command, options=("--shared",))
        self.write("src/mod.py", "def value():\n    return 2\n")
        self.record(*command, options=("--shared",), code=1)
        text = next((self.root / "wiki" / "tasks").glob("TASK-001*.md")).read_text(encoding="utf-8")
        self.assertEqual(text.count("tests.test_mod`"), 1)
        self.assertIn("failed, 1 test at `", text)
        self.assertNotIn("AssertionError", text)
        self.lliki("doctor", code=0)
        self.lliki("task", "verify", "run", "TASK-001", "--shared", "--", PY, "-c", "'<!-- x -->'", code=2)


class WithoutGitTests(IsolatedHome):
    def test_watch_is_required_and_enough(self):
        run("task", "new", "Do it", "--title", "Do it", "--root", str(self.root))
        (self.root / "data.txt").write_text("1", encoding="utf-8")
        base = ["task", "verify", "run", "TASK-001", "--root", str(self.root)]
        self.assertEqual(run(*base, "--", PY, "-c", "1")[0], 2)
        code, out, err = run(*base, "--watch", "data.txt", "--", PY, "-c", "1")
        self.assertEqual(code, 0, out + err)
        (self.root / "data.txt").write_text("2", encoding="utf-8")
        self.assertIn("outdated", run("task", "verify", "status", "TASK-001", "--root", str(self.root))[1])


if __name__ == "__main__":
    unittest.main()
