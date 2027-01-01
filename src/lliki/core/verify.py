"""Recorded checks (DEC-058): what ran for a task, and whether it still counts.

``lliki task verify run TASK -- COMMAND`` runs one command and stores the exit
code, the commit and a hash of every repository file the result depends on.
``status`` compares those hashes with the files as they are now, so the next
agent can skip a check whose inputs did not change. ``rerun`` runs stored
commands again.

Which files count:

* a Python command is watched with an audit hook (:mod:`verifyhook`), which also
  follows child Python processes;
* ``--watch PATH`` adds files or directories, and says that they are enough;
* otherwise, and whenever a child process could not be followed or compiled code
  could open files unseen (DEC-063), every tracked or new file counts except
  ``wiki/tasks/`` (task bookkeeping).

Safety rules (tested in ``tests/test_verify.py``):

* only :func:`run`, :func:`rerun` and ``contrast`` (:mod:`contrast`) start a command. ``status``, ``doctor``,
  ``context``, the lifecycle commands and the hooks never do;
* commands run without a shell, with a timeout, and with standard input closed;
* records are private (Git common directory, DEC-031). Command output is shown
  but never stored. ``--shared`` adds one line, with the command, to the task file.

A result is ``passed`` when the exit code is 0 and the last ``unittest`` or ``pytest``
summary in the output, if any, reports no failure and at least one test
(:mod:`testoutput`, DEC-075). :func:`execute` decides it once; the rest reads the result.
A passed command with no such summary whose output says it was skipped gets the fixed
``skip_hint`` text; the result stays ``passed`` (TASK-151).

``--for N`` stores which acceptance criteria the author links the check to (:mod:`criteria`,
DEC-085). It is a statement of the author: no reader may say more than "linked by the author".

``valid`` means "this command passed and the files it watches are the same". It says
nothing about new files, installed packages, environment variables or services.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from . import change, criteria, localstate, patching, testoutput, verifyhook
from .evidence import normalize
from .fences import unclosed
from .fsutil import atomic_write, file_lock, read_regular_bytes, read_text_exact
from .gitinfo import _git, git_info, run_git
from .patching import TASK_CHECKS, append_block, detect_newline, locate_section, marker_pair, read_section
from .tasks import TaskFileError, TaskRecord, read_task, same_task, shown_id

SCHEMA_VERSION = 1
VERIFY = "verify"
DEFAULT_TIMEOUT = 900.0
TAIL_LINES = 30
TAIL_CHARS = 4000
UNSTABLE = "changed during the run"
MISSING = "missing"
# Children that read the repository's Git data, not the code under test.
_HARMLESS_CHILDREN = {"git"}
LOCKFILES = (
    "uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "requirements.txt", "package-lock.json",
    "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "Cargo.lock", "go.sum",
    "Gemfile.lock", "composer.lock",
)
_PYTHON = re.compile(r"^(python|pypy)[\d.]*w?t?(\.exe)?$", re.IGNORECASE)
SECTION_ID = TASK_CHECKS
PUBLISHED = 20  # how many of its own lines a check knows again; an older one stays until somebody deletes it
STATES = ("valid", "outdated", "failed")
SKIPPED = "skipped"
# The state of a linked check next to its criterion, the one that needs attention first.
LINK_WORDS = {"failed": "check failed", "outdated": "check outdated", SKIPPED: "check says skipped", "valid": "check valid",
              None: "no check"}
SCOPE_NOTE = "valid = passed, and the files it watches are unchanged; packages, environment and new files are not covered."
# What a reader says when a recorded-check file cannot be read. No path and no error text: a path
# carries the home folder's name, and `lliki context`, the export and `task show` are made to be
# shared (TASK-150). `task verify status` and the commands that write say the record is damaged.
UNREADABLE_SUMMARY = "cannot be read; `lliki task verify status` says why"
UNREADABLE_CHECKS = f"the recorded checks {UNREADABLE_SUMMARY}"


def unreadable_checks(ident: str) -> str:
    """The same for a place where the task is no longer the active one, so the command needs its id."""
    return UNREADABLE_CHECKS.replace("verify status", f"verify status {shlex.quote(ident)}")


class VerifyError(ValueError):
    """Invalid request; exit code 2."""


_KEY = re.compile(r"\A[0-9a-f]{64}\Z")
_ALL_SKIPPED_REASON = re.compile(r"\A(\d+) skipped\Z")


def breaks_markdown(text: str) -> bool:
    """Whether ``text`` could end a code span, a line or a managed block in a task file."""
    return any(token in text for token in ("<!--", "-->", "--!>", "`", "\n", "\r"))


def count_tests(output: str) -> Optional[int]:
    """Tests that ran, from the last summary line of unittest or pytest; ``None`` for other output."""
    summary = testoutput.read_summary(output)
    return summary.tests if summary else None


class Outcome(NamedTuple):
    result: str  # passed | failed | timeout | not-started
    exit_code: Optional[int]
    seconds: float
    output: str
    tests: Optional[int] = None
    reason: str = ""  # what the test summary adds: why exit code 0 is no pass, or that the tests were skipped
    skip_hint: str = ""  # fixed text when a passed output without a summary says it was skipped


# ------------------------------------------------------------------- running

def _kill(process: "subprocess.Popen[bytes]") -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=30)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        process.kill()
    except OSError:
        pass
    process.wait()


def execute(argv: Sequence[str], cwd: Path, *, timeout: float, env: Dict[str, str]) -> Tuple[Outcome, int]:
    """Run ``argv`` without a shell. Returns the outcome and the process id (0 when
    it did not start). A timeout or an interrupt also stops the child processes."""
    started = time.monotonic()
    program = shutil.which(argv[0], path=env.get("PATH")) if not os.path.dirname(argv[0]) else argv[0]
    options: Dict[str, Any] = {"start_new_session": True} if os.name != "nt" else {}
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(
                [program or argv[0], *argv[1:]], cwd=str(cwd), env=env,
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, **options,
            )
        except (OSError, ValueError) as exc:
            return Outcome("not-started", None, 0.0, str(exc)), 0
        try:
            code: Optional[int] = process.wait(timeout=timeout)
            result = "passed" if code == 0 else "failed"
        except subprocess.TimeoutExpired:
            _kill(process)
            code, result = None, "timeout"
        except BaseException:
            _kill(process)
            raise
        output.seek(0)
        text = output.read().decode("utf-8", errors="replace").replace("\r\n", "\n")
    summary = testoutput.read_summary(text)
    reason = ""
    hint = ""
    if summary and result == "passed":  # the only place where the output changes a result (DEC-075)
        result = "failed" if summary.problem else result
        reason = f"exit code 0, but {summary.problem}" if summary.problem else summary.note
    elif result == "passed" and summary is None:  # a warning only: no summary to read, result stays passed (TASK-151)
        hint = testoutput.skip_hint(text)
    seconds = round(time.monotonic() - started, 2)
    return Outcome(result, code, seconds, text, summary.tests if summary else None, reason, hint), process.pid


def tail(text: str) -> str:
    return "\n".join(text.rstrip("\n").split("\n")[-TAIL_LINES:])[-TAIL_CHARS:]


def _is_python(argv: Sequence[str], env: Dict[str, str], cwd: Path) -> bool:
    """A Python interpreter, or a script that starts with one (``pytest``)."""
    if _PYTHON.match(os.path.basename(argv[0])):
        return True
    found = shutil.which(argv[0], path=env.get("PATH")) if not os.path.dirname(argv[0]) else str(cwd / argv[0])
    try:
        with open(found or argv[0], "rb") as handle:
            head = handle.read(400).split(b"\n")
    except OSError:
        return False
    if not head[0].startswith(b"#!"):
        return False
    # pip writes a two-line form when the interpreter path is long: '''exec' "/path/python"
    return b"python" in head[0] or (len(head) > 1 and head[1].startswith(b"'''exec'") and b"python" in head[1])


# --------------------------------------------------------------------- files

def _blob(path: Path) -> str:
    """Hash of the file's bytes (Git's blob form), or ``missing``."""
    try:
        data = read_regular_bytes(path)
    except OSError:
        return MISSING
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def submodule(root: Path, name: str) -> Optional[str]:
    """The commit that Git stores for a submodule: the one checked out, or without a checkout the one in the index."""
    if not (root / name).is_dir():
        return None
    if os.path.lexists(root / name / ".git"):
        return _git(root / name, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    entry = (_git(root, "ls-files", "-z", "--stage", "--", f":(literal){name}") or "").split(" ")
    return entry[1] if entry[0] == "160000" and len(entry) > 2 else None


class Files:
    """File hashes of one checkout, computed at most once per command."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._hashes: Dict[str, str] = {}
        self._all: Optional[str] = None
        self._stored: Dict[str, str] = {}

    def hash(self, relative: str) -> str:
        if relative not in self._hashes:
            self._hashes[relative] = submodule(self.root, relative) or _blob(self.root / relative)
        return self._hashes[relative]

    def listed(self, *under: str) -> List[str]:
        """Tracked and new (not ignored) files, relative to the root, optionally below ``under``."""
        output = _git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *under)
        if output is None:
            raise VerifyError("Git cannot list this repository's files; name the files to watch with --watch PATH")
        return sorted({name for name in output.split("\0") if name})

    def everything(self) -> str:
        """One fingerprint of every listed file except ``wiki/tasks/``. Unchanged files
        come from Git's index, so a large repository is not read again."""
        if self._all is None:
            staged = _git(self.root, "ls-files", "-z", "--stage", "--", ".")
            touched = _git(self.root, "ls-files", "-z", "--modified", "--others", "--exclude-standard", "--", ".")
            if staged is None or touched is None:
                raise VerifyError("Git cannot list this repository's files; name the files to watch with --watch PATH")
            names: Dict[str, str] = {}
            for line in staged.split("\0"):
                if line:
                    meta, name = line.split("\t", 1)
                    names[name] = meta.split()[1]
            names.update(self._as_git_stores({name for name in touched.split("\0") if name}))
            digest = hashlib.sha256()
            for name in sorted(names):
                if not name.startswith("wiki/tasks/") and names[name] != MISSING:
                    digest.update(f"{name}\0{names[name]}\n".encode("utf-8", "surrogateescape"))
            self._stored = names
            self._all = digest.hexdigest()
        return self._all

    def differs_from(self, before: "Files", name: str) -> bool:
        """``name`` is not what it was when ``before`` took its fingerprint of everything."""
        return before._stored.get(name, MISSING) != self._as_git_stores({name})[name]

    def _as_git_stores(self, names: Set[str]) -> Dict[str, str]:
        """Hashes Git would store for changed files, so committing them changes nothing here."""
        found: Dict[str, str] = {}
        plain: List[str] = []
        for name in sorted(names):
            path = self.root / name
            if path.is_symlink():
                target = os.fsencode(os.readlink(path))
                found[name] = hashlib.sha1(b"blob %d\0" % len(target) + target).hexdigest()
            elif path.is_file() and "\n" not in name:
                plain.append(name)
            else:
                found[name] = submodule(self.root, name) or _blob(path)
        if plain:
            completed = run_git(self.root, "hash-object", "--stdin-paths", timeout=60,
                                input="\n".join(plain).encode("utf-8", "surrogateescape"))
            hashes = completed.stdout.decode("ascii", "replace").split() if completed is not None else []
            for index, name in enumerate(plain):
                found[name] = hashes[index] if len(hashes) == len(plain) else _blob(self.root / name)
        return found


