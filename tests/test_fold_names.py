"""TASK-149 (DEC-081): `index` is the older name of `status` and `status --fix`, `append` of
`doc append`; `doc append` takes every target of `append` and resolves a short name by the doc
rule, and the leftover of TASK-150 prints the command that really restores a missing wiki index."""
from __future__ import annotations

import json
import os
import runpy
import shlex
import shutil
import subprocess
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import HIDDEN_COMMANDS

from test_append import AppendBase, cli, tree_hash

try:
    from wp03_support import IsolatedHome, git, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run, snapshot


def restore(root: Path, saved: dict) -> None:
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() and path.relative_to(root).as_posix() not in saved:
            path.unlink()
    for relative, data in saved.items():
        (root / relative).write_bytes(data)


class DocAppendRuleTests(AppendBase):
    """The name rule of `lliki doc append` decides where a user's text is written (TASK-149)."""

    def compare_forms(self, *argv: str, stdin: str = None, expect_code: int = 0):
        """`append ...` and `doc append ...` on two identical copies: output, exit code and bytes match."""
        results = {}
        for label, prefix in (("append", ("append",)), ("doc", ("doc", "append"))):
            copy = self.root.parent / f"copy-{label}"
            shutil.rmtree(copy, ignore_errors=True)
            shutil.copytree(self.root, copy, symlinks=True)
            code, out, err = cli(*prefix, *argv, "--root", str(copy), stdin=stdin)
            results[label] = (code, out, err, tree_hash(copy))
        self.assertEqual(results["append"], results["doc"], argv)
        self.assertEqual(results["doc"][0], expect_code, argv)
        return results["doc"]

    def test_the_example_of_the_task_refuses_doc_append_and_append_writes_the_note(self):
        doc = self.write("wiki/docs/idea-long.md", "# Idea long\n")
        note = self.write("wiki/notes/idea.md", "# Idea\n")
        before = tree_hash(self.root)
        err = self.refused("doc", "append", "idea", "text", expect="Ambiguous target 'idea'")
        self.assertIn("wiki/docs/idea-long.md", err)
        self.assertIn("wiki/notes/idea.md", err)
        self.assertEqual(tree_hash(self.root), before)  # a refusal writes nothing
        code, out, err = self.run_cli("doc", "append", "idea", "text", "--json")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err)["code"], "invalid-input")
        self.assertEqual(tree_hash(self.root), before)
        self.refused("doc", "append", "idea", "text", "--dry-run", expect="Ambiguous target 'idea'")
        self.assertEqual(tree_hash(self.root), before)

        self.ok("append", "idea", "to the note")  # `append` keeps its own rule: the exact name is the note
        self.assertTrue(note.read_text(encoding="utf-8").endswith("to the note\n"))
        self.assertEqual(doc.read_text(encoding="utf-8"), "# Idea long\n")
        for target in ("wiki/notes/idea.md", "wiki/docs/idea-long.md"):  # either path works
            self.ok("doc", "append", target, "via " + target)

    def test_two_exact_matches_are_refused_with_the_candidates(self):
        self.write("wiki/docs/idea.md", "# Doc idea\n")
        self.write("wiki/notes/idea.md", "# Note idea\n")
        before = tree_hash(self.root)
        err = self.refused("doc", "append", "idea", "text", expect="Ambiguous target 'idea'")
        self.assertIn("wiki/docs/idea.md", err)
        self.assertIn("wiki/notes/idea.md", err)
        self.assertEqual(tree_hash(self.root), before)

        self.write("wiki/docs/plan.md", "# Plan doc\n")
        self.write("wiki/exploratory/plan.md", "# Plan\n")
        err = self.refused("doc", "append", "plan", "text", expect="Ambiguous target 'plan'")
        self.assertIn("wiki/docs/plan.md", err)
        self.assertIn("wiki/exploratory/plan.md", err)

    def test_partial_matches_in_different_folders_are_refused(self):
        self.write("wiki/docs/idea-long.md", "# Long\n")
        self.write("wiki/notes/idea-draft.md", "# Draft\n")
        before = tree_hash(self.root)
        err = self.refused("doc", "append", "idea", "text", expect="Ambiguous target 'idea'")
        self.assertIn("wiki/docs/idea-long.md", err)
        self.assertIn("wiki/notes/idea-draft.md", err)
        self.assertEqual(tree_hash(self.root), before)

        self.write("wiki/docs/beta-one.md", "# One\n")  # partial matches in the same folder are refused too
        self.write("wiki/docs/beta-two.md", "# Two\n")
        err = self.refused("doc", "append", "beta", "text", expect="Ambiguous target 'beta'")
        self.assertIn("wiki/docs/beta-one.md", err)
        self.assertIn("wiki/docs/beta-two.md", err)

    def test_a_partial_match_in_docs_against_an_exact_match_elsewhere_is_refused(self):
        self.write("wiki/docs/gamma-long.md", "# Long\n")
        self.write("wiki/notes/gamma.md", "# Note\n")
        before = tree_hash(self.root)
        err = self.refused("doc", "append", "gamma", "text", expect="Ambiguous target 'gamma'")
        self.assertIn("wiki/docs/gamma-long.md", err)
        self.assertIn("wiki/notes/gamma.md", err)
        self.assertEqual(tree_hash(self.root), before)
        for options in (("--json",), ("--dry-run",), ("--dry-run", "--json")):
            code, out, err = self.run_cli("doc", "append", "gamma", "text", *options)
            self.assertEqual((code, out), (2, ""), options)
            self.assertIn("wiki/docs/gamma-long.md", err)
            self.assertIn("wiki/notes/gamma.md", err)
            self.assertEqual(tree_hash(self.root), before)

    def test_an_exact_name_in_docs_wins_over_partial_matches_elsewhere(self):
        doc = self.write("wiki/docs/guide.md", "# Guide\n")
        note = self.write("wiki/notes/2026-guide-ideas.md", "# Ideas\n")
        self.ok("doc", "append", "guide", "text")
        self.assertTrue(doc.read_text(encoding="utf-8").endswith("text\n"))
        self.assertEqual(note.read_text(encoding="utf-8"), "# Ideas\n")
        other = self.write("wiki/docs/guide-more.md", "# More\n")
        self.ok("doc", "append", "guide", "again")
        self.assertTrue(doc.read_text(encoding="utf-8").endswith("again\n"))
        self.assertEqual(other.read_text(encoding="utf-8"), "# More\n")

    def test_a_name_that_matches_only_in_docs_writes_the_same_file_as_before(self):
        doc = self.write("wiki/docs/architecture.md", "# Arch\n")
        for name in ("architecture", "architecture.md", "arch"):
            before = doc.read_bytes()
            out = self.ok("doc", "append", name, "via " + name)
            self.assertIn("Appended to wiki/docs/architecture.md", out)
            self.assertTrue(doc.read_bytes().startswith(before))
            self.assertTrue(doc.read_text(encoding="utf-8").endswith("via " + name + "\n"))
        self.write("wiki/notes/arch-notes.md", "# Notes\n")  # a partial match elsewhere makes it ambiguous
        self.refused("doc", "append", "arch", "x", expect="Ambiguous target 'arch'")
        self.ok("doc", "append", "wiki/docs/architecture.md", "the path still works")

    def test_decision_and_lesson_words_count_as_exact_names_of_the_record_logs(self):
        for word, log, entry in (("decision", "wiki/decisions.md", "## DEC-005: Probe\n\n- **Decision:** x\n"),
                                 ("lesson", "wiki/lessons_learned.md",
                                  "## LL-005: Probe\n\n- **Date:** 2026-12-20\n")):
            with self.subTest(word=word):
                partial = self.write(f"wiki/docs/{word}-making.md", f"# {word.title()} making\n")
                before = tree_hash(self.root)
                err = self.refused("doc", "append", word, entry, expect=f"Ambiguous target {word!r}")
                self.assertIn(f"wiki/docs/{word}-making.md", err)
                self.assertIn(log, err)
                self.assertEqual(tree_hash(self.root), before)
                exact = self.write(f"wiki/docs/{word}.md", f"# {word.title()}\n")
                before_exact = tree_hash(self.root)
                err = self.refused("doc", "append", word, entry, expect=f"Ambiguous target {word!r}")
                self.assertIn(f"wiki/docs/{word}.md", err)
                self.assertIn(log, err)
                self.assertEqual(tree_hash(self.root), before_exact)
                partial.unlink()
                exact.unlink()
                out = self.ok("doc", "append", word, entry)  # no document matches the word: a record entry
                self.assertIn(log, out)
                self.assertIn("DEC-005" if word == "decision" else "LL-005",
                              (self.root / log).read_text(encoding="utf-8"))
        self.write("wiki/notes/decision-log.md", "# A note that matches the word\n")
        err = self.refused("doc", "append", "decision", "## DEC-020: X\n", expect="Ambiguous target 'decision'")
        self.assertIn("wiki/notes/decision-log.md", err)
        self.assertIn("wiki/decisions.md", err)

    def test_doc_append_accepts_every_target_of_append_with_the_same_result(self):
        self.write("wiki/notes/2026-battery-analysis.md", "# Battery\n")
        self.write("wiki/notes/partial-note.md", "# Partial\n")
        self.write("wiki/tasks/TASK-777-probe.md",
                   "---\nid: TASK-777\ntitle: Probe\nstatus: planned\n---\n# Probe\n")
        self.write("wiki/exploratory/auth-alt.md", "# Auth\n")
        self.write("wiki/docs/architecture.md", "# Arch\n")
        cases = [
            ("wiki/notes/2026-battery-analysis.md", "by path", ()),
            ("2026-battery-analysis", "a note name", ()),
            ("partial-note", "a partial note name", ()),
            ("TASK-777", "a task id", ()),
            ("auth-alt", "an exploratory name", ()),
            ("wiki/docs/architecture.md", "a document by path", ("--heading", "Log", "--level", "3")),
        ]
        for target, text, options in cases:
            for extra in ((), ("--json",), ("--dry-run",), ("--dry-run", "--json")):
                with self.subTest(target=target, options=extra):
                    self.compare_forms(target, text, *options, *extra)
        for target, entry in (("decision", "## DEC-900: Probe\n\n- **Decision:** x\n"),
                              ("lesson", "## LL-900: Probe\n\n- **Date:** 2026-12-20\n")):
            for extra in ((), ("--json",), ("--dry-run",), ("--dry-run", "--json")):
                with self.subTest(target=target, options=extra):
                    self.compare_forms(target, entry, *extra)
        with self.subTest("lesson from stdin"):
            self.compare_forms("lesson", "--stdin", stdin="## LL-901: From stdin\n\nbody\n", expect_code=0)
        with self.subTest("lesson from a file"):
            source = Path(self._tmp.name) / "entry.md"
            source.write_text("## LL-902: From a file\n\nbody\n", encoding="utf-8")
            self.compare_forms("lesson", "--file", str(source))
        with self.subTest("no match"):
            self.compare_forms("no-such-thing", "x", expect_code=2)

    def test_a_refusal_writes_nothing_and_the_same_refusals_as_append(self):
        self.write("wiki/notes/plain.md", "# Plain\n")
        self.write("wiki/docs/region.md", "# R\n\n<!-- lliki:managed:start id=x -->\nline\n")
        self.write("wiki/raw/evidence.md", "# E\n")
        self.write("wiki/notes/bin.md", b"# A\n\x00\x01", binary=True)
        (self.root / "README.md").write_text("# Repo\n", encoding="utf-8")
        cases = [
            ("wiki/docs/region.md", "x", "ends inside a lliki:managed region"),
            ("wiki/raw/evidence.md", "x", "wiki/raw/"),
            ("wiki/notes/bin.md", "x", "binary"),
            ("wiki/wiki-index.md", "x", "generated index"),
            ("wiki/notes/notes-index.md", "x", "generated index"),
            ("README.md", "x", "outside wiki/"),
            ("docs/guide.md", "x", "outside wiki/"),
            ("../outside.md", "x", "escapes"),
            ("wiki/notes/missing.md", "x", "does not exist"),
            ("wiki/notes/plain.md", "---\nprivate: true\n---\ntext", "is shared"),
            ("region", "x", "ends inside a lliki:managed region"),
            ("bin", "x", "binary"),
            ("plain", "---\nprivate: true\n---\ntext", "is shared"),
        ]
        for target, text, expect in cases:
            for prefix in (("append",), ("doc", "append")):
                with self.subTest(target=target, command=prefix):
                    before = tree_hash(self.root)
                    code, out, err = cli(*prefix, target, text, "--root", str(self.root))
                    self.assertEqual((code, out), (2, ""), (prefix, target))
                    self.assertIn(expect, err)
                    self.assertEqual(tree_hash(self.root), before)
        target = self.write("wiki/notes/real.md", "# Real\n")
        link = self.wiki / "notes" / "link.md"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            link = None
        if link is not None:
            for prefix in (("append",), ("doc", "append")):
                with self.subTest(symlink=prefix):
                    code, out, err = cli(*prefix, "wiki/notes/link.md", "x", "--root", str(self.root))
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn("symlink", err)
            self.assertEqual(target.read_text(encoding="utf-8"), "# Real\n")


