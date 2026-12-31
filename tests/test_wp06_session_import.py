"""LLIKI-071 / F02: ``lliki sessions import`` (synthetic fixtures only)."""
from __future__ import annotations

import hashlib
import json
import os
import runpy
import time
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import config as cfg
from lliki.core import sessions

try:
    from wp03_support import IsolatedHome, git, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run, snapshot

BINARY = bytes(range(256)) + b"\r\n\xff\xfe line \r\n" + b"\x00" * 10
SID = "0f89f330-e43c-436c-a038-0ab4e854ac19"
SID2 = "5b915fdc-755e-4777-a1ee-f46049e2743a"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def can_symlink(tmp: Path) -> bool:
    try:
        (tmp / "probe-target").write_text("x")
        os.symlink(tmp / "probe-target", tmp / "probe-link")
        return True
    except (OSError, NotImplementedError):
        return False


class SessionBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        self.work = Path(self._tmp.name) / "work"
        self.work.mkdir()
        self.claude = Path(self._tmp.name) / "claude-config"
        patcher = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.claude)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def imp(self, *argv, root=None):
        return run("sessions", "import", *argv, "--root", str(root or self.root))

    def write(self, path: Path, data: bytes = BINARY, age: float = 0.0) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if age:
            stamp = time.time() - age
            os.utime(path, (stamp, stamp))
        return path

    def project_dir(self) -> Path:
        return self.claude / "projects" / sessions.encode_claude_project(str(self.root.resolve()))

    @property
    def raw(self) -> Path:
        return self.root / "wiki" / "raw" / "sessions"


class EncodingTests(unittest.TestCase):
    def test_observed_windows_names(self):
        enc = sessions.encode_claude_project
        self.assertEqual(
            enc(r"C:\Users\Bruno Figueiredo\.ao\data\worktrees\lliki\lliki-9"),
            "C--Users-Bruno-Figueiredo--ao-data-worktrees-lliki-lliki-9",
        )
        self.assertEqual(
            enc(r"C:\Users\Bruno Figueiredo\Documents\Bloqit\Projects\lliki-v2.1-final\lliki"),
            "C--Users-Bruno-Figueiredo-Documents-Bloqit-Projects-lliki-v2-1-final-lliki",
        )
        self.assertEqual(enc("/home/dev/my.repo"), "-home-dev-my-repo")

    def test_very_long_paths_have_no_reliable_name(self):
        self.assertIsNone(sessions.encode_claude_project("/" + "a" * 250))


