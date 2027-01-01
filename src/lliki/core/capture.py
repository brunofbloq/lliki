"""Commands that failed, kept on this machine until they pass or become a known issue (DEC-064).

One JSON file per worktree in ``<git-common-dir>/lliki/capture/``. An entry is one
command in one folder: when it fails again the entry is updated, and when it passes
later the entry says so. The end of the output is stored with recognizable secrets
masked. Nothing here writes a tracked file; ``lliki issues new --from-capture`` does.

All worktrees of a clone see each other's files, labelled with the folder name of the
worktree, never its path (DEC-082). A pass counts for a failure of the same worktree or of
the same task, and also when the other one is a recorded check (:func:`note_pass`).
:func:`last_failed` joins both sources.

Commands are compared as they ran, not as they are shown: two that differ only in a masked part
are two commands. A capture keeps the masked text and, for such a command, a salted hash of the
whole one (:func:`identity`, DEC-086). :func:`masking.shown` is the one way to print a stored command.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import secrets
import shutil
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path, PurePath
from typing import Any, BinaryIO, Callable, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple, Union

from .. import JSON_SCHEMA_VERSION
from . import localstate, testoutput, verify
from .context import scratchpad_route
from .gitinfo import git_info, linked_worktrees
from .masking import MASK, cut, lossy, mask, masked, shown, shown_words  # noqa: F401  (also for the readers of a capture)
from .tasks import load_tasks, parse_frontmatter

KIND = "capture"
LIMIT = 50
COMMAND_CHARS = 2000
WINDOW = 65536
FAILING, PASSED = "failing", "passed later"
_ERROR_LINE = re.compile(r"error|exception|fail|fatal|panic|cannot|not found|undefined", re.IGNORECASE)

# Exit code 1 is an answer for these, and the others only look at something.
_ANSWERS = {"grep", "egrep", "fgrep", "rg", "diff", "cmp", "test", "[", "[[", "which", "pgrep", "false"}
_LOOKS = {"ls", "cat", "head", "tail", "find", "stat", "file", "cd", "wc", "man", "type", "command", "less", "tree"}


class CaptureError(ValueError):
    """Invalid request; exit code 2."""


class Ran(NamedTuple):
    exit_code: int
    output: str
    summary_failed: bool = False


# ----------------------------------------------------------------- which failures count

def _may_have_failed(command: str) -> List[List[str]]:
    """The words of each simple command in a shell line that may have produced its exit
    code: the last one, and those before it in an ``&&`` chain, which stops at a failure.
    Only the last command of a pipe counts. Groups and ``set -e`` or ``pipefail``: all of them."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    parts: List[List[str]] = [[]]
    joins: List[str] = []  # joins[i] stands between parts[i] and parts[i + 1]
    try:
        for word in lexer:
            if word and set(word) <= set(";|&()"):
                if parts[-1]:
                    parts.append([])
                    joins.append(word)
                elif joins:
                    joins[-1] += word
            elif parts[-1] or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
                parts[-1].append(word)
    except ValueError:  # an open quote: judge by what was read
        pass
    if not parts[-1]:
        parts.pop()
        joins = joins[:max(len(parts) - 1, 0)]
    if set(command) & set("()") or any(words[0] == "set" for words in parts):
        return parts
    found = parts[-1:]
    for index in range(len(joins) - 1, -1, -1):
        if joins[index] == "&&":
            found.append(parts[index])
        elif joins[index] not in ("|", "|&"):
            break
    return found


def _means_nothing(words: List[str], exit_code: int) -> bool:
    name = re.sub(r"\.exe$", "", PurePath(words[0]).name.lower())
    if name in _LOOKS or name == "lliki" or words[1:3] == ["-m", "lliki"]:
        return True
    return exit_code == 1 and (name in _ANSWERS or (name == "git" and bool(set(words[1:]) & {"grep", "diff"})))


def worth_keeping(command: str, exit_code: int) -> bool:
    """False for a failure that is an answer (``grep`` found nothing), a look at a
    missing file, an interrupt, or a ``lliki`` command, which reports its own result.
    When another command in the line may have failed instead, the failure is kept."""
    if exit_code in (130, 143, -2, -15):
        return False
    programs = _may_have_failed(command)
    return any(not _means_nothing(words, exit_code) for words in programs)


