"""Document template library: repository, user and built-in templates.

Templates are plain Markdown with single-brace placeholders such as ``{title}``.
Substitution is a fixed whitelist of names; nothing in a template is ever
evaluated or executed. Resolution precedence:

1. explicitly selected template (repository > user > built-in for that name)
2. repository default (``wiki/templates/<type>/default.md``)
3. user configured default (``documents.<type>.default_template``)
4. existing template pack (``LLIKI_TEMPLATE_DIR`` -> ``content/<kind>.md``)
5. built-in pack
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from . import config as cfg
from .fsutil import atomic_write, file_lock, is_markdown, markdown_files, safe_join
from .resources import read_template

PLACEHOLDERS = (
    "id", "kind", "title", "slug", "created", "updated", "date", "tags", "priority", "status", "body", "private",
)
_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
MAX_TEMPLATE_BYTES = 256 * 1024

FOLDER_FOR_KIND = dict(cfg.SECTION_FOR_KIND)  # note -> notes, ...
REPO_TEMPLATES = "wiki/templates"

_BUILTIN_NAMED: Dict[str, Dict[str, str]] = {
    "note": {
        "meeting": (
            "---\ntype: note\ntitle: \"{title}\"\ncreated: \"{created}\"\nupdated: \"{updated}\"\ntags: [{tags}]\n---\n\n"
            "# {title}\n\n## Attendees\n\n## Agenda\n\n## Notes\n\n{body}\n\n## Decisions\n\n## Action Items\n"
        ),
    },
    "task": {
        "bug": (
            "---\nid: \"{id}\"\ntype: task\ntitle: \"{title}\"\nstatus: planned\npriority: normal\ncreated: \"{created}\"\n"
            "updated: \"{updated}\"\ntags: [{tags}]\n---\n\n"
            "# {title}\n\n## Summary\n\n{body}\n\n## Steps to Reproduce\n\n## Expected Behavior\n\n## Actual Behavior\n\n"
            "## Acceptance Criteria\n\n## Validation\n\n## Result\n"
        ),
        "feature": (
            "---\nid: \"{id}\"\ntype: task\ntitle: \"{title}\"\nstatus: planned\npriority: normal\ncreated: \"{created}\"\n"
            "updated: \"{updated}\"\ntags: [{tags}]\n---\n\n"
            "# {title}\n\n## Goal\n\n{body}\n\n## Context\n\n## Acceptance Criteria\n\n## Implementation\n\n## Validation\n\n## Result\n"
        ),
    },
    "exploratory": {},
    "doc": {},
}


@dataclass(frozen=True)
class TemplateInfo:
    kind: str
    name: str
    level: str  # repository | user | built-in
    path: Optional[Path]  # None for embedded built-ins

    def read(self) -> str:
        if self.path is None:
            return _BUILTIN_NAMED[self.kind][self.name]
        return read_template_file(self.path)


@dataclass(frozen=True)
class Resolved:
    name: str
    level: str  # explicit | repository-default | user-default | pack | built-in
    text: str
    source: str


def read_template_file(path: Path) -> str:
    if path.is_symlink():
        raise ValueError(f"Refusing to read symlinked template: {path}")
    if path.stat().st_size > MAX_TEMPLATE_BYTES:
        raise ValueError(f"Template too large (> {MAX_TEMPLATE_BYTES // 1024} KiB): {path}")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Template is not valid UTF-8: {path}") from exc
    return text.replace("\r\n", "\n")


def repo_dir(root: Path, kind: str) -> Path:
    return root / REPO_TEMPLATES / FOLDER_FOR_KIND[kind]


def user_dir_for(kind: str) -> Path:
    return cfg.user_templates_dir() / FOLDER_FOR_KIND[kind]


def _candidate(directory: Path, name: str) -> Optional[Path]:
    path = directory / f"{name}.md"
    return path if path.is_file() else None


def find_template(root: Path, kind: str, name: str) -> Optional[TemplateInfo]:
    """Named template: repository > user > built-in (embedded, then pack default)."""
    if not cfg.valid_template_name(name):
        raise ValueError(f"Invalid template name {name!r}: use lowercase letters, digits, '-' and '_'")
    path = _candidate(repo_dir(root, kind), name)
    if path:
        return TemplateInfo(kind, name, "repository", path)
    path = _candidate(user_dir_for(kind), name)
    if path:
        return TemplateInfo(kind, name, "user", path)
    if name in _BUILTIN_NAMED[kind] or name == "default":
        return TemplateInfo(kind, name, "built-in", None)
    return None


def _pack_default(kind: str) -> Resolved:
    relative = f"content/{kind}.md"
    override = os.environ.get("LLIKI_TEMPLATE_DIR")
    if override:
        try:
            return Resolved("default", "pack", read_template(relative), f"LLIKI_TEMPLATE_DIR:{relative}")
        except (FileNotFoundError, OSError):
            pass
    return Resolved("default", "built-in", read_template(relative, built_in=True), f"built-in:{relative}")


def list_templates(root: Path, kind: Optional[str] = None) -> List[TemplateInfo]:
    kinds = [kind] if kind else list(cfg.DOC_KINDS)
    found: List[TemplateInfo] = []
    for k in kinds:
        seen = set()
        for level, directory in (("repository", repo_dir(root, k)), ("user", user_dir_for(k))):
            if directory.is_dir():
                for path in markdown_files(directory):
                    if cfg.valid_template_name(path.stem) and path.is_file():
                        found.append(TemplateInfo(k, path.stem, level, path))
                        seen.add((path.stem, level))
        found.append(TemplateInfo(k, "default", "built-in", None))
        for name in sorted(_BUILTIN_NAMED[k]):
            found.append(TemplateInfo(k, name, "built-in", None))
    return found


def resolve(root: Path, kind: str, explicit: Optional[str], config: Mapping[str, Any]) -> Resolved:
    """Pick the template text following the documented precedence."""
    if explicit:
        info = find_template(root, kind, explicit)
        if info is None:
            available = sorted({t.name for t in list_templates(root, kind)})
            raise ValueError(f"Unknown {kind} template {explicit!r}; available: {', '.join(available)}")
        if info.level == "built-in" and info.name == "default":
            pack = _pack_default(kind)
            return Resolved(explicit, "explicit", pack.text, pack.source)
        return Resolved(explicit, "explicit", info.read(), f"{info.level}:{explicit}")
    repo_default = _candidate(repo_dir(root, kind), "default")
    if repo_default:
        return Resolved("default", "repository-default", read_template_file(repo_default), f"repository:{repo_default.name}")
    configured = cfg.document_options(config, kind).get("default_template")
    if configured:
        info = find_template(root, kind, configured)
        if info is None:
            raise ValueError(
                f"Configured default {kind} template {configured!r} not found "
                f"(fix documents.{FOLDER_FOR_KIND[kind]}.default_template in {cfg.config_path()} or pass --template)"
            )
        if info.level == "built-in" and info.name == "default":
            pack = _pack_default(kind)
            return Resolved(configured, "user-default", pack.text, pack.source)
        return Resolved(configured, "user-default", info.read(), f"{info.level}:{configured}")
    return _pack_default(kind)


# ------------------------------------------------------------------ rendering

def placeholders_in(text: str) -> List[str]:
    return _PLACEHOLDER.findall(text)


def render(text: str, values: Mapping[str, str]) -> str:
    """Replace known ``{name}`` placeholders in one pass; everything else
    (including other braces such as JSON) is left untouched. The values are
    never re-scanned, so user content cannot inject placeholders."""

    def sub(match: "re.Match[str]") -> str:
        name = match.group(1)
        return values[name] if name in values else match.group(0)

    return _PLACEHOLDER.sub(sub, text)


def split_frontmatter(text: str) -> tuple:
    """``(front_matter_block_including_fences, rest)``; block is ``''`` when absent."""
    match = _FRONTMATTER.match(text)
    if not match:
        return "", text
    return text[: match.end()], text[match.end():]


def validate_template_text(kind: str, text: str) -> tuple:
    """``(errors, warnings)`` for one template's content."""
    errors: List[str] = []
    warnings: List[str] = []
    unknown = sorted({n for n in placeholders_in(text) if n not in PLACEHOLDERS})
    if unknown:
        errors.append("unknown placeholder(s) " + ", ".join("{" + n + "}" for n in unknown) + "; allowed: " +
                      ", ".join("{" + n + "}" for n in PLACEHOLDERS))
    if text.count("{body}") > 1:
        errors.append("{body} may appear only once")
    front, _ = split_frontmatter(text)
    if kind == "task":
        if not front:
            errors.append("task templates need YAML front matter with an id")
        elif "{id}" not in front and not re.search(r"^id:\s*\S", front, re.M):
            errors.append("task template front matter must define id (use id: \"{id}\")")
    elif not front:
        warnings.append("no YAML front matter; the engine adds one only for private notes")
    if not text.strip():
        errors.append("template is empty")
    return errors, warnings


