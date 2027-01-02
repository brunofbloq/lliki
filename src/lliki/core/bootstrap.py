from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, Optional

from lliki.integrations.install import install_selected, written_files

from . import interaction
from .agents import CLAUDE_SKILL, CONTRACTS, agent_proposals, resolve_agents
from .gitignore import ensure_scratchpad_ignored
from .gitinfo import exclude_locally
from .indexing import index_path, iter_wiki_dirs, refresh_indexes, wiki_base
from .inspection import find_legacy_locations, repository_signals
from .models import OperationResult, SetupConfig, TemplateFile
from .backups import safe_update
from .fsutil import atomic_write, display_path, file_lock, read_regular_text, read_text_exact, safe_join
from .patching import append_section, check_files, locate_section, naming, replace_section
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


def _managed_question(item: TemplateFile, existing: str, template: str, *, by_section: bool = False) -> "tuple[Optional[str], str]":
    """The action for an existing managed file and the yes/no question asked about it.

    Read-only: ``("update", question)`` when its managed section differs, ``("append",
    question)`` when a selected agent contract has no lliki section yet, ``("unmarked", "")``
    for another unmarked managed file, and ``(None, "")`` when nothing is asked. With
    ``by_section`` the question names the section, for a file with more than one entry."""
    assert item.section_id
    _, changed = replace_section(existing, template, item.section_id)
    if changed:
        section = f" {item.section_id}" if by_section else ""
        return "update", f"Update managed section{section} in {item.target}?"
    if locate_section(existing, item.section_id) is not None:
        return None, ""
    # A selected agent contract (AGENTS.md, CLAUDE.md, .hermes.md) adopts an
    # existing file by appending the managed section. Other unmarked managed
    # files are preserved to avoid duplicating an existing document.
    if item.agent:
        if by_section:
            return "append", (f"Existing {item.target} has no lliki section. "
                              f"Append the managed section {item.section_id}?")
        return "append", f"Existing {item.target} has no lliki section. Append the stable managed contract?"
    return "unmarked", ""


def _handle_existing_managed(
    root: Path,
    item: TemplateFile,
    template: str,
    interactive: bool,
    yes: bool,
    approved: "dict[tuple[str, str], bool]",
    created: "set[str]",
    again: str,
    result: OperationResult,
    dry_run: bool,
) -> None:
    path = safe_join(root, item.target, label="template target")
    with naming(item.target):
        action, _ = _managed_question(item, read_text_exact(path), template)
    if action is None:
        result.preserved.append(item.target)
        return
    if action == "unmarked":
        result.preserved.append(item.target)
        result.warnings.append(
            f"Preserved unmarked managed file {item.target}; run templates sync with review to adopt managed sections."
        )
        return
    if yes or not interactive or item.target in created:
        proceed = True
    else:
        answer = approved.get((item.target, item.section_id))
        if answer is None:
            # The file changed after the questions were asked: never write without its answer.
            result.preserved.append(item.target)
            result.warnings.append(
                f"Preserved {item.target}: it changed while lliki was asking; "
                f"run `{again}` again to review it."
            )
            return
        proceed = answer
    if not proceed:
        result.preserved.append(item.target)
        return
    if action == "update":
        if not dry_run:
            with file_lock(path), naming(item.target):
                latest, _ = replace_section(read_text_exact(path), template, item.section_id)
                backup = safe_update(root, path, latest, operation="template-sync")
            if backup is not None:
                result.backups.append(display_path(root, backup))
    elif not dry_run:
        with file_lock(path), naming(item.target):
            latest = append_section(read_text_exact(path), template, item.section_id)
            backup = safe_update(root, path, latest, operation="template-sync")
        if backup is not None:
            result.backups.append(display_path(root, backup))
    result.updated.append(item.target)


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


def check_targets(root: Path, agents: Iterable[str], more: Iterable[str] = ()) -> None:
    """Refuse before the first write when a file that a sync maintains has damaged markers: the managed files of the
    template pack for ``agents``, the folder indexes and ``more``."""
    wiki, selected = wiki_base(root), set(agents)
    check_files(root, [
        *(safe_join(root, item.target, label="template target") for item in load_template_pack().files
          if item.strategy == "managed-section" and (not item.agent or item.agent in selected)),
        *(root / name for name in more),
        *(index_path(folder, wiki) for folder in (iter_wiki_dirs(wiki) if wiki.is_dir() else ()))])


def apply_template_pack(
    root: Path,
    *,
    interactive: bool = True,
    yes: bool = False,
    dry_run: bool = False,
    input_fn: Optional[InputFn] = None,
    output_fn: OutputFn = print,
    agents: Optional[Iterable[str]] = None,
    again: str = "lliki templates sync",
) -> OperationResult:
    """``agents`` is the resolved set of agent contracts to manage. None means
    "auto": established agents only (generic AGENTS.md when there are none)."""
    input_fn = input_fn or interaction.prompt
    pack = load_template_pack()
    result = OperationResult()
    selected_agents = set(agents) if agents is not None else resolve_agents(root, ("auto",))
    check_targets(root, selected_agents)
    for agent in sorted(selected_agents & set(CONTRACTS)):
        if not any(item.agent == agent for item in pack.files):
            target = CONTRACTS[agent][0]
            result.warnings.append(
                f"Custom template pack has no {target} entry, so that agent contract was not created; "
                "run `lliki templates validate` for the entry to add."
            )
    # Every question about an existing managed file comes before the first write, so an
    # interrupted sync (Ctrl+C or Ctrl+D) leaves the tree as it was. An answer belongs to
    # one managed section of one file, never to the whole file.
    approved: "dict[tuple[str, str], bool]" = {}
    if interactive and not yes:
        pending: "list[tuple[TemplateFile, str]]" = []
        for item in pack.files:
            if item.agent and item.agent not in selected_agents:
                continue
            target = safe_join(root, item.target, label="template target")
            if not target.exists() or item.strategy != "managed-section":
                continue
            template = managed_template(root, item.template, item.section_id)
            with naming(item.target):
                action, _ = _managed_question(item, read_text_exact(target), template)
            if action in {"update", "append"}:
                pending.append((item, template))
        per_file: "dict[str, int]" = {}
        for item, _ in pending:
            per_file[item.target] = per_file.get(item.target, 0) + 1
        for item, template in pending:
            target = safe_join(root, item.target, label="template target")
            _, question = _managed_question(item, read_text_exact(target), template,
                                            by_section=per_file[item.target] > 1)
            approved[(item.target, item.section_id)] = _ask_yes_no(question, True, input_fn, output_fn)
    for directory in pack.directories:
        path = safe_join(root, directory, label="template directory")
        if not path.exists():
            if not dry_run:
                path.mkdir(parents=True, exist_ok=True)
            result.created.append(directory + "/")
    _ensure_private_directories(root, pack.private_directories, result, dry_run)

    created: "set[str]" = set()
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
            created.add(item.target)  # made by this run: a later entry for the same file needs no question
            result.created.append(item.target)
            if item.needs_context:
                result.needs_context.append(item.target)
            continue

        if item.strategy == "managed-section":
            _handle_existing_managed(
                root, item, template, interactive, yes, approved, created, again, result, dry_run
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
    input_fn: Optional[InputFn] = None,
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
    check_targets(root, agents, written_files(root, config.integrations))
    result = apply_template_pack(
        root,
        interactive=interactive,
        yes=yes,
        dry_run=dry_run,
        input_fn=input_fn,
        output_fn=output_fn,
        agents=agents,
        again="lliki init",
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