class IndexFoldTests(IsolatedHome):
    """`index` is the older name of `status`/`status --fix`; its output, exit codes and bytes stay."""

    use_git = True

    def put(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_status_fix_and_index_leave_the_same_index_bytes(self):
        before = snapshot(self.root)
        code, out, err = self.make("index")
        self.assertEqual(code, 0, out + err)
        after_index = snapshot(self.root)
        restore(self.root, before)
        code, out, err = self.make("status", "--fix")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(snapshot(self.root), after_index)

    def test_index_exits_0_after_a_good_refresh_while_status_fix_reports_what_remains(self):
        self.put("wiki/docs/new.md", "# New\n\n[[missing-page]]\n")
        code, out, err = self.make("index")
        self.assertEqual(code, 0, out + err)
        self.assertIn("refreshed: wiki/docs/docs-index.md", out)
        code, out, err = self.make("status", "--fix")
        self.assertEqual(code, 1, out + err)  # a broken knowledge link remains
        self.assertIn("broken-link: wiki/docs/new.md", out)

    def test_index_check_and_append_keep_their_output_and_json_shape(self):
        code, out, err = self.make("index", "--check", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue({"schema_version", "ok", "created", "refreshed", "unchanged", "stale", "broken_links",
                         "skipped", "warnings", "hints"} <= set(data))
        code, out, err = self.make("index", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(set(json.loads(out)), {"created", "refreshed", "unchanged", "warnings"})
        code, out, err = self.make("append", "wiki/docs/project-overview.md", "more text", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(set(json.loads(out)), {"schema_version", "ok", "path", "dry_run", "changed", "heading",
                                                "level", "front_matter_updated", "index_refreshed", "appended"})

    def test_index_hints_name_the_new_form_and_fix_commands_keep_their_value_and_repair_it(self):
        self.assertEqual(HIDDEN_COMMANDS, frozenset({"index", "append"}))
        (self.root / "wiki/docs/docs-index.md").unlink()
        code, out, err = self.make("status", "--json")
        self.assertEqual(code, 1, out + err)
        payload = json.loads(err)
        self.assertEqual(payload["hint"], "Run `lliki status --fix` to refresh them, then re-run `lliki status`.")
        code, out, err = self.make("index", "--check", "--json")
        self.assertEqual(code, 1, out + err)
        self.assertEqual(json.loads(err)["hint"], payload["hint"])
        hints = json.loads(out)["hints"]
        self.assertEqual((hints[0]["fix_command"], hints[0]["hint"]),
                         ("lliki index docs", "Run `lliki status --fix` to create the missing folder index."))

        def issues(*options):
            code, out, _ = self.make("doctor", "--json", *options)
            self.assertIn(code, (0, 2))
            return {item["code"]: item for item in json.loads(out)["issues"]}

        def repair(command: str) -> None:  # the fix_command, run exactly as printed
            argv = shlex.split(command)
            if argv[0] == "git":
                done = subprocess.run(argv, cwd=self.root, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
            else:
                self.assertEqual(argv[0], "lliki")
                code, out, err = run(*argv[1:], "--root", str(self.root))
                self.assertEqual(code, 0, out + err)

        missing = issues()["WIKI001-missing-folder-index"]
        self.assertEqual(missing["fix_command"], "lliki index docs")
        repair(missing["fix_command"])
        self.assertNotIn("WIKI001-missing-folder-index", issues())

        self.put("wiki/docs/late.md", "# Late\n")
        stale = issues()["WIKI005-stale-generated-index"]
        self.assertEqual(stale["fix_command"], "lliki index docs")
        self.assertIn("lliki status --fix", stale["detail"])
        repair(stale["fix_command"])
        self.assertNotIn("WIKI005-stale-generated-index", issues())

        self.put("wiki/notes/orphan.md", "# Orphan\n")
        orphan = issues()["WIKI003-orphan-document"]
        self.assertEqual(orphan["fix_command"], "lliki index notes")
        repair(orphan["fix_command"])
        self.assertNotIn("WIKI003-orphan-document", issues())

        (self.root / "wiki/wiki-rules.md").unlink()
        missing_file = issues()["missing-file"]
        self.assertEqual(missing_file["fix_command"], "lliki update")
        repair(missing_file["fix_command"])
        self.assertNotIn("missing-file", issues())

        shutil.rmtree(self.root / "wiki/notes")
        missing_dir = issues()["missing-directory"]
        self.assertEqual(missing_dir["fix_command"], "lliki update")
        repair(missing_dir["fix_command"])
        self.assertNotIn("missing-directory", issues())

        self.put("wiki/docs/architecture.md",
                 "---\ntitle: Architecture\nrevision_status: stale\nrevision_reason: changed\n---\n\n# A\n")
        doc = issues("--stale")["document-stale"]
        self.assertEqual(doc["fix_command"], "lliki doc reviewed wiki/docs/architecture.md")
        repair(doc["fix_command"])
        self.assertNotIn("document-stale", issues("--stale"))

        self.put("wiki/notes/secret.md", "---\ntitle: S\nprivate: true\n---\n\n# S\n")
        self.assertEqual(git(self.root, "add", "-f", "wiki/notes/secret.md").returncode, 0)
        private = issues()["private-document-tracked"]
        self.assertEqual(private["fix_command"], "git rm --cached wiki/notes/secret.md")
        repair(private["fix_command"])
        self.assertNotIn("private-document-tracked", issues())


class WikiIndexLeftoverTests(IsolatedHome):
    """The leftover of TASK-150: a wiki folder without its index names the command that restores it."""

    use_git = True

    def test_the_short_status_and_the_doctor_hint_name_lliki_update_and_it_restores_the_file(self):
        (self.root / "wiki/wiki-index.md").unlink()
        code, out, err = self.make("status", "--json")
        self.assertEqual(code, 2, out + err)
        data = json.loads(out)
        self.assertEqual(data["short_status"], ["No lliki wiki in this folder.", "Next: lliki update"])
        issues = {item["code"]: item for item in data["doctor"]["issues"]}
        self.assertEqual(issues["missing-file"]["fix_command"], "lliki update")
        self.assertIn("`lliki update`", issues["missing-file"]["hint"])
        code, out, err = self.make("status")
        self.assertEqual(code, 2, out + err)
        self.assertIn("Next: lliki update\n", out)
        self.assertNotIn("lliki init", out)
        self.assertIn("Run `lliki update` to create the missing managed file.", out)
        code, out, err = run("update", "--root", str(self.root))  # the command the text names, without a question
        self.assertEqual(code, 0, out + err)
        self.assertTrue((self.root / "wiki/wiki-index.md").is_file())
        code, out, err = self.make("status")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Next: lliki tasks", out)
        self.assertNotIn("missing-file", out)

    def test_a_folder_without_a_wiki_folder_still_starts_with_lliki_init(self):
        empty = self.root.parent / "fresh"
        empty.mkdir()
        code, out, err = run("status", "--root", str(empty))
        self.assertEqual(code, 2, out + err)
        self.assertIn("No lliki wiki in this folder.\nNext: lliki init\n", out)


if __name__ == "__main__":
    unittest.main()
