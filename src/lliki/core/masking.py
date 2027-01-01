"""How a stored command is shown: recognizable secrets masked, home folders as ``~`` (DEC-086).

This lowers the risk; it is no secret detector. The words of a command are judged one by one, because
there the end of a value is known: it is the end of the word. A command that exists only as text is
split into words first. Where the end of a value is not clear in that text, everything after it is masked.
"""
from __future__ import annotations

import os
import re
import shlex
from functools import lru_cache
from typing import List, NamedTuple, Optional, Sequence, Union

MASK = "[masked]"

# ------------------------------------------------------------------ what a secret looks like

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
_LABELLED = re.compile(  # for output; bounded repeats, because it can hold one very long line
    r"([A-Za-z0-9_-]{0,40}(?:password|passwd|secret|token|credentials?|api[_-]?key|access[_-]?key)[A-Za-z0-9_-]{0,40}[\"']?"
    r"(?:\s*[:=]\s*|\s+(?=\S)))(\"[^\"]*\"|'[^']*'|[^\s\"']+)", re.IGNORECASE)

_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
_SECRET_NAME = re.compile(r"password|passwd|passphrase|passcode|secret|credential|authorization|"
                          r"(?:api|access|auth|private|encryption|signing|master|account|storage|shared|license|ssh|deploy)key")
_SECRET_LAST = {"auth", "cookie", "cookies", "creds", "jwt", "pass", "pwd"}
_TOKEN = re.compile(r"token(?!i[sz])")  # not tokenizer, tokenise
_MEASURES = {"budget", "count", "counts", "length", "limit", "limits", "mode", "size", "timeout", "ttl", "type", "usage"}
_AMOUNTS = {"avg", "max", "maximum", "min", "minimum", "n", "num", "total"}


@lru_cache(maxsize=1024)
def secret_name(name: str) -> bool:
    """Whether the value of the option, variable or header ``name`` is a secret. The whole name decides:
    ``--api-token`` is one, ``--tokenizer``, ``--token-count`` and ``--max-tokens`` are none."""
    words = [word.lower() for word in _WORDS.findall(name)]
    if not words or words[-1] in _MEASURES or name in ("PWD", "OLDPWD"):
        return False
    if _SECRET_NAME.search("".join(words)) or words[-1] in _SECRET_LAST:
        return True
    return any(_TOKEN.search(word) for word in words) and not _AMOUNTS & set(words)


def mask(text: str) -> str:
    """``text``, the output of a command, with recognizable secrets replaced."""
    for pattern in _SECRETS:
        text = pattern.sub(MASK, text)

    def labelled(match: "re.Match[str]") -> str:
        label = match.group(1)
        # "token expected" in an error message is not a secret; "--token VALUE" is.
        if not secret_name(label) or not re.search(r"[:=]\s*$", label) and not label.startswith("--"):
            return match.group(0)
        return label + MASK

    return _LABELLED.sub(labelled, text)


# ------------------------------------------------------------------ one word

_NAME_BEFORE = re.compile(r"[A-Za-z0-9_.-]+\Z")
_SCHEME = re.compile(r"\b(?:bearer\s+|basic\s+(?=[A-Za-z0-9+/=]{8}))(?=\S)", re.IGNORECASE)


def _name_before(word: str, end: int) -> str:
    """The name that ends at ``end``, as in ``{"token": x}``, ``TOKEN+=x`` and ``${TOKEN:-x}``."""
    found = _NAME_BEFORE.search(word[max(0, end - 100):end].rstrip(" \t\"'])+?:!=\\"))
    return found.group(0) if found else ""


def _value_start(word: str, header: bool = False) -> int:
    """Where the first secret value begins in ``word``; its length when there is none. ``test_a.py::test_token::case``
    is a name of pytest or C++, but in a ``header`` no colon is one."""
    found = len(word)
    for sign in re.finditer(r"[=:]", word):
        end = sign.end()
        if sign.group() == ":" and not header and (word[end:end + 1] == ":" or word[end - 2:end - 1] == ":"):
            continue
        value = word[end:].lstrip()
        if value and secret_name(_name_before(word, end - 1)):
            found = len(word) - len(value)
            break
        if not value:
            break
    scheme = _SCHEME.search(word, 0, found)
    return scheme.end() if scheme else found


