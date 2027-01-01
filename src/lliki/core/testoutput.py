"""What a finished command's output says about its tests, and whether its text can hide a failure (DEC-075).

An exit code of 0 is not enough: ``python -m unittest | tail -3`` exits with the code of
``tail``. :func:`read_summary` reads the last summary line of ``unittest`` or ``pytest``.
It is the only place that decides that such a run did not pass; recorded checks and
``capture`` ask it. It sees only what was printed.

:func:`skip_hint` returns a fixed text when a passed command with no such summary says
it was skipped; the output line itself is never copied (TASK-151).

:func:`hides_failure` reads the text of a shell call. It is a hint, not a shell parser:
it never refuses anything.
"""
from __future__ import annotations

import re
import shlex
from pathlib import PureWindowsPath
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple


class Summary(NamedTuple):
    tests: Optional[int]  # tests that ran, when the output says it
    problem: str  # why this is not a pass; empty when the summary reports no problem
    note: str  # what a pass leaves open; empty when nothing


# ------------------------------------------------------------- test summaries

_COLOR = re.compile(r"\x1b\[[0-9;]*m")
_SUMMARY = re.compile(
    # unittest: the count, an empty line, the verdict. `tail` can leave the count or the verdict alone.
    r"^(?:Ran (?P<ran>\d{1,12}) tests? in [\d.]+s[ \t]*(?:\n+(?P<verdict>OK|FAILED|NO TESTS RAN)(?: \((?P<detail>[^()\n]*)\))?[ \t]*$)?"
    r"|FAILED \((?P<alone>[a-z ]+=\d{1,12}(?:, [a-z ]+=\d{1,12})*)\)[ \t]*$"
    r"|(?P<none>NO TESTS RAN)[ \t]*$"
    # pytest, with or without its frame of "=": "1 failed, 2 passed in 0.10s", "no tests ran in 0.01s"
    r"|(?P<frame>=+ )?(?P<counts>no tests (?:ran|collected)(?:, [^\n=]{1,250})?|\d[^\n=]{0,300}?) in [\d.]+s(?: \([^()\n]*\))?(?: =+)?[ \t]*$)",
    re.MULTILINE)
_RAN = {"passed", "failed", "xfailed", "xpassed"}
_SKIPPED = {"skipped", "subtests skipped"}
_BAD = {"failed": "failure", "subtests failed": "failure", "error": "error", "errors": "error"}
_KNOWN = _RAN | _SKIPPED | set(_BAD) | {"deselected", "warning", "warnings", "rerun", "subtests passed"}
_NO_TESTS = "no test ran"
_PROBLEM = re.compile(r"the test summary (?:says that no test ran|reports (?:a failure|(?:{0})(?: and (?:{0}))*))".format(
    r"1 (?:failure|error|unexpected success)|(?!1 )[1-9][0-9]* (?:failures|errors|unexpected successes)"))


def _count(number: int, word: str) -> str:
    return f"{number} {word}" + ("" if number == 1 else "es" if word.endswith("s") else "s")


def _unittest(ran: Optional[int], verdict: Optional[str], detail: str) -> Summary:
    counts = {name: int(number) for name, number in re.findall(r"(?:^|, )([a-z][a-z ]{0,30})=(\d{1,12})(?=,|$)", detail)}
    skipped = counts.get("skipped", 0)
    if verdict == "FAILED":
        named = [_count(counts[key], word) for key, word in (
            ("failures", "failure"), ("errors", "error"), ("unexpected successes", "unexpected success")) if counts.get(key)]
        return Summary(ran, "the test summary reports " + (" and ".join(named) or "a failure"), "")
    if verdict == "NO TESTS RAN" or (ran == 0 and not skipped):
        return Summary(0, f"the test summary says that {_NO_TESTS}", "")
    # Skipping every test is a choice written in the tests, so it stays a pass, and says so.
    return Summary(ran, "", f"{skipped} skipped" if skipped and skipped >= (ran or 0) else "")