class Seen(NamedTuple):
    complete: bool  # every file the command read is in ``read``
    read: Set[str]
    written: Set[str]
    reason: str  # why the list is not complete


def _changed_since(path: Path, moment: float) -> bool:
    try:
        return path.stat().st_mtime > moment
    except OSError:
        return False


def _read_reports(folder: Path, root: Path, pid: int, python: bool, started: float) -> Seen:
    read: Set[str] = set()
    written: Set[str] = set()
    children: Set[str] = set()
    compiled: Set[str] = set()
    top = False
    bases = {os.path.normcase(str(root)): root, os.path.normcase(os.path.realpath(root)): root}
    for report in sorted(folder.iterdir()):
        for line in report.read_bytes().decode("utf-8", "surrogatepass").splitlines():
            kind, value, process, parent = json.loads(line)
            if kind == "p":
                top = top or pid in (process, parent)
            elif kind == "c":
                children.add(value)
            elif kind == "x":
                compiled.add(value)
            else:
                for path in {value, os.path.normcase(os.path.realpath(value))}:
                    for base in bases:
                        if path.startswith(base + os.sep):
                            relative = path[len(base) + 1:].replace(os.sep, "/")
                            (written if kind == "w" else read).add(relative)
                            if kind == "d" and _changed_since(root / relative, started):
                                written.add(relative)  # a database: SQLite does not report writes
                            break
    unseen = sorted(children - _HARMLESS_CHILDREN)
    if not python or not top:
        return Seen(False, read, written, "the command is not a Python program that lliki can watch")
    if unseen:
        return Seen(False, read, written, "it started " + ", ".join(unseen[:3]) + ", which lliki cannot watch")
    if compiled:
        return Seen(False, read, written, "it loaded " + ", ".join(sorted(compiled)[:3]) + ", compiled code that can open "
                    "files lliki does not see")
    return Seen(True, read, written, "")


def _ignored(root: Path, names: Iterable[str]) -> Set[str]:
    """The subset Git ignores (caches, virtual environments, build output)."""
    names = sorted(names)
    if not names or git_info(root) is None:
        return set()
    completed = run_git(root, "check-ignore", "-z", "--stdin", timeout=30,
                        input="\0".join(names).encode("utf-8", "surrogateescape"))
    if completed is None:
        return set()
    return {name for name in completed.stdout.decode("utf-8", "surrogateescape").split("\0") if name}


def _drop_ambiguous_caches(files: Files, prefix: Optional[str]) -> None:
    """Delete Python cache files that hide an edit. Python compares only the source's
    size and its time in whole seconds, so after a quick same-size edit it would run
    the old code, and the check would pass for code that no longer exists."""
    folders: Dict[Path, List[os.DirEntry]] = {}
    for name in files.listed("."):
        if not name.endswith(".py"):
            continue
        source = files.root / name
        cache = Path(os.path.abspath(prefix) + str(source.parent)) if prefix and os.name != "nt" \
            else source.parent / "__pycache__"
        if cache not in folders:
            try:
                with os.scandir(cache) as entries:
                    folders[cache] = [entry for entry in entries if entry.name.endswith(".pyc")]
            except OSError:
                folders[cache] = []
        for entry in folders[cache]:
            if entry.name.split(".", 1)[0] != source.stem:
                continue
            try:
                edited, compiled = source.stat().st_mtime_ns, os.stat(entry.path).st_mtime_ns
                if compiled <= edited and compiled // 10**9 == edited // 10**9:
                    os.unlink(entry.path)
            except OSError:
                continue


