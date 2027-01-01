"""First-use regressions for task completion, indexing and linked context."""
import json
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from wp03_support import IsolatedHome, git, git_available


class FirstUseTests(IsolatedHome):
    def create(self, title="First task", body="Do it"):
        code, out, err = self.make("task", "new", body, "--title", title, "--json")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.make("task", "start", "TASK-001")[0], 0)
        return self.root / json.loads(out)["path"]

    def check_no_head(self):
        path = self.create()
        args = ("task", "complete", "TASK-001", "--not-verified", "offsite run")
        before = path.read_bytes()
        code, out, err = self.make(*args, "--base", "HEAD")
        self.assertEqual(code, 2)
        base_error = out + err
        self.assertEqual(path.read_bytes(), before)
        code, out, err = self.make(*args, "--json")
        self.assertEqual(code, 0, out + err)
        warnings = " ".join(json.loads(out)["warnings"])
        self.assertIn("no completion evidence", warnings)
        self.assertIn("--not-verified", warnings)
        text = path.read_text(encoding="utf-8")
        self.assertIn("completed", text)
        self.assertNotIn("Completion Evidence", text)
        self.assertNotIn("offsite run", text)
        self.assertEqual(self.make(*args)[0], 2)
        self.assertIn("--base", base_error)

    def test_outside_git(self):
        self.check_no_head()

    def test_unborn(self):
        if not git_available():
            self.skipTest("Git unavailable")
        git(self.root, "init", "-q")
        self.check_no_head()

    def test_labels(self):
        self.create("Use [x] and [[target|alias]] in title")
        index = self.read("wiki/tasks/tasks-index.md")
        self.assertNotIn("[x]", index)
        self.assertNotIn("[[target", index)
        self.assertEqual(index.count("[[tasks/TASK-001"), 2)
        self.assertEqual(self.make("task", "new", "Do it", "--title", "C# | parser")[0], 0)
        self.assertIn("TASK-002 - C# | parser]]", self.read("wiki/tasks/tasks-index.md"))

    def test_brackets_only(self):
        self.create("[]")
        self.assertEqual(self.read("wiki/tasks/tasks-index.md").count("|TASK-001]]"), 2)

    def test_missing(self):
        paths = ("a.py", "wiki/docs/old.md")
        for path in paths:
            (self.root / path).write_text("# Test", encoding="utf-8")
        self.create(body="[a](../../a.py) [doc](../docs/old.md) [web](https://example.org)")
        args = ("context", "--task", "TASK-001")
        self.assertFalse(json.loads(self.make(*args, "--json")[1])["warnings"])
        for path in paths:
            (self.root / path).rename(self.root / (path + ".new"))
        warnings = " ".join(json.loads(self.make(*args, "--json")[1])["warnings"])
        markdown = self.make(*args)[1]
        for path in paths:
            self.assertIn(path, warnings)
            self.assertIn("WARNING: missing linked file: " + path, markdown)
        self.assertNotIn("example.org", warnings)

    def test_hidden_aliases(self):
        path = self.root / "wiki/docs/acme-merger.md"
        path.write_text("---\nprivate: true\n---\n# Hidden\n", encoding="utf-8")
        self.create(body="[[acme-merger]] [x](../docs/acme-merger) [[wiki/docs/acme-merger]] "
                         "[[acme-merger.md]] [x](docs/acme-merger.md) [x](../docs/acme-merger.md:12)")
        data = json.loads(self.make("context", "--task", "TASK-001", "--json")[1])
        self.assertEqual(data["warnings"], [])
        self.assertEqual([o["count"] for o in data["omitted"] if o["reason"] == "private"], [1])
        self.assertNotIn("acme-merger", str(data["references"]))

    def test_explicit_local_links(self):
        for name in ("a.py", "my file.py", "a(1).py"):
            (self.root / name).touch()
        self.create(body=(
            "[a](a.py?plain=1) [b](my%20file.py) [c](<../../a.py>) [d](a(1).py) [e](a.py:12) "
            "[[DEC-001]] [[TASK-002]] [[wiki/docs/project-overview]] "
            "`[a](fake.py)` <!-- [[comment]] --> handlers[i](event) handlers[i](event.name) [[ -f x ]] "
            "[a](./../../../other/x.py) [[../../../other/x]] [b](~/x.md) "
            '[a](/src/gone.py) [b](<../../src/gone b.py>) [c](gone.py "Title")'
        ))
        data = json.loads(self.make("context", "--task", "TASK-001", "--json")[1])
        self.assertEqual(data["warnings"], [
            "missing linked file: src/gone.py", "missing linked file: src/gone b.py",
            "missing linked file: gone.py",
        ])

    def test_public_targets_win_over_private_aliases(self):
        for name in ("docs/readme", "docs/api", "notes/docs-rules"):
            path = self.root / f"wiki/{name}.md"
            path.parent.mkdir(exist_ok=True)
            path.write_text("---\nprivate: true\n---\n# Hidden\n", encoding="utf-8")
        (self.root / "README.md").touch()
        (self.root / "docs").mkdir(exist_ok=True)
        (self.root / "docs/api.md").touch()
        (self.root / "wiki/docs/docs-rules.md").write_text("# Public guide", encoding="utf-8")
        self.create(body="[r](../../README.md) [a](../../docs/api.md) `docs/api.md` [[docs-rules]]")
        data = json.loads(self.make("context", "--task", "TASK-001", "--json")[1])
        self.assertEqual(set(data["references"]["files"]), {"README.md", "docs/api.md"})
        self.assertIn("wiki/docs/docs-rules.md", [item["path"] for item in data["items"]])
        self.assertFalse(any(o["reason"] == "private" for o in data["omitted"]))

    def test_baseline_markdown_selections(self):
        # Expected selections checked against the pre-notice parser at 9eada62.
        labels = ("plain", "a `code` label", "two\nlines", "a [b] c", r"a\]b", "![badge](../../i.png)")
        (self.root / "i.png").touch()
        task = self.create()
        original = task.read_text(encoding="utf-8")
        guide = "wiki/docs/docs-rules.md"
        (self.root / guide).write_text("# Guide", encoding="utf-8")
        for label in labels:
            with self.subTest(label=label):
                task.write_text(original + f"\n[{label}](../docs/docs-rules.md)\n", encoding="utf-8")
                data = json.loads(self.make("context", "--task", "TASK-001", "--json")[1])
                selected = [i["path"] for i in data["items"] if "linked" in i["selection"]]
                self.assertEqual(selected, [guide])
                self.assertEqual(data["references"]["files"], ["i.png"] if label.startswith("!") else [])

    def link(self, name, target):
        try:
            (self.root / name).symlink_to(target, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable: {exc}")

    def linked_context(self, body):
        self.create(body=body)
        code, out, err = self.make("context", "--task", "TASK-001", "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_public_page_through_symlink(self):
        docs = self.root / "wiki/docs"
        (docs / "docs-rules.md").write_text("# Public guide", encoding="utf-8")
        self.link("documentation", docs)
        (self.root / "a.py").touch()
        self.link("link.py", self.root / "a.py")
        data = self.linked_context("[guide](../../documentation/docs-rules.md) [file](../../link.py)")
        self.assertIn("wiki/docs/docs-rules.md", [i["path"] for i in data["items"] if "linked" in i["selection"]])
        self.assertEqual(data["references"]["files"], ["a.py"])

    def test_private_page_through_symlink(self):
        docs = self.root / "wiki/docs"
        (docs / "private.md").write_text("---\nprivate: true\n---\n# Hidden", encoding="utf-8")
        self.link("documentation", docs)
        data = self.linked_context("[page](../../documentation/private.md)")
        self.assertEqual(data["references"]["files"], [])
        self.assertEqual(data["warnings"], [])
        self.assertEqual([o["count"] for o in data["omitted"] if o["reason"] == "private"], [1])
        self.assertNotIn("wiki/docs/private.md", [i["path"] for i in data["items"]])

    def test_external_folder_symlink_is_not_a_reference(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "a.py").touch()
        self.link("external", outside)
        data = self.linked_context("[file](../../external/a.py)")
        self.assertEqual(data["references"]["files"], [])
