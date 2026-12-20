"""Generated folder indexes are byte-identical however they are produced.

Creating a private document refreshes no index (it is never indexed), so the
generated region must not depend on private or manually linked documents:
``lliki index --check`` has to exit 0 right after creation and a full
``lliki index`` run must change nothing (regression: a private note left
``wiki/notes/notes-index.md`` stale by one blank line).

One fresh repository per test and per folder kind, so a failure in one folder
cannot mask or cause another.
"""
from __future__ import annotations

import hashlib
import unittest
from pathlib import Path

from lliki.core.indexing import GENERATED_ID, render_region
from lliki.core.patching import extract_section

from wp03_support import IsolatedHome


def tree_hash(root: Path) -> str:
    """One hash over every file below ``root`` except ``.git``."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if ".git" in relative.parts or not path.is_file():
            continue
        digest.update(relative.as_posix().encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


class FolderIndexScenarios:
    """Scenarios shared by the notes, exploratory and tasks folders."""

    command = ""  # CLI command that creates a document of the kind
    folder = ""  # wiki sub-folder that owns the index

    def create(self, text: str, *, private: bool) -> None:
        flags = ["--private"] if private else ["--public", "--index"]
        code, _, err = self.make(self.command, "-n", text, *flags)
        self.assertEqual(code, 0, err)

    @property
    def index_file(self) -> Path:
        return self.root / "wiki" / self.folder / f"{self.folder}-index.md"

    def region(self) -> str:
        return extract_section(self.index_file.read_text(encoding="utf-8"), GENERATED_ID, kind="generated")

    def assert_check_and_idempotent(self) -> None:
        """index --check passes and a full index run changes nothing."""
        code, out, err = self.make("index", "--check")
        self.assertEqual(code, 0, out + err)
        before = tree_hash(self.root)
        code, _, err = self.make("index")
        self.assertEqual(code, 0, err)
        self.assertEqual(tree_hash(self.root), before, "a full index run changed the tree")

    def assert_matches_rebuild(self) -> None:
        """The incrementally produced region is the one a rebuilt index file gets."""
        incremental = self.region()
        self.index_file.unlink()
        code, _, err = self.make("index", self.folder)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.region(), incremental)
        text = self.index_file.read_text(encoding="utf-8")
        self.assertEqual(self.region(), render_region(self.root, self.index_file.parent, text).strip())

    def assert_consistent(self) -> None:
        self.assert_check_and_idempotent()
        self.assert_matches_rebuild()

    def test_fresh_repository(self):
        self.assert_consistent()

    def test_only_private_documents(self):
        self.create(f"# Private only {self.folder}", private=True)
        self.assert_consistent()

    def test_private_then_public_mix(self):
        self.create(f"# Hidden first {self.folder}", private=True)
        self.create(f"# Shared second {self.folder}", private=False)
        self.assert_consistent()
        text = self.index_file.read_text(encoding="utf-8")
        self.assertIn(f"Shared second {self.folder}", text)
        self.assertNotIn(f"Hidden first {self.folder}", text)

    def test_public_then_private_mix(self):
        self.create(f"# Shared first {self.folder}", private=False)
        self.create(f"# Hidden second {self.folder}", private=True)
        self.assert_consistent()

    def test_only_public_documents(self):
        self.create(f"# Public only {self.folder}", private=False)
        self.assert_consistent()

    def test_private_document_leaves_the_index_byte_identical(self):
        before = self.index_file.read_bytes()
        self.create(f"# Invisible {self.folder}", private=True)
        self.assertEqual(self.index_file.read_bytes(), before)
        self.assert_check_and_idempotent()

    def test_check_passes_after_every_creation_step(self):
        for step, private in enumerate((True, False, True, True, False)):
            self.create(f"# Step {step} {self.folder}", private=private)
            code, out, err = self.make("index", "--check")
            self.assertEqual(code, 0, f"step {step}: {out}{err}")


class NotesIndexConsistencyTests(FolderIndexScenarios, IsolatedHome):
    use_git = True
    command, folder = "notes", "notes"

    def test_manually_linked_document_does_not_shape_the_region(self):
        """A document linked by hand outside the region is not listed, so it must
        not add a blank line either."""
        empty_region = self.region()
        (self.root / "wiki" / "notes" / "hand-linked.md").write_text("# Hand linked\n", encoding="utf-8", newline="\n")
        with self.index_file.open("ab") as handle:
            handle.write(b"\nSee [[hand-linked]].\n")
        self.assert_check_and_idempotent()
        self.assertEqual(self.region(), empty_region)


class ExploratoryIndexConsistencyTests(FolderIndexScenarios, IsolatedHome):
    use_git = True
    command, folder = "explore", "exploratory"


class TasksIndexConsistencyTests(FolderIndexScenarios, IsolatedHome):
    use_git = True
    command, folder = "tasks", "tasks"


if __name__ == "__main__":
    unittest.main()