def _expand(files: Files, watch: Sequence[str]) -> Set[str]:
    found: Set[str] = set()
    for name in watch:
        if (files.root / name).is_dir():
            found.update(files.listed(name))
        else:
            found.add(name)
    return found


# ---------------------------------------------------------------- the record

_STAMP = "%Y-%m-%dT%H:%M:%SZ"


def stamp(moment: Optional[str] = None, shift: float = 0.0) -> str:
    """A time as every record has it, in whole seconds: now, or ``moment`` and ``shift`` seconds.
    Empty when ``moment`` is no time."""
    try:
        when = datetime.now(timezone.utc) if moment is None else datetime.strptime(moment, _STAMP)
        return (when + timedelta(seconds=shift)).strftime(_STAMP)
    except (ValueError, OverflowError):
        return ""


def moment(value: Any) -> bool:
    """Whether ``value`` is a time as :func:`stamp` writes it, with a date that exists. The only reader of
    the times in both stores: text that merely sorts after another time proves nothing."""
    try:
        return isinstance(value, str) and datetime.strptime(value, _STAMP).strftime(_STAMP) == value
    except ValueError:
        return False


def _has_validation(text: str) -> bool:
    from .lifecycle import _has_validation as has_validation

    return has_validation(text)


def _text(value: Any) -> bool:
    return isinstance(value, str)


def _number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float))


def _duration(value: Any) -> bool:
    return _number(value) and 0 <= value < 1e9  # a negative one would move the start of the run behind its end


def _whole(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int)


def _place(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(value.get(key), str) for key in ("id", "name"))


def _flag(value: Any) -> bool:
    return isinstance(value, bool)