# ----------------------------------------------------------------- store

def _key(root: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(root.resolve())).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def exists(root: Path) -> bool:
    return localstate.present(localstate.state_path(root, KIND, _key(root)))


def _state(value: Any) -> bool:
    return value in (FAILING, PASSED)


def _hash(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def _list(value: Any) -> bool:
    return isinstance(value, list)


# Every key a reader uses. The first version that wrote captures wrote all of them. Since 1.5.0 there are
# the label ``worktree``, ``id``, see :func:`identity`, and ``began``, when a run that passed began.
_FILE: Tuple[Tuple[str, Callable[[Any], bool], bool], ...] = (
    ("captures", _list, True),
    ("next", verify._count, True),
    ("worktree", verify._text, False),
)
_FIELDS: Tuple[Tuple[str, Callable[[Any], bool], bool], ...] = (
    ("number", verify._count, True),
    ("command", verify._text, True),
    ("cwd", verify._text, True),
    ("state", _state, True),
    ("exit_code", verify._whole, True),
    ("first", verify.moment, True),
    ("last", verify.moment, True),
    ("passed", verify._may_be(verify.moment), True),
    ("count", verify._count, True),
    ("output", verify._text, True),
    ("task", verify._may_be(verify._text), True),
    ("id", _hash, False),
    ("began", verify.moment, False),
)


# 1.4.0 did not look at the order, so there a pass can have the second of the failure. It had no ``began``.
_ORDER = (("first", "last", True), ("last", "passed", True), ("last", "began", False), ("began", "passed", True))


def _read(root: Path, key: str) -> Dict[str, Any]:
    """The captures in the file ``key``. ValueError, without an absolute path, when it is damaged:
    that is never the same as "nothing failed"."""
    data = localstate.read(root, KIND, key)
    if data is None:
        return {"next": 1, "captures": [], "worktree": None}
    problem = verify._invalid_field(_FILE, data)
    numbers = set()
    for entry in data["captures"] if problem is None else ():
        problem = problem or _invalid_entry(entry)
        if problem is None:
            numbers.add(entry["number"])
    if problem is None and (len(numbers) < len(data["captures"]) or max(numbers, default=0) >= data["next"]):
        problem = "a number is there twice or would be given again"
    if problem:
        raise CaptureError(f"the captured commands are damaged ({problem}); the file is {localstate.shown(root, KIND, key)}")
    return {"next": data["next"], "captures": data["captures"], "worktree": _clean(data.get("worktree") or "") or None}


def _invalid_entry(entry: Any) -> Optional[str]:
    if not isinstance(entry, dict):
        return "an entry is not an object"
    problem = verify._invalid_field(_FIELDS, entry)
    if problem is None and entry["state"] == FAILING and entry["exit_code"] == 0:
        problem = "an entry is failing with exit code 0"
    if problem is None and (entry["state"] == PASSED) != (entry["passed"] is not None):
        problem = "the state of an entry does not fit the time when it passed"
    if problem is None:
        problem = verify.out_of_order(_ORDER, entry)
    return problem


def _load(root: Path) -> Dict[str, Any]:
    return _read(root, _key(root))


def _write(root: Path, key: str, data: Dict[str, Any]) -> None:
    """Store ``data``; the caller holds the lock."""
    if key == _key(root):
        data["worktree"] = label(root)
    localstate.write(root, KIND, key, {name: value for name, value in data.items() if value is not None}, locked=True)


# ----------------------------------------------------------------- the worktrees of the clone

def _clean(name: str) -> str:
    return "".join(char if char.isprintable() else "?" for char in name)[:100]


def label(root: Path) -> str:
    """The folder name of the worktree. Not its path: that holds the name of the home folder."""
    info = git_info(root)
    return _clean((info.toplevel if info is not None else root.resolve()).name) or "worktree"


def worktree_id(root: Path) -> str:
    """What tells this worktree from the others of the clone in a local record."""
    return _key(root)


class Store(NamedTuple):
    key: str
    name: str  # the label, unique in the clone
    known: bool  # a record of 1.4.0 has no label: without a worktree at its path nobody knows it
    here: bool
    captures: List[Dict[str, Any]]
    problem: str  # why it cannot be read


def stores(root: Path) -> List[Store]:
    """The captures of every worktree of the clone, of this one first, also when it has none."""
    own = _key(root)
    paths: Dict[str, str] = {own: label(root)}
    info = git_info(root)
    if info is not None:
        try:
            inside = root.resolve().relative_to(info.toplevel)
            for worktree in linked_worktrees(root):
                paths.setdefault(_key(worktree / inside), _clean(worktree.name) or "worktree")
        except (OSError, ValueError):
            pass
    found = []
    try:
        keys = localstate.keys(root, KIND, r"[0-9a-f]{16}")
    except localstate.Unavailable as exc:
        return [Store(own, paths[own], True, True, [], str(exc))]
    except OSError:
        keys = []
        found.append(Store("", "unknown", False, False, [], "the folder with the captured commands cannot be read"))
    for key in [own] + [key for key in keys if key != own]:
        try:
            data = _read(root, key)
            captures, name, problem = data["captures"], data["worktree"], ""
        except (OSError, ValueError) as exc:
            captures, name, problem = [], None, str(exc)
        name = paths.get(key) or name
        found.append(Store(key, name or f"unknown-{key[:4]}", name is not None, key == own, captures, problem))
    names = [item.name.lower() for item in found]
    return [item._replace(name=f"{item.name}-{item.key[:4]}") if names.count(item.name.lower()) > 1 else item for item in found]


def _store_key(root: Path, worktree: Optional[str]) -> str:
    if worktree is None:
        return _key(root)
    known = [item for item in stores(root) if item.key]
    for item in known:
        if item.name == worktree:
            return item.key
    raise CaptureError(f"No worktree {worktree!r} with captures; there is: {', '.join(item.name for item in known)}")


def _active_task(root: Path) -> Optional[str]:
    target = scratchpad_route(root)[1]
    if not target:
        return None
    try:
        record = parse_frontmatter(root / target)
    except (OSError, ValueError):
        return None
    return record.task_id if record is not None else None


# ----------------------------------------------------------------- one command, two sources

def _stored(command: Union[str, Sequence[str]]) -> str:
    """The text that is kept: secrets masked, length bounded."""
    command = masked(command.strip() if isinstance(command, str) else command)
    if len(command) > COMMAND_CHARS:  # the hash keeps two long commands apart
        command = f"{cut(command, COMMAND_CHARS)}… ({hashlib.sha256(command.encode('utf-8', 'replace')).hexdigest()[:8]})"
    return command


_CUT = re.compile(r"… \([0-9a-f]{8}\)\Z")


def _same(command: str, folder: str) -> Tuple[str, str]:
    """What two records of one command in one folder have in common. A shell line and the words of
    ``-- COMMAND`` differ in their quotes; a line with an operator or a variable is left as it is."""
    if "$" not in command and "`" not in command and "\n" not in command:
        try:
            lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            lexer.commenters = ""
            words = list(lexer)
            if not any(word and set(word) <= set("();<>|&") for word in words):
                command = verify.command_text(shlex.split(command))
        except ValueError:  # an open quote
            pass
    return command, folder


_SALT = "salt"


def _salt(root: Path, create: bool) -> Optional[str]:
    """The random text of this clone that goes into every hash. ``None`` when there is none or it
    cannot be read: then no two commands with a masked part are taken for the same one."""
    try:
        data = localstate.read(root, KIND, _SALT)
        if data is None and create:
            with localstate.lock_for(root, KIND, _SALT):
                data = localstate.read(root, KIND, _SALT)
                if data is None:
                    data = {"salt": secrets.token_hex(32)}
                    localstate.write(root, KIND, _SALT, data, locked=True)
    except (OSError, ValueError):
        return None
    value = (data or {}).get("salt")
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) else None


