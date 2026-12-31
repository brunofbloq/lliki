"""One reader for the private flag, and no command that publishes an old private file (DEC-074)."""
import io
import json
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from unittest import TestCase, mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
from lliki.core import config
from lliki.core.frontmatter import is_private

try:
    from wp03_support import IsolatedHome, git, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run, snapshot

FILES = {"zebra": "wiki/tasks/TASK-001-zebra.md", "yucca": "wiki/docs/yucca.md", "xenon": "wiki/exploratory/xenon.md"}
OPEN = "TASK-002"


class Reader(TestCase):
    def test_forms(self):
        private = ("private: true", "private: True", "private: yes", "private: on", "private: 1", "private: 'true'",
                   'private: "yes"', "private: true  # note", "private: 'true' # note", "private:", "private: maybe",
                   "private: 'false", "Private: true", '"private": true', "  private: true", "private : true",
                   "private: false\nprivate: true")
        shared = ("private: false", "private: False", "private: no", "private: off", "private: 0", "private: 'false'",
                  "private: false  # note", "tags: [private]", "title: private", "privateer: true")
        for flags, expected in ((private, True), (shared, False)):
            for flag in flags:
                for start, end in (("", "\n"), ("\ufeff", "\n"), ("", "\r\n"), ("\ufeff", "\r\n"), ("", "\r"), ("\n", "\n")):
                    text = start + end.join(["---", "id: X", *flag.split("\n"), "---", "", "# T", ""])
                    self.assertEqual(is_private(text), expected, repr(text))
        self.assertTrue(is_private("---\nprivate: true"))  # never closed
        self.assertTrue(is_private("---\nprivate: true\n...\n"))
        for text in ("", "# T\n\nprivate: true\n", "---\nid: X\n---\nprivate: true\n", "---\n\nprivate: true\n",
                     "---- \nprivate: true\n---\n"):
            self.assertFalse(is_private(text), repr(text))


