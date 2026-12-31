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
import shlex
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


    def test_body_only_and_path_words_are_not_matches(self):
        # Review B 3: "Release notes layout" matched a note titled "Coffee"
        # because every note path contains wiki/notes/. Only title, tags and
        # headings may match, so neither the folder nor body text triggers.
        self.new_note("Coffee", "--index")
        task = self.new_task("Release notes layout")
        self.assertEqual(self.notices(self.context(task)), [])
        note = self.new_note("Zebra habits", "--index")
        path = self.root / note
        path.write_text(
            path.read_text(encoding="utf-8")
            + "\nOnly issues appear after each feed, and the meter drifts too.\n",
            encoding="utf-8",
        )
        task = self.new_task("Only issues after each meter drift check")
        self.assertEqual(self.notices(self.context(task)), [])

    def test_common_tag_words_do_not_match_every_note(self):
        # Task tags go through the common-word list: a task tagged wiki and
        # notes must not match notes whose title holds only those words.
        self.new_note("Wiki notes overview", "--index")
        code, out, err = self.make("task", "-n", "Deploy page refresh", "--tag", "wiki,notes", "--json")
        self.assertEqual(code, 0, err)
        task = json.loads(out)["id"]
        self.assertEqual(self.notices(self.context(task)), [])

    def run_printed(self, command: str) -> str:
        argv = shlex.split(command)
        self.assertEqual(argv[0], "lliki")
        code, out, err = self.make(*argv[1:])
        self.assertEqual(code, 0, f"{command}\n{err}")
        return out

    def test_printed_commands_work_as_printed(self):
        # Review B 4: both commands in the notice, copied exactly as printed,
        # reach every note the notice names.
        self.new_note("Meter drift is 3 percent at cold start", "--index")
        self.new_note("Drift of the meter after warm start", "--index")
        task = self.new_task("Meter drift calibration study")
        notice = self.notices(self.context(task))[0]
        named = re.findall(r"wiki/notes/[\w.-]+\.md", notice.split(":")[1].split("Find")[0])
        self.assertTrue(named)
        search_cmd = re.search(r'lliki search "[^"]+" --scope notes\b[^;]*', notice).group(0)
        out = self.run_printed(search_cmd)
        for path in named:
            self.assertIn(path, out, search_cmd)
        export_cmd = notice[notice.index("lliki context"):]
        markdown = self.run_printed(export_cmd)
        for path in named:
            self.assertIn(path, markdown, export_cmd)

    def test_no_search_command_when_notes_share_no_terms(self):
        # Two notes match on disjoint task words: one search cannot find both,
        # so the notice names the files and gives only the export command.
        self.new_note("Meter drift is 3 percent", "--index")
        self.new_note("Calibration study worksheet", "--index")
        task = self.new_task("Meter drift calibration study")
        notice = self.notices(self.context(task))[0]
        self.assertNotIn("Find them with", notice)
        self.assertIn("Export them with", notice)
        paths = re.findall(r'--include "(wiki/notes/[^"]+)"', notice)
        self.assertEqual(len(paths), 2)
        markdown = self.run_printed(notice[notice.index("lliki context"):])
        for path in paths:
            self.assertIn(path, markdown)

    def test_include_private_carries_the_flag_in_both_commands(self):
        self.new_note("Private meter drift calibration diary", "--private")
        task = self.new_task("Meter drift calibration study")
        notice = self.notices(self.context(task, "--include-private"))[0]
        self.assertIn("--include-private", notice)
        search_cmd = re.search(r'lliki search "[^"]+" --scope notes --include-private --limit 0', notice).group(0)
        out = self.run_printed(search_cmd)
        self.assertIn("private-meter-drift", out)
        export_cmd = notice[notice.index("lliki context"):]
        self.assertIn("--include-private", export_cmd)
        markdown = self.run_printed(export_cmd)
        self.assertIn("wiki/notes/2026-12-31-private-meter-drift-calibration-diary.md", markdown)

    def test_printed_search_covers_more_than_its_default_page(self):
        # Review B2-3: search stops at 20 results; with 40 matching notes the
        # printed command must still find the named ones (--limit 0).
        for i in range(40):
            self.new_note(f"Meter drift gauge reading number {i}", "--index")
        task = self.new_task("Meter drift calibration study")
        notice = self.notices(self.context(task))[0]
        self.assertIn("40 note(s)", notice)
        self.assertIn("--limit 0", notice)
        named = re.findall(r"wiki/notes/[\w.-]+\.md", notice.split(":")[1].split("Find")[0])
        self.assertEqual(len(named), 3)
        search_cmd = re.search(r'lliki search "[^"]+" --scope notes --limit 0', notice).group(0)
        out = self.run_printed(search_cmd)
        for path in named:
            self.assertIn(path, out, search_cmd)

    def test_undecided_private_forms_keep_the_notice_shut(self):
        # The shared reader (DEC-074) treats any non-clearly-false private key
        # as private: a trailing comment and an odd word both count. Without
        # --include-private nothing may reveal these notes.
        for rel, value in (("wiki/notes/a-true-comment.md", "true  # note"),
                           ("wiki/notes/b-on.md", "on")):
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "---\ntitle: \"Meter drift calibration diary\"\n"
                f"private: {value}\n---\n\n# Meter drift calibration diary\n",
                encoding="utf-8",
            )
        task = self.new_task("Meter drift calibration study")
        data = self.context(task)
        self.assertEqual(self.notices(data), [])
        shown = self.context(task, "--include-private")
        notice = self.notices(shown)[0]
        self.assertIn("2 note(s)", notice)
        self.assertIn("a-true-comment.md", notice)
        self.assertIn("b-on.md", notice)

    def test_stale_note_is_labelled_in_the_notice(self):
        note = self.new_note("Meter drift was 9 percent", "--index")
        code, _, err = self.make("doc", "stale", note, "--reason", "Recalibrated since", "--json")
        self.assertEqual(code, 0, err)
        task = self.new_task("Meter drift calibration study")
        notice = self.notices(self.context(task))[0]
        self.assertIn(f"{note} (stale)", notice)


if __name__ == "__main__":
    unittest.main()
