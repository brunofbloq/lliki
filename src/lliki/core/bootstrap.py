from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, Optional

from lliki.integrations.install import install_selected

from . import interaction
from .agents import CLAUDE_SKILL, CONTRACTS, agent_proposals, resolve_agents
from .gitignore import ensure_scratchpad_ignored
from .gitinfo import exclude_locally
from .indexing import refresh_indexes
from .inspection import find_legacy_locations, repository_signals
from .models import OperationResult, SetupConfig, TemplateFile
from .backups import safe_update
from .fsutil import atomic_write, display_path, file_lock, read_regular_text, read_text_exact, safe_join
from .patching import append_section, locate_section, replace_section
from .prompts import format_prompt, load_prompts
from .readme import update_readme
from .resources import load_template_pack, managed_template

InputFn = Callable[[str], str]
OutputFn = Callable[[str], None]


def _ask_yes_no(prompt: str, default: bool, input_fn: InputFn, output_fn: OutputFn) -> bool:
    interaction.ensure_prompt_allowed(
        "a setup confirmation",
        "Pass the non-interactive flags instead (init: --yes or --non-interactive; templates sync: --yes).",
    )
    suffix = " [Y/n]: " if default else " [y/N]: "
    while True:
        value = input_fn(prompt + suffix).strip().lower()
        if not value:
            return default
        if value in {"y", "yes"}:
            return True
        if value in {"n", "no"}:
            return False
        output_fn("Please answer y or n.")


def _handle_existing_managed(
    root: Path,
    item: TemplateFile,
    template: str,
    interactive: bool,
    yes: bool,
    input_fn: InputFn,
    output_fn: OutputFn,
    result: OperationResult,
    dry_run: bool,
) -> None:
    path = safe_join(root, item.target, label="template target")
    existing = read_text_exact(path)
    assert item.section_id
    updated, changed = replace_section(existing, template, item.section_id)
    if changed:
        proceed = yes or not interactive or _ask_yes_no(
            f"Update managed section in {item.target}?", True, input_fn, output_fn
        )
        if proceed:
            if not dry_run:
                with file_lock(path):
                    latest, _ = replace_section(read_text_exact(path), template, item.section_id)
                    backup = safe_update(root, path, latest, operation="template-sync")
                if backup is not None:
                    result.backups.append(display_path(root, backup))
            result.updated.append(item.target)
        else:
            result.preserved.append(item.target)
        return

    if locate_section(existing, item.section_id) is not None:
        result.preserved.append(item.target)
        return

    # A selected agent contract (AGENTS.md, CLAUDE.md, .hermes.md) adopts an
    # existing file by appending the managed section. Other unmarked managed
    # files are preserved to avoid duplicating an existing document.
    if item.agent:
        proceed = yes or not interactive or _ask_yes_no(
            f"Existing {item.target} has no lliki section. Append the stable managed contract?",
            True,
            input_fn,
            output_fn,
        )
        if proceed:
            appended = append_section(existing, template, item.section_id)
            if not dry_run:
                with file_lock(path):
                    latest = append_section(read_text_exact(path), template, item.section_id)
                    backup = safe_update(root, path, latest, operation="template-sync")
                if backup is not None:
                    result.backups.append(display_path(root, backup))
            result.updated.append(item.target)
        else:
            result.preserved.append(item.target)
    else:
        result.preserved.append(item.target)
        result.warnings.append(
            f"Preserved unmarked managed file {item.target}; run templates sync with review to adopt managed sections."
        )


def _ensure_private_directories(root: Path, directories: Iterable[str], result: OperationResult, dry_run: bool) -> None:
    """Create local-only directories (``wiki/raw``) and exclude them from Git
    locally (``.git/info/exclude``, never a tracked ignore file: DEC-014/040).
    Existing content is never touched; no placeholder file is written."""
    for directory in directories:
        path = safe_join(root, directory, label="template directory")
        if path.exists() and not path.is_dir():
            result.warnings.append(f"{directory} exists but is not a directory; left untouched.")
            continue
        if not path.exists():
            if not dry_run:
                path.mkdir(parents=True, exist_ok=True)
            result.created.append(directory + "/")
        if not dry_run:
            try:
                exclude_locally(root, path)  # None outside Git: nothing to exclude
            except OSError as exc:
                result.warnings.append(f"Could not exclude {directory} from Git locally: {exc}")