def _pytest(text: str, framed: bool) -> Optional[Summary]:
    """``None`` when the line is not a pytest summary: other tools print "3 files in 0.2s" too."""
    empty = text.startswith("no tests ")
    counts: Dict[str, int] = {}
    for part in text.split(", "):
        if part in ("no tests ran", "no tests collected"):
            continue
        match = re.fullmatch(r"(\d+) ([a-z]+(?: [a-z]+)?)", part)
        if match and match.group(2) in _KNOWN:
            counts[match.group(2)] = counts.get(match.group(2), 0) + int(match.group(1))
        elif not framed and not re.fullmatch(r"\d+(?:/\d+)? tests? collected(?: \(\d+ deselected\))?", part):
            return None
    outcomes = set(counts) - {"warning", "warnings"}
    if not empty and (not counts or not (outcomes or framed)):
        return None
    ran = sum(number for word, number in counts.items() if word in _RAN)
    bad: Dict[str, int] = {}
    for word, number in counts.items():
        if word in _BAD and number:
            bad[_BAD[word]] = bad.get(_BAD[word], 0) + number
    if bad:
        return Summary(ran, "the test summary reports " + " and ".join(_count(n, word) for word, n in bad.items()), "")
    skipped = sum(number for word, number in counts.items() if word in _SKIPPED)
    if ran or counts.get("subtests passed"):
        return Summary(ran, "", "")
    return Summary(0, "", f"{skipped} skipped") if skipped else Summary(0, f"the test summary says that {_NO_TESTS}", "")


def read_summary(output: str) -> Optional[Summary]:
    """The last ``unittest`` or ``pytest`` summary in ``output``; ``None`` for other output.

    The last one, because a test can print the summary of a run that it started itself."""
    found: Optional[Summary] = None
    for match in _SUMMARY.finditer(_COLOR.sub("", output.replace("\r\n", "\n"))):
        if match.group("counts"):
            found = _pytest(match.group("counts"), bool(match.group("frame"))) or found
        elif match.group("alone") is not None:
            if re.search(r"(?:failures|errors|unexpected successes)=[1-9]", match.group("alone")):
                found = _unittest(None, "FAILED", match.group("alone"))
        elif match.group("none"):
            found = _unittest(None, "NO TESTS RAN", "")
        else:
            found = _unittest(int(match.group("ran")), match.group("verdict"), match.group("detail") or "")
    return found


# ----------------------------------------------------------------- skip hints

SKIP_HINT = "the output says that checks were skipped or none ran"
MAX_HINT_CHARS = 65536  # each end of longer output is read up to this many characters, no further
_SKIP_WORD = re.compile(r"(?:skipped|skip)", re.IGNORECASE)
_SKIP_LABEL = re.compile(r"^(?:warning|warn|notice|note|info|error)\s*[:=]\s*", re.IGNORECASE)
_SKIP_EXCLUDE = "./\\_"
_SKIP_PHRASES = (
    re.compile(r"(?<!skipped )(?<!skip )\b0 (?:tests?|checks?)\b"
               r"(?=\s*[.,;:!?()[\]{}-]|\s+(?:ran|run|executed|collected|found)\b|\s+were\s+found\b|\s*$)",
               re.IGNORECASE),
    re.compile(r"\bno (?:tests?|checks?) (?:ran|run|executed|found|were found|to run)\b", re.IGNORECASE),
    re.compile(r"\bnothing to (?:do|check|be done)\b", re.IGNORECASE),
)
# A run that also shows a pass or a check gets no hint (TASK-151 fix).
_PASS_EVIDENCE = (
    re.compile(r"^\s*ok(?:\s|$)", re.IGNORECASE),
    re.compile(r"^\s*PASS\s*$"),
    re.compile(r"---\s*PASS\b"),
    re.compile(r"^\s*[✓✔√]"),
    re.compile(r"\b[1-9]\d*\s*%\s+(?:tests?\s+)?passed\b", re.IGNORECASE),
    re.compile(r"\b[1-9]\d*\s+(?:(?!not\b|never\b|no\b)\w+\s+){0,2}"
               r"(?:passed|successful|succeeded|checked|ran|run|executed|started|passing)\b", re.IGNORECASE),
    re.compile(r"\b[1-9]\d*\s+ok\b", re.IGNORECASE),
    re.compile(r"\b(?:passed|successful|checked|succeeded)(?:\s{0,16}[:=]\s{0,16}|\s{1,16})[1-9]\d*\b", re.IGNORECASE),
    re.compile(r"\b[1-9]\d*\s+(?:tests?|checks?)\b[^\n]{0,80}?\b0 failures?\b", re.IGNORECASE),
    re.compile(r"\bOK\s*\(\d+\s+tests?\)", re.IGNORECASE),
    re.compile(r"\bchecked\s+[1-9]\d*\b", re.IGNORECASE),
    re.compile(r"^\s*#\s*pass\s+[1-9]\d*\b", re.IGNORECASE),
    re.compile(r"\ball\s+(?:(?!not\b|never\b|no\b)\w+\s+){0,2}passed\b", re.IGNORECASE),
)