class CopyTests(SessionBase):
    def test_file_copy_is_byte_identical_and_source_untouched(self):
        src = self.write(self.work / "session.jsonl", age=3600)
        before = (sha(src), src.stat().st_mtime_ns, src.stat().st_size)
        code, out, _ = self.imp("--source", str(src))
        self.assertEqual(code, 0, out)
        dest = self.raw / "manual" / "session.jsonl"
        self.assertEqual(sha(dest), sha(src))
        self.assertEqual((sha(src), src.stat().st_mtime_ns, src.stat().st_size), before)
        self.assertIn("copied: wiki/raw/sessions/manual/session.jsonl", out)
        self.assertIn("WARNING: Session files can contain secrets", out)

    def test_agent_flag_selects_destination(self):
        src = self.write(self.work / "rollout-1.jsonl.zst")
        code, out, _ = self.imp("--agent", "codex", "--source", str(src))
        self.assertEqual(code, 0, out)
        self.assertTrue((self.raw / "codex" / "rollout-1.jsonl.zst").is_file())
        self.assertFalse((self.raw / "manual").exists())

    def test_directory_source_preserves_names_and_structure(self):
        tree = self.work / "my session"
        files = {
            "a.jsonl": b"one\n",
            "sub/b.Part.JSON": BINARY,
            "sub/deep/c": b"",
            "ünï.txt": "é".encode("utf-8"),
        }
        for rel, data in files.items():
            self.write(tree / rel, data)
        code, out, _ = self.imp("--source", str(tree), "--agent", "pi")
        self.assertEqual(code, 0, out)
        for rel, data in files.items():
            copy = self.raw / "pi" / "my session" / rel
            self.assertEqual(copy.read_bytes(), data, rel)
        self.assertEqual(
            sorted(p.relative_to(self.raw).as_posix() for p in self.raw.rglob("*") if p.is_file()),
            sorted("pi/my session/" + rel for rel in files),
        )

    def test_identical_files_are_skipped_and_nothing_duplicates(self):
        src = self.write(self.work / "s.jsonl")
        self.assertEqual(self.imp("--source", str(src))[0], 0)
        stamp = (self.raw / "manual" / "s.jsonl").stat().st_mtime_ns
        code, out, _ = self.imp("--source", str(src))
        self.assertEqual(code, 0)
        self.assertIn("identical: wiki/raw/sessions/manual/s.jsonl", out)
        self.assertNotIn("copied:", out)
        self.assertEqual((self.raw / "manual" / "s.jsonl").stat().st_mtime_ns, stamp)
        self.assertEqual([p.name for p in (self.raw / "manual").iterdir()], ["s.jsonl"])

    def test_conflict_is_reported_never_overwritten_others_still_copied(self):
        tree = self.work / "t"
        self.write(tree / "a.jsonl", b"A1")
        self.write(tree / "b.jsonl", b"B1")
        self.assertEqual(self.imp("--source", str(tree))[0], 0)
        (self.write(tree / "a.jsonl", b"A2-changed"))
        self.write(tree / "c.jsonl", b"C1")
        code, out, _ = self.imp("--source", str(tree))
        self.assertEqual(code, 1, out)
        self.assertIn("conflict: wiki/raw/sessions/manual/t/a.jsonl", out)
        self.assertEqual((self.raw / "manual" / "t" / "a.jsonl").read_bytes(), b"A1")
        self.assertEqual((self.raw / "manual" / "t" / "c.jsonl").read_bytes(), b"C1")
        code, out, _ = self.imp("--source", str(tree), "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["summary"], {"copied": 0, "would-copy": 0, "identical": 2, "conflict": 1})

    def test_dry_run_has_no_side_effects(self):
        src = self.write(self.work / "s.jsonl")
        before = snapshot(self.root)
        dirs_before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_dir())
        code, out, _ = self.imp("--source", str(src), "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("would-copy: wiki/raw/sessions/manual/s.jsonl", out)
        self.assertIn("Dry run: nothing was written.", out)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_dir()), dirs_before)
        self.assertFalse((self.root / "wiki" / "raw" / "sessions").exists())  # wiki/raw itself exists since init (DEC-040)

    def test_dry_run_reports_conflicts_and_identical(self):
        src = self.write(self.work / "s.jsonl", b"v1")
        self.imp("--source", str(src))
        self.write(src, b"v2")
        before = snapshot(self.root)
        code, out, _ = self.imp("--source", str(src), "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("conflict:", out)
        self.assertEqual(snapshot(self.root), before)

    def test_missing_source_and_wiki(self):
        code, _, err = self.imp("--source", str(self.work / "nope.jsonl"))
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)
        bare = Path(self._tmp.name) / "bare"
        bare.mkdir()
        src = self.write(self.work / "s.jsonl")
        code, _, err = self.imp("--source", str(src), root=bare)
        self.assertEqual(code, 2)
        self.assertIn("lliki init", err)
        self.assertEqual(list(bare.iterdir()), [])

    def test_empty_directory_and_argument_errors(self):
        (self.work / "empty").mkdir()
        self.assertEqual(self.imp("--source", str(self.work / "empty"))[0], 2)
        self.assertEqual(self.imp()[0], 2)
        self.assertEqual(self.imp("--last")[0], 2)
        src = self.write(self.work / "s.jsonl")
        self.assertEqual(self.imp("--last", "--agent", "claude", "--source", str(src))[0], 2)

    def test_source_inside_destination_is_refused(self):
        src = self.write(self.work / "s.jsonl")
        self.imp("--source", str(src))
        code, _, err = self.imp("--source", str(self.raw / "manual" / "s.jsonl"))
        self.assertEqual(code, 2)
        self.assertIn("already inside", err)


