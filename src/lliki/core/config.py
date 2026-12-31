"""User configuration (``config.json``) and user directory resolution.

One JSON file in the platform user directory holds personal defaults for
document creation. CLI arguments override it, and it overrides the built-in
defaults. It is never stored in the installed package, so it survives
``lliki update`` and upgrades. Pure data: nothing in it is ever executed.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .fsutil import atomic_write, file_lock

SCHEMA_VERSION = 1
CONFIG_NAME = "config.json"

# Document types and their configuration section / wiki folder / template folder.
DOC_KINDS = ("note", "task", "exploratory", "doc")
SECTION_FOR_KIND = {"note": "notes", "task": "tasks", "exploratory": "exploratory", "doc": "docs"}
KIND_ALIASES = {
    "note": "note",
    "notes": "note",
    "task": "task",
    "tasks": "task",
    "exploratory": "exploratory",
    "explore": "exploratory",
    "doc": "doc",
}

FILENAME_PLACEHOLDERS = ("date", "time", "slug", "id", "prefix", "number")
PRIORITIES = ("critical", "high", "normal", "low")

_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_PREFIX = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,15}$")
_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")

DEFAULTS: Dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "documents": {
        "notes": {
            "filename_pattern": "{date}-{slug}.md",
            "default_template": None,
            "private": True,
            "auto_index": False,
        },
        "tasks": {
            "filename_pattern": "{id}-{slug}.md",
            "default_template": None,
            "private": False,
            "auto_index": True,
        },
        "docs": {
            "filename_pattern": "{slug}.md",
            "default_template": None,
            "private": False,
            "auto_index": True,
        },
        "exploratory": {
            "filename_pattern": "{slug}.md",
            "default_template": None,
            "private": False,
            "auto_index": True,
        },
    },
    "tasks": {"prefix": "TASK", "index_width": 3},
    "sessions": {"source_overrides": {}},
    "shared_learning": {"directory": None, "projects": {}},
    "backups": {"retention_days": 7},
    "context": {"max_tokens": 6000},
}


class ConfigError(ValueError):
    """The user configuration is unreadable or invalid."""


def normalize_kind(value: str) -> str:
    kind = KIND_ALIASES.get(str(value).strip().lower())
    if kind is None:
        raise ValueError(f"Unknown document type {value!r}; use note, task, exploratory or doc")
    return kind


def valid_template_name(name: str) -> bool:
    return isinstance(name, str) and bool(_NAME.match(name))


def user_dir(environ: Optional[Mapping[str, str]] = None, platform: Optional[str] = None) -> Path:
    """Platform user directory for lliki. ``LLIKI_HOME`` overrides everything;
    on Linux an explicit absolute ``XDG_CONFIG_HOME`` is honoured."""
    env = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    override = env.get("LLIKI_HOME")
    if override:
        return Path(override).expanduser()
    if platform.startswith("win"):
        appdata = env.get("APPDATA")
        base = Path(appdata) if appdata else Path(env.get("USERPROFILE") or Path.home()) / "AppData" / "Roaming"
        return base / "lliki"
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "lliki"
    xdg = env.get("XDG_CONFIG_HOME")
    if xdg and (xdg.startswith("/") or os.path.isabs(xdg)):
        return Path(xdg) / "lliki"
    return Path.home() / ".config" / "lliki"


def config_path() -> Path:
    return user_dir() / CONFIG_NAME


def user_templates_dir() -> Path:
    return user_dir() / "templates"


def defaults() -> Dict[str, Any]:
    return copy.deepcopy(DEFAULTS)


def _deep_merge(base: Dict[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(base.get(key), dict) and key != "source_overrides":
            _deep_merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


def read_raw(path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Parsed file content, or ``None`` when the file does not exist."""
    path = path or config_path()
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ConfigError(f"Cannot read {path}: {exc}") from exc
    try:
        parsed = json.loads(data.decode("utf-8-sig"))  # tolerate a BOM (LL-007)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ConfigError(f"{path} must contain a JSON object")
    return parsed


