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

PY = sys.executable
MARKER = "import pathlib; pathlib.Path('ran.txt').write_text('x')"
# The keys that 1.3.0, the first version that wrote recorded checks, always wrote; keys that only
# newer versions write are optional: reason, skip_hint, contrast (after `verify
# contrast`), so the records of 1.3.0 and of the development states of 1.4.0 stay readable.
REQUIRED = ("number", "command", "cwd", "result", "exit_code", "seconds", "timeout", "commit",
            "uncommitted", "recorded", "files", "watch", "everything", "tests", "shared")
OPTIONAL = ("reason", "skip_hint")
WRONG = {
    "number": "one", "command": "python -c pass", "cwd": 5, "result": 7, "exit_code": "0",
    "seconds": "fast", "timeout": [], "commit": 5, "uncommitted": "no", "recorded": 5,
    "files": ["wiki/wiki-index.md"], "watch": "wiki/wiki-index.md", "everything": 5,
    "tests": "two", "shared": "yes", "reason": 5, "skip_hint": 5, "contrast": "yes",
}
CONTRAST = {"base": "ec69602c26a5", "per_test": False, "counts": {"fails": 0, "passes": 0, "inconclusive": 1},
            "not_run": 0, "reason": "", "files": {}}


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

    def here(self, *argv: str):
        """Run a command the way a user does, from the repository root."""
        cwd, out, err = os.getcwd(), io.StringIO(), io.StringIO()
        try:
            os.chdir(self.root)
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    code = main(list(argv))
                except SystemExit as exc:
                    code = int(exc.code or 0)
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()

    def plain(self):
        return self.here()

    def assert_damaged(self, text):
        self.assertIn("damaged", text, text)

    def assert_shared_safe(self, text):
        """No traceback, no absolute path and no home folder name: ready to be shared."""
        self.assertNotIn("Traceback", text)
        for path in (self.root, self.root.parent, self.home, Path.home()):
            self.assertNotIn(str(path), text)

    def check_readers(self):
        """Every reader says the checks cannot be read (or gives a clean error): never a traceback,
        never "none recorded", and no absolute path or home folder name where the text or the JSON
        is made to be shared (`lliki context`, the task export, `task show`)."""
        code, out, err = self.plain()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Checks: unknown; `lliki task verify status` says why", out)
        self.assertNotIn("none recorded", out)
        self.assert_shared_safe(out + err)

        code, out, err = self.here("status")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Checks: unknown; `lliki task verify status` says why", out)
        self.assertIn("The exit code covers only the wiki, not the recorded checks.", out)
        self.assertNotIn("none recorded", out)
        self.assert_shared_safe(out + err)

        code, out, err = self.here("status", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertIn("Checks: unknown; `lliki task verify status` says why", data["short_status"])
        code, out_check, err_check = self.here("check", "--json")
        self.assertEqual((code, out_check, err_check), (0, out, err))  # the older name is the same command
        self.assertNotIn("none recorded", out)

        code, out, err = self.here("task", "verify", "status", "TASK-001")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("ERROR: "), err)
        self.assert_damaged(err)
        self.assert_shared_safe(err)

        code, out, err = self.here("task", "verify", "status", "TASK-001", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        payload = json.loads(err)
        self.assertEqual(payload["code"], "invalid-input")
        self.assert_damaged(payload["message"])
        self.assert_shared_safe(err)

        code, out, err = self.here("task", "summary", "TASK-001", "--base", "HEAD")
        self.assertEqual((code, out), (2, ""))
        self.assert_damaged(err)
        self.assert_shared_safe(err)

        code, out, err = self.here("context")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Checks: the local records cannot be read", out)
        self.assertIn("the recorded checks cannot be read", out)
        self.assertNotIn("none recorded", out)
        self.assert_shared_safe(out + err)

        code, out, err = self.here("context", "--json")
        self.assertEqual(code, 0, err)
        document = json.loads(out)
        self.assertIsNone(document["work"]["checks"]["counts"])
        self.assertNotIn("skipped", document["work"]["checks"])
        self.assertIn("the recorded checks cannot be read", json.dumps(document["warnings"]))
        self.assert_shared_safe(out + err)

        code, out, err = self.here("task", "show", "TASK-001")
        self.assertEqual(code, 0, out + err)
        self.assertIn("checks: cannot be read", out)
        self.assert_shared_safe(out + err)
        code, out, err = self.here("task", "show", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["checks"], verify.UNREADABLE_SUMMARY)
        self.assert_shared_safe(out + err)

        code, out, err = self.here("context", "--task", "TASK-001", "--format", "json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["checks"]["summary"], verify.UNREADABLE_SUMMARY)
        self.assert_shared_safe(out + err)
        code, out, err = self.here("context", "--task", "TASK-001", "--format", "markdown")
        self.assertEqual(code, 0, err)
        self.assertIn(f"- {verify.UNREADABLE_CHECKS}\n", out)  # the fixed text names the record and the command
        self.assert_shared_safe(out + err)

    def check_readable(self):
        """The record is read: its check is valid and every count line shows it."""
        code, out, err = self.here("task", "verify", "status", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        check = json.loads(out)["checks"][0]
        self.assertEqual((check["state"], check["result"]), ("valid", "passed"))
        self.assertFalse(verify.says_skipped(check))
        code, out, err = self.here("task", "verify", "status", "TASK-001")
        self.assertEqual(code, 0, err)
        self.assertIn("1  valid", out)
        code, out, err = self.here("status")
        self.assertEqual(code, 0, err)
        self.assertIn("Checks: 1 recorded, all valid", out)
        self.assertNotIn("unknown", out)
        self.assertNotIn("cannot be read", out)
        code, out, err = self.plain()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Checks: 1 recorded, all valid", out)
        code, out, err = self.here("context")
        self.assertEqual(code, 0, err)
        self.assertIn("Checks: 1 valid", out)
        self.assertNotIn("cannot be read", out)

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
    def shapes(self):
        def checks_null(data):
            data["checks"] = None

        def checks_text(data):
            data["checks"] = "not a list"

        def checks_missing(data):
            del data["checks"]

        def entry_not_object(data):
            data["checks"].append("not an object")

        def other_task(data):
            data["task_id"] = "TASK-999"

        def task_missing(data):
            del data["task_id"]

        def other_schema(data):
            data["schema_version"] = 2

        return [("checks null", checks_null), ("checks as text", checks_text), ("no checks key", checks_missing),
                ("entry not an object", entry_not_object), ("record of another task", other_task),
                ("no task id", task_missing), ("another schema version", other_schema)]

    def test_every_damaged_shape_for_text_and_json(self):
        for label, change in self.shapes():
            with self.subTest(form=label):
                self.damage(change)
                saved = self.path.read_bytes()
                self.check_readers()
                self.check_no_overwrite()
                self.assertEqual(self.path.read_bytes(), saved)

    def test_a_required_key_removed_or_a_value_of_the_wrong_type(self):
        for key in REQUIRED:
            with self.subTest(form=f"without {key}"):
                self.damage(lambda data, key=key: data["checks"][0].pop(key))
                saved = self.path.read_bytes()
                self.check_readers()
                self.check_no_overwrite()
                self.assertEqual(self.path.read_bytes(), saved)
        for key, wrong in WRONG.items():
            with self.subTest(form=f"{key} as {type(wrong).__name__}"):
                self.damage(lambda data, key=key, wrong=wrong: data["checks"][0].__setitem__(key, wrong))
                self.check_readers()
        for wrong in (0, -3, True):
            with self.subTest(form=f"number {wrong!r}"):
                self.damage(lambda data, wrong=wrong: data["checks"][0].__setitem__("number", wrong))
                self.check_readers()

    def test_keys_that_only_newer_versions_write_may_be_missing(self):
        for key in OPTIONAL:
            with self.subTest(form=f"without {key}"):
                self.damage(lambda data, key=key: data["checks"][0].pop(key, None))
                self.check_readable()

    def test_records_of_1_3_0_and_1_4_0_stay_readable(self):
        stored = self.original["checks"][0]
        self.assertEqual(set(REQUIRED) - set(stored), set())  # a run writes every key 1.3.0 wrote
        old = {key: stored[key] for key in REQUIRED}
        for label, record in (("1.3.0", old), ("a development state", {**old, "reason": None}),
                              ("a development state with a reason", {**old, "reason": "2 tests failed"})):
            with self.subTest(version=label):
                self.damage(lambda data, record=record: data.__setitem__("checks", [record]))
                self.check_readable()

    def test_a_contrast_record_and_its_fields(self):
        self.damage(lambda data: data["checks"][0].__setitem__("contrast", CONTRAST))
        self.check_readable()
        code, out, err = self.here("task", "summary", "TASK-001", "--base", "HEAD")
        self.assertEqual(code, 0, err)
        self.assertIn("on the old code: inconclusive", out)

        for field, wrong in (("base", 5), ("per_test", "no"), ("counts", "none"), ("not_run", "one"),
                             ("reason", 5), ("files", ["src/mod.py"])):
            with self.subTest(form=f"contrast {field} as {type(wrong).__name__}"):
                self.damage(lambda data, field=field, wrong=wrong: data["checks"][0].__setitem__(
                    "contrast", {**CONTRAST, field: wrong}))
                self.check_readers()
        for field in ("base", "per_test", "counts", "not_run", "reason", "files"):
            with self.subTest(form=f"contrast without {field}"):
                self.damage(lambda data, field=field: data["checks"][0].__setitem__(
                    "contrast", {key: value for key, value in CONTRAST.items() if key != field}))
                self.check_readers()
        for label, counts in (("a count missing", {"fails": 0, "passes": 0}),
                              ("a count that is not a number", {"fails": "none", "passes": 0, "inconclusive": 1}),
                              ("a negative count", {"fails": -1, "passes": 0, "inconclusive": 0})):
            with self.subTest(form=f"contrast counts with {label}"):
                self.damage(lambda data, counts=counts: data["checks"][0].__setitem__(
                    "contrast", {**CONTRAST, "counts": counts}))
                self.check_readers()

    def test_an_unreadable_record_file(self):
        payloads = (("invalid JSON", b"{"), ("not UTF-8", b"\xff\xfe checks\n"),
                    ("not an object", b"[]\n"), ("another format", b'{"task_id": "TASK-001"}\n'))
        for label, payload in payloads:
            with self.subTest(file=label):
                self.path.write_bytes(payload)
                self.check_readers()
                self.check_no_overwrite()
                self.assertEqual(self.path.read_bytes(), payload)

    def test_task_complete_says_the_checks_cannot_be_read_and_never_no_check_is_recorded(self):
        self.lliki("append", "TASK-001", "--heading", "Validation", "All tests pass")
        self.damage(lambda data: data.__setitem__("checks", None))
        saved = self.path.read_bytes()
        out = self.lliki("task", "complete", "TASK-001", "--json", code=0)
        warnings = json.loads(out)["warnings"]
        self.assertTrue(any("describes a validation" in item and "the recorded checks cannot be read" in item
                            for item in warnings), warnings)
        self.assertFalse(any("no check is recorded" in item for item in warnings), warnings)
        self.assertTrue(any("no completion evidence was written" in item and "damaged" in item
                            for item in warnings), warnings)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIn("cannot be read", json.loads(self.lliki("task", "show", "TASK-001", "--json"))["checks"])


if __name__ == "__main__":
    unittest.main()
