"""Optimization Phase 4: pruned wiki traversal in indexing and doctor.

``indexing.iter_wiki_dirs`` and the two doctor document loops used to list
every entry below ``wiki/`` with ``rglob`` and filter the result afterwards.
They now use ``os.walk(..., followlinks=False)`` and prune excluded trees in
place, so an excluded tree costs one directory listing and is never entered.

The three traversals intentionally differ, and these tests lock each rule:

* ``iter_wiki_dirs``: hidden folders (including ``.backup``) and their whole
  subtree, top-level ``templates`` and ``raw`` subtrees, the ``docs/examples``
  fixture tree and symlinked folders; nested ``notes/templates``,
  ``notes/raw`` or ``notes/examples`` are ordinary wiki folders.
* doctor main loop: only ``.backup`` folders (any depth), the top-level
  ``raw`` tree and the ``docs/examples`` fixture tree are pruned;
  ``templates`` and other hidden folders stay covered.
* doctor orphan check: additionally prunes the top-level ``templates`` tree.
"""
from __future__ import annotations

import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core.doctor import _iter_wiki_markdown, run_doctor
from lliki.core.indexing import iter_wiki_dirs
from lliki.core.knowledge import iter_markdown

try:
    from wp03_support import IsolatedHome
except ImportError:  # run from the repository root
    from tests.wp03_support import IsolatedHome