def validate_all(root: Path) -> List[str]:
    """Problems in repository/user templates and the user config."""
    problems: List[str] = []
    for kind in cfg.DOC_KINDS:
        for label, directory in (("repository", repo_dir(root, kind)), ("user", user_dir_for(kind))):
            if not directory.is_dir():
                continue
            for path in sorted(directory.iterdir()):
                if not is_markdown(path) or not path.is_file():
                    continue
                where = f"{label} {kind} template {path.name}"
                if not cfg.valid_template_name(path.stem):
                    problems.append(f"{where}: invalid name (lowercase letters, digits, '-' and '_')")
                    continue
                try:
                    errors, _ = validate_template_text(kind, read_template_file(path))
                except (OSError, ValueError) as exc:
                    problems.append(f"{where}: {exc}")
                    continue
                problems.extend(f"{where}: {e}" for e in errors)
    try:
        raw = cfg.read_raw()
    except cfg.ConfigError as exc:
        problems.append(str(exc))
        raw = None
    if raw is not None:
        errors, _ = cfg.validate_config(raw)
        problems.extend(f"config: {e}" for e in errors)
        for kind in cfg.DOC_KINDS:
            default = (raw.get("documents", {}).get(FOLDER_FOR_KIND[kind], {}) or {}).get("default_template") \
                if isinstance(raw.get("documents"), dict) else None
            if isinstance(default, str) and cfg.valid_template_name(default) and find_template(root, kind, default) is None:
                problems.append(f"config: documents.{FOLDER_FOR_KIND[kind]}.default_template {default!r} not found")
    return problems