class Append(IsolatedHome):
    use_git = True

    def test_private_text_is_not_appended_to_a_shared_file(self):
        names = {}
        for kind in ("task", "doc", "explore"):
            code, out, err = self.make(kind, "-n", f"# Open {kind}", "--json")
            self.assertEqual(code, 0, err)
            names[kind] = json.loads(out)["path"]
        self.assertEqual(self.make("note", "-n", "# Open note", "--index", "--filename", "open.md")[0], 0)
        self.assertEqual(self.make("note", "-n", "# Hidden note", "--filename", "hidden.md")[0], 0)
        source = self.root.parent / "secret.md"
        routes = [(kind, "append", "TASK-001" if kind == "task" else Path(path).stem) for kind, path in names.items()]
        routes += [("append", path) for path in names.values()] + [("notes", "append", "open"), ("append", "wiki/notes/open.md")]
        routes += [("append", "decision"), ("append", "wiki/decisions.md"), ("append", "wiki/lessons_learned.md")]
        for flag in ("private: true", "private: true  # note", "Private: 'yes'"):
            for text in (f"---\n{flag}\n---\nZebra\n", f"\ufeff---\r\n{flag}\r\n---\r\nZebra\r\n"):
                source.write_bytes(text.encode("utf-8"))
                before = snapshot(self.root)
                for route in routes:
                    code, _, err = self.make(*route, "--file", str(source))
                    self.assertEqual(code, 2, route)
                    self.assertIn("Remove that front matter to share the text on purpose", err)
                    self.assertEqual(self.make(*route, "--file", str(source), "--heading", "More")[0], 2, route)
                    piped = ("--file", "-") if route[0] == "notes" else ("--stdin",)
                    with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="utf-8")):
                        self.assertEqual(self.make(*route, *piped)[0], 2, route)
                self.assertEqual(self.make("append", names["doc"], text)[0], 2)
                self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        before = self.read(names["task"])
        for option in ("--result-file", "--validation-file"):
            self.assertEqual(self.make("task", "complete", "TASK-001", option, str(source))[0], 2)
        self.assertEqual(self.read(names["task"]), before)
        for route in (("notes", "append", "hidden"), ("append", "wiki/notes/hidden.md")):
            self.assertEqual(self.make(*route, "--file", str(source))[0], 0)
        self.assertIn("Zebra", self.read("wiki/notes/hidden.md"))
        source.write_text("---\nprivate: false  # shared\n---\nOpen\n", encoding="utf-8")
        self.assertEqual(self.make("append", names["doc"], "--file", str(source))[0], 0)

    def test_private_text_needs_a_target_that_git_ignores(self):
        # A nested key makes a shared page private; both pages were never excluded.
        flagged = "---\nmeta:\n  private: true\n---\n\n# Page\n"
        for name in ("tracked", "loose"):
            (self.root / f"wiki/docs/{name}.md").write_text(flagged, encoding="utf-8")
        task = self.root / FILES["zebra"]
        task.write_text('---\nid: "TASK-001"\nstatus: active\nprivate: true\n---\n\n# T\n\n## Result\n', encoding="utf-8")
        exclude = self.root / ".git/info/exclude"
        git(self.root, "add", "-f", "wiki/docs/tracked.md")
        self.assertEqual(git(self.root, "commit", "-qm", "x").returncode, 0)
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write("\n/wiki/docs/tracked.md\n")  # a pattern does not untrack the file
        source = self.root.parent / "secret.md"
        source.write_text("---\nprivate: true\n---\nZebra\n", encoding="utf-8")
        before = snapshot(self.root)
        for name, reason in (("tracked", "is tracked by Git"), ("loose", "is not ignored by Git")):
            for route in (("doc", "append", name), ("append", f"wiki/docs/{name}.md")):
                code, _, err = self.make(*route, "--file", str(source))
                self.assertEqual(code, 2, route)
                self.assertIn(reason, err)
        code, _, err = self.make("task", "complete", "TASK-001", "--result-file", str(source))
        self.assertEqual(code, 2)
        self.assertIn("is not ignored by Git", err)
        self.assertEqual({k: v for k, v in snapshot(self.root).items() if k.startswith("wiki/")},
                         {k: v for k, v in before.items() if k.startswith("wiki/")})
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write("/wiki/docs/loose.md\n")
        self.assertEqual(self.make("doc", "append", "loose", "--file", str(source))[0], 0)
        with mock.patch("lliki.core.docappend.git_info", side_effect=AssertionError), \
                mock.patch("lliki.core.docappend.run_git", side_effect=AssertionError):
            self.assertEqual(self.make("doc", "append", "tracked", "Open text")[0], 0)


    def test_no_answer_from_git_is_not_outside_git(self):
        page = self.root / "wiki/docs/page.md"
        page.write_text("---\nprivate: true\n---\n\n# Page\n", encoding="utf-8")
        git(self.root, "add", "-f", "wiki/docs/page.md")
        self.assertEqual(git(self.root, "commit", "-qm", "x").returncode, 0)
        source, empty = self.root.parent / "secret.md", self.root.parent / "empty"
        source.write_text("---\nprivate: true\n---\nZebra\n", encoding="utf-8")
        empty.mkdir()
        before = page.read_bytes()
        command = ("doc", "append", "page", "--file", str(source))

        def refused():
            code, _, err = self.make(*command)
            self.assertEqual(code, 2)
            self.assertIn("Git could not confirm that wiki/docs/page.md is ignored", err)
            self.assertEqual(page.read_bytes(), before)

        for name, value in (("GIT_CEILING_DIRECTORIES", self.root), ("PATH", empty)):
            with self.subTest(name), mock.patch.dict(os.environ, {name: str(value)}):
                refused()
        (self.root / ".git").rename(self.root / "git-away")
        (self.root / ".git").write_text("gitdir: missing\n", encoding="utf-8")
        with self.subTest("broken .git file"):
            refused()
        (self.root / ".git").unlink()
        self.assertEqual(self.make(*command)[0], 0)
        self.assertIn(b"Zebra", page.read_bytes())


