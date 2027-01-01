from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from lliki.integrations.install import refresh_installed_integrations, written_files

from .bootstrap import apply_template_pack, check_targets
from .agents import resolve_agents
from .doctor import run_doctor
from .gitignore import ensure_scratchpad_ignored
from .indexing import refresh_indexes
from .inspection import find_legacy_locations, repository_signals
from .migration import migrate_legacy_layout
from .paths import LEGACY_SCRATCHPAD_RELATIVE_PATH, SCRATCHPAD_RELATIVE_PATH, legacy_scratchpad_path
from .fsutil import read_regular_text
from .prompts import format_prompt, load_prompts
from .readme import update_readme

_LEGACY_INDEX_SECTIONS = (
    "## Project Snapshot",
    "## Active Route",
    "## Current Priorities",
    "## Project-Level Blockers",
    "## Recent Significant Changes",
)


def _legacy_index_sections(root: Path) -> list[str]:
    for name in ("wiki/wiki-index.md", "wiki/index.md"):
        path = root / name
        if not path.exists():
            continue
        try:
            text = read_regular_text(path)
        except (UnicodeDecodeError, OSError):
            return []
        return [section for section in _LEGACY_INDEX_SECTIONS if section in text]
    return []


def run_update(root: Path, *, dry_run: bool = False, max_depth: int = 6) -> Dict[str, Any]:
    root = root.resolve()
    if not dry_run:
        root.mkdir(parents=True, exist_ok=True)

    inspection = find_legacy_locations(root, max_depth=max_depth)
    signals = repository_signals(root)
    legacy_index_sections = _legacy_index_sections(root)

    check_targets(root, resolve_agents(root, ("auto",)), written_files(root, ["claude"]))
    migration_actions = migrate_legacy_layout(root, dry_run=dry_run)

    result = apply_template_pack(
        root,
        interactive=False,
        yes=True,
        dry_run=dry_run,
    )

    for item in refresh_installed_integrations(root, dry_run=dry_run):  # same installers as init/integration install
        if item["status"] in {"updated", "would-update"}:
            result.updated.append(item["files"][0])
            result.backups.extend(item.get("backups") or [])

    try:  # only an already-established README section is maintained
        readme = update_readme(root, dry_run=dry_run)
    except (ValueError, OSError) as exc:  # optional integration: never fail the whole update
        reason = str(exc).replace("; nothing was changed", "")  # the other files were
        result.warnings.append(f"README section left untouched: {reason}")
    else:
        if readme["action"] == "updated":
            result.updated.append(str(readme["path"]))
            if readme.get("backup"):
                result.backups.append(str(readme["backup"]))

    gitignore = ensure_scratchpad_ignored(root, dry_run=dry_run)
    if gitignore.status == "created":
        result.created.append(gitignore.path)
    elif gitignore.status == "updated":
        result.updated.append(gitignore.path)
    else:
        result.preserved.append(gitignore.path)

    indexes = refresh_indexes(root, dry_run=dry_run)
    doctor = run_doctor(root)

    warnings: list[str] = list(result.warnings)
    if inspection["legacy_dirs"]:
        warnings.append("Legacy local context/state was detected; new Lliki versions do not use .lliki or legacy context directories.")
    if legacy_scratchpad_path(root).exists():
        warnings.append(
            f"Legacy {LEGACY_SCRATCHPAD_RELATIVE_PATH} was detected and left untouched; "
            f"manually migrate useful handover notes into {SCRATCHPAD_RELATIVE_PATH}."
        )
    if legacy_index_sections:
        warnings.append("Legacy mutable wiki index sections were detected and were not rewritten automatically.")
    if any(issue["code"] == "scratchpad-tracked" for issue in doctor["issues"]):
        warnings.append(f"{SCRATCHPAD_RELATIVE_PATH} appears to be tracked; Lliki will not untrack it automatically.")

    semantic_migration_needed = bool(inspection["legacy_dirs"] or legacy_index_sections)
    migration_prompt = format_prompt(load_prompts()["migrate-legacy"]) if semantic_migration_needed else None

    return {
        "root": str(root),
        "dry_run": dry_run,
        "inspection": inspection,
        "signals": signals,
        "actions": {
            "created": result.created,
            "updated": result.updated,
            "preserved": result.preserved,
            "backups": result.backups,
            "migrated": migration_actions,
        },
        "indexes": indexes,
        "doctor": doctor,
        "warnings": warnings,
        "legacy_index_sections": legacy_index_sections,
        "semantic_migration_needed": semantic_migration_needed,
        "migration_prompt": migration_prompt,
    }