@lru_cache(maxsize=256)
def _digest(salt: str, command: str) -> str:
    """Slow on purpose: who has the local files must not be able to try many short passwords."""
    return hashlib.pbkdf2_hmac("sha256", command.encode("utf-8", "surrogatepass"), salt.encode("utf-8"), 50_000, 16).hex()


def identity(root: Path, command: str, folder: str, *, create: bool = False) -> Tuple[str, str]:
    """What two records of one command in one folder have in common; ``command`` is the whole text. When
    the stored text is not the whole one (a masked part, a long command) it is a hash. ``create``: for a caller that writes, so that there is a salt."""
    command = command.strip()
    if MASK not in command and _stored(command) == command:
        return _same(command, folder)
    salt, whole = _salt(root, create), _same(command, folder)[0]
    # Without a salt: different for each command and never equal to a stored one.
    return ("\0id " + _digest(salt, whole) if salt else "\0no id " + whole), folder


def _entry_identity(entry: Dict[str, Any]) -> Tuple[str, str]:
    """:func:`identity` of a stored capture. One of 1.4.0 with a masked or cut part equals no other command:
    nobody can tell what was there."""
    if entry.get("id"):
        return "\0id " + entry["id"], entry["cwd"]
    if MASK in entry["command"] or _CUT.search(entry["command"]):
        return f"\0unknown {id(entry)}", entry["cwd"]
    return _same(entry["command"], entry["cwd"])


