"""Approved local lesson snapshots and a consumer independent of lliki internals."""
import json
import os
import re
import runpy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import config, learning, records
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig
from wp03_support import IsolatedHome, git, run, snapshot


def documented_snapshot():
    spec = (Path(__file__).resolve().parents[1] / "EXTENSIONS.md").read_text(encoding="utf-8")
    return spec.split("### 4.7 Shared learning snapshot v1")[1].split("```markdown\n")[1].split("```")[0]


def consume(text):
    """Read the v1 grammar in EXTENSIONS.md using only the standard library."""
    lines = text.split("\n")
    if len(lines) < 6 or lines[0] != "<!-- lliki:shared-learning:start -->" or lines[-3:] != [
        "", "<!-- lliki:shared-learning:end -->", ""
    ]:
        raise ValueError("Incomplete snapshot")
    if lines[1] != "schema_version: 1":
        raise ValueError("Unsupported snapshot version")
    project = re.fullmatch(r"project_id: ([a-z0-9]+(?:-[a-z0-9]+)*)", lines[2])
    if not project:
        raise ValueError("Missing project")
    slug = project[1]
    known = ("title", "observed_behavior", "root_cause", "resolution", "prevention")
    result = []
    previous = 0
    i = 3
    while i < len(lines) - 3:
        heading = re.fullmatch(r"## (LL-([0-9]{3,}))", lines[i + 1])
        if lines[i] or not heading or int(heading[2]) <= previous:
            raise ValueError("Invalid lesson order")
        previous = int(heading[2])
        item = dict(schema_version=1, project_id=slug, lesson_id=heading[1], key=f"{slug}:{heading[1]}")
        i += 2
        seen = set()
        order = -1
        while lines[i]:
            field = re.fullmatch(r"- ([a-z_]+): (.*)", lines[i])
            if not field or field[1] in seen:
                raise ValueError("Invalid field")
            name = field[1]
            try:
                value = json.loads(field[2])
            except ValueError:
                raise ValueError("Invalid value") from None
            if not isinstance(value, str) or not value:
                raise ValueError("Expected nonempty text")
            seen.add(name)
            if name in known:
                position = known.index(name)
                if position <= order:
                    raise ValueError("Out-of-order field")
                order = position
                item[name] = value
            # Unknown optional fields are additive and ignored by readers.
            i += 1
        if not item.get("title"):
            raise ValueError("Missing title")
        result.append(item)
    return result


class LearningTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.shared = self.root.parent / "shared"
        self.target = self.shared / "sentry.md"
        self.source = self.root / "wiki/lessons_learned.md"

    def enable(self, **others):
        projects = {str(self.root): "sentry", **others}
        config.set_value("shared_learning", {"directory": str(self.shared), "projects": projects})

    def add(self, title="Avoid stalls", *args):
        code, out, err = self.make("lesson", "new", "--title", title, "--share-learning", "--json", *args)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def sync(self, expected=0):
        code, out, err = self.make("learning", "sync")
        self.assertEqual(code, expected, (out, err))

    def test_documented_example_is_readable(self):
        item, = consume(documented_snapshot())
        self.assertEqual(item["key"], "sentry:LL-008")
        self.assertEqual(item["observed_behavior"], "Samples missed\nThe callback ran late")

    def test_independent_reader_rejects_documented_grammar_violations(self):
        example = documented_snapshot()
        observed = '- observed_behavior: "Samples missed\\nThe callback ran late"'
        root = '- root_cause: "Processing in the callback"'
        self.assertIn(observed, example)
        self.assertIn(root, example)
        variants = {
            "empty optional": example.replace(observed, '- observed_behavior: ""'),
            "empty title": example.replace('- title: "Avoid blocking DMA callbacks"', '- title: ""'),
            "out-of-order fields": example.replace(f"{observed}\n{root}", f"{root}\n{observed}"),
            "duplicate field": example.replace(root, f"{root}\n{root}"),
            "non-string value": example.replace(observed, "- observed_behavior: 3"),
            "unquoted value": example.replace(observed, "- observed_behavior: Samples"),
        }
        for label, bad in variants.items():
            with self.subTest(label=label):
                self.assertNotEqual(bad, example)
                with self.assertRaises(ValueError):
                    consume(bad)

    def test_independent_reader_ignores_unknown_optional_fields(self):
        example = documented_snapshot()
        augmented = example.replace(
            '- prevention: "Measure latency"\n',
            '- prevention: "Measure latency"\n- future_field: "extension value"\n',
        )
        self.assertNotEqual(augmented, example)
        item, = consume(augmented)
        self.assertEqual(item["key"], "sentry:LL-008")
        self.assertEqual(item["title"], "Avoid blocking DMA callbacks")
        self.assertNotIn("future_field", item)

    def test_disabled_unmapped_and_dry_run_never_probe_shared_folder(self):
        with mock.patch.object(learning, "is_link_like", side_effect=AssertionError("access")):
            self.assertEqual(self.add()["warnings"], [])
            config.set_value("shared_learning.directory", str(self.shared))
            self.assertEqual(self.add()["warnings"], [])
            config.set_value("shared_learning.projects", {str(self.root.parent / "other"): "other"})
            self.assertEqual(self.add()["warnings"], [])
            self.sync(2)
            self.enable()
            before = snapshot(self.root)
            self.add("Preview", "--dry-run")
            self.assertEqual(self.make("learning", "sync", "--dry-run")[0], 0)
            self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.shared.exists())

    def test_collision_and_invalid_paths_refused(self):
        for projects in ({str(self.root): "same", str(self.root.parent): "same"},
                         {"relative": "ok"}, {str(self.root): "../bad"}, {str(self.root): "NUL"},
                         {str(self.root): "con"}, {str(self.root): "two words"}):
            with self.assertRaises(config.ConfigError):
                config.set_value("shared_learning.projects", projects)
        for directory in ("relative", str(self.root / "../unsafe")):
            with self.assertRaises(config.ConfigError):
                config.set_value("shared_learning.directory", directory)

    def test_linked_worktree_not_implicitly_enrolled(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        linked = self.root.parent / "linked"
        result = git(self.root, "worktree", "add", "-q", str(linked), "-b", "side")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.enable()
        self.assertEqual(run("lesson", "new", "--title", "Other", "--share-learning", "--root", str(linked))[0], 0)
        self.assertFalse(self.shared.exists())

    def test_portable_keys_multiline_edit_and_withdrawal(self):
        other = self.root.parent / "bms"
        other.mkdir()
        git(other, "init", "-q")
        initialize_repository(other, SetupConfig(), interactive=False, yes=True)
        self.enable(**{str(other): "bms"})
        observed = 'A "late" event\n\n  repeated µs delay'
        self.assertFalse(self.add("DMA", "--observed", observed, "--root-cause", "Blocking",
                                  "--resolution", "Queue work", "--prevention", "Measure",
                                  "--evidence", "/private/wiki/raw/sessions/trace.txt")["warnings"])
        self.assertEqual(run("lessons", "new", "--title", "DMA", "--share-learning", "--root", str(other))[0], 0)
        self.assertEqual(self.make("lesson", "new", "--title", "Local only")[0], 0)
        data = self.target.read_text(encoding="utf-8")
        first, = consume(data)
        second, = consume((self.shared / "bms.md").read_text(encoding="utf-8"))
        self.assertEqual(first, dict(schema_version=1, project_id="sentry", lesson_id="LL-001",
                                    key="sentry:LL-001", title="DMA", observed_behavior=observed,
                                    root_cause="Blocking", resolution="Queue work", prevention="Measure"))
        self.assertEqual(second["key"], "bms:LL-001")
        self.assertNotIn("prevention", second)
        self.assertNotIn("private", data)
        self.assertNotIn("Local only", data)
        for bad in (data[:-10], data.replace("schema_version: 1", "schema_version: 9"),
                    data.replace("## LL-001", "## bad")):
            with self.assertRaises(ValueError):
                consume(bad)
        with mock.patch.object(learning, "atomic_write", side_effect=AssertionError("rewritten")):
            self.sync()
        edited = self.source.read_text(encoding="utf-8").replace("DMA", "Updated DMA")
        self.source.write_text(edited, encoding="utf-8")
        self.sync()
        updated, = consume(self.target.read_text(encoding="utf-8"))
        self.assertEqual(updated["key"], first["key"])
        self.assertEqual(updated["title"], "Updated DMA")
        self.source.write_text(edited.replace("- **Share learning:** true", ""), encoding="utf-8")
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8")), [])

    def test_invalid_source_preserves_last_good_snapshot(self):
        self.enable()
        self.add()
        old = self.target.read_bytes()
        valid = self.source.read_text(encoding="utf-8")
        for bad in ("", "broken", "# Lessons Learned\nLL-001: lost\n",
                    "# Lessons Learned\n### Notes\n", "# Lessons Learned\nSetext\n====\n",
                    "# Lessons Learned\n# Other\n",
                    "# Lessons Learned\n\n- **Observed behavior:** lost\n",
                    "# Lessons Learned\n\n- lost\n", "# Lessons Learned\n\n1. lost\n",
                    "# Lessons Learned\n\n> - lost\n",
                    "# Lessons Learned\n\n**Observed behavior:** lost\n",
                    valid + "\n- **Observed behavior:** lost\n",
                    valid + "\nLL-002: lost\n",
                    valid + "\n## LL-1: Duplicate\n", valid + "\n## LL-bad\n",
                    valid.replace("## LL-001", "### LL-001"), valid.replace("true", "tr<!-- -->ue"),
                    valid.replace("true", "tr--!>ue"),
                    valid + "\n<!--", valid + "\n~~~", valid + "\n<<<<<<< HEAD",
                    "---\nprivate: true\n---\n" + valid, valid.replace("Avoid stalls", "token=abc"),
                    valid.replace("Resolution:", "Resolution (private):"),
                    valid.replace("Share learning:** true", "Share learning**true"),
                    valid.replace("Avoid stalls", "[[notes/private]]"),
                    valid.replace("Avoid stalls", "wiki/raw/sessions/trace"),
                    valid.replace("Avoid stalls", "C:\\Users\\me"), valid.replace("Avoid stalls", "/home/user")):
            with self.subTest(bad=bad[-45:]):
                self.source.write_text(bad, encoding="utf-8")
                self.sync(2)
                self.assertEqual(self.target.read_bytes(), old)
        self.source.write_bytes(b"\xff")
        self.sync(2)
        self.source.unlink()
        self.sync(2)
        self.assertEqual(self.target.read_bytes(), old)

    def test_damaged_structure_warns_preserves_snapshot_and_keeps_local_write(self):
        self.enable()
        self.add()
        old = self.target.read_bytes()
        valid = self.source.read_text(encoding="utf-8")
        self.source.write_text("# Lessons Learned\nLL-001: lost\n", encoding="utf-8")
        code, out, err = self.make("learning", "sync")
        self.assertEqual(code, 2)
        self.assertIn("orphan", err.casefold())
        self.assertEqual(self.target.read_bytes(), old)

        self.source.write_text(valid + "\nLL-002: lost\n", encoding="utf-8")
        result = self.add("Still local")
        self.assertEqual(self.target.read_bytes(), old)
        self.assertIn("learning sync", result["warnings"][0])
        self.assertIn("orphan", result["warnings"][0].casefold())
        self.assertIn("Still local", self.source.read_text(encoding="utf-8"))

        # Legitimate empty sources and marker-based withdrawal still clear the view.
        self.source.write_text(
            "# Lessons Learned\n\nRecord only confirmed, reusable, and non-obvious findings.\n", encoding="utf-8"
        )
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8")), [])
        self.source.write_text(valid, encoding="utf-8")
        self.sync()
        self.assertEqual(len(consume(self.target.read_text(encoding="utf-8"))), 1)
        self.source.write_text(
            valid.replace("- **Share learning:** true", "- **Share learning:** false"), encoding="utf-8"
        )
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8")), [])

    def test_dangling_lesson_fragments_are_rejected_before_withdrawal(self):
        self.enable()
        self.add()
        old = self.target.read_bytes()
        valid = self.source.read_text(encoding="utf-8")
        fragments = {
            "dangling field bullet": "- **Observed behavior:** lost",
            "plain top-level bullet": "- lost",
            "star bullet": "* **Observed behavior:** lost",
            "numbered item": "1. lost",
            "numbered parenthesis": "2) lost",
            "blockquote bullet": "> - lost",
            "blockquote field": "> **Observed behavior:** lost",
            "emphasis field": "**Observed behavior:** lost",
            "underscore field": "_Observed behavior_ lost",
            "plain field": "Observed behavior: lost",
        }
        for label, fragment in fragments.items():
            with self.subTest(label=label):
                self.source.write_text("# Lessons Learned\n\n" + fragment + "\n", encoding="utf-8")
                code, out, err = self.make("learning", "sync")
                self.assertEqual(code, 2, (out, err))
                self.assertIn("dangling", err.casefold())
                self.assertEqual(self.target.read_bytes(), old)

        # A local lesson write remains saved and surfaces a clear warning.
        self.source.write_text("# Lessons Learned\n\n- **Observed behavior:** lost\n", encoding="utf-8")
        result = self.add("Still local")
        self.assertEqual(self.target.read_bytes(), old)
        self.assertIn("Lesson saved locally", result["warnings"][0])
        self.assertIn("learning sync", result["warnings"][0])
        self.assertIn("dangling", result["warnings"][0].casefold())
        self.assertIn("Still local", self.source.read_text(encoding="utf-8"))

        # The documented prose-only empty template still clears the view.
        self.source.write_text(
            "# Lessons Learned\n\nRecord only confirmed, reusable, and non-obvious findings.\n", encoding="utf-8"
        )
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8")), [])

        # Restore a valid shared lesson, then withdraw it by removing the marker.
        self.source.write_text(valid, encoding="utf-8")
        self.sync()
        self.assertEqual(len(consume(self.target.read_text(encoding="utf-8"))), 1)
        self.source.write_text(valid.replace("- **Share learning:** true\n", ""), encoding="utf-8")
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8")), [])

    def test_ambiguous_nested_fields_are_never_projected(self):
        self.enable()
        self.add()
        old = self.target.read_bytes()
        valid = self.source.read_bytes()
        for prefix in (
            "- **Evidence:**", "- **Evidence (private):**", "  * **Related task (private)**:",
            "+ **Private content:**", "1. **Raw session:**", "2) **Evidence (private)**:",
            "- **Other field:**", "  - unlabelled", "Evidence (internal):",
            "Evidence [private]:", "**Related task (private)**:", "> **Evidence (private):**",
            "RELATED TASKS (local):", "Private content:", "private-content (local):",
            "Private notes:", "**Raw session (private):**", "raw_sessions:",
        ):
            with self.subTest(prefix=prefix):
                self.source.write_bytes(valid)
                resolution = f"Queue work\n{prefix} internal-only data"
                result = self.add("New", "--resolution", resolution)
                self.assertTrue(result["warnings"])
                self.assertIn("learning sync", result["warnings"][0])
                self.assertEqual(self.target.read_bytes(), old)
                self.assertIn("internal-only data", self.source.read_text(encoding="utf-8"))

    def test_comments_and_fences_do_not_opt_in(self):
        self.enable()
        self.source.write_text("# Lessons\n## LL-001: Hidden\n<!--\n- **Share learning:** true\n-->\n"
                               "~~~\n- **Share learning:** true\n~~~\n", encoding="utf-8")
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8")), [])

    def test_unmanaged_and_corrupt_targets_preserve_local_success(self):
        self.enable()
        self.shared.mkdir()
        unknown = self.shared / "notes.md"
        unknown.write_text("owner", encoding="utf-8")
        self.target.write_bytes(b"owner")
        result = self.add()
        self.assertIn("LL-001", self.source.read_text(encoding="utf-8"))
        self.assertIn("learning sync", result["warnings"][0])
        self.assertEqual(self.target.read_bytes(), b"owner")
        self.target.unlink()
        self.sync()
        good = self.target.read_bytes()
        for bad in (good[:-10], good.replace(b"sentry", b"other"), good.replace(b"version: 1", b"version: 2"),
                    good.replace(b"## LL-001", b"## LL-001\n## LL-001")):
            self.target.write_bytes(bad)
            self.sync(2)
            self.assertEqual(self.target.read_bytes(), bad)
        self.assertEqual(unknown.read_bytes(), b"owner")
        self.target.write_bytes(good)
        with mock.patch.object(learning, "atomic_write", side_effect=OSError("disk full")):
            self.assertIn("disk full", self.add("Next")["warnings"][0])
        self.assertEqual(self.target.read_bytes(), good)
        self.sync()
        self.assertEqual(len(consume(self.target.read_text(encoding="utf-8"))), 2)

    def test_writer_refuses_noncanonical_existing_snapshot(self):
        self.enable()
        self.add("DMA", "--observed", "Late", "--root-cause", "Blocking")
        good = self.target.read_text(encoding="utf-8")
        observed = '- observed_behavior: "Late"'
        root = '- root_cause: "Blocking"'
        self.assertIn(observed, good)
        self.assertIn(root, good)
        variants = {
            "empty optional": good.replace(observed, '- observed_behavior: ""'),
            "out-of-order fields": good.replace(f"{observed}\n{root}", f"{root}\n{observed}"),
            "unknown optional": good.replace(f"{root}\n", f'{root}\n- future_field: "x"\n'),
        }
        for label, bad in variants.items():
            with self.subTest(label=label):
                self.assertNotEqual(bad, good)
                self.target.write_bytes(bad.encode("utf-8"))
                self.sync(2)
                self.assertEqual(self.target.read_text(encoding="utf-8"), bad)
                self.target.write_bytes(good.encode("utf-8"))
        self.sync()
        self.assertEqual(consume(self.target.read_text(encoding="utf-8"))[0]["title"], "DMA")

    def test_append_failure_warns_and_configuration_collisions_keep_local_lesson(self):
        self.enable()
        self.shared.mkdir()
        self.target.write_bytes(b"owned")
        code, out, err = self.make("append", "lesson", "## First")
        self.assertEqual(code, 0)
        self.assertIn("learning sync", err)
        code, out, err = self.make("append", "wiki/lessons_learned.md", "## Second", "--json")
        self.assertEqual(code, 0, err)
        self.assertIn("learning sync", json.loads(out)["warnings"][0])
        raw = config.read_raw()
        raw["shared_learning"]["projects"][str(self.root.parent)] = "sentry"
        config.config_path().write_text(json.dumps(raw), encoding="utf-8")
        self.assertIn("unique", self.add("Third")["warnings"][0])
        self.assertIn("LL-003: Third", self.source.read_text(encoding="utf-8"))
        self.assertEqual(self.target.read_bytes(), b"owned")

    def test_symlink_refused(self):
        self.enable()
        self.shared.mkdir()
        other = self.root.parent / "outside"
        other.write_bytes(b"owner")
        try:
            self.target.symlink_to(other)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertTrue(self.add()["warnings"])
        self.assertEqual(other.read_bytes(), b"owner")
        self.target.unlink()
        self.shared.rmdir()
        self.shared.symlink_to(self.root, target_is_directory=True)
        self.sync(2)
        self.assertFalse((self.root / self.target.name).exists())

    def test_symlinked_home_alias_ancestor_syncs_and_resolves_keys(self):
        base = self.root.parent
        real_home = base / "home-real"
        real_home.mkdir()
        alias_home = base / "home-alias"
        try:
            alias_home.symlink_to(real_home, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with mock.patch.dict(os.environ, {"HOME": str(alias_home), "USERPROFILE": str(alias_home)}):
            config.set_value("shared_learning", {
                "directory": str(alias_home / "learning"),
                "projects": {str(self.root): "sentry"},
            })
            folder, projects = config.learning_settings(config.load_config()["shared_learning"])
            self.assertEqual(folder, alias_home / "learning")
            self.assertEqual(projects, {self.root: "sentry"})
            self.assertEqual(config.learning_target(self.root), alias_home / "learning" / "sentry.md")
            self.add("Alias lesson")
            target = real_home / "learning" / "sentry.md"
            item, = consume(target.read_text(encoding="utf-8"))
            self.assertEqual(item["key"], "sentry:LL-001")
            self.sync()
            victim = base / "victim.txt"
            victim.write_bytes(b"owner")
            target.unlink()
            try:
                target.symlink_to(victim)
            except OSError:
                self.skipTest("symlinks unavailable")
            self.assertTrue(self.add("Blocked by link")["warnings"])
            self.assertEqual(victim.read_bytes(), b"owner")

    def test_symlinked_tmpdir_alias_ancestor_with_nested_base_syncs(self):
        base = self.root.parent
        real_tmp = base / "tmp-real"
        real_tmp.mkdir()
        alias_tmp = base / "tmp-alias"
        try:
            alias_tmp.symlink_to(real_tmp, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        with mock.patch.dict(os.environ, {"TMPDIR": str(alias_tmp / "nested")}):
            config.set_value("shared_learning.directory", str(alias_tmp / "nested" / "learning"))
            self.sync()
        self.assertTrue((real_tmp / "nested" / "learning" / "sentry.md").is_file())

    def test_sibling_symlink_shared_directory_is_refused(self):
        base = self.root.parent
        real_shared = base / "real-shared"
        real_shared.mkdir()
        alias_shared = base / "alias-shared"
        try:
            alias_shared.symlink_to(real_shared, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        config.set_value("shared_learning.directory", str(alias_shared / "learning"))
        self.sync(2)
        self.assertFalse((real_shared / "learning").exists())

    def test_alias_to_repository_shared_directory_is_refused(self):
        base = self.root.parent
        alias_repo = base / "repo-alias"
        try:
            alias_repo.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        config.set_value("shared_learning.directory", str(alias_repo / "learning"))
        self.sync(2)
        self.assertFalse((self.root / "learning").exists())

    def test_cross_parent_symlink_shared_directory_is_refused(self):
        base = self.root.parent
        parent = base / "one"
        parent.mkdir()
        target_dir = base / "two"
        target_dir.mkdir()
        alias_shared = parent / "alias-shared"
        try:
            alias_shared.symlink_to(target_dir, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        config.set_value("shared_learning.directory", str(alias_shared / "learning"))
        self.sync(2)
        self.assertFalse((target_dir / "learning").exists())

    def test_repo_local_symlinked_shared_directory_with_internal_target_is_refused(self):
        real = self.root / "real-shared"
        real.mkdir()
        link = self.root / "shared-link"
        try:
            link.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        config.set_value("shared_learning.directory", str(link / "learning"))
        self.sync(2)
        self.assertFalse((real / "learning").exists())

    def test_repo_local_symlinked_shared_directory_is_refused(self):
        outside = self.root.parent / "outside-shared"
        outside.mkdir()
        link = self.root / "shared-link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        config.set_value("shared_learning.directory", str(link / "learning"))
        self.sync(2)
        self.assertFalse((outside / "learning").exists())

    def test_symlink_component_inside_configured_path_is_refused(self):
        outside = self.root.parent / "outside-shared"
        outside.mkdir()
        real = self.root.parent / "real-shared"
        real.mkdir()
        link = real / "nested-link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.enable()
        config.set_value("shared_learning.directory", str(link / "learning"))
        self.sync(2)
        self.assertFalse((outside / "learning").exists())

    def test_symlinked_lock_is_refused(self):
        self.enable()
        self.shared.mkdir()
        victim = self.root.parent / "victim.txt"
        victim.write_bytes(b"owner")
        lock = learning.lock_path_for(self.target)
        try:
            lock.symlink_to(victim)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.sync(2)
        self.assertEqual(victim.read_bytes(), b"owner")
        self.assertFalse(self.target.exists())

    def test_legacy_append_and_parallel_writes(self):
        self.enable()
        for name in ("lesson", "wiki/lessons_learned.md"):
            self.assertEqual(self.make("append", name, "## Verified\n- **Share learning:** true")[0], 0)
        self.assertEqual(len(consume(self.target.read_text(encoding="utf-8"))), 2)

        def write(i):
            return records.create_record(self.root, records.LESSON, title=f"Lesson {i}", share_learning=True)

        read = learning.read_text_exact
        write_file = learning.atomic_write
        lock = learning.lock_path_for(self.target)

        def locked_read(path):
            self.assertTrue(lock.is_file())
            return read(path)

        def locked_write(*args, **kwargs):
            self.assertTrue(lock.is_file())
            return write_file(*args, **kwargs)

        with mock.patch.object(learning, "read_text_exact", locked_read), mock.patch.object(
            learning, "atomic_write", locked_write
        ), ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(write, range(10)))
        self.assertFalse([r for r in results if r["warnings"]])
        items = consume(self.target.read_text(encoding="utf-8"))
        self.assertEqual([i["lesson_id"] for i in items], [f"LL-{n:03}" for n in range(1, 13)])

    def test_git_folder_same_bytes_and_managed_guidance_only_when_enabled(self):
        self.assertNotIn("--share-learning", self.read("AGENTS.md"))
        self.enable()
        self.add()
        original = self.target.read_bytes()
        self.target.unlink()
        git(self.shared, "init", "-q")
        with mock.patch("subprocess.run", side_effect=AssertionError("no Git operations")):
            learning.sync(self.root)
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(git(self.shared, "status", "--porcelain").stdout.strip(), "?? sentry.md")
        self.assertEqual(self.make("update")[0], 0)
        contract = self.read("AGENTS.md")
        for phrase in ("--share-learning", "rg", "evidence", "approval", "applicability"):
            self.assertIn(phrase, contract)
        self.assertNotIn(str(self.shared), contract)
        self.assertNotIn("Avoid stalls", contract)
        config.set_value("shared_learning.directory", None)
        self.assertEqual(self.make("update")[0], 0)
        self.assertNotIn("--share-learning", self.read("AGENTS.md"))

    def test_receiving_project_finds_shared_lesson_without_auto_injection(self):
        receiver = self.root.parent / "bms"
        receiver.mkdir()
        git(receiver, "init", "-q")
        initialize_repository(receiver, SetupConfig(), interactive=False, yes=True)
        self.enable(**{str(receiver): "bms"})
        self.add("Avoid blocking DMA callbacks", "--observed", "Samples were missed during lengthy callback processing.",
                 "--root-cause", "Processing was performed in interrupt context.",
                 "--resolution", "Move processing outside the callback.",
                 "--prevention", "Keep interrupt callbacks short.")
        lesson, = consume(self.target.read_text(encoding="utf-8"))
        self.assertEqual((lesson["key"], lesson["project_id"], lesson["lesson_id"]),
                         ("sentry:LL-001", "sentry", "LL-001"))
        matches = [p.name for p in sorted(self.shared.glob("*.md")) if "Avoid blocking DMA" in p.read_text(encoding="utf-8")]
        self.assertEqual(matches, ["sentry.md"])

        self.assertEqual(run("task", "-n", "# Battery ADC sampler drops readings", "--root", str(receiver))[0], 0)
        self.assertEqual(run("update", "--root", str(receiver))[0], 0)
        agents = (receiver / "AGENTS.md").read_text(encoding="utf-8")
        for phrase in ("--share-learning", "rg", "applicability"):
            self.assertIn(phrase, agents)
        for leaked in ("Avoid blocking DMA", "sentry", "LL-001", str(self.shared)):
            self.assertNotIn(leaked, agents)
        code, out, err = run("context", "--root", str(receiver), "--task", "TASK-001", "--format", "markdown")
        self.assertEqual(code, 0, err)
        for leaked in ("Avoid blocking DMA", "sentry", "LL-001", "Move processing outside", str(self.shared)):
            self.assertNotIn(leaked, out)
        lessons = (receiver / "wiki/lessons_learned.md").read_text(encoding="utf-8")
        self.assertNotIn("Avoid blocking DMA", lessons)
        self.assertNotIn("sentry", lessons)
        self.assertEqual(sorted(p.name for p in self.shared.iterdir() if p.is_file()), ["sentry.md"])