def _hint_windows(text: str) -> Tuple[str, ...]:
    """Complete lines from the start and the end of ``text``, at most ``2 * MAX_HINT_CHARS``."""
    if len(text) <= MAX_HINT_CHARS:
        return (text,)
    head = text[:MAX_HINT_CHARS]
    tail = text[-MAX_HINT_CHARS:]
    at = tail.find("\n")
    tail = tail[at + 1:] if at >= 0 else ""  # a line cut in the middle is not a line
    return (head, tail)


def _strip_markers(line: str) -> str:
    """Drop leading whitespace, punctuation and symbols, but not a path such as ``./skip``."""
    at = 0
    while at < len(line) and not line[at].isalnum() and line[at] not in _SKIP_EXCLUDE:
        at += 1
    return line[at:]


def _ends_word(after: str) -> bool:
    if not after:
        return True
    char = after[0]
    if char.isspace() or char in ":;,)]}!?*":
        return True
    return char == "." and (len(after) == 1 or after[1].isspace())  # a sentence, not "skip.py"


def _is_count(after: str) -> bool:
    """``skipped: N``, ``skipped N files`` and ``skipped: none`` are counts, not a message."""
    text = after.lstrip()
    if text[:1] in (":", "="):
        text = text[1:].lstrip()
    if text[:1] == "(":
        text = text[1:].lstrip()
    if text[:1].isdigit():
        return True
    return text[:4].lower() == "none" and (len(text) == 4 or not (text[4].isalnum() or text[4] == "_"))


def _line_says_skipped(line: str) -> bool:
    plain = _strip_markers(line)
    label = _SKIP_LABEL.match(plain)
    if label:
        plain = plain[label.end():]
    match = _SKIP_WORD.match(plain)
    if match:
        after = plain[match.end():]
        if _ends_word(after) and not _is_count(after):
            return True
    return any(pattern.search(line) for pattern in _SKIP_PHRASES)


def skip_hint(output: str) -> str:
    """``SKIP_HINT`` when a passed command's output says checks were skipped or none ran, else ``""``.

    No hint when the output also shows that something passed or was checked. Fixed text
    only: output can hold a secret, so no line of it is returned. Reads at most the first
    and last ``MAX_HINT_CHARS`` characters, one line at a time, in linear time. Callers use
    it only when no ``unittest`` or ``pytest`` summary was read."""
    windows = []
    found = False
    for window in _hint_windows(output):
        window = _COLOR.sub("", window.replace("\r\n", "\n").replace("\r", "\n"))
        windows.append(window)
        if not found and any(_line_says_skipped(line) for line in window.split("\n")):
            found = True
    if not found:
        return ""
    for window in windows:
        for line in window.split("\n"):
            if _line_says_skipped(line):  # a line that starts with the skip word is not proof of a pass
                continue
            if any(pattern.search(line) for pattern in _PASS_EVIDENCE):
                return ""
    return SKIP_HINT


def is_remark(text: str, result: str, counted: bool) -> bool:
    """Whether ``text`` is what a recorded ``result`` can say in brackets, with or without a count of tests."""
    if result == "passed":
        return re.fullmatch(r"[1-9][0-9]* skipped", text) is not None or (text == SKIP_HINT and not counted)
    start = "exit code 0, but "
    return result == "failed" and text.startswith(start) and _PROBLEM.fullmatch(text[len(start):]) is not None


# ---------------------------------------------------------------- shell calls

