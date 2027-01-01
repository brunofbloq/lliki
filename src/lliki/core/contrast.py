"""Do the new tests notice the change? (DEC-061)

``lliki task verify contrast TASK`` takes a recorded, valid check and runs the
same command on the code from before the change, with the change's test files
copied in. It works in a temporary Git worktree, so the checkout is not touched.

For ``unittest`` and ``pytest`` each new or changed test is reported:

* ``fails``: it notices the change;
* ``passes``: it protects existing behaviour, and does not show that the change
  works. That is often deliberate, so it is never called bad;
* ``inconclusive``: it could not run, for example because the old code lacks a
  name it imports.

New tests the command does not run are only counted (``not_run``).

For any other command the old code runs twice, without and with the new tests, and
only the whole command is reported.
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import localstate, verify
from .change import Base, ChangeError, changed_files, find_base, is_test
from .gitinfo import _git, clean_environment, git_info
from .tasks import TaskRecord

FAILS, PASSES, INCONCLUSIVE = "fails", "passes", "inconclusive"
_MISSING_NAME = re.compile(
    r"^(?:E\s+)?(?:\w+\.)*(ImportError|ModuleNotFoundError|AttributeError|NameError)\b|unexpected keyword argument")
NOTE = ("fails: notices the change; passes: protects existing behaviour, but does not show that the change works; "
        "inconclusive: could not run on the old code.")


# ----------------------------------------------------------- new Python tests

def _python_tests(source: str) -> Dict[str, str]:
    """``{"Class.test_name" or "test_name": body}`` of a test module; empty when it does not parse."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return {}
    found: Dict[str, str] = {}

    def visit(nodes: Sequence[ast.stmt], prefix: str) -> None:
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}.")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                found[prefix + node.name] = ast.dump(node)

    visit(tree.body, "")
    return found