def put(path: Path, text: str = "# Doc\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def link(link_path: Path, target: Path, test: unittest.TestCase, *, directory: bool = True) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link_path, target_is_directory=directory)
    except (OSError, NotImplementedError):
        test.skipTest("symlinks are not available in this environment")


class IterWikiDirsPruningTests(unittest.TestCase):
    """Pruning rules and deterministic order of the folder list."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name).resolve()
        self.wiki = base / "wiki"
        self.outside = base / "outside"
        self.wiki.mkdir()
        self.outside.mkdir()

    def folders(self):
        return [path.relative_to(self.wiki).as_posix() for path in iter_wiki_dirs(self.wiki)]

    def test_missing_wiki_returns_no_folders(self):
        self.assertEqual(iter_wiki_dirs(self.wiki / "absent"), [])

    def test_sorted_folders_and_top_level_only_exclusions(self):
        # Created in reverse order: the result must not depend on creation order.
        for relative in (
            "notes/templates",  # nested templates: a normal wiki folder
            "notes/raw",        # nested raw: a normal wiki folder
            "docs/sub/deep",
            "templates/notes",  # top-level wiki/templates subtree: pruned
            "raw/sessions",     # top-level wiki/raw subtree: pruned
            ".backup/tasks",    # hidden backup tree: pruned
            ".obsidian/plugins",  # any hidden tree: pruned
            "notes/.backup",    # nested hidden tree: pruned
        ):
            (self.wiki / relative).mkdir(parents=True, exist_ok=True)
        put(self.wiki / "notes" / "doc.md")
        self.assertEqual(
            self.folders(),
            [".", "docs", "docs/sub", "docs/sub/deep", "notes", "notes/raw", "notes/templates"],
        )

    def test_docs_examples_fixture_tree_is_pruned_but_other_examples_folders_stay(self):
        for relative in (
            "docs/examples/minimal-repo/wiki",
            "docs/examples/minimal-repo/wiki/docs",
            "docs/sub",
            "notes/examples",
        ):
            (self.wiki / relative).mkdir(parents=True, exist_ok=True)
        self.assertEqual(
            self.folders(),
            [".", "docs", "docs/sub", "notes", "notes/examples"],
        )

    def test_hidden_folder_subtree_is_pruned_not_only_the_folder_entry(self):
        # The old rglob filter dropped a hidden folder entry but still reported
        # its non-hidden descendants (``wiki/.hidden/sub``). Whole-tree pruning
        # is the intended hidden rule.
        (self.wiki / ".hidden" / "sub" / "deep").mkdir(parents=True)
        (self.wiki / ".backup" / "nested").mkdir(parents=True)
        (self.wiki / "notes" / ".cache" / "inner").mkdir(parents=True)
        (self.wiki / "notes" / "kept").mkdir(parents=True)
        self.assertEqual(self.folders(), [".", "notes", "notes/kept"])

    def test_symlinked_folders_are_not_listed_and_symlink_loops_terminate(self):
        (self.wiki / "notes").mkdir()
        (self.outside / "sub").mkdir()
        link(self.wiki / "notes" / "linked", self.outside, self)
        link(self.wiki / "notes" / "loop", self.wiki, self)       # points back at the top
        link(self.outside / "back", self.wiki / "notes", self)    # outside -> wiki loop
        self.assertEqual(self.folders(), [".", "notes"])

    def test_excluded_trees_are_never_listed(self):
        for relative in (
            "notes", "templates/notes", "raw/sessions", ".backup/tasks", ".hidden/sub",
            "docs/examples/minimal-repo/wiki",
        ):
            (self.wiki / relative).mkdir(parents=True)
            put(self.wiki / relative / "doc.md")
        visited = []
        real_scandir = os.scandir

        def spy(path="."):
            visited.append(Path(os.fspath(path)))
            return real_scandir(path)

        with mock.patch("os.scandir", spy):
            iter_wiki_dirs(self.wiki)
        self.assertIn(self.wiki, visited)
        self.assertIn(self.wiki / "notes", visited)
        self.assertIn(self.wiki / "docs", visited)
        for pruned in ("templates", "raw", ".backup", ".hidden"):
            self.assertNotIn(self.wiki / pruned, visited)
            self.assertFalse(any(self.wiki / pruned in path.parents for path in visited))
        examples = self.wiki / "docs" / "examples"
        self.assertNotIn(examples, visited)
        self.assertFalse(any(examples == path or examples in path.parents for path in visited))


class DoctorTraversalTests(unittest.TestCase):
    """Pruned discovery keeps the document coverage each doctor loop intends."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name).resolve()
        self.wiki = base / "wiki"
        self.outside = base / "outside"
        self.wiki.mkdir()
        self.outside.mkdir()

    def relative(self, paths):
        return [path.relative_to(self.wiki).as_posix() for path in paths]

    def test_main_loop_prunes_only_backup_and_raw(self):
        keep = [
            put(self.wiki / "templates" / "notes" / "tpl.md"),
            put(self.wiki / "templates" / "tpl-root.md"),
            put(self.wiki / ".hidden" / "hidden.md"),
            put(self.wiki / "notes" / "note.md"),
            put(self.wiki / "notes" / "nested" / "templates" / "t.md"),
            put(self.wiki / "notes" / "nested" / "raw" / "r.md"),
        ]
        put(self.wiki / "tasks" / ".backup" / "old.md")
        put(self.wiki / "tasks" / ".backup" / "deep" / "old.md")
        put(self.wiki / "raw" / "sessions" / "session.md")
        put(self.wiki / "notes" / "raw" / "nested" / "kept.md")
        link(self.wiki / "linked", self.outside, self)
        put(self.outside / "outside.md")
        self.assertEqual(
            self.relative(_iter_wiki_markdown(self.wiki)),
            sorted(self.relative([*keep, self.wiki / "notes" / "raw" / "nested" / "kept.md"])),
        )

    def test_orphan_loop_also_prunes_top_level_templates(self):
        keep = [
            put(self.wiki / "notes" / "note.md"),
            put(self.wiki / "notes" / "nested" / "templates" / "t.md"),
            put(self.wiki / "notes" / "nested" / "raw" / "r.md"),
            put(self.wiki / ".hidden" / "hidden.md"),
        ]
        put(self.wiki / "templates" / "notes" / "tpl.md")
        put(self.wiki / "templates" / "tpl-root.md")
        put(self.wiki / "tasks" / ".backup" / "old.md")
        put(self.wiki / "raw" / "sessions" / "session.md")
        self.assertEqual(
            self.relative(_iter_wiki_markdown(self.wiki, skip_templates=True)),
            sorted(self.relative(keep)),
        )

    def test_docs_examples_pruned_by_both_loops_and_knowledge_discovery(self):
        keep = [
            put(self.wiki / "notes" / "note.md"),
            put(self.wiki / "notes" / "examples" / "keep.md"),
            put(self.wiki / "docs" / "docs-rules.md"),
        ]
        put(self.wiki / "docs" / "examples" / "minimal-repo" / "wiki" / "wiki-index.md")
        put(self.wiki / "docs" / "examples" / "extension-integration" / "README.md")
        expected = sorted(self.relative(keep))
        self.assertEqual(self.relative(_iter_wiki_markdown(self.wiki)), expected)
        self.assertEqual(self.relative(_iter_wiki_markdown(self.wiki, skip_templates=True)), expected)
        discovered = [path for path, _scope in iter_markdown(self.wiki.parent)]
        self.assertEqual(self.relative(discovered), expected)

    def test_documents_are_sorted_and_folders_named_markdown_are_traversed(self):
        inner = put(self.wiki / "notes" / "folder.md" / "inner.md")
        first = put(self.wiki / "notes" / "a.md")
        last = put(self.wiki / "notes" / "z.md")
        self.assertEqual(
            self.relative(_iter_wiki_markdown(self.wiki)),
            self.relative(sorted([first, inner, last])),
        )
        self.assertEqual(
            self.relative(_iter_wiki_markdown(self.wiki, skip_templates=True)),
            self.relative(sorted([first, inner, last])),
        )


class DoctorExclusionEquivalenceTests(IsolatedHome):
    """The doctor issue set for excluded and covered trees is unchanged."""

    use_git = True

    def codes_for(self, report, path):
        return {
            issue["code"]
            for issue in report["issues"]
            if issue["path"] == path
        }

    def test_backup_and_raw_documents_are_ignored_by_both_loops(self):
        # Content that would be reported if the file were scanned.
        payload = "# Excluded\n\nSee [[missing-link]] and .lliki/state.json\n"
        excluded = (
            "wiki/tasks/.backup/old.md",
            "wiki/tasks/.backup/nested/old.md",
            "wiki/raw/sessions/session.md",
        )
        for relative in excluded:
            put(self.root / relative, payload)
        report = run_doctor(self.root)
        for relative in excluded:
            self.assertEqual(self.codes_for(report, relative), set(), relative)

    def test_main_loop_still_covers_templates_and_hidden_folders(self):
        payload = "# Scanned\n\nSee [[missing-link]] and .lliki/state.json\n"
        for relative in ("wiki/templates/notes/tpl.md", "wiki/.hidden/hidden.md"):
            put(self.root / relative, payload)
        report = run_doctor(self.root)
        for relative in ("wiki/templates/notes/tpl.md", "wiki/.hidden/hidden.md"):
            codes = self.codes_for(report, relative)
            self.assertIn("legacy-runtime-reference", codes, relative)
            self.assertIn("WIKI002-broken-internal-link", codes, relative)

    def test_orphan_check_keeps_hidden_folders_and_nested_templates_raw(self):
        orphans = [
            "wiki/notes/orphan.md",
            "wiki/.hidden/orphan.md",
            "wiki/notes/templates/orphan.md",
            "wiki/notes/raw/orphan.md",
        ]
        not_orphans = [
            "wiki/templates/notes/tpl.md",
            "wiki/tasks/.backup/old.md",
            "wiki/raw/sessions/session.md",
            "wiki/notes/x.bak.1.md",
            "wiki/notes/other-index.md",
            "wiki/notes/index.md",
            "wiki/tasks/scratchpad.md",
            "wiki/tasks/dashboard.md",
        ]
        for relative in [*orphans, *not_orphans]:
            put(self.root / relative, "# Orphan candidate\n")
        report = run_doctor(self.root)
        for relative in orphans:
            self.assertIn("WIKI003-orphan-document", self.codes_for(report, relative), relative)
        for relative in not_orphans:
            self.assertNotIn("WIKI003-orphan-document", self.codes_for(report, relative), relative)

    def test_examples_fixture_is_ignored_by_doctor_and_index_checks(self):
        payload = "# Fixture\n\nSee [[missing-link]] and .lliki/state.json\n"
        fixture_index = self.root / "wiki/docs/examples/minimal-repo/wiki/wiki-index.md"
        put(fixture_index, payload)
        report = run_doctor(self.root)
        issue_paths = [issue["path"] for issue in report["issues"]]
        self.assertFalse(any(path.startswith("wiki/docs/examples/") for path in issue_paths), issue_paths)
        before = fixture_index.read_bytes()
        code, out, err = self.make("index", "--check")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.make("index", "docs")
        self.assertEqual(code, 0, err)
        self.assertFalse((self.root / "wiki/docs/examples/examples-index.md").exists())
        self.assertEqual(fixture_index.read_bytes(), before)

    def test_context_collections_ignore_examples(self):
        put(self.root / "wiki/docs/examples/minimal-repo/wiki/wiki-index.md", "# Fixture\n")
        put(self.root / "wiki/docs/examples/minimal-repo/wiki/docs/docs-index.md", "# Fixture\n")
        from lliki.core.context import discover_collections
        collections = discover_collections(self.root)
        self.assertFalse(any("examples" in name for name in collections), collections)

    def test_symlinked_folder_is_not_entered_by_either_loop(self):
        outside = Path(self._tmp.name).resolve() / "outside"
        outside.mkdir()
        payload = "# Linked\n\nSee [[missing-link]] and .lliki/state.json\n"
        put(outside / "linked.md", payload)
        link(self.root / "wiki/notes" / "linked", outside, self)
        report = run_doctor(self.root)
        paths = {issue["path"] for issue in report["issues"]}
        self.assertNotIn("wiki/notes/linked/linked.md", paths)
        self.assertFalse(any(path.startswith("wiki/notes/linked/") for path in paths), paths)


if __name__ == "__main__":
    unittest.main()