class Takeover(IsolatedHome):
    use_git = True

    def test_a_private_task(self):
        for ident, name in (('id: "TASK-001"\n', "TASK-001"), ("", "TASK-001-zebra")):
            (self.root / FILES["zebra"]).write_text(
                f"---\n{ident}type: task\nstatus: standby\ntitle: Zebra\nprivate: true\n---\n\n# Zebra\n", encoding="utf-8")
            for source in (self.root, self.root.parent, self.root / "missing"):
                command = ("task", "resume", name, "--from-worktree", str(source))
                code, out, err = self.make(*command)
                self.assertEqual((code, out), (1, ""), err)
                self.assertTrue(err.startswith("REFUSED: "), err)
                self.assertNotIn("zebra", err.lower())
                code, out, _ = self.make(*command, "--json")
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(out)["error"], "takeover-not-linked")

    def test_other_refusals_and_the_uncommitted_files(self):
        (self.root / FILES["zebra"]).write_text(
            "---\ntype: task\nstatus: active\ntitle: Zebra\nprivate: true\n---\n\n# Zebra\n", encoding="utf-8")
        git(self.root, "add", "-A", "-f")
        self.assertEqual(git(self.root, "commit", "-qm", "x").returncode, 0)
        trees = [self.root.parent / name for name in ("one", "two")]
        for tree in trees:
            self.assertEqual(git(self.root, "worktree", "add", "-q", "--detach", str(tree)).returncode, 0)
            self.addCleanup(git, self.root, "worktree", "remove", "--force", str(tree))
        pad = trees[0] / "wiki/tasks/scratchpad.md"
        resume = ("task", "resume", "TASK-001-zebra", "--from-worktree", str(trees[0]), "--root", str(trees[1]))
        if pad.exists():
            pad.unlink()
        code, _, err = run(*resume)
        self.assertEqual(code, 1, err)
        self.assertIn("missing or not a regular file", err)
        self.assertEqual(run("task", "start", "TASK-001-zebra", "--root", str(trees[0]))[0], 0)
        content = pad.read_text(encoding="utf-8")
        pad.write_text(content.replace("TASK-001-zebra.md", "TASK-009-other.md"), encoding="utf-8")
        code, _, err = run(*resume)
        self.assertEqual(code, 1, err)
        self.assertIn("does not name TASK-001 as its active task", err)
        pad.write_text(content, encoding="utf-8")
        (trees[0] / FILES["yucca"]).write_text("---\nprivate: true\n---\n# Yucca\n", encoding="utf-8")
        (trees[0] / "draft.txt").write_text("x", encoding="utf-8")
        code, out, err = run(*resume)
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"draft\.txt, .*\d private wiki file\(s\)")
        self.assertRegex((trees[1] / "wiki/tasks/scratchpad.md").read_text(encoding="utf-8"),
                         r"`draft\.txt`, .*\d private wiki file\(s\)")
        self.assertNotIn("yucca", out + err + (trees[1] / "wiki/tasks/scratchpad.md").read_text(encoding="utf-8"))
        self.assertEqual(run("task", "standby", "--root", str(trees[1]))[0], 0)
        code, out, err = run(*resume, "--json")
        self.assertEqual(code, 0, err)
        takeover = json.loads(out)["takeover"]
        self.assertGreater(takeover["uncommitted_private"], 0)
        self.assertIn("draft.txt", takeover["uncommitted"])
        for name in takeover["uncommitted"]:
            self.assertTrue((trees[0] / name).is_file(), name)
        self.assertNotIn("yucca", out + err)