def apply_template_pack(
    root: Path,
    *,
    interactive: bool = True,
    yes: bool = False,
    dry_run: bool = False,
    input_fn: InputFn = input,
    output_fn: OutputFn = print,
    agents: Optional[Iterable[str]] = None,
) -> OperationResult:
    """``agents`` is the resolved set of agent contracts to manage. None means
    "auto": established agents only (generic AGENTS.md when there are none)."""
    pack = load_template_pack()
    result = OperationResult()
    selected_agents = set(agents) if agents is not None else resolve_agents(root, ("auto",))
    for agent in sorted(selected_agents & set(CONTRACTS)):
        if not any(item.agent == agent for item in pack.files):
            target = CONTRACTS[agent][0]
            result.warnings.append(
                f"Custom template pack has no {target} entry, so that agent contract was not created; "
                "run `lliki templates validate` for the entry to add."
            )
    for directory in pack.directories:
        path = safe_join(root, directory, label="template directory")
        if not path.exists():
            if not dry_run:
                path.mkdir(parents=True, exist_ok=True)
            result.created.append(directory + "/")
    _ensure_private_directories(root, pack.private_directories, result, dry_run)

    for item in pack.files:
        if item.agent and item.agent not in selected_agents:
            continue  # e.g. CLAUDE.md is never touched unless Claude is selected or established
        target = safe_join(root, item.target, label="template target")
        template = managed_template(root, item.template, item.section_id)
        if not target.exists():
            if not dry_run:
                try:
                    atomic_write(target, template, exclusive=True)
                except FileExistsError:
                    continue  # created concurrently; never overwrite
            result.created.append(item.target)
            if item.needs_context:
                result.needs_context.append(item.target)
            continue

        if item.strategy == "managed-section":
            _handle_existing_managed(
                root, item, template, interactive, yes, input_fn, output_fn, result, dry_run
            )
        else:
            result.preserved.append(item.target)
            if item.needs_context:
                text = read_regular_text(target)
                if "NEEDS_CONTEXT: LLM_OR_HUMAN" in text or "Needs validation" in text:
                    result.needs_context.append(item.target)

    # 0.4+ named indexes and execution route (deterministic, idempotent).
    indexes = refresh_indexes(root, dry_run=dry_run)
    for path in indexes["created"]:
        if path not in result.created:
            result.created.append(path)
    for path in indexes["refreshed"]:
        if path not in result.updated:
            result.updated.append(path)
    return result


def initialize_repository(
    root: Path,
    config: SetupConfig,
    *,
    interactive: bool = True,
    yes: bool = False,
    dry_run: bool = False,
    max_depth: int = 6,
    input_fn: InputFn = input,
    output_fn: OutputFn = print,
) -> dict:
    root = root.resolve()
    if not dry_run:
        root.mkdir(parents=True, exist_ok=True)
    inspection = find_legacy_locations(root, max_depth=max_depth)
    signals = repository_signals(root)
    if config.readme:
        update_readme(root, dry_run=True, create=True, readme_path=config.readme_path)  # refuse ambiguity before any write
    agents = resolve_agents(root, config.agents, config.integrations)
    result = apply_template_pack(
        root,
        interactive=interactive,
        yes=yes,
        dry_run=dry_run,
        input_fn=input_fn,
        output_fn=output_fn,
        agents=agents,
    )

    integration_results = []
    if not dry_run and config.integrations:
        integration_results = install_selected(root, config.integrations, config.claude_hooks)

    if config.readme:
        readme = update_readme(root, dry_run=dry_run, create=True, readme_path=config.readme_path)
        bucket = {"created": result.created, "appended": result.updated, "updated": result.updated}.get(
            str(readme["action"]), result.preserved
        )
        bucket.append(str(readme["path"]))
        if readme.get("backup"):
            result.backups.append(str(readme["backup"]))

    gitignore = ensure_scratchpad_ignored(root, dry_run=dry_run)
    if gitignore.status == "created":
        result.created.append(gitignore.path)
    elif gitignore.status == "updated":
        result.updated.append(gitignore.path)
    else:
        result.preserved.append(gitignore.path)

    # `--agent claude` manages CLAUDE.md only; `--integrate claude` also installs the skill.
    if config.agents is not None and "claude" in agents and "claude" not in config.integrations \
            and not (root / CLAUDE_SKILL).is_file():
        result.warnings.append(
            f"The lliki skill for Claude Code is not installed ({CLAUDE_SKILL}). "
            "To add it, run `lliki integration install claude`."
        )

    prompts = load_prompts()
    prompt_outputs = [format_prompt(prompts["initialize-project"])]
    if config.legacy_prompt and inspection["legacy_dirs"]:
        prompt_outputs.append(format_prompt(prompts["migrate-legacy"]))

    return {
        "root": str(root),
        "config": config,
        "inspection": inspection,
        "signals": signals,
        "result": result,
        "integrations": integration_results,
        "prompts": prompt_outputs,
        "agent_proposals": agent_proposals(root),  # detected-but-unmanaged agent files (read-only)
        "dry_run": dry_run,
    }