_POSIX = {"sh", "bash", "dash", "zsh", "ksh", "ash"}
_POWERSHELL = {"powershell", "pwsh"}
_HERE_DOCUMENT = re.compile(r"(?<!<)<<-?[ \t]*(['\"]?)([\w.-]+)\1([^\n]*)\n(?:.*?\n)??[ \t]*\2[ \t]*$", re.DOTALL | re.MULTILINE)
_QUOTED = {  # what the shell does not read as an operator: escapes, quotes and comments
    "posix": re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*"|`[^`]*`|(?<![^\s;|&()])\#[^\n]*""", re.DOTALL),
    "powershell": re.compile(r"""`.|'[^']*'|"(?:`.|[^"`])*"|(?<![^\s;|&()])\#[^\n]*""", re.DOTALL),
    "cmd": re.compile(r"""\^.|"[^"]*\"""", re.DOTALL),
}
_NESTED = re.compile(r"\$\([^()]*\)|\(\([^()]*\)\)|\[\[ .*? \]\]", re.DOTALL)
_REDIRECT = re.compile(r"&>>?|[<>]+[&|]?")
_OPERATOR = re.compile(r"(&&|\|\||\|&|;;|[|;&()\n])")
_ASSIGNMENT = re.compile(r"\$?[A-Za-z_][\w:]*\+?=")
_LEADING = {"then", "do", "else", "{"}
_CLOSING = {"fi", "done", "esac", "}"}
_CONTINUES = {"then", "do", "else", "elif", "fi", "esac", "}"}
# When one of these fails, no check failed. After `exit` nothing runs.
_QUIET = {"set", "setopt", "export", "unset", "shopt", "trap", "umask", "echo", "printf", ":", "true", "exit", "return",
          "write-host", "write-output"}

MAX_TEXT = 20000  # a longer script is not read, so that a hint never takes long
PIPE = "a pipe keeps only the exit code of its last command"
SEQUENCE = "of several commands in a row only the last exit code counts"
FALLBACK = "`||` replaces a failure with the result of another command"


def _shell_text(command: Sequence[str]) -> Optional[Tuple[str, str, List[str]]]:
    """``(kind, text, option words)`` of the first shell call in ``command``, also after ``env`` or ``timeout``."""
    for start, word in enumerate(command):
        name = re.sub(r"\.exe$", "", PureWindowsPath(word).name.lower())
        rest = list(command[start + 1:])
        if name in _POSIX:
            at, has_text = 0, False
            while at < len(rest) and rest[at][:1] in ("-", "+") and rest[at] not in ("-", "--"):
                letters = "" if rest[at].startswith("--") else rest[at][1:]
                has_text = has_text or "c" in letters
                at += 1 + len(re.findall("[oO]", letters)) + (rest[at] in ("--rcfile", "--init-file"))
            at += rest[at:at + 1] in (["-"], ["--"])
            if has_text and at < len(rest):
                return "posix", rest[at], rest[:at]
        elif name in _POWERSHELL or name == "cmd":
            option = r"/[ck]" if name == "cmd" else r"-c(?:o(?:m(?:m(?:a(?:nd?)?)?)?)?)?"
            at = next((i for i, item in enumerate(rest) if re.fullmatch(option, item, re.IGNORECASE)), -1)
            if at >= 0:
                return ("cmd" if name == "cmd" else "powershell"), " ".join(rest[at + 1:]), []
    return None


def _simple_commands(kind: str, text: str) -> Iterator[Tuple[str, List[str]]]:
    """``(operator before it, words)`` for each simple command. ``(`` and ``)`` can have no words."""
    def plain(match: "re.Match[str]") -> str:
        found = match.group()
        if found.startswith("#") or found == "\\\n":
            return ""
        return re.sub(r"[\s;|&()<>#]", "_", found.strip("'\""))

    if kind == "posix":
        text = _HERE_DOCUMENT.sub(r"\3", text)
    text = _QUOTED[kind].sub(plain, text)
    while _NESTED.search(text):
        text = _NESTED.sub("_", text)
    pieces = _OPERATOR.split(_REDIRECT.sub(" ", text))
    for operator, words in zip([""] + pieces[1::2], pieces[0::2]):
        yield (";" if operator == "\n" or (operator == "&" and kind == "cmd") else operator), words.split()


