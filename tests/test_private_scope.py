"""Only notes can be private (DEC-074); private files from older versions stay protected."""
import io
import json
import runpy
import tracemalloc
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome, git, mark_private, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, mark_private, snapshot

from lliki.core import doctor, knowledge

KINDS = (("task", "tasks"), ("doc", "docs"), ("explore", "exploratory"))
PRIVATE_TEXT = "---\nprivate: true\n---\n# Zebra\n\nText\n"


class Refusal(IsolatedHome):
    use_git = True

    def config(self, folder, value):
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "config.json").write_text(
            json.dumps({"schema_version": 1, "documents": {folder: {"private": value}}}), encoding="utf-8")

    def refused(self, *args, reason):
        """Exit 2 with the reason and the alternative, also as a preview or JSON, and no file."""
        before = snapshot(self.root)
        for extra in ((), ("--dry-run",), ("--json",)):
            code, out, err = self.make(*args, *extra)
            self.assertEqual(code, 2, (args, extra, out))
            for text in (reason, "lliki note", "wiki/raw/"):
                self.assertIn(text, err)
            self.assertEqual(snapshot(self.root), before, (args, extra))

    def test_option(self):
        for kind, _ in KINDS:
            for args in (("-n", "Zebra"), ("new", "Zebra"), ("-n", "Zebra", "--index")):
                self.refused(kind, *args, "--private", reason="--private was given")
        self.refused("task", "new", "Zebra", "--private", "--start", reason="--private was given")

    def test_configuration(self):
        for kind, folder in KINDS:
            self.config(folder, True)
            self.refused(kind, "-n", "Zebra", reason=f"documents.{folder}.private")
            self.refused(kind, "-n", "Zebra", "--index", reason=f"documents.{folder}.private")
            code, out, err = self.make(kind, "-n", "Zebra", "--public", "--json")
            self.assertEqual(code, 0, err)
            self.assertFalse(json.loads(out)["private"])
            self.config(folder, False)
            self.assertEqual(self.make(kind, "-n", "Yak")[0], 0)

    def test_file_and_stdin(self):
        source = self.root.parent / "source.md"
        for kind, _ in KINDS:
            for value in ("true", "yes", "'true'", "true  # for now", ""):
                source.write_text(PRIVATE_TEXT.replace("true", value), encoding="utf-8")
                self.refused(kind, "-n", "--file", str(source), reason="the text has")
            before = snapshot(self.root)
            with mock.patch("sys.stdin", io.StringIO(PRIVATE_TEXT)):
                self.assertEqual(self.make(kind, "-n", "--stdin")[0], 2)
            self.assertEqual(self.make(kind, "-n", PRIVATE_TEXT)[0], 2)
            self.assertEqual(snapshot(self.root), before)
            code, out, err = self.make(kind, "-n", PRIVATE_TEXT, "--public", "--json")
            self.assertEqual(code, 0, err)
            self.assertNotIn("private: true", self.read(json.loads(out)["path"]))
            source.write_text(PRIVATE_TEXT.replace("true", "false").replace("Zebra", "Yak"), encoding="utf-8")
            self.assertEqual(self.make(kind, "-n", "--file", str(source))[0], 0)

    def test_template(self):
        for kind, folder in KINDS:
            templates = self.root / "wiki/templates" / folder
            templates.mkdir(parents=True, exist_ok=True)
            head = '---\nid: "{id}"\ntitle: "{title}"\nstatus: planned\nprivate: %s\n---\n# {title}\n\n{body}\n'
            (templates / "hidden.md").write_text(head % "true", encoding="utf-8")
            (templates / "open.md").write_text(head % "{private}", encoding="utf-8")
            for extra in ((), ("--public",)):
                self.refused(kind, "-n", "Zebra", "--template", "hidden", *extra, reason="template 'hidden'")
            self.assertEqual(self.make(kind, "-n", "Zebra", "--template", "open")[0], 0)
        # Front matter that only appears in the finished file.
        (self.root / "wiki/templates/docs/bare.md").write_text("{body}\n", encoding="utf-8")
        self.refused("doc", "-n", "---\ntags: []\n---\n" + PRIVATE_TEXT, "--title", "T", "--template", "bare",
                     reason="the new file would have")

    def test_notes_do_not_change(self):
        code, out, err = self.make("note", "-n", "# Plain", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["private"])
        self.assertIn("private: true", self.read(data["path"]))
        self.assertEqual(git(self.root, "check-ignore", data["path"]).returncode, 0)
        self.assertEqual(self.make("note", "-n", "# Second", "--private")[0], 0)
        self.assertEqual(self.make("note", "-n", "# Third", "--private", "--index")[0], 2)
        self.assertEqual(self.make("note", "-n", PRIVATE_TEXT)[0], 0)
        self.assertNotIn("private-not-a-note", self.make("doctor")[1])