def check_identity(root: Path, check: Dict[str, Any], *, create: bool = False) -> Tuple[str, str]:
    return identity(root, verify.command_text(check["command"]), check["cwd"], create=create)


def _pause(seconds: float) -> None:
    time.sleep(seconds)  # a test replaces this function; `subprocess` needs the one of the module `time`


def wait_for_next_second(root: Path, command: str, folder: str) -> None:
    """Call it before ``command`` runs. When it failed in this very second, wait for the next one, so that
    a pass counts (:func:`note_pass`). That is at most a second; else this does not wait."""
    now = verify.stamp()
    failed = [_entry_identity(entry) for store in stores(root) for entry in store.captures
              if entry["state"] == FAILING and entry["last"] == now]
    failed += [check_identity(root, check) for _, check in verify.recorded(root)
               if check["result"] != "passed" and check["recorded"] == now]
    if failed and identity(root, command, folder) in failed:
        _pause(1.01 - time.time() % 1)


def note_pass(root: Path, same: Tuple[str, str], task_id: Optional[str], now: str, began: str) -> None:
    """``same`` passed here, in the task ``task_id``: say so in each record of its failure that
    belongs to this worktree or to this task. A pass for other work elsewhere does not count, and
    neither does one whose run ``began`` before the failure was there or in the same second."""
    for store in stores(root):
        def hit(entry: Dict[str, Any]) -> bool:
            return (entry["state"] == FAILING and entry["last"] < began and _entry_identity(entry) == same
                    and (store.here or (task_id is not None and entry["task"] == task_id)))

        if any(hit(entry) for entry in store.captures):
            with localstate.lock_for(root, KIND, store.key):
                data = _read(root, store.key)
                for entry in data["captures"]:
                    if hit(entry):
                        entry.update(state=PASSED, passed=max(now, began), began=began)
                _write(root, store.key, data)
    verify.note_pass(root, lambda check: check_identity(root, check) == same, task_id, now, began)


def failure_time(root: Path, same: Tuple[str, str], now: str) -> str:
    """The time to record for a failure of ``same``: ``now``, or that of a pass recorded before it with a later
    time. The clock was set back then, and with its own time the failure would look older than that pass."""
    passes = [(entry.get("began") or entry["passed"], _entry_identity, entry) for store in stores(root) for entry in store.captures
              if entry["state"] == PASSED]
    passes += [(_began(check), lambda item: check_identity(root, item), check) for _, check in verify.recorded(root) if check["result"] == "passed"]
    return max([now] + [moment for moment, name, item in passes if moment > now and name(item) == same])


def from_the_future(root: Path, same: Tuple[str, str], task_id: Optional[str]) -> List[str]:
    """``same`` passed here, but a failure that this pass would close has a time after now, so no pass closes
    it: what to do about each. The clock was wrong once."""
    now, here = verify.stamp(), _key(root)
    found = [(f"capture {entry['number']}", entry["last"], f"`lliki capture drop {entry['number']}"
              + ("`" if store.here else f" --worktree {shlex.quote(store.name)}`"))
             for store in stores(root) for entry in store.captures
             if entry["state"] == FAILING and entry["last"] > now and (store.here or task_id is not None and entry["task"] == task_id)
             and _entry_identity(entry) == same]
    found += [(f"check {check['number']} of {owner}", check["recorded"], f"`lliki task verify forget {owner} {check['number']}`, then run "
               "the check again") for owner, check in verify.recorded(root)
              if check["result"] != "passed" and check["recorded"] > now and (owner == task_id or (check.get("worktree") or {}).get("id") == here)
              and check_identity(root, check) == same]
    return [f"it passed, but the failure of {what} has a time in the future ({moment}), so it stays. The clock was probably wrong "
            f"then. Remove it with {command}" for what, moment, command in found]


