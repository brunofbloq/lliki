"""Commands that failed, kept on this machine until they pass or become a known issue (DEC-064).

One JSON file per worktree in ``<git-common-dir>/lliki/capture/``. An entry is one
command in one folder: when it fails again the entry is updated, and when it passes
later the entry says so. The end of the output is stored with recognizable secrets
masked. Nothing here writes a tracked file; ``lliki issues new --from-capture`` does.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePath
from typing import Any, BinaryIO, Dict, List, NamedTuple, Optional, Sequence

from .. import JSON_SCHEMA_VERSION
from . import localstate, testoutput, verify
from .context import scratchpad_route
from .tasks import load_tasks

KIND = "capture"
LIMIT = 50
COMMAND_CHARS = 2000
WINDOW = 65536
FAILING, PASSED = "failing", "passed later"
MASK = "[masked]"

# Recognizable secrets only: this lowers the risk, it is not a secret detector.
_SECRETS = tuple(re.compile(pattern, flags) for pattern, flags in (
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
    (r"\A(?:(?!-----BEGIN).)*-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL),
    (r"\b(?:gh[pousr]_|github_pat_|glpat-|xox[a-z]-|sk-|pypi-)[A-Za-z0-9_-]{12,}", 0),
    (r"\bAKIA[A-Z0-9]{16}\b", 0),
    (r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*", 0),
    (r"(?<=://)[^\s/@]+(?=@)", 0),
    (r"(?<=\bbearer )[^\s\"']+", re.IGNORECASE),
    (r"(?<=\bbasic )[A-Za-z0-9+/=]{8,}", re.IGNORECASE),
))
_LABELLED = re.compile(  # bounded repeats: output can hold one very long line
    r"([A-Za-z0-9_-]{0,40}(?:password|passwd|secret|token|credentials?|api[_-]?key|access[_-]?key)[A-Za-z0-9_]{0,40}[\"']?"
    r"(?:\s*[:=]\s*|\s+(?=\S)))(\"[^\"]*\"|'[^']*'|[^\s\"',;]+)", re.IGNORECASE)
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


def mask(text: str) -> str:
    """``text`` with recognizable secrets replaced."""
    for pattern in _SECRETS:
        text = pattern.sub(MASK, text)

    def labelled(match: "re.Match[str]") -> str:
        label = match.group(1)
        # "token expected" in an error message is not a secret; "--token VALUE" is.
        if not re.search(r"[:=]\s*$", label) and not label.startswith("--"):
            return match.group(0)
        return label + MASK

    return _LABELLED.sub(labelled, text)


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
    return localstate.state_path(root, KIND, _key(root)).is_file()


def _load(root: Path) -> Dict[str, Any]:
    data = localstate.read(root, KIND, _key(root)) or {}
    return {"next": int(data.get("next") or 1), "captures": list(data.get("captures") or [])}


def _active_task(root: Path) -> Optional[str]:
    target = scratchpad_route(root)[1]
    if not target:
        return None
    stem = PurePath(target).stem
    return next((record.task_id for record in load_tasks(root) if record.path.stem == stem), None)


def _folder(root: Path, cwd: Optional[Path]) -> str:
    """The folder relative to the root. Without ``cwd``: the current one, or the root when
    ``--root`` points elsewhere."""
    try:
        relative = (cwd or Path.cwd()).resolve().relative_to(root.resolve())
    except ValueError:
        return str(cwd) if cwd else "."
    return relative.as_posix() or "."


def record(root: Path, command: str, exit_code: int, output: str = "", *,
           cwd: Optional[Path] = None, summary_failed: Optional[bool] = None) -> Optional[Dict[str, Any]]:
    """Store a failure, or mark an earlier failure of the same command as passed.
    Returns the entry, or ``None`` when there was nothing to store."""
    command = mask(command.strip())
    if not command or "\0" in command:
        raise CaptureError("Give the command that ran")
    if len(command) > COMMAND_CHARS:  # the hash keeps two long commands apart
        command = f"{command[:COMMAND_CHARS]}… ({hashlib.sha256(command.encode('utf-8', 'replace')).hexdigest()[:8]})"
    if exit_code == 0 and not exists(root):
        return None
    folder = _folder(root, cwd)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    key = _key(root)
    with localstate.lock_for(root, KIND, key):
        data = _load(root)
        entry = next((item for item in data["captures"] if item["command"] == command and item["cwd"] == folder), None)
        if exit_code == 0:
            if summary_failed is None:
                summary = testoutput.read_summary(output)
                summary_failed = bool(summary and summary.problem)
            if entry is None or entry["state"] == PASSED or summary_failed:
                return None  # the last: exit code 0, but the tests did not pass (DEC-075)
            entry.update(state=PASSED, passed=now)
        else:
            if entry is None:
                entry = {"number": data["next"], "command": command, "cwd": folder, "first": now, "count": 0}
                data["next"] += 1
            else:
                data["captures"].remove(entry)
            entry.update(state=FAILING, exit_code=exit_code, last=now, passed=None, count=entry["count"] + 1,
                         output=verify.tail(mask(output[-WINDOW:])), task=_active_task(root))
            data["captures"].append(entry)
            while len(data["captures"]) > LIMIT:  # one that passed goes first, then the oldest
                data["captures"].remove(next((i for i in data["captures"] if i["state"] == PASSED), data["captures"][0]))
        localstate.write(root, KIND, key, data, locked=True)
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


def listing(root: Path) -> Dict[str, Any]:
    entries = _load(root)["captures"]
    return {
        "schema_version": JSON_SCHEMA_VERSION, "ok": True, "command": "capture list",
        "counts": {"failing": sum(e["state"] == FAILING for e in entries),
                   "passed_later": sum(e["state"] == PASSED for e in entries)},
        "captures": [{key: value for key, value in entry.items() if key != "output"} for entry in entries],
        "warnings": [],
    }


def find(root: Path, number: int) -> Dict[str, Any]:
    for entry in _load(root)["captures"]:
        if entry["number"] == number:
            return entry
    raise CaptureError(f"No capture {number} (see `lliki capture list`)")


def drop(root: Path, numbers: Sequence[int], *, everything: bool = False) -> List[int]:
    if bool(numbers) == everything:
        raise CaptureError("Give the numbers to drop, or --all")
    if not exists(root):
        if everything:
            return []
        raise CaptureError(f"No capture {numbers[0]} (see `lliki capture list`)")
    key = _key(root)
    with localstate.lock_for(root, KIND, key):
        data = _load(root)
        known = [entry["number"] for entry in data["captures"]]
        missing = [number for number in numbers if number not in known]
        if missing:
            raise CaptureError(f"No capture {missing[0]} (see `lliki capture list`)")
        gone = known if everything else sorted(set(numbers))
        data["captures"] = [entry for entry in data["captures"] if entry["number"] not in gone]
        localstate.write(root, KIND, key, data, locked=True)
    return gone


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
    if os.path.isabs(entry["cwd"]):
        raise CaptureError("This command ran outside the repository. Describe it with --reproduce")
    where = "" if entry["cwd"] == "." else f" in `{entry['cwd']}`"
    text = f"`{entry['command']}`{where} exits with {entry['exit_code']}"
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


def format_line(entry: Dict[str, Any]) -> str:
    command = entry["command"].replace("\n", " ")
    command = command if len(command) <= 100 else command[:99] + "…"
    where = "" if entry["cwd"] == "." else f" (in {entry['cwd']})"
    task = f"  {entry['task']}" if entry.get("task") else ""
    return f"{entry['number']:>3}  {entry['state']:<12}  exit {entry['exit_code']}  x{entry['count']}{task}  {command}{where}"


def advisory(root: Path, task_id: str) -> Optional[str]:
    """One line for ``task complete`` about commands that failed in this task and never passed."""
    open_ones = [e for e in _load(root)["captures"] if e["state"] == FAILING and e.get("task") == task_id]
    if not open_ones:
        return None
    shown = "; ".join(f"{e['number']}: {e['command'].splitlines()[0][:60]}" for e in open_ones[-3:])
    more = f" and {len(open_ones) - 3} older" if len(open_ones) > 3 else ""
    return (f"{len(open_ones)} captured command(s) failed and did not pass later ({shown}{more}). For a real problem run "
            "`lliki issues new --from-capture N --title ...`, otherwise `lliki capture drop N`")
