"""The tests never touch the Git repository or configuration of their caller (TASK-120)."""
from __future__ import annotations

import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ISOLATION = TESTS / "isolation.py"
KEEP = runpy.run_path(str(ISOLATION))["KEEP"]

RUNS_IT = re.compile(r'^(\w+ = )?runpy\.run_path\(str\((Path\(__file__\)\.(with_name|resolve\(\)\.parents\[\d\] / )\(?"isolation\.py"\)?'
                     r'|ISOLATION)\)\)', re.M)
OWN_MODULE = re.compile(r"^\s*(from|import) (tests\b|wp03_support|bench_\w+|test_\w+)", re.M)

# Each starts Git in its own way (shared helper, own helper, only through lliki),
# and each is started in another way.
CASE = "test_worktree_handover.LinkedWorktreeTests.test_standby_in_one_worktree_is_restored_by_start_in_another"
SAMPLES = (
    ("-m", "unittest", "discover", "-s", "tests", "-p", "test_clean_clone_scratchpad.py"),
    ("-m", "unittest", "tests.test_clean_clone_scratchpad"),
    ("-m", "unittest", "tests.test_cli_subprocess"),
    ("-m", "unittest", f"tests.{CASE}"),
    ("-m", "unittest", CASE),
    ("-m", "unittest", "tests.test_completion_evidence.CompleteTests.test_range_files_hashes_and_checks"),
    ("tests/test_verify.py", "WatchedFilesTests.test_tracked_file_rewritten_with_the_same_content_still_counts"),
    ("tests/bench_wp04.py", "3"),
    ("-m", "tests.bench_wp04", "3"),
)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def not_isolated(root: Path) -> list:
    """Files below ``root`` that do not run isolation.py before another module of the tests."""
    found = []
    for path in sorted(root.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        run, own = RUNS_IT.search(text), OWN_MODULE.search(text)
        if path != root / "isolation.py" and (run is None or (own is not None and own.start() < run.start())):
            found.append(path.relative_to(root).as_posix())
    return found


class IsolationTests(unittest.TestCase):
    def test_no_inherited_git_setting_is_left(self):
        left = {name for name in os.environ if name.upper().startswith("GIT_")}
        self.assertLessEqual(left, {*KEEP, "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"})
        self.assertEqual(os.environ["GIT_CONFIG_GLOBAL"], os.devnull)
        self.assertIn("lliki-test-home-", str(Path.home()))

    def test_every_home_config_and_lliki_state_is_inside_the_temp_folder(self):
        home = Path(os.environ["HOME"])
        self.assertTrue(home.name.startswith("lliki-test-home-"), str(home))
        for name in ("USERPROFILE", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "APPDATA",
                     "LOCALAPPDATA", "LLIKI_HOME"):
            value = Path(os.environ[name])
            self.assertTrue(value.is_relative_to(home), (name, os.environ[name]))
            self.assertTrue(value.is_dir(), (name, os.environ[name]))
        leaked = sorted(name for name in os.environ
                        if name.upper().startswith("LLIKI_") and name.upper() != "LLIKI_HOME")
        self.assertEqual(leaked, [])

    def test_caller_lliki_variables_and_a_made_up_config_are_left_alone(self):
        # A made-up caller home and config outside the temp folder; never the real config.
        with tempfile.TemporaryDirectory() as temp:
            caller = Path(temp) / "caller"
            (caller / ".config" / "lliki").mkdir(parents=True)
            (caller / ".config" / "lliki" / "config.json").write_text(
                json.dumps({"schema_version": 1, "context": {"max_tokens": 4242}}) + "\n",
                encoding="utf-8")
            before = files(Path(temp))
            code = (
                "import json, os, runpy, subprocess, sys\n"
                "runpy.run_path(sys.argv[1])\n"
                "after = {k: os.environ.get(k) for k in ('HOME', 'USERPROFILE', 'XDG_CONFIG_HOME',"
                " 'APPDATA', 'LOCALAPPDATA', 'LLIKI_HOME')}\n"
                "leaked = sorted(k for k in os.environ if k.upper().startswith('LLIKI_')"
                " and k.upper() != 'LLIKI_HOME')\n"
                "env = dict(os.environ, PYTHONPATH=sys.argv[2])\n"
                "done = subprocess.run([sys.executable, '-m', 'lliki', 'config', 'set',"
                " 'context.max_tokens', '77', '--json'], env=env, capture_output=True, text=True)\n"
                "path = subprocess.run([sys.executable, '-m', 'lliki', 'config', 'path'],"
                " env=env, capture_output=True, text=True).stdout.strip()\n"
                "print(json.dumps({'after': after, 'leaked': leaked, 'code': done.returncode,"
                " 'config': path}))\n"
            )
            env = dict(os.environ, HOME=str(caller), USERPROFILE=str(caller),
                       XDG_CONFIG_HOME=str(caller / ".config"),
                       APPDATA=str(caller / "roaming"), LOCALAPPDATA=str(caller / "local"),
                       LLIKI_HOME=str(caller / "lliki-home"), LLIKI_NO_INPUT="1",
                       LLIKI_AGENT="1", LLIKI_NO_BANNER="1")
            done = subprocess.run([sys.executable, "-c", code, str(ISOLATION), str(TESTS.parent / "src")],
                                  env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            data = json.loads(done.stdout.strip().splitlines()[-1])
            self.assertEqual(data["leaked"], [], "the caller's LLIKI_* variables reached the test run")
            self.assertEqual(data["code"], 0)
            home = Path(data["after"]["HOME"])
            self.assertTrue(home.name.startswith("lliki-test-home-"), str(home))
            self.assertNotEqual(home.resolve(), caller.resolve())
            for name in ("USERPROFILE", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA", "LLIKI_HOME"):
                self.assertTrue(Path(data["after"][name]).resolve().is_relative_to(home.resolve()),
                                (name, data["after"][name]))
            self.assertTrue(Path(data["config"]).resolve().is_relative_to(home.resolve()),
                            data["config"])
            self.assertEqual(files(Path(temp)), before,
                             "the made-up caller config or folder was written")

    def test_two_parallel_runs_get_their_own_home_and_lliki_state(self):
        code = ("import json, os, runpy, sys; runpy.run_path(sys.argv[1]); "
                "print(json.dumps([os.environ['HOME'], os.environ['LLIKI_HOME']]))")
        with tempfile.TemporaryDirectory() as temp:
            caller = Path(temp) / "caller"
            caller.mkdir()
            env = dict(os.environ, HOME=str(caller), USERPROFILE=str(caller),
                       XDG_CONFIG_HOME=str(caller / ".config"), LLIKI_HOME=str(caller / "lliki-home"),
                       LLIKI_NO_INPUT="1", LLIKI_AGENT="1", LLIKI_NO_BANNER="1")
            procs = [subprocess.Popen([sys.executable, "-c", code, str(ISOLATION)], env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                     for _ in range(2)]
            outputs = [proc.communicate(timeout=120) for proc in procs]
        for out, err in outputs:
            self.assertEqual(out.count("\n"), 1, err)
        homes = [json.loads(out) for out, _ in outputs]
        self.assertNotEqual(homes[0][0], homes[1][0])
        for home, lliki_home in homes:
            self.assertTrue(Path(home).name.startswith("lliki-test-home-"), home)
            self.assertEqual(Path(lliki_home), Path(home) / "lliki-home")

    def test_every_file_below_tests_runs_it_first(self):
        self.assertEqual(not_isolated(TESTS), [], "add the `runpy.run_path` line that isolation.py shows")

    def test_a_forgotten_file_is_found_in_a_subfolder_too(self):
        line = 'runpy.run_path(str(Path(__file__).with_name("isolation.py")))\n'
        with tempfile.TemporaryDirectory() as temp:
            for name, text in {
                "isolation.py": "", "test_good.py": line + "import wp03_support\n",
                "sub/test_good.py": 'runpy.run_path(str(Path(__file__).resolve().parents[1] / "isolation.py"))\n',
                "sub/deep/test_none.py": "import unittest\n", "test_late.py": "import wp03_support\n" + line,
                "test_by_name.py": "import isolation\n", "test_comment.py": "# " + line,
            }.items():
                path = Path(temp, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            self.assertEqual(not_isolated(Path(temp)),
                             ["sub/deep/test_none.py", "test_by_name.py", "test_comment.py", "test_late.py"])

    def test_a_helper_loaded_from_elsewhere_stops_the_run(self):
        code = ("import runpy, sys, types; sys.modules['wp03_support'] = types.ModuleType('wp03_support'); "
                "runpy.run_path(sys.argv[1])")
        done = subprocess.run([sys.executable, "-c", code, str(ISOLATION)], capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("another module named wp03_support is already loaded", done.stderr)

    def test_a_hook_and_foreign_modules_leave_the_repository_alone(self):
        for argv in SAMPLES:
            with self.subTest(" ".join(argv)), tempfile.TemporaryDirectory() as temp:
                caller, config, foreign = Path(temp, "caller"), Path(temp, "gitconfig"), Path(temp, "foreign")
                git("init", "-q", str(caller))
                (caller / "file.txt").write_text("text\n", encoding="utf-8")
                git("-C", str(caller), "add", "-A")
                git("-C", str(caller), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
                config.write_text("[user]\n\tname = caller\n", encoding="utf-8")
                foreign.mkdir()
                (foreign / "isolation.py").write_text("", encoding="utf-8")
                (foreign / "wp03_support.py").write_text("raise SystemExit('foreign wp03_support')\n", encoding="utf-8")
                before = files(Path(temp))
                path = os.pathsep.join(str(p) for p in (foreign, TESTS.parent / "src", TESTS))
                env = dict(os.environ, PYTHONPATH=path, PYTHONDONTWRITEBYTECODE="1",
                           GIT_DIR=str(caller / ".git"), GIT_WORK_TREE=str(caller),
                           GIT_INDEX_FILE=str(caller / ".git" / "index"), GIT_CONFIG_GLOBAL=str(config))
                done = subprocess.run([sys.executable, *argv], cwd=str(TESTS.parent), env=env,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                output = done.stdout.decode("utf-8", "replace")
                self.assertEqual(done.returncode, 0, output[-3000:])
                if "bench_wp04" not in " ".join(argv):
                    self.assertRegex(output, r"Ran [1-9]")
                after = files(Path(temp))
                self.assertEqual([name for name in {**before, **after} if before.get(name) != after.get(name)], [])


if __name__ == "__main__":
    unittest.main()
