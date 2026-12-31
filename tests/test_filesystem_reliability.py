"""WP01 regression tests: atomic writes, path safety, locking, backups, cleanup,
dry-run purity and doctor diagnostics. Temp repositories only."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core import backups as backups_mod
from lliki.core import fsutil
from lliki.core.append import append_entry
from lliki.core.backups import backup_file, find_git_dir, safe_update, sidecar_for, state_dir
from lliki.core.bootstrap import apply_template_pack, initialize_repository
from lliki.core.cleanup import run_cleanup
from lliki.core.creation import CreateOptions, create
from lliki.core.doctor import run_doctor
from lliki.core.fsutil import (
    display_path,
    LockTimeout,
    PathSafetyError,
    atomic_write,
    file_lock,
    lock_path_for,
    read_text_exact,
    safe_join,
)
from lliki.core.models import SetupConfig
from lliki.core.notes import append_to_note, new_note
from lliki.core.resources import export_built_in_templates, validate_template_pack
from lliki.core.update import run_update


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def dead_pid(test: unittest.TestCase) -> int:
    """PID of a process that has demonstrably exited."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    if fsutil.pid_state(proc.pid) != "dead":
        test.skipTest("exited PID could not be proven dead (reused or unverifiable)")
    return proc.pid


def write_lock(target: Path, age: float = 7200, **fields) -> Path:
    lock = lock_path_for(target)
    data = {"owner": "lliki", "created": time.time() - age}
    data.update(fields)
    lock.write_text(json.dumps(data), encoding="utf-8")
    old = time.time() - age
    os.utime(lock, (old, old))
    return lock


def snapshot(root: Path) -> dict:
    state = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        state[rel] = path.read_bytes() if path.is_file() else None
    return state


def make_repo(root: Path) -> Path:
    # Claude is selected explicitly: these WP01 tests exercise CLAUDE.md safety paths.
    initialize_repository(root, SetupConfig(agents=("claude",)), interactive=False, yes=True)
    return root


def try_symlink(link: Path, target: Path, test: unittest.TestCase, directory: bool = False) -> None:
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError):
        test.skipTest("symlinks not available in this environment")


