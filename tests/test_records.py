"""LLIKI-095 item 2: `lliki decisions|lessons` (list, search, show, new) and id allocation."""
from __future__ import annotations

import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from typing import Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import records
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig

SRC = Path(__file__).resolve().parents[1] / "src"
TODAY = date(2026, 12, 20)


def cli(*argv: str, stdin: str = None) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            if stdin is None:
                code = main(list(argv))
            else:
                with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")):
                    code = main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes() if path.is_file() else b"<dir>")
    return digest.hexdigest()


DECISIONS = """\
# Architecture Decision Log

This file is append-only. Supersede decisions; do not erase history.

<!--
## DEC-001: Decision title

- **Date:** YYYY-MM-DD
-->

## DEC-003: Third entry written first

- **Date:** 2026-08-03
- **Status:** Superseded by DEC-010
- **Context:** Out of order on purpose.
- **Decision:** Keep it.

## DEC-001: First entry

- **Date:** 2026-08-01
- **Status:** Accepted
- **Context:** The beginning, with a code sample that must not be parsed:

```text
## DEC-099: not an entry
```

- **Decision:** Start.

## DEC-010: Entry after a gap

- **Date:** 2026-08-10
- **Status:** Rejected
- **Context:** Numbers 4-9 never existed.
- **Decision:** No.
"""

LESSONS = """\
# Lessons Learned

Record only confirmed, reusable, and non-obvious findings.

## LL-003: Late numbered lesson

- **Date:** 2026-08-01
- **Observed behavior:** Printed garbage.

## LL-002: Second lesson

- **Date:** 2026-08-01
- **Observed behavior:** Something else.

<!--
## LL-001: Lesson title

- **Date:** YYYY-MM-DD
- **Observed behavior:** What happened
-->

## LL-007: Highest lesson

- **Date:** 2026-09-29
- **Observed behavior:** Needle in the haystack.
"""


class RecordsBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir()
        patcher = mock.patch.dict(os.environ, {"LLIKI_HOME": str(Path(self._tmp.name) / "home")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("LLIKI_TEMPLATE_DIR", None)
        initialize_repository(self.root, SetupConfig(), interactive=False, yes=True)
        clock = mock.patch.object(records, "_today", return_value=TODAY)
        clock.start()
        self.addCleanup(clock.stop)
        self.r = ("--root", str(self.root))
        self.decisions = self.root / "wiki" / "decisions.md"
        self.lessons = self.root / "wiki" / "lessons_learned.md"

    def seed(self, decisions: str = DECISIONS, lessons: str = LESSONS):
        with self.decisions.open("w", encoding="utf-8", newline="") as handle:
            handle.write(decisions)
        with self.lessons.open("w", encoding="utf-8", newline="") as handle:
            handle.write(lessons)

    def run_cli(self, *argv, stdin=None):
        return cli(*argv, *self.r, stdin=stdin)

    def new(self, command, *args, **kw):
        code, out, err = self.run_cli(command, "new", *args, **kw)
        self.assertEqual(code, 0, err)
        return out


class IdAllocationTests(RecordsBase):
    def test_fresh_repository_starts_at_001_and_counts_up(self):
        for number in (1, 2, 3):
            self.assertIn(f"Recorded DEC-{number:03d} in wiki/decisions.md", self.new("decisions", "--title", f"Decision {number}"))
        self.assertIn("Recorded LL-001 in wiki/lessons_learned.md", self.new("lessons", "--title", "Lesson"))
        self.assertIn("## DEC-003: Decision 3", self.decisions.read_text(encoding="utf-8"))

    def test_next_id_is_max_plus_one_ignoring_gaps_order_comments_and_fences(self):
        self.seed()  # highest real id is DEC-010 (the commented DEC-001 template and the fenced DEC-099 do not count)
        self.assertIn("DEC-011", self.new("decisions", "--title", "After the gap"))
        self.assertIn("LL-008", self.new("lessons", "--title", "After LL-007"))  # LL-003, LL-002, LL-007 out of order
        self.assertIn("DEC-012", self.new("decision", "--title", "Alias works"))

    def test_the_equivalent_of_dec_044_after_seeding_to_dec_043(self):
        text = "# Architecture Decision Log\n\n" + "".join(f"## DEC-{n:03d}: Entry {n}\n\n- **Date:** 2026-08-01\n\n" for n in range(1, 44))
        self.seed(decisions=text)
        self.assertIn("Recorded DEC-044", self.new("decisions", "--title", "Next"))

    def test_ids_are_never_reused_even_if_a_middle_entry_is_missing(self):
        self.seed()
        self.new("decisions", "--title", "One")  # DEC-011
        text = self.decisions.read_text(encoding="utf-8").replace("## DEC-011: One", "## Removed entry")
        self.decisions.write_text(text, encoding="utf-8")
        self.assertIn("DEC-011", self.new("decisions", "--title", "Two"))  # 10 is still the maximum

    def test_four_digit_numbers_are_not_truncated(self):
        self.seed(decisions="# Log\n\n## DEC-999: Big\n\n- **Date:** 2026-08-01\n")
        self.assertIn("DEC-1000", self.new("decisions", "--title", "Thousand"))

    def test_existing_bytes_are_preserved_and_only_one_entry_is_appended(self):
        self.seed()
        before = self.decisions.read_bytes()
        self.new("decisions", "--title", "Appended")
        after = self.decisions.read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertEqual(after[len(before):].count(b"## DEC-"), 1)
        self.assertTrue(after.endswith(b"\n"))
        self.assertTrue(after[len(before):].startswith(b"\n## DEC-011"))  # exactly one blank line separator

    def test_crlf_files_stay_crlf_and_a_missing_final_newline_is_handled(self):
        raw = DECISIONS.replace("\n", "\r\n").rstrip("\r\n").encode("utf-8")  # CRLF, no final newline
        self.decisions.write_bytes(raw)
        self.new("decisions", "--title", "Crlf")
        after = self.decisions.read_bytes()
        self.assertTrue(after.startswith(raw))
        tail = after[len(raw):]
        self.assertTrue(tail.startswith(b"\r\n\r\n## DEC-011: Crlf\r\n"))
        self.assertNotIn(b"\r\n", b"".join(tail.split(b"\r\n")))  # no bare LF mixed in

    def test_a_utf8_bom_is_preserved_not_added(self):
        raw = b"\xef\xbb\xbf" + DECISIONS.encode("utf-8")
        self.decisions.write_bytes(raw)
        self.new("decisions", "--title", "After bom")
        self.assertTrue(self.decisions.read_bytes().startswith(raw))
        self.assertEqual(self.decisions.read_bytes().count(b"\xef\xbb\xbf"), 1)

    def test_a_file_ending_inside_a_comment_or_fence_is_refused(self):
        for tail in ("<!--\nunclosed comment\n", "```\nunclosed fence\n"):
            self.decisions.write_text("# Log\n\n" + tail, encoding="utf-8")
            before = self.decisions.read_bytes()
            code, _, err = self.run_cli("decisions", "new", "--title", "Nope")
            self.assertEqual(code, 2, tail)
            self.assertIn("refusing to append", err)
            self.assertEqual(self.decisions.read_bytes(), before)

    def test_a_missing_file_is_an_error_and_is_not_created(self):
        self.decisions.unlink()
        code, _, err = self.run_cli("decisions", "new", "--title", "No file")
        self.assertEqual(code, 2)
        self.assertIn("run lliki init/update first", err)
        self.assertFalse(self.decisions.exists())


class ConcurrencyTests(RecordsBase):
    def test_threads_get_distinct_ids(self):
        self.seed()
        results, errors = [], []

        def work(index: int):
            try:
                results.append(records.create_record(self.root, records.DECISION, title=f"Thread {index}", today=TODAY)["id"])
            except Exception as exc:  # pragma: no cover - reported below
                errors.append(repr(exc))

        threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(sorted(results), [f"DEC-{n:03d}" for n in range(11, 19)])
        text = self.decisions.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(DECISIONS.rstrip()))
        for n in range(11, 19):
            self.assertEqual(text.count(f"## DEC-{n:03d}: Thread"), 1)

    def test_processes_get_distinct_ids(self):
        self.seed()
        env = dict(os.environ, PYTHONPATH=str(SRC), PYTHONUTF8="1")
        procs = [
            subprocess.Popen(
                [sys.executable, "-m", "lliki", "lessons", "new", "--title", f"Process {i}", "--root", str(self.root)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True, encoding="utf-8",
            )
            for i in range(6)
        ]
        outputs = [proc.communicate(timeout=120) for proc in procs]
        self.assertEqual([proc.returncode for proc in procs], [0] * 6, outputs)
        ids = sorted(out.split()[1] for out, _ in outputs)  # "Recorded LL-0nn in ..."
        self.assertEqual(ids, [f"LL-{n:03d}" for n in range(8, 14)])
        text = self.lessons.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(LESSONS.rstrip()))
        self.assertEqual(sum(text.count(f"## LL-{n:03d}: Process") for n in range(8, 14)), 6)


class NewRecordTests(RecordsBase):
    def test_decision_entry_has_the_files_structure_and_every_field(self):
        (self.root / "wiki/tasks/LLIKI-095-demo.md").write_text(
            '---\nid: LLIKI-095\ntitle: Demo\nstatus: active\n---\n# Demo\n', encoding="utf-8")
        self.new("decisions", "--title", "Use the lock", "--context", "Two writers", "--options", "No lock — why not: two writers can still interleave",
                 "--options", "Database table — why not: adds a dependency for two writers", "--decision", "File lock", "--consequences", "Slower\nbut safe",
                 "--evidence", "`tests/test_records.py`", "--task", "LLIKI-095", "--task", "NOPE-1")
        text = self.decisions.read_text(encoding="utf-8")
        self.assertTrue(text.endswith(
            "## DEC-001: Use the lock\n\n"
            "- **Date:** 2026-12-20\n"
            "- **Status:** Accepted\n"
            "- **Context:** Two writers\n"
            "- **Options considered:** No lock — why not: two writers can still interleave; Database table — why not: adds a dependency for two writers\n"
            "- **Decision:** File lock\n"
            "- **Consequences:** Slower\n  but safe\n"
            "- **Evidence:** `tests/test_records.py`\n"
            "- **Related tasks:** [[tasks/LLIKI-095-demo]], NOPE-1\n"))

    def test_lesson_entry_has_the_lesson_fields(self):
        self.new("lessons", "--title", "Remember", "--observed", "It broke", "--root-cause", "Cache", "--resolution", "Clear",
                 "--prevention", "Test", "--evidence", "log", "--date", "2026-12-01")
        self.assertTrue(self.lessons.read_text(encoding="utf-8").endswith(
            "## LL-001: Remember\n\n"
            "- **Date:** 2026-12-01\n"
            "- **Observed behavior:** It broke\n"
            "- **Root cause:** Cache\n"
            "- **Resolution:** Clear\n"
            "- **Prevention:** Test\n"
            "- **Evidence:** log\n"
            "- **Related tasks:** TBD\n"))

    def test_missing_fields_are_tbd_and_reported_never_invented(self):
        code, out, err = self.run_cli("decisions", "new", "--title", "Bare")
        self.assertEqual(code, 0)
        text = self.decisions.read_text(encoding="utf-8")
        for label in ("Context", "Options considered", "Decision", "Consequences", "Evidence", "Related tasks"):
            self.assertIn(f"- **{label}:** TBD\n", text)
        self.assertIn("left as TBD", err)
        self.assertIn("Context", err)

    def test_title_is_required_and_must_be_one_line(self):
        code, _, err = self.run_cli("decisions", "new")
        self.assertEqual(code, 2)
        self.assertIn("--title", err)
        self.assertEqual(self.run_cli("lessons", "new")[0], 2)
        for bad in ("", "   ", "two\nlines"):
            self.assertEqual(self.run_cli("decisions", "new", "--title", bad)[0], 2, bad)
        self.assertEqual(self.run_cli("decisions", "new", "--title", "a <!-- b")[0], 2)
        self.assertEqual(records.load(self.root, records.DECISION).entries, [])  # nothing was written

    def test_date_status_and_validation(self):
        self.new("decisions", "--title", "Dated", "--date", "2026-01-31", "--status", "Proposed")
        text = self.decisions.read_text(encoding="utf-8")
        self.assertIn("- **Date:** 2026-01-31\n- **Status:** Proposed\n", text)
        for bad in ("2026-13-01", "20260101", "yesterday", "2026-02-30"):
            code, _, err = self.run_cli("decisions", "new", "--title", "Bad date", "--date", bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("YYYY-MM-DD", err)
        self.assertEqual(self.run_cli("decisions", "new", "--title", "Bad status", "--status", "a\nb")[0], 2)

    def test_dry_run_shows_the_exact_entry_and_id_and_writes_nothing(self):
        self.seed()
        before = tree_hash(self.root)
        code, out, _ = self.run_cli("decisions", "new", "--title", "Preview", "--context", "ctx", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Would append DEC-011 to wiki/decisions.md", out)
        self.assertIn("## DEC-011: Preview\n\n- **Date:** 2026-12-20\n- **Status:** Accepted\n- **Context:** ctx\n", out)
        data = json.loads(self.run_cli("lessons", "new", "--title", "Preview", "--dry-run", "--json")[1])
        self.assertEqual((data["id"], data["number"], data["dry_run"], data["path"]), ("LL-008", 8, True, "wiki/lessons_learned.md"))
        self.assertTrue(data["entry"].startswith("## LL-008: Preview\n"))
        self.assertEqual(tree_hash(self.root), before)
        # the dry run promised DEC-011, and the real run delivers exactly that entry
        self.run_cli("decisions", "new", "--title", "Preview", "--context", "ctx")
        self.assertTrue(self.decisions.read_text(encoding="utf-8").endswith(
            "## DEC-011: Preview\n\n- **Date:** 2026-12-20\n- **Status:** Accepted\n- **Context:** ctx\n"
            "- **Options considered:** TBD\n- **Decision:** TBD\n- **Consequences:** TBD\n- **Evidence:** TBD\n- **Related tasks:** TBD\n"))

    def test_json_result_shape(self):
        data = json.loads(self.run_cli("decisions", "new", "--title", "Shape", "--json")[1])
        self.assertEqual(set(data), {"schema_version", "ok", "kind", "id", "number", "title", "path", "dry_run", "tbd", "entry", "warnings"})
        self.assertEqual((data["schema_version"], data["kind"], data["id"], data["dry_run"]), (1, "decision", "DEC-001", False))
        self.assertIn("Context", data["tbd"])

    def test_file_and_stdin_supply_the_field_bullets_and_flags_override_them(self):
        body = ("- **Date:** 2026-02-02\n- **Status:** Proposed\n- **Context:** From the file\n  second line\n"
                "- **Decision:** Go\n- **Extra note:** kept as written\n")
        source = Path(self._tmp.name) / "body.md"
        source.write_text(body, encoding="utf-8")
        self.new("decisions", "--title", "From file", "--file", str(source), "--decision", "Flag wins")
        text = self.decisions.read_text(encoding="utf-8")
        self.assertTrue(text.endswith(
            "## DEC-001: From file\n\n- **Date:** 2026-02-02\n- **Status:** Proposed\n- **Context:** From the file\n  second line\n"
            "- **Options considered:** TBD\n- **Decision:** Flag wins\n- **Consequences:** TBD\n- **Evidence:** TBD\n"
            "- **Related tasks:** TBD\n- **Extra note:** kept as written\n"))
        self.new("lessons", "--title", "From stdin", "--stdin", stdin="- **Observed behavior:** seen\n- **Prevention:** test it\n")
        lesson = self.lessons.read_text(encoding="utf-8")
        self.assertIn("- **Observed behavior:** seen\n- **Root cause:** TBD\n- **Resolution:** TBD\n- **Prevention:** test it\n", lesson)

    def test_a_label_with_a_parenthetical_still_fills_its_field_and_keeps_its_wording(self):
        body = "- **Context:** Because.\n- **Decision (user decision):** Do it.\n- **Consequences:** None.\n"
        self.new("decisions", "--title", "User decision", "--stdin", stdin=body)
        text = self.decisions.read_text(encoding="utf-8")
        self.assertIn("- **Decision (user decision):** Do it.\n", text)
        self.assertEqual(text.count("- **Decision"), 1 + 1)  # the written label, plus the commented template's
        self.assertEqual(records.load(self.root, records.DECISION).entries[0].field("Decision"), "Do it.")
        self.new("decisions", "--title", "Flag replaces", "--stdin", "--decision", "Flag text", stdin=body)
        self.assertIn("- **Decision:** Flag text\n", self.decisions.read_text(encoding="utf-8"))

    def test_a_supplied_body_with_stray_text_or_a_heading_is_refused(self):
        for body in ("A preamble before any field\n- **Context:** x\n", "## DEC-001: A heading\n- **Context:** x\n"):
            code, _, err = self.run_cli("decisions", "new", "--title", "Refused", "--stdin", stdin=body)
            self.assertEqual(code, 2)
            self.assertIn("field bullets", err)
        code, _, err = self.run_cli("decisions", "new", "--title", "Dup", "--stdin", stdin="- **Context:** a\n- **Context:** b\n")
        self.assertEqual(code, 2)
        self.assertIn("repeats", err)
        self.assertEqual(records.load(self.root, records.DECISION).entries, [])  # nothing was written

    def test_values_that_could_corrupt_the_file_are_refused(self):
        for flag, value in (("--context", "a <!-- b"), ("--context", "```\nunclosed")):
            self.assertEqual(self.run_cli("decisions", "new", "--title", "X", flag, value)[0], 2, value)

    def test_unknown_task_is_kept_as_text_and_an_ambiguous_one_is_an_error(self):
        for name in ("a", "b"):
            (self.root / f"wiki/tasks/TASK-001-{name}.md").write_text('---\nid: TASK-001\ntitle: T\nstatus: active\n---\n', encoding="utf-8")
        code, _, err = self.run_cli("decisions", "new", "--title", "Ambiguous", "--task", "TASK-001")
        self.assertEqual(code, 2)
        self.assertIn("ambiguous", err)
        self.new("decisions", "--title", "By file name", "--task", "TASK-001-a")
        self.assertIn("[[tasks/TASK-001-a]]", self.decisions.read_text(encoding="utf-8"))

    def test_new_never_refreshes_an_index_and_doctor_and_index_check_stay_green(self):
        def health():
            report = json.loads(self.run_cli("doctor", "--json")[1])
            return report["ok"], report["summary"], [(i["code"], i["path"]) for i in report["issues"]]

        self.assertEqual(self.run_cli("index", "--check")[0], 0)
        baseline = health()  # a fresh repository has its own needs-context warnings; decisions add none
        self.assertTrue(baseline[0])
        indexes = {p: p.read_bytes() for p in (self.root / "wiki").rglob("*-index.md")}
        self.new("decisions", "--title", "Green")
        self.new("lessons", "--title", "Green")
        self.assertEqual({p: p.read_bytes() for p in (self.root / "wiki").rglob("*-index.md")}, indexes)
        self.assertEqual(health(), baseline)
        self.assertEqual(self.run_cli("doctor")[0], 0)
        self.assertEqual(self.run_cli("index", "--check")[0], 0)


class ReadCommandTests(RecordsBase):
    def setUp(self):
        super().setUp()
        self.seed()

    def test_list_is_sorted_by_numeric_id_and_skips_comments_and_fences(self):
        code, out, _ = self.run_cli("decisions", "list")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual([line.split()[0] for line in lines[:-1]], ["DEC-001", "DEC-003", "DEC-010"])
        self.assertEqual(lines[0], "DEC-001  2026-08-01  Accepted               First entry")  # status padded to the widest
        self.assertEqual(lines[1], "DEC-003  2026-08-03  Superseded by DEC-010  Third entry written first")
        self.assertEqual(lines[-1], "3 decision(s) in wiki/decisions.md")
        out = self.run_cli("lessons", "list")[1]
        self.assertEqual(out.splitlines()[0], "LL-002  2026-08-01  Second lesson")  # no status column for lessons
        self.assertEqual([l.split()[0] for l in out.splitlines()[:-1]], ["LL-002", "LL-003", "LL-007"])

    def test_status_filter_limit_and_json(self):
        titles = lambda *extra: [e["id"] for e in json.loads(self.run_cli("decisions", "list", "--json", *extra)[1])["entries"]]
        self.assertEqual(titles("--status", "accepted"), ["DEC-001"])
        self.assertEqual(titles("--status", "SUPERSEDED"), ["DEC-003"])
        self.assertEqual(titles("--status", "accepted", "--status", "rejected"), ["DEC-001", "DEC-010"])
        self.assertEqual(titles("--limit", "2"), ["DEC-001", "DEC-003"])
        data = json.loads(self.run_cli("decisions", "list", "--json", "--limit", "1")[1])
        self.assertEqual((data["count"], data["returned"], data["truncated"]), (3, 1, True))
        self.assertEqual(set(data["entries"][0]), {"id", "number", "title", "date", "status", "line"})
        self.assertIn("(showing 1; use --limit 0 for all)", self.run_cli("decisions", "list", "--limit", "1")[1])
        self.assertEqual(self.run_cli("decisions", "list", "--limit", "-1")[0], 2)
        self.assertEqual(self.run_cli("lessons", "list", "--status", "x")[0], 2)  # lessons have no status

    def test_bare_commands_print_only_the_list_in_text_and_json(self):
        for bare, listing in ((("decisions",), ("decisions", "list")), (("decision",), ("decisions", "list")),
                              (("lessons",), ("lessons", "list")), (("lesson",), ("lessons", "list"))):
            code, out, err = self.run_cli(*bare)
            self.assertEqual((code, err), (0, ""))
            help_text = cli(bare[0], "--help")[1]
            self.assertTrue(help_text.startswith(f"usage: lliki {listing[0]}"))
            self.assertEqual(out, self.run_cli(*listing)[1])
            as_json = self.run_cli(*bare, "--json")[1]
            self.assertTrue(as_json.startswith("{"))
            self.assertEqual(json.loads(as_json), json.loads(self.run_cli(*listing, "--json")[1]))

    def test_empty_files_list_nothing(self):
        self.seed(decisions="# Architecture Decision Log\n", lessons="# Lessons\n")
        self.assertIn("No decisions.\n0 decision(s) in wiki/decisions.md", self.run_cli("decisions")[1])
        self.assertIn("No lessons.\n0 lesson(s) in wiki/lessons_learned.md", self.run_cli("lessons", "list")[1])
        self.assertEqual(json.loads(self.run_cli("lessons", "--json")[1])["entries"], [])

    def test_missing_file_is_a_clear_error(self):
        self.decisions.unlink()
        code, out, err = self.run_cli("decisions")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("run lliki init/update first", err)

    def test_show_prints_the_entry_by_flexible_id(self):
        for ref in ("DEC-003", "dec-3", "3", "003"):
            code, out, _ = self.run_cli("decisions", "show", ref)
            self.assertEqual(code, 0, ref)
            self.assertTrue(out.startswith("## DEC-003: Third entry written first\n"), ref)
            self.assertNotIn("DEC-001: First", out)
        out = self.run_cli("decision", "show", "DEC-001")[1]
        self.assertIn("## DEC-099: not an entry", out)  # the fenced sample stays inside DEC-001
        self.assertTrue(out.rstrip().endswith("- **Decision:** Start."))
        data = json.loads(self.run_cli("lessons", "show", "LL-007", "--json")[1])
        self.assertEqual((data["id"], data["title"], data["date"]), ("LL-007", "Highest lesson", "2026-09-29"))
        self.assertEqual(data["fields"]["Observed behavior"], "Needle in the haystack.")
        for ref, expect in (("DEC-077", "No such decision"), ("LL-1", "not a decision id"), ("banana", "Give a decision id")):
            code, _, err = self.run_cli("decisions", "show", ref)
            self.assertEqual(code, 2, ref)
            self.assertIn(expect, err)
        self.assertEqual(self.run_cli("lessons", "show", "LL-001")[0], 2)  # only the commented template

    def test_show_the_last_entry_excludes_trailing_comments(self):
        text = self.run_cli("lessons", "show", "LL-003")[1]
        self.assertNotIn("<!--", text)
        self.assertNotIn("LL-001", text)

    def test_search_is_scoped_to_the_file_ranked_and_normalized(self):
        code, out, _ = self.run_cli("lessons", "search", "needle")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("LL-007  score "))
        self.assertIn("matched: body", out)
        self.assertIn("Needle in the haystack.", out)
        self.assertTrue(out.rstrip().endswith("1 result(s) in wiki/lessons_learned.md"))
        out = self.run_cli("decisions", "search", "DEC-010")[1]  # an id is matched too, and DEC-003 mentions it in its status
        self.assertEqual([line.split()[0] for line in out.splitlines() if line.startswith("DEC-")], ["DEC-010", "DEC-003"])
        data = json.loads(self.run_cli("decisions", "search", "beginning", "start", "--json")[1])  # several terms: all must occur
        self.assertEqual([r["id"] for r in data["results"]], ["DEC-001"])
        self.assertEqual(set(data), {"schema_version", "kind", "query", "location", "total", "returned", "truncated", "results", "warnings"})
        self.assertEqual(set(data["results"][0]), {"id", "number", "title", "date", "status", "line", "score", "matched", "snippet"})
        self.assertEqual(json.loads(self.run_cli("decisions", "search", "ENTRY", "--json")[1])["total"], 3)  # case-insensitive
        self.assertEqual(len(json.loads(self.run_cli("decisions", "search", "entry", "--limit", "1", "--json")[1])["results"]), 1)
        # the score is the one of `lliki search` (title weight 10 plus body occurrences)
        self.assertIn("score ", self.run_cli("decisions", "search", "first")[1])

    def test_search_without_matches_exits_zero_and_bad_usage_exits_two(self):
        code, out, _ = self.run_cli("decisions", "search", "zzzzqqq")
        self.assertEqual((code, out.strip()), (0, "No matches."))
        self.assertEqual(json.loads(self.run_cli("lessons", "search", "zzzzqqq", "--json")[1])["results"], [])
        self.assertEqual(self.run_cli("decisions", "search", "--limit", "-1", "x")[0], 2)
        self.assertEqual(self.run_cli("decisions", "search", "!!!")[0], 2)  # no searchable terms
        self.assertEqual(self.run_cli("decisions", "search")[0], 2)

    def test_search_ignores_commented_template_text_and_fenced_headings(self):
        self.assertEqual(json.loads(self.run_cli("lessons", "search", "What happened", "--json")[1])["total"], 0)
        self.assertEqual(json.loads(self.run_cli("decisions", "search", "not an entry", "--json")[1])["results"][0]["id"], "DEC-001")

    def test_list_search_and_show_are_read_only(self):
        before = tree_hash(self.root)
        for argv in (("decisions", "list"), ("decisions",), ("decision", "--json"), ("lessons", "list", "--json"),
                     ("lessons", "search", "needle"), ("decisions", "search", "entry", "--json"),
                     ("decisions", "show", "DEC-001"), ("lessons", "show", "LL-002", "--json"), ("lesson",)):
            self.assertEqual(self.run_cli(*argv)[0], 0, argv)
            self.assertEqual(tree_hash(self.root), before, argv)


class RealRepositoryFilesTests(unittest.TestCase):
    """The parser reads this repository's own (large, evolved) record files."""

    def test_the_repository_decision_and_lesson_files_are_parsed_in_numeric_order(self):
        root = Path(__file__).resolve().parents[1]
        for kind in (records.DECISION, records.LESSON):
            entries = records.load(root, kind).entries
            self.assertGreater(len(entries), 5, kind.name)
            self.assertEqual([e.number for e in entries], sorted(e.number for e in entries))
            self.assertEqual(len({e.number for e in entries}), len(entries), "ids are unique")
            self.assertEqual(records.next_number(entries), max(e.number for e in entries) + 1)
        self.assertNotIn("Lesson title", [e.title for e in records.load(root, records.LESSON).entries])  # the commented template


if __name__ == "__main__":
    unittest.main()
