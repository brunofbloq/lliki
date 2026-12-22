"""Shared Markdown document-creation engine.

This module owns input capture (inline, file, stdin, terminal), title
resolution, filename generation, rendering, privacy and indexing policy.
Everything is deterministic and offline; templates are data, never code.
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, TextIO, Tuple

from . import config as cfg
from . import doctemplates as dtpl
from . import taskids
from .fsutil import PathSafetyError, atomic_write, file_lock, safe_join, safe_relative
from .gitinfo import exclude_locally
from .indexing import refresh_folder

MAX_INPUT_BYTES = 2 * 1024 * 1024


def _decode(data: bytes, label: str) -> str:
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError(f"{label} is larger than {MAX_INPUT_BYTES // (1024 * 1024)} MiB; refusing to capture it")
    try:
        text = data.decode("utf-8-sig")  # a BOM is dropped (LL-007)
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} is not valid UTF-8 text ({exc.reason})") from exc
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_file_text(path: str) -> str:
    source = Path(path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")
    return _decode(source.read_bytes(), str(source))


def read_stdin_text(stream: Optional[TextIO] = None) -> str:
    """Whole stdin as UTF-8. Reads the byte buffer so a legacy console code
    page (for example cp1252 on Windows pipes) never mangles the content."""
    stream = stream or sys.stdin
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        return _decode(buffer.read(MAX_INPUT_BYTES + 1), "stdin")
    return _decode(stream.read().encode("utf-8"), "stdin")


def read_tty_text(prompt: str, stream: Optional[TextIO] = None) -> str:
    """Multiline terminal input until end-of-input. The prompt goes to stderr
    so stdout stays machine-readable."""
    print(prompt, file=sys.stderr, flush=True)
    stream = stream or sys.stdin
    return _decode(stream.read().encode("utf-8"), "terminal input")


# ====================================================================== engine

KIND_FOLDER = cfg.SECTION_FOR_KIND
KIND_STATUS = {"note": "", "task": "planned", "exploratory": "active", "doc": ""}
MAX_TITLE = 120
MAX_SLUG = 60
MAX_FILENAME = 140

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_H1 = re.compile(r"^ {0,3}#[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_MARKER = re.compile(r"^\s*(?:#{1,6}|[>\-*+]|\d+[.)])\s+")
_FRONT = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10)),
}
_INVALID_NAME_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')


@dataclass
class CreateOptions:
    kind: str
    text: Optional[str] = None
    file: Optional[str] = None
    use_stdin: bool = False
    title: Optional[str] = None
    template: Optional[str] = None
    tags: Optional[List[str]] = None
    priority: Optional[str] = None
    prefix: Optional[str] = None
    filename: Optional[str] = None
    index: Optional[bool] = None
    private: Optional[bool] = None
    dry_run: bool = False
    title_only: bool = False
    task_id: Optional[str] = None


@dataclass
class Title:
    text: str
    source: str  # explicit | heading | filename | first-line | generated
    line: Optional[int] = None  # body line that became the title and may be dropped
    complete: bool = False  # the whole line is the title (nothing truncated)


# ---------------------------------------------------------------------- input

def capture_input(options: CreateOptions, *, stdin: Optional[TextIO] = None, interactive: Optional[bool] = None) -> Tuple[str, Optional[str]]:
    """Content and the stem of its source file name (if any).

    Exactly one source is used: inline text, ``--file``, ``--stdin`` or, for a
    bare ``-n`` in a terminal, multiline input. A bare ``-n`` without a
    terminal is refused instead of waiting for input that may never come."""
    if options.title_only:
        if not (options.title or "").strip():
            raise ValueError("A title is required")
        return "", None
    sources = [bool(options.text), bool(options.file), options.use_stdin]
    if sum(sources) > 1:
        raise ValueError("Use only one input source: inline text, --file or --stdin")
    if options.file:
        return read_file_text(options.file), Path(options.file).stem
    if options.use_stdin:
        return read_stdin_text(stdin), None
    if options.text:
        return options.text.replace("\r\n", "\n").replace("\r", "\n"), None
    if interactive is None:
        interactive = sys.stdin.isatty()
    if not interactive:
        raise ValueError("No input: pass text, --file or --stdin (a bare -n needs an interactive terminal)")
    end = "Ctrl-Z then Enter" if os.name == "nt" else "Ctrl-D"
    text = read_tty_text(f"Enter the {options.kind}; finish with {end}.", stdin)
    if not text.strip():
        raise ValueError("Empty input; nothing was created")
    return text, None


# ---------------------------------------------------------------- text helpers

def make_slug(text: str, limit: int = MAX_SLUG) -> str:
    """ASCII slug; accents are folded (``Investigação`` -> ``investigacao``).
    Empty when nothing slug-able remains (for example CJK-only titles)."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    if len(slug) > limit:
        slug = slug[:limit].rsplit("-", 1)[0] if "-" in slug[:limit] else slug[:limit]
    return slug.strip("-")