class SafetyTests(SessionBase):
    def setUp(self):
        super().setUp()
        if not can_symlink(self.work):
            self.skipTest("symlinks are not available")

    def test_symlink_source_is_refused(self):
        real = self.write(self.work / "real.jsonl")
        os.symlink(real, self.work / "link.jsonl")
        code, _, err = self.imp("--source", str(self.work / "link.jsonl"))
        self.assertEqual(code, 2)
        self.assertIn("symlink", err)
        self.assertFalse((self.root / "wiki" / "raw" / "sessions").exists())  # wiki/raw itself exists since init (DEC-040)

    def test_symlinks_inside_a_directory_are_skipped_not_followed(self):
        tree = self.work / "tree"
        self.write(tree / "ok.jsonl", b"ok")
        outside = self.work / "outside"
        self.write(outside / "secret.txt", b"secret")
        os.symlink(outside, tree / "dirlink", target_is_directory=True)
        os.symlink(outside / "secret.txt", tree / "filelink.txt")
        code, out, _ = self.imp("--source", str(tree))
        self.assertEqual(code, 0, out)
        copied = sorted(p.relative_to(self.raw).as_posix() for p in self.raw.rglob("*") if p.is_file())
        self.assertEqual(copied, ["manual/tree/ok.jsonl"])
        self.assertIn("skipped: dirlink (symlink or junction directory)", out)
        self.assertIn("skipped: filelink.txt (symlink)", out)

    def test_symlinked_destination_component_is_refused(self):
        src = self.write(self.work / "s.jsonl")
        elsewhere = self.work / "elsewhere"
        elsewhere.mkdir()
        (self.root / "wiki" / "raw").mkdir(exist_ok=True)
        os.symlink(elsewhere, self.root / "wiki" / "raw" / "sessions", target_is_directory=True)
        code, _, err = self.imp("--source", str(src))
        self.assertEqual(code, 2)
        self.assertIn("symlink", err)
        self.assertEqual(list(elsewhere.iterdir()), [])


class DatabaseTests(SessionBase):
    def test_database_files_are_unsupported(self):
        db = self.write(self.work / "opencode.db", b"SQLite format 3\x00" + b"\x00" * 100)
        code, _, err = self.imp("--agent", "opencode", "--source", str(db))
        self.assertEqual(code, 2)
        self.assertIn("shared session database", err)
        renamed = self.write(self.work / "export.bin", b"SQLite format 3\x00rest")
        self.assertEqual(self.imp("--source", str(renamed))[0], 2)
        self.assertFalse((self.root / "wiki" / "raw" / "sessions").exists())  # wiki/raw itself exists since init (DEC-040)

    def test_database_in_directory_is_skipped(self):
        tree = self.work / "hermes-export"
        self.write(tree / "state.db", b"SQLite format 3\x00")
        self.write(tree / "state.db-wal", b"wal")
        self.write(tree / "one.json", b"{}")
        code, out, _ = self.imp("--agent", "hermes", "--source", str(tree))
        self.assertEqual(code, 0, out)
        self.assertEqual(
            sorted(p.name for p in (self.raw / "hermes" / "hermes-export").iterdir()), ["one.json"]
        )
        self.assertIn("skipped: state.db (shared database", out)