def folder_of(root: Path, cwd: Optional[Path]) -> str:
    """The folder relative to the root. Without ``cwd``: the current one, or the root when
    ``--root`` points elsewhere."""
    try:
        relative = (cwd or Path.cwd()).resolve().relative_to(root.resolve())
    except ValueError:
        return str(cwd) if cwd else "."
    return relative.as_posix() or "."


def record(root: Path, command: Union[str, Sequence[str]], exit_code: int, output: str = "", *, cwd: Optional[Path] = None,
           summary_failed: Optional[bool] = None, began: Optional[str] = None,
           notes: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    """Store a failure, or mark an earlier failure of the same command as passed. ``began``: when the
    run began, if known; else now. Returns the entry, or ``None`` when there was nothing to store. ``notes``
    gets a line for each failure that stays after a pass."""
    whole, command = command if isinstance(command, str) else verify.command_text(command), _stored(command)
    if not command or "\0" in command:
        raise CaptureError("Give the command that ran")
    folder = folder_of(root, cwd)
    now = verify.stamp()
    key = _key(root)
    same = identity(root, whole, folder, create=True)
    if exit_code == 0:
        if summary_failed is None:
            summary = testoutput.read_summary(output)
            summary_failed = bool(summary and summary.problem)
        if summary_failed:
            return None  # exit code 0, but the tests did not pass (DEC-075)
        before = next((item for item in _load(root)["captures"] if item["state"] == FAILING
                       and _entry_identity(item) == same), None)
        task_id = _active_task(root)
        note_pass(root, same, task_id, now, began or now)
        entry = find(root, before["number"]) if before else None
        if notes is not None:
            notes += from_the_future(root, same, task_id)
            if entry and entry["state"] == FAILING and entry["last"] <= verify.stamp():
                notes.append(f"it passed, but this run began before capture {entry['number']} failed or in the same second, so the "
                             "capture stays failing: run the command once more")
        return entry
    now = failure_time(root, same, now)
    with localstate.lock_for(root, KIND, key):
        data = _load(root)
        entry = next((item for item in data["captures"] if _entry_identity(item) == same), None)
        if entry is None:
            entry = {"number": data["next"], "command": command, "cwd": folder, "first": now, "last": now, "count": 0}
            if same[0].startswith("\0id "):
                entry["id"] = same[0][len("\0id "):]
            data["next"] += 1
        else:
            data["captures"].remove(entry)
            entry.pop("began", None)
        # Another writer can have been faster with a newer failure.
        entry.update(state=FAILING, exit_code=exit_code, last=max(now, entry["last"]), passed=None, count=entry["count"] + 1,
                     output=verify.tail(mask(output[-WINDOW:])), task=_active_task(root))
        data["captures"].append(entry)
        while len(data["captures"]) > LIMIT:  # one that passed goes first, then the oldest
            data["captures"].remove(next((i for i in data["captures"] if i["state"] == PASSED), data["captures"][0]))
        _write(root, key, data)
    return entry


def run(command: Sequence[str], *, copy_to: BinaryIO) -> Ran:
    """Run ``command`` without a shell and copy its output while it runs."""
    if not command or not command[0].strip():
        raise CaptureError("Give the command after --, e.g. lliki capture -- npm test")
    if any("\0" in part for part in command):
        raise CaptureError("The command contains a NUL character")
    sys.stdout.flush()
    try:
        process = subprocess.Popen([shutil.which(command[0]) or command[0], *command[1:]],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as exc:
        text = f"Cannot start {command[0]}: {exc.strerror or exc}\n"
        copy_to.write(text.encode("utf-8", "replace"))
        copy_to.flush()
        return Ran(127, text)
    kept = b""
    pending = b""
    summary = None
    assert process.stdout is not None
    try:
        while True:
            chunk = os.read(process.stdout.fileno(), WINDOW)
            if not chunk:
                break
            # Parse complete lines before the bounded diagnostic tail discards them.
            # A verdict can span reads, and a later passing summary wins.
            lines, _, pending = (pending + chunk).rpartition(b"\n")
            if lines:
                # A unittest count and its verdict can arrive in separate writes.
                prefix, _, last = lines.rstrip(b"\r\n").rpartition(b"\n")
                if last.startswith(b"Ran "):
                    pending = last + b"\n" + pending
                    lines = prefix
                summary = testoutput.read_summary((lines + b"\n").decode("utf-8", "replace")) or summary
            pending = pending[:WINDOW]
            kept = (kept + chunk)[-WINDOW:]
            copy_to.write(chunk)
            copy_to.flush()
        code = process.wait()
    except BaseException:  # Ctrl-C reached the command too; give it a moment to end
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        raise
    finally:
        process.stdout.close()
    summary = testoutput.read_summary(pending.decode("utf-8", "replace")) or summary
    return Ran(128 - code if code < 0 else code, kept.decode("utf-8", errors="replace").replace("\r\n", "\n"),
               bool(summary and summary.problem))


def _counts(entries: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    return {"failing": sum(e["state"] == FAILING for e in entries), "passed_later": sum(e["state"] == PASSED for e in entries)}


def _without_output(entries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{key: value for key, value in public(entry).items() if key != "output"} for entry in entries]


def public(entry: Dict[str, Any]) -> Dict[str, Any]:
    """The entry to print. The hash stays in the file."""
    return {**{key: value for key, value in entry.items() if key != "id"}, "command": shown(entry["command"])}


def outside(folder: str) -> bool:
    """The command ran outside the repository. Its folder is an absolute path then, which is stored
    to tell two commands apart and is not shown: it holds the name of the home folder."""
    return os.path.isabs(folder)


def listing(root: Path) -> Dict[str, Any]:
    """``captures`` and ``counts`` are those of this worktree; the others have their own list."""
    entries = _load(root)["captures"]
    others = [store for store in stores(root) if not store.here]
    return {
        "schema_version": JSON_SCHEMA_VERSION, "ok": True, "command": "capture list",
        "counts": _counts(entries), "captures": _without_output(entries),
        "other_worktrees": [{"worktree": store.name, "known": store.known, "counts": _counts(store.captures),
                             "captures": [{**entry, "cwd": None if outside(entry["cwd"]) else entry["cwd"]}
                                          for entry in _without_output(store.captures)]} for store in others if store.captures],
        "warnings": [f"worktree {store.name}: {store.problem}" for store in others if store.problem],
    }


def find(root: Path, number: int, worktree: Optional[str] = None) -> Dict[str, Any]:
    for entry in _read(root, _store_key(root, worktree))["captures"]:
        if entry["number"] == number:
            return entry
    raise CaptureError(f"No capture {number} (see `lliki capture list`)")


def drop(root: Path, numbers: Sequence[int], *, everything: bool = False, worktree: Optional[str] = None) -> List[int]:
    if bool(numbers) == everything:
        raise CaptureError("Give the numbers to drop, or --all")
    key = _store_key(root, worktree)
    if not localstate.present(localstate.state_path(root, KIND, key)):
        if everything:
            return []
        raise CaptureError(f"No capture {numbers[0]} (see `lliki capture list`)")
    with localstate.lock_for(root, KIND, key):
        data = _read(root, key)
        known = [entry["number"] for entry in data["captures"]]
        missing = [number for number in numbers if number not in known]
        if missing:
            raise CaptureError(f"No capture {missing[0]} (see `lliki capture list`)")
        gone = known if everything else sorted(set(numbers))
        data["captures"] = [entry for entry in data["captures"] if entry["number"] not in gone]
        _write(root, key, data)
    return gone


# ----------------------------------------------------------------- the last failed command

def _began(check: Dict[str, Any]) -> str:
    """When the run of a recorded check began. Before 1.5.0 only its end and its length were stored."""
    return check.get("started") or verify.stamp(check["recorded"], -check["seconds"])


def _never_passed(root: Path, found_stores: Sequence[Store], task_id: str, checks: Optional[List[Dict[str, Any]]]) \
        -> Tuple[List[Tuple[Store, int, Dict[str, Any], Tuple[str, str]]], Set[Tuple[str, str]]]:
    """The failing captures of the clone without a later pass that counts for them (see :func:`note_pass`),
    with their place in the store, and the failed ``checks`` of the task that did pass later."""
    failed = {check_identity(root, check): check for check in checks or () if check["result"] != "passed"}
    passed = {check_identity(root, check): check for check in checks or () if check["result"] == "passed"}
    over = {same for same, check in failed.items() if check.get("passed_later")}
    passes = [(_entry_identity(e), e["task"], e.get("began") or e["passed"]) for s in found_stores for e in s.captures
              if e["state"] == PASSED and e["task"] is not None]
    found = []
    for store in found_stores:
        for position, entry in enumerate(store.captures):
            same = _entry_identity(entry)

            def related(check: Optional[Dict[str, Any]]) -> bool:
                return check is not None and (entry["task"] == task_id or (check.get("worktree") or {}).get("id") == store.key)

            if entry["state"] == PASSED:  # the marks of note_pass are newer than 1.4.0, so compare the times too
                if related(failed.get(same)) and (entry.get("began") or entry["passed"]) > failed[same]["recorded"]:
                    over.add(same)
                continue
            if ((related(passed.get(same)) and _began(passed[same]) > entry["last"])
                    or any(other == same and task == entry["task"] and time > entry["last"] for other, task, time in passes)):
                continue
            found.append((store, position, entry, same))
    return found, over


def task_failures(root: Path, task_id: str, checks: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Every captured failure of the task that never passed, the latest first, and how many have no
    task. Made to be shared: no output, no name of a worktree and no folder outside the repository."""
    found_stores = stores(root)
    latest: Dict[Tuple[str, str], Dict[str, Any]] = {}
    without = set()
    for store, _, entry, same in _never_passed(root, found_stores, task_id, checks)[0]:
        if entry["task"] is None:
            without.add((store.key, entry["number"]))
        elif entry["task"] == task_id and (same not in latest or entry["last"] > latest[same]["time"]):
            latest[same] = {"command_text": shown(entry["command"]), "exit_code": entry["exit_code"], "time": entry["last"],
                            "cwd": None if outside(entry["cwd"]) else entry["cwd"], "other_worktree": not store.here}
    return {"never_passed": sorted(latest.values(), key=lambda item: item["time"], reverse=True), "without_task": len(without),
            "unreadable": sum(bool(store.problem) for store in found_stores)}


def last_failed(root: Path, task_id: str, checks: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """The command that failed last and did not pass since, from the captures of the clone and the
    ``checks`` of the task (``None``: they cannot be read).

    One command in one folder is one entry, and its latest result decides; in the same second the
    capture wins. A capture of another worktree that belongs to another task is only counted:
    that work is going on there. ``more`` counts the other failing captures; failed checks have
    their own list in the view. ``records`` is false when nothing was ever recorded here."""
    found: Dict[Tuple[str, str], Tuple[Tuple[str, int, int], Dict[str, Any]]] = {}
    failed = {check_identity(root, check): check for check in checks or () if check["result"] != "passed"}
    found_stores = stores(root)
    open_ones, over = _never_passed(root, found_stores, task_id, checks)
    captured = {same for _, _, _, same in open_ones}
    unreadable = sum(bool(store.problem) for store in found_stores)
    records = bool(checks) or any(store.captures for store in found_stores)
    for store, position, entry, same in open_ones:
        if not store.here and entry["task"] not in (None, task_id):
            continue
        order = (entry["last"], 1, position)
        if same not in found or order > found[same][0]:
            found[same] = (order, {
                "source": "capture", "number": entry["number"], "exit_code": entry["exit_code"], "reason": None,
                "time": entry["last"], "command": shown(entry["command"]), "folder": entry["cwd"], "task": entry["task"],
                "worktree": None if store.here else store.name})
    for same, check in failed.items():
        order = (check["recorded"], 0, check["number"])
        if same in over or (same in found and found[same][0] > order):
            continue
        place = check.get("worktree") or {}
        found[same] = (order, {
            "source": "check", "number": check["number"], "exit_code": check["exit_code"],
            "reason": check.get("reason") or check["result"], "time": check["recorded"],
            "command": shown(check["command"]), "folder": check["cwd"], "task": task_id,
            "worktree": None if place.get("id") in (None, _key(root)) else _clean(place["name"])})
    state = {"readable": not unreadable and checks is not None, "unreadable": unreadable, "records": records, "last": None}
    if found:
        same, (_, state["last"]) = max(found.items(), key=lambda item: item[1][0])
        captured.discard(same)
    state["more"] = len(captured)
    return state


# ----------------------------------------------------------------- what to do with one

def error_line(entry: Dict[str, Any]) -> str:
    """The last line that names an error, or the last line."""
    lines = [line.strip() for line in (entry.get("output") or "").split("\n") if line.strip()]
    return next((line for line in reversed(lines) if _ERROR_LINE.search(line)), lines[-1] if lines else "")


def reproduce_text(entry: Dict[str, Any], *, include_error: bool = False) -> str:
    """The Reproduce field for a known issue. That file is tracked, so output is added only on request."""
    if entry["state"] != FAILING:
        raise CaptureError(f"Capture {entry['number']} passed later, so it is not an open issue. If the fix is worth "
                           "remembering, use `lliki lessons new`")
    if verify.breaks_markdown(entry["command"]):
        raise CaptureError("This command cannot be written on one line (it contains a line break, a backtick or a "
                           "comment marker). Describe it with --reproduce")
    if outside(entry["cwd"]):
        raise CaptureError("This command ran outside the repository. Describe it with --reproduce")
    where = "" if entry["cwd"] == "." else f" in `{entry['cwd']}`"
    text = f"`{shown(entry['command'])}`{where} exits with {entry['exit_code']}"
    if include_error:
        line = error_line(entry)
        if not line:
            raise CaptureError(f"Capture {entry['number']} has no output")
        if MASK in line or verify.breaks_markdown(line):
            raise CaptureError("The error line holds a secret or a character that breaks the list. Leave out --include-error")
        text += f": `{line[:300]}`"
    return text


def public_task(root: Path, entry: Dict[str, Any]) -> Optional[str]:
    """The task the command failed in, unless it is gone or private."""
    return next((record.task_id for record in load_tasks(root)
                 if record.task_id == entry.get("task") and not record.private), None)


def format_line(entry: Dict[str, Any], *, full: bool = False) -> str:
    command = shown(entry["command"]).replace("\n", " ")
    command = command if full or len(command) <= 100 else cut(command, 99) + "…"
    folder = entry["cwd"]
    where = "" if folder == "." else " (outside the repository)" if folder is None or outside(folder) else f" (in {folder})"
    task = f"  {entry['task']}" if entry.get("task") else ""
    return f"{entry['number']:>3}  {entry['state']:<12}  exit {entry['exit_code']}  x{entry['count']}{task}  {command}{where}"


def advisory(root: Path, task_id: str) -> Optional[str]:
    """One line for ``task complete`` about commands that failed in this task and never passed."""
    open_ones = [e for e in _load(root)["captures"] if e["state"] == FAILING and e["task"] == task_id]
    others = [store for store in stores(root) if not store.here]
    elsewhere = sum(e["state"] == FAILING and e["task"] == task_id for store in others for e in store.captures)
    notes = []
    if open_ones:
        named = "; ".join(f"{e['number']}: {cut(shown(e['command']).splitlines()[0], 60)}" for e in open_ones[-3:])
        more = f" and {len(open_ones) - 3} older" if len(open_ones) > 3 else ""
        notes.append(f"{len(open_ones)} captured command(s) failed and did not pass later ({named}{more}). For a real problem run "
                     "`lliki issues new --from-capture N --title ...`, otherwise `lliki capture drop N`")
    if elsewhere:
        notes.append(f"{elsewhere} captured command(s) of this task failed in another worktree and did not pass later "
                     "(`lliki capture list`)")
    if any(store.problem for store in others):
        notes.append("the captured commands of another worktree cannot be read (`lliki capture list`)")
    return ". ".join(notes) or None
