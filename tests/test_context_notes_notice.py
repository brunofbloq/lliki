"""KI-008 (TASK-128): context notices matching notes it left out.

``lliki context --task`` selects by rank from the ``docs`` scope only, so a
matching note in ``wiki/notes`` used to disappear in silence: no item, no
``omitted`` entry, no warning. The fix adds one notice to ``warnings`` (in the
Markdown and JSON alike) naming the visible matching notes and the command that
finds them. Notes are still never exported, ranking does not change, and the
notice never appears without a real match nor reveals a private note without
``--include-private``. These tests fail on ``42df3af`` (silence) and pass with
the fix.
"""
from __future__ import annotations

import json
import re
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome


NOTE_NOTICE = re.compile(r"note\(s\) in wiki/notes match the task but were not considered")


class ContextNotesNoticeTests(IsolatedHome):
    """The matching-notes notice of ``lliki context``."""

    def context(self, task: str, *argv: str) -> dict:
        code, out, err = self.make("context", "--task", task, "--format", "json", *argv)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def notices(self, data: dict) -> list:
        return [w for w in data["warnings"] if NOTE_NOTICE.search(w)]

    def new_note(self, text: str, *argv: str) -> str:
        code, out, err = self.make("note", "-n", text, *argv, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)["path"]

    def new_task(self, title: str) -> str:
        code, out, err = self.make("task", "-n", title, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)["id"]

    def test_matching_note_is_noticed_with_the_command_that_finds_it(self):
        note = self.new_note("Meter drift is 3 percent at cold start", "--index")
        task = self.new_task("Meter drift calibration study")
        data = self.context(task)
        notice = self.notices(data)[0]
        self.assertIn(note, notice)
        self.assertIn('lliki search "meter drift" --scope notes', notice)
        self.assertIn(f"--task {task}", notice)
        # a notice only: the note is not exported and nothing was omitted
        self.assertEqual([i["path"] for i in data["items"] if "notes" in i["path"]], [])
        self.assertEqual(data["omitted"], [])

    def test_markdown_shows_the_notice(self):
        self.new_note("Meter drift is 3 percent at cold start", "--index")
        task = self.new_task("Meter drift calibration study")
        code, out, err = self.make("context", "--task", task)
        self.assertEqual(code, 0, err)
        line = next(l for l in out.splitlines() if NOTE_NOTICE.search(l))
        self.assertTrue(line.startswith("- WARNING: "), line)

    def test_many_matches_name_three_and_count_the_rest(self):
        paths = [self.new_note(f"Meter drift note {n} about the gauge", "--index") for n in range(5)]
        task = self.new_task("Meter drift calibration study")
        data = self.context(task)
        notice = self.notices(data)[0]
        self.assertIn("5 note(s)", notice)
        self.assertIn("and 2 more", notice)
        for path in paths[:3]:
            self.assertIn(path, notice)

    def test_private_notes_are_never_revealed_without_include_private(self):
        # The private note is the only match: without --include-private nothing
        # may reveal it - no title, path or count that includes it.
        self.new_note("Private meter drift calibration diary", "--private")
        task = self.new_task("Meter drift calibration study")
        data = self.context(task)
        self.assertEqual(self.notices(data), [])
        for warning in data["warnings"]:
            self.assertNotIn("wiki/notes/", warning)
            self.assertNotIn("diary", warning)
        shown = self.context(task, "--include-private")
        notice = self.notices(shown)[0]
        self.assertIn("1 note(s)", notice)
        self.assertIn("wiki/notes/", notice)

    def test_common_words_alone_do_not_trigger_a_notice(self):
        # Every title word is a ranking stopword: no terms, no notice.
        self.new_note("Commands update the wiki support feature", "--index")
        task = self.new_task("Update the wiki support commands")
        data = self.context(task)
        self.assertEqual(self.notices(data), [])

    def test_a_single_matching_term_is_not_a_match(self):
        # Only "meter" matches; the gate needs two distinct terms or a task tag.
        self.new_note("The water meter was checked at sea", "--index")
        task = self.new_task("Meter drift calibration study")
        data = self.context(task)
        self.assertEqual(self.notices(data), [])

    def test_linked_note_does_not_count(self):
        note = self.new_note("Meter drift is 3 percent at cold start", "--index")
        task = self.new_task("Meter drift calibration study")
        task_file = next((self.root / "wiki" / "tasks").glob("TASK-*.md"))
        text = task_file.read_text(encoding="utf-8")
        task_file.write_text(text + f"\nSee [[{note[:-3].split('wiki/')[1]}]].\n", encoding="utf-8")
        data = self.context(task)
        self.assertEqual(self.notices(data), [])
        self.assertIn(note, [i["path"] for i in data["items"]])

    def test_included_note_does_not_count(self):
        note = self.new_note("Meter drift is 3 percent at cold start", "--index")
        task = self.new_task("Meter drift calibration study")
        data = self.context(task, "--include", note)
        self.assertEqual(self.notices(data), [])

    def test_without_matching_notes_nothing_changes(self):
        self.new_note("Totally unrelated beacon timing log", "--index")
        task = self.new_task("Meter drift calibration study")
        data = self.context(task)
        self.assertEqual(self.notices(data), [])
        self.assertEqual(
            sorted(data),
            ["budget", "items", "omitted", "options", "references", "schema_version", "task", "warnings"],
        )


if __name__ == "__main__":
    unittest.main()