def _clean_title(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip().replace('"', "'").replace("\\", "/")
    return text[:MAX_TITLE].rstrip()


def split_body_frontmatter(content: str) -> Tuple[Dict[str, str], str]:
    """Leading YAML-ish front matter of supplied content, and the rest."""
    match = _FRONT.match(content)
    if not match:
        return {}, content
    data: Dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip():
            data[key.strip()] = value.strip().strip('"').strip("'")
    return data, content[match.end():]


def iter_outside_fences(lines: List[str]):
    """Yield ``(index, line)`` for lines that are not inside fenced code."""
    fence: Optional[str] = None
    for index, line in enumerate(lines):
        match = _FENCE.match(line)
        if fence is None:
            if match:
                fence = match.group(1)
                continue
            yield index, line
        elif match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not line.strip().strip(fence[0]):
            fence = None


def resolve_title(body: str, explicit: Optional[str], stem: Optional[str], fm_title: Optional[str], kind: str, now: datetime) -> Title:
    """``--title`` > first H1 outside code > filename stem > first text line > generated."""
    if explicit and explicit.strip():
        return Title(_clean_title(explicit), "explicit")
    lines = body.split("\n")
    for index, line in iter_outside_fences(lines):
        match = _H1.match(line)
        if match and match.group(1).strip():
            return Title(_clean_title(match.group(1)), "heading", index, True)
    if fm_title:
        return Title(_clean_title(fm_title), "front-matter")
    if stem and stem.strip():
        humanized = re.sub(r"[-_]+", " ", stem).strip()
        if humanized:
            return Title(_clean_title(humanized[:1].upper() + humanized[1:]), "filename")
    for index, line in iter_outside_fences(lines):
        if not line.strip():
            continue
        marker = _MARKER.match(line)
        text = _MARKER.sub("", line, count=1).strip()
        if not text:
            continue
        short = text if len(text) <= 80 else (text[:80].rsplit(" ", 1)[0] or text[:80])
        return Title(_clean_title(short), "first-line", None if marker else index, short == text and not marker)
    return Title(f"{kind.capitalize()} {now.strftime('%Y-%m-%d %H%M')}", "generated")


# --------------------------------------------------------------- composition

def _h1_line(rendered: str, title: str) -> bool:
    wanted = title.strip().lower()
    for _, line in iter_outside_fences(rendered.split("\n")):
        match = _H1.match(line)
        if match and match.group(1).strip().lower() == wanted:
            return True
    return False


def compose(template: str, values: Mapping[str, str], body: str, title: Title) -> str:
    """Render the template and place the user's Markdown.

    * ``{body}`` in the template decides where the content goes.
    * Otherwise it follows the template's front matter and ``# {title}`` line;
      template sections that are only empty headings are then omitted.
    * A heading/first line that became the title is not repeated when the
      template already prints ``# {title}``."""
    head = dtpl.render(template, {**values, "body": ""})
    lines = body.split("\n")
    if title.line is not None and title.complete and _h1_line(head, values["title"]) and title.line < len(lines):
        del lines[title.line]
    body = "\n".join(lines).strip("\n")
    if "{body}" in template:
        text = dtpl.render(template, {**values, "body": body})
        if not body:
            text = re.sub(r"\n{3,}", "\n\n", text)
        return text.rstrip("\n") + "\n"
    if not body:
        return head.rstrip("\n") + "\n"
    front, rest = dtpl.split_frontmatter(head)
    rest_lines = rest.split("\n")
    first = next((i for i, line in enumerate(rest_lines) if line.strip()), None)
    title_line = ""
    first_h1 = _H1.match(rest_lines[first]) if first is not None else None
    if first_h1 and first_h1.group(1).strip().lower() == values["title"].strip().lower():
        title_line = rest_lines[first] + "\n\n"
        rest_lines = rest_lines[first + 1:]
    tail = "\n".join(rest_lines).strip("\n")
    skeleton_only = all(not line.strip() or re.match(r"^#{1,6}\s", line) for line in tail.split("\n"))
    out = front + ("\n" if front else "") + title_line + body + "\n"
    if tail and not skeleton_only:
        out += "\n" + tail + "\n"
    return out


def _set_frontmatter_key(text: str, key: str, value: str, *, replace: bool) -> str:
    front, rest = dtpl.split_frontmatter(text)
    if not front:
        return f"---\n{key}: {value}\n---\n\n{text}"
    pattern = re.compile(rf"^{re.escape(key)}:.*$", re.MULTILINE)
    if pattern.search(front):
        return text if not replace else pattern.sub(f"{key}: {value}", front, count=1) + rest
    closing = front.rfind("\n---")
    return front[: closing + 1] + f"{key}: {value}\n" + front[closing + 1:] + rest


# ------------------------------------------------------------------ filenames

def validate_filename(value: str) -> str:
    """A user-chosen file name: one safe ``.md`` component."""
    try:
        rel = safe_relative(value, label="file name")
    except PathSafetyError as exc:
        raise ValueError(str(exc)) from exc
    if len(rel.parts) != 1:
        raise ValueError(f"--filename must be a file name, not a path: {value!r}")
    name = rel.parts[0]
    if _INVALID_NAME_CHARS.search(name) or name.endswith((".", " ")):
        raise ValueError(f"Invalid file name {value!r}: avoid < > : \" | ? * and trailing dots/spaces")
    stem, dot, suffix = name.rpartition(".")
    if not dot:
        stem, suffix, name = name, "md", name + ".md"
    elif suffix.lower() != "md":
        raise ValueError(f"File name must end with .md: {value!r}")
    if not stem or stem.upper() in _WINDOWS_RESERVED or len(name) > MAX_FILENAME:
        raise ValueError(f"Invalid file name: {value!r}")
    return name


def build_filename(pattern: str, values: Mapping[str, str], fallback_slug: str) -> str:
    problem = cfg.check_filename_pattern(pattern)
    if problem:
        raise ValueError(f"Invalid filename_pattern {pattern!r}: {problem}")
    text = dtpl.render(pattern, {**values, "slug": values["slug"] or fallback_slug})
    text = re.sub(r"-{2,}", "-", text).strip("-. ")
    if not text.lower().endswith(".md"):
        text += ".md"
    return validate_filename(text)


# --------------------------------------------------------------------- engine

def _tags(tags: Optional[List[str]]) -> str:
    cleaned = []
    for tag in tags or []:
        tag = re.sub(r"\s+", " ", str(tag)).strip().replace('"', "'")
        if tag and tag not in cleaned:
            cleaned.append(tag)
    return ", ".join(f'"{tag}"' for tag in cleaned)


def create(
    root: Path,
    options: CreateOptions,
    *,
    config: Optional[Mapping[str, Any]] = None,
    now: Optional[datetime] = None,
    stdin: Optional[TextIO] = None,
    interactive: Optional[bool] = None,
) -> Dict[str, Any]:
    """Create one Markdown document. Never overwrites; ``dry_run`` writes nothing."""
    kind = cfg.normalize_kind(options.kind)
    now = now or datetime.now()
    config = config if config is not None else cfg.load_config()
    settings = cfg.document_options(config, kind)
    folder = safe_join(root, f"wiki/{KIND_FOLDER[kind]}", label="wiki folder")
    if not folder.is_dir():
        raise FileNotFoundError(f"Missing wiki folder: wiki/{KIND_FOLDER[kind]} (run lliki init/update first)")
    if kind != "task" and (options.priority or options.prefix):
        raise ValueError("--priority and --prefix apply to tasks only")
    priority = None
    if options.priority:
        priority = options.priority.strip().lower()
        if priority not in cfg.PRIORITIES:
            raise ValueError(f"Invalid priority {options.priority!r}; use one of: {', '.join(cfg.PRIORITIES)}")
    prefix = (options.prefix or config["tasks"]["prefix"]) if kind == "task" else None
    if prefix is not None and not re.match(r"^[A-Za-z][A-Za-z0-9]{0,15}$", prefix):
        raise ValueError(f"Invalid task prefix {prefix!r}: 1-16 letters/digits starting with a letter")
    width = int(config["tasks"]["index_width"])

    warnings: List[str] = []
    content, source_stem = capture_input(options, stdin=stdin, interactive=interactive)
    front, body = split_body_frontmatter(content)
    if front:
        warnings.append("front matter in the supplied content was not kept (only its title is used): " + ", ".join(sorted(front)))
    forced_name = validate_filename(options.filename) if options.filename else None
    # Explicit --filename stem outranks a --file name as the "filename stem" title source (DEC-037).
    forced_stem = forced_name.rpartition(".")[0] if forced_name else None
    title = resolve_title(body, options.title, forced_stem or source_stem, front.get("title"), kind, now)

    template = dtpl.resolve(root, kind, options.template, config)
    problems, _ = dtpl.validate_template_text(kind, template.text)
    if problems:
        raise ValueError(f"Template {template.name!r} ({template.source}) is invalid: " + "; ".join(problems))

    private = settings["private"] if options.private is None else options.private
    index = settings["auto_index"] if options.index is None else options.index
    if private and options.index:
        if options.private:
            raise ValueError("A private document cannot be indexed (indexes are tracked); drop --private or --index")
        private = False  # an explicit --index beats the configured privacy default
        warnings.append("indexed documents are shared, so this one is not private")
    elif private:
        index = False  # private documents never appear in tracked indexes

    today = now.strftime("%Y-%m-%d")
    slug = make_slug(title.text)
    fallback_slug = f"{kind}-{now.strftime('%Y%m%d-%H%M%S')}"
    base_values: Dict[str, str] = {
        "kind": kind,
        "title": title.text,
        "slug": slug,
        "created": today,
        "updated": today,
        "date": today,
        "tags": _tags(options.tags),
        "priority": priority or "normal",
        "status": KIND_STATUS[kind],
        "private": "true" if private else "false",
    }
    pattern = settings["filename_pattern"]

    def build(number: Optional[int]) -> Tuple[Path, str, str]:
        values = dict(base_values)
        ident = ""
        if kind == "task":
            ident = options.task_id or taskids.format_id(prefix, number, width)
            values.update(id=ident, prefix=prefix, number=f"{number:0{width}d}")
        else:
            values.update(id="", prefix="", number="")
            ident = ""
        values["time"] = now.strftime("%H%M%S")
        name = forced_name or build_filename(pattern, values, fallback_slug)
        text = compose(template.text, values, body, title)
        if private:
            text = _set_frontmatter_key(text, "private", "true", replace=True)
        if priority:
            text = _set_frontmatter_key(text, "priority", priority, replace=True)
        return folder / name, ident or Path(name).stem, text

    result: Dict[str, Any] = {
        "kind": kind,
        "title": title.text,
        "title_source": title.source,
        "template": template.name,
        "template_level": template.level,
        "private": private,
        "indexed": bool(index),
        "dry_run": options.dry_run,
        "warnings": warnings,
    }

    def conflict(target: Path) -> FileExistsError:
        return FileExistsError(
            f"Refusing to overwrite existing document: {target.relative_to(root).as_posix()} "
            "(choose another --title or --filename)"
        )

    with file_lock(folder / "create-document") if not options.dry_run else _null_lock():
        if kind == "task":
            with (taskids.peek(root) if options.dry_run else taskids.allocation(root)) as alloc:
                number = alloc.next_number()
                target, ident, text = build(number)
                if os.path.lexists(target):
                    raise conflict(target)
                warnings.extend(alloc.warnings)
                if not options.dry_run:
                    try:
                        atomic_write(target, text, exclusive=True)
                    except FileExistsError:
                        raise conflict(target) from None
                    alloc.commit()
        else:
            target, ident, text = build(None)
            if os.path.lexists(target):
                raise conflict(target)
            if not options.dry_run:
                try:
                    atomic_write(target, text, exclusive=True)
                except FileExistsError:
                    raise conflict(target) from None
    result.update(path=target.relative_to(root).as_posix(), id=ident)
    if options.dry_run:
        return result
    if private:
        try:
            result["excluded"] = exclude_locally(root, target)
        except OSError as exc:
            warnings.append(f"could not add {result['path']} to .git/info/exclude: {exc}")
            result["excluded"] = None
        if result["excluded"] is None and not any("exclude" in w for w in warnings):
            warnings.append("not inside a Git repository (or Git is unavailable): the private file was not added to the local ignore list")
    if index:
        refresh_folder(root, folder)
        result["index_refreshed"] = KIND_FOLDER[kind]
    return result


class _null_lock:
    def __enter__(self):
        return None

    def __exit__(self, *exc):
        return False
