from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from lliki.core.agents import (
    CLAUDE_ALL_HOOKS,
    CLAUDE_CAPTURE_HOOKS,
    CLAUDE_HOOK_COMMANDS,
    CLAUDE_HOOK_EVENTS,
    CLAUDE_SKILL,
    NATIVE_READERS,
    PARTIAL_NATIVE,
    section_file_state,
)
from lliki.core.backups import create_backup, finish_backup, safe_update
from lliki.core.fsutil import atomic_write, display_path, file_lock, read_text_exact, safe_join
from lliki.core.patching import append_section, check_files, locate_section, naming, remove_section, replace_section
from lliki.core.resources import managed_template, read_template


def _skill_is_linked(root: Path) -> bool:
    """A skill installer put a link to its own copy here: that tool updates and removes it."""
    skill = root / CLAUDE_SKILL
    return skill.is_symlink() or skill.parent.is_symlink()


def _install_managed_file(root: Path, target: str, template_name: str, section_id: str) -> Tuple[str, Optional[str]]:
    path = safe_join(root, target, label="integration target")
    template = managed_template(root, template_name, section_id)
    if not path.exists():
        try:
            atomic_write(path, template, exclusive=True)
        except FileExistsError:
            return "preserved", None  # created concurrently; never overwrite
        return "created", None
    with file_lock(path), naming(target):
        existing = read_text_exact(path)
        updated, changed = replace_section(existing, template, section_id)
        if changed:
            backup = safe_update(root, path, updated, operation="integration-install")
            return "updated", display_path(root, backup) if backup else None
        if locate_section(existing, section_id) is None:
            backup = safe_update(
                root, path, append_section(existing, template, section_id), operation="integration-install"
            )
            return "updated", display_path(root, backup) if backup else None
    return "preserved", None


def install_generic(root: Path) -> dict:
    status, backup = _install_managed_file(
        root, "AGENTS.md", "integrations/generic/AGENTS.md", "generic-agent-contract"
    )
    return {"integration": "generic", "status": status, "backup": backup, "files": ["AGENTS.md"]}


def _merge_hook(settings: Dict[str, Any], event: str, command: str) -> bool:
    """Add the lliki handler for ``event`` unless already present; True when the
    settings changed. Shapes were validated by :func:`_validate_hook_shape`."""
    hooks = settings.setdefault("hooks", {})
    entries = hooks.setdefault(event, [])
    for existing in entries:
        for existing_handler in existing.get("hooks", []):
            if existing_handler.get("type") == "command" and existing_handler.get("command") == command:
                return False
    handler: Dict[str, Any] = {"type": "command", "command": command, "timeout": 10}
    if (event, command) in CLAUDE_CAPTURE_HOOKS:  # runs after every shell command, so the agent must not wait for it
        entries.append({"matcher": "Bash", "hooks": [{**handler, "async": True}]})
    else:
        entries.append({"matcher": "", "hooks": [handler]})
    return True


def _parse_settings(text: str, path: Path, action: str) -> Tuple[Dict[str, Any], str]:
    """Parse settings.json text, returning ``(settings, bom)``. A UTF-8 BOM is
    remembered so it can be written back, never silently dropped."""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    try:
        settings = json.loads(text[len(bom):])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Cannot {action} Claude hooks: {path} is invalid JSON: {exc}") from exc
    if not isinstance(settings, dict):
        raise ValueError(f"Cannot {action} Claude hooks: {path} top level must be a JSON object; file left unchanged")
    return settings, bom