class ExistingPrivateTask(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.assertEqual(self.make("task", "-n", "# Zebra plan")[0], 0)
        self.secret = "wiki/tasks/TASK-001-zebra-plan.md"
        mark_private(self.root, self.secret)
        self.ok("index")
        self.ok("task", "-n", "# Open work")
        self.commit()

    def ok(self, *args):
        code, out, err = self.make(*args)
        self.assertEqual(code, 0, (args, out, err))
        return out

    def commit(self):
        git(self.root, "add", "-A")
        self.assertEqual(git(self.root, "commit", "-qm", "x").returncode, 0)

    def assert_hidden(self, step):
        names = git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout.split("\0")
        self.assertIn("wiki/tasks/tasks-index.md", names)
        for name in filter(None, names):
            self.assertNotIn("zebra", name.lower(), step)
            self.assertNotIn("zebra", (self.root / name).read_text(encoding="utf-8").lower(), (step, name))

    def test_whole_life(self):
        for step in (
            ("task", "start", "TASK-001"), ("index",), ("task", "standby"),
            ("task", "start", "TASK-002"), ("task", "resume", "TASK-001", "--standby-current"),
            ("task", "resume", "TASK-002", "--standby-current"), ("task", "standby"),
            ("task", "block", "TASK-001", "--reason", "wait"), ("task", "resume", "TASK-001"),
            ("issues", "new", "--title", "Bug", "--reproduce", "run it", "--found-in", "TASK-001"),
            ("decisions", "new", "--title", "Choice", "--task", "TASK-001"),
            ("lessons", "new", "--title", "Finding", "--task", self.secret),
            ("update",), ("task", "complete", "TASK-001"), ("task", "reopen", "TASK-001"),
            ("task", "cancel", "TASK-001"), ("check", "--fix"),
        ):
            self.ok(*step)
            self.assert_hidden(step)
        for log in ("wiki/tasks/known-issues.md", "wiki/decisions.md", "wiki/lessons_learned.md"):
            self.assertIn("TASK-001", self.read(log))
        self.ok("decisions", "new", "--title", "Other", "--task", "TASK-002")
        self.assertIn("[[tasks/TASK-002-open-work]]", self.read("wiki/decisions.md"))

    def test_without_an_id_the_file_name_is_not_written(self):
        path = self.root / self.secret
        path.write_text(path.read_text(encoding="utf-8").replace('id: "TASK-001"\n', ""), encoding="utf-8")
        self.ok("task", "start", "TASK-002")
        self.ok("task", "start", path.stem, "--standby-current")
        self.assertIn("Switched to TASK-001", self.read("wiki/tasks/TASK-002-open-work.md"))
        self.ok("decisions", "new", "--title", "Choice", "--task", path.stem)
        self.assert_hidden("switched")

    def test_doctor_explains_it_and_strict_does_not_fail(self):
        for kind, folder in KINDS[1:]:
            self.ok(kind, "-n", "# Zebra")
            mark_private(self.root, f"wiki/{folder}/zebra.md")
        self.ok("index")
        before = {i["code"] for i in json.loads(self.make("doctor", "--json")[1])["issues"] if i["severity"] != "info"}
        self.assertEqual(before, {"needs-context"})  # of a fresh wiki
        found = [i for i in json.loads(self.make("doctor", "--json")[1])["issues"] if i["code"] == "private-not-a-note"]
        self.assertEqual([(i["severity"], i["path"]) for i in found],
                         [("info", f"wiki/{folder}") for _, folder in KINDS])
        for item in found:
            self.assertIn("lliki note -n", item["hint"])
            self.assertIn(".git/info/exclude", item["hint"])
            self.assertNotIn("zebra", json.dumps(item).lower())

    def test_doctor_names_a_public_file_that_shares_its_name_with_a_private_one(self):
        link = "\nSee [[notes/gone/zebra.md]].\n"
        for path, text in (("wiki/docs/zebra.md", PRIVATE_TEXT + link), ("wiki/notes/zebra.md", "# Public\n" + link),
                           ("wiki/docs/zebra.md.bak.old", "x"), ("wiki/notes/zebra.md.bak.old", "x"),
                           ("wiki/tasks/.backup/zebra.md.bak.old", "x")):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")
        issues = json.loads(self.make("doctor", "--json")[1])["issues"]
        links = {(i["path"], i["detail"]) for i in issues if i["code"] == doctor.WIKI002}
        self.assertEqual(links, {("wiki/docs", "in a private file"), ("wiki/notes/zebra.md", "notes/gone/zebra.md")})
        backups = [i["path"] for i in issues if i["code"] == "legacy-backup"]
        self.assertEqual(sorted(backups), ["wiki/docs", "wiki/docs", "wiki/notes/zebra.md.bak.old"])

    def test_which_paths_in_a_message_can_mean_a_private_file(self):
        private = "wiki/docs/docs-rules.md"
        for text in (private, "docs-rules.md", "docs/docs-rules.md", "../docs/docs-rules.md",
                     "'/tmp/r/wiki/docs/docs-rules.md", "'C:\\\\r\\\\wiki\\\\docs\\\\docs-rules.md"):
            self.assertTrue(doctor._may_name(text, private), text)
        for text in ("wiki/notes/docs-rules.md", "notes/docs-rules.md", "mydocs-rules.md", "docs/old/docs-rules.md"):
            self.assertFalse(doctor._may_name(text, private), text)

    def test_a_large_file_is_not_loaded_to_see_whether_it_is_private(self):
        for name, start in (("zebra", PRIVATE_TEXT), ("yak", "# Public\n"), ("open", "---\ntitle: x\n")):
            with open(self.root / f"wiki/docs/{name}.md", "wb") as handle:
                handle.write(start.encode("utf-8"))
                handle.truncate(16 * 1024 * 1024)
        tracemalloc.start()
        try:
            documents, warnings = knowledge.discover(self.root, ["docs"])
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 12 * 1024 * 1024)
        self.assertEqual(warnings, ["skipped wiki/docs/yak.md: larger than 2048 KiB"])
        self.assertFalse([d.rel for d in documents if d.path.stem in {"zebra", "yak", "open"}])


if __name__ == "__main__":
    import unittest

    unittest.main()