def _without_login(word: str) -> str:
    """A name or password in a URL. It can hold any character, so it ends at the last ``@``."""
    last, position = word.rfind("@"), 0
    while True:
        start = word.find("://", position) + 3
        if start < 3 or start > last:
            return word
        stop = re.compile(r"[:@/?#\s]").search(word, start)
        if stop and stop.group() in ":@" and last > start:
            return word[:start] + MASK + word[last:]
        position = start


# Where the name of an account begins. It ends at the next separator and can hold spaces.
_ACCOUNTS = re.compile(r"(?:(?:/mnt|/cygdrive)?/[a-z]|/var)?/(?:home|Users)/+|[A-Za-z]:[\\/]{1,2}(?i:users)[\\/]+")
_ACCOUNT_NAME = re.compile(r"(?:[^/\\:]|:(?![/\\]|[A-Za-z]:[/\\]))+")
# A path begins here: not inside another one (``tests/home/x``) or in the address of a web page, but also
# directly after an option (``-I/home/x``), the host of a URL, or another slash.
_PATH_START = re.compile(r"(?:\A|[^\w.~/\\-]|(?:\A|[^\w.~/:\\-])/+|(?:\A|[\s'\"=])--?[A-Za-z]+|(?<!http)(?<!https)://[^/\s]*)\Z")


def _without_homes(word: str, home_mark: str) -> str:
    home = os.path.expanduser("~").rstrip("/\\")
    for begin in ([_own_home(home)] if len(home) > 2 else []) + [_ACCOUNTS]:  # not "/" or "C:", as in some containers
        parts, done, position = [], 0, 0
        while True:
            match = begin.search(word, position)
            if match is None:
                break
            name = _ACCOUNT_NAME.match(word, match.end())
            if (name is None and begin is _ACCOUNTS) or not _PATH_START.search(word[max(0, match.start() - 60):match.start()]):
                position = match.start() + 1
                continue
            parts += [word[done:match.start()], home_mark]
            done = position = name.end() if name else match.end()
        word = "".join(parts) + word[done:]
    return word


@lru_cache(maxsize=4)
def _own_home(home: str) -> "re.Pattern[str]":
    return re.compile(re.escape(home) + r"(?![\w.-])", re.IGNORECASE if os.name == "nt" else 0)


def _hide_word(word: str, home_mark: Optional[str], start: Optional[int] = None) -> str:
    """``word`` with its secrets masked. ``start``: where a value begins that the option before it tells of."""
    start = min(_value_start(word), len(word) if start is None else start)
    hidden, rest = word[:start], MASK if start < len(word) else ""
    for pattern in _SECRETS[:5]:  # the others are for running text, where a value ends at a space
        hidden = pattern.sub(MASK, hidden)
    hidden = _without_login(hidden)
    return (_without_homes(hidden, home_mark) if home_mark is not None else hidden) + rest


# ------------------------------------------------------------------ the words of a command

_OP = "\0"  # in front of an operator of the shell; no argument can hold it
_SHELLS = re.compile(r"(?:.*[/\\])?(?:ba|z|da|k|a|fi)?sh(?:\.exe)?\Z", re.IGNORECASE | re.DOTALL)


def _is_value(words: Sequence[str], index: int) -> bool:
    """Whether the whole word is the value of a secret: ``--token VALUE``, ``TOKEN = VALUE``, ``set TOKEN VALUE``."""
    before, earlier = words[index - 1] if index else "", words[index - 2] if index > 1 else ""
    if before.startswith("-"):
        return secret_name(before) and not re.search(r"[=:\s].", before) or before[-1] in "=:" and secret_name(before)
    if before in ("=", "==", "!=", ":", ":=", "+="):
        return secret_name(earlier)
    if before[-1:] in ("=", ":"):
        return secret_name(_name_before(before, len(before) - 1))
    return (before.lower() == "bearer" or before.lower() == "basic" and re.fullmatch(r"[A-Za-z0-9+/=]{8,}", words[index]) is not None
            or earlier == "set" and secret_name(before))


