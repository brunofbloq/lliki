"""LLIKI-094 / DEC-043: ``lliki cleanup`` resolves lliki's historical backups.

Synthetic fixtures and a fake clock only; temp repositories only. A backup
without an ownership sidecar is removed after the retention period only when
its name is lliki's strict ``<base>.bak.<YYYYMMDD-HHMMSS>-<6 digits|6 hex>``
(``bak`` in any case) AND it sits in a lliki backup folder or next to its base
file. Everything else (``x.BAK``, ``x.bak.1``, ``x.bak.old`` ...) stays manual
review and is never deleted.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import runpy
import stat
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from typing import Dict, List
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import backups as backups_mod
from lliki.core import cleanup as cleanup_mod
from lliki.core.backups import sidecar_for
from lliki.core.bootstrap import initialize_repository
from lliki.core.cleanup import run_cleanup, scan_artifacts
from lliki.core.doctor import run_doctor
from lliki.core.models import SetupConfig

DAY = 86400.0
# Far from the real clock on purpose: proves ages come from the name, not mtime.
NOW = datetime(2030, 6, 15, 12, 0, 0).timestamp()
ITEM_KEYS = {"kind", "code", "path", "action", "reason", "status"}
REPORT_KEYS = {"root", "dry_run", "retention_days", "items", "summary", "ok"}


def run_cli(*argv: str):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def stamp_at(epoch: float, tail: str) -> str:
    return datetime.fromtimestamp(epoch).strftime("%Y%m%d-%H%M%S") + "-" + tail


def tree_digest(root: Path) -> str:
    """Hash of names, kinds, contents and mtimes; never follows links."""
    digest = hashlib.sha256()
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs.sort()
        for name in sorted(dirs + files):
            path = Path(current) / name
            info = os.lstat(path)
            rel = path.relative_to(root).as_posix()
            if stat.S_ISLNK(info.st_mode):
                body = "link:" + os.readlink(path)
            elif stat.S_ISREG(info.st_mode):
                body = "file:" + hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                body = "dir"
            digest.update(f"{rel}|{body}|{info.st_mtime_ns}\n".encode("utf-8"))
    return digest.hexdigest()


def write(path: Path, data: bytes = b"payload") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def write_owned_backup(root: Path, path: Path, original: str, created: float, status: str = "complete") -> Path:
    """A current-format backup with a valid ownership sidecar."""
    data = write(path, b"owned backup bytes").read_bytes()
    meta = {
        "schema": backups_mod.SCHEMA_VERSION,
        "owner": "lliki",
        "backup": path.name,
        "original": original,
        "root": str(root),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "created": created,
        "operation": "update",
        "status": status,
    }
    sidecar_for(path).write_text(json.dumps(meta), encoding="utf-8")
    return path


class Fixture:
    """Every shape reported by the user, with expected outcomes at ``now``."""

    def __init__(self, root: Path, now: float) -> None:
        self.root = root
        self.now = now
        self.removed: List[Path] = []
        self.skipped: List[Path] = []
        self.manual: List[Path] = []
        self.untouched: List[Path] = []  # never reported at all
        self._build()

    def _build(self) -> None:
        root, now = self.root, self.now
        old, mid, young = now - 30 * DAY, now - 10 * DAY, now - 2 * DAY
        (root / ".git" / "lliki" / "backups").mkdir(parents=True)
        for name in ("CLAUDE.md", "AGENTS.md", "wiki/wiki-rules.md", "wiki/notes/notes-index.md",
                     "wiki/tasks/tasks-index.md", "wiki/docs/x.md", "wiki/docs/x", "wiki/docs/bakery.md",
                     "wiki/docs/a.md.orig", "wiki/docs/fake.tmp"):
            write(root / name, b"current " + name.encode())
        self.untouched += [root / "wiki/docs/bakery.md", root / "wiki/docs/a.md.orig", root / "wiki/docs/fake.tmp"]
        backup_dir = root / "wiki/tasks/.backup"
        state_backups = root / ".git/lliki/backups"

        # -- legacy, no sidecar, strict name, expired -> removed
        for path in (
            root / f"CLAUDE.md.bak.{stamp_at(old, '512024')}",                     # micro6, in place
            root / f"wiki/wiki-rules.md.bak.{stamp_at(old, '528800')}",            # micro6, nested
            root / f"wiki/notes/notes-index.md.BAK.{stamp_at(old, '430309')}",     # upper-case BAK
            root / f"wiki/tasks/tasks-index.md.Bak.{stamp_at(old, '160815')}",     # mixed case, in place
            backup_dir / f"dashboard.md.bak.{stamp_at(old, '663798')}",            # folder, base absent
            backup_dir / f"tasks-index.md.bak.{stamp_at(old, '691131')}",          # folder, base present
            backup_dir / f"resume.md.bak.{stamp_at(old, '123456')}",               # folder, base absent
            state_backups / f"AGENTS.md.bak.{stamp_at(old, '6fce0b')}",            # current format, sidecar lost
            state_backups / f"CLAUDE.md.Bak.{stamp_at(old, 'aaaaaa')}",
        ):
            self.removed.append(write(path))
        # -- current format with a valid sidecar, past retention -> removed with its sidecar
        self.removed.append(write_owned_backup(
            root, state_backups / f"AGENTS.md.bak.{stamp_at(mid, '1a2b3c')}", "AGENTS.md", mid))

        # -- within retention -> skipped
        for path in (
            root / f"CLAUDE.md.bak.{stamp_at(young, '111111')}",                   # legacy, in place
            backup_dir / f"tasks-index.md.bak.{stamp_at(young, '6f0ae6')}",        # legacy, folder
            root / f"CLAUDE.md.bak.{stamp_at(now + 3 * DAY, '222222')}",           # future-dated name
        ):
            self.skipped.append(write(path))
        self.skipped.append(write_owned_backup(
            root, backup_dir / f"tasks-index.md.bak.{stamp_at(young, '6f0ae7')}", "wiki/tasks/tasks-index.md", young))
        self.skipped.append(write_owned_backup(
            root, state_backups / f"AGENTS.md.bak.{stamp_at(young, '6fce0c')}", "AGENTS.md", young))

        # -- not lliki's strict name, or ownership unprovable -> manual review, kept
        docs = root / "wiki/docs"
        for path in (
            docs / "x.BAK",
            docs / "x.bak.1",
            docs / "x.bak.old",
            docs / "x.md.bak",
            docs / f"x.md.bak.20261301-000000-000000",                             # month 13
            docs / f"x.md.bak.{stamp_at(old, '12345')}",                           # 5-char tail
            docs / f"x.md.bak.{stamp_at(old, '1234567')}",                         # 7-char tail
            docs / f"x.md.bak.{stamp_at(old, 'ABCDEF')}",                          # upper-case hex
            docs / f"x.md.bak.{stamp_at(old, '12345g')}",                          # not hex
            docs / f"ghost.md.bak.{stamp_at(old, '123456')}",                      # strict, base absent here
            docs / f"x.md.bak.{stamp_at(old, '123456')}.1",                        # trailing garbage
            backup_dir / "notes.BAK",                                              # folder but not strict
            backup_dir / f"resume.md.bak.old",
            state_backups / "x.bak.old",
        ):
            self.manual.append(write(path))

    def paths(self, paths: List[Path]) -> List[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in paths)


def by_status(report: Dict, status: str) -> List[str]:
    return sorted(item["path"] for item in report["items"] if item["status"] == status)


class LegacyBackupCleanupTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name).resolve()
        self.fixture = Fixture(self.root, NOW)

    def test_dry_run_plans_exactly_the_expected_removals_and_changes_nothing(self):
        before = tree_digest(self.root)
        report = run_cleanup(self.root, dry_run=True, now=NOW)
        self.assertEqual(tree_digest(self.root), before)
        self.assertEqual(by_status(report, "would-remove"), self.fixture.paths(self.fixture.removed))
        self.assertEqual(by_status(report, "skipped"), self.fixture.paths(self.fixture.skipped))
        self.assertEqual(by_status(report, "manual-review"), self.fixture.paths(self.fixture.manual))
        self.assertEqual(by_status(report, "removed") + by_status(report, "failed"), [])
        self.assertEqual(report["summary"]["would-remove"], len(self.fixture.removed))
        self.assertTrue(report["ok"] and report["dry_run"])
        self.assertEqual(report, run_cleanup(self.root, dry_run=True, now=NOW))  # deterministic

    def test_real_run_removes_only_expected_files_and_second_run_is_idempotent(self):
        plan = run_cleanup(self.root, dry_run=True, now=NOW)
        survivors = self.fixture.skipped + self.fixture.manual + self.fixture.untouched
        contents = {path: path.read_bytes() for path in survivors}
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(by_status(report, "removed"), by_status(plan, "would-remove"))
        self.assertEqual(report["summary"]["removed"], len(self.fixture.removed))
        self.assertEqual(report["summary"]["failed"], 0)
        self.assertTrue(report["ok"])
        for path in self.fixture.removed:
            self.assertFalse(path.exists(), path.name)
            self.assertFalse(sidecar_for(path).exists(), path.name)
        for path, data in contents.items():
            self.assertEqual(path.read_bytes(), data, path.name)
        # idempotent: nothing left to remove, the rest is classified identically
        after = tree_digest(self.root)
        again = run_cleanup(self.root, now=NOW)
        self.assertEqual(again["summary"]["removed"], 0)
        self.assertEqual(again["summary"]["would-remove"], 0)
        self.assertEqual(by_status(again, "skipped"), self.fixture.paths(self.fixture.skipped))
        self.assertEqual(by_status(again, "manual-review"), self.fixture.paths(self.fixture.manual))
        self.assertEqual(tree_digest(self.root), after)

    def test_reasons_codes_and_item_shape(self):
        report = run_cleanup(self.root, dry_run=True, now=NOW)
        self.assertEqual(set(report), REPORT_KEYS)
        items = {item["path"]: item for item in report["items"]}
        for item in items.values():
            self.assertEqual(set(item), ITEM_KEYS)
        in_place = items[f"CLAUDE.md.bak.{stamp_at(NOW - 30 * DAY, '512024')}"]
        self.assertEqual((in_place["kind"], in_place["code"], in_place["action"]), ("backup", "expired-backup", "remove"))
        self.assertEqual(in_place["reason"], "legacy lliki backup (name pattern + base file present)")
        upper = items[f"wiki/notes/notes-index.md.BAK.{stamp_at(NOW - 30 * DAY, '430309')}"]
        self.assertEqual(upper["reason"], "legacy lliki backup (name pattern + base file present)")
        folder = items[f"wiki/tasks/.backup/dashboard.md.bak.{stamp_at(NOW - 30 * DAY, '663798')}"]
        self.assertEqual(folder["reason"], "legacy lliki backup (name pattern + lliki backup folder)")
        young = items[f"CLAUDE.md.bak.{stamp_at(NOW - 2 * DAY, '111111')}"]
        self.assertEqual((young["status"], young["reason"]), ("skipped", "within retention period"))
        sidecar_removed = items[f".git/lliki/backups/AGENTS.md.bak.{stamp_at(NOW - 10 * DAY, '1a2b3c')}"]
        self.assertEqual(sidecar_removed["code"], "expired-backup")  # existing owned-backup path, unchanged
        ghost = items[f"wiki/docs/ghost.md.bak.{stamp_at(NOW - 30 * DAY, '123456')}"]
        self.assertEqual((ghost["code"], ghost["status"]), ("legacy-backup", "manual-review"))
        self.assertIn("ownership cannot be proven", ghost["reason"])
        self.assertIn("ghost.md", ghost["reason"])
        for name in ("x.BAK", "x.bak.1", "x.bak.old"):
            item = items[f"wiki/docs/{name}"]
            self.assertEqual((item["code"], item["status"]), ("legacy-backup", "manual-review"))
            self.assertIn("ownership cannot be proven", item["reason"])
        for path in self.fixture.untouched:
            self.assertNotIn(path.relative_to(self.root).as_posix(), items)

    def test_retention_override_applies_to_legacy_backups(self):
        young = self.root / f"CLAUDE.md.bak.{stamp_at(NOW - 2 * DAY, '111111')}"
        shorter = run_cleanup(self.root, dry_run=True, retention_days=1, now=NOW)
        self.assertIn(young.name, " ".join(by_status(shorter, "would-remove")))
        longer = run_cleanup(self.root, dry_run=True, retention_days=60, now=NOW)
        self.assertEqual(longer["summary"]["would-remove"], 0)  # 30-day-old legacy backups are younger than 60 days
        self.assertTrue(young.exists())

    def test_backups_and_temporary_selectors(self):
        only_temporary = run_cleanup(self.root, backups=False, temporary=True, now=NOW)
        self.assertEqual(only_temporary["items"], [])
        self.assertTrue(all(path.exists() for path in self.fixture.removed))

    def test_name_timestamp_unusable_falls_back_to_mtime(self):
        target = self.fixture.removed[0]
        self.assertTrue(target.name.startswith("CLAUDE.md.bak."))
        with mock.patch.object(cleanup_mod, "_name_timestamp", return_value=None):
            os.utime(target, (NOW - 2 * DAY, NOW - 2 * DAY))
            young = {i["path"]: i for i in run_cleanup(self.root, dry_run=True, now=NOW)["items"]}
            self.assertEqual(young[target.name]["status"], "skipped")
            os.utime(target, (NOW - 30 * DAY, NOW - 30 * DAY))
            old = {i["path"]: i for i in run_cleanup(self.root, dry_run=True, now=NOW)["items"]}
            self.assertEqual(old[target.name]["status"], "would-remove")

    def test_unlink_failure_is_reported_not_raised(self):
        real_unlink = os.unlink
        target = self.fixture.removed[0]

        def flaky(path, *args, **kwargs):
            if Path(path) == target:
                raise PermissionError("denied by test")
            return real_unlink(path, *args, **kwargs)

        with mock.patch.object(cleanup_mod.os, "unlink", side_effect=flaky):
            report = run_cleanup(self.root, now=NOW)
        self.assertFalse(report["ok"])
        self.assertEqual(report["summary"]["failed"], 1)
        self.assertEqual(report["summary"]["removed"], len(self.fixture.removed) - 1)
        failed = [i for i in report["items"] if i["status"] == "failed"][0]
        self.assertIn("denied by test", failed["reason"])
        self.assertTrue(target.exists())

    def test_file_swapped_for_directory_before_removal_is_refused(self):
        items = [i for i in scan_artifacts(self.root, now=NOW) if i["action"] == "remove"]
        item = [i for i in items if i["_paths"][0] == self.fixture.removed[0]][0]
        target = self.fixture.removed[0]
        target.unlink()
        target.mkdir()
        write(target / "keep.txt", b"keep")
        error = cleanup_mod._remove(self.root, item)
        self.assertIn("non-regular", error)
        self.assertEqual((target / "keep.txt").read_bytes(), b"keep")

    def test_file_already_gone_before_removal_is_not_an_error(self):
        items = [i for i in scan_artifacts(self.root, now=NOW) if i["action"] == "remove"]
        item = [i for i in items if i["_paths"][0] == self.fixture.removed[0]][0]
        self.fixture.removed[0].unlink()
        self.assertIsNone(cleanup_mod._remove(self.root, item))


class LegacyBackupCliTests(unittest.TestCase):
    """The CLI uses the real clock, so build the fixture relative to it."""

    def test_cli_lines_exit_code_json_and_counts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            fixture = Fixture(root, time.time())
            before = tree_digest(root)
            code, out, err = run_cli("cleanup", "--root", str(root), "--dry-run")
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(tree_digest(root), before)
            self.assertIn("Cleanup plan (dry run; nothing removed)", out)
            self.assertIn("would-remove  backup    CLAUDE.md.bak.", out)
            self.assertIn("(legacy lliki backup (name pattern + base file present))", out)
            self.assertIn("(within retention period)", out)
            self.assertIn("manual-review backup    wiki/docs/x.BAK", out)
            expected = (
                f"Removed: 0  Would remove: {len(fixture.removed)}  Skipped: {len(fixture.skipped)}  "
                f"Manual review: {len(fixture.manual)}  Failed: 0"
            )
            self.assertIn(expected, out)
            code, out, _ = run_cli("cleanup", "--root", str(root), "--json")
            data = json.loads(out)
            self.assertEqual((code, data["ok"], set(data)), (0, True, REPORT_KEYS))
            self.assertEqual(data["summary"]["removed"], len(fixture.removed))
            self.assertTrue(all(not path.exists() for path in fixture.removed))
            code, out, _ = run_cli("cleanup", "--root", str(root))
            self.assertEqual(code, 0)
            self.assertIn(f"Removed: 0  Would remove: 0  Skipped: {len(fixture.skipped)}  "
                          f"Manual review: {len(fixture.manual)}  Failed: 0", out)

    def test_cli_failed_removal_exits_one(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            Fixture(root, time.time())
            with mock.patch.object(cleanup_mod.os, "unlink", side_effect=PermissionError("denied")):
                code, out, _ = run_cli("cleanup", "--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("failed", out)


class LegacyBackupSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self._outside = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.addCleanup(self._outside.cleanup)
        self.root = Path(self._temp.name).resolve()
        self.outside = Path(self._outside.name).resolve()
        (self.root / ".git").mkdir()
        self.old = NOW - 30 * DAY

    def _symlink(self, link: Path, target: Path, directory: bool = False) -> None:
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.symlink(target, link, target_is_directory=directory)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available in this environment")

    def test_symlinked_directory_and_symlinked_backup_folder_are_not_followed(self):
        victim = write(self.outside / f"victim.md.bak.{stamp_at(self.old, '123456')}", b"precious")
        write(self.outside / "victim.md", b"base")
        self._symlink(self.root / "wiki" / "linked", self.outside, directory=True)
        (self.root / "wiki" / "tasks").mkdir(parents=True)
        self._symlink(self.root / "wiki" / "tasks" / ".backup", self.outside, directory=True)
        before = tree_digest(self.outside)
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["items"], [])
        self.assertTrue(victim.exists())
        self.assertEqual(tree_digest(self.outside), before)

    def test_symlinked_file_with_strict_name_is_manual_review_and_target_survives(self):
        victim = write(self.outside / "victim.txt", b"precious")
        write(self.root / "wiki/docs/lnk.md", b"base")
        link = self.root / "wiki/docs" / f"lnk.md.bak.{stamp_at(self.old, '123456')}"
        self._symlink(link, victim)
        backup_dir_link = self.root / "wiki/tasks/.backup" / f"lnk2.md.bak.{stamp_at(self.old, 'abcdef')}"
        self._symlink(backup_dir_link, victim)
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["summary"]["removed"], 0)
        self.assertEqual(report["summary"]["manual-review"], 2)
        self.assertTrue(victim.exists() and link.is_symlink() and backup_dir_link.is_symlink())
        self.assertEqual(victim.read_bytes(), b"precious")

    def test_windows_junction_is_not_entered(self):
        if os.name != "nt" or not hasattr(os.path, "isjunction"):
            self.skipTest("junction detection needs Windows and Python 3.12+")
        victim = write(self.outside / f"victim.md.bak.{stamp_at(self.old, '123456')}", b"precious")
        write(self.outside / "victim.md", b"base")
        (self.root / "wiki").mkdir()
        junction = self.root / "wiki" / "junc"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(self.outside)],
                              capture_output=True, text=True, check=False)
        if made.returncode != 0:
            self.skipTest("could not create a junction here")
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["items"], [])
        self.assertEqual(victim.read_bytes(), b"precious")

    def test_strict_name_on_a_directory_is_never_removed(self):
        write(self.root / "wiki/docs/d.md", b"base")
        folder = self.root / "wiki/docs" / f"d.md.bak.{stamp_at(self.old, '123456')}"
        write(folder / "inner.txt", b"keep")
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["summary"]["removed"], 0)
        self.assertEqual(report["summary"]["manual-review"], 1)
        self.assertEqual((folder / "inner.txt").read_bytes(), b"keep")

    def test_base_that_is_a_symlink_or_directory_does_not_prove_ownership(self):
        target = write(self.outside / "real.md", b"x")
        self._symlink(self.root / "wiki/docs/linkbase.md", target)
        (self.root / "wiki/docs/dirbase.md").mkdir(parents=True, exist_ok=True)
        for name in ("linkbase.md", "dirbase.md"):
            write(self.root / "wiki/docs" / f"{name}.bak.{stamp_at(self.old, '123456')}")
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["summary"]["removed"], 0)
        self.assertEqual(report["summary"]["manual-review"], 2)

    def test_strict_backup_outside_scanned_trees_is_never_touched(self):
        write(self.root / "src" / "m.py", b"base")
        stray = write(self.root / "src" / f"m.py.bak.{stamp_at(self.old, '123456')}")
        write(self.root / "sub" / "CLAUDE.md", b"base")
        nested = write(self.root / "sub" / f"CLAUDE.md.bak.{stamp_at(self.old, '123456')}")
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["items"], [])
        self.assertTrue(stray.exists() and nested.exists())

    def test_sidecar_without_matching_backup_logic_is_unchanged(self):
        """A backup with an invalid sidecar stays manual review even with a strict name."""
        write(self.root / "CLAUDE.md", b"base")
        backup = write(self.root / f"CLAUDE.md.bak.{stamp_at(self.old, '123456')}")
        sidecar_for(backup).write_text('{"owner": "someone-else"}', encoding="utf-8")
        report = run_cleanup(self.root, now=NOW)
        self.assertEqual(report["summary"]["removed"], 0)
        self.assertTrue(backup.exists())
        self.assertIn("invalid-backup-metadata", {i["code"] for i in report["items"]})


class LegacyBackupDoctorTests(unittest.TestCase):
    def test_doctor_reports_only_unproven_legacy_backups_and_stays_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            initialize_repository(root, SetupConfig(agents=("claude",)), interactive=False, yes=True)
            old = time.time() - 30 * DAY
            owned = write(root / f"CLAUDE.md.bak.{stamp_at(old, '512024')}")
            unproven = write(root / "CLAUDE.md.bak.old")
            before = tree_digest(root)
            report = run_doctor(root)
            self.assertEqual(tree_digest(root), before)
            flagged = {i["path"] for i in report["issues"] if i["code"] == "legacy-backup"}
            self.assertEqual(flagged, {"CLAUDE.md.bak.old"})
            self.assertTrue(owned.exists() and unproven.exists())


if __name__ == "__main__":
    unittest.main()