def _set_options(words: Sequence[str], active: Dict[str, bool]) -> None:
    """Read ``-e``, ``-o pipefail`` and the like, of ``set`` or of the shell itself."""
    named = words[:1] == ["setopt"]
    on = True
    for word in words:
        if word[:1] in ("-", "+") and not word.startswith("--"):
            on, named = word[0] == "-", "o" in word
            if "e" in word:
                active["errexit"] = on
        elif named and word.lower().replace("_", "") in active:
            active[word.lower().replace("_", "")] = on


def _ends_in_failure(words: Sequence[str]) -> bool:
    words = [word for word in words if word != "{"]
    return bool(words) and (words[0] in ("false", "throw") or (words[0] in ("exit", "return") and words[-1] != "0"))


def hides_failure(command: Sequence[str]) -> Optional[str]:
    """Why the text of a shell call can turn a failure into exit code 0, or ``None``.

    Commands that fail on purpose, such as ``|| exit 1``, and ``exit $?`` are recognised."""
    call = _shell_text(command)
    if call is None:
        return None
    kind, text, flags = call
    if len(text) > MAX_TEXT:
        return None
    # Inspect one directly nested shell without treating quoted grep patterns as commands.
    first = text.split(maxsplit=1)
    if kind == "posix" and first and first[0].split("/")[-1] in _POSIX:
        try:
            nested = _shell_text(shlex.split(text))
        except ValueError:
            nested = None
        if nested and nested[0] == "posix":
            warning = _warning(*nested)
            if warning:
                return warning
    return _warning(kind, text, flags)


def _warning(kind: str, text: str, flags: List[str]) -> Optional[str]:
    active = {"errexit": False, "pipefail": False}
    _set_options(flags, active)
    parts = list(_simple_commands(kind, text))
    last = next((words for _, words in reversed(parts) if words and words[0] not in _CLOSING), [])
    keeps_status = last[:1] == ["exit"] and "$" in " ".join(last)
    keeps_pipe = keeps_status and re.search("pipestatus|lastexitcode", text, re.IGNORECASE)
    # `wait ID` returns the exit code of that job. With several jobs, those of the others are lost.
    waits = sum(operator == "&" for operator, _ in parts) == 1 and any(
        len(words) == 2 and words[0] == "wait" and words[1][0] in "$%" for _, words in parts)
    reasons: List[str] = []
    before: List[str] = []  # the last simple command
    joined = ""
    for index, (operator, words) in enumerate(parts):
        joined = joined if joined not in ("", "(", ")") else operator
        if operator == "&" and kind == "posix" and before and not waits:
            reasons.append("a background command can fail without changing the shell exit code")
        if not words:
            continue
        if joined in ("|", "|&") and not active["pipefail"] and not keeps_pipe:
            reasons.append(PIPE)
        elif joined == "||":
            grouped = words[0] == "{" or operator == "("
            for later, (link, other) in enumerate(parts[index:]):
                if later and (link == ")" or other[:1] == ["}"] if grouped else link != "&&"):
                    reasons.append(FALLBACK)
                    break
                if _ends_in_failure(other):
                    break
            else:
                reasons.append(FALLBACK)
        elif joined == ";" and before and not active["errexit"] and words[0] not in _CONTINUES:
            # `A=1 t` runs t in a POSIX shell. In PowerShell a value can go on after a space: `$x= 'a' + 'b'`.
            assigned = all(_ASSIGNMENT.match(word) for word in (before if kind == "posix" else before[:1]))
            quiet = before[0].lower() in _QUIET or assigned or before[1:2] == ["="]
            saved = _ends_in_failure(words) or (
                keeps_status and re.search(r"\$\?|status|lastexitcode", " ".join(words), re.IGNORECASE))
            if not quiet and not saved:
                reasons.append(SEQUENCE)
        joined = ""
        if words[0] in _CLOSING:
            continue
        while words and words[0] in _LEADING:
            words = words[1:]
        if words:
            before = words
            if words[0] in ("set", "setopt"):
                _set_options(words, active)
    return "; ".join(dict.fromkeys(reasons)) or None