def new_tests(root: Path, base: Base, files: Sequence[str]) -> List[Tuple[str, str]]:
    """``(file, test)`` for each Python test that is new or whose body changed."""
    prefix = (_git(root, "rev-parse", "--show-prefix") or "").strip()
    found: List[Tuple[str, str]] = []
    for name in files:
        if not name.endswith(".py"):
            continue
        try:
            now = _python_tests((root / name).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            continue
        before = _python_tests(_git(root, "show", f"{base.commit}:{prefix}{name}") or "")
        found += [(name, test) for test, body in now.items() if before.get(test) != body]
    return found


# -------------------------------------------------------------- reading output

def runner(command: Sequence[str]) -> Optional[str]:
    for first, second in zip(command, command[1:]):
        if first == "-m" and second in ("unittest", "pytest"):
            return second
    name = os.path.basename(command[0]).lower()
    return "pytest" if name in ("pytest", "py.test", "pytest.exe") else None


def verbose(command: Sequence[str], kind: str) -> List[str]:
    """The same command, asked to name every test it ran."""
    command = list(command)
    if kind == "unittest":
        at = next(i for i in range(1, len(command)) if command[i - 1:i + 1] == ["-m", "unittest"])
        # `discover` must stay the first argument, and takes -v after it.
        at += 1 if command[at + 1:at + 2] == ["discover"] else 0
        return command[:at + 1] + ["-v"] + command[at + 1:]
    return command + ["-rA", "--color=no"]


def _unittest_results(output: str) -> Dict[Tuple[str, str], str]:
    """``{(module path, "Class.test"): state}`` from ``python -m unittest -v``."""
    found: Dict[Tuple[str, str], str] = {}
    label = r"(test\w*) \(([\w.]+)\)"

    def key(match: "re.Match[str]") -> Tuple[str, str]:
        name, where = match.group(1), match.group(2).split(".")
        if where[-1] == name:  # Python 3.11 and later repeat the test name
            where = where[:-1]
        return "/".join(where[:-1]), f"{where[-1]}.{name}"

    for match in re.finditer(label + r"(?:\n[^\n]*)? \.\.\. (skipped)?", output):
        found[key(match)] = INCONCLUSIVE if match.group(3) else PASSES
    for block in re.split(r"^={70}$", output, flags=re.MULTILINE)[1:]:
        head = re.match(r"\s*(FAIL|ERROR): " + label, block)
        if not head:
            continue
        text = re.split(r"^-{70}$", block, flags=re.MULTILINE)
        lines = [line for line in (text[1] if len(text) > 1 else "").splitlines() if line and not line[0].isspace()]
        missing = head.group(1) == "ERROR" and any(_MISSING_NAME.search(line) for line in lines)
        match = re.search(label, block)
        assert match is not None
        found[key(match)] = INCONCLUSIVE if missing else FAILS
    return found


def _pytest_results(output: str) -> Dict[Tuple[str, str], str]:
    found: Dict[Tuple[str, str], str] = {}
    rank = {PASSES: 0, INCONCLUSIVE: 1, FAILS: 2}
    for match in re.finditer(r"^(PASSED|FAILED|ERROR|XFAIL|XPASS) (\S+?\.py)::([^\s\[]+)(?:\[.*?\])?(?: - (.*))?$", output, re.MULTILINE):
        word, name, test, reason = match.groups()
        state = PASSES
        if word in ("ERROR", "XFAIL", "XPASS"):
            state = INCONCLUSIVE
        elif word == "FAILED":
            state = INCONCLUSIVE if _MISSING_NAME.search(reason or "") else FAILS
        key = (re.sub(r"\.py$", "", name), test.replace("::", "."))
        if key not in found or rank[state] > rank[found[key]]:  # parametrised: one failing case is enough
            found[key] = state
    return found


def _covers(module: str, file: str) -> bool:
    """A module path can be shorter than the file path: it depends on the start folder."""
    stem, module = "/" + re.sub(r"\.py$", "", file), "/" + module.strip("/")
    return stem.endswith(module) or module.endswith(stem)


def _absent(output: str, file: str, test: str, kind: str) -> Optional[str]:
    """Why ``test`` is not in the results: ``inconclusive`` when its module or class could
    not be set up or the run stopped early, ``None`` when the command does not include it."""
    owner = test.rpartition(".")[0]
    if kind == "unittest":
        broken = [match.group(1) or match.group(2)
                  for match in re.finditer(r"^ERROR: (?:([\w.]+) \(unittest\.loader\._FailedTest|setUp(?:Class|Module) \(([\w.]+)\))",
                                           output, re.MULTILINE)]
        for name in broken:
            path = name.replace(".", "/")
            if _covers(path, file) or (owner and path.endswith("/" + owner.replace(".", "/"))):
                return INCONCLUSIVE
        return None if re.search(r"^Ran \d+ tests? in", output, re.MULTILINE) else INCONCLUSIVE
    for match in re.finditer(r"^ERROR (\S+?\.py)(?: - .*)?$", output, re.MULTILINE):
        if _covers(re.sub(r"\.py$", "", match.group(1)), file):
            return INCONCLUSIVE
    finished = re.search(r"\b\d+ (passed|failed|deselected|skipped|errors?)\b.* in [\d.]+s", output)
    return None if finished else INCONCLUSIVE


def _states(output: str, tests: Sequence[Tuple[str, str]], kind: str) -> Tuple[Dict[str, str], int]:
    """``({"file::test": state}, tests the command does not run)``."""
    results = (_unittest_results if kind == "unittest" else _pytest_results)(output)
    states: Dict[str, str] = {}
    absent = 0
    for file, test in tests:
        state = next((state for (module, name), state in results.items() if name == test and _covers(module, file)),
                     None) or _absent(output, file, test, kind)
        if state is None:
            absent += 1
        else:
            states[f"{file}::{test}"] = state
    return states, absent


# ------------------------------------------------------------------ old code

class OldCode:
    """A temporary worktree at ``base``. Repository hooks do not run."""

    def __init__(self, root: Path, base: Base) -> None:
        info = git_info(root)
        assert info is not None
        self.top, self.base = info.toplevel, base
        self.inner = root.resolve().relative_to(info.toplevel.resolve())
        self.parent = Path(os.path.realpath(tempfile.mkdtemp(prefix="lliki-contrast-")))
        self.root = self.parent / "old" / self.inner

    def __enter__(self) -> Path:
        done = _git(self.top, "-c", f"core.hooksPath={os.devnull}", "worktree", "add", "--quiet", "--detach",
                    str(self.parent / "old"), self.base.commit, timeout=300)
        if done is None or not self.root.is_dir():
            self.__exit__()
            raise ChangeError("Git could not check out the old code in a temporary worktree")
        return self.root

    def __exit__(self, *_: object) -> None:
        remove = ("worktree", "remove", "--force", str(self.parent / "old"))
        if _git(self.top, *remove, timeout=120) is None:
            shutil.rmtree(self.parent, ignore_errors=True)  # a file was still open: drop the folder, then its record
            _git(self.top, *remove, timeout=120)
        shutil.rmtree(self.parent, ignore_errors=True)


def _environment(root: Path, old: Path) -> Dict[str, str]:
    """``PYTHONPATH`` that finds the old code before an editable install of the new code, and no
    Git variables of a hook: a check that runs ``git add`` would change the commit in progress."""
    env = clean_environment()
    entries = [str(old / "src")] if (old / "src").is_dir() else []
    entries.append(str(old))
    for entry in (env.get("PYTHONPATH") or "").split(os.pathsep):
        if entry:
            path = Path(entry) if os.path.isabs(entry) else root / entry
            try:
                entries.append(str(old / path.resolve().relative_to(root)))
            except ValueError:
                entries.append(entry)
    env["PYTHONPATH"] = os.pathsep.join(entries)
    return env


def _overlay(root: Path, old: Path, files: Sequence[str]) -> None:
    for name in files:
        source, target = root / name, old / name
        if source.is_symlink() or not source.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink() or target.exists():
            target.unlink()
        shutil.copy2(source, target)


def _fingerprint(root: Path, files: Sequence[str]) -> Dict[str, str]:
    hashes = verify.Files(root)
    return {name: hashes.hash(name) for name in files}


def still_holds(root: Path, contrast: Dict[str, Any]) -> bool:
    """The test files are the ones that were tried on the old code."""
    known = contrast.get("files") or {}
    return _fingerprint(root, sorted(known)) == known


# ---------------------------------------------------------------------- main

def choose(root: Path, record: TaskRecord, number: Optional[int]) -> Dict[str, Any]:
    """The recorded check to try on the old code. It must pass on the new code first."""
    checks = verify.select(root, record, [number] if number else (), everything=True)
    if len(checks) > 1:
        raise verify.VerifyError(f"{record.task_id} has {len(checks)} recorded checks; name one by its number "
                                 f"(`lliki task verify status {record.task_id}`)")
    check = checks[0]
    state = verify._judge(verify.Files(root.resolve()), check)[0]
    if state != "valid":
        raise verify.VerifyError(f"Check {check['number']} is {state}. It must pass on the new code first: "
                                 f"`lliki task verify rerun {record.task_id} {check['number']}`")
    return check


def run(root: Path, record: TaskRecord, check: Dict[str, Any], *, base_ref: Optional[str] = None) -> Dict[str, Any]:
    root = root.resolve()
    base = find_base(root, base_ref)
    changes = changed_files(root, base)
    tests = [item.path for item in changes if item.status != "deleted" and is_test(item.path)]
    if not tests:
        raise ChangeError(f"This change adds or edits no test file compared with {base.name}")
    if not any(not is_test(item.path) and not item.path.startswith("wiki/") for item in changes):
        raise ChangeError(f"This change edits only tests compared with {base.name}, so the old code is the same")
    command, kind = list(check["command"]), runner(check["command"])
    timeout = float(check.get("timeout") or verify.DEFAULT_TIMEOUT)
    states: Dict[str, str] = {}
    whole: Optional[str] = None
    reason = ""
    with OldCode(root, base) as old:
        folder = old / check.get("cwd", ".")
        env = _environment(root, old)

        def attempt(argv: Sequence[str]) -> Tuple[verify.Outcome, Set[str]]:
            outcome, seen = verify.execute_watched(argv, folder, root, timeout=timeout, env=env)
            return outcome, seen.read - verify._ignored(root, seen.read)

        control = None
        if kind is None:
            control = attempt(command)[0] if folder.is_dir() else None
        _overlay(root, old, tests)
        if not folder.is_dir():
            raise ChangeError(f"The old code has no folder {check.get('cwd')}")
        outcome, leaked = attempt(verbose(command, kind) if kind else command)
    new = new_tests(root, base, tests) if kind else []
    not_run = 0
    if leaked:
        reason = (f"the command read the new code ({sorted(leaked)[0]}), probably through an installed copy, "
                  "so the old code was not tested")
        states = {f"{file}::{test}": INCONCLUSIVE for file, test in new}
        whole = INCONCLUSIVE
    elif outcome.result == "timeout":
        reason = "the command timed out on the old code"
        states = {f"{file}::{test}": INCONCLUSIVE for file, test in new}
        whole = INCONCLUSIVE
    elif kind and new:
        states, not_run = _states(outcome.output, new, kind)
        if not states:
            reason, whole = "the command runs none of the new or changed tests", INCONCLUSIVE
    elif kind:
        reason = "no new or changed Python test function was found"
        whole = INCONCLUSIVE
    elif control is None or control.result != "passed":
        reason = "the command does not pass on the old code even without the new tests"
        whole = INCONCLUSIVE
    else:
        whole = PASSES if outcome.result == "passed" else FAILS
    counts = {state: sum(1 for item in states.values() if item == state) for state in (FAILS, PASSES, INCONCLUSIVE)}
    if whole is not None and not states:
        counts[whole] = 1
    result = {
        "base": base.commit[:12], "per_test": bool(states), "counts": counts, "not_run": not_run,
        "reason": reason, "files": _fingerprint(root, tests),
    }
    _store(root, record, check, result)
    return {
        "schema_version": verify.SCHEMA_VERSION, "ok": True, "command": "verify contrast", "task": record.task_id,
        "number": check["number"], "base": {"name": base.name, "commit": base.commit}, "per_test": result["per_test"],
        "counts": counts, "not_run": not_run, "tests": states, "reason": reason, "note": NOTE,
        "output_tail": verify.tail(outcome.output) if counts[INCONCLUSIVE] and not leaked else "", "warnings": [],
    }


def _store(root: Path, record: TaskRecord, check: Dict[str, Any], result: Dict[str, Any]) -> None:
    key = localstate.task_key(record.task_id)
    with localstate.lock_for(root, verify.VERIFY, key):
        checks = verify._load(root, record)
        for item in checks:
            if verify._same_check(item, check):
                item["contrast"] = result
        localstate.write(root, verify.VERIFY, key, {"task_id": record.task_id, "checks": checks}, locked=True)


def describe(contrast: Dict[str, Any]) -> str:
    counts = contrast["counts"]
    if contrast["per_test"]:
        total = sum(counts.values())
        text = f"{total} new or changed test{'s' if total != 1 else ''} on the old code: " \
               f"{counts[FAILS]} fail, {counts[PASSES]} pass, {counts[INCONCLUSIVE]} inconclusive"
    else:
        text = "the command with the new tests, on the old code: " + next(s for s in counts if counts[s])
    if contrast.get("not_run"):
        text += f"; {contrast['not_run']} more not run by this check"
    return text + (f" ({contrast['reason']})" if contrast["reason"] else "")