def _count(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 1


def _command(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(part, str) for part in value)


def _paths(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(part, str) for part in value)


def _hashes(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(name, str) and isinstance(digest, str)
                                           for name, digest in value.items())


def _run_id(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{16}", value) is not None


def _line_id(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{8}", value) is not None


def _prints(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(map(_run_id, value))


def _keys(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(part, str) and _KEY.match(part) for part in value)


def _object(value: Any) -> bool:
    return isinstance(value, dict)


def _may_be(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
    """A value that may be ``None`` (a fact a valid record can lack, such as the commit without Git)."""
    return lambda value: value is None or check(value)


_CONTRAST_STATES = ("fails", "passes", "inconclusive")


def _contrast_counts(value: Any) -> bool:
    return (isinstance(value, dict) and set(value) == set(_CONTRAST_STATES)
            and all(isinstance(count, int) and not isinstance(count, bool) and count >= 0
                    for count in value.values()))


# One list for each object (a check, a contrast record) of every field that a reader uses, with
# the way its value is checked and whether 1.3.0, the first version that wrote records, always
# wrote it: no reader adds a check of its own (TASK-150). A field that only newer versions write
# is optional, so the records of 1.3.0 and of the earlier development states of 1.4.0 (called older
# below) stay readable: `reason`, `skip_hint`, `worktree`, where the check ran, `run`, see
# :func:`result_id`, `order`, which only says
# what to show as the last failure, `passed_later`, when the same command passed outside this record (DEC-082), and
# `pass_reported`, when somebody said so without the order. `contrast` is there only after `verify
# contrast`, and `criteria`, the keys of the linked criteria, only after `verify run --for`. All of them came with 1.4.0.
# `share`: the author gave `--shared`; `shared`: the line was written (in older records it means the first).
# `line` is the id of the lines that `--shared` wrote for this check (DEC-086), a random number, and
# `published` has the fingerprints of their whole text, the last one at the end.
_CHECK_FIELDS: Tuple[Tuple[str, Callable[[Any], bool], bool], ...] = (
    ("number", _count, True),
    ("command", _command, True),
    ("cwd", _text, True),
    ("result", _text, True),
    ("exit_code", _may_be(_whole), True),
    ("seconds", _duration, True),
    ("timeout", _number, True),
    ("commit", _may_be(_text), True),
    ("uncommitted", _flag, True),
    ("recorded", moment, True),
    ("files", _hashes, True),
    ("watch", _paths, True),
    ("everything", _may_be(_text), True),  # the fingerprint of all files, or the unstable mark
    ("tests", _may_be(_whole), True),
    ("shared", _flag, True),
    ("share", _flag, False),
    ("reason", _may_be(_text), False),
    ("skip_hint", _may_be(_text), False),
    ("worktree", _place, False),
    ("run", _run_id, False),
    ("order", _count, False),
    ("passed_later", _may_be(moment), False),
    ("pass_reported", _may_be(moment), False),
    ("contrast", _object, False),
    ("criteria", _keys, False),
    ("line", _line_id, False),
    ("published", _prints, False),
)
_CONTRAST_FIELDS: Tuple[Tuple[str, Callable[[Any], bool], bool], ...] = (
    ("base", _text, True),
    ("per_test", _flag, True),
    ("counts", _contrast_counts, True),
    ("not_run", _whole, True),
    ("reason", _text, True),
    ("files", _hashes, True),
)


def result_id(item: Dict[str, Any]) -> str:
    """The identity of a stored result, a check or a capture. Each result has its own random one, also when the same command
    fails again. Only a failure that a run saw here when it began can be over when that run passes: no time and no
    number says so, because clocks differ and a record can be restored. An older result has none: its content."""
    content = {key: value for key, value in item.items() if key != "pass_reported"}
    return item.get("run") or "older " + hashlib.sha256(json.dumps(content, sort_keys=True).encode("utf-8", "surrogatepass")).hexdigest()


def new_result_id() -> str:
    return secrets.token_hex(8)


def _invalid_field(fields: Sequence[Tuple[str, Callable[[Any], bool], bool]],
                   item: Dict[str, Any]) -> Optional[str]:
    """The first required field that ``item`` left out, or the first field of the wrong type."""
    for field, valid, required in fields:
        if field not in item:
            if required:
                return f"it has no {field}"
            continue
        if not valid(item[field]):
            return f"its {field} has the wrong type"
    return None


def _load(root: Path, record: TaskRecord) -> List[Dict[str, Any]]:
    return _load_id(root, record.task_id)


def _load_id(root: Path, ident: str) -> List[Dict[str, Any]]:
    """The stored checks of the task ``ident``; ValueError when the record is damaged.

    One validator, driven by the field lists above, checks every field that a reader uses. A
    damaged record is never dropped silently and never crashes a reader: every reader either
    says that the checks cannot be read or gives a clean error, and nothing overwrites the file.
    The message names no path, which would carry the home folder's name; it names the record's
    place with :func:`localstate.describe_location` instead."""
    key = localstate.task_key(ident)

    def damaged(what: str) -> VerifyError:
        return VerifyError(f"the recorded checks of {ident} are damaged ({what}); "
                           f"the file is in {localstate.describe_location(root)}")

    try:
        data = localstate.read(root, VERIFY, key)
    except localstate.Unavailable as exc:
        raise VerifyError(f"the recorded checks of {ident} cannot be read: {exc}") from None
    except (OSError, ValueError):
        raise damaged("the file cannot be read as JSON") from None
    if data is None:
        return []
    task_id = data.get("task_id")
    if task_id != ident:
        raise damaged("the file names another task" if task_id else "the file does not name this task")
    if "checks" not in data:
        raise damaged("the file has no checks list")
    raw = data["checks"]
    if not isinstance(raw, list):
        raise damaged("checks is not a list")
    checks: List[Dict[str, Any]] = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise damaged(f"check {index} is not an object")
        label = f"check {item['number']}" if _count(item.get("number")) else f"check {index}"
        problem = _invalid_field(_CHECK_FIELDS, item)
        if problem:
            raise damaged(f"{label}: {problem}")
        if "contrast" in item:
            problem = _invalid_field(_CONTRAST_FIELDS, item["contrast"])
            if problem:
                raise damaged(f"{label} contrast: {problem}")
        if item.get("passed_later") and item["result"] == "passed":
            raise damaged(f"{label}: it passed and has a later pass")
        if item.get("line") and any(item["line"] == other.get("line") for other in checks):
            raise damaged(f"{label} has the line of another check")
        if any(item["number"] == other["number"] for other in checks):  # `forget` and `rerun` choose by number
            raise damaged(f"{label} is there twice")
        checks.append(item)
    return checks


def _save(root: Path, ident: str, checks: List[Dict[str, Any]]) -> None:
    """Store ``checks`` as the record of the task; the caller holds the lock."""
    localstate.write(root, VERIFY, localstate.task_key(ident), {"task_id": ident, "checks": checks}, locked=True)


def _same_check(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return a["command"] == b["command"] and a.get("cwd") == b.get("cwd")


def _store(root: Path, record: TaskRecord, check: Dict[str, Any], seen: FrozenSet[str]) -> Dict[str, Any]:
    """Add ``check``, or replace the record of the same command. Its number never changes. Returns what is
    stored now. ``seen``: the failures that were there when this run began. Another one stays when this run
    passed: nobody knows whether the pass saw the same code."""
    with localstate.lock_for(root, VERIFY, localstate.task_key(record.task_id)):
        checks = _load(root, record)
        old = next((item for item in checks if _same_check(item, check)), None)
        if old and old["result"] != "passed" and check["result"] == "passed" and result_id(old) not in seen:
            if check.get("criteria") and check["criteria"] != old.get("criteria"):
                old["criteria"] = check["criteria"]  # the author's link is about the command, not about this run
                _save(root, record.task_id, checks)
            return old
        check["number"] = old["number"] if old else max((item["number"] for item in checks), default=0) + 1
        check["run"] = new_result_id()
        check["order"] = max((item.get("order", 0) for item in checks), default=0) + 1
        if old and old.get("contrast") and "contrast" not in check:
            check["contrast"] = old["contrast"]  # it stands or falls with the test files, not with this run
        if old and old.get("criteria") and "criteria" not in check:
            check["criteria"] = old["criteria"]  # a statement about the command; only a new --for replaces it
        ident = (old or {}).get("line")  # its lines stay its own after a run that is not shared
        while _wants_line(check) and (ident is None or any(item.get("line") == ident for item in checks if item is not old)):
            ident = secrets.token_hex(4)
        if ident:
            check["line"] = ident
        if old and old.get("published"):
            check["published"] = old["published"]
        _save(root, record.task_id, sorted([item for item in checks if item is not old] + [check], key=lambda item: item["number"]))
    return check


def failures(root: Path) -> FrozenSet[str]:
    """:func:`result_id` of every failed check of the clone. A damaged record gives none, so no pass changes it."""
    found: Set[str] = set()
    try:
        for key in localstate.keys(root, VERIFY):
            try:
                owner = str((localstate.read(root, VERIFY, key) or {}).get("task_id"))
                found |= {result_id(check) for check in _load_id(root, owner) if check["result"] != "passed"}
            except (OSError, ValueError):
                continue
    except (OSError, localstate.Unavailable):
        pass
    return frozenset(found)


def note_pass(root: Path, same: Callable[[Dict[str, Any]], bool], task_id: Optional[str], now: str, seen: Optional[FrozenSet[str]]) -> None:
    """A command passed here in the task ``task_id``: say so in each failed check that is the
    ``same`` command, belongs to that task or ran in this worktree, and was there when this run began
    (``seen``, see :func:`capture.seen`). ``None``: somebody reports the pass, and nobody knows which was first. The check
    stays failed, because nothing was hashed; only the last failed command of the view reads the mark."""
    from . import capture

    here = capture.worktree_id(root)
    mark = "pass_reported" if seen is None else "passed_later"

    def hit(check: Dict[str, Any], owner: str) -> bool:
        return (check["result"] != "passed" and not check.get(mark) and (seen is None or result_id(check) in seen) and same(check)
                and (owner == task_id or (check.get("worktree") or {}).get("id") == here))

    try:
        keys = localstate.keys(root, VERIFY)
    except (OSError, localstate.Unavailable):
        return  # without a mark the failures stay visible, and every reader says that it cannot read them
    for key in keys:
        try:
            owner = str((localstate.read(root, VERIFY, key) or {}).get("task_id"))
            if localstate.task_key(owner) != key or not any(hit(check, owner) for check in _load_id(root, owner)):
                continue
            with localstate.lock_for(root, VERIFY, key):
                checks = _load_id(root, owner)
                for check in checks:
                    if hit(check, owner):
                        check[mark] = now
                _save(root, owner, checks)
        except (OSError, ValueError):
            continue  # a damaged record: its readers say so


def command_text(command: Sequence[str]) -> str:
    return " ".join(shlex.quote(part) for part in command)


def _judge(files: Files, check: Dict[str, Any]) -> Tuple[str, List[str]]:
    """``(state, changed files)`` for a stored check, against the files as they are now."""
    changed = sorted(name for name, known in (check.get("files") or {}).items() if files.hash(name) != known)
    known_names = set(check.get("files") or {})
    changed += sorted(name for name in _expand(files, check.get("watch") or []) if name not in known_names)
    if check.get("everything") and files.everything() != check["everything"]:
        changed.append("(any tracked or new file)")
    if check.get("result") != "passed":
        return "failed", changed
    return ("outdated" if changed else "valid"), changed


def _public(check: Dict[str, Any], state: str, changed: List[str], wanted: Sequence[criteria.Criterion],
            shared: bool) -> Dict[str, Any]:
    """``shared``: the line of this result was written, and the task file still has it."""
    numbers, lost = criteria.resolve(wanted, check.get("criteria"))
    data = {
        "number": check["number"],
        "state": state,
        "command": check["command"],
        "command_text": command_text(check["command"]),
        "cwd": check.get("cwd", "."),
        "result": check["result"],
        "exit_code": check["exit_code"],
        "seconds": check["seconds"],
        "commit": check["commit"],
        "uncommitted": check["uncommitted"],
        "recorded": check["recorded"],
        "watched": "every file" if check.get("everything") else len(check.get("files") or {}),
        "changed": changed,
        "tests": check.get("tests"),
        "reason": check.get("reason"),
        "skip_hint": check.get("skip_hint"),
        "shared": shared,
        "share": _wants_line(check),
        "criteria": numbers,
        "criteria_lost": lost,
    }
    if check.get("contrast"):
        data["contrast"] = check["contrast"]
    return data


def _wants_line(check: Dict[str, Any]) -> bool:
    """Whether the author gave ``--shared``, also when the line could not be written. In older records ``shared`` says that."""
    return bool(check.get("share", check.get("shared")))


def has_lines(text: str) -> bool:
    """Whether the task file ``text`` has a check line that can be read."""
    return any(map(_readable, _section_lines(text)))


def _in_file(check: Dict[str, Any], lines: Iterable[str]) -> bool:
    """Whether the task file with these ``lines`` has the one of the last result of ``check``. The flag says that
    a line was written for this result, and not only for an earlier one."""
    return bool(check.get("shared")) and any(belongs(line, check) for line in lines)


def shareable(check: Dict[str, Any]) -> Dict[str, Any]:
    """A check of :func:`status` for output that others may see. ``task verify status``, ``run`` and ``rerun``
    print the command as it runs: who starts it again with ``--yes`` reads it there."""
    from . import capture

    return {**check, "command": capture.shown_words(check["command"]), "command_text": capture.shown(check["command"])}


def in_folder(cwd: Optional[str]) -> str:
    """`` (in wiki)``, or nothing for the project folder."""
    return "" if cwd in (None, ".") else f" (in {cwd})"


def execute_watched(command: Sequence[str], folder: Path, root: Path, *, timeout: float,
                    env: Optional[Dict[str, str]] = None, caches: Optional[Files] = None) -> Tuple[Outcome, Seen]:
    """Run ``command`` in ``folder`` and report which files below ``root`` it opened."""
    env = dict(os.environ if env is None else env)
    hook_dir = os.path.realpath(tempfile.mkdtemp(prefix="lliki-verify-"))
    try:
        (Path(hook_dir) / "reports").mkdir()
        roots = sorted({os.path.normcase(str(root)) + os.sep, os.path.normcase(os.path.realpath(root)) + os.sep})
        (Path(hook_dir) / "sitecustomize.py").write_text(verifyhook.source(hook_dir, roots), encoding="utf-8")
        python = _is_python(command, env, folder)
        if python:
            if caches is not None:
                _drop_ambiguous_caches(caches, env.get("PYTHONPYCACHEPREFIX"))
            env["PYTHONPATH"] = hook_dir + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        started = time.time()
        outcome, pid = execute(command, folder, timeout=timeout, env=env)
        if outcome.result == "not-started":
            raise VerifyError(f"Cannot start {command[0]!r}: {outcome.output}")
        return outcome, _read_reports(Path(hook_dir) / "reports", root, pid, python, started)
    finally:
        shutil.rmtree(hook_dir, ignore_errors=True)


def run(root: Path, record: TaskRecord, command: Sequence[str], *, watch: Sequence[str] = (),
        timeout: float = DEFAULT_TIMEOUT, cwd: Optional[str] = None, shared: bool = False,
        linked: Sequence[int] = ()) -> Dict[str, Any]:
    """Run ``command`` and store the result for ``record``. ``linked``: the numbers of the criteria the
    author links it to; without one a command that is recorded already keeps its links."""
    from . import capture

    command = [str(part) for part in command]
    if not command or not command[0].strip():
        raise VerifyError("Give the command after --, e.g. lliki task verify run TASK-042 -- python -m unittest")
    if any("\0" in part for part in command):
        raise VerifyError("The command contains a NUL character")
    if shared and breaks_markdown(command_text(command) + str(cwd or "")):
        raise VerifyError("This command cannot be written to the task file (it contains a line break, a backtick or "
                          "a comment marker). Run it without --shared")
    if not timeout > 0:
        raise VerifyError("--timeout must be a positive number of seconds")
    root = root.resolve()
    _load(root, record)  # a damaged record stops here, before the command runs or anything is written
    try:
        text = read_task(record)[1]  # a file that is not this task stops here, like a damaged record
        try:
            keys = criteria.choose(criteria.read(text), linked, record.task_id) if linked else []
        except ValueError as exc:
            hidden = criteria.problem(text)
            raise VerifyError(f"{exc}; {hidden}" if hidden and criteria.read(text) else hidden or str(exc)) from None
    except TaskFileError as exc:
        raise VerifyError(str(exc)) from None
    folder = root if cwd in (None, "", ".") else root / normalize(root, str(cwd), must_exist=True)
    watch = sorted({normalize(root, item, must_exist=True) for item in watch})
    before_files = Files(root)
    before = {name: before_files.hash(name) for name in _expand(before_files, watch)}
    before_all = before_files.everything() if git_info(root) is not None else None
    if before_all is None and not watch:
        raise VerifyError("Without a Git repository, name the files to watch with --watch PATH")

    known = capture.seen(root)  # what is there now; only that can be over when this run passes
    try:
        there = frozenset(_section_lines(read_text_exact(record.path))) if shared else frozenset()
    except ValueError:  # :func:`_share` says so
        there = frozenset()
    wall = time.time()
    caches = before_files if before_all is not None else None
    outcome, seen = execute_watched(command, folder, root, timeout=timeout, caches=caches)

    after = Files(root)
    if os.name == "nt":  # reported paths are lower case there; use the names Git knows
        spelled = {os.path.normcase(name).replace(os.sep, "/"): name for name in after.listed(".")} \
            if git_info(root) is not None else {}
        seen = seen._replace(read={spelled.get(name, name) for name in seen.read},
                             written={spelled.get(name, name) for name in seen.written})
    # Files the command itself wrote are its output, not its input. A tracked one still counts.
    tracked = set((_git(root, "ls-files", "-z") or "").split("\0"))
    names = {name for name in seen.read if name not in seen.written or name in tracked}
    names |= {name for name in LOCKFILES if (root / name).is_file()}
    names -= _ignored(root, names)
    names = {name for name in names if not (root / name).is_dir()}
    hashes: Dict[str, str] = {}
    unstable: List[str] = []
    for name in sorted(names | set(before) | _expand(after, watch)):
        hashes[name] = after.hash(name)
        if name in before:
            moved = before[name] != hashes[name]
        elif name in seen.written:  # read, then rewritten: the check saw the content from before
            moved = before_all is not None and name in seen.read and after.differs_from(before_files, name)
        else:
            moved = _changed_since(root / name, wall)
        if moved:
            hashes[name] = UNSTABLE
            unstable.append(name)
    everything = None
    if not seen.complete and not watch:
        everything = after.everything()
        if everything != before_all:
            everything = UNSTABLE
            unstable.append("(a tracked or new file)")
    ran = {
        "command": command,
        "cwd": folder.relative_to(root).as_posix(),
        "result": outcome.result,
        "exit_code": outcome.exit_code,
        "seconds": outcome.seconds,
        "timeout": timeout,
        "commit": _git(root, "rev-parse", "--short=12", "HEAD"),
        "uncommitted": change.uncommitted(root),
        "recorded": stamp(),
        "files": hashes,
        "watch": watch,
        "everything": everything,
        "tests": outcome.tests,
        "reason": outcome.reason or None,
        "skip_hint": outcome.skip_hint or None,
        "shared": False,  # until the line is written
        **({"share": True} if shared else {}),
        "worktree": {"id": capture.worktree_id(root), "name": capture.label(root)},
        **({"criteria": keys} if keys else {}),
    }
    check = _store(root, record, ran, known)
    kept = check is not ran
    warnings: List[str] = []
    if kept:
        warnings.append("this run passed, but the same check failed while it ran, so the record stays failed: run it once more")
    if outcome.result == "passed":
        try:
            same = capture.check_identity(root, ran, create=True)
            capture.note_pass(root, same, record.task_id, ran["recorded"], known)
        except (OSError, ValueError) as exc:  # the check itself is recorded
            warnings.append(f"earlier captures of this command may still be listed as failing: {exc}")
    if everything:
        warnings.append(f"every tracked or new file is watched, because {seen.reason}; "
                        "use --watch PATH to name the files that matter")
    elif not seen.complete:
        warnings.append(f"only the files named with --watch and the ones seen are watched: {seen.reason}")
    if unstable:
        warnings.append(f"changed while the check ran, so the result does not count: {', '.join(unstable[:5])}")
    hidden = testoutput.hides_failure(command)
    if hidden:
        warnings.append(f"this shell command can hide a failure: {hidden}. Better give the test command itself after --, "
                        "without a shell")
    state, changed = _judge(after, check)
    # The command can have changed the task file. What the result says about the criteria comes from this one reading.
    wanted: List[criteria.Criterion] = []
    private = True
    written = present = False
    try:
        now, text = read_task(record)
        wanted, private, present = criteria.read(text), now.private, _in_file(check, _section_lines(text))
        hidden = criteria.problem(text) if check.get("criteria") else None
        if hidden:
            warnings.append(hidden)
        if shared and not kept:
            edited, unclear = _share(root, record, check, there)
            written = True
            warnings += [f"the line `{item}` in the task file was written for this check and edited since, so it stays: delete it by "
                         "hand when it is wrong" for item in edited]
            if unclear:
                warnings.append(f"the task file keeps {unclear} failed line(s) that look like this check, because it is not certain that "
                                "they are about it: when you know that they are, delete them by hand")
    except _Newer:
        warnings.append("another run of this check was recorded meanwhile, so no line was written for this one")
    except PrivateNow as exc:
        private = True
        warnings.append(f"{exc}, so no line was written to its file")
    except TaskFileError as exc:
        private = True
        warnings.append(f"{exc}, so no criterion is shown" + (" and no line was written to it" if shared else ""))
    except ValueError as exc:  # damaged markers, or a code block that is never closed
        warnings.append(f"no line was written to the task file: {exc}")
    public = _public(check, state, changed, wanted, written or present)
    return {
        "schema_version": SCHEMA_VERSION, "ok": outcome.result == "passed" and not kept, "command": "verify run",
        "task": record.task_id, "check": public, "shared": written,
        "linked": [{"number": item.number, "text": item.text} for item in wanted if keys and not private and item.number in public["criteria"]],
        "output_tail": "" if outcome.result == "passed" else tail(outcome.output), "warnings": warnings,
    }


class PrivateNow(TaskFileError):
    """The task is private, so its file gets no line that is meant to be shared."""


UNREADABLE = "a line that cannot be read"


class SharedLine(NamedTuple):
    """One line of the section with the recorded checks. An older line has the command as it ran, and no folder and no
    id (``None``). When its form is not known, ``command`` is the whole line and ``result`` is :data:`UNREADABLE`."""
    command: str
    result: str
    cwd: Optional[str]
    id: Optional[str]

    @property
    def passed(self) -> bool:
        return self.result.startswith("passed")


_PARTS = re.compile(r"- `([^`]+)`: (passed|failed|timeout|not-started)(?:, ([0-9]+) tests?)?(?: \(([^`()]+)\))?"
                    r" at `(no commit|[0-9a-f]{4,64})`( with uncommitted changes)? \(([0-9]{4}-[0-9]{2}-[0-9]{2})\)(?: in `([^`]+)`, id ([0-9a-f]{8}))?")
# What a line about a check still has when a part of it was edited: its id, a result, or the command and its colon.
_ABOUT_A_CHECK = re.compile(r"\bid[ \t]+([0-9a-f]{8})\b|\b(?:passed|failed|timeout|not-started)\b|`[ \t]*:|` \(\d{4}-\d", re.IGNORECASE)


class HiddenLines(ValueError):
    """The check lines of a task file stand in a code block that is never closed."""


def _line(command: str, check: Dict[str, Any], place: str = "") -> str:
    """The line as older versions wrote it, and since then ``place``, see :func:`_place_text`. Why a program did not start is the
    text of the system, which can hold a path: that stays here."""
    result = result_text(check if check["result"] != "not-started" else {**check, "reason": None})
    return (f"- `{command}`: {result} at `{check['commit'] or 'no commit'}`"
            f"{' with uncommitted changes' if check['uncommitted'] else ''} ({check['recorded'][:10]}){place}")


def _place_text(folder: str, ident: str) -> str:
    return f" in `{folder}`, id {ident}"


def _read_line(line: str) -> Optional[SharedLine]:
    """``None`` for text that is not about a check. A line can be read only when writing again what was read gives the
    same line, and when its remark is one that lliki writes for this result."""
    found = _PARTS.fullmatch(line)
    if found:
        command, result, tests, remark, commit, uncommitted, day, folder, ident = found.groups()
        check = {"result": result, "tests": None if tests is None else int(tests), "reason": remark, "uncommitted": uncommitted,
                 "commit": None if commit == "no commit" else commit, "recorded": f"{day}T00:00:00Z"}
        if (moment(check["recorded"]) and (remark is None or testoutput.is_remark(remark, result, tests is not None))
                and _line(command, check, _place_text(folder, ident) if ident else "") == line):
            return SharedLine(command, line[found.start(2):found.end(7) + 1], folder, ident)
    idents = [match.group(1) for match in _ABOUT_A_CHECK.finditer(line)]
    return SharedLine(line.strip(), UNREADABLE, None, next(filter(None, idents), None)) if idents else None


def _readable(line: str) -> bool:
    """Whether ``line`` is one that lliki writes."""
    item = _read_line(line)
    return item is not None and item.result != UNREADABLE


def _print(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _section_lines(text: str) -> List[str]:
    """What stands between the markers, never an error. When the markers are damaged: every line of the file that lliki
    wrote, and the other lines about a command as far as the section can be told, without code. A failure is said wherever
    it is now."""
    found = patching.regions(text)
    inside = [line.rstrip("\r") for line in (read_section(text, SECTION_ID) or "").split("\n")]
    if not (found.damage and any(mark.id == SECTION_ID for mark in found.markers)):
        return inside[1:-1]
    return [line.strip() for line, inside in patching.lines_outside_code(text, SECTION_ID)
            if _readable(line.strip()) or inside and line.strip().startswith("- `")]


def belongs(line: str, check: Dict[str, Any], *, ever: bool = False) -> bool:
    """Whether ``line`` of a task file is the one that this record published last for ``check``: its id and its
    whole text. With ``ever`` an earlier one counts too. Everything that asks whose line it is asks here; a line
    that somebody edited, or wrote in another clone, belongs to no check, even when it names the same command."""
    published = check.get("published")
    if published:
        return _print(line) in (published if ever else published[-1:])
    return bool(check["shared"]) and "share" not in check and line == _line(command_text(check["command"]), check)  # an older record


def shared_elsewhere(root: Path, record: TaskRecord, text: str) -> List[SharedLine]:
    """The check lines of the task file ``text``, without those that a check recorded here published last, with
    exactly this text. Every other line says something that this record does not know, also about the same command."""
    try:
        checks = _load(root, record)
    except (OSError, ValueError):
        checks = []
    if read_section(text, SECTION_ID) is None and re.search(rf"(?m)^{re.escape(marker_pair(SECTION_ID)[0])}", text):
        opened = unclosed(text.replace("\r\n", "\n"))
        if opened:
            raise HiddenLines(f"the code block opened in line {opened} is never closed")
    return [item for line, item in ((line, _read_line(line)) for line in _section_lines(text))
            if item is not None and not any(belongs(line, check) for check in checks)]


class _Newer(Exception):
    """The record has another run of this check by now."""


def _share(root: Path, record: TaskRecord, check: Dict[str, Any], there: FrozenSet[str]) -> Tuple[List[str], int]:
    """Write the line of ``check``: command, result, commit, date, folder and id, and no output. ``there``: the
    lines of the task file when its run began. It replaces

    - its own lines, with a text that this record published;
    - after a pass, the failed lines of the same command and folder that were there when the run began, from any
      clone. They do not go when the shown command can stand for another one.

    Every other byte of the section stays as it is: other lines, text, line ends and the order. The new line takes the
    place of the first one that goes. In a section that was moved in, the markers and the lines of lliki come back to the
    margin. Returns its own lines that somebody edited, and how many failed lines look
    like this check. ValueError, and nothing is written, when the markers are damaged."""
    from . import capture
    from .completion import section_level

    command, passed = capture.shown(check["command"]), check["result"] == "passed"
    new = _line(command, check, _place_text(check["cwd"], check["line"]))
    with file_lock(record.path), localstate.lock_for(root, VERIFY, localstate.task_key(record.task_id)):
        checks = _load(root, record)
        stored = next((item for item in checks if item.get("run") == check["run"]), None)
        if stored is None:
            raise _Newer
        edited, unclear = [], 0

        def goes(line: str) -> bool:
            nonlocal unclear
            item = _read_line(line)
            if item is None:
                return False
            own, same = item.id is not None and item.id == stored["line"], item.command in (command, command_text(check["command"]))
            if own and belongs(line, stored, ever=True) or item.cwd is None and same and item.passed:  # the second: an older line
                return True
            if own:
                edited.append(f"{capture.shown(item.command)}: {item.result}")
            elif passed and not item.passed and same and item.cwd in (None, check["cwd"]) \
                    and not any(belongs(line, other, ever=True) for other in checks if other is not stored):
                if item.cwd is not None and item.command == command and not capture.lossy(command) and line in there:
                    return True
                unclear += 1
            return False

        text = read_text_exact(record.path)
        patching.check(text, record.path.resolve().relative_to(root).as_posix())
        if same_task(record, text).private:  # read again under the lock: it can have changed since
            raise PrivateNow(f"{shown_id(record)} is private")
        span = locate_section(text, SECTION_ID)
        begin, end = marker_pair(SECTION_ID)
        if span is None:
            updated = append_block(text, "\n".join([begin, "#" * section_level(text) + " Recorded checks", "", new, end]))
        else:
            first, *lines, last = text[span[0]:span[1]].split("\n")
            # The lines of lliki come back to the margin with its markers; the text of a person stays where it is.
            read = (read_section(text, SECTION_ID) or "").split("\n")[1:-1]
            lines = [moved if _readable(moved.rstrip("\r")) else line for line, moved in zip(lines, read)]
            gone = {index for index, line in enumerate(lines) if goes(line.rstrip("\r"))}
            place = min(gone, default=len(lines))
            lines = [line for index, line in enumerate(lines) if index not in gone]
            lines.insert(place, new + detect_newline(text)[:-1])
            updated = text[:span[0]] + "\n".join([first.lstrip(" "), *lines, last.lstrip(" ")]) + text[span[1]:]
        if updated != text:
            atomic_write(record.path, updated)
        stored["published"] = [item for item in stored.get("published", ()) if item != _print(new)][-PUBLISHED + 1:] + [_print(new)]
        stored["shared"] = check["shared"] = True
        _save(root, record.task_id, checks)
    return edited, unclear


# ------------------------------------------------------------------- reading

def status(root: Path, record: TaskRecord, among: Optional[Iterable[str]] = None, *,
           text: Optional[str] = None) -> Dict[str, Any]:
    """The state of every recorded check. Runs nothing but read-only Git commands. ``text``: the task file,
    from a caller that shows more of it, so that both come from one reading.

    With ``among``, ``unwatched`` has those of these files that no valid check watched. A check that
    says it was skipped looked at nothing, so it does not count there."""
    from . import completion

    root = root.resolve()
    files = Files(root)
    stored = _load(root, record)
    if text is None:
        text = read_task(record)[1]
    wanted = criteria.read(text)
    lines = _section_lines(text)
    checks = [_public(check, *_judge(files, check), wanted, _in_file(check, lines)) for check in stored]
    counts = {state: sum(1 for check in checks if check["state"] == state) for state in STATES}
    unrecorded = not checks and _has_validation(text) and read_section(text, SECTION_ID) is None
    result = {
        "schema_version": SCHEMA_VERSION, "ok": True, "command": "verify status", "task": record.task_id,
        "counts": counts, "checks": checks, "unrecorded": unrecorded,
        "evidence": completion.moved_on(root, text), "note": SCOPE_NOTE,
        "warnings": [item for item in (patching.problem(text), criteria.problem(text)) if item],
        "criteria": criterion_rows(wanted, checks),
    }
    if among is not None:
        hold = [old for old, check in zip(stored, checks) if check["state"] == "valid" and not says_skipped(check)]
        seen = {name for old in hold for name in old["files"]}
        everything = any(old["everything"] for old in hold)
        result["unwatched"] = [name for name in among if name not in seen and not (everything and not name.startswith("wiki/tasks/"))]
    return result


def criterion_rows(wanted: Sequence[criteria.Criterion], checks: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One entry for each criterion, without its text: the numbers of its linked checks and the state
    that needs attention first. A passed check that says it was skipped is ``skipped``, not ``valid``."""
    found: Dict[int, List[Tuple[int, int]]] = {}
    order = [state for state in LINK_WORDS if state]
    for check in checks:
        state = SKIPPED if check["state"] == "valid" and says_skipped(check) else check["state"]
        for number in check["criteria"]:
            found.setdefault(number, []).append((order.index(state), check["number"]))
    return [{"number": item.number, "open": item.open, "checks": [number for _, number in found.get(item.number, [])],
             "state": order[min(found[item.number])[0]] if item.number in found else None} for item in wanted]


def links(checks: Sequence[Dict[str, Any]]) -> bool:
    """Whether the author linked any of these checks, also when the criterion changed since."""
    return any(check["criteria"] or check["criteria_lost"] for check in checks)


def lost_text(count: int) -> str:
    return (f"{count} link{'' if count == 1 else 's'} to a criterion {'is' if count == 1 else 'are'} gone, because its text "
            "changed, was removed or is there twice")


def has_records(root: Path, record: TaskRecord, text: str) -> bool:
    """A check is recorded on this machine, or ``text`` (the task file) holds a shared line.
    ValueError when the record cannot be read: it never answers "no check is recorded" for a
    record it could not read (TASK-150)."""
    if read_section(text, SECTION_ID) is not None or _section_lines(text):
        return True
    return bool(_load(root, record))


def summary_line(root: Path, record: TaskRecord) -> Optional[str]:
    """``"3 recorded checks: 2 valid, 1 outdated"``, with the number that say skipped when some
    do. ``None`` without records. Never raises: a record that cannot be read gets the fixed
    :data:`UNREADABLE_SUMMARY` text, without its path."""
    try:
        checks = status(root, record)["checks"]
    except (OSError, ValueError):
        return UNREADABLE_SUMMARY
    total = len(checks)
    if not total:
        return None
    counts = {state: sum(1 for check in checks if check["state"] == state) for state in STATES}
    line = f"{total} recorded check{'s' if total > 1 else ''}: " + ", ".join(
        f"{count} {state}" for state, count in counts.items() if count)
    hinted = sum(1 for check in checks if says_skipped(check))
    if hinted:
        line += f" ({skip_count_text(hinted)})"
    return line


def skip_text(check: Dict[str, Any]) -> str:
    """The fixed text when a passed check's output says checks were skipped or none ran, else
    ``""`` (TASK-151). Readers that show a check later use this or :func:`result_text`; they do
    not copy wording of their own. Older records have none."""
    return testoutput.SKIP_HINT if check.get("skip_hint") else ""


def all_tests_skipped(check: Dict[str, Any]) -> bool:
    """True when a passed check counted only skipped tests: unittest ``OK (skipped=N)`` and
    pytest ``N skipped`` store the reason ``"N skipped"`` covering every counted test. A run
    with some tests skipped out of more is not this (DEC-077: no false hints)."""
    if check.get("result") != "passed":
        return False
    match = _ALL_SKIPPED_REASON.match(str(check.get("reason") or ""))
    return bool(match) and int(match.group(1)) >= (check.get("tests") or 0)


def skip_note(check: Dict[str, Any]) -> str:
    """The fixed words of one check that says skipped, for a count line: the output's skip
    hint, or that every counted test was skipped. ``""`` otherwise."""
    if skip_text(check):
        return testoutput.SKIP_HINT
    return "every counted test was skipped" if all_tests_skipped(check) else ""


def says_skipped(check: Dict[str, Any]) -> bool:
    """What every count line counts as "says skipped": the fixed skip hint, or every counted
    test was skipped."""
    return bool(skip_note(check))


def skip_count_text(count: int) -> str:
    """``"1 says skipped"``: the short form used where a full result line does not fit."""
    return "1 says skipped" if count == 1 else f"{count} say skipped"


_SHARED_ALL_SKIPPED = re.compile(r"\Apassed[^()]*\(\d+ skipped\)")


def result_says_skipped(result: str) -> bool:
    """Whether the result text of a shared check line says checks were skipped: the fixed
    skip hint, or every counted test was skipped."""
    return testoutput.SKIP_HINT in result or bool(_SHARED_ALL_SKIPPED.match(result))


def result_text(check: Dict[str, Any]) -> str:
    """``"passed, 3 tests"``, with the reason or the skip hint in brackets when present."""
    count = check.get("tests")
    extra = "; ".join(part for part in (check.get("reason"), skip_text(check)) if part)
    return (check["result"] + ("" if count is None else f", {count} test{'' if count == 1 else 's'}")
            + (f" ({extra})" if extra else ""))


def format_check(check: Dict[str, Any]) -> str:
    where = in_folder(check["cwd"])
    commit = f"{check['commit'] or 'no commit'}{' + uncommitted changes' if check['uncommitted'] else ''}"
    detail = f"{result_text(check)}, {check['seconds']} s at {commit}"
    if check["changed"]:
        more = len(check["changed"]) - 3
        detail += "; changed since: " + ", ".join(check["changed"][:3]) + (f" and {more} more" if more > 0 else "")
    line = f"{check['number']}  {check['state']:<8}  {check['command_text']}{where}  [{detail}]"
    if check["criteria"]:
        line += (f"  linked by the author to criteri{'on' if len(check['criteria']) == 1 else 'a'} "
                 + ", ".join(str(number) for number in check["criteria"]))
    return line + (f"  ({lost_text(check['criteria_lost'])})" if check["criteria_lost"] else "")


def unlinked_line(data: Dict[str, Any]) -> Optional[str]:
    """For ``status``: which criteria have no linked check. ``None`` when the author linked nothing."""
    if not data["criteria"] or not links(data["checks"]):
        return None
    numbers = [str(item["number"]) for item in data["criteria"] if not item["checks"]]
    return f"Criteria without a linked check: {', '.join(numbers) or 'none'} (of {len(data['criteria'])}, counted from the top)"


def select(root: Path, record: TaskRecord, numbers: Sequence[int] = (), *, everything: bool = False) -> List[Dict[str, Any]]:
    """The stored checks ``rerun`` would run: the given numbers, all, or those that are not valid."""
    root = root.resolve()
    checks = _load(root, record)
    if not checks:
        raise VerifyError(f"{record.task_id} has no recorded checks on this machine")
    if numbers:
        known = {check["number"] for check in checks}
        wrong = [str(number) for number in numbers if number not in known]
        if wrong:
            raise VerifyError(f"{record.task_id} has no check {', '.join(wrong)}; see `lliki task verify status`")
        return [check for check in checks if check["number"] in set(numbers)]
    files = Files(root)
    return [check for check in checks if everything or _judge(files, check)[0] != "valid"]


def rerun(root: Path, record: TaskRecord, checks: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Run stored checks again, exactly as recorded. The caller has shown the commands and asked."""
    results = []
    for check in checks:
        results.append(run(root, record, check["command"], watch=check.get("watch") or (),
                           timeout=float(check.get("timeout") or DEFAULT_TIMEOUT), cwd=check.get("cwd"),
                           shared=_wants_line(check)))
    return {
        "schema_version": SCHEMA_VERSION, "ok": all(item["ok"] for item in results), "command": "verify rerun",
        "task": record.task_id, "results": results, "warnings": [],
    }


def forget(root: Path, record: TaskRecord, number: int) -> Dict[str, Any]:
    """Drop one record, for example a check that no longer exists."""
    key = localstate.task_key(record.task_id)
    with localstate.lock_for(root, VERIFY, key):
        checks = _load(root, record)
        kept = [check for check in checks if check["number"] != number]
        if len(kept) == len(checks):
            raise VerifyError(f"{record.task_id} has no check {number}; see `lliki task verify status`")
        _save(root, record.task_id, kept)
    return {"schema_version": SCHEMA_VERSION, "ok": True, "command": "verify forget", "task": record.task_id,
            "number": number, "warnings": []}