def _learning_path(value: str) -> Path:
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ConfigError("shared_learning paths must be nonempty strings")
    try:
        path = Path(value).expanduser()
    except RuntimeError as exc:
        raise ConfigError("Cannot expand shared_learning path") from exc
    if not path.is_absolute() or ".." in path.parts or str(path).startswith(("//", "\\\\")):
        raise ConfigError("shared_learning paths must be absolute local paths without '..'")
    return path


def _resolved_learning_path(path: Path) -> Path:
    """Canonical path for comparisons, tolerating a not-yet-created destination."""
    try:
        return path.resolve()
    except (OSError, RuntimeError) as exc:
        raise ConfigError("Cannot resolve shared_learning path") from exc


def learning_settings(section: dict) -> tuple:
    """Validate without probing the shared directory, even for an unmapped project."""
    if not isinstance(section, dict) or not isinstance(section.get("projects", {}), dict):
        raise ConfigError("shared_learning and shared_learning.projects must be objects")
    directory = section.get("directory")
    folder = _learning_path(directory) if directory is not None else None
    canonical_folder = None
    projects = {}
    for value, slug in section.get("projects", {}).items():
        path = _learning_path(value)
        if (not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
                or len(slug) > 64 or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", slug)):
            raise ConfigError("shared_learning requires safe lowercase project slugs")
        canonical = _resolved_learning_path(path)
        if canonical in projects or slug in projects.values():
            raise ConfigError("shared_learning project roots and slugs must be unique")
        if folder is not None:
            if canonical_folder is None:
                canonical_folder = _resolved_learning_path(folder)
            if canonical_folder.is_relative_to(canonical / "wiki") or ".git" in canonical_folder.parts:
                raise ConfigError("shared_learning.directory cannot be inside a project's wiki or Git metadata")
        projects[canonical] = slug
    return folder, projects


def learning_target(root: Path) -> Optional[Path]:
    folder, projects = learning_settings(load_config()["shared_learning"])
    if not folder or not projects:
        return None
    slug = projects.get(root.resolve())
    return folder / f"{slug}.md" if slug else None


def validate_config(data: Mapping[str, Any]) -> tuple:
    """Return ``(errors, warnings)`` for a parsed config document."""
    errors: List[str] = []
    warnings: List[str] = []

    version = data.get("schema_version", SCHEMA_VERSION)
    if not isinstance(version, int) or isinstance(version, bool):
        errors.append("schema_version must be an integer")
    elif version != SCHEMA_VERSION:
        errors.append(f"Unsupported schema_version {version} (this lliki understands {SCHEMA_VERSION})")

    for key in data:
        if key not in DEFAULTS:
            warnings.append(f"Unknown top-level key ignored: {key}")

    documents = data.get("documents", {})
    if not isinstance(documents, dict):
        errors.append("documents must be an object")
        documents = {}
    for section, options in documents.items():
        if section not in DEFAULTS["documents"]:
            warnings.append(f"Unknown document section ignored: documents.{section}")
            continue
        if not isinstance(options, dict):
            errors.append(f"documents.{section} must be an object")
            continue
        for key, value in options.items():
            where = f"documents.{section}.{key}"
            if key not in DEFAULTS["documents"][section]:
                warnings.append(f"Unknown key ignored: {where}")
            elif key == "filename_pattern":
                problem = check_filename_pattern(value)
                if problem:
                    errors.append(f"{where}: {problem}")
            elif key == "default_template":
                if value is not None and not valid_template_name(value):
                    errors.append(f"{where} must be null or a template name (lowercase letters, digits, '-' and '_')")
            elif key in {"private", "auto_index"}:
                if not isinstance(value, bool):
                    errors.append(f"{where} must be true or false")
                elif key == "private" and value and section != "notes":
                    warnings.append(f"{where}: only notes can be private, so this value stops the creation "
                                    "of these documents; set it to false")

    tasks = data.get("tasks", {})
    if not isinstance(tasks, dict):
        errors.append("tasks must be an object")
        tasks = {}
    for key, value in tasks.items():
        if key not in DEFAULTS["tasks"]:
            warnings.append(f"Unknown key ignored: tasks.{key}")
        elif key == "prefix":
            if not isinstance(value, str) or not _PREFIX.match(value):
                errors.append("tasks.prefix must be 1-16 letters/digits starting with a letter (for example TASK)")
        elif key == "index_width":
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 9:
                errors.append("tasks.index_width must be an integer from 1 to 9")

    sessions = data.get("sessions", {})
    if not isinstance(sessions, dict):
        errors.append("sessions must be an object")
    else:
        overrides = sessions.get("source_overrides", {})
        if not isinstance(overrides, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in overrides.items()
        ):
            errors.append("sessions.source_overrides must map source names to path strings")

    try:
        learning_settings(data.get("shared_learning", {}))
    except ConfigError as exc:
        errors.append(str(exc))

    backups = data.get("backups", {})
    if not isinstance(backups, dict):
        errors.append("backups must be an object")
    else:
        days = backups.get("retention_days", 7)
        if isinstance(days, bool) or not isinstance(days, (int, float)) or days < 0:
            errors.append("backups.retention_days must be a non-negative number")

    context = data.get("context", {})
    if not isinstance(context, dict):
        errors.append("context must be an object")
    else:
        for key, value in context.items():
            if key not in DEFAULTS["context"]:
                warnings.append(f"Unknown key ignored: context.{key}")
            elif key == "max_tokens":
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    errors.append("context.max_tokens must be a non-negative integer (0 = unlimited)")
    return errors, warnings


def check_filename_pattern(value: Any) -> Optional[str]:
    """Problem description for an invalid filename pattern, or ``None``."""
    if not isinstance(value, str) or not value.strip():
        return "must be a non-empty string"
    if "/" in value or "\\" in value or "\x00" in value or ".." in value:
        return "must be a single file name (no path separators or '..')"
    unknown = sorted({name for name in _PLACEHOLDER.findall(value) if name not in FILENAME_PLACEHOLDERS})
    if unknown:
        return f"unknown placeholder(s) {', '.join('{' + n + '}' for n in unknown)}; allowed: " + ", ".join(
            "{" + n + "}" for n in FILENAME_PLACEHOLDERS
        )
    return None


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Effective configuration: built-in defaults overlaid by the user file.

    Raises :class:`ConfigError` when the file is invalid so a typo is never
    silently ignored."""
    path = path or config_path()
    raw = read_raw(path)
    config = defaults()
    if raw is None:
        return config
    errors, _ = validate_config(raw)
    if errors:
        raise ConfigError(f"Invalid configuration {path}: " + "; ".join(errors))
    return _deep_merge(config, raw)


def document_options(config: Mapping[str, Any], kind: str) -> Dict[str, Any]:
    return dict(config["documents"][SECTION_FOR_KIND[kind]])


def parse_value(text: str) -> Any:
    """Config value from CLI text: JSON when it parses (``true``, ``3``,
    ``null``, ``"x"``), otherwise the raw string."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def set_value(dotted: str, value: Any, path: Optional[Path] = None) -> Dict[str, Any]:
    """Validate then persist one dotted key (for example ``tasks.prefix``).

    Only keys defined by the schema can be set. The file is replaced
    atomically under a lock; other user keys are preserved."""
    path = path or config_path()
    parts = dotted.split(".")
    schema = DEFAULTS
    for part in parts[:-1]:
        schema = schema.get(part) if isinstance(schema, dict) else None
        if not isinstance(schema, dict):
            raise ConfigError(f"Unknown configuration key: {dotted}")
    if not isinstance(schema, dict) or parts[-1] not in schema or parts[-1] == "schema_version":
        raise ConfigError(f"Unknown or read-only configuration key: {dotted}")
    if parts[0] == "sessions" and len(parts) == 2:
        raise ConfigError("Edit sessions.source_overrides in config.json directly")
    with file_lock(path):
        raw = read_raw(path) or {"schema_version": SCHEMA_VERSION}
        node = raw
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = node[part] = {}
            node = child
        node[parts[-1]] = value
        errors, _ = validate_config(raw)
        if errors:
            raise ConfigError("; ".join(errors))
        atomic_write(path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    return raw


def init_config(path: Optional[Path] = None) -> bool:
    """Create the default config file; never overwrites. Returns True if created."""
    path = path or config_path()
    with file_lock(path):
        if path.exists():
            return False
        atomic_write(path, json.dumps(DEFAULTS, indent=2, ensure_ascii=False) + "\n", exclusive=True)
    return True
