"""Read-only plan and summary of what ``lliki init`` will do (BF04, DEC-040).

The plan is derived from the same :class:`~lliki.core.models.SetupConfig` that
``initialize_repository`` executes, so the summary cannot drift from the real
setup. Nothing here writes to the repository.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .agents import (
    CLAUDE_SETTINGS,
    CLAUDE_SKILL,
    CONTRACTS,
    MENU_AGENTS,
    established_agents,
    file_state,
    native_compatible_labels,
    resolve_agents,
    section_file_state,
)
from .models import SetupConfig
from .paths import RAW_RELATIVE_PATH
from .readme import update_readme

RULE = "-" * 56
_ORDER = ("generic", "claude", "gemini", "hermes")
_LABELS = {"generic": "Universal AGENTS.md"}
_LABELS.update({entry.key: entry.label for entry in MENU_AGENTS})


def _action(state: str) -> str:
    return {
        "absent": "create",
        "managed": "refresh managed section",
        "unmanaged": "append managed section (your content is kept)",
        "malformed": "skipped: malformed lliki markers, fix manually",
    }.get(state, state)


def build_setup_plan(
    root: Path,
    config: SetupConfig,
    *,
    legacy_dirs: Sequence[str] = (),
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Describe the setup ``config`` will execute on ``root`` (no writes)."""
    root = root.resolve()
    agents = resolve_agents(root, config.agents, config.integrations)
    chosen = {name for name in config.integrations}
    established = established_agents(root)
    files: List[Dict[str, str]] = []
    for agent in _ORDER:
        if agent not in agents:
            continue
        note = _LABELS[agent]
        if agent in established and agent not in chosen:
            note += " (already set up, kept up to date)"
        files.append({"path": CONTRACTS[agent][0], "action": _action(file_state(root, agent)), "agent": agent, "note": note})
    if "claude" in chosen:
        state = section_file_state(root / CLAUDE_SKILL, "claude-lliki-skill")
        files.append({"path": CLAUDE_SKILL, "action": _action(state), "agent": "claude", "note": "Claude Code skill"})
        if config.claude_hooks:
            files.append({"path": CLAUDE_SETTINGS, "action": "merge lliki hooks (other settings kept)", "agent": "claude", "note": "Claude Code hooks"})
    if "hermes" in chosen and not any(item["path"] == CONTRACTS["hermes"][0] for item in files):
        files.append({"path": CONTRACTS["hermes"][0], "action": _action(file_state(root, "hermes")), "agent": "hermes", "note": "Hermes Agent (legacy adapter)"})

    readme: Optional[Dict[str, str]] = None
    if config.readme:
        try:
            data = update_readme(root, dry_run=True, create=True, readme_path=config.readme_path)
            readme = {"path": str(data["path"]), "action": str(data["action"])}
        except (ValueError, OSError) as exc:
            readme = {"path": config.readme_path or "README.md", "action": f"refused: {exc}"}

    return {
        "repository": root.name or str(root),
        "root": str(root),
        "setup_mode": config.setup_mode,
        "wiki_exists": (root / "wiki").is_dir(),
        "raw_directory": RAW_RELATIVE_PATH + "/",
        "files": files,
        "agents": [item["agent"] for item in files],
        "claude_hooks": bool(config.claude_hooks),
        "readme": readme,
        "legacy_prompt": bool(config.legacy_prompt),
        "legacy_dirs": list(legacy_dirs),
        "native_compatible": native_compatible_labels(),
        "dry_run": dry_run,
    }


def render_setup_summary(plan: Dict[str, Any]) -> str:
    """Compact, ASCII-only text for ``plan`` (stable across consoles)."""
    wiki = "wiki/ (existing, repaired in place)" if plan["wiki_exists"] else "wiki/ (new)"
    lines = [
        "",
        "Setup summary" + (" (dry run: nothing will be written)" if plan["dry_run"] else ""),
        RULE,
        f"Repository:     {plan['repository']}",
        f"Setup mode:     {plan['setup_mode'].capitalize()}",
        f"Wiki directory: {wiki}",
        f"Private raw:    {plan['raw_directory']} created, excluded from Git locally",
        "",
        "Agent files:",
    ]
    width = max(len(item["path"]) for item in plan["files"]) if plan["files"] else 0
    for item in plan["files"]:
        lines.append(f"  {item['path']:<{width}}  {item['action']} - {item['note']}")
    lines.append(f"  Also compatible, no extra files: {', '.join(plan['native_compatible'])}")
    lines.append("")
    lines.append("Options:")
    options: List[tuple] = []
    if "claude" in plan["agents"]:
        options.append(("Claude hooks", "enabled" if plan["claude_hooks"] else "disabled"))
    readme = plan["readme"]
    options.append(("README managed section", f"yes - {readme['path']} ({readme['action']})" if readme else "no"))
    if plan["legacy_dirs"]:
        options.append(("Legacy context", f"{len(plan['legacy_dirs'])} location(s) found"))
    options.append(("Legacy review prompt", "yes" if plan["legacy_prompt"] else "no"))
    for label, value in options:
        lines.append(f"  {label + ':':<25}{value}")
    lines.append("")
    lines.append("Existing files: only lliki-managed sections are edited; your content is preserved (backups are kept).")
    lines.append(RULE)
    return "\n".join(lines)