# ------------------------------------------------------------------ management

def create_template(root: Path, kind: str, name: str, content: str, *, repo: bool = False) -> Path:
    """Create a template file; never overwrites an existing one."""
    if not cfg.valid_template_name(name):
        raise ValueError(f"Invalid template name {name!r}: use lowercase letters, digits, '-' and '_'")
    content = content.replace("\r\n", "\n")
    if content.startswith("\ufeff"):
        content = content[1:]
    errors, _ = validate_template_text(kind, content)
    if errors:
        raise ValueError("Invalid template: " + "; ".join(errors))
    if len(content.encode("utf-8")) > MAX_TEMPLATE_BYTES:
        raise ValueError(f"Template too large (> {MAX_TEMPLATE_BYTES // 1024} KiB)")
    if repo:
        directory = safe_join(root, f"{REPO_TEMPLATES}/{FOLDER_FOR_KIND[kind]}", label="template folder")
    else:
        directory = user_dir_for(kind)
    target = directory / f"{name}.md"
    with file_lock(target):
        try:
            atomic_write(target, content if content.endswith("\n") else content + "\n", exclusive=True)
        except FileExistsError:
            raise FileExistsError(f"Refusing to overwrite existing template: {target}") from None
    return target


def scaffold(kind: str) -> str:
    """Starting content for ``templates new``: the effective built-in default."""
    return _pack_default(kind).text
