"""How a stored command is shown: recognizable secrets masked, home folders as ``~`` (DEC-086).

This lowers the risk; it is no secret detector. Every rule looks at the complete word, with the words before
it, and says from where to where it would mask. What is masked is the union: no rule switches another one off,
and none sees a word that was cut already. An exception belongs to one rule and takes away only what that rule says.
"""
from __future__ import annotations

import os
import re
import shlex
from functools import lru_cache
from typing import Iterator, List, NamedTuple, Optional, Sequence, Tuple, Union

MASK = "[masked]"
Range = Tuple[int, int]


def _replace(text: str, secrets: Sequence[Range], homes: Sequence[Range] = (), home_mark: str = "~") -> str:
    """``text`` with the union of the ranges replaced. Where a secret and a home folder overlap, it is a secret."""
    joined: List[Tuple[int, int, str]] = []
    for start, end, mark in sorted([(*item, MASK) for item in secrets] + [(*item, home_mark) for item in homes]):
        if joined and start < joined[-1][1] + (mark == joined[-1][2] == MASK):
            first, last, other = joined.pop()
            start, end, mark = first, max(last, end), MASK if MASK in (mark, other) else mark
        joined.append((start, end, mark))
    parts, position = [], 0
    for start, end, mark in joined:
        parts += [text[position:start], mark]
        position = end
    return "".join(parts) + text[position:]


# ------------------------------------------------------------------ what a secret looks like