class AtomicWriteTests(unittest.TestCase):
    def test_success_leaves_no_temp_and_writes_utf8_unchanged_newlines(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "caf\u00e9 notes" / "a b.md"
            atomic_write(target, "h\u00e9llo\r\nworld\n")
            self.assertEqual(target.read_bytes(), "h\u00e9llo\r\nworld\n".encode("utf-8"))
            self.assertEqual(read_text_exact(target), "h\u00e9llo\r\nworld\n")
            self.assertEqual([p.name for p in target.parent.iterdir()], ["a b.md"])

    def test_failure_before_replace_preserves_original_and_removes_temp(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            target.write_text("original", encoding="utf-8")
            with mock.patch.object(fsutil.os, "replace", side_effect=OSError("boom")):
                with self.assertRaises(OSError):
                    atomic_write(target, "new")
            self.assertEqual(target.read_text(encoding="utf-8"), "original")
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["doc.md"])

    def test_unencodable_content_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            target.write_text("original", encoding="utf-8")
            with self.assertRaises(ValueError):
                atomic_write(target, "bad \ud800 surrogate")
            self.assertEqual(target.read_text(encoding="utf-8"), "original")
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["doc.md"])

    def test_temp_names_are_unique_and_strictly_formatted(self):
        path = Path("x") / "doc.md"
        names = {fsutil._temp_path(path).name for _ in range(50)}
        self.assertEqual(len(names), 50)
        self.assertTrue(all(fsutil.TEMP_NAME.match(name) for name in names))

    def test_exclusive_create_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            atomic_write(target, "first", exclusive=True)
            with self.assertRaises(FileExistsError):
                atomic_write(target, "second", exclusive=True)
            self.assertEqual(target.read_text(encoding="utf-8"), "first")
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["doc.md"])

    def test_writing_through_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            real = Path(temp) / "real.md"
            real.write_text("real", encoding="utf-8")
            link = Path(temp) / "link.md"
            try_symlink(link, real, self)
            with self.assertRaises(PathSafetyError):
                atomic_write(link, "evil")
            self.assertEqual(real.read_text(encoding="utf-8"), "real")

    def test_directory_destination_gives_actionable_error(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(IsADirectoryError):
                atomic_write(Path(temp), "x")

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_replace_preserves_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "run.sh"
            target.write_text("a", encoding="utf-8")
            os.chmod(target, 0o751)
            atomic_write(target, "b")
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o751)

    def test_non_utf8_input_is_reported_actionably(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "bin.md"
            target.write_bytes(b"\xff\xfe\x00bad")
            with self.assertRaises(ValueError) as ctx:
                read_text_exact(target)
            self.assertIn("not valid UTF-8", str(ctx.exception))


class PathSafetyTests(unittest.TestCase):
    def test_rejects_traversal_and_absolute_paths_on_every_platform(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for bad in ("../x.md", "a/../../x.md", "/etc/passwd", "C:\\Windows\\x", "\\\\server\\share\\x", "a\\..\\..\\x", "", "\x00"):
                with self.assertRaises(PathSafetyError, msg=repr(bad)):
                    safe_join(root, bad)

    def test_accepts_unicode_and_spaces(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(safe_join(root, "wiki/caf\u00e9 notes/\u65e5\u672c.md"), root / "wiki" / "caf\u00e9 notes" / "\u65e5\u672c.md")

    def test_symlinked_component_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            try_symlink(root / "wiki", Path(outside), self, directory=True)
            with self.assertRaises(PathSafetyError):
                safe_join(root, "wiki/tasks/x.md")

    def test_note_lookup_rejects_paths_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            secret = root / "secret.md"
            secret.write_text("secret", encoding="utf-8")
            for query in ("../../secret", "..", "a/b", "..\\x"):
                with self.assertRaises(ValueError):
                    append_to_note(root, query, "pwn")
            self.assertEqual(secret.read_text(encoding="utf-8"), "secret")
            link = root / "wiki/notes/linked.md"
            try_symlink(link, secret, self)
            with self.assertRaises((ValueError, FileNotFoundError)):
                append_to_note(root, "linked", "pwn")
            self.assertEqual(secret.read_text(encoding="utf-8"), "secret")

    def test_note_glob_metacharacters_are_literal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            new_note(root, "alpha beta")
            with self.assertRaises(FileNotFoundError):
                append_to_note(root, "[a-z]*", "x")

    def test_unsafe_template_pack_target_is_rejected_and_nothing_escapes(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as dest:
            templates = Path(temp) / "tpl"
            export_built_in_templates(templates)
            pack_path = templates / "template-pack.json"
            pack = json.loads(pack_path.read_text(encoding="utf-8"))
            pack["files"][0]["target"] = "../escaped.md"
            pack_path.write_text(json.dumps(pack), encoding="utf-8")
            self.assertTrue(any("Unsafe template target" in e for e in validate_template_pack(templates)))
            repo = Path(dest) / "repo"
            repo.mkdir()
            old = os.environ.get("LLIKI_TEMPLATE_DIR")
            os.environ["LLIKI_TEMPLATE_DIR"] = str(templates)
            try:
                with self.assertRaises(PathSafetyError):
                    apply_template_pack(repo, interactive=False, yes=True)
            finally:
                if old is None:
                    os.environ.pop("LLIKI_TEMPLATE_DIR", None)
                else:
                    os.environ["LLIKI_TEMPLATE_DIR"] = old
            self.assertFalse((Path(dest) / "escaped.md").exists())

    def test_explicit_external_notes_append_source_is_allowed(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as ext:
            root = make_repo(Path(temp))
            new_note(root, "Source Note")
            source = Path(ext) / "outside source.txt"
            source.write_text("external content", encoding="utf-8")
            code, _, _ = run_cli("notes", "append", "source-note", "--file", str(source), "--root", str(root))
            self.assertEqual(code, 0)
            self.assertIn("external content", next((root / "wiki/notes").glob("*source-note.md")).read_text(encoding="utf-8"))


class ConcurrencyTests(unittest.TestCase):
    def test_concurrent_task_creation_yields_unique_ids_and_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            results, errors = [], []

            def worker(i: int) -> None:
                try:
                    results.append(create(root, CreateOptions(kind="task", text=f"Parallel task {i}")))
                except Exception as exc:  # pragma: no cover - failure path
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            ids = [r["id"] for r in results]
            self.assertEqual(len(set(ids)), 8, ids)
            self.assertEqual(len({r["path"] for r in results}), 8)
            report = run_doctor(root)
            self.assertFalse([i for i in report["issues"] if i["code"] == "duplicate-task-id"])
            self.assertEqual([p for p in (root / "wiki/tasks").iterdir() if p.name.endswith(".lock")], [])

    def test_next_task_id_accounts_for_filename_prefix_and_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            (root / "wiki/tasks/LLIKI-010-manual.md").write_text("---\nid: LLIKI-003\ntitle: M\nstatus: planned\n---\n", encoding="utf-8")
            self.assertEqual(create(root, CreateOptions(kind="task", text="Next"))["id"], "TASK-011")

    def test_concurrent_appends_are_not_lost(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            errors = []

            def append(i: int) -> None:
                try:
                    append_entry(root, "lesson", f"## Entry {i}\n\nbody {i}")
                except BaseException as exc:  # surfaced below; threads would swallow it
                    errors.append(exc)

            threads = [threading.Thread(target=append, args=(i,)) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            text = (root / "wiki/lessons_learned.md").read_text(encoding="utf-8")
            for i in range(8):  # a heading without an id receives the next one (LLIKI-095); none is lost
                self.assertEqual(text.count(f": Entry {i}\n\nbody {i}\n"), 1)
            ids = sorted(int(n) for n in re.findall(r"(?m)^## LL-(\d+): Entry", text))
            self.assertEqual(ids, list(range(1, 9)))

    def test_concurrent_note_appends_are_not_lost(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            new_note(root, "Shared")
            errors = []

            def append(i: int) -> None:
                try:
                    append_to_note(root, "shared", f"line {i}")
                except BaseException as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=append, args=(i,)) for i in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            text = next((root / "wiki/notes").glob("*shared.md")).read_text(encoding="utf-8")
            for i in range(6):
                self.assertIn(f"line {i}", text)

    def test_lock_times_out_and_is_released_after_exceptions(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            with file_lock(target):
                started = time.monotonic()
                with self.assertRaises(LockTimeout):
                    with file_lock(target, timeout=0.2):
                        pass  # pragma: no cover
                self.assertLess(time.monotonic() - started, 3)
            self.assertFalse(lock_path_for(target).exists())
            with self.assertRaises(RuntimeError):
                with file_lock(target):
                    raise RuntimeError("fail inside")
            self.assertFalse(lock_path_for(target).exists())
            with file_lock(target, timeout=0.2):  # reusable afterwards
                pass

    def _deny_open(self, times=None):
        """os.open that raises PermissionError (Windows contention symptom)
        ``times`` times (forever if None) for lock files, then behaves normally."""
        real_open = os.open
        state = {"left": times}

        def fake(path, *args, **kwargs):
            if str(path).endswith(fsutil.LOCK_SUFFIX):
                if state["left"] is None or state["left"] > 0:
                    if state["left"] is not None:
                        state["left"] -= 1
                    raise PermissionError(13, "Access is denied")
            return real_open(path, *args, **kwargs)

        return mock.patch.object(fsutil.os, "open", side_effect=fake)

    def test_transient_permission_error_without_lock_is_retried(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            with self._deny_open(times=3):
                with file_lock(target, timeout=5, poll=0.01):
                    self.assertTrue(lock_path_for(target).exists())
            self.assertFalse(lock_path_for(target).exists())

    def test_permission_error_while_lock_is_held_times_out_without_acquiring(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            with file_lock(target):
                before = lock_path_for(target).read_text(encoding="utf-8")
                with self._deny_open():
                    with self.assertRaises(LockTimeout):
                        with file_lock(target, timeout=0.3, poll=0.01):
                            pass  # pragma: no cover
                self.assertEqual(lock_path_for(target).read_text(encoding="utf-8"), before)
            self.assertFalse(lock_path_for(target).exists())

    def test_permission_error_clears_once_holder_releases(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            release = threading.Event()
            held = threading.Event()

            def holder():
                with file_lock(target):
                    held.set()
                    release.wait(5)

            thread = threading.Thread(target=holder)
            thread.start()
            held.wait(5)
            threading.Timer(0.2, release.set).start()
            try:
                with self._deny_open(times=5):
                    with file_lock(target, timeout=5, poll=0.01):
                        pass
            finally:
                release.set()
                thread.join()
            self.assertFalse(lock_path_for(target).exists())

    def test_persistent_permission_error_without_lock_is_reported_as_such(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            with mock.patch.object(fsutil, "LOCK_DENIED_GRACE_SECONDS", 0.2), self._deny_open():
                with self.assertRaises(PermissionError):
                    with file_lock(target, timeout=5, poll=0.01):
                        pass  # pragma: no cover

    def test_stale_lock_is_recovered(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            lock = write_lock(target, pid=dead_pid(self), host=fsutil._hostname())
            with file_lock(target, timeout=1):
                pass
            self.assertFalse(lock.exists())

    def test_metadata_write_failure_removes_only_own_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            lock = lock_path_for(target)
            with mock.patch.object(fsutil.os, "fdopen", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    with file_lock(target, timeout=0.2):
                        pass  # pragma: no cover
            self.assertFalse(lock.exists())
            with file_lock(target, timeout=0.2):  # next acquisition succeeds
                self.assertTrue(lock.exists())
            self.assertFalse(lock.exists())

    def test_write_failure_after_open_removes_partial_lock_and_closes_handle(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            real_fdopen = os.fdopen

            def failing_fdopen(fd, *args, **kwargs):
                handle = real_fdopen(fd, *args, **kwargs)
                handle.write = mock.Mock(side_effect=OSError("write failed"))
                return handle

            with mock.patch.object(fsutil.os, "fdopen", side_effect=failing_fdopen):
                with self.assertRaises(OSError):
                    with file_lock(target, timeout=0.2):
                        pass  # pragma: no cover
            self.assertFalse(lock_path_for(target).exists())
            with file_lock(target, timeout=0.2):
                pass

    def test_failed_owner_write_never_removes_another_processs_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "doc.md"
            lock = lock_path_for(target)
            other = json.dumps({"owner": "lliki", "pid": os.getpid(), "token": "someone-else"})
            fsutil._remove_own_lock(lock, None, "mine")  # absent lock: no error
            lock.write_text(other, encoding="utf-8")
            fsutil._remove_own_lock(lock, (0, 0), "mine")
            self.assertEqual(lock.read_text(encoding="utf-8"), other)

    def test_old_lock_with_live_owner_is_neither_broken_nor_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            target = root / "wiki/docs/doc.md"
            sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            try:
                for pid in (os.getpid(), sleeper.pid):
                    lock = write_lock(target, pid=pid, host=fsutil._hostname())
                    started = time.monotonic()
                    with self.assertRaises(LockTimeout):
                        with file_lock(target, timeout=0.3, stale_after=1):
                            pass  # pragma: no cover
                    self.assertLess(time.monotonic() - started, 5)
                    self.assertTrue(lock.exists())
                    report = run_cleanup(root, backups=False, temporary=True)
                    self.assertTrue(lock.exists())
                    entry = next(i for i in report["items"] if i["path"].endswith(lock.name))
                    self.assertEqual(entry["status"], "skipped")
                    self.assertIn("still running", entry["reason"])
                    lock.unlink()
            finally:
                sleeper.kill()
                sleeper.wait()

    def test_unverifiable_owner_state_is_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            target = root / "wiki/docs/doc.md"
            cases = [
                {"pid": "abc"}, {"pid": -5}, {"pid": 0}, {"pid": True}, {},
                {"pid": os.getpid(), "host": "some-other-host.invalid"},
            ]
            for fields in cases:
                lock = write_lock(target, **fields)
                with self.assertRaises(LockTimeout, msg=str(fields)):
                    with file_lock(target, timeout=0.2, stale_after=1):
                        pass  # pragma: no cover
                report = run_cleanup(root, backups=False, temporary=True)
                self.assertTrue(lock.exists(), fields)
                entry = next(i for i in report["items"] if i["path"].endswith(lock.name))
                self.assertEqual(entry["status"], "manual-review", fields)
                lock.unlink()
            lock = lock_path_for(target)
            for garbage in ("not json", "", "[1, 2]", json.dumps({"owner": "other", "pid": dead_pid(self)})):
                lock.write_text(garbage, encoding="utf-8")
                old = time.time() - 7200
                os.utime(lock, (old, old))
                with self.assertRaises(LockTimeout):
                    with file_lock(target, timeout=0.2, stale_after=1):
                        pass  # pragma: no cover
                self.assertTrue(lock.exists())
                lock.unlink()

    def test_permission_denied_or_unknown_pid_check_is_not_dead(self):
        with mock.patch.object(fsutil.os, "kill", side_effect=PermissionError("denied")):
            self.assertEqual(fsutil._pid_state_posix(4242), "alive")
        with mock.patch.object(fsutil.os, "kill", side_effect=OSError("weird")):
            self.assertEqual(fsutil._pid_state_posix(4242), "unknown")
        with mock.patch.object(fsutil.os, "kill", side_effect=ProcessLookupError()):
            self.assertEqual(fsutil._pid_state_posix(4242), "dead")
        self.assertEqual(fsutil.pid_state(0), "unknown")
        self.assertEqual(fsutil.pid_state(os.getpid()), "alive")

    def test_cleanup_removes_old_lock_of_dead_owner_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            target = root / "wiki/docs/doc.md"
            lock = write_lock(target, pid=dead_pid(self), host=fsutil._hostname())
            dry = run_cleanup(root, backups=False, dry_run=True)
            self.assertTrue(lock.exists())
            self.assertEqual(dry["summary"]["would-remove"], 1)
            self.assertEqual(run_cleanup(root, backups=False)["summary"]["removed"], 1)
            self.assertFalse(lock.exists())


class BackupTests(unittest.TestCase):
    def test_unchanged_content_creates_no_backup_and_no_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "CLAUDE.md"
            target.write_bytes(b"same\n")
            self.assertIsNone(safe_update(root, target, "same\n"))
            self.assertFalse((root / ".lliki-state").exists())

    def test_changed_content_backs_up_once_with_metadata_and_unique_names(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "CLAUDE.md"
            target.write_text("v1\n", encoding="utf-8")
            first = safe_update(root, target, "v2\n")
            second = safe_update(root, target, "v3\n")
            self.assertNotEqual(first, second)
            self.assertEqual(first.read_text(encoding="utf-8"), "v1\n")
            self.assertEqual(second.read_text(encoding="utf-8"), "v2\n")
            meta = json.loads(sidecar_for(first).read_text(encoding="utf-8"))
            self.assertEqual(meta["owner"], "lliki")
            self.assertEqual(meta["original"], "CLAUDE.md")
            self.assertEqual(meta["status"], "complete")
            self.assertEqual(first.parent, state_dir(root) / "backups")
            self.assertEqual((root / ".lliki-state/.gitignore").read_text(encoding="utf-8"), "*\n")

    def test_failed_write_before_replace_discards_unneeded_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "CLAUDE.md"
            target.write_text("v1\n", encoding="utf-8")
            with mock.patch.object(backups_mod, "atomic_write", side_effect=[None, OSError("disk")]):
                # first call is the sidecar write (ok), second the real write (fails)
                with self.assertRaises(OSError):
                    safe_update(root, target, "v2\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "v1\n")
            self.assertEqual(list((state_dir(root) / "backups").iterdir()), [])

    def test_git_worktree_layout_uses_real_git_dir(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            real = base / "main" / ".git" / "worktrees" / "wt"
            real.mkdir(parents=True)
            work = base / "wt"
            work.mkdir()
            (work / ".git").write_text(f"gitdir: {real}\n", encoding="utf-8")
            self.assertEqual(find_git_dir(work), real.resolve())
            self.assertEqual(state_dir(work), real.resolve() / "lliki")

    def test_task_backup_dir_compat_and_template_sync_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            claude = root / "CLAUDE.md"
            claude.write_text(claude.read_text(encoding="utf-8").replace("Repository Agent Contract", "Edited Contract"), encoding="utf-8")
            data = run_update(root)
            self.assertTrue(data["actions"]["backups"])
            backup = root / data["actions"]["backups"][0]
            self.assertTrue(backup.exists())
            self.assertTrue(sidecar_for(backup).exists())
            self.assertEqual(list(root.glob("CLAUDE.md.bak.*")), [])


class CleanupTests(unittest.TestCase):
    def _old_backup(self, root: Path, original_exists: bool = True):
        target = root / "CLAUDE.md"
        target.write_text("v1\n", encoding="utf-8")
        backup = safe_update(root, target, "v2\n")
        if not original_exists:
            target.unlink()
        return backup

    def test_retention_dry_run_remove_and_idempotence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backup = self._old_backup(root)
            future = time.time() + 8 * 86400
            self.assertEqual(run_cleanup(root, now=time.time())["summary"]["removed"], 0)  # within retention
            before = snapshot(root)
            plan = run_cleanup(root, dry_run=True, now=future)
            self.assertEqual(plan["summary"]["would-remove"], 1)
            self.assertEqual(snapshot(root), before)
            done = run_cleanup(root, now=future)
            self.assertEqual(done["summary"]["removed"], 1)
            self.assertFalse(backup.exists())
            self.assertFalse(sidecar_for(backup).exists())
            again = run_cleanup(root, now=future)
            self.assertEqual(again["summary"]["removed"], 0)
            self.assertTrue(again["ok"])

    def test_needed_recovery_is_never_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backup = self._old_backup(root, original_exists=False)
            report = run_cleanup(root, now=time.time() + 30 * 86400)
            self.assertEqual(report["summary"]["removed"], 0)
            self.assertTrue(backup.exists())
            self.assertTrue(any(i["code"] == "recoverable-operation" for i in report["items"]))

    def test_pending_operation_with_modified_original_is_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "CLAUDE.md"
            target.write_text("v1\n", encoding="utf-8")
            backup = backups_mod.create_backup(root, target)  # never finished
            target.write_text("half written\n", encoding="utf-8")
            report = run_cleanup(root, now=time.time() + 30 * 86400)
            self.assertEqual(report["summary"]["removed"], 0)
            self.assertTrue(backup.exists())

    def test_legacy_unrelated_and_invalid_files_are_never_deleted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            legacy = root / "CLAUDE.md.bak.old"  # not lliki's strict name (DEC-043): never removed
            legacy.write_text("legacy", encoding="utf-8")
            unrelated = [root / "wiki/docs/readme.md.orig", root / "wiki/docs/fake.tmp", root / "wiki/docs/bakery.md"]
            for path in unrelated:
                path.write_text("keep", encoding="utf-8")
            fake_sidecar_backup = root / "wiki/docs/a.md.bak.1-2-3"
            fake_sidecar_backup.write_text("x", encoding="utf-8")
            sidecar_for(fake_sidecar_backup).write_text('{"owner": "someone-else"}', encoding="utf-8")
            report = run_cleanup(root, now=time.time() + 365 * 86400)
            self.assertEqual(report["summary"]["removed"], 0)
            self.assertEqual(report["summary"]["failed"], 0)
            self.assertTrue(legacy.exists() and fake_sidecar_backup.exists())
            self.assertTrue(all(p.exists() for p in unrelated))
            codes = {i["code"] for i in report["items"] if i["status"] == "manual-review"}
            self.assertIn("legacy-backup", codes)
            self.assertIn("invalid-backup-metadata", codes)

    def test_uppercase_bak_candidates_are_reported_and_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            candidates = {
                root / "notes.BAK": b"upper\r\n\x00bytes",
                root / "wiki/docs/a.md.BAK.1": b"upper with suffix",
                root / "wiki/docs/b.Bak": b"mixed case",
            }
            unrelated = {
                root / "wiki/docs/bakery.md": b"not a backup",
                root / "wiki/docs/fake.tmp": b"tmp",
                root / "wiki/docs/readme.md.orig": b"orig",
            }
            for path, data in {**candidates, **unrelated}.items():
                path.write_bytes(data)
            far_future = time.time() + 365 * 86400
            first = run_cleanup(root, dry_run=True, now=far_future)
            second = run_cleanup(root, dry_run=True, now=far_future)
            self.assertEqual(first["items"], second["items"])
            reported = {i["path"]: i for i in first["items"]}
            for path in candidates:
                item = reported[display_path(root, path)]
                self.assertEqual(item["code"], "legacy-backup")
                self.assertEqual(item["status"], "manual-review")
                self.assertIn("ownership cannot be proven", item["reason"])
            for path in unrelated:
                self.assertNotIn(display_path(root, path), reported)
            # a real (non-dry) run past retention still never deletes them
            real = run_cleanup(root, now=far_future)
            self.assertEqual(real["summary"]["removed"], 0)
            for path, data in {**candidates, **unrelated}.items():
                self.assertEqual(path.read_bytes(), data, path.name)
            code, out, _ = run_cli("cleanup", "--root", str(root), "--dry-run", "--json")
            self.assertEqual(code, 0)
            self.assertTrue(any(i["path"].endswith("notes.BAK") for i in json.loads(out)["items"]))

    def test_temporary_files_only_strict_owned_old_ones_are_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            docs = root / "wiki/docs"
            old_ts = int(time.time()) - 86400
            owned_old = docs / f".a.md.lliki-123-{old_ts}-{'a' * 16}.tmp"
            owned_new = docs / f".b.md.lliki-123-{int(time.time())}-{'b' * 16}.tmp"
            legacy = docs / ".c.md.lliki.tmp"
            foreign = docs / "something.lliki.tmp"
            for path in (owned_old, owned_new, legacy, foreign):
                path.write_text("t", encoding="utf-8")
            os.utime(owned_old, (old_ts, old_ts))
            stale_lock = write_lock(docs / "z.md", pid=dead_pid(self), host=fsutil._hostname())
            foreign_lock = docs / ".y.md.lliki.lock"
            foreign_lock.write_text("not json", encoding="utf-8")
            os.utime(foreign_lock, (old_ts, old_ts))
            report = run_cleanup(root, backups=False, temporary=True)
            self.assertFalse(owned_old.exists())
            self.assertFalse(stale_lock.exists())
            for survivor in (owned_new, legacy, foreign, foreign_lock):
                self.assertTrue(survivor.exists(), survivor.name)
            self.assertEqual(report["summary"]["removed"], 2)
            self.assertTrue(run_cleanup(root, backups=False, temporary=True)["ok"])

    def test_symlinks_are_not_followed(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = make_repo(Path(temp))
            victim = Path(outside) / "victim.txt"
            victim.write_text("precious", encoding="utf-8")
            old_ts = int(time.time()) - 86400
            link = root / "wiki/docs" / f".a.md.lliki-1-{old_ts}-{'c' * 16}.tmp"
            try_symlink(link, victim, self)
            outside_dir = Path(outside) / "dir"
            outside_dir.mkdir()
            (outside_dir / f".d.md.lliki-1-{old_ts}-{'d' * 16}.tmp").write_text("x", encoding="utf-8")
            try_symlink(root / "wiki/linked", outside_dir, self, directory=True)
            report = run_cleanup(root)
            self.assertTrue(victim.exists())
            self.assertEqual(len(list(outside_dir.iterdir())), 1)
            self.assertEqual(report["summary"]["removed"], 0)

    def test_cli_exit_codes_selectors_and_dry_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            old_ts = int(time.time()) - 86400
            temp_file = root / "wiki/docs" / f".a.md.lliki-1-{old_ts}-{'e' * 16}.tmp"
            temp_file.write_text("t", encoding="utf-8")
            os.utime(temp_file, (old_ts, old_ts))
            code, out, _ = run_cli("cleanup", "--root", str(root), "--dry-run", "--json")
            self.assertEqual(code, 0)
            self.assertTrue(temp_file.exists())
            self.assertEqual(json.loads(out)["summary"]["would-remove"], 1)
            code, _, _ = run_cli("cleanup", "--root", str(root), "--backups")
            self.assertEqual(code, 0)
            self.assertTrue(temp_file.exists())  # --backups never touches temporaries
            code, _, _ = run_cli("cleanup", "--root", str(root), "--temporary")
            self.assertEqual(code, 0)
            self.assertFalse(temp_file.exists())
            code, _, _ = run_cli("cleanup", "--root", str(root))
            self.assertEqual(code, 0)
            code, _, err = run_cli("cleanup", "--root", str(root), "--retention-days", "-1")
            self.assertEqual(code, 2)

    def test_removal_failure_is_reported_with_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            old_ts = int(time.time()) - 86400
            temp_file = root / "wiki/docs" / f".a.md.lliki-1-{old_ts}-{'f' * 16}.tmp"
            temp_file.write_text("t", encoding="utf-8")
            os.utime(temp_file, (old_ts, old_ts))
            with mock.patch("lliki.core.cleanup.os.unlink", side_effect=PermissionError("denied")):
                code, out, _ = run_cli("cleanup", "--root", str(root), "--temporary")
            self.assertEqual(code, 1)
            self.assertIn("failed", out)
            self.assertTrue(temp_file.exists())


class DryRunTests(unittest.TestCase):
    def test_init_dry_run_does_not_create_missing_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "does" / "not" / "exist"
            initialize_repository(root, SetupConfig(), interactive=False, yes=True, dry_run=True)
            self.assertFalse((Path(temp) / "does").exists())

    def test_dry_runs_leave_existing_trees_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp) / "repo") if (Path(temp) / "repo").mkdir() is None else None
            claude = root / "CLAUDE.md"
            claude.write_text(claude.read_text(encoding="utf-8").replace("Repository Agent Contract", "Edited"), encoding="utf-8")
            (root / "wiki/tasks/dashboard.md").write_text("old dashboard", encoding="utf-8")
            (root / "wiki/tasks/x.md.bak.old").write_text("stray", encoding="utf-8")
            old_ts = int(time.time()) - 86400
            (root / "wiki/docs" / f".a.md.lliki-1-{old_ts}-{'9' * 16}.tmp").write_text("t", encoding="utf-8")
            before = snapshot(root)
            commands = [
                ("init", "--root", str(root), "--dry-run", "--yes", "--default"),
                ("init", "--root", str(root), "--dry-run", "--yes", "--custom", "--integrate", "generic,claude,hermes", "--claude-hooks"),
                ("update", "--root", str(root), "--dry-run"),
                ("templates", "sync", "--root", str(root), "--dry-run", "--yes"),
                ("tasks", "--root", str(root), "--dry-run"),
                ("cleanup", "--root", str(root), "--dry-run"),
            ]
            for argv in commands:
                code, _, err = run_cli(*argv)
                self.assertIn(code, (0, 2), (argv, err))
                self.assertEqual(snapshot(root), before, argv)
            self.assertFalse((root / ".lliki-state").exists())

    def test_dry_run_commands_skip_update_notice_network(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            with mock.patch("lliki.cli.update_notice", side_effect=AssertionError("network used")), mock.patch(
                "sys.stdout.isatty", return_value=True
            ):
                code, _, _ = run_cli("tasks", "--root", str(root), "--dry-run")
            self.assertEqual(code, 0)


class MigrationAndDoctorTests(unittest.TestCase):
    def test_retire_collision_never_deletes_differing_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            tasks = root / "wiki/tasks"
            (tasks / ".backup").mkdir(exist_ok=True)
            (tasks / ".backup/dashboard.md").write_text("OLD BACKUP", encoding="utf-8")
            (tasks / "dashboard.md").write_text("NEW SOURCE", encoding="utf-8")
            run_update(root)
            self.assertFalse((tasks / "dashboard.md").exists())
            contents = {p.read_text(encoding="utf-8") for p in (tasks / ".backup").glob("dashboard.md*")}
            self.assertEqual(contents, {"OLD BACKUP", "NEW SOURCE"})

    def test_retire_identical_copy_is_removed_idempotently(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            tasks = root / "wiki/tasks"
            (tasks / ".backup").mkdir(exist_ok=True)
            (tasks / ".backup/resume.md").write_text("same", encoding="utf-8")
            (tasks / "resume.md").write_text("same", encoding="utf-8")
            run_update(root)
            self.assertFalse((tasks / "resume.md").exists())
            self.assertEqual((tasks / ".backup/resume.md").read_text(encoding="utf-8"), "same")

    def test_doctor_reports_artifacts_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_repo(Path(temp))
            (root / "CLAUDE.md.bak.old").write_text("legacy", encoding="utf-8")
            old_ts = int(time.time()) - 86400
            temp_file = root / "wiki/docs" / f".a.md.lliki-1-{old_ts}-{'1' * 16}.tmp"
            temp_file.write_text("t", encoding="utf-8")
            os.utime(temp_file, (old_ts, old_ts))
            target = root / "AGENTS.md"
            target.write_text("v1", encoding="utf-8")
            backups_mod.create_backup(root, target)  # pending, original then changes
            target.write_text("v2", encoding="utf-8")
            before = snapshot(root)
            report = run_doctor(root)
            codes = {issue["code"] for issue in report["issues"]}
            self.assertTrue({"legacy-backup", "abandoned-temp", "recoverable-operation"} <= codes, codes)
            self.assertEqual(snapshot(root), before)

    def test_doctor_flags_symlinked_location_and_tracked_operation_files(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = make_repo(Path(temp))
            with mock.patch("lliki.core.doctor.tracked_operation_files", return_value=[".lliki-state/backups/x"]):
                report = run_doctor(root)
            self.assertIn("tracked-operation-file", {i["code"] for i in report["issues"]})
            shutil.rmtree(root / "wiki/exploratory")
            try_symlink(root / "wiki/exploratory", Path(outside), self, directory=True)
            report = run_doctor(root)
            self.assertIn("symlinked-location", {i["code"] for i in report["issues"]})


class TemplateExportSafetyTests(unittest.TestCase):
    def test_export_to_external_real_directory_and_force_overwrite_still_work(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp).resolve() / "out dir"
            export_built_in_templates(dest)
            self.assertTrue((dest / "template-pack.json").is_file())
            (dest / "template-pack.json").write_text("changed", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                export_built_in_templates(dest)
            export_built_in_templates(dest, force=True)
            self.assertNotEqual((dest / "template-pack.json").read_text(encoding="utf-8"), "changed")
            self.assertEqual([p for p in dest.rglob("*") if ".lliki." in p.name], [])

    def test_os_alias_ancestor_destination_is_allowed(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            real = base / "real"
            real.mkdir()
            alias = base / "alias"
            try_symlink(alias, real, self, directory=True)
            with mock.patch("lliki.core.fsutil._alias_anchors", return_value=(alias / "nested",)):
                export_built_in_templates(alias / "nested" / "out")
            self.assertTrue((real / "nested" / "out" / "template-pack.json").is_file())

    def test_symlinked_destination_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            base = Path(temp).resolve()
            real = Path(outside).resolve()
            (real / "victim.txt").write_text("precious", encoding="utf-8")
            link = base / "export-link"
            try_symlink(link, real, self, directory=True)
            with self.assertRaises(PathSafetyError):
                export_built_in_templates(link, force=True)
            with self.assertRaises(PathSafetyError):
                export_built_in_templates(link / "nested", force=True)  # symlinked path component
            self.assertEqual([p.name for p in real.iterdir()], ["victim.txt"])
            self.assertEqual((real / "victim.txt").read_text(encoding="utf-8"), "precious")

    def test_symlinked_child_file_with_force_never_writes_outside(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            dest = Path(temp).resolve() / "export"
            export_built_in_templates(dest)
            victim = Path(outside).resolve() / "victim.txt"
            victim.write_text("precious", encoding="utf-8")
            child = dest / "template-pack.json"
            child.unlink()
            try_symlink(child, victim, self)
            with self.assertRaises(PathSafetyError):
                export_built_in_templates(dest, force=True)
            self.assertEqual(victim.read_text(encoding="utf-8"), "precious")
            self.assertTrue(child.is_symlink())

    def test_symlinked_child_directory_with_force_never_writes_outside(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            dest = Path(temp).resolve() / "export"
            export_built_in_templates(dest)
            subdir = next(p for p in dest.iterdir() if p.is_dir())
            outside_dir = Path(outside).resolve()
            shutil.rmtree(subdir)
            try_symlink(subdir, outside_dir, self, directory=True)
            with self.assertRaises(PathSafetyError):
                export_built_in_templates(dest, force=True)
            self.assertEqual(list(outside_dir.iterdir()), [])

    def test_symlink_child_is_detected_before_any_file_is_written(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            dest = Path(temp).resolve() / "export"
            dest.mkdir()
            victim = Path(outside).resolve() / "victim.txt"
            victim.write_text("precious", encoding="utf-8")
            try_symlink(dest / "template-pack.json", victim, self)
            with self.assertRaises(PathSafetyError):
                export_built_in_templates(dest, force=True)
            self.assertEqual(sorted(p.name for p in dest.iterdir()), ["template-pack.json"])
            self.assertEqual(victim.read_text(encoding="utf-8"), "precious")

    def test_cli_export_rejects_symlinked_destination(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            link = Path(temp).resolve() / "lnk"
            try_symlink(link, Path(outside).resolve(), self, directory=True)
            code, _, err = run_cli("templates", "export", str(link), "--force")
            self.assertEqual(code, 2)
            self.assertIn("symlink", err)
            self.assertEqual(list(Path(outside).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