class Creation(IsolatedHome):
    use_git = True

    def test_a_byte_order_mark_in_an_argument(self):
        for kind in ("task", "doc", "explore"):
            before = snapshot(self.root)
            self.assertEqual(self.make(kind, "-n", "\ufeff---\nprivate: true\n---\n# Secret\n")[0], 2)
            self.assertEqual(snapshot(self.root), before)

    def test_the_advice_of_doctor_keeps_the_text_private(self):
        config.set_value("documents.notes.private", False)
        path = self.root / FILES["yucca"]
        path.write_text("---\nprivate: true\n---\n# Yucca\n", encoding="utf-8")
        issues = json.loads(self.make("doctor", "--json")[1])["issues"]
        hint = next(item["hint"] for item in issues if item["code"] == "private-not-a-note")
        command = re.search(r"`lliki (note [^`]+)`", hint).group(1).replace("FILE", str(path)).split()
        code, out, err = self.make(*command, "--json")
        self.assertEqual(code, 0, err)
        note = json.loads(out)["path"]
        self.assertEqual(git(self.root, "check-ignore", note).returncode, 0)
        # Without --private the front matter of the text decides, not the configuration.
        code, out, err = self.make("note", "-n", "--file", str(path), "--title", "Again", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(git(self.root, "check-ignore", json.loads(out)["path"]).returncode, 0)
        self.assertEqual(self.make("note", "-n", "--file", str(path), "--title", "Third", "--index")[0], 2)


class Routes(IsolatedHome):
    """The private files are not in .git/info/exclude, as after a flag that was written by hand."""

    use_git = True

    def setUp(self):
        super().setUp()
        self.shared = self.root.parent / "shared"
        config.set_value("shared_learning", {"directory": str(self.shared), "projects": {str(self.root): "p"}})
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)

    def files(self, flag, ident='id: "TASK-001"\n'):
        for word, path in FILES.items():
            head = f'{ident}type: task\nstatus: planned\n' if word == "zebra" else ""
            (self.root / path).write_text(
                f'---\n{head}title: "{word} plan"\n{flag}\nrevision_status: stale\n---\n\n# {word} plan\n\n'
                f"- [ ] {word} [[tasks/missing-{word}]]\n", encoding="utf-8")
        (self.root / "wiki/docs/latin.md").write_bytes(f"---\n{flag}\n---\n# yucca \xe9\n".encode("latin-1"))
        self.run_step("task", "new", "# Open work")
        git(self.root, "add", "--", ".", *(f":!{path}" for path in (*FILES.values(), "wiki/docs/latin.md")))
        self.assertEqual(git(self.root, "commit", "-qm", "x").returncode, 0)
        git(self.root, "branch", "-M", "main")
        (self.root / "code.py").write_text("x = 1\n", encoding="utf-8")

    def run_step(self, *args, code=0, output=True, stdin=""):
        with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")):
            if args[:2] == ("capture", "--"):  # copies bytes to the real output stream
                ran = subprocess.run([sys.executable, "-m", "lliki", *args], capture_output=True, text=True,
                                     env={**os.environ, "PYTHONPATH": str(Path(lliki.__file__).parents[1])})
                got, out, err = ran.returncode, ran.stdout, ran.stderr
            else:
                got, out, err = run(*args)  # in the folder: --root cannot follow `--`
        self.assertEqual(got, code, (args, out, err))
        if output:
            for word in (*FILES, "latin"):
                self.assertNotIn(word, (out + err).lower(), args)
        listed = git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout.split("\0")
        paths = [self.root / name for name in listed if name and name not in (*FILES.values(), "wiki/docs/latin.md")]
        for path in {*paths, *self.shared.rglob("*")}:
            if path.is_file():
                text = path.as_posix().rsplit("/repo/", 1)[-1] + path.read_text(encoding="utf-8")
                for word in FILES:
                    self.assertNotIn(word, text.lower(), (args, path.name))
        return out

    def journey(self, task):
        step, python = self.run_step, sys.executable
        text = self.root.parent / "text.md"
        text.write_text("Text", encoding="utf-8")
        named = task == "TASK-001"  # otherwise the argument is the file name itself
        step("init", "--yes")
        step("task", "start", task)
        for args in ((), ("index",), ("index", "--check"), ("check",), ("check", "--fix"), ("doctor",),
                     ("doctor", "--json"), ("doctor", "--stale"), ("context",), ("context", "--json"),
                     ("search", "plan"), ("search", "plan", "--json"), ("update",), ("update", "--json"),
                     ("readme", "update"), ("notes",), ("decisions",), ("lessons",), ("issues",)):
            step(*args)
        step("context", "--format", "markdown", code=2)
        step("context", "--format", "json", "--task", OPEN)
        step("context", "--format", "json", "--task", OPEN, "--include", FILES["yucca"], output=False)
        step("task", "start", OPEN, code=1)
        step("task", "start", OPEN, "--json", code=1)
        step("task", "new", "# Third", "--start", code=2)
        # Handover and life cycle
        step("task", "start", OPEN, "--standby-current")
        step("task", "resume", task, "--standby-current")
        step("task", "standby")
        step("task", "block", task, "--reason", "wait")
        step("task", "resume", task)
        # Capture, issues and records
        step("capture", "--", python, "-c", "raise SystemExit(3)", code=3)
        step("capture", "record", "--command", "make", "--exit-code", "2")
        step("capture", "list", output=named)
        step("issues", "new", "--title", "One", "--from-capture", "2")
        step("issues", "new", "--title", "Two", "--reproduce", "run", "--found-in", task)
        step("issues", "resolve", "KI-001", "--task", task, output=False)
        for ref in (task, FILES["zebra"], f"[[tasks/{Path(FILES['zebra']).stem}]]"):
            step("decisions", "new", "--title", "D", "--task", ref)
            step("lessons", "new", "--title", "L", "--task", ref, "--share-learning")
        step("append", "decision", stdin="## Whole entry\n\n- **Status:** Accepted\n")
        step("learning", "sync")
        # Checks and evidence, of the private task and of a shared one
        step("task", "verify", "run", task, "--shared", "--", python, "-c", "pass", output=named)
        step("task", "verify", "run", OPEN, "--shared", "--", python, "-c", "pass")
        step("task", "verify", "status", OPEN)
        step("task", "verify", "rerun", OPEN, "--yes")
        for path in FILES.values():
            step("task", "evidence", "add", OPEN, path, "--shared", code=2)
        step("task", "evidence", "add", OPEN, "code.py", "--shared")
        step("task", "evidence", "add", task, "code.py", output=named)
        step("task", "evidence", "capture", OPEN)
        step("task", "evidence", "remove", OPEN, "code.py")
        step("task", "summary", OPEN)
        step("task", "summary", OPEN, "--json")
        # Documents
        step("append", FILES["yucca"], "More", output=False)
        step("doc", "append", "yucca", "--file", str(text), output=False)
        step("explore", "append", "xenon", "--file", str(text), output=False)
        step("task", "append", task, "--file", str(text), output=False)
        for state in ("revision-needed", "reviewed", "stale"):
            step("doc", state, FILES["yucca"], output=False)
        for kind in ("doc", "explore", "note"):
            step(kind, "-n", f"# New {kind}")
        step("sessions", "import", "--source", str(text))
        step("templates", "new", "note", "own", "--file", str(text), "--repo")
        # The end of both tasks
        step("task", "complete", "--result", "Done", code=1)  # the section already has text
        step("task", "complete")
        step("task", "reopen", task)
        step("task", "cancel", task)
        step("task", "resume", OPEN)
        step("task", "complete", OPEN)
        step("task", "new", "# Fourth", "--start")
        step("cleanup", "--dry-run", output=False)  # lists local backup files by name
        step("check", "--fix")

    def test_a_flag_with_a_comment(self):
        self.files("private: true  # note")
        self.journey("TASK-001")

    def test_the_usual_flag(self):
        self.files("private: true")
        self.journey("TASK-001")

    def test_a_task_without_an_id(self):
        self.files("private: true", ident="")
        self.journey(Path(FILES["zebra"]).stem)


if __name__ == "__main__":
    import unittest

    unittest.main()