def _validate_hook_shape(settings: Dict[str, Any], path: Path, action: str) -> None:
    """Refuse unexpected shapes before any mutation so unrelated settings and
    hook entries are never rewritten or lost."""
    def bad(what: str) -> ValueError:
        return ValueError(f"Cannot {action} Claude hooks: {path}: {what}; file left unchanged")

    if "hooks" not in settings:
        return
    hooks = settings["hooks"]
    if not isinstance(hooks, dict):
        raise bad('"hooks" must be an object')
    for event, _ in CLAUDE_ALL_HOOKS:
        if event not in hooks:
            continue
        entries = hooks[event]
        if not isinstance(entries, list):
            raise bad(f'hooks.{event} must be a list')
        for group in entries:
            if not isinstance(group, dict):
                raise bad(f"every hooks.{event} entry must be an object")
            handlers = group.get("hooks", [])
            if not isinstance(handlers, list) or not all(isinstance(h, dict) for h in handlers):
                raise bad(f'hooks.{event}[].hooks must be a list of objects')


def _dump_settings(settings: Dict[str, Any], bom: str, original: str) -> str:
    text = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
    if "\r\n" in original:
        text = text.replace("\n", "\r\n")
    return bom + text

def install_claude(root: Path, hooks_enabled: bool = False, capture_hooks: bool = False) -> dict:
    files: List[str] = []
    backups: List[str] = []
    skill_target = ".claude/skills/lliki/SKILL.md"
    status, backup = ("preserved", None) if _skill_is_linked(root) else _install_managed_file(
        root,
        skill_target,
        "integrations/claude/SKILL.md",
        "claude-lliki-skill",
    )
    files.append(skill_target)
    if backup:
        backups.append(backup)

    wanted = list(zip(CLAUDE_HOOK_EVENTS, CLAUDE_HOOK_COMMANDS)) if hooks_enabled else []
    wanted += CLAUDE_CAPTURE_HOOKS if capture_hooks else ()
    if wanted:
        settings_path = safe_join(root, ".claude/settings.json", label="integration target")
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path = None
        with file_lock(settings_path):
            original = read_text_exact(settings_path) if settings_path.exists() else None
            if original is not None:
                settings, bom = _parse_settings(original, settings_path, "merge")
                _validate_hook_shape(settings, settings_path, "merge")
            else:
                settings, bom = {}, ""
            changed = [
                _merge_hook(settings, event, command)
                for event, command in wanted
            ]
            if original is None or any(changed):  # already configured -> leave the file byte-for-byte
                backup_path = safe_update(
                    root, settings_path, _dump_settings(settings, bom, original or ""), operation="integration-install"
                )
        if backup_path is not None:
            backups.append(display_path(root, backup_path))
        files.append(".claude/settings.json")
    return {"integration": "claude", "status": status, "backups": backups, "files": files}


def install_hermes(root: Path) -> dict:
    status, backup = _install_managed_file(
        root, ".hermes.md", "integrations/hermes/HERMES.md", "hermes-agent-contract"
    )
    return {
        "integration": "hermes",
        "status": status,
        "backup": backup,
        "files": [".hermes.md"],
        "message": (
            "Hermes integration configured.\n\n"
            "Created/updated:\n  .hermes.md\n\n"
            "Hermes navigation contract:\n"
            "  1. Take over existing work with lliki context --no-json (without the CLI,\n     wiki/tasks/scratchpad.md); wiki/tasks/tasks-index.md lists tasks.\n"
            "  2. Start new work from wiki/wiki-index.md.\n"
            "  3. Follow named folder indexes before scanning folders.\n"
            "  4. Read only relevant linked documents.\n"
            "  5. Update durable knowledge only when appropriate."
        ),
    }


def install_gemini(root: Path) -> dict:
    status, backup = _install_managed_file(
        root, "GEMINI.md", "integrations/gemini/GEMINI.md", "gemini-agent-contract"
    )
    return {"integration": "gemini", "status": status, "backups": [backup] if backup else [], "files": ["GEMINI.md"]}


