"""TASK-099: lesson types, one known-issues list, doc path and supersession checks,
completion advisories. Advisory only: nothing here rewrites a maintained document."""
from __future__ import annotations

import hashlib
import json
import re
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome, git, mark_private, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, mark_private, snapshot

from lliki.core import docrefs

ROOT = Path(__file__).resolve().parents[1]


def codes(data):
    return [(issue["code"], issue["path"], issue.get("detail")) for issue in data["issues"]]


class LessonTypeTests(IsolatedHome):
    def lessons(self):
        return (self.root / "wiki" / "lessons_learned.md").read_text(encoding="utf-8")

    def test_typed_and_untyped_lessons_are_written_and_listed(self):
        code, out, err = self.make("lessons", "new", "--title", "Typed", "--type", "pitfall", "--json")
        self.assertEqual(code, 0, err)
        code, _, err = self.make("lessons", "new", "--title", "Untyped")
        self.assertEqual(code, 0, err)
        text = self.lessons()
        self.assertEqual(len(re.findall(r"^- \*\*Type:\*\* pitfall$", text, re.MULTILINE)), 1)
        self.assertIn("## LL-002: Untyped", text)
        entries = json.loads(self.make("lessons", "list", "--json")[1])["entries"]
        self.assertEqual([(e["id"], e.get("type")) for e in entries], [("LL-001", "pitfall"), ("LL-002", None)])

    def test_filter_keeps_only_that_type_and_leaves_out_untyped(self):
        self.make("lessons", "new", "--title", "A", "--type", "pitfall")
        self.make("lessons", "new", "--title", "B", "--type", "confirmed_behavior")
        self.make("lessons", "new", "--title", "C")
        code, out, _ = self.make("lessons", "list", "--type", "confirmed behaviour", "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([e["id"] for e in data["entries"]], ["LL-002"])
        self.assertEqual(data["filter"], {"type": "confirmed behaviour"})
        code, _, _ = self.make("lessons", "list", "--type", "failed-approach")
        self.assertEqual(code, 0)

    def test_spellings_are_normalized(self):
        for given, stored in (("Failed-Approach", "failed approach"), ("confirmed behavior", "confirmed behaviour"),
                              ("PITFALL", "pitfall")):
            with self.subTest(given=given):
                self.make("lessons", "new", "--title", given, "--type", given)
                self.assertIn(f"- **Type:** {stored}", self.lessons())

    def test_invalid_type_is_refused_and_nothing_is_written(self):
        self.make("lessons", "new", "--title", "Seed")
        before = snapshot(self.root)
        code, _, err = self.make("lessons", "new", "--title", "Bad", "--type", "opinion")
        self.assertEqual(code, 2)
        self.assertIn("--type must be one of", err)
        self.assertEqual(snapshot(self.root), before)
        code, _, _ = self.make("lessons", "list", "--type", "opinion")
        self.assertEqual(code, 2)

    def test_type_is_refused_for_decisions(self):
        # argparse rejects the unknown option for decisions (usage error, exit 2)
        with self.assertRaises(SystemExit) as raised:
            self.make("decisions", "new", "--title", "X", "--type", "pitfall")
        self.assertEqual(raised.exception.code, 2)

    def test_body_type_bullet_is_validated_and_normalized(self):
        body = self.root / "body.md"
        body.write_text("- **Type:** Pitfall\n- **Observed behavior:** seen\n", encoding="utf-8")
        code, _, err = self.make("lessons", "new", "--title", "From body", "--file", str(body))
        self.assertEqual(code, 0, err)
        self.assertIn("- **Type:** pitfall", self.lessons())
        body.write_text("- **Type:** nonsense\n", encoding="utf-8")
        code, _, _ = self.make("lessons", "new", "--title", "Bad body", "--file", str(body))
        self.assertEqual(code, 2)


class KnownIssuesTemplateTests(IsolatedHome):
    def test_known_issues_is_a_create_only_template_that_is_not_a_task(self):
        path = self.root / "wiki" / "tasks" / "known-issues.md"
        self.assertTrue(path.is_file())
        self.assertFalse(path.read_text(encoding="utf-8").startswith("---"))
        code, out, _ = self.make("tasks", "list", "--json")
        self.assertEqual(code, 0)
        self.assertNotIn("known-issues", out)

    def test_missing_known_issues_keeps_plain_doctor_at_exit_zero(self):
        # A repository upgraded without `lliki update` is not broken: plain doctor stays 0.
        (self.root / "wiki" / "tasks" / "known-issues.md").unlink()
        code, out, _ = self.make("doctor", "--json")
        self.assertEqual(code, 0, out)
        severities = [i["severity"] for i in json.loads(out)["issues"]
                      if (i["code"], i["path"]) == ("missing-file", "wiki/tasks/known-issues.md")]
        self.assertEqual(severities, ["warning"])

    def test_other_missing_managed_files_are_still_errors(self):
        (self.root / "wiki" / "decisions.md").unlink()
        code, out, _ = self.make("doctor", "--json")
        self.assertEqual(code, 2)
        self.assertIn(("missing-file", "wiki/decisions.md", None), codes(json.loads(out)))

    def test_update_recreates_a_missing_known_issues_file_and_keeps_edits(self):
        path = self.root / "wiki" / "tasks" / "known-issues.md"
        path.unlink()
        self.assertIn(("missing-file", "wiki/tasks/known-issues.md", None), codes(json.loads(self.make("doctor", "--json")[1])))
        self.assertEqual(self.make("update", "--json")[0], 0)
        self.assertTrue(path.is_file())
        path.write_text("# Known Issues\n\nkept\n", encoding="utf-8")
        self.assertEqual(self.make("update", "--json")[0], 0)
        self.assertIn("kept", path.read_text(encoding="utf-8"))


class DocPathDoctorTests(IsolatedHome):
    def write_doc(self, body: str, name: str = "paths.md") -> None:
        (self.root / "wiki" / "docs" / name).write_text(body, encoding="utf-8")

    def doc_issues(self):
        data = json.loads(self.make("doctor", "--json")[1])
        return sorted(detail for code, path, detail in codes(data) if code == "doc-missing-path")

    def link_issues(self):
        data = json.loads(self.make("doctor", "--json")[1])
        return sorted(detail for code, path, detail in codes(data) if code == "doc-missing-link")

    def test_missing_live_reference_is_reported_and_common_false_positives_are_not(self):
        (self.root / "src").mkdir()
        (self.root / "src" / "present.py").write_text("x = 1\n", encoding="utf-8")
        self.write_doc(
            "# Paths\n\n"
            "Live: `src/gone.py` is the entry point.\n\n"
            "Present: `src/present.py` exists.\n\n"
            "```text\nfenced/only.py appears in a code block\n```\n\n"
            "For example `src/illustration.py` is one name.\n\n"
            "Placeholder `src/<name>.py`, glob `src/*.py`, dotted `src/...py`, the pair `and/or`.\n\n"
            "Link to [the spec](https://example.invalid/spec.md) and [relative](../tasks/x.md).\n\n"
            "Generated and local: `.git/config`, `wiki/tasks/scratchpad.md`, `wiki/templates/docs/`.\n\n"
            "Legacy: `wiki/index.md` was renamed.\n\n"
            "Do not create `wiki/tasks/archive/`.\n"
        )
        self.assertEqual(self.doc_issues(), ["src/gone.py"])

    def test_markdown_link_is_resolved_from_the_document_folder(self):
        (self.root / "wiki" / "docs" / "examples").mkdir()
        (self.root / "wiki" / "docs" / "examples" / "shared.md").write_text("ok\n", encoding="utf-8")
        self.write_doc("Link [shared](examples/shared.md) resolves from this folder.\n")
        self.assertEqual(self.doc_issues(), [])
        self.assertEqual(self.link_issues(), [])
        self.write_doc("Link [gone](examples/gone.md) is broken.\n")
        self.assertEqual(self.doc_issues(), [], "a link target is not reported as doc-missing-path")
        self.assertEqual(self.link_issues(), ["examples/gone.md"])

    def test_fix_clears_the_warning(self):
        self.write_doc("Live: `src/gone.py`.\n")
        self.assertEqual(self.doc_issues(), ["src/gone.py"])
        (self.root / "src").mkdir()
        (self.root / "src" / "gone.py").write_text("", encoding="utf-8")
        self.assertEqual(self.doc_issues(), [])

    def test_only_maintained_docs_are_checked(self):
        self.write_doc("Live: `src/gone.py`.\n")
        (self.root / "wiki" / "notes.md").write_text("Live: `src/gone.py`.\n", encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertEqual([path for code, path, _ in codes(data) if code == "doc-missing-path"], ["wiki/docs/paths.md"])


class RelativeLinkParserTests(unittest.TestCase):
    """TASK-145: relative Markdown links outside code, comments and examples."""

    def test_inline_links_and_images_outside_code_comments_and_examples_are_read(self):
        text = (
            "Real [guide](missing-guide.md), [up](../docs/gone.md), [a](x.md#part), "
            "[space](my%20file.md), [angle](<my file.md>), [title](y.md \"Title\"), "
            "![image](img.png).\n"
            "Silent [web](https://host.invalid/a.md), [mail](mailto:a@b.invalid), "
            "[anchor](#part), `[code](gone.md)`.\n"
            "<!-- [comment](gone.md)\nand [more](gone.md) -->\n"
            "```\n[fenced](gone.md)\n```\n\n"
            "For example [shown](illustration.md) stays silent.\n"
            "Placeholders [a](path/to/file.md), [b](<name>), [c](file-XX.md), [d](target), [e](file%20...).\n"
            "Reference [ref][r] and the definition [r]: gone-ref.md stay silent.\n"
        )
        self.assertEqual(docrefs.relative_links(text), [
            "missing-guide.md", "../docs/gone.md", "x.md", "my file.md", "y.md", "img.png",
        ])

    def test_anchors_only_placeholders_and_web_links_are_silent(self):
        text = (
            "[a](#x) [b](https://host.invalid/x.md) [c](mailto:a@b.invalid) "
            "[d](path/to/file.md) [e](<name>) [f](file-XX.md) [g](target)\n"
        )
        self.assertEqual(docrefs.relative_links(text), [])

    def test_indented_code_and_a_fence_inside_a_list_step_are_silent(self):
        for text in (
            "Text\n\n    [a](gone.md)\n    [b](gone/two.md)\n",
            "Text\n\n\t[a](gone.md)\n",
            "1. Step:\n\n    ```md\n    x\n\n    [a](gone.md)\n    ```\n",
            "    - a deeply indented list line [a](gone.md) is missed\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(docrefs.relative_links(text), [])

    def test_other_extensions_are_read_and_a_query_is_cut(self):
        text = "[pdf](gone.pdf) ![img](gone.jpg) [query](gone.md?x=1) [bare](gone)\n"
        # A bare word with no folder and no dot stays silent, like a placeholder.
        self.assertEqual(docrefs.relative_links(text), ["gone.pdf", "gone.jpg", "gone.md"])

    def test_a_link_inside_raw_html_is_read(self):
        self.assertEqual(docrefs.relative_links("<pre>\n[a](gone.md)\n</pre>\n"), ["gone.md"])

    def test_a_destination_with_parentheses_is_not_read(self):
        # Documented limit: a missed link is better than a wrong one.
        self.assertEqual(docrefs.relative_links("[a](file(1).md)\n"), [])


class RelativeLinkDoctorTests(IsolatedHome):
    use_git = True

    def write_doc(self, body, name="links.md"):
        (self.root / "wiki" / "docs" / name).write_text(body, encoding="utf-8")

    def link_issues(self, data=None):
        if data is None:
            data = json.loads(self.make("doctor", "--json")[1])
        return sorted((issue["code"], issue["path"], issue.get("detail"))
                      for issue in data["issues"] if issue["code"] in {"doc-missing-link", "doc-missing-path"})

    def test_both_silent_examples_are_reported_by_doctor_and_check(self):
        self.write_doc("# Links\n\n[the guide](missing-guide.md) and [two](../docs/gone.md).\n")
        expected = [
            ("doc-missing-link", "wiki/docs/links.md", "../docs/gone.md"),
            ("doc-missing-link", "wiki/docs/links.md", "missing-guide.md"),
        ]
        self.assertEqual(self.link_issues(), expected)
        code, out, err = self.make("check", "--json")
        self.assertIn(code, (1, 2), err)
        self.assertEqual(self.link_issues(json.loads(out)["doctor"]), expected)

    def test_existing_file_or_folder_is_silent_with_anchor_percent_angle_and_title(self):
        (self.root / "wiki" / "docs" / "sub").mkdir()
        (self.root / "wiki" / "docs" / "target.md").write_text("# Target\n", encoding="utf-8")
        (self.root / "wiki" / "docs" / "my file.md").write_text("# Space\n", encoding="utf-8")
        self.write_doc(
            "# Links\n\n"
            "[a](target.md#top), [b](<target.md>), [c](my%20file.md), [d](<my file.md>), "
            "[e](target.md \"The title\"), [f](sub), [g](sub/).\n\n"
            "A dead folder [h](missing-dir/) is reported.\n"
        )
        self.assertEqual(self.link_issues(), [("doc-missing-link", "wiki/docs/links.md", "missing-dir/")])

    def test_web_mail_anchor_placeholders_code_and_comments_are_silent(self):
        self.write_doc(
            "# Silent\n\n"
            "[web](https://host.invalid/a.md), [mail](mailto:a@b.invalid), [anchor](#top), "
            "`[code](gone.md)`.\n\n"
            "<!-- [comment](gone.md) -->\n\n"
            "```\n[fenced](gone.md)\n```\n\n"
            "Placeholders [a](path/to/file.md), [b](<name>), [c](file-XX.md), [d](target).\n"
        )
        self.assertEqual(self.link_issues(), [])

    def test_a_link_leaving_the_repository_is_not_followed(self):
        outside = self.root.parent / "outside.md"
        outside.write_text("outside\n", encoding="utf-8")
        self.write_doc("# Links\n\n[out](../../../outside.md).\n")
        self.assertEqual(self.link_issues(), [])
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside\n")

    def test_a_link_through_a_symlink_outside_is_not_followed(self):
        import os

        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "outside.md").write_text("outside\n", encoding="utf-8")
        try:
            os.symlink(outside, self.root / "wiki" / "docs" / "linked", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available in this environment")
        self.write_doc("# Links\n\n[through](linked/outside.md).\n")
        self.assertEqual(self.link_issues(), [])
        self.assertEqual((outside / "outside.md").read_text(encoding="utf-8"), "outside\n")

    def test_a_dead_link_gives_one_finding_and_not_doc_missing_path(self):
        self.write_doc("# Links\n\n[three](wiki/docs/gone3.md) and [again](wiki/docs/gone3.md).\n")
        self.assertEqual(self.link_issues(), [("doc-missing-link", "wiki/docs/links.md", "wiki/docs/gone3.md")])

    def test_names_are_compared_by_exact_case(self):
        (self.root / "wiki" / "docs" / "Target.md").write_text("# Target\n", encoding="utf-8")
        self.write_doc("# Links\n\n[exact](Target.md) and [other case](target.md).\n")
        self.assertEqual(self.link_issues(), [("doc-missing-link", "wiki/docs/links.md", "target.md")])

    def test_names_that_differ_only_in_unicode_form_exist(self):
        import unicodedata

        nfc = unicodedata.normalize("NFC", "caf\u00e9.md")
        nfd = unicodedata.normalize("NFD", "caf\u00e9.md")
        self.assertNotEqual(nfc, nfd)
        (self.root / "wiki" / "docs" / nfc).write_text("# Cafe\n", encoding="utf-8")
        self.write_doc(f"# Links\n\n[nfd]({nfd}) and [nfc]({nfc}).\n")
        self.assertEqual(self.link_issues(), [])

    def test_indented_code_and_a_fence_in_a_list_step_are_silent(self):
        self.write_doc(
            "# Silent\n\n"
            "1. Step:\n\n"
            "    ```md\n"
            "    x\n\n"
            "    [a](gone.md)\n"
            "    ```\n\n"
            "    [b](gone-tab.md)\n"
        )
        self.assertEqual(self.link_issues(), [])

    def test_a_dead_file_with_another_extension_is_reported_and_a_query_is_cut(self):
        self.write_doc(
            "# Links\n\n"
            "[pdf](gone.pdf), ![img](gone.jpg), [query](gone.md?x=1), [bare](gone).\n"
        )
        self.assertEqual(sorted(detail for code, _path, detail in self.link_issues()),
                         ["gone.jpg", "gone.md", "gone.pdf"])

    def test_a_missing_target_that_git_ignores_is_silent(self):
        (self.root / ".gitignore").write_text(
            (self.root / ".gitignore").read_text(encoding="utf-8") + "\nbuild/\n", encoding="utf-8")
        self.write_doc("# Links\n\n[out](../../build/o.html).\n")
        self.assertEqual(self.link_issues(), [])

    def test_a_missing_ignored_folder_is_silent(self):
        (self.root / ".gitignore").write_text(
            (self.root / ".gitignore").read_text(encoding="utf-8") + "\nbuild/\n", encoding="utf-8")
        self.write_doc("# Links\n\n[out](../../build/).\n")
        self.assertEqual(self.link_issues(), [])

    def test_a_path_inside_a_submodule_is_left_out_of_the_git_question(self):
        from unittest import mock

        from lliki.core import gitinfo

        git(self.root, "add", "-A")
        self.assertEqual(git(self.root, "commit", "-qm", "init").returncode, 0)
        head = git(self.root, "rev-parse", "HEAD").stdout.strip()
        self.assertEqual(
            git(self.root, "update-index", "--add", "--cacheinfo", f"160000,{head},sub").returncode, 0)
        (self.root / ".gitignore").write_text(
            (self.root / ".gitignore").read_text(encoding="utf-8") + "\nbuild/\n", encoding="utf-8")
        self.write_doc("# Links\n\n[sub](../../sub/gone.md), [build](../../build/o.html).\n")
        original = gitinfo.run_git
        asked = []

        def counting(root, *args, **kwargs):
            if args and args[0] == "check-ignore":
                asked.append((kwargs.get("input") or b"").decode("utf-8", "surrogateescape"))
            return original(root, *args, **kwargs)

        with mock.patch.object(gitinfo, "run_git", side_effect=counting):
            issues = self.link_issues()
        self.assertEqual(issues, [("doc-missing-link", "wiki/docs/links.md", "../../sub/gone.md")])
        self.assertEqual(len(asked), 1)
        self.assertNotIn("sub/gone.md", asked[0])
        self.assertIn("build/o.html", asked[0])

    def test_a_failed_check_ignore_keeps_the_other_answers(self):
        import subprocess
        from unittest import mock

        from lliki.core import gitinfo

        (self.root / ".gitignore").write_text(
            (self.root / ".gitignore").read_text(encoding="utf-8") + "\nbuild/\n", encoding="utf-8")
        self.write_doc("# Links\n\n[build](../../build/o.html), [gone](gone.md).\n")
        original = gitinfo.run_git

        def failing(root, *args, **kwargs):
            if args and args[0] == "check-ignore" and b"\0" in (kwargs.get("input") or b""):
                return subprocess.CompletedProcess([], 128, b"", b"fatal")
            return original(root, *args, **kwargs)

        with mock.patch.object(gitinfo, "run_git", side_effect=failing):
            issues = self.link_issues()
        self.assertEqual(issues, [("doc-missing-link", "wiki/docs/links.md", "gone.md")])

    def test_paths_through_a_symlinked_folder_are_left_out_of_the_git_question(self):
        import os
        from unittest import mock

        from lliki.core import doctor, gitinfo

        (self.root / "real").mkdir()
        try:
            os.symlink(self.root / "real", self.root / "wiki" / "docs" / "linked", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available in this environment")
        (self.root / ".gitignore").write_text(
            (self.root / ".gitignore").read_text(encoding="utf-8") + "\nbuild/\n", encoding="utf-8")
        paths = [f"wiki/docs/linked/g{i}.md" for i in range(1000)] + ["build"]
        original = gitinfo.run_git
        asked = []

        def counting(root, *args, **kwargs):
            if args and args[0] == "check-ignore":
                asked.append((kwargs.get("input") or b"").decode("utf-8", "surrogateescape"))
            return original(root, *args, **kwargs)

        with mock.patch.object(gitinfo, "run_git", side_effect=counting):
            ignored = doctor._ignored_paths(self.root, paths)
        self.assertEqual(ignored, {"build"})
        self.assertEqual(len(asked), 1)
        self.assertNotIn("linked", asked[0])

    def test_a_git_that_cannot_run_is_not_split(self):
        from unittest import mock

        from lliki.core import doctor, gitinfo

        original = gitinfo.run_git
        asked = []

        def cannot_run(root, *args, **kwargs):
            if args and args[0] == "check-ignore":
                asked.append(1)
                return None
            return original(root, *args, **kwargs)

        with mock.patch.object(gitinfo, "run_git", side_effect=cannot_run):
            ignored = doctor._ignored_paths(self.root, [f"d/g{i}.md" for i in range(40)])
        self.assertEqual(ignored, set())
        self.assertEqual(len(asked), 1)

    def test_a_whitelist_gitignore_does_not_hide_a_dead_file(self):
        (self.root / ".gitignore").write_text("*\n!*/\n!*.md\n!.gitignore\n", encoding="utf-8")
        self.write_doc("# Links\n\n[gone](gone.md), [pdf](gone.pdf).\n")
        self.assertEqual(self.link_issues(), [("doc-missing-link", "wiki/docs/links.md", "gone.md")])

    def test_git_ignore_is_asked_once_and_not_when_nothing_is_missing(self):
        from unittest import mock

        from lliki.core import gitinfo

        self.write_doc("# One\n\n[a](gone-one.md).\n", "one.md")
        self.write_doc("# Two\n\n[b](gone-two.md).\n", "two.md")
        original = gitinfo.run_git
        asked = []

        def counting(root, *args, **kwargs):
            if args and args[0] == "check-ignore":
                asked.append(args)
            return original(root, *args, **kwargs)

        with mock.patch.object(gitinfo, "run_git", side_effect=counting):
            data = json.loads(self.make("doctor", "--json")[1])
        self.assertEqual(len(asked), 1)
        self.assertEqual(sorted(detail for code, _path, detail in self.link_issues(data)),
                         ["gone-one.md", "gone-two.md"])
        asked.clear()
        self.write_doc("# One\n\nAll good.\n", "one.md")
        self.write_doc("# Two\n\nAll good.\n", "two.md")
        with mock.patch.object(gitinfo, "run_git", side_effect=counting):
            self.write_doc("# Three\n\nAll good.\n", "three.md")
            self.assertEqual(self.link_issues(), [])
        self.assertEqual(asked, [])

    def test_each_folder_is_listed_once_per_run(self):
        import os
        from unittest import mock

        from lliki.core import doctor

        (self.root / "wiki" / "docs" / "target.md").write_text("# Target\n", encoding="utf-8")
        cache = {}
        original = os.scandir
        with mock.patch("lliki.core.doctor.os.scandir", side_effect=original) as listed:
            self.assertTrue(doctor._exists_exact(self.root, "wiki/docs/target.md", cache))
            first = listed.call_count
            self.assertTrue(doctor._exists_exact(self.root, "wiki/docs/target.md", cache))
            self.assertFalse(doctor._exists_exact(self.root, "wiki/docs/other.md", cache))
            self.assertEqual(listed.call_count, first)

    def test_a_private_document_is_not_named_as_source_or_target(self):
        private_doc = self.root / "wiki" / "docs" / "secret-doc.md"
        private_doc.write_text("# Private\n\n[dead](gone.md).\n", encoding="utf-8")
        mark_private(self.root, "wiki/docs/secret-doc.md")
        (self.root / "wiki" / "notes" / "secret-note.md").write_text(
            "---\nprivate: true\n---\n# Private note\n", encoding="utf-8")
        self.write_doc("# Links\n\n[n](wiki/notes/secret-note.md).\n", "public.md")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertEqual(self.link_issues(data),
                         [("doc-missing-link", "wiki/docs/public.md", "a private file")])
        blob = json.dumps(data["issues"]).lower()
        self.assertNotIn("secret-doc", blob)
        self.assertNotIn("secret-note", blob)
        _, out, err = self.make("doctor")
        self.assertNotIn("secret-doc", out + err)
        self.assertNotIn("secret-note", out + err)

    def test_a_private_notes_own_issue_keeps_its_name(self):
        from lliki.core import doctor

        note = self.root / "wiki" / "notes" / "2026-12-31-hush.md"
        note.write_text("---\nprivate: true\n---\n# Hush\n\nSee [[docs/nowhere]].\n", encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        found = [(issue["code"], issue["path"], issue.get("detail"))
                 for issue in data["issues"] if issue["code"] == doctor.WIKI002]
        self.assertEqual(found, [(doctor.WIKI002, "wiki/notes/2026-12-31-hush.md", "docs/nowhere")])

    def test_a_private_note_name_in_a_message_about_another_file_is_hidden_in_any_case(self):
        (self.root / "wiki" / "notes" / "secret-note.md").write_text(
            "---\nprivate: true\n---\n# Private note\n", encoding="utf-8")
        self.write_doc("# Links\n\n[wrong](notes/SECRET-NOTE.md).\n", "public.md")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertEqual(self.link_issues(data),
                         [("doc-missing-link", "wiki/docs/public.md", "a private file")])
        self.assertNotIn("secret-note", json.dumps(data["issues"]).lower())

    def test_a_private_note_name_written_in_nfd_is_hidden_like_the_nfc_one(self):
        import unicodedata

        nfc = unicodedata.normalize("NFC", "caf\u00e9-note.md")
        nfd = unicodedata.normalize("NFD", "caf\u00e9-note.md")
        self.assertNotEqual(nfc, nfd)
        (self.root / "wiki" / "notes" / nfc).write_text(
            "---\nprivate: true\n---\n# Private note\n", encoding="utf-8")
        self.write_doc(f"# Links\n\n[nfd](notes/{nfd}), [nfc](notes/{nfc}).\n", "public.md")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertEqual(self.link_issues(data),
                         [("doc-missing-link", "wiki/docs/public.md", "a private file"),
                          ("doc-missing-link", "wiki/docs/public.md", "a private file")])
        blob = json.dumps(data["issues"], ensure_ascii=False).lower()
        self.assertNotIn(nfc.lower(), blob)
        self.assertNotIn(nfd.lower(), blob)

    def test_a_target_in_wiki_notes_or_wiki_raw_is_silent(self):
        self.write_doc("# Links\n\n[note](../notes/gone-note.md), [raw](../raw/tests/results.log).\n")
        self.assertEqual(self.link_issues(), [])

    def test_a_fresh_repository_has_no_link_finding(self):
        self.assertEqual(self.link_issues(), [])


class RelativeLinkOutsideGitTests(IsolatedHome):
    use_git = False

    def test_a_dead_link_is_reported_without_git(self):
        (self.root / "wiki" / "docs" / "links.md").write_text(
            "# Links\n\n[dead](gone.md).\n", encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertEqual([(issue["code"], issue["path"], issue.get("detail"))
                          for issue in data["issues"] if issue["code"] == "doc-missing-link"],
                         [("doc-missing-link", "wiki/docs/links.md", "gone.md")])


class RelativeLinkLinearTimeTests(unittest.TestCase):
    def test_a_long_line_of_brackets_links_spaces_or_backticks_is_fast(self):
        import time

        samples = (
            "[" * 65530 + " [x](a.md)",
            "](" * 32768,
            " " * 65530 + " [x](a.md)",
            "`" * 65530 + " [x](a.md)",
            "<!--" * 16380 + " [x](a.md)",
        )
        for sample in samples:
            with self.subTest(sample=sample[:2]):
                started = time.perf_counter()
                result = docrefs.relative_links(sample)
                self.assertLess(time.perf_counter() - started, 0.25)
                self.assertIsInstance(result, list)


class SupersessionTests(unittest.TestCase):
    DECISIONS = (
        "# Log\n\n"
        "## DEC-001: First\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n\n"
        "## DEC-002: Replaces the first\n\n- **Date:** 2026-01-02\n- **Status:** Accepted\n"
        "- **Consequences:** This supersedes DEC-001 entirely.\n\n"
        "## DEC-003: Narrow change\n\n- **Date:** 2026-01-03\n- **Status:** Accepted; partly superseded by DEC-004\n\n"
        "## DEC-004: Narrow change to three\n\n- **Date:** 2026-01-04\n- **Status:** Accepted\n"
        "- **Consequences:** This supersedes only a sentence of DEC-003; the rest of DEC-003 stands.\n\n"
        "## DEC-005: Not a replacement\n\n- **Date:** 2026-01-05\n- **Status:** Accepted\n"
        "- **Consequences:** This does not supersede DEC-001.\n"
    )

    def test_unmarked_replacements_are_found_and_marked_ones_are_not(self):
        found = docrefs.unmarked_supersessions(self.DECISIONS)
        self.assertEqual(found, [("DEC-002", "DEC-001", "Accepted")])

    def test_fenced_examples_do_not_supersede_or_open_blocks(self):
        text = (
            "# Log\n\n"
            "## DEC-001: First\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n"
            "- **Consequences:** Example follows.\n\n"
            "```markdown\n## DEC-009: Example\n- **Consequences:** This supersedes DEC-001.\n```\n\n"
            "## DEC-002: Real\n\n- **Date:** 2026-01-02\n- **Status:** Accepted\n"
        )
        self.assertEqual(docrefs.unmarked_supersessions(text), [])

    # Negated mentions are not replacements: a semicolon ends the clause, and a
    # "supersedes" inside a sentence that already says "not" is quoted history.
    NEGATED = (
        "# Log\n\n"
        "## DEC-001: First\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n\n"
        "## DEC-002: Scope note\n\n- **Date:** 2026-01-02\n- **Status:** Accepted\n"
        "- **Consequences:** DEC-002 supersedes nothing from DEC-001; DEC-001 stays in force.\n\n"
        "## DEC-003: Process note\n\n- **Date:** 2026-01-03\n- **Status:** Accepted\n"
        "- **Consequences:** We do not write `supersedes DEC-001` in commit titles.\n"
    )

    def test_negated_mentions_are_not_replacements(self):
        self.assertEqual(docrefs.unmarked_supersessions(self.NEGATED), [])

    def test_a_positive_claim_followed_by_a_semicolon_is_still_found(self):
        text = self.NEGATED.replace("supersedes nothing from DEC-001; DEC-001 stays in force.",
                                    "supersedes DEC-001; the old rule is replaced.")
        self.assertEqual(docrefs.unmarked_supersessions(text), [("DEC-002", "DEC-001", "Accepted")])

    @staticmethod
    def log(*sentences: str, target_status: str = "Accepted") -> str:
        body = "".join(f"- **Consequences:** {sentence}\n" for sentence in sentences)
        return (
            "# Log\n\n"
            "## DEC-001: First\n\n- **Date:** 2026-01-01\n"
            f"- **Status:** {target_status}\n\n"
            "## DEC-002: Replacement\n\n- **Date:** 2026-01-02\n- **Status:** Accepted\n"
            + body
        )

    CLAIMS = (
        "Replaces DEC-001.",
        "Supersedes parts (e.g. the limit) of DEC-001.",
        "This supersedes\n  DEC-001 entirely.",
        "With no migration, this supersedes DEC-001.",
        "It does not touch files and supersedes DEC-001.",
        "Supersedes DEC-001.",
        "Supersedes `DEC-001`.",
        "Replaces `DEC-001`.",
        "Replaces parts (e.g. the limit) of DEC-001.",
        "Supersedes [DEC-001](#dec-001).",
        "Supersedes: DEC-001",
        "This decision replaces DEC-001 completely.",
        "Supersedes the size limit in DEC-001.",
        "It replaces **DEC-001**.",
        "DEC-002 replaces DEC-001.",
        "Accepted by the team. It supersedes DEC-001 from 1.5.0 on.",
        "This extends DEC-003 and supersedes DEC-001.",
        "This decision replaces DEC-001, which was too strict.",
        "This decision replaces DEC-001 because it was too strict.",
        "This decision replaces DEC-001 for all new files.",
        "Partly supersedes DEC-001.",
        "Narrowly supersedes the part of DEC-001 that set the limit.",
        "This supersedes DEC-001 in part: the limit changes.",
        "This partly replaces DEC-001.",
        "This decision replaces DEC-001 only in part.",
        "This decision replaces DEC-001 partly.",
        "This decision replaces DEC-001 only on Windows.",
        "This replaces DEC-001's rule.",
        "This replaces DEC-001\u2019s rule.",
        "This rule supersedes DEC-001.",
        "This change replaces DEC-001.",
        "The new limit replaces DEC-001.",
        "Use a 5 MB limit, supersedes DEC-001.",
    )

    def test_claim_wordings_warn_with_the_right_two_decisions(self):
        for sentence in self.CLAIMS:
            with self.subTest(sentence=sentence):
                self.assertEqual(docrefs.unmarked_supersessions(self.log(sentence)),
                                 [("DEC-002", "DEC-001", "Accepted")])

    def test_a_claim_with_two_targets_warns_for_both(self):
        text = self.log("Supersedes DEC-001 and DEC-003.") + (
            "\n## DEC-003: Third\n\n- **Date:** 2026-01-03\n- **Status:** Accepted\n")
        self.assertEqual(docrefs.unmarked_supersessions(text),
                         [("DEC-002", "DEC-001", "Accepted"), ("DEC-002", "DEC-003", "Accepted")])

    SILENT = (
        "Supersedes nothing from DEC-001.",
        "This does not replace DEC-001.",
        "This never supersedes DEC-001.",
        "DEC-001 stays; it is not superseded.",
        "`supersedes DEC-001`",
        "<!-- This supersedes DEC-001. -->",
        "Replaces the old rule.",
        "It was superseded by DEC-001.",
        "DEC-001 was replaced by DEC-002.",
    )

    # Ordinary sentences that claim nothing. A false warning fails check --strict.
    HARMLESS = (
        "Rather than supersede DEC-001, this adds a case.",
        "A later decision may replace DEC-001.",
        "It could supersede DEC-001 one day.",
        "This does not fully replace DEC-001.",
        "This does not in any way supersede DEC-001.",
        "Nobody should replace DEC-001.",
        "If this replaces DEC-001 later, update the docs.",
        "Replaces the cache described in DEC-001.",
        "The command replaces text as DEC-001 describes.",
        "Atomic replace of the file, as in DEC-001.",
        "`update` replaces managed sections (DEC-001).",
        "No decision replaces DEC-001.",
        "Option B: replace DEC-001. Rejected.",
        "This replaces the old wording, see DEC-001 for the reason.",
        "To supersede DEC-001 we would need data.",
        "We considered replacing DEC-001 but kept it.",
        "Extends the rule without replacing DEC-001.",
        "It neither changes nor replaces DEC-001.",
        "Replaces nothing; see DEC-001.",
        "Is DEC-001 replaced? No.",
        "If a later decision replaces DEC-001, follow that one.",
        "A later decision may supersede DEC-001, but not today.",
        "The owner could supersede DEC-001 after review.",
        "No decision supersedes DEC-001 without a record.",
        "Nobody replaces DEC-001 without discussion.",
        "Neither option replaces DEC-001.",
        "It neither adds nor supersedes DEC-001.",
        "This option extends DEC-001; it does not replace it.",
        "We considered superseding DEC-001 and chose not to.",
        "Replacing DEC-001 would need a new proposal.",
        "The script replaces placeholders in DEC-001.",
        "Our tool replaces the text of DEC-001 in reports.",
        "It replaces a copy of DEC-001, not the original.",
        "The note mentions DEC-001 and replaces nothing.",
        "Update the index when DEC-001 is replaced.",
        "DEC-001 is not changed by this decision.",
        "This adds a section beside DEC-001.",
        "The example quotes DEC-001 for context.",
        "A comment in DEC-001 explains the limit.",
        "This decision depends on DEC-001.",
        "This hardly replaces DEC-001.",
        "Whoever supersedes DEC-001 must say so.",
        'An example: "supersedes DEC-001" in a sentence.',
        "Only a major version supersedes DEC-001.",
        "Until something replaces DEC-001, it applies.",
        "What replaces DEC-001 is open.",
        "This rarely supersedes DEC-001 in practice.",
        "The draft that supersedes DEC-001 was rejected.",
        "This extends DEC-001; it is wrong that it supersedes DEC-001.",
        "This entry never changes or supersedes DEC-001.",
        "Nothing in this entry extends or replaces DEC-001.",
        "We do not claim that this, as written, supersedes DEC-001.",
        "Until a new decision replaces DEC-001, keep the limit.",
        "Once a new decision replaces DEC-001, the old limit goes.",
        "After a new decision replaces DEC-001, the limit changes.",
        "Before a new decision replaces DEC-001, keep the limit.",
        "As soon as a new decision replaces DEC-001, update the docs.",
        "In case a new decision replaces DEC-001, keep a copy.",
        "If accepted, this replaces DEC-001.",
        "Rejected: a new rule that replaces DEC-001.",
        "Open question: which rule replaces DEC-001?",
        "This entry together with DEC-003 supersedes DEC-001.",
        "An entry written after DEC-003 supersedes DEC-001.",
        "DEC-099 supersedes DEC-001.",
        "This decision replaces DEC-001 nowhere.",
        "The rejected plan replaces DEC-001.",
        "Option B replaces DEC-001.",
        "The old rule replaces DEC-001.",
        "This proposed rule replaces DEC-001.",
        "Alternative: this replaces DEC-001.",
        "Option C: this replaces DEC-001.",
        "Should this decision ever pass, it replaces DEC-001.",
        "Nothing here, however, supersedes DEC-001.",
        "No option, not even this one, supersedes DEC-001.",
        "Neither rule, old or new, supersedes DEC-001.",
    )

    def test_silent_wordings_stay_silent(self):
        for sentence in self.SILENT + self.HARMLESS:
            with self.subTest(sentence=sentence):
                self.assertEqual(docrefs.unmarked_supersessions(self.log(sentence)), [])

    def test_the_options_considered_field_is_not_read(self):
        text = (
            "# Log\n\n"
            "## DEC-001: First\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n\n"
            "## DEC-002: Second\n\n- **Date:** 2026-01-02\n- **Status:** Accepted\n"
            "- **Options considered:** replaces DEC-001 fully — why not: too costly.\n"
            "- **Decision:** A new rule.\n"
        )
        self.assertEqual(docrefs.unmarked_supersessions(text), [])

    REAL_SENTENCES = {
        "DEC-007": "- **Related tasks:** [[tasks/LLIKI-050-retire-resume]], supersedes DEC-005 resume route\n",
        "DEC-037": "- **Consequences:** This supersedes only the DEC-017 sentence about `--filename`.\n",
        "DEC-044": ("- **Consequences:** Narrowly supersedes the part of DEC-009 that made a bare "
                    "`tasks` refresh the index and the bare-`notes` usage hint of DEC-042.\n"),
        "DEC-048": ("- **Decision:** This supersedes the sentence in DEC-047 that the contract version "
                    "stays `0.9`; the rest of DEC-047 stands.\n"),
        "DEC-049": ("- **Decision:** This supersedes the `version --json` clause of DEC-035; the rest of "
                    "DEC-035 stands.\n"),
        "DEC-069": ("- **Decision:** This supersedes the overview and the \"`lliki --help` lists all "
                    "commands\" part of DEC-008, and the part of DEC-042 that `lliki --help` itself lists "
                    "every command; the rest of both stays.\n"),
        "DEC-070": "- **Decision:** Partly supersedes DEC-046 on command placement.\n",
        "DEC-074": "- **Decision:** This supersedes DEC-014 in part: only notes can be `private: true`.\n",
    }

    def test_the_real_decision_sentences_are_found(self):
        ids = ("DEC-005", "DEC-007", "DEC-008", "DEC-009", "DEC-014", "DEC-017", "DEC-035",
               "DEC-037", "DEC-042", "DEC-044", "DEC-046", "DEC-047", "DEC-048", "DEC-049",
               "DEC-069", "DEC-070", "DEC-074")
        log = "# Log\n\n"
        for ident in ids:
            log += (f"## {ident}: Entry\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n"
                    + self.REAL_SENTENCES.get(ident, "") + "\n")
        self.assertEqual(docrefs.unmarked_supersessions(log), [
            ("DEC-007", "DEC-005", "Accepted"),
            ("DEC-037", "DEC-017", "Accepted"),
            ("DEC-044", "DEC-009", "Accepted"),
            ("DEC-044", "DEC-042", "Accepted"),
            ("DEC-048", "DEC-047", "Accepted"),
            ("DEC-049", "DEC-035", "Accepted"),
            ("DEC-069", "DEC-008", "Accepted"),
            ("DEC-069", "DEC-042", "Accepted"),
            ("DEC-070", "DEC-046", "Accepted"),
            ("DEC-074", "DEC-014", "Accepted"),
        ])

    def test_the_subject_before_the_verb_is_credited(self):
        text = self.log("DEC-003 supersedes DEC-001.") + (
            "\n## DEC-003: Third\n\n- **Date:** 2026-01-03\n- **Status:** Accepted\n")
        self.assertEqual(docrefs.unmarked_supersessions(text), [("DEC-003", "DEC-001", "Accepted")])

    def test_an_unclear_subject_is_silent_rather_than_credited_to_the_wrong_entry(self):
        text = self.log("DEC-003, which is newer, supersedes DEC-001.") + (
            "\n## DEC-003: Third\n\n- **Date:** 2026-01-03\n- **Status:** Accepted\n")
        self.assertEqual(docrefs.unmarked_supersessions(text), [])

    def test_two_claims_do_not_share_their_objects(self):
        text = self.log("DEC-003 supersedes DEC-001 and DEC-004 replaces DEC-002.") + (
            "\n## DEC-003: Third\n\n- **Date:** 2026-01-03\n- **Status:** Accepted\n"
            "\n## DEC-004: Fourth\n\n- **Date:** 2026-01-04\n- **Status:** Accepted\n")
        self.assertEqual(docrefs.unmarked_supersessions(text),
                         [("DEC-003", "DEC-001", "Accepted"), ("DEC-004", "DEC-002", "Accepted")])

    def test_a_target_on_the_next_line_stays_in_its_paragraph_or_list_item(self):
        self.assertEqual(docrefs.unmarked_supersessions(self.log("This supersedes\n  DEC-001 entirely.")),
                         [("DEC-002", "DEC-001", "Accepted")])
        for outside in ("This supersedes\n\nDEC-001 entirely.", "This supersedes\n- DEC-001 entirely."):
            with self.subTest(outside=outside):
                self.assertEqual(docrefs.unmarked_supersessions(self.log(outside)), [])

    def test_status_shown_as_replaced_or_partly_superseded_is_accepted(self):
        from lliki.core import search as knowledge_search

        marked = (
            "Superseded by DEC-002", "**Superseded** by DEC-002", "_Superseded_ by DEC-002",
            "Superseded_by DEC-002", "SupersededBy",
            "Accepted; partly superseded by DEC-002", "Superseded in part by DEC-002",
        )
        for status in marked:
            with self.subTest(status=status):
                self.assertEqual(docrefs.unmarked_supersessions(self.log("Supersedes DEC-001.", target_status=status)), [])
        self.assertTrue(knowledge_search.is_replaced_status("Superseded by DEC-002"))
        self.assertFalse(knowledge_search.is_replaced_status("Accepted; partly superseded by DEC-002"))


class SupersessionDoctorTests(IsolatedHome):
    def test_doctor_does_not_warn_about_a_negated_mention(self):
        (self.root / "wiki" / "decisions.md").write_text(SupersessionTests.NEGATED, encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertFalse([c for c in codes(data) if c[0] == "decision-supersession-unmarked"], codes(data))

    def test_doctor_warns_and_clears_after_the_status_is_marked(self):
        path = self.root / "wiki" / "decisions.md"
        path.write_text(SupersessionTests.DECISIONS, encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertIn(("decision-supersession-unmarked", "wiki/decisions.md",
                       "DEC-002 supersedes DEC-001, whose Status does not say superseded"), codes(data))
        path.write_text(SupersessionTests.DECISIONS.replace(
            "## DEC-001: First\n\n- **Date:** 2026-01-01\n- **Status:** Accepted",
            "## DEC-001: First\n\n- **Date:** 2026-01-01\n- **Status:** Superseded by DEC-002"), encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertFalse([c for c in codes(data) if c[0] == "decision-supersession-unmarked"])

    def test_doctor_warning_names_the_decision_credited_by_the_sentence(self):
        text = SupersessionTests.log("DEC-003 supersedes DEC-001.") + (
            "\n## DEC-003: Third\n\n- **Date:** 2026-01-03\n- **Status:** Accepted\n")
        (self.root / "wiki" / "decisions.md").write_bytes(text.encode("utf-8"))
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertIn(("decision-supersession-unmarked", "wiki/decisions.md",
                       "DEC-003 supersedes DEC-001, whose Status does not say superseded"), codes(data))


class SupersessionLinearTimeTests(unittest.TestCase):
    def test_doubling_a_long_hostile_text_at_most_doubles_the_time(self):
        import time

        def text(repeats: int) -> str:
            return SupersessionTests.log("This supersedes DEC-001. " * repeats)

        def best(sample: str) -> float:
            times = []
            for _ in range(3):
                started = time.perf_counter()
                docrefs.unmarked_supersessions(sample)
                times.append(time.perf_counter() - started)
            return min(times)

        small = best(text(2000))
        large = best(text(4000))
        self.assertLessEqual(large, small * 3 + 0.01,
                             f"doubling the text took {large / small:.1f} times as long")

    def test_long_spaces_tabs_and_brackets_after_replaces_are_linear(self):
        import time

        for label, pad in (("spaces", " " * 16000), ("tabs", "\t" * 16000), ("brackets", "[" * 16000)):
            sample = SupersessionTests.log("Replaces" + pad + "DEC-001.")
            with self.subTest(label=label):
                started = time.perf_counter()
                docrefs.unmarked_supersessions(sample)
                self.assertLess(time.perf_counter() - started, 1.0)

    def test_a_verb_far_from_the_clause_start_is_silent_and_fast(self):
        import time

        sample = SupersessionTests.log("replaces " * 8000)
        started = time.perf_counter()
        self.assertEqual(docrefs.unmarked_supersessions(sample), [])
        self.assertLess(time.perf_counter() - started, 0.5)


class CompletionAdvisoryTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        (self.root / "tool.py").write_text("print('v1')\n", encoding="utf-8")
        (self.root / "wiki" / "docs" / "tool-doc.md").write_text(
            "# Tool\n\nRun `tool.py` to start.\n\n- [ ] Verify the tool on Windows\n- [x] Document flags\n",
            encoding="utf-8")
        self.assertEqual(self.make("tasks", "-n", "# Work\n\nBody.", "--title", "Work")[0], 0)
        self.assertEqual(git(self.root, "add", "-A").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-q", "-m", "init").returncode, 0)

    def digest(self):
        return hashlib.sha256((self.root / "wiki" / "docs" / "tool-doc.md").read_bytes()).hexdigest()

    def test_advisory_names_docs_that_mention_changed_files_and_unticked_boxes(self):
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        (self.root / "tool.py").write_text("print('v2')\n", encoding="utf-8")  # working-tree change
        before = self.digest()
        code, out, err = self.make("task", "complete", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        notes = json.loads(out)["advisories"]
        self.assertTrue(any("wiki/docs/tool-doc.md names tool.py" in note for note in notes), notes)
        self.assertTrue(any("1 unticked checkbox" in note and "tool-doc.md" in note for note in notes), notes)
        self.assertEqual(self.digest(), before, "advisory must never edit the document")
        self.assertFalse(any("wiki/tasks/" in note for note in notes))

    def test_advisory_is_printed_as_note_and_absent_without_changes(self):
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        code, out, _ = self.make("task", "complete", "TASK-001")
        self.assertEqual(code, 0)
        self.assertIn("NOTE: wiki/docs/tool-doc.md has 1 unticked checkbox", out + _)

    def test_dry_run_and_non_completion_have_no_advisories(self):
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        data = json.loads(self.make("task", "standby", "TASK-001", "--json")[1])
        self.assertEqual(data["advisories"], [])


class CompletionAdvisoryOutsideGitTests(IsolatedHome):
    use_git = False

    def test_without_git_only_checkbox_notes_are_given(self):
        (self.root / "wiki" / "docs" / "todo.md").write_text("- [ ] one\n- [ ] two\n", encoding="utf-8")
        self.assertEqual(self.make("tasks", "-n", "# Solo\n\nBody.", "--title", "Solo")[0], 0)
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        code, out, err = self.make("task", "complete", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        notes = json.loads(out)["advisories"]
        self.assertTrue(any("todo.md has 2 unticked" in note for note in notes), notes)
        self.assertFalse(any("names" in note for note in notes))


if __name__ == "__main__":
    unittest.main()


class DecisionReasonTests(IsolatedHome):
    """DEC-054: every rejected option in a new decision carries its 'why not'."""

    def decisions(self):
        return (self.root / "wiki" / "decisions.md").read_text(encoding="utf-8")

    def test_new_refuses_an_option_without_a_reason_and_writes_nothing(self):
        before = self.decisions()
        code, _, err = self.make("decisions", "new", "--title", "Pick", "--options", "Use X")
        self.assertEqual(code, 2, err)
        self.assertIn("why not", err)
        self.assertEqual(self.decisions(), before)

    def test_new_writes_each_reasoned_option_joined_with_a_semicolon(self):
        code, _, err = self.make(
            "decisions", "new", "--title", "Pick",
            "--options", "Use X — why not: too slow", "--options", "Use Y — why not: no tests",
        )
        self.assertEqual(code, 0, err)
        self.assertIn(
            "- **Options considered:** Use X — why not: too slow; Use Y — why not: no tests", self.decisions()
        )

    def test_new_refuses_a_reason_that_contains_the_option_separator(self):
        before = self.decisions()
        code, _, err = self.make(
            "decisions", "new", "--title", "Pick", "--options", "Use X — why not: slow; and risky",
        )
        self.assertEqual(code, 2, err)
        self.assertIn("cannot contain '; '", err)
        self.assertEqual(self.decisions(), before)

    def test_legacy_entries_without_reasons_are_not_reported(self):
        text = self.decisions() + (
            "\n## DEC-900: Legacy\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n"
            "- **Options considered:** Plain alternative; another one\n"
        )
        (self.root / "wiki" / "decisions.md").write_text(text, encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertFalse([item for item in codes(data) if item[0] == "decision-option-without-reason"])

    def test_mixed_entry_gets_one_advisory_info_and_is_not_a_warning(self):
        before = json.loads(self.make("doctor", "--json")[1])["summary"]["warnings"]
        text = self.decisions() + (
            "\n## DEC-901: Mixed\n\n- **Date:** 2026-01-01\n- **Status:** Accepted\n"
            "- **Options considered:** Use X — why not: too slow; Use Y\n"
        )
        (self.root / "wiki" / "decisions.md").write_text(text, encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        found = [issue for issue in data["issues"] if issue["code"] == "decision-option-without-reason"]
        self.assertEqual([(issue["severity"], issue["detail"]) for issue in found], [("info", "DEC-901: Use Y")])
        self.assertEqual(data["summary"]["warnings"], before, "the advisory must not add a warning")

    def test_template_and_rules_describe_the_reasoned_format(self):
        template = (ROOT / "src" / "lliki" / "templates" / "wiki" / "decisions.md").read_text(encoding="utf-8")
        rules = (ROOT / "src" / "lliki" / "templates" / "wiki" / "wiki-rules.md").read_text(encoding="utf-8")
        self.assertIn("why not: reason", template)
        self.assertIn("why not: reason", rules)


class ReasonHelperTests(unittest.TestCase):
    def test_only_mixed_reasoned_entries_report_their_unreasoned_options(self):
        text = (
            "## DEC-010: A\n\n- **Status:** Accepted\n- **Options considered:** Plain\n\n"
            "## DEC-011: B\n\n- **Status:** Accepted\n- **Options considered:** TBD\n\n"
            "## DEC-012: C\n\n- **Status:** Accepted\n- **Options considered:** X — why not: r; Plain Y\n"
        )
        self.assertEqual(docrefs.options_without_reasons(text), [("DEC-012", "Plain Y")])

    def test_fenced_option_lines_are_ignored(self):
        text = (
            "## DEC-020: A\n\n- **Status:** Accepted\n- **Options considered:** X — why not: r\n"
            "```\n## DEC-021: Example\n- **Options considered:** Plain\n```\n"
        )
        self.assertEqual(docrefs.options_without_reasons(text), [])


class ScratchpadRuleTests(unittest.TestCase):
    """TASK-101: the scratchpad is updated after each meaningful step (rules and contract)."""
    RULE = "Update the scratchpad after each meaningful step"

    def test_rules_and_agent_contract_state_the_rule_in_template_and_repository(self):
        for path in (
            ROOT / "src" / "lliki" / "templates" / "wiki" / "wiki-rules.md",
            ROOT / "wiki" / "wiki-rules.md",
            ROOT / "src" / "lliki" / "templates" / "CLAUDE.md",
            ROOT / "CLAUDE.md",
        ):
            self.assertIn(self.RULE, path.read_text(encoding="utf-8"), path)


class LocalAgentFolderTests(IsolatedHome):
    """KI-002: Claude Code creates an untracked ``.claude/`` folder in a worktree."""
    use_git = True

    def test_a_local_claude_folder_does_not_change_the_result(self):
        (self.root / "wiki" / "docs" / "setup.md").write_text(
            "# Setup\n\nHooks go to `.claude/settings.json`, commands to `.claude/commands/x.md`.\n", encoding="utf-8")

        def missing():
            return [i.get("detail") for i in json.loads(self.make("doctor", "--json")[1])["issues"]
                    if i["code"] == "doc-missing-path"]

        self.assertEqual(missing(), [])
        (self.root / ".claude").mkdir()
        self.assertEqual(missing(), [])


class BackingMarkerParserTests(unittest.TestCase):
    def test_markers_name_their_files_and_reviewed_commit_outside_fences(self):
        text = (
            "Retries stop after three attempts. <!-- backed-by: src/a.py, tests/test_a.py; reviewed: abc1234 -->\n"
            "```\n<!-- backed-by: src/ignored.py; reviewed: abc1234 -->\n```\n"
            "No marker here.\n"
        )
        self.assertEqual(docrefs.backing_markers(text), [(["src/a.py", "tests/test_a.py"], "abc1234")])

    def test_a_marker_inside_inline_code_is_an_example(self):
        marker = "<!-- backed-by: src/a.py; reviewed: abc1234 -->"
        real = [(["src/a.py"], "abc1234")]
        for text in (f"Write `{marker}` below the claim.", f"Write ``a ` b {marker}`` here.", f"Use `x` or `{marker}`."):
            self.assertEqual(docrefs.backing_markers(text), [], text)
        for text in (f"The `retry` limit is three. {marker}", f"`a` {marker} `b`", f"A lone ` tick. {marker}",
                     f"An escaped \\` tick. {marker} `b`"):
            self.assertEqual(docrefs.backing_markers(text), real, text)

    def test_a_marker_inside_a_code_span_over_several_lines_is_an_example(self):
        marker = "<!-- backed-by: src/a.py; reviewed: abc1234 -->"
        real = [(["src/a.py"], "abc1234")]
        for text in (f"Write `claim\n{'text'} {marker}` here.", f"Write `claim {marker}\nmore` here.",
                     f"Write ``one\ntwo {marker} three\nfour`` here."):
            self.assertEqual(docrefs.backing_markers(text), [], text)
        # A code span ends with its paragraph, list item or heading, and a line that starts
        # with a comment is an HTML block, which interrupts a paragraph (CommonMark).
        for text in (f"A lone ` tick.\n\nClaim. {marker}\n\nAnother ` tick.", f"- lone ` tick\n- claim {marker}\n- lone ` tick",
                     f"# Lone ` tick\nClaim. {marker} and ` tick", f"Lone `\n```\ncode\n```\nClaim. {marker} `",
                     f"A lone ` tick.\n{marker}\nAnother ` tick."):
            self.assertEqual(docrefs.backing_markers(text), real, text)

    def test_a_marker_without_a_reviewed_commit_is_not_a_marker(self):
        self.assertEqual(docrefs.backing_markers("Claim. <!-- backed-by: src/a.py -->"), [])


class BackingMarkerDoctorTests(IsolatedHome):
    """TASK-102: a statement names the file that backs it; doctor warns (advisory) when
    that file changed after the commit where a person last reviewed the statement."""
    use_git = True

    def commit_all(self, message):
        self.assertEqual(git(self.root, "add", "-A").returncode, 0)
        self.assertEqual(git(self.root, "commit", "-q", "-m", message).returncode, 0)

    def head(self):
        return git(self.root, "rev-parse", "HEAD").stdout.strip()

    def write_doc(self, reviewed):
        (self.root / "wiki" / "docs" / "claims.md").write_text(
            "# Claims\n\nRetries stop after three attempts.\n"
            f"<!-- backed-by: src/retry.py, tests/test_retry.py; reviewed: {reviewed} -->\n", encoding="utf-8")

    def backing(self):
        data = json.loads(self.make("doctor", "--json")[1])
        return [(issue["severity"], issue["code"], issue.get("detail")) for issue in data["issues"]
                if issue["code"].startswith("doc-backing")]

    def setUp(self):
        super().setUp()
        (self.root / "src").mkdir()
        (self.root / "tests").mkdir(exist_ok=True)
        (self.root / "src" / "retry.py").write_text("ATTEMPTS = 3\n", encoding="utf-8")
        (self.root / "tests" / "test_retry.py").write_text("# test\n", encoding="utf-8")
        self.commit_all("code")

    def test_an_unchanged_backing_file_is_quiet(self):
        self.write_doc(self.head())
        self.commit_all("doc")
        self.assertEqual(self.backing(), [])

    def test_a_committed_change_after_review_warns(self):
        reviewed = self.head()
        self.write_doc(reviewed)
        self.commit_all("doc")
        (self.root / "src" / "retry.py").write_text("ATTEMPTS = 5\n", encoding="utf-8")
        self.commit_all("retry count changed")
        found = self.backing()
        self.assertEqual(found, [("warning", "doc-backing-changed", f"src/retry.py changed after its review at {reviewed}")])

    def test_an_uncommitted_change_after_review_also_warns(self):
        self.write_doc(self.head())
        self.commit_all("doc")
        (self.root / "tests" / "test_retry.py").write_text("# edited\n", encoding="utf-8")
        self.assertEqual([code for _, code, _ in self.backing()], ["doc-backing-changed"])

    def change_and_commit(self, text, message="change"):
        (self.root / "src" / "retry.py").write_text(text, encoding="utf-8")
        self.commit_all(message)

    def test_the_content_decides_not_the_history(self):
        """A revert restores the reviewed content; a squash or amend replaces the commits."""
        reviewed = self.head()
        self.write_doc(reviewed)
        self.commit_all("doc")
        self.change_and_commit("ATTEMPTS = 5\n")
        self.assertEqual([code for _, code, _ in self.backing()], ["doc-backing-changed"])
        self.assertEqual(git(self.root, "revert", "--no-edit", "HEAD").returncode, 0)
        self.assertEqual(self.backing(), [])

    def test_a_squashed_or_amended_review_commit_with_the_same_content_is_quiet(self):
        base = self.head()
        self.change_and_commit("ATTEMPTS = 4\n")
        reviewed = self.head()
        self.assertEqual(git(self.root, "commit", "-q", "--amend", "-m", "amended").returncode, 0)
        self.assertEqual(git(self.root, "reset", "-q", "--soft", base).returncode, 0)
        self.write_doc(reviewed)
        self.commit_all("squashed")
        self.assertEqual(self.backing(), [])

    def test_different_content_on_the_reviewed_branch_warns(self):
        self.assertEqual(git(self.root, "checkout", "-q", "-b", "review").returncode, 0)
        self.change_and_commit("ATTEMPTS = 7\n")
        reviewed = self.head()
        self.assertEqual(git(self.root, "checkout", "-q", "-").returncode, 0)
        self.write_doc(reviewed)
        self.commit_all("doc")
        self.assertEqual([code for _, code, _ in self.backing()], ["doc-backing-changed"])

    def test_a_path_with_brackets_is_a_name_not_a_pattern(self):
        for name in ("[id].py", "i.py"):
            (self.root / "src" / name).write_text("one\n", encoding="utf-8")
        self.commit_all("pages")
        (self.root / "wiki" / "docs" / "claims.md").write_text(
            f"Claim. <!-- backed-by: src/[id].py; reviewed: {self.head()} -->\n", encoding="utf-8")
        self.commit_all("doc")
        (self.root / "src" / "i.py").write_text("two\n", encoding="utf-8")
        self.assertEqual(self.backing(), [])
        self.commit_all("the other file")
        self.assertEqual(self.backing(), [])
        (self.root / "src" / "[id].py").write_text("two\n", encoding="utf-8")
        self.assertEqual([code for _, code, _ in self.backing()], ["doc-backing-changed"])

    def test_staged_and_untracked_changes_count(self):
        self.write_doc(self.head())
        self.commit_all("doc")
        (self.root / "src" / "retry.py").write_text("ATTEMPTS = 9\n", encoding="utf-8")
        self.assertEqual(git(self.root, "add", "src/retry.py").returncode, 0)
        self.assertEqual([code for _, code, _ in self.backing()], ["doc-backing-changed"])
        (self.root / "src" / "new.py").write_text("new\n", encoding="utf-8")  # not in the reviewed commit
        (self.root / "wiki" / "docs" / "claims.md").write_text(
            f"Claim. <!-- backed-by: src/new.py; reviewed: {self.head()} -->\n", encoding="utf-8")
        self.assertEqual([code for _, code, _ in self.backing()], ["doc-backing-changed"])

    def test_an_unknown_reviewed_commit_is_information_not_a_warning(self):
        self.write_doc("deadbeef0")
        self.commit_all("doc")
        found = self.backing()  # one notice per backing file
        self.assertEqual([(severity, code) for severity, code, _ in found],
                         [("info", "doc-backing-unknown-reference")] * 2)

    def test_a_missing_or_outside_backing_path_warns(self):
        (self.root / "wiki" / "docs" / "claims.md").write_text(
            "Claim. <!-- backed-by: src/none.py, ../outside.py; reviewed: " + self.head() + " -->\n", encoding="utf-8")
        self.commit_all("doc")
        self.assertEqual(sorted(detail for _, code, detail in self.backing()), ["../outside.py", "src/none.py"])


class BackingMarkerOutsideGitTests(IsolatedHome):
    use_git = False

    def test_markers_are_not_checked_outside_git(self):
        (self.root / "wiki" / "docs" / "claims.md").write_text(
            "Claim. <!-- backed-by: wiki/wiki-index.md; reviewed: deadbeef -->\n", encoding="utf-8")
        data = json.loads(self.make("doctor", "--json")[1])
        self.assertFalse([i for i in data["issues"] if i["code"].startswith("doc-backing")])


class BackingMarkerRuleTests(unittest.TestCase):
    def test_template_and_repository_rules_describe_the_marker(self):
        for path in (ROOT / "src" / "lliki" / "templates" / "wiki" / "wiki-rules.md", ROOT / "wiki" / "wiki-rules.md"):
            self.assertIn("<!-- backed-by: path[, path]; reviewed: COMMIT -->", path.read_text(encoding="utf-8"), path)