class LastTests(SessionBase):
    def test_claude_last_picks_newest_session_for_this_repository(self):
        project = self.project_dir()
        self.write(project / f"{SID}.jsonl", b"older", age=7200)
        newest = self.write(project / f"{SID2}.jsonl", b"newest", age=60)
        self.write(project / SID2 / "subagents" / "agent-1.jsonl", b"sub")
        self.write(project / SID2 / "tool-results" / "r.txt", b"tr")
        self.write(project / "memory" / "MEMORY.md", b"not a session")
        other = self.claude / "projects" / sessions.encode_claude_project(str(self.root.resolve()) + "-other")
        self.write(other / f"{SID}.jsonl", b"other repo", age=1)
        code, out, _ = self.imp("--agent", "claude", "--last")
        self.assertEqual(code, 0, out)
        base = self.raw / "claude"
        found = sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())
        self.assertEqual(found, [f"{SID2}.jsonl", f"{SID2}/subagents/agent-1.jsonl", f"{SID2}/tool-results/r.txt"])
        self.assertEqual(sha(base / f"{SID2}.jsonl"), sha(newest))
        self.assertIn("Claude Code session " + SID2, out)

    def test_claude_without_matching_project_refuses_and_writes_nothing(self):
        self.write(self.claude / "projects" / "-some-other-repo" / f"{SID}.jsonl", b"x")
        before = snapshot(self.root)
        code, _, err = self.imp("--agent", "claude", "--last")
        self.assertEqual(code, 2)
        self.assertIn("--source", err)
        self.assertEqual(snapshot(self.root), before)

    def test_claude_projects_override(self):
        custom = Path(self._tmp.name) / "custom-projects"
        self.write(custom / sessions.encode_claude_project(str(self.root.resolve())) / f"{SID}.jsonl", b"custom")
        self.write(self.home / "config.json", json.dumps({"sessions": {"source_overrides": {"claude": str(custom)}}}).encode())
        code, out, _ = self.imp("--agent", "claude", "--last")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.raw / "claude" / f"{SID}.jsonl").read_bytes(), b"custom")

    def test_unverified_agents_refuse_last_and_require_source(self):
        for agent in ("codex", "opencode", "pi", "hermes"):
            with self.subTest(agent=agent):
                before = snapshot(self.root)
                code, _, err = self.imp("--agent", agent, "--last")
                self.assertEqual(code, 2)
                self.assertIn(f"--last is not available for {agent}", err)
                self.assertIn("--source", err)
                self.assertIn(f"{agent} is source-only (only Claude Code supports --last)", err)
                self.assertEqual(snapshot(self.root), before)

    def test_override_directory_for_unverified_agent_uses_newest_file(self):
        vouched = Path(self._tmp.name) / "codex-sessions"
        self.write(vouched / "2026" / "12" / "01" / "rollout-a.jsonl", b"A", age=5000)
        self.write(vouched / "2026" / "12" / "02" / "rollout-b.jsonl", b"B", age=10)
        self.write(vouched / "state.db", b"SQLite format 3\x00", age=1)
        self.write(self.home / "config.json", json.dumps({"sessions": {"source_overrides": {"codex": str(vouched)}}}).encode())
        code, out, _ = self.imp("--agent", "codex", "--last")
        self.assertEqual(code, 0, out)
        self.assertEqual([p.name for p in (self.raw / "codex").rglob("*") if p.is_file()], ["rollout-b.jsonl"])

    def test_override_must_be_a_directory(self):
        self.write(self.home / "config.json", json.dumps({"sessions": {"source_overrides": {"pi": str(self.work / "missing")}}}).encode())
        code, _, err = self.imp("--agent", "pi", "--last")
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)