def install_native(root: Path, name: str) -> dict:
    """Native AGENTS.md readers need no adapter: ensure the shared contract and say so."""
    shared = install_generic(root)
    label = NATIVE_READERS[name]
    claim = (
        f"{label} {PARTIAL_NATIVE[name]}"
        if name in PARTIAL_NATIVE
        else f"{label} reads AGENTS.md per its documentation"
    )
    return {
        "integration": name,
        "status": "native",
        "backups": [shared["backup"]] if shared.get("backup") else [],
        "files": ["AGENTS.md"],
        "message": (
            f"{name}: native, no adapter - {claim}; "
            f"no extra file is generated (AGENTS.md {shared['status']})."
        ),
    }


def written_files(root: Path, selected: Iterable[str]) -> List[str]:
    """The Markdown files that the installers and removers of these integrations change."""
    files = {"claude": CLAUDE_SKILL, "hermes": ".hermes.md", "gemini": "GEMINI.md"}
    return [files.get(name, "AGENTS.md") for name in selected if name != "claude" or not _skill_is_linked(root)]


def install_selected(root: Path, selected: Iterable[str], claude_hooks: bool = False,
                     capture_hooks: bool = False) -> list[dict]:
    results: list[dict] = []
    selected = list(selected)
    check_files(root, [root / name for name in written_files(root, selected)])
    for name in selected:
        if name in NATIVE_READERS and name != "hermes":
            results.append(install_native(root, name))
        elif name == "gemini":
            results.append(install_gemini(root))
        elif name == "generic":
            results.append(install_generic(root))
        elif name == "claude":
            results.append(install_claude(root, hooks_enabled=claude_hooks, capture_hooks=capture_hooks))
        elif name == "hermes":
            results.append(install_hermes(root))
        else:
            raise ValueError(f"Unknown integration: {name}")
    return results


def refresh_installed_integrations(root: Path, *, dry_run: bool = False) -> list[dict]:
    """``lliki update``: re-sync lliki-managed integration files that already
    exist, through the same installers as ``init`` and ``integration install``.
    Nothing is created, enabled (hooks) or removed here: only an installed,
    well-formed managed section is refreshed."""
    results: list[dict] = []
    if not _skill_is_linked(root) and section_file_state(root / CLAUDE_SKILL, "claude-lliki-skill") == "managed":
        if dry_run:
            existing = read_text_exact(root / CLAUDE_SKILL)
            _, changed = replace_section(existing, read_template("integrations/claude/SKILL.md"), "claude-lliki-skill")
            results.append({"integration": "claude", "status": "would-update" if changed else "preserved", "files": [CLAUDE_SKILL], "backups": []})
        else:
            results.append(install_claude(root, hooks_enabled=False))
    return results


def _remove_managed_file(
    root: Path, target: str, section_id: str, *, owned_frontmatter: bool = False
) -> Tuple[str, Optional[str]]:
    """Remove only the managed section. A file that held nothing else is
    deleted (after a recovery backup); user content is always preserved.
    ``owned_frontmatter``: YAML front matter alone (a skill stub) counts as empty."""
    path = safe_join(root, target, label="integration target")
    if not path.exists():
        return "absent", None
    with file_lock(path), naming(target):
        existing = read_text_exact(path)
        updated, removed = remove_section(existing, section_id)
        if not removed:
            return "preserved", None
        leftover = re.sub(r"\A---\s*\n.*?\n---\s*", "", updated, flags=re.DOTALL) if owned_frontmatter else updated
        if leftover.strip():
            backup = safe_update(root, path, updated, operation="integration-remove")
            return "updated", display_path(root, backup) if backup else None
        backup = create_backup(root, path, operation="integration-remove")
        path.unlink()
        finish_backup(backup)
        return "removed", display_path(root, backup) if backup else None


