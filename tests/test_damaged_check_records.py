"""A damaged recorded-check file never crashes a reader and is never dropped silently (DEC-080)."""
from __future__ import annotations

import copy
import io
import json
import os
import runpy
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import localstate, verify

from test_verify import VerifyCase
from wp03_support import run

PY = sys.executable
MARKER = "import pathlib; pathlib.Path('ran.txt').write_text('x')"


class DamagedRecordCase(VerifyCase):
    def setUp(self):
        super().setUp()
        self.lliki("task", "start", "TASK-001")
        self.record(PY, "-c", "print('ok')")
        self.path = localstate.state_path(self.root, verify.VERIFY, localstate.task_key("TASK-001"))
        self.saved = self.path.read_bytes()
        self.original = json.loads(self.saved)

    def damage(self, change) -> None:
        data = copy.deepcopy(self.original)
        change(data)
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def plain(self):
        cwd, out, err = os.getcwd(), io.StringIO(), io.StringIO()
        try:
            os.chdir(self.root)
            with redirect_stdout(out), redirect_stderr(err):
                code = main([])
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()

    def assert_damaged(self, text):
        self.assertTrue("damaged" in text or "unreadable" in text, text)

    def check_readers(self):
        """Every reader says that the checks cannot be read, or gives a clean error."""
        code, out, err = self.plain()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Checks: unknown; `lliki task verify status` says why", out)
        self.assertNotIn("none recorded", out)
        self.assertNotIn("Traceback", out + err)

        code, out, err = run("status", "--root", str(self.root))
        self.assertEqual(code, 0, out + err)
        self.assertIn("Checks: unknown; `lliki task verify status` says why", out)
        self.assertIn("The exit code covers only the wiki, not the recorded checks.", out)
        self.assertNotIn("none recorded", out)
        self.assertNotIn("Traceback", out + err)

        code, out, err = run("status", "--json", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertIn("Checks: unknown; `lliki task verify status` says why", data["short_status"])
        code, out_check, err_check = run("check", "--json", "--root", str(self.root))
        self.assertEqual((code, out_check, err_check), (0, out, err))  # the older name is the same command

        code, out, err = run("task", "verify", "status", "TASK-001", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("ERROR: "), err)
        self.assert_damaged(err)
        self.assertNotIn("Traceback", err)

        code, out, err = run("task", "verify", "status", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        payload = json.loads(err)
        self.assertEqual(payload["code"], "invalid-input")
        self.assert_damaged(payload["message"])
        self.assertNotIn("Traceback", err)

        code, out, err = run("context", "--root", str(self.root))
        self.assertEqual(code, 0, out + err)
        self.assertIn("cannot be read", out)
        self.assertIn("the recorded checks cannot be read", out)
        self.assertNotIn("Traceback", out + err)
        code, out, err = run("context", "--json", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        work = json.loads(out)["work"]
        self.assertIsNone(work["checks"]["counts"])
        self.assertNotIn("skipped", work["checks"])
        self.assertTrue(any("the recorded checks cannot be read" in item for item in json.loads(out)["warnings"]))

        code, out, err = run("task", "show", "TASK-001", "--root", str(self.root))
        self.assertEqual(code, 0, out + err)
        self.assertIn("cannot be read", out)
        code, out, err = run("task", "show", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("cannot be read", json.loads(out)["checks"])

        code, out, err = run("context", "--task", "TASK-001", "--format", "json", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("cannot be read", json.dumps(json.loads(out)))
        code, out, err = run("context", "--task", "TASK-001", "--format", "markdown", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("cannot be read", out)

    def check_no_overwrite(self):
        """No command overwrites or drops the damaged record, and none runs a stored command."""
        before = self.path.read_bytes()
        marker = self.root / "ran.txt"
        self.lliki("task", "verify", "run", "TASK-001", "--watch", "wiki/wiki-index.md", "--", PY, "-c", MARKER, code=2)
        self.assert_damaged(self.err)
        self.assertFalse(marker.exists())
        self.assertEqual(self.path.read_bytes(), before)
        self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes", code=2)
        self.assert_damaged(self.err)
        self.assertFalse(marker.exists())
        self.lliki("task", "verify", "contrast", "TASK-001", "--yes", code=2)
        self.assert_damaged(self.err)
        self.lliki("task", "verify", "forget", "TASK-001", "1", code=2)
        self.assert_damaged(self.err)
        self.assertEqual(self.path.read_bytes(), before)  # not dropped and not overwritten


class DamagedRecordTests(DamagedRecordCase):
    def forms(self):
        def checks_null(data):
            data["checks"] = None

        def no_number(data):
            del data["checks"][0]["number"]

        def files_list(data):
            data["checks"][0]["files"] = ["wiki/wiki-index.md"]

        def checks_text(data):
            data["checks"] = "not a list"

        def command_text(data):
            data["checks"][0]["command"] = "python -c print(1)"

        def other_task(data):
            data["task_id"] = "TASK-999"

        return [("checks null", checks_null), ("no number", no_number), ("files as a list", files_list),
                ("checks as text", checks_text), ("command as text", command_text),
                ("record of another task", other_task)]

    def test_every_damaged_form_for_text_and_json(self):
        for label, change in self.forms():
            with self.subTest(form=label):
                self.damage(change)
                saved = self.path.read_bytes()
                self.check_readers()
                self.check_no_overwrite()
                self.assertEqual(self.path.read_bytes(), saved)

    def test_an_unreadable_record_file(self):
        for label, payload in (("invalid JSON", b"{"), ("not UTF-8", b"\xff\xfe checks\n")):
            with self.subTest(file=label):
                self.path.write_bytes(payload)
                self.check_readers()
                self.check_no_overwrite()
                self.assertEqual(self.path.read_bytes(), payload)

    def test_task_complete_continues_with_a_warning_and_keeps_the_record(self):
        self.damage(lambda data: data.__setitem__("checks", None))
        saved = self.path.read_bytes()
        out = self.lliki("task", "complete", "TASK-001", "--json", code=0)
        data = json.loads(out)
        self.assertTrue(any("no completion evidence was written" in item and "damaged" in item
                            for item in data["warnings"]), data["warnings"])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIn("cannot be read", json.loads(self.lliki("task", "show", "TASK-001", "--json"))["checks"])

    def test_a_valid_record_of_an_older_version_stays_readable(self):
        stored = json.loads(self.saved)["checks"][0]
        old_fields = ("number", "command", "cwd", "result", "exit_code", "seconds", "timeout", "commit",
                      "uncommitted", "recorded", "files", "watch", "everything", "shared")
        old = {key: stored[key] for key in old_fields if key in stored}
        self.damage(lambda data: data.__setitem__("checks", [old]))
        code, data, err = run("task", "verify", "status", "TASK-001", "--json", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        check = json.loads(data)["checks"][0]
        self.assertEqual((check["state"], check["result"]), ("valid", "passed"))
        self.assertFalse(verify.says_skipped(check))
        code, out, err = run("task", "verify", "status", "TASK-001", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("passed", out)
        self.assertIn("Checks: 1 recorded, all valid", run("status", "--root", str(self.root))[1])


if __name__ == "__main__":
    unittest.main()