class PrivacyTests(SessionBase):
    def test_private_by_default_git_ignores_raw_sessions(self):
        src = self.write(self.work / "s.jsonl")
        gitignore_before = (self.root / ".gitignore").read_bytes() if (self.root / ".gitignore").exists() else None
        code, out, _ = self.imp("--source", str(src))
        self.assertEqual(code, 0, out)
        self.assertIn("excluded locally", out)
        status = git(self.root, "status", "--porcelain", "--untracked-files=all").stdout
        self.assertNotIn("wiki/raw", status)
        listed = git(self.root, "ls-files", "--others", "--exclude-standard").stdout
        self.assertNotIn("wiki/raw", listed)
        ignored = git(self.root, "check-ignore", "-v", "wiki/raw/sessions/manual/s.jsonl")
        self.assertEqual(ignored.returncode, 0)
        self.assertIn("info/exclude", ignored.stdout.replace("\\", "/"))
        after = (self.root / ".gitignore").read_bytes() if (self.root / ".gitignore").exists() else None
        self.assertEqual(after, gitignore_before)  # tracked ignore file untouched

    def test_exclude_entry_is_written_once(self):
        a = self.write(self.work / "a.jsonl", b"a")
        b = self.write(self.work / "b.jsonl", b"b")
        self.imp("--source", str(a))
        self.imp("--source", str(b))
        exclude = (self.root / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertEqual(exclude.splitlines().count("/wiki/raw/sessions"), 1)

    def test_raw_sessions_never_reach_indexes_or_doctor(self):
        src = self.write(self.work / "secret-name-session.jsonl")
        self.write(self.work / "notes.md", b"# A markdown session\n[[missing-link]]\n")
        self.imp("--source", str(src))
        self.imp("--source", str(self.work / "notes.md"), "--agent", "claude")
        code, out, _ = run("index", "--root", str(self.root))
        self.assertEqual(code, 0, out)
        raw = self.root / "wiki" / "raw"
        self.assertEqual([p for p in raw.rglob("*-index.md")], [])
        for index in (self.root / "wiki").rglob("*-index.md"):
            text = index.read_text(encoding="utf-8")
            self.assertNotIn("secret-name-session", text, index)
            self.assertNotIn("raw/", text, index)
        code, out, _ = run("doctor", "--root", str(self.root), "--json")
        issues = json.loads(out)
        flat = json.dumps(issues)
        self.assertNotIn("wiki/raw", flat)
        self.assertNotIn("raw-index", flat)
        self.assertNotIn("secret-name-session", flat)

    def test_tracked_destination_is_reported_not_untracked(self):
        src = self.write(self.work / "s.jsonl", b"v1")
        self.imp("--source", str(src))
        git(self.root, "add", "-f", "wiki/raw/sessions/manual/s.jsonl")
        code, out, _ = self.imp("--source", str(src))
        self.assertEqual(code, 0)
        self.assertIn("is tracked by Git", out)
        self.assertEqual(git(self.root, "ls-files", "wiki/raw").stdout.strip(), "wiki/raw/sessions/manual/s.jsonl")


class NoGitTests(SessionBase):
    use_git = False

    def test_without_git_warns_and_still_copies(self):
        src = self.write(self.work / "s.jsonl")
        code, out, _ = self.imp("--source", str(src))
        self.assertEqual(code, 0, out)
        self.assertIn("Not inside a Git repository", out)
        self.assertTrue((self.raw / "manual" / "s.jsonl").is_file())

    def test_existing_files_are_untouched_on_legacy_repository(self):
        before = snapshot(self.root)
        self.imp("--source", str(self.write(self.work / "s.jsonl")))
        after = snapshot(self.root)
        changed = {k for k in before if before[k] != after.get(k)}
        self.assertEqual(changed, set())
        self.assertEqual({k for k in after if k not in before}, {"wiki/raw/sessions/manual/s.jsonl"})


class ConfigSchemaTests(unittest.TestCase):
    def test_source_overrides_validate_as_strings(self):
        errors, _ = cfg.validate_config({"sessions": {"source_overrides": {"claude": "/x"}}})
        self.assertEqual(errors, [])
        errors, _ = cfg.validate_config({"sessions": {"source_overrides": {"claude": 1}}})
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