def _remove_claude_hooks(root: Path) -> Tuple[str, Optional[str]]:
    path = safe_join(root, ".claude/settings.json", label="integration target")
    if not path.exists():
        return "absent", None
    with file_lock(path):
        original = read_text_exact(path)
        settings, bom = _parse_settings(original, path, "remove")
        _validate_hook_shape(settings, path, "remove")
        hooks = settings.get("hooks", {})
        ours = {command for _, command in CLAUDE_ALL_HOOKS}
        changed = False
        for event, _ in CLAUDE_ALL_HOOKS:
            if event not in hooks:
                continue
            kept = []
            for group in hooks[event]:
                handlers = group.get("hooks", [])
                remaining = [
                    h for h in handlers
                    if not (h.get("type") == "command" and h.get("command") in ours)
                ]
                if len(remaining) == len(handlers):
                    kept.append(group)
                    continue
                changed = True
                if remaining:
                    kept.append({**group, "hooks": remaining})
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
        if not changed:
            return "preserved", None
        if not hooks:
            del settings["hooks"]
        backup = safe_update(
            root, path, _dump_settings(settings, bom, original), operation="integration-remove"
        )
        return "updated", display_path(root, backup) if backup else None

def remove_generic(root: Path) -> dict:
    status, backup = _remove_managed_file(root, "AGENTS.md", "generic-agent-contract")
    return {"integration": "generic", "status": status, "backups": [backup] if backup else [], "files": ["AGENTS.md"]}


def remove_hermes(root: Path) -> dict:
    status, backup = _remove_managed_file(root, ".hermes.md", "hermes-agent-contract")
    return {"integration": "hermes", "status": status, "backups": [backup] if backup else [], "files": [".hermes.md"]}


def remove_claude(root: Path) -> dict:
    """Remove the lliki skill, lliki hook entries and the managed CLAUDE.md
    section. Anything else in those files stays."""
    backups: List[str] = []
    files: List[str] = []
    statuses: List[str] = []
    for target, section in (
        (".claude/skills/lliki/SKILL.md", "claude-lliki-skill"),
        ("CLAUDE.md", "lliki-contract"),
    ):
        if target == CLAUDE_SKILL and _skill_is_linked(root):
            continue
        status, backup = _remove_managed_file(root, target, section, owned_frontmatter=target.endswith("SKILL.md"))
        statuses.append(status)
        files.append(target)
        if backup:
            backups.append(backup)
    status, backup = _remove_claude_hooks(root)
    statuses.append(status)
    files.append(".claude/settings.json")
    if backup:
        backups.append(backup)
    skill_dir = root / ".claude" / "skills" / "lliki"
    for directory in (skill_dir, skill_dir.parent, skill_dir.parent.parent):
        try:
            directory.rmdir()  # only when empty
        except OSError:
            break
    overall = "preserved"
    if any(s in {"updated", "removed"} for s in statuses):
        overall = "removed"
    elif all(s == "absent" for s in statuses):
        overall = "absent"
    return {"integration": "claude", "status": overall, "backups": backups, "files": files}


def remove_gemini(root: Path) -> dict:
    status, backup = _remove_managed_file(root, "GEMINI.md", "gemini-agent-contract")
    return {"integration": "gemini", "status": status, "backups": [backup] if backup else [], "files": ["GEMINI.md"]}


def remove_native(name: str) -> dict:
    return {
        "integration": name,
        "status": "native",
        "backups": [],
        "files": [],
        "message": (
            f"{name}: native, no adapter to remove - it reads the shared AGENTS.md. "
            "Use `lliki integration remove generic` to remove the lliki section from AGENTS.md."
        ),
    }


def remove_selected(root: Path, selected: Iterable[str]) -> list[dict]:
    results: list[dict] = []
    selected = list(selected)
    check_files(root, [root / name for name in written_files(root, selected)])
    for name in selected:
        if name in NATIVE_READERS and name != "hermes":
            results.append(remove_native(name))
        elif name == "gemini":
            results.append(remove_gemini(root))
        elif name == "generic":
            results.append(remove_generic(root))
        elif name == "claude":
            results.append(remove_claude(root))
        elif name == "hermes":
            results.append(remove_hermes(root))
        else:
            raise ValueError(f"Unknown integration: {name}")
    return results