_HEADER = re.compile(r"-[A-Za-z]*H|--?(?:[A-Za-z]+-)*[Hh]eaders?")
_HEADER_IN_WORD = re.compile(r"-[A-Za-z]*?H|--?(?:[A-Za-z]+-)*[Hh]eaders?=")
_LOGIN = re.compile(r"-[A-Za-z]*[uU]|--(?:proxy-)?user(?:name)?")
_LOGIN_IN_WORD = re.compile(r"-[#0-9fgGijJkLlnNOpqRsSvV]*[uU]|--(?:proxy-)?user(?:name)?=")
_CONTAINERS = {"docker", "podman", "nerdctl", "docker-compose", "podman-compose"}
_RUNS = {"container", "compose", "create", "exec", "run", "up"}


def _is_user_id(words: Sequence[str], index: int, value: str) -> bool:
    """``docker run -u 1000:1000``, before the image: there the option is a user and a group, no login."""
    if not re.fullmatch(r"[0-9]+:[0-9]+", value):
        return False
    for start in range(index - 1, -1, -1):
        if re.sub(r"(?i)^.*[/\\]|\.exe$", "", words[start]).lower() in _CONTAINERS:
            between = words[start + 1:index]
            return all(word.startswith("-") or word in _RUNS or (before.startswith("-") and "=" not in before)
                       for before, word in zip([""] + list(between), between))
    return False


def _told_by_option(words: Sequence[str], index: int) -> Optional[int]:
    """Where a secret begins in the word because of the option before it or at its start; ``None`` when that
    says nothing. This comes before every rule for the text of the word."""
    word, before = words[index], words[index - 1] if index else ""
    inside = _HEADER_IN_WORD.match(word)
    if _HEADER.fullmatch(before) or inside:
        start = inside.end() if inside else 0
        return min(_value_start(word, True), start + _value_start(word[start:], True))
    inside = _LOGIN_IN_WORD.match(word)
    if _LOGIN.fullmatch(before) or inside:
        start = inside.end() if inside else 0
        colon = word.find(":", start)
        if colon < 0 or _is_user_id(words, index, word[start:]):
            return None
        return colon + 1 if word[colon + 1:] else start  # a key is often the name, with an empty password
    return None


def _hide_words(words: Sequence[str], home_mark: Optional[str]) -> List[str]:
    """Each word with its secrets masked. This is the order of the rules, and the first that knows where a
    secret begins wins; one that finds an earlier place only hides more:

    1. the word is the value of a secret name before it (``--token VALUE``);
    2. the option says what the word is: a header, or a name and password (:func:`_told_by_option`);
    3. it is the script of a shell, so it has words of its own;
    4. the text of the word: a secret name with ``=`` or ``:``, then known formats, a login in a URL, home folders.
    """
    found, shell = [], False
    for index, word in enumerate(words):
        before = words[index - 1] if index else ""
        if word.startswith(_OP):  # only ``TOKEN=(a b)`` is a value
            found.append(MASK if word.startswith(_OP + "(") and before[-1:] == "=" and _is_value(words, index) else word)
        elif word and _is_value(words, index):
            found.append(MASK)
        elif shell and re.fullmatch(r"-[A-Za-z]*c", before):
            found.append(_hide_text(word, home_mark))
        else:
            found.append(_hide_word(word, home_mark, _told_by_option(words, index)))
        shell = shell or _SHELLS.match(word) is not None
    return found


# ------------------------------------------------------------------ a command that is only text

class _Word(NamedTuple):
    start: int
    end: int
    text: str  # without its quotes
    clear: bool  # its end is known