_BEGINS = r"(?:\b|(?<=\W-[A-Za-z])|(?<=\A-[A-Za-z]))"  # also directly after an option of one letter
_SECRETS = tuple(re.compile(pattern, flags) for pattern, flags in (
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
    (r"\A(?:(?!-----BEGIN).)*-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL),
    (r"(?:gh[pousr]_|github_pat_|glpat-|xox[a-z]-|" + _BEGINS + r"(?:sk-|pypi-))[A-Za-z0-9_-]{12,}", 0),
    (r"AKIA[A-Z0-9]{16,}", 0),
    (_BEGINS + r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*", 0),
    (r"(?<=://)[^\s/@]+(?=@)", 0),
    (r"(?<=\bbearer )[^\s\"']+", re.IGNORECASE),
    (r"(?<=\bbasic )[A-Za-z0-9+/=]{8,}", re.IGNORECASE),
))
_LABEL = re.compile(  # for output; bounded repeats, because it can hold one very long line
    r"([A-Za-z0-9_-]{0,40}(?:password|passwd|secret|token|credentials?|api[_-]?key|access[_-]?key)[A-Za-z0-9_-]{0,40})[\"']?"
    r"(\s*[:=]\s*|\s+(?=\S))", re.IGNORECASE)
_LABELLED = re.compile(r"\"[^\"]*\"|'[^']*'|[^\s\"']+")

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


def _formats(text: str, patterns: Sequence["re.Pattern[str]"]) -> List[Range]:
    return [match.span() for pattern in patterns for match in pattern.finditer(text)]


def mask(text: str) -> str:
    """``text``, the output of a command, with recognizable secrets replaced."""
    found, done = _formats(text, _SECRETS), 0
    for label in _LABEL.finditer(text):
        # "token expected" in an error message is not a secret; "--token VALUE" is.
        if label.end() >= done and secret_name(label.group(1)) and (label.group(2).strip() or label.group(1).startswith("--")):
            value = _LABELLED.match(text, label.end())
            if value:
                found.append(value.span())
                done = value.end()
    return _replace(text, found)


# ------------------------------------------------------------------ one word

_NAME_BEFORE = re.compile(r"[A-Za-z0-9_.-]+\Z")
_SCHEME = re.compile(_BEGINS + r"(?:bearer\s+|basic\s+(?=[A-Za-z0-9+/=]{8}))(?=\S)", re.IGNORECASE)
_NOT_SPACE = re.compile(r"\S")


def _name_before(word: str, end: int) -> str:
    """The name that ends at ``end``, as in ``{"token": x}``, ``TOKEN+=x`` and ``${TOKEN:-x}``."""
    found = _NAME_BEFORE.search(word[max(0, end - 100):end].rstrip(" \t\"'])+?:!=\\"))
    return found.group(0) if found else ""


def _named(word: str, start: int = 0, header: bool = False) -> int:
    """Where the value of the first secret name after ``start`` begins; the length of the word when there is none.
    ``test_a.py::test_token::case`` is a name of pytest or C++, but in a ``header`` no colon is one."""
    for sign in re.finditer(r"[=:]", word[start:]):
        end = start + sign.end()
        if sign.group() == ":" and not header and (word[end:end + 1] == ":" or word[end - 2:end - 1] == ":"):
            continue
        if secret_name(_name_before(word[max(start, end - 101):end], min(end - start, 101) - 1)):
            value = _NOT_SPACE.search(word, end)
            return value.start() if value else len(word)
    return len(word)


def _url_login(word: str) -> List[Range]:
    """A name or password in a URL. It can hold any character, so it ends at the last ``@``."""
    last, position = word.rfind("@"), 0
    while True:
        start = word.find("://", position) + 3
        if start < 3 or start > last:
            return []
        stop = re.compile(r"[:@/?#\s]").search(word, start)
        if stop and stop.group() in ":@" and last > start:
            return [(start, last)]
        position = start


# Where the name of an account begins. It ends at the next separator and can hold spaces.
_ACCOUNTS = re.compile(r"(?:(?:/mnt|/cygdrive)?/[a-z]|/var)?/(?:home|Users)/+|[A-Za-z]:[\\/]{1,2}(?i:users)[\\/]+")
_ACCOUNT_NAME = re.compile(r"(?:[^/\\:]|:(?![/\\]|[A-Za-z]:[/\\]))+")
# A path begins here: not inside another one (``tests/home/x``) or in the address of a web page, but also
# directly after an option (``-I/home/x``), the host of a URL, or another slash.
_PATH_START = re.compile(r"(?:\A|[^\w.~/\\-]|(?:\A|[^\w.~/:\\-])/+|(?:\A|[\s'\"=])--?[A-Za-z]+|(?<!http)(?<!https)://[^/\s]*)\Z")


def _homes(word: str) -> Iterator[Range]:
    home = os.path.expanduser("~").rstrip("/\\")
    for begin in ([_own_home(home)] if len(home) > 2 else []) + [_ACCOUNTS]:  # not "/" or "C:", as in some containers
        match = begin.search(word)
        while match:
            name = _ACCOUNT_NAME.match(word, match.end()) if begin is _ACCOUNTS else match
            position = match.start() + 1
            if name and _PATH_START.search(word[max(0, match.start() - 60):match.start()]):
                position = name.end()
                yield match.start(), position
            match = begin.search(word, position)


@lru_cache(maxsize=4)
def _own_home(home: str) -> "re.Pattern[str]":
    return re.compile(re.escape(home) + r"(?![\w.-])", re.IGNORECASE if os.name == "nt" else 0)


# ------------------------------------------------------------------ the words of a command

_OP = "\0"  # in front of an operator of the shell; no argument can hold it
_SHELLS = re.compile(r"(?:.*[/\\])?(?:ba|z|da|k|a|fi)?sh(?:\.exe)?\Z", re.IGNORECASE | re.DOTALL)
_HEADER = re.compile(r"-[A-Za-z]*H|--?(?:[A-Za-z]+-)*[Hh]eaders?")
_HEADER_IN_WORD = re.compile(r"-[A-Za-z]*?H|--?(?:[A-Za-z]+-)*[Hh]eaders?=")
_LOGIN = re.compile(r"-[A-Za-z]*[uU]|--(?:proxy-)?user(?:name)?")
_LOGIN_IN_WORD = re.compile(r"-[#0-9fgGijJkLlnNOpqRsSvV]*[uU]|--(?:proxy-)?user(?:name)?=")
_CONTAINERS = re.compile(r"(?:.*[/\\])?(?:docker|podman|nerdctl)(?:-compose)?(?:\.exe)?\Z", re.IGNORECASE | re.DOTALL)
# After any other option the next word can be the image, so what follows belongs to the program in it.
_WITH_VALUE = re.compile(r"-[cefhlmpuvwH]|--(?:add-host|cap-add|cap-drop|context|cpus|device|entrypoint|env|env-file|file|gpus|host|hostname|ipc|"
                         r"label|memory|mount|name|net|network|pid|platform|project-name|publish|pull|restart|security-opt|shm-size|tmpfs|"
                         r"ulimit|user|userns|volume|workdir)")


def _is_value(words: Sequence[str], index: int) -> bool:
    """Whether the whole word is the value of a secret: ``--token VALUE``, ``TOKEN = VALUE``, ``set TOKEN VALUE``."""
    before, earlier = words[index - 1] if index else "", words[index - 2] if index > 1 else ""
    return (before.startswith("-") and not re.search(r"[=:\s].", before) and secret_name(before)
            or before in ("=", "==", "!=", ":", ":=", "+=") and secret_name(earlier)
            or before[-1:] in ("=", ":") and secret_name(_name_before(before, len(before) - 1))
            or re.search(r"(?i)\bbearer\Z", before[-10:]) is not None
            or re.search(r"(?i)\bbasic\Z", before[-10:]) is not None and re.fullmatch(r"[A-Za-z0-9+/=]{8,}", words[index]) is not None
            or earlier == "set" and secret_name(before))


def _is_user_id(words: Sequence[str], index: int, value: str) -> bool:
    """``docker run -u 1000:1000``, before the image: the option is a user and a group, no login."""
    if not re.fullmatch(r"[0-9]+:[0-9]+", value):
        return False
    words = words[max(0, index - 100):index]
    start = max((place + 1 for place, word in enumerate(words) if word.startswith(_OP)), default=0 if index <= 100 else len(words))
    while start < len(words) and re.match(r"(?:sudo|env)\Z|[A-Za-z_][A-Za-z0-9_]*=", words[start]):
        start += 1
    if start == len(words) or not _CONTAINERS.match(words[start]):
        return False
    plain = [word for before, word in zip(words[start:], words[start + 1:]) if not word.startswith("-") and not _WITH_VALUE.fullmatch(before)]
    return plain in (["run"], ["exec"], ["create"], *(["container", name] for name in ("run", "exec", "create")), ["compose", "run"], ["compose", "exec"])


def _secrets(words: Sequence[str], index: int, depth: int = 0) -> List[Range]:
    """What to mask in the word: what each rule says about the complete word."""
    word, before = words[index], words[index - 1] if index else ""
    scheme, starts = _SCHEME.search(word), [_named(word)]  # all of these values end with the word
    if _is_value(words, index):
        starts.append(0)
    if scheme:
        starts.append(scheme.end())
    # An option before the word and one at its start are two rules: after ``-u``, ``-Hello:x`` is a login too.
    for alone, joined, header in ((_HEADER, _HEADER_IN_WORD, True), (_LOGIN, _LOGIN_IN_WORD, False)):
        inside = joined.match(word)
        for start in ([0] if alone.fullmatch(before) else []) + ([inside.end()] if inside else []):
            colon = word.find(":", start)
            if header:
                starts += [_named(word, start, True), _named(word, 0, True)]
            elif colon >= 0 and not _is_user_id(words, index, word[start:]):
                starts.append(colon + 1 if word[colon + 1:] else start)  # a key is often the name, with an empty password
    if depth < 3 and re.search(r"\s", word):  # it can be a command for another program, as after ``ssh host``
        inner = _split(word)
        plain = [item.text for item in inner]
        for place, item in enumerate(inner):
            found = [] if item.text.startswith(_OP) else _secrets(plain, place, depth + 1)
            if found:  # where it ends is not clear
                first = min(found)[0]
                starts.append(item.start + (first if word.startswith(item.text[:first], item.start) else 0))
                break
    start = min(starts)
    return [(start, len(word))] * (start < len(word)) + _formats(word, _SECRETS[:5]) + _url_login(word)


def _is_script(words: Sequence[str], index: int) -> bool:
    """``sh -c WORD``. With an option before the shell its name may be a value (``--name sh -c WORD``), so then it is not certain."""
    place = index - 1
    if place < 1 or not re.fullmatch(r"-[A-Za-z]*c", words[place]):
        return False
    while place > max(0, index - 20) and (words[place].startswith("-") or words[place - 1] in ("-o", "-O")):
        place -= 1
    return _SHELLS.match(words[place]) is not None and not (place and words[place - 1].startswith("-"))


def _hide_words(words: Sequence[str], home_mark: Optional[str]) -> List[str]:
    """Each word with its secrets masked. The script of a shell is no word but text with words of its own."""
    found = []
    for index, word in enumerate(words):
        if word.startswith(_OP):  # only ``TOKEN=(a b)`` is a value
            found.append(MASK if word.startswith(_OP + "(") and words[max(0, index - 1)][-1:] == "=" and _is_value(words, index) else word)
        elif _is_script(words, index):
            found.append(_hide_text(word, home_mark))
        else:
            found.append(_replace(word, _secrets(words, index), list(_homes(word)) if home_mark is not None else (), home_mark or ""))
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