_SPACE = re.compile(r"(?:\\\r?\n|[^\S\n])+")
_OPERATOR = re.compile(r"[\n;|&()<>]+")
_PIECE = re.compile(r"'([^']*)'|\"((?:[^\"\\]|\\.)*)\"|\\([^\w])|([^\s'\"\\;|&()<>]+|\\)", re.DOTALL)
_EXPANSION = re.compile(r"`|\$[({'\"]")


def _split(text: str) -> List[_Word]:
    """``text`` as a shell splits it. A backslash before a letter stays, as in a Windows path."""
    words, position = [], 0
    while position < len(text):
        space = _SPACE.match(text, position)
        if space:
            position = space.end()
            continue
        operator = _OPERATOR.match(text, position)
        if operator:
            words.append(_Word(position, operator.end(), _OP + operator.group(), True))
            position = operator.end()
            continue
        start, parts, clear = position, [], True
        while position < len(text):
            piece = _PIECE.match(text, position)
            if piece:
                single, double, escaped, plain = piece.groups()
                if double is not None:
                    double = re.sub(r"\\([\"\\$`])", r"\1", double)
                parts.append(next(part for part in (single, double, escaped, plain) if part is not None))
                position = piece.end()
            elif text[position] in "'\"":  # never closed
                parts.append(text[position + 1:])
                position, clear = len(text), False
            else:
                break
        clear = clear and not _EXPANSION.search(text[start:position + 1]) and not (text[position:position + 1] == "(")
        words.append(_Word(start, position, "".join(parts), clear))
    return words


def _hide_text(text: str, home_mark: Optional[str]) -> str:
    words = _split(text)
    document = text.find("<<")  # from here on the lines are text and no words
    plain = [word.text for word in words]
    parts, position = [], 0
    for index, (word, hidden) in enumerate(zip(words, _hide_words(plain, home_mark))):
        if hidden == word.text:
            continue
        raw = text[word.start:word.end]
        parts += [text[position:word.start], hidden if raw == word.text else _quoted(hidden)]
        position = word.end
        before = plain[index - 1] if index else ""
        if MASK in hidden and (not word.clear or 0 <= document < word.start or before[-1:] in ("=", ":") or before.lower() == "set"
                               or (index > 1 and plain[index - 2] == "set")):
            return "".join(parts)
    return "".join(parts) + text[position:]


# What stands for a mask and for the home folder while a word is quoted: both need no quotes.
_PLAIN_MASK, _PLAIN_HOME = "LLIKI0MASKED0LLIKI", "LLIKI0HOME0LLIKI"


def _quoted(word: str) -> str:
    return shlex.quote(word.replace(MASK, _PLAIN_MASK)).replace(_PLAIN_MASK, MASK)


# ------------------------------------------------------------------ for the other modules

def shown_words(command: Sequence[str]) -> List[str]:
    """:func:`shown` for each word of ``command``."""
    return _hide_words(command, "~")


def shown(command: Union[str, Sequence[str]]) -> str:
    """How a stored command is printed, everywhere except for ``task verify status``, ``run`` and
    ``rerun``, whose reader has to see what runs."""
    text = _hide_text(command, _PLAIN_HOME) if isinstance(command, str) else " ".join(map(_quoted, _hide_words(command, _PLAIN_HOME)))
    return text.replace(_PLAIN_HOME, "~")


def masked(command: Union[str, Sequence[str]]) -> str:
    """The text of ``command`` to store: secrets masked, home folders as they are."""
    return _hide_text(command, None) if isinstance(command, str) else " ".join(map(_quoted, _hide_words(command, None)))


def cut(text: str, limit: int) -> str:
    """The first ``limit`` characters of a shown command, or fewer: a mask is never cut in two."""
    start = text.rfind("[", max(0, limit - len(MASK) + 1), limit)
    return text[:start] if start >= 0 and text.startswith(MASK, start) else text[:limit]


def lossy(text: str) -> bool:
    """Whether the shown command ``text`` can stand for more than one command: a secret or a home folder
    was replaced in it. So it does not tell two commands apart, and nothing may be joined by it."""
    return MASK in text or re.search(r"~(?!\w)", text) is not None
