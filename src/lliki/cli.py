from __future__ import annotations

import argparse
import itertools
import json
import os
import shlex
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

from . import EXTENSION_CONTRACT_VERSION, JSON_SCHEMA_VERSION
from .core.agents import (
    CHOICES as AGENT_CHOICES,
    CLAUDE_SKILL,
    MENU_AGENTS,
    NATIVE_READERS,
    agent_report,
    file_state,
    parse_agents,
    parse_menu_selection,
    section_file_state,
    resolve_agents,
)
from .core.gitinfo import git_info, git_info_cache
from .core.fsutil import read_regular_text, read_text_exact
from .core.paths import LEGACY_WIKI_INDEX_RELATIVE_PATH, WIKI_INDEX_RELATIVE_PATH, missing_wiki_warnings
from .core.backups import DEFAULT_RETENTION_DAYS
from .core.cleanup import run_cleanup
from .core.bootstrap import apply_template_pack, initialize_repository
from .core.context import context_routes, not_regular_scratchpad
from .core import evidence as task_evidence
from .core import lifecycle
from .core.doctor import apply_issue_hints, run_doctor
from .core.inspection import find_legacy_locations, repository_signals
from .core.models import SetupConfig
from .core.setupplan import build_setup_plan, render_setup_summary
from .core.patching import extract_section
from .core.prompts import format_prompt, load_prompts
from .core.readme import remove_readme_section, update_readme
from .core.resources import (
    export_built_in_templates,
    load_template_pack,
    managed_template,
    validate_template_pack,
)
from .core import config as cfg
from .core import docappend
from .core import interaction
from .core import profile as agent_profile
from .core import taskids
from .core.tasks import (
    FINISHED_STATUSES,
    NoActiveTask,
    TaskLookupError,
    TaskRecord,
    canonical_status,
    find_task,
    require_active_task,
    shown_id,
    shown_path,
    task_label,
)
from .core.indexcheck import check_indexes
from .core.indexing import refresh_indexes
from .core import capture, changesummary, completion, contrast, criteria, issues, overview, verify
from .core import knowledge, records, revision as doc_revision, search as knowledge_search
from .core import sessions as session_import
from .core.updatecheck import force_check, update_notice
from .hooks import run_hook
from .integrations.install import install_selected, remove_selected


class CliError(ValueError):
    """A CLI-level failure with a stable machine code and an optional hint."""

    def __init__(self, message: str, *, code: str = "invalid-input", hint: Optional[str] = None) -> None:
        super().__init__(message)
        self.code = code
        self.hint = hint


def _package_version() -> str:
    """The installed version, resolved lazily so most commands never load it."""
    from . import __version__

    return __version__


class _LazyVersionAction(argparse.Action):
    """``--version`` that resolves the package version only when it is used."""

    def __init__(self, option_strings, dest, help=None):
        super().__init__(option_strings=option_strings, dest=dest, nargs=0, help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        print(f"lliki {_package_version()}", file=sys.stdout)
        parser.exit()


def _json_text(data, *, pretty: bool = False) -> str:
    """One JSON document: compact single-line by default, indented with --pretty."""
    return json.dumps(data, indent=2 if pretty else None, ensure_ascii=False)


def _print_json(data, args: Optional[argparse.Namespace] = None) -> None:
    print(_json_text(data, pretty=bool(getattr(args, "pretty", False))))


def _json_enabled(args: Optional[argparse.Namespace]) -> bool:
    return bool(getattr(args, "json", False)) if args is not None else False


def _error_envelope(code: str, message: str, hint: Optional[str] = None) -> dict:
    payload = {"code": code, "message": message}
    if hint:
        payload["hint"] = hint
    return payload


def _emit_json_error(
    args: Optional[argparse.Namespace], code: str, message: str, hint: Optional[str] = None
) -> None:
    """Print the compact structured error object on stderr for a --json failure."""
    pretty = bool(getattr(args, "pretty", False)) if args is not None else _USAGE_PRETTY
    print(_json_text(_error_envelope(code, message, hint), pretty=pretty), file=sys.stderr)
    if args is not None:
        setattr(args, "_json_error_emitted", True)


def _error_details(exc: BaseException) -> Tuple[str, Optional[str]]:
    """A stable kebab-case code (and a hint when known) for a raised CLI error."""
    if isinstance(exc, CliError):
        return exc.code, exc.hint
    message = str(exc)
    if isinstance(exc, NoActiveTask):
        return "no-active-task", "Give a task id, or start a task with `lliki task start TASK`."
    if isinstance(exc, FileNotFoundError):
        return "not-found", None
    if isinstance(exc, PermissionError):
        return "permission-denied", None
    if isinstance(exc, ValueError):
        if message.startswith(("No such task", "Give a task id")):
            return "task-not-found", "Run `lliki task list` to see task ids."
        if message.startswith("Unknown ") and "template" in message:
            return "template-not-found", "Run `lliki templates list` to see available templates."
        if message.startswith("Give a query"):
            return "invalid-input", "Pass a query, or at least one of --tag, --status, --revision-status."
        return "invalid-input", None
    if isinstance(exc, OSError):
        return "os-error", None
    return "error", None


def _root(value: Optional[str], *, init: bool = False) -> Path:
    if value is not None:
        return Path(value).expanduser().resolve()
    cwd = Path.cwd()
    info = git_info(cwd)
    for candidate in (cwd, *cwd.parents):
        worktree = info is not None and candidate == info.toplevel
        if init and worktree:
            return candidate
        if not init and (worktree or info is None) and any(
            (candidate / marker).is_file()
            for marker in (WIKI_INDEX_RELATIVE_PATH, LEGACY_WIKI_INDEX_RELATIVE_PATH)
        ):
            return candidate
        # A broken or inaccessible nested checkout must still stop discovery.
        if worktree or os.path.lexists(candidate / ".git"):
            break
    return cwd


def _print_inspection(root: Path, max_depth: int) -> dict:
    found = find_legacy_locations(root, max_depth=max_depth)
    print(f"Repository: {root}")
    print("\nDetected context locations:")
    for label, key in (
        ("Legacy directories", "legacy_dirs"),
        ("CLAUDE.md files", "claude_files"),
        ("Wiki directories", "wiki_dirs"),
    ):
        values = found[key]
        print(f"  {label}:")
        if values:
            for value in values:
                print(f"    - {value}")
        else:
            print("    - None")
    signals = repository_signals(root)
    print("  Repository signals: " + (", ".join(signals) if signals else "None detected"))
    return found


def _ask_choice(prompt: str, options: Sequence[str], default: int = 1) -> int:
    interaction.ensure_prompt_allowed(
        "the setup mode and options",
        "Pass --yes or --non-interactive for the defaults, or --default/--custom with flags and --yes.",
    )
    print(prompt)
    for index, option in enumerate(options, 1):
        print(f"  [{index}] {option}")
    while True:
        raw = interaction.prompt(f"Select [{default}]: ").strip()
        if not raw:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw)
        print("Please select a valid number.")


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    interaction.ensure_prompt_allowed(
        "a setup confirmation",
        "Pass the non-interactive flags instead (for init: --yes or --non-interactive).",
    )
    suffix = " [Y/n]: " if default else " [y/N]: "
    while True:
        raw = interaction.prompt(prompt + suffix).strip().lower()
        if not raw:
            return default
        if raw in {"y", "yes"}:
            return True
        if raw in {"n", "no"}:
            return False
        print("Please answer y or n.")


def _parse_integrations(raw: Iterable[str]) -> tuple[str, ...]:
    values: list[str] = []
    for item in raw:
        for value in item.split(","):
            value = value.strip().lower()
            if value and value not in values:
                values.append(value)
    allowed = {"generic", "claude", "hermes", "gemini"} | set(NATIVE_READERS)
    unknown = [value for value in values if value not in allowed]
    if unknown:
        raise ValueError(f"Unknown integrations: {', '.join(unknown)}")
    return tuple(values)


def _ask_agents() -> Tuple[str, ...]:
    """Numbered multi-select (``1,3``); typed names also work. Re-asks on bad input."""
    interaction.ensure_prompt_allowed(
        "the agent selection",
        "Pass the equivalent flags instead (for init: --integrate, --agent and --yes).",
    )
    print("\nAGENTS.md is always created and maintained. Codex, Cursor, OpenCode, Pi, JetBrains Junie and")
    print("GitHub Copilot read it natively and need no extra files.")
    print("\nSelect additional agents to set up:")
    for index, entry in enumerate(MENU_AGENTS, 1):
        print(f"  [{index}] {entry.label:<13} {entry.detail}")
    while True:
        raw = interaction.prompt("\nSelect agents (e.g. 1,3), or press Enter for AGENTS.md only: ")
        try:
            return parse_menu_selection(raw)
        except ValueError as exc:
            print(exc)


def _interactive_config(
    root: Path,
    force_mode: Optional[str],
    legacy_found: bool,
    ask_agents: bool = True,
    ask_readme: bool = True,
) -> SetupConfig:
    # ``ask_agents`` is kept for compatibility: the single agent menu is always
    # asked in custom mode (an explicit --agent adds contract files on top).
    if force_mode:
        mode = force_mode
    else:
        choice = _ask_choice(
            "\nChoose setup mode:",
            [
                "Default — create or repair the wiki; AGENTS.md (always created)",
                "Custom — also set up agents (Claude Code, Gemini CLI, Hermes) and options",
            ],
            default=1,
        )
        mode = "default" if choice == 1 else "custom"

    if mode == "default":
        return SetupConfig(setup_mode="default")

    integrations = _ask_agents()
    claude_hooks = False
    if "claude" in integrations:
        claude_hooks = _ask_yes_no(
            "Enable repository-local Claude hooks for mechanical dashboard refresh?",
            default=False,
        )
    legacy_prompt = legacy_found and _ask_yes_no(
        "Also print the optional LLM prompt for reviewing legacy context?",
        default=False,
    )
    readme = ask_readme and _ask_yes_no(
        "Add a managed lliki section to README.md (opt-in; only that section is ever edited)?",
        default=False,
    )
    return SetupConfig(
        setup_mode="custom",
        integrations=integrations,
        claude_hooks=claude_hooks,
        legacy_prompt=legacy_prompt,
        agents=None,
        readme=readme,
    )


def _noninteractive_config(args: argparse.Namespace) -> SetupConfig:
    integrations = _parse_integrations(args.integrate or [])
    advanced = bool(
        integrations
        or args.claude_hooks
        or args.legacy_prompt
    )
    if args.default and advanced:
        raise ValueError("Advanced integration options require --custom")
    setup_mode = "custom" if args.custom or advanced else "default"
    if args.claude_hooks and "claude" not in integrations:
        raise ValueError("--claude-hooks requires --integrate claude")
    return SetupConfig(
        setup_mode=setup_mode,
        integrations=integrations,
        claude_hooks=bool(args.claude_hooks),
        legacy_prompt=bool(args.legacy_prompt),
    )


def _show_init_result(data: dict) -> None:
    result = data["result"]
    print("\nPlan result" if data["dry_run"] else "\nSetup result")
    for label, values in (
        ("Created", result.created),
        ("Updated", result.updated),
        ("Preserved", result.preserved),
        ("Backups", result.backups),
    ):
        if values:
            print(f"  {label}:")
            for value in values:
                print(f"    - {value}")
    if data["integrations"]:
        print("  Integrations:")
        for item in data["integrations"]:
            if item.get("message"):
                print("    " + item["message"].replace("\n", "\n    "))
            else:
                print(f"    - {item['integration']}: {', '.join(item['files'])}")
    if result.warnings:
        print("  Warnings:")
        for warning in result.warnings:
            print(f"    - {warning}")
    if result.needs_context:
        print("\nFiles requiring LLM or human context:")
        for value in result.needs_context:
            print(f"  - {value}")
    if data.get("agent_proposals"):
        print("\nDetected agent files left untouched (detection is never permission to modify):")
        for line in data["agent_proposals"]:
            print(f"  - {line}")
    for prompt in data["prompts"]:
        print(prompt)


def command_init(args: argparse.Namespace) -> int:
    from .branding import banner_enabled, print_welcome

    root = _root(args.root, init=True)
    if args.template_dir:
        os.environ["LLIKI_TEMPLATE_DIR"] = str(_root(args.template_dir))
    # --yes, --non-interactive and --json guarantee no prompt, no banner and no stdin read.
    wants_interactive = (
        not (args.yes or args.non_interactive or args.json)
        and sys.stdin.isatty() and sys.stdout.isatty()
    )
    if wants_interactive:
        interaction.refuse_prompt(
            "the setup mode and options",
            "Pass --yes or --non-interactive for the default answers "
            "(or --default/--custom with --integrate/--agent and --yes).",
            flag=bool(args.non_interactive),
        )
    interactive = wants_interactive
    if interactive and banner_enabled():
        print_welcome()
    agents = parse_agents(args.agent) if args.agent else None
    if args.readme_path and not args.readme:
        raise ValueError("--readme-path requires --readme")
    integrate = _parse_integrations(args.integrate or [])
    if agents == ("none",) and integrate:
        raise ValueError("--agent none cannot be combined with --integrate")
    found = find_legacy_locations(root, max_depth=args.max_depth) if args.json else _print_inspection(root, args.max_depth)
    force_mode = "default" if args.default else "custom" if args.custom else None
    if interactive:
        config = _interactive_config(
            root,
            force_mode,
            bool(found["legacy_dirs"]),
            ask_agents=agents is None,
            ask_readme=not args.readme,
        )
    else:
        config = _noninteractive_config(args)
    if agents is not None:
        config.agents = agents
    config.readme = config.readme or bool(args.readme)
    config.readme_path = args.readme_path
    if interactive or args.dry_run:
        # Built from the exact config executed below; nothing has been written yet.
        plan = build_setup_plan(root, config, legacy_dirs=found["legacy_dirs"], dry_run=args.dry_run)
        if not args.json:
            print(render_setup_summary(plan))
    if interactive and not _ask_yes_no("\nProceed with this setup?", default=True):
        print("Cancelled; nothing was changed.")
        return 1

    data = initialize_repository(
        root,
        config,
        interactive=interactive,
        yes=args.yes,
        dry_run=args.dry_run,
        max_depth=args.max_depth,
    )
    if args.json:
        result = asdict(data["result"])
        changed = [*result["created"], *result["updated"]]
        _print_json({
            "ok": True,
            "root": data["root"],
            "dry_run": data["dry_run"],
            "changed": not data["dry_run"] and bool(changed),
            "changed_paths": changed,
            "created": result["created"],
            "updated": result["updated"],
            "preserved": result["preserved"],
            "backups": result["backups"],
            "warnings": result["warnings"],
            "needs_context": result["needs_context"],
            "integrations": data["integrations"],
            "agent_proposals": data["agent_proposals"],
            "prompts": data["prompts"],
        }, args)
    else:
        _show_init_result(data)
    return 0


def _add_stale_report(report: dict, root: Path) -> None:
    """``doctor --stale``: documents explicitly flagged stale or needing revision
    (explicit metadata only; private documents are not listed)."""
    documents, skipped = knowledge.discover(root)
    flagged = []
    for doc in documents:
        status = doc.revision.status
        if doc.revision.invalid:
            report["issues"].append({"severity": "warning", "code": "revision-status-invalid", "path": doc.rel,
                                     "detail": f"unrecognised revision_status {doc.revision.invalid!r}; treated as unspecified"})
        if status in {"stale", "revision-needed"}:
            flagged.append({"path": doc.rel, "scope": doc.scope, "title": doc.title, "revision": doc.revision.as_dict()})
            detail = doc.revision.reason or "no reason recorded"
            report["issues"].append({"severity": "warning", "code": f"document-{status}", "path": doc.rel, "detail": detail})
    for warning in skipped:
        report["issues"].append({"severity": "warning", "code": "document-unreadable", "path": warning.split(":")[0].replace("skipped ", ""), "detail": warning})
    report["summary"]["warnings"] = sum(1 for issue in report["issues"] if issue["severity"] == "warning")
    report["stale"] = {"count": len(flagged), "documents": flagged}


def _print_doctor_issues(report: dict) -> None:
    summary = report["summary"]
    print(f"Errors: {summary['errors']}  Warnings: {summary['warnings']}")
    for issue in report["issues"]:
        detail = f" ({issue['detail']})" if issue.get("detail") else ""
        hint = f" — {issue['hint']}" if issue.get("hint") else ""
        print(f"- {issue['severity'].upper()}: {issue['code']}: {issue['path']}{detail}{hint}")


def _print_index_check(result: dict) -> None:
    created_hints = result["hints"][: len(result["created"])]
    refreshed_hints = result["hints"][len(result["created"]) : len(result["created"]) + len(result["refreshed"])]
    broken_hints = result["hints"][len(result["created"]) + len(result["refreshed"]) :]
    for path, hint in zip(result["created"], created_hints):
        print(f"missing: {path} ({hint['hint']})")
    for path, hint in zip(result["refreshed"], refreshed_hints):
        print(f"stale: {path} ({hint['hint']})")
    for item, hint in zip(result["broken_links"], broken_hints):
        print(f"broken-link: {item['source']} -> [[{item['target']}]] ({hint['hint']})")
    for path in result["skipped"]:
        print(f"skipped (not readable as UTF-8): {path}", file=sys.stderr)
    for warning in result["warnings"]:
        print(f"WARNING: {warning}", file=sys.stderr)
    if result["ok"]:
        print("Indexes are current; no broken knowledge links.")


def command_doctor(args: argparse.Namespace) -> int:
    root = _root(args.root)
    report = run_doctor(root)
    if args.stale:
        _add_stale_report(report, root)
    apply_issue_hints(report["issues"])
    if args.strict:
        report["strict"] = True
        if report["summary"]["warnings"]:
            report["ok"] = False
    inspection = find_legacy_locations(root, max_depth=args.max_depth)
    signals = repository_signals(root)
    if args.json:
        report["inspection"] = {"locations": inspection, "signals": signals}
        _print_json({"schema_version": JSON_SCHEMA_VERSION, **report}, args)
    else:
        _print_doctor_issues(report)
        if inspection["legacy_dirs"]:
            print("Legacy locations:")
            for value in inspection["legacy_dirs"]:
                print(f"- {value}")
    if report["ok"]:
        return 0
    if args.json:
        errors, warnings = report["summary"]["errors"], report["summary"]["warnings"]
        _emit_json_error(
            args,
            "doctor-errors" if errors else "doctor-strict-warnings",
            f"{errors} error(s), {warnings} warning(s) found",
            hint="Fix the reported issues and run `lliki doctor` again.",
        )
    return 2


STATUS_MAX_LINES = 5


def _status_index_lines(result: dict) -> List[str]:
    """The index findings for `lliki status` text; long lists are cut with the command that shows all."""
    created_hints = result["hints"][: len(result["created"])]
    refreshed_hints = result["hints"][len(result["created"]) : len(result["created"]) + len(result["refreshed"])]
    broken_hints = result["hints"][len(result["created"]) + len(result["refreshed"]) :]
    items: List[str] = []
    for path, hint in zip(result["created"], created_hints):
        items.append(f"missing: {path} ({hint['hint']})")
    for path, hint in zip(result["refreshed"], refreshed_hints):
        items.append(f"stale: {path} ({hint['hint']})")
    for item, hint in zip(result["broken_links"], broken_hints):
        items.append(f"broken-link: {item['source']} -> [[{item['target']}]] ({hint['hint']})")
    lines = items[:STATUS_MAX_LINES]
    if len(items) > STATUS_MAX_LINES:
        lines.append(f"and {len(items) - STATUS_MAX_LINES} more (`lliki index --check`)")
    return lines


def _status_wiki_lines(root: Path, report: dict, index_result: dict) -> Tuple[List[str], List[str]]:
    """The wiki validation lines of `lliki status` text, as (stdout lines, stderr lines).

    A sound wiki (doctor and indexes pass) takes one line; the numbers of the doctor issues and
    the command that lists them say what was left out. Otherwise the issue and index lists are
    shown, at most ``STATUS_MAX_LINES`` each, cut with a line that gives the number left out and
    the command that shows all. A folder without a wiki folder gets one instruction, `lliki init`,
    not the doctor's `lliki update` hints; the exit code and the JSON stay as they are. A wiki
    folder without its index keeps the issue list, which names the missing file (TASK-150)."""
    errors, warnings, issues = report["summary"]["errors"], report["summary"]["warnings"], report["issues"]
    stderr: List[str] = [f"WARNING: {warning}" for warning in index_result["warnings"]]
    stderr += [f"skipped (not readable as UTF-8): {path}" for path in index_result["skipped"]]
    if not overview.has_wiki_folder(root):
        return [f"Wiki: no wiki folder; {errors} error{'s' if errors != 1 else ''}, "
                f"{warnings} warning{'s' if warnings != 1 else ''}; run `lliki init` "
                f"(see `lliki doctor`)."], stderr
    if report["ok"] and index_result["ok"]:
        line = f"Wiki: {errors} error{'s' if errors != 1 else ''}, {warnings} warning{'s' if warnings != 1 else ''}"
        if issues:
            line += " (see `lliki doctor`)"
        line += "; indexes are current; no broken knowledge links"
        skipped = len(index_result["skipped"])
        if skipped:
            line += f"; {skipped} file(s) not readable as UTF-8 (`lliki index --check`)"
        return [line + "."], stderr
    lines: List[str] = []
    if issues:
        lines.append(f"Errors: {errors}  Warnings: {warnings}")
        for issue in issues[:STATUS_MAX_LINES]:
            detail = f" ({issue['detail']})" if issue.get("detail") else ""
            hint = f" — {issue['hint']}" if issue.get("hint") else ""
            lines.append(f"- {issue['severity'].upper()}: {issue['code']}: {issue['path']}{detail}{hint}")
        if len(issues) > STATUS_MAX_LINES:
            lines.append(f"and {len(issues) - STATUS_MAX_LINES} more (`lliki doctor`)")
    if index_result["ok"]:
        lines.append("Indexes are current; no broken knowledge links.")
    else:
        lines.extend(_status_index_lines(index_result))
    return lines, stderr


def command_status(args: argparse.Namespace) -> int:
    """``lliki status``: the short status of plain ``lliki``, then the wiki validation that
    ``doctor`` and ``index --check`` do together. ``lliki check`` is its older name.

    Only --fix writes indexes or takes locks. The nested ``doctor`` and ``index``
    reports keep the shapes of the standalone commands with one combined ``ok``
    and exit code: doctor failures exit 2, index failures exit 1. The exit code
    speaks about the wiki only; a recorded check that failed, is outdated or
    passed with a skipped mark does not change it, and the text says so.
    """
    root = _root(args.root)
    if args.fix:
        from .core.fsutil import check_no_symlink_components
        from .core.indexing import index_path, iter_wiki_dirs, refresh_folder

        wiki = root / "wiki"
        check_no_symlink_components(root, wiki)
        folders = iter_wiki_dirs(wiki)
        for folder in folders:
            check_no_symlink_components(root, index_path(folder, wiki))
        refresh_indexes(root, dry_run=True)  # validate all generated regions before writing
        changed = []
        try:
            for folder in folders:
                if refresh_folder(root, folder):
                    changed.append(index_path(folder, wiki).relative_to(root).as_posix())
        except (OSError, ValueError) as exc:
            if changed:
                raise ValueError(f"{exc}. Already refreshed: {', '.join(changed)}") from exc
            raise
    report = run_doctor(root)
    apply_issue_hints(report["issues"])
    if args.strict:
        report["strict"] = True
        if report["summary"]["warnings"]:
            report["ok"] = False
    index_result = check_indexes(root)
    short_lines, checks_need_note = overview.status_lines(root)
    doctor_doc = {"ok": report["ok"], "issues": report["issues"], "summary": report["summary"]}
    if args.strict:
        doctor_doc["strict"] = True
    combined = {
        "schema_version": JSON_SCHEMA_VERSION,
        "root": str(root),
        "ok": bool(report["ok"] and index_result["ok"]),
        "doctor": doctor_doc,
        "index": {key: value for key, value in index_result.items() if key != "schema_version"},
        "short_status": short_lines,
    }
    if args.json:
        _print_json(combined, args)
    else:
        print("\n".join(short_lines))
        if checks_need_note:
            print(f"\n{overview.WIKI_ONLY_NOTE}")
        lines, err_lines = _status_wiki_lines(root, report, index_result)
        print()
        if lines:
            print("\n".join(lines))
        for line in err_lines:
            print(line, file=sys.stderr)
    if not report["ok"]:
        if args.json:
            errors, warnings = report["summary"]["errors"], report["summary"]["warnings"]
            index_note = "" if index_result["ok"] else "; folder indexes are also missing, stale or have broken links"
            _emit_json_error(
                args,
                "doctor-errors" if errors else "doctor-strict-warnings",
                f"{errors} error(s), {warnings} warning(s) found{index_note}",
                hint="Fix the reported issues and run `lliki status` again.",
            )
        return 2
    if not index_result["ok"]:
        if args.json:
            _emit_json_error(
                args, "index-stale", "Folder indexes are missing, stale or have broken knowledge links",
                hint=("Fix the broken knowledge links, then re-run `lliki status`."
                      if index_result["broken_links"] and not index_result["stale"]
                      else "Run `lliki status --fix` to refresh them, then re-run `lliki status`."),
            )
        return 1
    return 0


def command_prompt(args: argparse.Namespace) -> int:
    prompts = load_prompts()
    if args.prompt_command == "list":
        if args.json:
            rows = [
                {"id": prompt_id, "title": prompt.title, "expected_total_tokens": prompt.expected_total_tokens}
                for prompt_id, prompt in sorted(prompts.items())
            ]
            _print_json({"ok": True, "prompts": rows}, args)
            return 0
        for prompt_id, prompt in sorted(prompts.items()):
            print(f"{prompt_id:20} {prompt.title}  total ~{prompt.expected_total_tokens}")
        return 0
    prompt = prompts.get(args.prompt_id)
    if not prompt:
        if args.json:
            _emit_json_error(
                args, "prompt-unknown", f"Unknown prompt: {args.prompt_id}",
                hint="Run `lliki prompt list` to see available prompts.",
            )
        else:
            print(f"Unknown prompt: {args.prompt_id}", file=sys.stderr)
        return 2
    if args.json:
        _print_json({
            "ok": True,
            "id": prompt.prompt_id,
            "title": prompt.title,
            "expected_total_tokens": prompt.expected_total_tokens,
            "body": prompt.body,
        }, args)
    else:
        print(format_prompt(prompt))
    return 0


def _template_diff(root: Path) -> list[dict]:
    pack = load_template_pack()
    diffs: list[dict] = []
    agents = resolve_agents(root, ("auto",))
    for item in pack.files:
        if item.agent and item.agent not in agents:
            continue
        target = root / item.target
        if not target.exists():
            diffs.append({"path": item.target, "status": "missing"})
            continue
        if item.strategy == "managed-section" and item.section_id:
            existing = read_regular_text(target)
            template = managed_template(root, item.template, item.section_id)
            try:
                old = extract_section(existing, item.section_id)
            except ValueError:
                diffs.append({"path": item.target, "status": "malformed-markers"})
                continue
            new = extract_section(template, item.section_id)
            if old is None:
                diffs.append({"path": item.target, "status": "unmanaged"})
            elif old.replace("\r\n", "\n") != new.replace("\r\n", "\n"):
                diffs.append({"path": item.target, "status": "managed-update-available"})
    return diffs


def command_templates(args: argparse.Namespace) -> int:
    from .core import doctemplates as dtpl

    if args.templates_command == "export":
        destination = Path(args.destination)
        changed = export_built_in_templates(destination, force=args.force)
        if args.json:
            _print_json({
                "ok": True, "path": str(_root(args.destination)), "changed_paths": changed, "warnings": [],
            }, args)
        else:
            print(f"Exported editable templates to {_root(args.destination)}")
        return 0
    if args.templates_command == "validate":
        errors = validate_template_pack(_root(args.template_dir) if args.template_dir else None)
        errors.extend(dtpl.validate_all(_root(args.root)))
        if args.json:
            _print_json({"ok": not errors, "errors": errors, "warnings": []}, args)
        if errors:
            if args.json:
                _emit_json_error(
                    args, "template-invalid", f"{len(errors)} template error(s)",
                    hint="Fix the reported template errors and run `lliki templates validate` again.",
                )
            else:
                for error in errors:
                    print(f"ERROR: {error}")
            return 2
        if not args.json:
            print("Template pack is valid.")
        return 0
    if args.templates_command in {"path", "list", "new", "import", "set-default"}:
        return _document_templates(args)
    if args.template_dir:
        os.environ["LLIKI_TEMPLATE_DIR"] = str(_root(args.template_dir))
    root = _root(args.root)
    if args.templates_command == "diff":
        diffs = _template_diff(root)
        if args.json:
            _print_json(diffs, args)
        elif not diffs:
            print("No managed template updates or missing files detected.")
        else:
            for item in diffs:
                print(f"{item['status']:28} {item['path']}")
        if diffs and args.json:
            _emit_json_error(
                args, "template-updates-available",
                f"{len(diffs)} managed template file(s) differ or are missing",
                hint="Run `lliki templates sync` to apply the reported changes.",
            )
        return 1 if diffs else 0
    if args.templates_command == "sync":
        wants_interactive = not args.yes and sys.stdin.isatty()
        if wants_interactive:
            interaction.refuse_prompt(
                "template sync confirmation",
                "Pass --yes to apply template updates without prompting.",
                flag=bool(getattr(args, "non_interactive", False)),
            )
        result = apply_template_pack(
            root,
            interactive=wants_interactive,
            yes=args.yes,
            dry_run=args.dry_run,
        )
        if args.json:
            _print_json({
                "ok": True,
                **asdict(result),
                "dry_run": args.dry_run,
                "changed_paths": [*result.created, *result.updated],
            }, args)
        else:
            print(_result_text(result))
        return 0
    return 2


def _read_supplied(
    file: Optional[str], use_stdin: bool, *, what: str, non_interactive: bool = False
) -> Optional[str]:
    """Text from ``--file``/``--stdin``; ``None`` when neither was given."""
    from .core.creation import read_file_text, read_stdin_text

    if file and use_stdin:
        raise ValueError(f"Use either --file or --stdin for {what}, not both")
    if file:
        return read_file_text(file)
    if use_stdin:
        interaction.refuse_tty_stdin(
            what,
            "Pass --file PATH instead, or pipe the content on stdin with --stdin "
            "(for example `--stdin < content.md`).",
            flag=non_interactive,
        )
        return read_stdin_text()
    return None


def _document_templates(args: argparse.Namespace) -> int:
    from .core import doctemplates as dtpl

    root = _root(args.root)
    command = args.templates_command
    if command == "path":
        kind = cfg.normalize_kind(args.type) if args.type else None
        directory = (
            dtpl.repo_dir(root, kind) if kind else root / dtpl.REPO_TEMPLATES
        ) if args.repo else (dtpl.user_dir_for(kind) if kind else cfg.user_templates_dir())
        if args.json:
            _print_json({"ok": True, "path": str(directory), "type": kind, "repository": bool(args.repo)}, args)
        else:
            print(directory)
        return 0
    if command == "list":
        kind = cfg.normalize_kind(args.type) if args.type else None
        config = cfg.load_config()
        rows = []
        for item in dtpl.list_templates(root, kind):
            configured = cfg.document_options(config, item.kind).get("default_template")
            rows.append({
                "type": item.kind,
                "name": item.name,
                "level": item.level,
                "path": str(item.path) if item.path else None,
                "configured_default": item.name == configured,
            })
        if args.json:
            _print_json(rows, args)
        else:
            for row in rows:
                mark = " (default)" if row["configured_default"] else ""
                print(f"{row['type']:12} {row['name']:20} {row['level']:11}{mark} {row['path'] or ''}".rstrip())
        return 0
    kind = cfg.normalize_kind(args.type)
    if command == "set-default":
        if dtpl.find_template(root, kind, args.name) is None:
            raise ValueError(f"Unknown {kind} template {args.name!r}; run `lliki templates list {kind}`")
        cfg.set_value(f"documents.{dtpl.FOLDER_FOR_KIND[kind]}.default_template", args.name)
        path = cfg.config_path()
        if args.json:
            _print_json({
                "ok": True, "path": str(path), "type": kind, "name": args.name,
                "changed_paths": [str(path)], "warnings": [],
            }, args)
        else:
            print(f"Default {kind} template set to {args.name} in {path}")
        return 0
    if command == "new":
        content = _read_supplied(
            args.file, args.stdin, what="the template body",
            non_interactive=bool(getattr(args, "non_interactive", False)),
        )
        if content is None and args.paste:
            interaction.refuse_prompt(
                "template content",
                "Pass --file or --stdin instead of --paste.",
                flag=bool(getattr(args, "non_interactive", False)),
            )
            if sys.stdin.isatty() and sys.stdout.isatty():
                from .core.creation import read_tty_text

                content = read_tty_text(f"Paste template content, then end input ({'Ctrl-Z' if os.name == 'nt' else 'Ctrl-D'}):")
        if content is None:
            content = dtpl.scaffold(kind)
        path = dtpl.create_template(root, kind, args.name, content, repo=args.repo)
        if args.json:
            _print_json({
                "ok": True, "path": str(path), "type": kind, "name": args.name,
                "changed_paths": [str(path)], "warnings": [],
            }, args)
        else:
            print(f"Created template {path}")
        return 0
    if command == "import":
        source = Path(args.path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"Template file not found: {source}")
        path = dtpl.create_template(root, kind, args.name, dtpl.read_template_file(source), repo=args.repo)
        if args.json:
            _print_json({
                "ok": True, "path": str(path), "type": kind, "name": args.name,
                "changed_paths": [str(path)], "warnings": [],
            }, args)
        else:
            print(f"Imported template {path}")
        return 0
    return 2


def command_config(args: argparse.Namespace) -> int:
    command = args.config_command
    if command == "path":
        path = cfg.config_path()
        if args.json:
            _print_json({"ok": True, "path": str(path), "exists": path.is_file()}, args)
        else:
            print(path)
        return 0
    if command == "init":
        created = cfg.init_config()
        path = cfg.config_path()
        if args.json:
            _print_json({
                "ok": True, "path": str(path), "created": created,
                "changed_paths": [str(path)] if created else [], "warnings": [],
            }, args)
        else:
            print(("Created " if created else "Already exists: ") + str(path))
        return 0
    if command == "set":
        value = cfg.parse_value(args.value)
        cfg.set_value(args.key, value)
        path = cfg.config_path()
        if args.json:
            _print_json({
                "ok": True, "path": str(path), "key": args.key, "value": value,
                "changed_paths": [str(path)], "warnings": [],
            }, args)
        else:
            print(f"Set {args.key} in {path}")
        return 0
    if command == "validate":
        path = cfg.config_path()
        raw = cfg.read_raw(path)
        if raw is None:
            if args.json:
                _print_json({
                    "ok": True, "path": str(path), "exists": False, "errors": [], "warnings": [],
                }, args)
            else:
                print(f"No config file at {path}; built-in defaults apply.")
            return 0
        errors, warnings = cfg.validate_config(raw)
        if args.json:
            _print_json({
                "ok": not errors, "path": str(path), "exists": True, "errors": errors, "warnings": warnings,
            }, args)
        else:
            for warning in warnings:
                print(f"WARNING: {warning}")
            for error in errors:
                print(f"ERROR: {error}")
        if errors:
            if args.json:
                _emit_json_error(
                    args, "config-invalid", f"{len(errors)} configuration error(s)",
                    hint="Fix the reported errors in config.json and run `lliki config validate` again.",
                )
            return 2
        if not args.json:
            print(f"Configuration is valid: {path}")
        return 0
    effective = cfg.load_config()
    payload = {
        "schema_version": JSON_SCHEMA_VERSION,
        "path": str(cfg.config_path()),
        "exists": cfg.config_path().is_file(),
        "config": effective,
    }
    if args.json:
        _print_json(payload, args)
    else:
        print(json.dumps(effective, indent=2, ensure_ascii=False))
    return 0


def _result_text(result) -> str:
    lines = []
    for label, values in (("Created", result.created), ("Updated", result.updated), ("Preserved", result.preserved)):
        if values:
            lines.append(f"{label}: " + ", ".join(values))
    for warning in result.warnings:
        lines.append(f"WARNING: {warning}")
    return "\n".join(lines) or "No changes."


def _create_from_args(args: argparse.Namespace, kind: str) -> int:
    """Shared Markdown capture handler for `-n` and the `new` subcommand."""
    from .core.creation import CreateOptions, create as create_markdown

    issue = None
    if getattr(args, "from_issue", None):
        if args.file or args.stdin or args.template:
            raise ValueError("--from-issue takes inline text only, not --file, --stdin or --template")
        issue = issues.check_unowned(_root(args.root), args.from_issue)
        args.title = args.title or issue.title
        link = f"Fixes {issue.id} (see [[tasks/known-issues]])."
        args.new = f"{args.new}\n\n{link}" if getattr(args, "new", None) else link
    start = getattr(args, "start", False)
    options = CreateOptions(
        kind=kind,
        text=getattr(args, "new", None) or None,
        file=args.file,
        use_stdin=args.stdin,
        title=args.title,
        template=args.template,
        tags=getattr(args, "tags", None),
        priority=getattr(args, "priority", None),
        prefix=getattr(args, "prefix", None),
        filename=args.filename,
        index=args.index,
        private=args.private,
        start=start,
        issue_id=issue.id if issue and start else None,
        dry_run=bool(getattr(args, "dry_run", False)),
    )
    root = _root(args.root)
    result = create_markdown(root, options, non_interactive=bool(getattr(args, "non_interactive", False)))
    if issue is not None:
        result["issue"] = issue.id
        if not start and not result["dry_run"]:
            issues.assign(root, issue.id, Path(result["path"]))
    if getattr(args, "json", False):
        _print_json(result, args)
    else:
        verb = "Would create" if result["dry_run"] else "Created"
        details = []
        if kind == "task":
            details.append(f"id {result['id']}")
        details.append("private" if result["private"] else "shared")
        details.append("indexed" if result["indexed"] else "not indexed")
        details.append(f"template {result['template']} ({result['template_level']})")
        print(f"{verb} {result['path']} ({', '.join(details)}); title from {result['title_source']}.")
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
        if options.start:
            if options.dry_run:
                print(f"Would make {result['id']} active.")
            else:
                print(lifecycle.format_result(result["start"]))
    return 0


def _add_creation_args(parser: argparse.ArgumentParser, kind: str, *, suppress: bool = False, include_new: bool = True) -> None:
    default = argparse.SUPPRESS if suppress else None
    if include_new:
        parser.add_argument(
            "-n", "--new", nargs="?", const="", default=default, metavar="TEXT",
            help=f"Create a {kind} from TEXT (Markdown ok), --file, --stdin, or multiline terminal input when TEXT is omitted",
        )
    parser.add_argument("--file", default=default, help="Read the content from this UTF-8 file")
    parser.add_argument(
        "--stdin", action="store_true", default=argparse.SUPPRESS if suppress else False,
        help="Read the content from standard input",
    )
    parser.add_argument(
        "--title", default=default,
        help="Explicit title (otherwise first H1, --filename stem or --file name, first line)",
    )
    parser.add_argument(
        "--template", default=default,
        help="Named template (repository > user > built-in); with no content in a terminal, prompts for its sections",
    )
    parser.add_argument(
        "--tag", dest="tags", action="append", default=default,
        help="Tag to add when creating (repeatable); with `list`, only items with this tag",
    )
    parser.add_argument("--filename", default=default, help="Override the generated file name (must end in .md)")
    parser.add_argument(
        "--non-interactive", action="store_true", default=argparse.SUPPRESS if suppress else False,
        help="Never prompt: fail fast when content is missing (also LLIKI_NO_INPUT=1); explicit input still works",
    )
    parser.add_argument("--index", dest="index", action="store_const", const=True, default=default,
                        help="List the document in its folder index")
    parser.add_argument("--no-index", dest="index", action="store_const", const=False, default=default,
                        help="Do not refresh the folder index")
    parser.add_argument("--private", dest="private", action="store_const", const=True, default=default,
                        help="Keep the note out of tracked indexes and the Git index" if kind == "note" else argparse.SUPPRESS)
    parser.add_argument("--public", dest="private", action="store_const", const=False, default=default,
                        help="Share the note (not private)" if kind == "note" else
                        "Share the document, also when the text or configuration says private (only notes can be private)")
    if kind == "task":
        parser.add_argument("--start", action="store_true", default=argparse.SUPPRESS,
                            help="Start the new task and make it active in the scratchpad")
        parser.add_argument("--priority", default=default, help="critical, high, normal or low")
        parser.add_argument("--prefix", default=default, help="Task id prefix (default from config, TASK)")
        parser.add_argument("--from-issue", dest="from_issue", default=default, metavar="KI-nnn",
                            help="Create the task that fixes this known issue; each links to the other")


def _add_new_subcommand_args(parser: argparse.ArgumentParser, kind: str) -> None:
    """`new` takes the same capture options as `-n`, plus optional inline TEXT."""
    parser.add_argument(
        "new", nargs="?", metavar="TEXT", default=argparse.SUPPRESS,
        help="Content for the new document (Markdown ok); omit for --file, --stdin or terminal input",
    )
    parser.add_argument("--root", default=argparse.SUPPRESS)
    parser.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                        help="Show what would be created; write nothing")
    parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="Machine-readable result")
    _add_creation_args(parser, kind, suppress=True, include_new=False)


def _command_counter(args: argparse.Namespace) -> int:
    root = _root(args.root)
    if getattr(args, "counter_command", None) == "rebuild":
        report = taskids.rebuild(root, dry_run=args.dry_run)
    else:
        report = taskids.status(root)
    report = _with_missing_wiki(report, root, "wiki/tasks")
    if args.json:
        _print_json({**report, "ok": not report["duplicates"]}, args)
    else:
        rebuilt = getattr(args, "counter_command", None) == "rebuild"
        if not report["persisted"]:
            print("No persisted counter (not at a Git repository root): ids are derived from existing tasks on every creation.")
        elif rebuilt:
            print(f"Counter {'would be ' if report['dry_run'] else ''}set to {report['highest']} "
                  f"(was {report['previous']}) from {report['tasks']} task(s): {report['path']}")
        else:
            print(f"Counter: {report['recorded_highest']} recorded, {report['scanned_highest']} in tasks; next id number {report['next']}")
        print(f"Highest id number in tasks: {report['highest' if rebuilt else 'scanned_highest']}; tasks: {report['tasks']}")
        for key, paths in report["duplicates"].items():
            print(f"CONFLICT: id {key} is used by {', '.join(paths)}")
        for line in report["mismatches"]:
            print(f"WARNING: {line}")
        for warning in report.get("warnings", ()):
            print(f"WARNING: {warning}", file=sys.stderr)
    if report["duplicates"] and args.json:
        _emit_json_error(
            args, "task-id-conflict", f"{len(report['duplicates'])} duplicate task id(s)",
            hint="Rename one of the conflicting task files and retry.",
        )
    return 2 if report["duplicates"] else 0


LIFECYCLE_COMMANDS = ("start", "standby", "block", "resume", "complete", "reopen", "cancel")


def _with_missing_wiki(data: dict, root: Path, folder: str = "wiki") -> dict:
    """Add ``warnings`` only when the folder is missing, so other output stays the same."""
    warnings = missing_wiki_warnings(root, folder)
    return {**data, "warnings": warnings} if warnings else data


def _print_task_list(data: dict, brief: bool = False) -> None:
    if brief:
        for task in data["tasks"]:
            print(f"{task['id']}  {task['status']}  {task['title']}  {task['path']}")
    else:
        for task in data["tasks"]:
            flags = (" [active]" if task["active"] else "") + (" [private]" if task["private"] else "")
            raw = f" (stored as {task['status_raw']})" if task["status_raw"] else ""
            reason = f" - {task['reason']}" if task["reason"] else ""
            print(f"{task['id']}  {task['status']}{raw}  {task['priority']}  {task['title']}{flags}{reason}")
    print(f"{data['count']} task(s){_showing_suffix(data)}")
    for warning in data.get("warnings", ()):
        print(f"WARNING: {warning}", file=sys.stderr)


def _without_private_name(root: Path, result: dict, message: str) -> str:
    """The file name of a private task repeats its title: show only the id, as plain ``lliki`` does."""
    task = result.get("task") or {}
    shown = shown_path(root, task["path"]) if task.get("path") else None
    if shown is None or shown == task["path"]:
        return message
    return message.replace(task["path"], shown).replace(task.get("id") or Path(task["path"]).stem, shown)


def _lifecycle(args: argparse.Namespace) -> int:
    """``lliki task list|show|start|standby|block|resume|complete|reopen|cancel``.

    Exit codes: 0 success (also an idempotent repeat), 1 transition refused
    (nothing changed), 2 usage or environment error.
    """
    root = _root(args.root)
    command = args.tasks_command
    if command == "list":
        data = lifecycle.list_tasks(root, args.status)
        return _render_tasks_list(args, _with_missing_wiki(data, root, "wiki/tasks"))
    if command == "show":
        data = lifecycle.show_task(root, args.task)
        if args.json:
            _print_json(data, args)
        else:
            print(f"{data['id']}  {data['title']}")
            print(f"  status: {data['status']}" + (f" (stored as {data['status_raw']})" if data["status_raw"] else ""))
            print(f"  priority: {data['priority']}; updated: {data['updated'] or 'n/a'}; private: {'yes' if data['private'] else 'no'}")
            print(f"  file: {data['path']}")
            if data["reason"]:
                print(f"  reason: {data['reason']}")
            print(f"  scratchpad: {'this is the active task' if data['active'] else 'not the active task'}"
                  f"; saved handover: {'yes' if data['handover_available'] else 'no'}")
            for other in data["active_in_other_worktrees"]:
                print(f"  active in another worktree: {other} (its unsaved scratchpad is not visible here)")
            print(f"  allowed commands: {', '.join(data['allowed']) or 'none'}")
            ev = data["evidence"]
            print(f"  evidence: {ev['shared']} shared, {ev['private']} private, {ev['missing']} missing")
            if data["checks"]:
                print(f"  checks: {data['checks']}")
        return 0
    try:
        result = lifecycle.transition(
            root, command, args.task, reason=args.reason,
            standby_current=getattr(args, "standby_current", False), dry_run=args.dry_run,
            result=getattr(args, "result", None), result_file=getattr(args, "result_file", None),
            validation=getattr(args, "validation", None),
            validation_file=getattr(args, "validation_file", None),
            from_worktree=getattr(args, "from_worktree", None),
            base=getattr(args, "base", None), not_verified=getattr(args, "not_verified", None),
        )
    except lifecycle.Refused as refused:
        if args.json:
            data = dict(refused.result)
            data["error_message"] = str(refused)
            _print_json(data, args)
            hint = "Run `lliki task show TASK` to see the allowed commands."
            if data.get("error") == "summary-conflict":
                hint = "Edit the task's Result/Validation section by hand, or omit the conflicting summary option."
            _emit_json_error(args, str(data.get("error") or "refused"), str(refused), hint=hint)
        else:
            print(f"REFUSED: {_without_private_name(root, refused.result, str(refused))}", file=sys.stderr)
        return 1
    if args.json:
        _print_json(result, args)
    else:
        print(_without_private_name(root, result, lifecycle.format_result(result)))
    return 0


def _evidence(args: argparse.Namespace) -> int:
    """``lliki task evidence add|list|remove``. Exit codes: 0 success (also an
    idempotent repeat), 1 refused or ``list --check`` found missing files,
    2 usage or environment error. Referenced files are never modified."""
    root = _root(args.root)
    record = find_task(root, args.task)
    action = args.evidence_command
    if action in {"capture", "refresh"}:
        result = completion.record_evidence(root, record, base=args.base, commit=args.commit,
                                            not_verified=args.not_verified, dry_run=args.dry_run)
        if args.json:
            _print_json(result, args)
        else:
            print(result["block"])
        return 0
    try:
        if action == "add":
            result = task_evidence.add(
                root, record, args.path, evidence_type=args.type, description=args.description,
                shared=args.shared, dry_run=args.dry_run,
            )
        elif action == "remove":
            result = task_evidence.remove(root, record, args.path, dry_run=args.dry_run)
        else:
            result = task_evidence.evidence_report(root, record)
    except task_evidence.Refused as refused:
        if args.json:
            data = dict(refused.result)
            data["error_message"] = str(refused)
            _print_json(data, args)
            _emit_json_error(
                args, str(data.get("error") or "refused"), str(refused),
                hint="Run `lliki task evidence list TASK` to see the current references.",
            )
        else:
            print(f"REFUSED: {refused}", file=sys.stderr)
        return 1
    if args.json:
        _print_json(result, args)
    elif action == "list":
        for ref in result["references"]:
            print(task_evidence.format_reference(ref))
        counts = result["counts"]
        print(f"{counts['total']} reference(s): {counts['shared']} shared, {counts['private']} private, {counts['missing']} missing")
        print(result["note"])
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
        if counts["missing"]:
            print(f"WARNING: {counts['missing']} referenced file(s) are missing", file=sys.stderr)
    else:
        ref = result["reference"]
        verb = "Would " if result["dry_run"] else ""
        if action == "add":
            if result.get("duplicate"):
                print(f"{ref['path']} is already linked to {result['task']['id']} ({ref['visibility']}): nothing to do.")
            else:
                print(f"{verb}{'Link' if verb else 'Linked'} {ref['path']} to {result['task']['id']} "
                      f"as {ref['visibility']} {ref['type']} evidence.")
        else:
            print(f"{verb}{'Remove' if verb else 'Removed'} the {result['visibility']} reference to {ref['path']} "
                  f"from {result['task']['id']}; the file itself was not touched.")
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
    if action == "list" and args.check and result["counts"]["missing"]:
        if args.json:
            _emit_json_error(
                args, "evidence-missing", f"{result['counts']['missing']} referenced file(s) are missing",
                hint="Restore the files or remove their references.",
            )
        return 1
    return 0


def _confirm_stored(args: argparse.Namespace, checks: Sequence[dict], heading: str) -> bool:
    """Show the stored commands and ask before they run. ``--yes`` answers in advance."""
    print(heading, file=sys.stderr)
    for check in checks:
        where = f"  (in {check['cwd']})" if check.get("cwd", ".") != "." else ""
        print(f"  {check['number']}  {verify.command_text(check['command'])}{where}", file=sys.stderr)
    if args.yes:
        return True
    if args.json or not sys.stdin.isatty():
        raise CliError("This runs stored commands: check the list above, then add --yes",
                       code="confirmation-required", hint="Add --yes after reading the commands.")
    interaction.ensure_prompt_allowed("permission to run the commands", "Add --yes after reading them.")
    if interaction.prompt("Run them? [y/N] ").strip().lower() in {"y", "yes"}:
        return True
    print("Nothing was run.")
    return False


def _task_or_active(args: argparse.Namespace, root: Path, *, numbered: bool = False) -> TaskRecord:
    """The named task, or without a name the one in the scratchpad, which is then announced.

    The line goes to stderr, so a redirected summary stays clean; JSON has it in ``task``."""
    if args.task is None:
        record = require_active_task(root)
        status, task_id = canonical_status(record.status), shown_id(record)
        if status in FINISHED_STATUSES:  # a leftover scratchpad: new results do not belong to finished work
            action = getattr(args, "verify_command", None)
            form = f"verify {action} {task_id}" if action else f"summary {task_id}"
            raise CliError(
                f"The scratchpad names {task_id}, which is {status}, so it is not used without its id. To use it anyway: "
                f"`lliki task {form}{' -- COMMAND' if action == 'run' else ''}`",
                code="no-active-task", hint="Start or resume a task, or give a task id.")
        if not args.json:
            print(f"Active task: {task_label(record)}", file=sys.stderr)
        return record
    try:
        return find_task(root, args.task)
    except TaskLookupError as exc:
        if numbered and args.task.isdigit() and str(exc).startswith("No such task"):
            raise CliError(
                f"{args.task} is not a task id. To choose a check by its number, give the task id first: "
                f"`lliki task verify {args.verify_command} TASK {args.task}`",
                code="task-not-found", hint="Without a number, the task id may be left out.") from None
        raise


def _summary(args: argparse.Namespace) -> int:
    """``lliki task summary``. Exit codes: 0 success, 2 usage or environment error."""
    root = _root(args.root)
    data = changesummary.summarize(root, _task_or_active(args, root), base_ref=args.base, since=args.since)
    if args.json:
        _print_json(data, args)
    else:
        print(changesummary.render(data), end="")
    return 0


def _verify(args: argparse.Namespace) -> int:
    """``lliki task verify run|status|rerun|contrast|forget``. Exit codes: 0 success, 1 a check
    failed (or ``status --check`` found one that is not valid), 2 usage or environment error."""
    root = _root(args.root)
    action = args.verify_command
    linked: list = []
    record = _task_or_active(args, root, numbered=action in {"rerun", "contrast"})
    if action == "status":
        result = verify.status(root, record)
        valid = bool(result["checks"]) and result["counts"]["valid"] == len(result["checks"])
        if args.json:
            _print_json(result, args)
        else:
            for check in result["checks"]:
                print(verify.format_check(check))
            unlinked = verify.unlinked_line(result)
            if unlinked:
                print(unlinked)
            if result["checks"]:
                print(result["note"])
            elif result["unrecorded"]:
                print(f"unrecorded: {record.task_id} describes a validation, but no check is recorded on this machine.")
            else:
                print(f"{record.task_id} has no recorded checks on this machine.")
            if result["evidence"]:
                print(completion.line(result["evidence"]))
        if args.check and not valid:
            if args.json:
                _emit_json_error(args, "checks-not-valid", "Not every recorded check is valid",
                                 hint=f"Run `lliki task verify rerun {record.task_id}`.")
            return 1
        return 0
    if action == "forget":
        result = verify.forget(root, record, args.number)
        if args.json:
            _print_json(result, args)
        else:
            print(f"Removed check {args.number} of {record.task_id}.")
        return 0
    if action == "contrast":
        check = contrast.choose(root, record, args.number)
        if not _confirm_stored(args, [check], "This runs, on the code from before the change, in a temporary worktree:"):
            return 0
        result = contrast.run(root, record, check, base_ref=args.base)
        if args.json:
            _print_json(result, args)
        else:
            for wanted in (contrast.PASSES, contrast.INCONCLUSIVE):
                names = [name for name, state in result["tests"].items() if state == wanted]
                for name in names[:8]:
                    print(f"{wanted:<13} {name}")
                if len(names) > 8:
                    print(f"{wanted:<13} and {len(names) - 8} more (all with --json)")
            print(contrast.describe(result))
            print(result["note"])
        return 0
    if action == "run":
        result = verify.run(root, record, args.argv_command, watch=args.watch or (), timeout=args.timeout,
                            cwd=args.cwd, shared=args.shared, linked=args.criteria or ())
        results = [result]
        if args.criteria and not args.json and not record.private:  # a wrong number is seen at once
            from .core.contextexport import one_line

            linked = [f"   criterion {item.number}: {one_line(item.text)}" for item in criteria.read(read_text_exact(record.path))
                      if item.number in result["check"]["criteria"]]
    else:
        checks = verify.select(root, record, args.numbers, everything=args.all)
        if not checks:
            print("Every recorded check is still valid; nothing to run.", file=sys.stderr)
        else:
            if not _confirm_stored(args, checks, "This runs, from the records on this machine:"):
                return 0
        result = verify.rerun(root, record, checks)
        results = result["results"]
    if args.json:
        _print_json(result, args)
    else:
        for item in results:
            if item["output_tail"]:
                print(item["output_tail"])
            print(verify.format_check(item["check"]))
            for line in linked:
                print(line)
            for warning in item["warnings"]:
                print(f"WARNING: {warning}", file=sys.stderr)
    if not result["ok"] and args.json:
        _emit_json_error(args, "check-failed", "A check did not pass", hint="Read output_tail in the JSON result.")
    return 0 if result["ok"] else 1


def command_overview(args: argparse.Namespace) -> int:
    """Plain ``lliki``: the logo in a terminal, then the short status and the four commands.
    Always exits 0; writes nothing."""
    from .branding import banner_enabled, print_logo

    if sys.stdout.isatty() and banner_enabled():
        print_logo()
    print(f"lliki {_package_version()}")
    print("\n".join(overview.short_status(_root(args.root))))
    print()
    print("\n".join(overview.daily_commands()))
    print("\nRun `lliki --help` for the everyday commands.")
    return 0


def command_issues(args: argparse.Namespace) -> int:
    """``lliki issues [list|show|new|resolve]``. Exit codes: 0 success, 2 usage or environment error."""
    root = _root(args.root)
    command = getattr(args, "issues_command", None)
    if command in {None, "list"}:
        data = records.list_records(root, issues.ISSUE)
        tasks = {entry.id: entry.field(issues.OWNER_FIELD) for entry, _ in issues.read_entries(root)}
        for entry in data["entries"]:
            entry.pop("date", None)
            entry["task"] = tasks.get(entry["id"]) or None
        if args.json:
            _print_json(data, args)
        else:
            for entry in data["entries"]:
                print(f"{entry['id']}  {entry['title']}" + (f"  ({entry['task']})" if entry["task"] else ""))
            print(f"{data['count']} known issue(s)")
        return 0
    if command == "show":
        data = records.show_record(root, issues.ISSUE, args.ref)
        if args.json:
            _print_json(data, args)
        else:
            print(data["text"])
        return 0
    if command == "resolve":
        result = issues.resolve(root, args.ref, args.task, note=args.note, dry_run=args.dry_run)
        verb = "Would resolve" if args.dry_run else "Resolved"
        text = f"{verb} {result['id']} (fix recorded in {result['recorded_in']}; entry removed from {result['path']})."
    else:
        if args.include_error and args.from_capture is None:
            raise ValueError("--include-error needs --from-capture")
        body = _read_supplied(args.file, args.stdin, what="the entry body", non_interactive=False)
        reproduce, found_in = args.reproduce, args.found_in
        if args.from_capture is not None:
            captured = capture.find(root, args.from_capture)
            reproduce = reproduce or capture.reproduce_text(captured, include_error=args.include_error)
            found_in = found_in or capture.public_task(root, captured)
        result = issues.create(root, title=args.title, found_in=found_in, impact=args.impact,
                               reproduce=reproduce, workaround=args.workaround, body=body, dry_run=args.dry_run)
        if args.from_capture is not None:
            result["warnings"] = list(result["warnings"]) + ["the entry holds a captured command and its file is "
                                                             "tracked by Git: check that it names nothing private"]
            if not args.dry_run:
                capture.drop(root, [args.from_capture])
        if args.dry_run:
            text = f"Would append {result['id']} to {result['path']} (dry run; nothing was written):\n\n{result['entry'].rstrip()}"
        else:
            text = f"Recorded {result['id']} in {result['path']}"
        if result["tbd"]:
            result["warnings"] = list(result["warnings"]) + [f"left as TBD (not supplied): {', '.join(result['tbd'])}"]
    if args.json:
        _print_json(result, args)
    else:
        print(text)
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
    return 0


def command_capture(args: argparse.Namespace) -> int:
    """``lliki capture [-- COMMAND|list|show|record|drop]``. Exit codes: that of COMMAND when one
    runs, otherwise 0 success, 2 usage or environment error."""
    root = _root(args.root)
    action = getattr(args, "capture_command", None)
    if args.argv_command is not None:
        if action:
            raise ValueError("Use either `lliki capture -- COMMAND` or a subcommand")
        # With --json the document owns stdout, so the command's output goes to stderr.
        capture.wait_for_next_second(root, verify.command_text(args.argv_command), capture.folder_of(root, Path.cwd()))
        began = verify.stamp()
        ran = capture.run(args.argv_command, copy_to=(sys.stderr if args.json else sys.stdout).buffer)
        try:
            entry = capture.record(root, args.argv_command, ran.exit_code, ran.output, cwd=Path.cwd(),
                                   summary_failed=ran.summary_failed, began=began)
        except (OSError, ValueError) as exc:  # the command's own result matters more
            entry = None
            print(f"WARNING: not captured: {exc}", file=sys.stderr)
        unclear = capture.unclear_pass(entry, ran.exit_code)
        entry = capture.public(entry) if entry else None
        if args.json:
            args._json_error_emitted = True  # a failing command is a result here, not an lliki error
            _print_json({"schema_version": JSON_SCHEMA_VERSION, "ok": ran.exit_code == 0, "command": "capture run",
                         "exit_code": ran.exit_code, "capture": entry, "warnings": [unclear] if unclear else []}, args)
        elif unclear:
            print(f"lliki: {unclear}", file=sys.stderr)
        elif entry:
            print(f"lliki: capture {entry['number']} {entry['state']}", file=sys.stderr)
        return ran.exit_code
    if action == "record":
        output = sys.stdin.buffer.read().decode("utf-8", errors="replace") if args.stdin else ""
        keep = args.exit_code == 0 or capture.worth_keeping(args.command_line, args.exit_code)
        entry = capture.record(root, args.command_line, args.exit_code, output,
                               cwd=Path(args.cwd) if args.cwd else None) if keep else None
        unclear = capture.unclear_pass(entry, args.exit_code)
        result = {"schema_version": JSON_SCHEMA_VERSION, "ok": True, "command": "capture record",
                  "capture": capture.public(entry) if entry else None, "warnings": [unclear] if unclear else []}
        text = unclear or (f"capture {entry['number']} {entry['state']}" if entry
                else "passed; no captured failure of this worktree to update" if args.exit_code == 0 else "nothing to store")
    elif action == "show":
        entry = capture.public(capture.find(root, args.number, args.worktree))
        result = {"schema_version": JSON_SCHEMA_VERSION, "ok": True, "command": "capture show", "capture": entry, "warnings": []}
        text = capture.format_line(entry, full=True) + (f"\n\n{entry['output']}" if entry["output"] else "")
    elif action == "drop":
        gone = capture.drop(root, args.numbers, everything=args.all, worktree=args.worktree)
        result = {"schema_version": JSON_SCHEMA_VERSION, "ok": True, "command": "capture drop", "dropped": gone, "warnings": []}
        text = f"Dropped {len(gone)} capture(s)."
    else:
        result = capture.listing(root)
        lines = [capture.format_line(entry) for entry in result["captures"]]
        lines.append(f"{result['counts']['failing']} failing, {result['counts']['passed_later']} passed later")
        for other in result["other_worktrees"]:
            lines.append(f"Worktree {other['worktree']}{'' if other['known'] else ' (not known, recorded before 1.5.0)'}: "
                         f"{other['counts']['failing']} failing, {other['counts']['passed_later']} passed later "
                         f"(show or drop with --worktree {shlex.quote(other['worktree'])})")
            lines += [capture.format_line(entry) for entry in other["captures"]]
        lines += [f"WARNING: {warning}" for warning in result["warnings"]]
        text = "\n".join(lines)
    if args.json:
        _print_json(result, args)
    else:
        print(text)
    return 0


def _wants_creation(args: argparse.Namespace, subcommand: str) -> bool:
    """A category command creates a document with ``-n``, with the ``new``
    subcommand, or when ``--file``/``--stdin`` supplies the content. A subcommand
    owns its own ``--file``."""
    command = getattr(args, subcommand, None)
    if command == "new":
        return True
    if getattr(args, "new", None) is not None:
        return True
    return command is None and bool(getattr(args, "file", None) or getattr(args, "stdin", False))


TASK_BRIEF_FIELDS = ("id", "status", "title", "path")
DOCUMENT_BRIEF_FIELDS = ("path", "created", "title")


def _showing_suffix(data: dict) -> str:
    return f" (showing {data['returned']}; use --limit 0 for all)" if data.get("truncated") else ""


def _list_limit(args: argparse.Namespace) -> Optional[int]:
    """Validate --limit for lists that slice here (None = option not supplied; 0 = all)."""
    value = getattr(args, "limit", None)
    if value is None:
        return None
    if value < 0:
        raise CliError("--limit must be 0 (all) or positive", code="invalid-input")
    return value


def _limit_list(data: dict, key: str, limit: Optional[int]) -> dict:
    """Keep at most ``limit`` items of ``data[key]`` after filtering and sorting.

    ``count`` stays the filtered total; ``returned`` and ``truncated`` are added
    only when the option was supplied so the default JSON schema is unchanged."""
    if limit is None:
        return data
    items = data[key]
    shown = items if limit == 0 else items[:limit]
    data = dict(data)
    data[key] = shown
    data["count"] = len(items)
    data["returned"] = len(shown)
    data["truncated"] = len(shown) < len(items)
    return data


def _brief_list(data: dict, key: str, fields: Sequence[str]) -> dict:
    """Project each item of ``data[key]`` to the stable brief fields."""
    data = dict(data)
    data[key] = [{field: item.get(field) for field in fields} for item in data[key]]
    return data


def _render_list(args: argparse.Namespace, data: dict, render, *, brief: bool = False) -> int:
    if args.json:
        _print_json(data, args)
        return 0
    render(data, brief=brief)
    return 0


def _render_tasks_list(args: argparse.Namespace, data: dict) -> int:
    brief = bool(getattr(args, "brief", False))
    data = _limit_list(data, "tasks", _list_limit(args))
    if brief:
        data = _brief_list(data, "tasks", TASK_BRIEF_FIELDS)
    return _render_list(args, data, _print_task_list, brief=brief)


def _render_document_list(args: argparse.Namespace, data: dict, key: str, render) -> int:
    brief = bool(getattr(args, "brief", False))
    data = _limit_list(data, key, _list_limit(args))
    if brief:
        data = _brief_list(data, key, DOCUMENT_BRIEF_FIELDS)
    return _render_list(args, data, render, brief=brief)


def command_tasks(args: argparse.Namespace) -> int:
    if getattr(args, "start", False) and (
        args.tasks_command not in (None, "new") or not _wants_creation(args, "tasks_command")
    ):
        raise ValueError("--start requires task creation with -n or new")
    if getattr(args, "tasks_command", None) == "evidence":
        return _evidence(args)
    if getattr(args, "tasks_command", None) == "verify":
        return _verify(args)
    if getattr(args, "tasks_command", None) == "summary":
        return _summary(args)
    if getattr(args, "tasks_command", None) in {"list", "show", *LIFECYCLE_COMMANDS}:
        return _lifecycle(args)
    if _wants_creation(args, "tasks_command"):
        return _create_from_args(args, "task")
    if getattr(args, "tasks_command", None) == "counter":
        return _command_counter(args)
    # A bare `tasks` shows the task list; it never refreshes the
    # index (use `lliki status --fix` for that).
    root = _root(args.root)
    if not (root / "wiki" / "tasks").is_dir():
        raise FileNotFoundError("Missing wiki/tasks (run lliki init/update first)")
    return _render_tasks_list(args, lifecycle.list_tasks(root, None))


def command_index(args: argparse.Namespace) -> int:
    folders = None if args.all else ([args.folder] if args.folder else None)
    if args.check:  # strictly read-only: nothing is created, modified or locked
        result = check_indexes(_root(args.root), folders)
        if args.json:
            _print_json(result, args)
        else:
            _print_index_check(result)
        if not result["ok"] and args.json:
            _emit_json_error(
                args, "index-stale", "Folder indexes are missing, stale or have broken knowledge links",
                hint="Run `lliki status --fix` to refresh them, then re-run `lliki status`.",
            )
        return 0 if result["ok"] else 1
    result = refresh_indexes(_root(args.root), folders)
    if args.json:
        _print_json(result, args)
    else:
        for bucket in ("created", "refreshed", "unchanged"):
            if result[bucket]:
                print(f"{bucket}: " + ", ".join(result[bucket]))
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
    if result["warnings"] and args.json:
        _emit_json_error(
            args, "index-warnings", f"{len(result['warnings'])} index warning(s)",
            hint="Inspect the warnings and refresh the affected index again.",
        )
    return 1 if result["warnings"] else 0


def command_search(args: argparse.Namespace) -> int:
    result = knowledge_search.search(
        _root(args.root),
        knowledge_search.SearchOptions(
            query=args.query or "",
            scopes=args.scope,
            tags=args.tag or (),
            statuses=args.status or (),
            revision_statuses=args.revision_status or (),
            include_private=args.include_private,
            limit=args.limit,
        ),
    )
    if args.json:
        _print_json(result, args)
    else:
        print(knowledge_search.format_text(result))
        for warning in result["warnings"]:
            print(f"WARNING: {warning}", file=sys.stderr)
    return 0


def command_doc(args: argparse.Namespace) -> int:
    if _wants_creation(args, "doc_command"):
        return _create_from_args(args, "doc")
    if args.doc_command == "list":
        from .core.notes import list_folder_documents

        data = list_folder_documents(_root(args.root), "wiki/docs", tags=args.tags or (), visibility=_visibility(args))
        data["docs"] = data.pop("documents")
        data["schema_version"] = JSON_SCHEMA_VERSION
        return _render_document_list(args, data, "docs", _print_docs)
    if not getattr(args, "doc_command", None):
        raise ValueError("Use: lliki doc -n TEXT or lliki doc stale|revision-needed|reviewed PATH [--reason TEXT]")
    result = doc_revision.set_revision(
        _root(args.root),
        args.path,
        args.doc_command,
        reason=getattr(args, "reason", None),
        reviewed_on=getattr(args, "date", None),
        dry_run=args.dry_run,
    )
    if args.json:
        _print_json(result, args)
        return 0
    revision = result["revision"]
    verb = "Would mark" if result["dry_run"] else "Marked"
    if not result["changed"]:
        print(f"{result['path']}: already {revision['status']}; nothing changed.")
    else:
        extra = f" ({revision['reason']})" if revision["reason"] and revision["status"] != "current" else ""
        extra = f" (reviewed {revision['last_reviewed']})" if revision["status"] == "current" else extra
        print(f"{verb} {result['path']} {revision['status']}{extra}." + ("" if result["dry_run"] else " Index refreshed." if result["index"] == "refreshed" else ""))
    return 0


def _visibility(args: argparse.Namespace) -> str:
    return "private" if getattr(args, "private", False) else "public" if getattr(args, "public", False) else "all"


def _print_documents(data: dict, key: str, *, none: str, noun: str, brief: bool = False) -> None:
    """Same conventions as ``tasks list``: one line per item, flags in brackets, a count footer."""
    documents = data[key]
    if documents:
        if brief:
            for item in documents:
                print(f"{item['path']}  {item['created'] or '-'}  {item['title']}")
        else:
            name_width = max(len(item["filename"]) for item in documents)
            for item in documents:
                flags = " [private]" if item["private"] else ""
                print(f"{item['filename']:<{name_width}}  {item['created'] or '-':<10}  {item['title']}{flags}")
    else:
        print(none)
    print(f"{data['count']} {noun}(s) in {data['location']}{_showing_suffix(data)}")
    for warning in data["warnings"]:
        print(f"WARNING: {warning}", file=sys.stderr)


def _print_docs(data: dict, brief: bool = False) -> None:
    _print_documents(data, "docs", none="No documents.", noun="document", brief=brief)


def _print_notes(data: dict, brief: bool = False) -> None:
    _print_documents(data, "notes", none="No notes.", noun="note", brief=brief)


def _print_exploratory(data: dict, brief: bool = False) -> None:
    _print_documents(data, "exploratory", none="No exploratory documents.", noun="exploratory document", brief=brief)


def command_explore(args: argparse.Namespace) -> int:
    from .core.exploratory import list_exploratory

    if _wants_creation(args, "explore_command"):
        return _create_from_args(args, "exploratory")
    data = list_exploratory(_root(args.root), tags=getattr(args, "tags", None) or (), visibility=_visibility(args))
    return _render_document_list(args, data, "exploratory", _print_exploratory)


def command_document_show(args: argparse.Namespace) -> int:
    from .core.notes import find_document

    path = find_document(_root(args.root), args.name, args.document_folder)
    return _show_document(args, read_regular_text(path))


def _show_document(args: argparse.Namespace, text: str) -> int:
    if args.json:
        _print_json({"ok": True, "name": args.name, "text": text}, args)
    else:
        print(text)
    return 0


def command_notes(args: argparse.Namespace) -> int:
    from .core.notes import append_to_note, list_notes, search_notes, show_note

    if _wants_creation(args, "notes_command"):
        return _create_from_args(args, "note")
    root = _root(args.root)
    if args.notes_command in {None, "list"}:
        data = list_notes(root, tags=getattr(args, "tags", None) or (), visibility=_visibility(args))
        return _render_document_list(args, data, "notes", _print_notes)
    if args.notes_command == "show":
        return _show_document(args, show_note(root, args.name))
    if args.notes_command == "append":
        non_interactive = bool(getattr(args, "non_interactive", False))
        if args.file is None and sys.stdin.isatty():
            interaction.refuse_prompt(
                "note content",
                "Pass --file PATH (or --file - with piped input) instead.",
                flag=non_interactive,
            )
        if args.file in {None, "-"}:
            interaction.refuse_tty_stdin(
                "note content",
                "Pass --file PATH instead, or pipe the note text on stdin with --file - "
                "(for example `--file - < note.md`).",
                flag=non_interactive,
            )
            content = sys.stdin.read()
        else:
            content = Path(args.file).read_text(encoding="utf-8")
        path = append_to_note(root, args.name, content, heading=args.heading)
        if args.json:
            _print_json({
                "ok": True, "path": path, "name": args.name,
                "changed_paths": [path], "warnings": [],
            }, args)
        else:
            print(f"Appended to {path}")
        return 0
    if args.notes_command == "search":
        results = search_notes(root, args.term)
        if args.json:
            _print_json(results, args)
        else:
            for item in results:
                print(item["path"])
                for line in item["matches"]:
                    print(f"  {line}")
            if not results:
                print(f"No matches for: {args.term}")
        return 0
    return 2


def _print_records(kind: records.RecordKind, data: dict, brief: bool = False) -> None:
    """Same conventions as the other lists: one line per entry (id, date, status for decisions, title) and a count footer."""
    entries = data["entries"]
    if entries:
        if brief:
            for entry in entries:
                cells = [entry["id"], entry["date"] or "-"]
                if kind.has_status:
                    cells.append(entry.get("status") or "-")
                cells.append(entry["title"])
                print("  ".join(cells))
        else:
            id_width = max(len(entry["id"]) for entry in entries)
            status_width = max(len(entry.get("status") or "-") for entry in entries) if kind.has_status else 0
            for entry in entries:
                cells = [f"{entry['id']:<{id_width}}", f"{entry['date'] or '-':<10}"]
                if kind.has_status:
                    cells.append(f"{entry.get('status') or '-':<{status_width}}")
                cells.append(f"{entry['title']} [{entry['type']}]" if entry.get("type") else entry["title"])
                print("  ".join(cells))
    else:
        print(f"No {kind.plural}.")
    print(f"{data['count']} {kind.name}(s) in {data['location']}{_showing_suffix(data)}")
    for warning in data["warnings"]:
        print(f"WARNING: {warning}", file=sys.stderr)


def _print_record_search(kind: records.RecordKind, data: dict) -> None:
    for hit in data["results"]:
        marker = ""
        if "superseded_by" in hit:  # KI-007: the entry is no longer in force
            by = str(hit["superseded_by"])
            marker = f"  [superseded by {by}]" if by else "  [superseded; no replacement named]"
        print(f"{hit['id']}  score {hit['score']}  {hit['title']}{marker}")
        print(f"  matched: {', '.join(hit['matched'])}")
        snippet = hit["snippet"]
        if snippet:
            where = f"L{snippet['line']}" + (f" under '{snippet['heading']}'" if snippet["heading"] else "")
            print(f"  {where}: {snippet['text']}")
    if not data["results"]:
        print("No matches.")
    else:
        suffix = f" (showing {data['returned']}; use --limit 0 for all)" if data["truncated"] else ""
        print(f"{data['total']} result(s) in {data['location']}{suffix}")
    for warning in data["warnings"]:
        print(f"WARNING: {warning}", file=sys.stderr)


def _record_values(kind: records.RecordKind, args: argparse.Namespace) -> dict:
    values = {}
    for label, dest in kind.flags:
        value = getattr(args, dest, None)
        if isinstance(value, list):
            if kind is records.DECISION and dest == "options":
                records.check_options(value)
            value = "; ".join(item.strip() for item in value if item and item.strip())
        if value:
            values[label] = value
    return values


def command_records(args: argparse.Namespace) -> int:
    """``lliki decisions|lessons`` (aliases decision, lesson): bare/list, search, show, new.
    Exit codes: 0 success (also no matches), 2 usage or environment error."""
    kind = records.KINDS[args.record_kind]
    root = _root(args.root)
    command = getattr(args, "records_command", None)
    if command in {None, "list"}:
        data = records.list_records(
            root, kind, status=getattr(args, "status", None) or (), limit=getattr(args, "limit", 0),
            lesson_type=getattr(args, "lesson_type", None),
        )
        brief = bool(getattr(args, "brief", False))
        if brief:
            fields = ("id", "date", "status", "title") if kind.has_status else ("id", "date", "title")
            data = _brief_list(data, "entries", fields)
        return _render_list(
            args, data, lambda items, brief=False: _print_records(kind, items, brief=brief), brief=brief
        )
    if command == "search":
        data = records.search_records(root, kind, " ".join(args.terms), limit=args.limit)
        if args.json:
            _print_json(data, args)
        else:
            _print_record_search(kind, data)
        return 0
    if command == "show":
        data = records.show_record(root, kind, args.ref)
        if args.json:
            _print_json(data, args)
        else:
            print(data["text"])
        return 0
    body = _read_supplied(
        args.file, args.stdin, what="the entry body",
        non_interactive=bool(getattr(args, "non_interactive", False)),
    )
    result = records.create_record(
        root, kind, title=args.title, values=_record_values(kind, args), body=body,
        tasks=args.tasks or (), date=args.date, dry_run=args.dry_run,
        share_learning=getattr(args, "share_learning", False),
        lesson_type=getattr(args, "lesson_type", None),
    )
    if args.json:
        _print_json(result, args)
        return 0
    if args.dry_run:
        print(f"Would append {result['id']} to {result['path']} (dry run; nothing was written):\n")
        print(result["entry"], end="")
    else:
        print(f"Recorded {result['id']} in {result['path']}")
    for warning in result["warnings"]:
        print(f"WARNING: {warning}", file=sys.stderr)
    if result["tbd"]:
        print(f"WARNING: left as TBD (not supplied): {', '.join(result['tbd'])}", file=sys.stderr)
    return 0


def command_learning(args: argparse.Namespace) -> int:
    from .core.learning import sync_report

    if args.dry_run:
        if args.json:
            _print_json({
                "ok": True, "dry_run": True, "changed": False, "changed_paths": [], "path": None, "warnings": [],
            }, args)
        else:
            print("Dry run: shared learning was not accessed.")
        return 0
    outcome = sync_report(_root(args.root))
    if outcome is None:
        raise CliError(
            "Shared learning is disabled or this project root is not configured",
            code="learning-not-configured",
            hint="Configure shared_learning.directory and shared_learning.projects in config.json "
                 "(see wiki/docs/CONFIGURATION.md), then run `lliki learning sync` again.",
        )
    target, changed = outcome["path"], bool(outcome["changed"])
    if args.json:
        _print_json({
            "ok": True, "dry_run": False, "changed": changed,
            "changed_paths": [str(target)] if changed else [], "path": str(target), "warnings": [],
        }, args)
    else:
        print(f"Synchronized {target.name}")
    return 0


def command_sessions(args: argparse.Namespace) -> int:
    if args.sessions_command != "import":
        raise ValueError("Use: lliki sessions import (--agent AGENT --last | --source PATH) [--dry-run]")
    if args.last == bool(args.source):
        raise ValueError("Choose exactly one of --last (needs --agent) or --source PATH")
    if args.last and not args.agent:
        raise ValueError("--last needs --agent (claude, codex, opencode, pi or hermes)")
    root = _root(args.root)
    if args.last:
        overrides = cfg.load_config()["sessions"]["source_overrides"]
        entries, skipped, origin = session_import.resolve_last(args.agent, root, overrides)
    else:
        entries, skipped, origin = session_import.resolve_source(args.source)
    report = session_import.import_sessions(root, args.agent, entries, skipped, dry_run=args.dry_run)
    if args.json:
        _print_json({
            "schema_version": JSON_SCHEMA_VERSION, "ok": not report.conflicts, **report.to_dict(),
        }, args)
        if report.conflicts:
            _emit_json_error(
                args, "session-conflicts", f"{report.count('conflict')} destination conflict(s)",
                hint="Rename or remove the conflicting destination files to import them again.",
            )
        return 1 if report.conflicts else 0
    verb = "Would import" if report.dry_run else ("Imported" if report.count("copied") else "Checked")
    print(f"{verb} {origin}")
    print(f"Destination: {report.destination}")
    for item in report.files:
        note = f" ({item.detail})" if item.detail else ""
        print(f"  {item.status}: {item.path}{note}")
    for item in report.skipped:
        print(f"  skipped: {item['path']} ({item['reason']})")
    if report.dry_run:
        print("Dry run: nothing was written.")
    summary = ", ".join(
        f"{report.count(name)} {name}" for name in ("copied", "would-copy", "identical", "conflict") if report.count(name)
    )
    print(f"Summary: {summary or 'nothing to do'}; {len(report.skipped)} skipped.")
    if report.exclude == "enabled":
        print("Private: wiki/raw/sessions is excluded locally (.git/info/exclude).")
    elif report.exclude == "would-enable":
        print("Private: would exclude wiki/raw/sessions locally (.git/info/exclude).")
    if report.conflicts:
        print("Conflicts are never overwritten: rename or remove the destination file to import it again.")
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    return 1 if report.conflicts else 0


def command_integration(args: argparse.Namespace) -> int:
    root = _root(args.root)
    action = getattr(args, "integration_command", None)
    if action in {"install", "remove"}:
        names = _parse_integrations(args.names)
        if action == "install":
            if args.claude_hooks and "claude" not in names:
                raise ValueError("--claude-hooks requires claude")
            if args.capture_hooks and "claude" not in names:
                raise ValueError("--capture-hooks requires claude; other agents use `lliki capture -- COMMAND`")
            results = install_selected(root, names, args.claude_hooks, args.capture_hooks)
        else:
            results = remove_selected(root, names)
        if args.json:
            _print_json(results, args)
        else:
            for item in results:
                if item.get("message"):
                    print(item["message"])
                else:
                    print(f"{item['integration']}: {item['status']} ({', '.join(item['files'])})")
        return 0
    state_text = {
        "managed": "installed (managed section present)",
        "unmanaged": "installed (unmanaged file)",
        "malformed": "malformed managed markers (ambiguous; not modified)",
        "absent": "not installed",
    }
    generic, claude, hermes = (file_state(root, a) for a in ("generic", "claude", "hermes"))
    status = {"generic": state_text[generic]}
    skill_state = section_file_state(root / CLAUDE_SKILL, "claude-lliki-skill")
    if skill_state != "absent":
        status["claude"] = state_text[skill_state]
    elif claude == "malformed":
        status["claude"] = state_text["malformed"]
    elif claude == "managed":
        status["claude"] = "installed (CLAUDE.md contract only)"
    elif claude == "unmanaged":
        status["claude"] = "not installed (unmanaged CLAUDE.md present, left untouched)"
    else:
        status["claude"] = "not installed"
    status["hermes"] = state_text[hermes]
    report = agent_report(root)
    status["gemini"] = state_text[file_state(root, "gemini")]
    for name, info in report.items():  # no adapter: they read AGENTS.md themselves
        if info["kind"] == "native-agents-md":
            partial = " [partial: not read on every surface; see integration status --json]" if info.get("support") == "partial" else ""
            status[name] = f"native (reads AGENTS.md; no adapter); AGENTS.md {generic}{partial}"
    chat = report["jetbrains-ai-assistant"]
    status["jetbrains-ai-assistant"] = f"not managed ({chat['state']}); separate from Junie, which reads AGENTS.md"
    if args.json:
        _print_json({**status, "agents": report}, args)
    else:
        print("\n".join(f"{k}: {v}" for k, v in status.items()))
        proposals = [f"{n}: {i['proposal']}" for n, i in report.items() if i.get("proposal")]
        if proposals:
            print("\nProposals (nothing was changed):")
            print("\n".join(f"  - {line}" for line in proposals))
    return 0

def command_readme(args: argparse.Namespace) -> int:
    root = _root(args.root)
    if args.readme_command == "remove":
        data = remove_readme_section(root, dry_run=args.dry_run, readme_path=args.path)
    else:
        data = update_readme(root, dry_run=args.dry_run, readme_path=args.path)
    if args.json:
        _print_json({
            **data,
            "ok": data["action"] != "not-established",
            "changed_paths": [data["path"]] if data["action"] in {"created", "appended", "updated"} else [],
            "warnings": [],
        }, args)
    else:
        suffix = " (dry run)" if data["dry_run"] else ""
        print(f"{data['action']}: {data['path']}{suffix}")
    if data["action"] == "not-established":
        message = "README has no lliki section; run `lliki init --readme` to opt in."
        if args.json:
            _emit_json_error(
                args, "readme-not-established", message,
                hint="Run `lliki init --readme` to opt in.",
            )
        else:
            print(message, file=sys.stderr)
        return 1
    return 0


def _version_document() -> dict:
    """The stable version document shared by `version` and `version --contract`."""
    return {
        "schema_version": JSON_SCHEMA_VERSION,
        "version": _package_version(),
        "extension_contract": EXTENSION_CONTRACT_VERSION,
    }


def command_version(args: argparse.Namespace) -> int:
    if args.contract:
        if args.json:
            _print_json(_version_document(), args)
        else:
            print(f"extension contract {EXTENSION_CONTRACT_VERSION} (lliki {_package_version()})")
        return 0
    if args.check:
        payload = force_check(_package_version())
        if args.json:
            _print_json(payload, args)
            return 0
        if not payload["ok"]:
            print(f"Update check failed: {payload['detail']}", file=sys.stderr)
            return 1
        if payload["update_available"]:
            print(f"lliki {payload['current']} is installed; {payload['latest']} is available. Run: pip install -U lliki")
        else:
            print(f"lliki {payload['current']} is up to date.")
        return 0
    if args.json:
        _print_json(_version_document(), args)
    else:
        print(f"lliki {_package_version()}")
    return 0


def command_context(args: argparse.Namespace) -> int:
    from .core import contextexport as context_export

    export = (
        args.task is not None or args.format is not None or args.max_tokens is not None
        or args.session is not None or args.session_start is not None
        or args.include or args.include_stale or args.include_private or args.evidence_content
        or args.include_instructions or args.include_decision_text or args.include_history
    )
    if not export:  # what is needed to continue; the JSON keeps its routing keys (DEC-029)
        from .core import takeover

        root = _root(args.root)
        data = context_routes(root)
        state = takeover.collect(root, data["active_task"], _root(None))
        if data["active_task"]:  # the file name repeats the title
            data["active_task"] = shown_path(root, data["active_task"])
        if args.json:
            _print_json({**data, **takeover.public(state)}, args)
        else:
            print(takeover.render(data["mode"], state))
        # These two go to stderr, as before: `warnings` of the document is about the task state only.
        for warning in missing_wiki_warnings(root):
            print(f"WARNING: {warning}", file=sys.stderr)
        _warn_scratchpad(root)
        return 0
    fmt = args.format or ("json" if args.json else "markdown")
    options = context_export.ContextOptions(
        task=args.task,
        max_tokens=context_export.resolve_max_tokens(args.max_tokens),
        include=args.include or (),
        include_stale=args.include_stale,
        include_private=args.include_private,
        evidence_content=args.evidence_content,
        include_instructions=args.include_instructions,
        include_decision_text=args.include_decision_text,
        include_history=args.include_history,
        session=args.session,
        session_start=args.session_start,
    )
    data = context_export.build(_root(args.root), options)
    output = (_json_text(data, pretty=bool(getattr(args, "pretty", False))) + "\n" if fmt == "json"
              else context_export.render_markdown(data))
    if options.session is not None and hasattr(sys.stdout, "buffer"):
        # Avoid newline conversion and legacy console encodings for verbatim input.
        sys.stdout.buffer.write(output.encode("utf-8"))
    else:
        sys.stdout.write(output)
    return 0


def _show_update_result(data: dict) -> None:
    print("Update result" if not data["dry_run"] else "Update plan")
    actions = data["actions"]
    for label, values in (
        ("Created", actions["created"]),
        ("Updated", actions["updated"]),
        ("Preserved", actions["preserved"]),
        ("Backups", actions["backups"]),
    ):
        if values:
            print(f"  {label}:")
            for value in values:
                print(f"    - {value}")
    migrated = data["actions"].get("migrated") or []
    if migrated:
        print("  Migration:")
        for action in migrated:
            print(f"    - {action}")
    indexes = data["indexes"]
    if indexes["created"] or indexes["refreshed"]:
        print("  Indexes:")
        print(f"    - created: {', '.join(indexes['created']) or 'none'}")
        print(f"    - refreshed: {', '.join(indexes['refreshed']) or 'none'}")
    doctor = data["doctor"]["summary"]
    print("  Doctor:")
    print(f"    - errors: {doctor['errors']}")
    print(f"    - warnings: {doctor['warnings']}")
    if data["warnings"]:
        print("  Warnings:")
        for warning in data["warnings"]:
            print(f"    - {warning}")
    if data["semantic_migration_needed"]:
        print("\nSemantic migration needed. Suggested prompt:")
        print(data["migration_prompt"])
    else:
        print("\nNext action: run `lliki doctor` or continue normal work.")


def command_update(args: argparse.Namespace) -> int:
    from .core.update import run_update

    data = run_update(_root(args.root), dry_run=args.dry_run, max_depth=args.max_depth)
    if args.json:
        actions = data["actions"]
        _print_json({
            **data,
            "ok": data["doctor"]["ok"],
            "changed_paths": [*actions["created"], *actions["updated"]],
        }, args)
    else:
        _show_update_result(data)
    if not data["doctor"]["ok"]:
        if args.json:
            summary = data["doctor"]["summary"]
            _emit_json_error(
                args, "update-doctor-failed",
                f"{summary['errors']} error(s), {summary['warnings']} warning(s) found by doctor after update",
                hint="Inspect the JSON result and run `lliki doctor` for details.",
            )
        return 2
    return 0



def _append_input(args: argparse.Namespace, *, stdin_default: bool) -> str:
    """TEXT, ``--file`` or ``--stdin``; with none of them, multiline terminal input
    in an interactive terminal. ``stdin_default`` keeps the legacy behaviour of
    ``append decision|lesson`` (the entry arrives on a pipe without ``--stdin``);
    otherwise a missing source is refused instead of waiting for input that may
    never come (DEC-017)."""
    from .core.creation import read_file_text, read_stdin_text, read_tty_text

    if sum([bool(args.text), bool(args.file), bool(args.stdin)]) > 1:
        raise ValueError("Use only one input source: TEXT, --file or --stdin")
    if args.file:
        return read_file_text(args.file)
    if args.stdin:
        interaction.refuse_tty_stdin(
            "append text",
            "Pass TEXT or --file PATH instead, or pipe the text on stdin with --stdin "
            "(for example `--stdin < text.md`).",
            flag=bool(getattr(args, "non_interactive", False)),
        )
        return read_stdin_text()
    if args.text:
        return args.text.replace("\r\n", "\n").replace("\r", "\n")
    non_interactive = bool(getattr(args, "non_interactive", False))
    if sys.stdin.isatty():
        interaction.refuse_prompt(
            "append text", "Pass TEXT, --file or --stdin instead.", flag=non_interactive
        )
        end = "Ctrl-Z then Enter" if os.name == "nt" else "Ctrl-D"
        return read_tty_text(f"Enter the text to append; finish with {end}.")
    if stdin_default:
        return read_stdin_text()
    interaction.refuse_prompt(
        "append text", "Pass TEXT, --file or --stdin instead.", flag=non_interactive
    )
    raise ValueError("No input: pass TEXT, --file or --stdin (typing the text needs an interactive terminal)")


def command_append(args: argparse.Namespace) -> int:
    """``lliki append <target> [TEXT]`` and ``lliki doc append``. Exit codes: 0 success, 2 refused."""
    from .core.append import append_text, compose_block

    root = _root(args.root)
    folder = getattr(args, "document_folder", None)
    word = (args.target or "").strip()
    if folder == "wiki/docs":  # the doc rule (TASK-149): every target of `append`, its own name rule
        from .core.append import resolve_document_target

        path = resolve_document_target(root, word)
        args.target = path.relative_to(root).as_posix()
        lower = word.lower()
        alias = records.KIND_ALIASES.get(lower) or records.KIND_ALIASES.get(lower[:-3] if lower.endswith(".md") else lower)
        # `decision`, `lesson` and their `.md` forms use the record branch, so loose text is refused.
        # `decisions.md` is the log's own file name and keeps the path behaviour of `append decisions.md`.
        if alias and path == root / records.KINDS[alias].path and lower != Path(records.KINDS[alias].path).stem + ".md":
            args.target = alias
    elif folder:
        from .core.notes import find_document

        path = find_document(root, args.target, folder)
        args.target = path.relative_to(root).as_posix()
    kind_name = records.KIND_ALIASES.get((args.target or "").strip().lower())
    if kind_name:  # `append decision|lesson`: the record logic (automatic ids)
        kind = records.KINDS[kind_name]
        content = _append_input(args, stdin_default=True)
        docappend.refuse_private(content, "", kind.path)
        block = compose_block(content, args.heading, args.level)
        result = records.append_entry_text(root, kind, block, dry_run=args.dry_run)
        if args.json:
            _print_json(result, args)
        elif args.dry_run:
            print(f"Would append {result['id']} to {result['path']} (dry run; nothing was written):\n")
            print(result["entry"], end="")
        else:
            for warning in result["warnings"]:
                print(f"WARNING: {warning}", file=sys.stderr)
            print(f"Appended {kind.name} entry {result['id']} to {result['path']}")
        return 0
    result = append_text(
        root, args.target, _append_input(args, stdin_default=False),
        heading=args.heading, level=args.level, dry_run=args.dry_run,
    )
    if args.json:
        _print_json(result, args)
    elif args.dry_run:
        print(f"Would append to {result['path']} (dry run; nothing was written):\n")
        print(result["appended"])
    else:
        for warning in result.get("warnings", []):
            print(f"WARNING: {warning}", file=sys.stderr)
        print(f"Appended to {result['path']}" + (" (its folder index was refreshed: the document's label changed)" if result["index_refreshed"] else ""))
    return 0


def _retention_days(explicit: Optional[float]) -> float:
    if explicit is not None:
        return explicit
    try:
        return float(cfg.load_config()["backups"]["retention_days"])
    except cfg.ConfigError as exc:
        raise ValueError(str(exc)) from exc


def command_cleanup(args: argparse.Namespace) -> int:
    both = not args.backups and not args.temporary
    report = run_cleanup(
        _root(args.root),
        backups=args.backups or both,
        temporary=args.temporary or both,
        retention_days=_retention_days(args.retention_days),
        dry_run=args.dry_run,
    )
    if args.json:
        _print_json(report, args)
    else:
        print("Cleanup plan (dry run; nothing removed)" if args.dry_run else "Cleanup result")
        for item in report["items"]:
            print(f"  {item['status']:13} {item['kind']:9} {item['path']}  ({item['reason']})")
        summary = report["summary"]
        print(
            f"Removed: {summary['removed']}  Would remove: {summary['would-remove']}  "
            f"Skipped: {summary['skipped']}  Manual review: {summary['manual-review']}  Failed: {summary['failed']}"
        )
    # 0 = success (including nothing to do / items left for review), 1 = a removal failed.
    if not report["ok"]:
        if args.json:
            _emit_json_error(
                args, "cleanup-failed", f"{report['summary']['failed']} removal(s) failed",
                hint="Inspect the JSON result and retry after resolving the reported paths.",
            )
        return 1
    return 0


def command_hook(args: argparse.Namespace) -> int:
    return run_hook(args.event, _root(args.root))


# Top-level help groups: (header, ((command, one-line summary), ...)). Every registered
# command must appear exactly once (tests/test_ux1_help.py); a command missing here is
# still listed, under "Other", so it can never be hidden from --help.
COMMAND_GROUPS = (
    ("Setup", (
        ("init", "Create or repair the wiki"),
        ("update", "Update an existing wiki"),
        ("doctor", "Run structural and compatibility checks"),
        ("status", "Show the short status and validate wiki and indexes (--fix refreshes indexes first)"),
        ("cleanup", "Remove expired backups and temporary files"),
    )),
    ("Knowledge", (
        ("tasks", "Manage task lifecycle and indexes"),
        ("notes", "Capture and list notes"),
        ("sessions", "Import agent sessions into wiki/raw/sessions/"),
        ("explore", "Manage exploratory documents"),
        ("decisions", "Record and list architecture decisions"),
        ("lessons", "Record and list lessons learned"),
        ("issues", "Record, list and resolve known issues"),
        ("capture", "Keep commands that failed until they pass or become a known issue"),
        ("learning", "Sync approved lessons to the configured local folder"),
    )),
    ("Maintain", (
        ("search", "Search repository knowledge"),
        ("doc", "Create maintained docs, add text to a wiki document or mark documents stale, revision-needed or reviewed"),
        ("context", "Show routing state or export task context"),
    )),
    ("Config", (
        ("config", "Manage and validate config.json"),
        ("templates", "Manage user and repository templates"),
        ("integration", "Manage repository-local agent integrations"),
        ("readme", "Maintain the managed README section"),
        ("prompt", "Show recommended prompts and token estimates"),
        ("version", "Show installed version or check for updates"),
    )),
)
# The short ``lliki --help`` (DEC-069). ``lliki --help --all`` prints COMMAND_GROUPS.
EVERYDAY_GROUPS = (
    ("Setup", ("init", "update", "integration")),
    ("Work", ("tasks", "context", "capture")),
    ("Find and check", ("search", "status")),
)
# Older command names that still work but stay out of both help lists: `check` is an alias of
# `status` (DEC-080); `index` and `append` are commands of their own, the older names of `status`
# and `doc append` (DEC-081).
HIDDEN_ALIASES = frozenset({"check"})
HIDDEN_COMMANDS = frozenset({"index", "append"})
EVERYDAY_POINTER = (
    "Run `lliki` for the short status and the four everyday commands, `lliki COMMAND --help`\n"
    "for the options of one command, and `lliki --help --all` for every command."
)
TOP_LEVEL_USAGE = "lliki [-h] [--version] COMMAND ..."


_USAGE_JSON = False
_USAGE_PRETTY = False


class _CliUsageError(Exception):
    """An argparse usage error raised in --json mode so main() can emit JSON."""

    def __init__(self, parser: argparse.ArgumentParser, message: str):
        super().__init__(message)
        self.parser = parser
        self.message = message


class _StrictParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def add_argument(self, *args, **kwargs):
        json_flag = "--json" in (arg for arg in args if isinstance(arg, str))
        if json_flag:
            # A subparser parses into a fresh namespace and copies every attribute
            # up, so a child default would reset an explicit flag given before the
            # subcommand. Only the top-level command parser supplies the default
            # (_apply_command_output_defaults), and main() then resolves the
            # explicit --json/--no-json first, then the agent profile default.
            kwargs["default"] = argparse.SUPPRESS
        action = super().add_argument(*args, **kwargs)
        # Every command that accepts --json also accepts --pretty and --no-json.
        if json_flag and "--pretty" not in self._option_string_actions:
            super().add_argument(
                "--pretty", action="store_true", default=argparse.SUPPRESS,
                help="Indent --json output for readability (default: compact single-line)",
            )
        if json_flag and "--no-json" not in self._option_string_actions:
            super().add_argument(
                "--no-json", action="store_false", dest="json", default=argparse.SUPPRESS,
                help="Print human-readable output instead of the agent profile's JSON default",
            )
        return action

    def error(self, message):
        if _USAGE_JSON:
            raise _CliUsageError(self, message)
        super().error(message)


class _GroupedHelpParser(_StrictParser):
    """Top-level parser whose help lists the registered commands by group: the everyday
    ones, or with ``show_all`` every one.

    The text is generated from the registered sub-commands (their one-line help
    and aliases), not hand-written, and is identical on every Python version
    (argparse itself prints ``options:`` only from Python 3.10)."""

    command_groups: Optional[tuple] = None
    everyday_groups: Optional[tuple] = None
    show_all = False

    def format_help(self) -> str:
        if not self.command_groups:
            return super().format_help()
        subparsers = next(a for a in self._actions if isinstance(a, argparse._SubParsersAction))
        summaries = {a.dest: a.help or "" for a in subparsers._choices_actions if a.dest not in HIDDEN_COMMANDS}
        aliases: dict = {}
        for name, command_parser in subparsers.choices.items():
            if name not in summaries and name not in HIDDEN_COMMANDS:
                aliases.setdefault(id(command_parser), []).append(name)
        entries = {}
        for name in summaries:
            alias = [alias for alias in aliases.get(id(subparsers.choices[name]), []) if alias not in HIDDEN_ALIASES]
            entries[name] = summaries[name] + (f" (alias: {', '.join(alias)})" if alias else "")
        grouped = [(header, [name for name, _ in members if name in entries]) for header, members in self.command_groups]
        listed = {name for _, names in grouped for name in names}
        extra = [name for name in entries if name not in listed]
        if extra:
            grouped.append(("Other", extra))
        short = bool(self.everyday_groups) and not self.show_all
        if short:
            grouped = list(self.everyday_groups)
        options = [(", ".join(a.option_strings), a.help or "") for a in self._actions if a.option_strings]
        width = max([len(name) for name in entries] + [len(flags) for flags, _ in options]) + 2
        lines = [f"usage: {self.usage}", "", self.description or "", ""]
        for header, names in grouped:
            if not names:
                continue
            lines.append(f"{header}:")
            lines.extend(f"  {name:<{width}}{entries[name]}" for name in names)
            lines.append("")
        lines.append("options:")
        lines.extend(f"  {flags:<{width}}{text}" for flags, text in options)
        if short:
            lines.extend(["", EVERYDAY_POINTER])
        return "\n".join(lines) + "\n"


def _add_document_filters(listing) -> None:
    listing.add_argument("--root", default=argparse.SUPPRESS)
    listing.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
    listing.add_argument("--tag", dest="tags", action="append", help="Only documents with this tag (repeatable: all must match)")
    listing.add_argument("--limit", type=int, default=argparse.SUPPRESS, help="Maximum documents after filters (default: all; 0 = all)")
    listing.add_argument("--brief", action="store_true", default=argparse.SUPPRESS,
                              help="Compact output: path, created date and title only")
    visibility = listing.add_mutually_exclusive_group()
    visibility.add_argument("--private", action="store_true", help="Only private documents")
    visibility.add_argument("--public", action="store_true", help="Only documents that are not private")


def _add_document_actions(commands, folder: str) -> None:
    if folder != "wiki/tasks":
        show = commands.add_parser("show", help=f"Show a document in {folder} by name")
        show.add_argument("name")
        show.add_argument("--root", default=argparse.SUPPRESS)
        show.add_argument("--json", action="store_true")
        show.set_defaults(func=command_document_show, document_folder=folder)
    target = "task ID or full file name" if folder == "wiki/tasks" else "document name"
    append = commands.add_parser("append", help=f"Append Markdown by {target} in {folder}")
    if folder == "wiki/docs":
        target = "path below wiki/, task id, note, exploratory or document name, decision or lesson"
        append.description = (
            "Append text to an existing document below wiki/ (the documented form; `lliki append` is the older "
            "name). TARGET is a path below wiki/, a task id, a note, exploratory or document name, or `decision` / "
            "`lesson` for a record entry (stdin or --file). A name is looked up in wiki/docs, wiki/notes, "
            "wiki/exploratory, the task files, the top of wiki/ and the record logs: an exact name in wiki/docs wins "
            "over matches elsewhere that are only part of a name; two exact matches, partial matches in different "
            "folders and a partial match in wiki/docs against an exact match elsewhere are refused with the "
            "candidates and nothing is written; one partial match resolves when nothing else matches. The same "
            "text, options and refusals as `lliki append`. Exit codes: 0 success, 2 refused or error."
        )
    append.add_argument("target", help=target)
    append.set_defaults(document_folder=folder)
    _add_append_options(append, grouped=True)


def _add_append_options(append, *, grouped=False) -> None:
    append.add_argument("text", nargs="?", metavar="TEXT", help="Text to append (Markdown ok)")
    append.add_argument("--root", default=argparse.SUPPRESS)
    append.add_argument("--file", help="Read the text from this UTF-8 file")
    append.add_argument("--stdin", action="store_true", help="Read the text from standard input")
    append.add_argument(
        "--non-interactive", action="store_true",
        help="Never prompt: fail fast when no explicit input is given (also LLIKI_NO_INPUT=1)",
    )
    append.add_argument("--heading", help="Add this heading line before the text")
    append.add_argument("--level", type=int, choices=range(2, 7), default=2, metavar="N", help="Heading level 2-6 (default 2: '## H')")
    append.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS if grouped else False, help="Show what would be appended; write nothing")
    append.add_argument("--json", action="store_true", default=argparse.SUPPRESS if grouped else False, help="Machine-readable result")
    append.set_defaults(func=command_append)
    _allow_intermixed(append)


def _add_learning_sync(commands) -> None:
    sync = commands.add_parser("sync", help="Reconcile the complete shared snapshot")
    sync.add_argument("--root", default=argparse.SUPPRESS)
    sync.add_argument("--dry-run", action="store_true", help="Skip all shared folder access")
    sync.add_argument("--json", action="store_true")
    sync.set_defaults(func=command_learning)


def _add_records_parser(sub: argparse._SubParsersAction, kind: records.RecordKind) -> None:
    """``lliki decisions`` / ``lliki lessons`` (aliases ``decision`` / ``lesson``)."""
    noun, file_label = kind.name, kind.path
    parser = sub.add_parser(
        kind.plural,
        aliases=[kind.name],
        help=f"Record and list {'architecture decisions' if kind is records.DECISION else 'lessons learned'} ({file_label})",
        description=f"Record and read {file_label}. A bare `{kind.plural}` shows the list of existing entries "
        f"(id, date, {'status, ' if kind.has_status else ''}title). `new` appends an entry with the next "
        f"{kind.prefix}-nnn id under the file lock and never rewrites existing entries; fields that are not supplied are "
        "written as TBD. list, search and show are read-only. Exit codes: 0 success (also with no matches), 2 error.",
    )
    parser.add_argument("--root", default=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help=f"Without a subcommand: the {noun} list as JSON")
    parser.add_argument("--limit", type=int, default=0, help=f"Without a subcommand: maximum {noun} entries after filters (default: all; 0 = all)")
    parser.add_argument("--brief", action="store_true", help=f"Without a subcommand: compact {'id, date, status and title' if kind.has_status else 'id, date and title'} list")
    parser.set_defaults(func=command_records, record_kind=kind.name)
    commands = parser.add_subparsers(dest="records_command")
    if kind is records.LESSON:
        _add_learning_sync(commands)

    listing = commands.add_parser("list", help=f"List the {noun} entries (also what the bare command does)",
                                  description=f"List every entry of {file_label}, ascending by numeric id. Read-only.")
    listing.add_argument("--root", default=argparse.SUPPRESS)
    listing.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
    listing.add_argument("--limit", type=int, default=argparse.SUPPRESS, help="Maximum entries after filters (default: all; 0 = all)")
    listing.add_argument("--brief", action="store_true", default=argparse.SUPPRESS,
                         help=f"Compact output: {'id, date, status and title' if kind.has_status else 'id, date and title'} only")
    if kind.has_status:
        listing.add_argument("--status", action="append", help="Only entries whose status starts with this word, e.g. accepted or superseded (repeatable = any)")
    else:
        listing.set_defaults(status=None)
    if kind == records.LESSON:
        listing.add_argument("--type", dest="lesson_type", default=argparse.SUPPRESS,
                             help="Only lessons of this type: pitfall, 'failed approach' or 'confirmed behaviour' (untyped lessons are left out)")
    else:
        listing.set_defaults(lesson_type=None)
    listing.set_defaults(func=command_records, record_kind=kind.name)

    search = commands.add_parser("search", help=f"Search the {noun} entries",
                                 description=f"Deterministic lexical search limited to the entries of {file_label}, with the "
                                 "scoring and normalization of `lliki search` (all terms must occur). Read-only. "
                                 "Exit codes: 0 success (also with no matches), 2 invalid usage or error.")
    search.add_argument("terms", nargs="+", help="Search terms")
    search.add_argument("--root", default=argparse.SUPPRESS)
    search.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
    search.add_argument("--limit", type=int, default=knowledge_search.DEFAULT_LIMIT, help="Maximum results (default 20; 0 = all)")
    search.set_defaults(func=command_records, record_kind=kind.name)

    show = commands.add_parser("show", help=f"Print one {noun} entry", description=f"Print one entry of {file_label}. Read-only.")
    show.add_argument("ref", help=f"Entry id, e.g. {kind.format_id(12)} (or just 12)")
    show.add_argument("--root", default=argparse.SUPPRESS)
    show.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
    show.set_defaults(func=command_records, record_kind=kind.name)

    new = commands.add_parser(
        "new",
        help=f"Append a new {noun} with the next id",
        description=f"Append a new entry to {file_label} with the next {kind.prefix}-nnn id (highest existing number + 1, "
        "three digits minimum; ids are never reused). Allocation and write happen under the file lock, existing entries "
        "are never rewritten and no index is refreshed. Fields that are not supplied are written as TBD. --file/--stdin "
        "supply the field bullets ('- **Label:** text') as Markdown; the one-flag-per-field options override them. "
        "Exit codes: 0 success, 2 error (including a missing --title).",
    )
    new.add_argument("--title", required=True, help="Entry title (single line)")
    new.add_argument("--date", help="Entry date YYYY-MM-DD (default: today)")
    if kind == records.LESSON:
        new.add_argument("--type", dest="lesson_type", help="Lesson type: pitfall, 'failed approach' or 'confirmed behaviour' (optional; untyped lessons stay valid)")
        new.add_argument("--share-learning", action="store_true", help="Mark this reviewed, generalized lesson for sharing when configured")
    for label, dest in kind.flags:
        flag = "--" + dest.replace("_", "-")
        if dest == "options":
            new.add_argument(flag, dest=dest, action="append", help=f"{label} (repeatable; one rejected option each, written 'Option — why not: reason'; joined with '; ')")
        elif dest == "status":
            new.add_argument(flag, dest=dest, help=f"{label} (default {records.DEFAULT_STATUS})")
        else:
            new.add_argument(flag, dest=dest, help=f"{label} (text; may span lines)")
    new.add_argument("--task", dest="tasks", action="append", metavar="TASK", help="Related task id or file name (repeatable); written as a [[tasks/...]] link when the task exists")
    new.add_argument("--file", help="Read the field bullets from this UTF-8 Markdown file")
    new.add_argument("--stdin", action="store_true", help="Read the field bullets from standard input")
    new.add_argument("--dry-run", action="store_true", help="Show the exact entry and the id that would be assigned; write nothing")
    new.add_argument("--json", action="store_true", help="Machine-readable result")
    new.add_argument("--root", default=argparse.SUPPRESS)
    new.set_defaults(func=command_records, record_kind=kind.name)


def _add_issues_parser(sub: argparse._SubParsersAction) -> None:
    label = issues.ISSUE.path
    parser = sub.add_parser(
        "issues", aliases=["issue"], help=f"Record, list and resolve known issues ({label})",
        description=f"Open, confirmed problems in {label}. A bare `issues` shows the list. "
        "Never record a security hole here: report it privately. Exit codes: 0 success, 2 error.",
    )
    commands = parser.add_subparsers(dest="issues_command")
    listing = commands.add_parser("list", help="List the open issues (also what the bare command does)")
    show = commands.add_parser("show", help="Print one issue")
    show.add_argument("ref", help="Issue id, e.g. KI-003")
    new = commands.add_parser(
        "new", help="Add a confirmed issue with the next id",
        description=f"Append a confirmed issue to {label}. --reproduce is required, so the list holds no guesses. "
        "The file is tracked by Git: never record a security hole or a secret.")
    new.add_argument("--title", required=True, help="Issue title (single line)")
    new.add_argument("--found-in", dest="found_in", metavar="TASK", help="Task that found it")
    new.add_argument("--impact", help="What goes wrong, and for whom")
    new.add_argument("--reproduce", help="The command or steps that show it (required, here or in --file/--stdin)")
    new.add_argument("--from-capture", dest="from_capture", type=int, metavar="N",
                     help="Fill in --reproduce and --found-in from `lliki capture` entry N, then drop that entry")
    new.add_argument("--include-error", dest="include_error", action="store_true",
                     help="With --from-capture: also copy the line of output that names the error")
    new.add_argument("--workaround", help="What to do until it is fixed")
    new.add_argument("--file", help="Read the field bullets from this UTF-8 Markdown file")
    new.add_argument("--stdin", action="store_true", help="Read the field bullets from standard input")
    resolve = commands.add_parser(
        "resolve", help="Record the fix in a task and remove the issue",
        description=f"Add one line to the task's Result section, then delete the entry from {label}.")
    resolve.add_argument("ref", help="Issue id, e.g. KI-003")
    resolve.add_argument("--task", required=True, help="Task that fixed it")
    resolve.add_argument("--note", help="One line about the fix")
    for item in (new, resolve):
        item.add_argument("--dry-run", action="store_true", help="Show the result; write nothing")
    for item in (parser, listing, show, new, resolve):
        item.add_argument("--root", default=argparse.SUPPRESS)
        item.add_argument("--json", action="store_true", help="Machine-readable output")
        item.set_defaults(func=command_issues)


def _add_capture_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "capture", help="Keep commands that failed until they pass or become a known issue",
        usage="lliki capture [-h] [--root ROOT] [--json] {list,show,record,drop} ... | -- PROGRAM [ARG ...]",
        description="`lliki capture -- COMMAND` runs COMMAND without a shell, prints its output and returns its exit "
        "code. A failure is kept on this machine, outside the tracked files, with the end of its output and "
        "recognizable secrets masked; when the same command passes later, the entry says so. A bare `capture` shows "
        "the list. Exit codes: that of COMMAND, otherwise 0 success, 2 error.")
    commands = parser.add_subparsers(dest="capture_command")
    listing = commands.add_parser("list", help="List the captured commands (also what the bare command does)")
    show = commands.add_parser("show", help="Print one captured command and the end of its output")
    show.add_argument("number", type=int, help="Number from the list")
    record = commands.add_parser(
        "record", help="Record a command that already ran (for agent hooks and scripts)",
        description="Store a failure, or with --exit-code 0 mark an earlier failure of the same command as passed. "
        "Failures that are an answer (grep found nothing), reads of a missing file, interrupts and lliki's own "
        "commands are left out.")
    record.add_argument("--command", dest="command_line", required=True, metavar="TEXT", help="The command line that ran")
    record.add_argument("--exit-code", dest="exit_code", type=int, required=True, metavar="N", help="Its exit code")
    record.add_argument("--cwd", metavar="DIR", help="Folder it ran in (default: the current one)")
    record.add_argument("--stdin", action="store_true", help="Read its output from standard input")
    drop = commands.add_parser("drop", help="Remove captured commands")
    drop.add_argument("numbers", type=int, nargs="*", help="Numbers from the list")
    drop.add_argument("--all", action="store_true", help="Remove every entry of the worktree")
    for item in (show, drop):
        item.add_argument("--worktree", metavar="NAME", help="Another worktree of the clone, as the list names it")
    for item in (parser, listing, show, record, drop):
        item.add_argument("--root", default=argparse.SUPPRESS)
        item.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
        item.set_defaults(func=command_capture)


OPTIONAL_TASK_HELP = "Task id, e.g. TASK-042 (default: the task named in this worktree's scratchpad)"


def _add_verify_parser(task_sub: argparse._SubParsersAction) -> None:
    parser = task_sub.add_parser(
        "verify", help="Record a check for a task and see later whether its result still holds (run/status/rerun/contrast/forget)",
        description="Record what a check returned and which files it read. Records stay on this machine, outside the "
        "tracked files; command output is never stored. " + verify.SCOPE_NOTE)
    commands = parser.add_subparsers(dest="verify_command", required=True)

    def action(name: str, *, needs_id: bool = False, **options: str) -> argparse.ArgumentParser:
        item = commands.add_parser(name, **options)
        if needs_id:
            item.add_argument("task", help="Task id, e.g. TASK-042")
        else:
            item.add_argument("task", nargs="?", metavar="TASK", help=OPTIONAL_TASK_HELP)
        item.add_argument("--root", default=argparse.SUPPRESS)
        item.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
        item.set_defaults(func=command_tasks)
        return item

    run = action(
        "run", help="Run a command and record the result: verify run [TASK] -- COMMAND ...",
        usage="lliki task verify run [TASK] [options] -- COMMAND [ARG ...]",
        description="Run COMMAND without a shell and record the result. For a Python command the files it reads are "
        "detected; otherwise every tracked or new file is watched, unless --watch names the ones that matter. "
        "A unittest or pytest summary that reports failures or no tests is not a pass, whatever the exit code. "
        "Exit codes: 0 passed, 1 did not pass, 2 error.")
    run.add_argument("--watch", action="append", metavar="PATH",
                     help="File or directory the result depends on (repeatable); replaces watching every file")
    run.add_argument("--timeout", type=float, default=verify.DEFAULT_TIMEOUT, help="Seconds before the command is stopped (default 900)")
    run.add_argument("--for", action="append", type=int, metavar="N", dest="criteria",
                     help="Link the check to acceptance criterion N of the task, counted from the top (repeatable). Your "
                     "statement: lliki does not judge it. Replaces earlier links of the same command")
    run.add_argument("--cwd", metavar="PATH", help="Repository directory to run in (default: the repository root)")
    run.add_argument("--shared", action="store_true",
                     help="Also write the command, result and commit (no output) to the task file, which Git tracks")
    status = action("status", help="Show whether each recorded result still holds; runs nothing")
    status.add_argument("--check", action="store_true", help="Exit 1 unless there are records and all are valid")
    rerun = action(
        "rerun", help="Run recorded commands again: those not valid, or the given numbers",
        description="Shows the stored commands and asks before running them. Without a terminal, --yes is required.")
    rerun.add_argument("numbers", nargs="*", type=int, metavar="N", help="Check numbers from `verify status`; they need the task id")
    rerun.add_argument("--all", action="store_true", help="Also the checks that are still valid")
    rerun.add_argument("--yes", action="store_true", help="Run without asking; read the commands first")
    compare = action(
        "contrast", help="Run a recorded check on the code from before the change, to see whether the new tests notice it",
        description="Runs one valid recorded check on the old code with the change's test files copied in, in a temporary "
        "worktree. " + contrast.NOTE[0].upper() + contrast.NOTE[1:] + " Shows the stored command and asks first.")
    compare.add_argument("number", nargs="?", type=int, metavar="N", help="Check number (optional when there is one); it needs the task id")
    compare.add_argument("--base", metavar="REF", help="Branch or commit the change started from (default: main or master)")
    compare.add_argument("--yes", action="store_true", help="Run without asking; read the command first")
    forget = action("forget", needs_id=True, help="Remove one record")
    forget.add_argument("number", type=int, metavar="N", help="Check number from `verify status`")


def _add_summary_parser(task_sub: argparse._SubParsersAction) -> None:
    parser = task_sub.add_parser(
        "summary", help="Print a short change summary for reviewers: goal, checks, gaps and the files of the task",
        description="Markdown for a pull request, built from the task, its recorded checks and Git; runs no check. "
        "Files outside the task's `Allowed Paths` section are listed when it has one. It shows the recorded commands: "
        "read it before you share it.")
    parser.add_argument("task", nargs="?", metavar="TASK", help=OPTIONAL_TASK_HELP)
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--base", metavar="REF", help="Compare with this branch or commit (default: the commits of the task since it started)")
    start.add_argument("--since", metavar="COMMIT", help="Only what changed after this commit, for example since the last review")
    parser.add_argument("--root", default=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
    parser.set_defaults(func=command_tasks)


def _split_command(argv: Sequence[str]) -> Tuple[list, Optional[list]]:
    """``task verify run [TASK] ... -- COMMAND`` and ``capture -- COMMAND``: everything after the first ``--`` is the
    command, untouched, so argparse never reads its options."""
    argv = list(argv)
    at = argv.index("--") if "--" in argv else 0
    if any(argv[i:i + 2] == ["verify", "run"] for i in range(at)) or (at and argv[0] == "capture"):
        return argv[:at], argv[at + 1:]
    return argv, None


def _allow_intermixed(parser: argparse.ArgumentParser) -> None:
    """Accept options on either side of an optional positional.

    argparse ends the positional run at the first option, so `append T --heading H TEXT` would
    reject TEXT. Intermixed parsing re-enters `parse_known_args`, hence the re-entrancy guard.
    """
    plain = parser.parse_known_args
    state = {"active": False}

    def parse_known_args(args=None, namespace=None):
        if state["active"]:
            return plain(args, namespace)
        state["active"] = True
        try:
            return parser.parse_known_intermixed_args(args, namespace)
        finally:
            state["active"] = False

    parser.parse_known_args = parse_known_args  # type: ignore[method-assign]


def build_parser() -> argparse.ArgumentParser:
    parser = _GroupedHelpParser(
        prog="lliki",
        usage=TOP_LEVEL_USAGE,
        description="Bootstrap and maintain a local repository wiki.",
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS, help="Show this help message and exit")
    parser.add_argument("--version", action=_LazyVersionAction, help="Show the installed version and exit")
    # Suppressed child defaults preserve --root supplied before a subcommand.
    parser.set_defaults(root=None)
    parser.command_groups = COMMAND_GROUPS
    parser.everyday_groups = EVERYDAY_GROUPS
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", prog="lliki", parser_class=_StrictParser)

    init = sub.add_parser("init", help="Create or repair the wiki using the default/custom TUI")
    init.add_argument("--root", default=argparse.SUPPRESS)
    modes = init.add_mutually_exclusive_group()
    modes.add_argument("--default", action="store_true", help="Use simple default setup")
    modes.add_argument("--custom", action="store_true", help="Use custom setup")
    init.add_argument(
        "--integrate",
        action="append",
        help="Install integrations: generic, claude, gemini, hermes (legacy .hermes.md) or a native AGENTS.md "
        "reader (reported as native, no adapter); repeatable/comma-separated",
    )
    init.add_argument(
        "--agent",
        action="append",
        help="Agent contract(s), repeatable/comma-separated: " + ", ".join(AGENT_CHOICES) + ". "
        "AGENTS.md is ALWAYS created and managed (also by none/auto); claude adds CLAUDE.md, gemini adds "
        "GEMINI.md (imports AGENTS.md). codex, cursor, opencode, hermes, pi, junie and jetbrains read "
        "AGENTS.md natively, so no adapter file is generated (jetbrains means Junie; AI Assistant chat rules in "
        ".aiassistant/rules are not managed). copilot reads AGENTS.md on cloud agent, CLI and VS Code chat only; "
        "other Copilot chat surfaces use .github/copilot-instructions.md, which lliki does not generate. auto adds agents whose lliki-managed files already exist. "
        "Unmanaged CLAUDE.md/GEMINI.md are never touched unless that agent is selected",
    )
    init.add_argument("--readme", action="store_true", help="Opt in: add a managed lliki section to README.md")
    init.add_argument("--readme-path", help="README to manage, relative to --root (disambiguates several candidates)")
    init.add_argument("--claude-hooks", action="store_true")
    init.add_argument("--legacy-prompt", action="store_true")
    init.add_argument("--template-dir")
    init.add_argument("--dry-run", action="store_true")
    init.add_argument("--yes", "-y", action="store_true", help="Accept all prompts (never prompts); same as --non-interactive")
    init.add_argument(
        "--non-interactive",
        action="store_true",
        help="Never prompt or read stdin (for CI/scripts); applies the default answers. "
        "Exit codes: 0 success, 2 invalid arguments or refused/unsafe operation",
    )
    init.add_argument("--max-depth", type=int, default=6)
    init.add_argument("--json", action="store_true", help="Machine-readable result; runs non-interactively (like --yes)")
    init.set_defaults(func=command_init)

    doctor = sub.add_parser("doctor", help="Structural wiki health checks plus legacy-location inspection")
    doctor.add_argument("--root", default=argparse.SUPPRESS)
    doctor.add_argument("--max-depth", type=int, default=6)
    doctor.add_argument("--json", action="store_true")
    doctor.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit 2)")
    doctor.add_argument("--stale", action="store_true", help="Also report documents flagged stale or revision-needed (explicit metadata only)")
    doctor.set_defaults(func=command_doctor)

    status = sub.add_parser(
        "status", aliases=["check"],
        help="Show the short status and validate wiki and indexes (--fix refreshes indexes first)",
        description="Show the short status of plain `lliki` (recorded checks that need attention, then Next), "
        "then validate the wiki with doctor and the folder indexes as `index --check` does. The exit code "
        "speaks about the wiki only. `lliki check` is the older name of the same command. "
        "Exit codes: 0 sound, 1 an index or knowledge link, 2 a doctor error or a warning with --strict.",
    )
    status.add_argument("--root", default=argparse.SUPPRESS)
    status.add_argument("--json", action="store_true")
    status.add_argument("--fix", action="store_true", help="Refresh folder indexes before validation")
    status.add_argument("--strict", action="store_true", help="Treat doctor warnings as failures (exit 2)")
    status.set_defaults(func=command_status)

    prompt = sub.add_parser("prompt", help="Print recommended LLM prompts and token estimates")
    prompt.add_argument("--json", action="store_true")
    prompt_sub = prompt.add_subparsers(dest="prompt_command", required=True)
    prompt_list = prompt_sub.add_parser("list")
    prompt_list.add_argument("--json", action="store_true")
    prompt_list.set_defaults(func=command_prompt)
    prompt_show = prompt_sub.add_parser("show")
    prompt_show.add_argument("prompt_id")
    prompt_show.add_argument("--json", action="store_true")
    prompt_show.set_defaults(func=command_prompt)

    templates = sub.add_parser("templates", help="Export, validate, compare, or sync editable templates")
    templates.add_argument("--json", action="store_true")
    template_sub = templates.add_subparsers(dest="templates_command", required=True)
    export = template_sub.add_parser("export")
    export.add_argument("destination")
    export.add_argument("--force", action="store_true")
    export.add_argument("--json", action="store_true")
    export.set_defaults(func=command_templates)
    validate = template_sub.add_parser("validate", help="Validate the template pack, user/repository templates and config")
    validate.add_argument("--template-dir")
    validate.add_argument("--root", default=argparse.SUPPRESS)
    validate.add_argument("--json", action="store_true")
    validate.set_defaults(func=command_templates)
    tpl_path = template_sub.add_parser("path", help="Print the user (or --repo) templates directory")
    tpl_path.add_argument("type", nargs="?", help="note, task, exploratory or doc")
    tpl_path.add_argument("--repo", action="store_true", help="Repository templates (wiki/templates) instead of user templates")
    tpl_path.add_argument("--root", default=argparse.SUPPRESS)
    tpl_path.add_argument("--json", action="store_true")
    tpl_path.set_defaults(func=command_templates)
    tpl_list = template_sub.add_parser("list", help="List repository, user and built-in document templates")
    tpl_list.add_argument("type", nargs="?", help="note, task, exploratory or doc")
    tpl_list.add_argument("--root", default=argparse.SUPPRESS)
    tpl_list.add_argument("--json", action="store_true")
    tpl_list.set_defaults(func=command_templates)
    for name, text in (("new", "Create a document template (scaffold, --file or --stdin)"), ("import", "Import a Markdown file as a document template")):
        tpl_p = template_sub.add_parser(name, help=text)
        tpl_p.add_argument("type", help="note, task, exploratory or doc")
        tpl_p.add_argument("name")
        if name == "import":
            tpl_p.add_argument("path")
        else:
            tpl_p.add_argument("--file")
            tpl_p.add_argument("--stdin", action="store_true")
            tpl_p.add_argument("--paste", action="store_true", help="Read the content from the terminal until end of input")
            tpl_p.add_argument(
                "--non-interactive", action="store_true",
                help="Never prompt: fail fast instead of reading --paste (also LLIKI_NO_INPUT=1)",
            )
        tpl_p.add_argument("--repo", action="store_true", help="Store as a repository template (wiki/templates)")
        tpl_p.add_argument("--root", default=argparse.SUPPRESS)
        tpl_p.add_argument("--json", action="store_true")
        tpl_p.set_defaults(func=command_templates)
    tpl_default = template_sub.add_parser("set-default", help="Set the user default template for a document type")
    tpl_default.add_argument("type", help="note, task, exploratory or doc")
    tpl_default.add_argument("name")
    tpl_default.add_argument("--root", default=argparse.SUPPRESS)
    tpl_default.add_argument("--json", action="store_true")
    tpl_default.set_defaults(func=command_templates)
    for name in ("diff", "sync"):
        p = template_sub.add_parser(name)
        p.add_argument("--root", default=argparse.SUPPRESS)
        p.add_argument("--template-dir")
        p.add_argument("--json", action="store_true")
        if name == "sync":
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--yes", "-y", action="store_true")
            p.add_argument(
                "--non-interactive", action="store_true",
                help="Never prompt: fail fast when updates need confirmation (pass --yes; also LLIKI_NO_INPUT=1)",
            )
        p.set_defaults(func=command_templates)

    config_p = sub.add_parser("config", help="Show, validate or edit the user configuration (config.json)")
    config_p.add_argument("--json", action="store_true")
    config_sub = config_p.add_subparsers(dest="config_command", required=True)
    config_path_p = config_sub.add_parser("path", help="Print the config file location")
    config_path_p.add_argument("--json", action="store_true")
    config_path_p.set_defaults(func=command_config)
    config_init_p = config_sub.add_parser("init", help="Create a default config file (never overwrites)")
    config_init_p.add_argument("--json", action="store_true")
    config_init_p.set_defaults(func=command_config)
    config_show = config_sub.add_parser("show", help="Print the effective configuration")
    config_show.add_argument("--json", action="store_true", help="Include path metadata")
    config_show.set_defaults(func=command_config)
    config_validate_p = config_sub.add_parser("validate", help="Validate config.json")
    config_validate_p.add_argument("--json", action="store_true")
    config_validate_p.set_defaults(func=command_config)
    config_set = config_sub.add_parser("set", help="Set one key, e.g. tasks.prefix BUG")
    config_set.add_argument("key")
    config_set.add_argument("value", help="JSON value (true, 3, null, \"x\") or a plain string")
    config_set.add_argument("--json", action="store_true")
    config_set.set_defaults(func=command_config)

    tasks = sub.add_parser("tasks", aliases=["task"], help="Task lifecycle (list/show/start/standby/block/resume/complete/reopen/cancel/evidence/verify/summary), new/counter; a bare `tasks` shows the task list (read-only; refresh the index with `lliki status --fix`)")
    task_sub = tasks.add_subparsers(dest="tasks_command")
    task_new = task_sub.add_parser("new", help="Create a task document (same options and defaults as `task -n`)")
    _add_new_subcommand_args(task_new, "task")
    task_new.set_defaults(func=command_tasks)
    task_counter = task_sub.add_parser("counter", help="Show the task id counter, or 'counter rebuild' it from existing tasks")
    task_counter.add_argument("--root", default=argparse.SUPPRESS)
    task_counter.add_argument("--json", action="store_true")
    task_counter.add_argument("--dry-run", action="store_true")
    task_counter.set_defaults(func=command_tasks, counter_command="show")
    counter_sub = task_counter.add_subparsers(dest="counter_sub")
    counter_rebuild = counter_sub.add_parser("rebuild", help="Recompute the counter from existing tasks (may lower it)")
    counter_rebuild.add_argument("--root", default=argparse.SUPPRESS)
    counter_rebuild.add_argument("--json", action="store_true")
    counter_rebuild.add_argument("--dry-run", action="store_true")
    counter_rebuild.set_defaults(func=command_tasks, counter_command="rebuild")
    task_list = task_sub.add_parser("list", help="List tasks, optionally filtered by status")
    task_list.add_argument("--status", help="planned, active, standby, blocked, completed or cancelled (aliases accepted)")
    task_list.add_argument("--limit", type=int, default=argparse.SUPPRESS, help="Maximum tasks after filters (default: all; 0 = all)")
    task_list.add_argument("--brief", action="store_true", default=argparse.SUPPRESS,
                           help="Compact output: id, status, title and path only")
    task_show = task_sub.add_parser("show", help="Show one task: status, reason, allowed commands, handover")
    task_show.add_argument("task", help="Task id, e.g. TASK-042")
    for parser_ in (task_list, task_show):
        parser_.add_argument("--root", default=argparse.SUPPRESS)
        parser_.add_argument("--json", action="store_true")
        parser_.set_defaults(func=command_tasks)
    lifecycle_help = {
        "start": "Make a planned task the active task (scratchpad route)",
        "standby": "Suspend a task, keeping its recovery context (id optional when one task is active)",
        "block": "Mark a task blocked, keeping its recovery context",
        "resume": "Reactivate a standby or blocked task and restore its saved handover",
        "complete": "Mark a task completed (id optional when one task is active) and optionally record --result/--validation summaries; does NOT verify acceptance criteria",
        "reopen": "Reopen a completed (-> active) or cancelled (-> planned) task",
        "cancel": "Mark a task cancelled",
    }
    for name in LIFECYCLE_COMMANDS:
        lc = task_sub.add_parser(name, help=lifecycle_help[name])
        lc.add_argument("task", nargs="?" if name in {"standby", "complete"} else None, help="Task id" + (" (optional: the active task)" if name in {"standby", "complete"} else ""))
        if name in {"standby", "block", "cancel", "start", "resume", "reopen", "complete"}:
            lc.add_argument("--reason", help="Why (single line, recorded as status_reason for standby/block/cancel)")
        if name == "complete":
            result_group = lc.add_mutually_exclusive_group()
            result_group.add_argument(
                "--result",
                help="Concise Result summary text written to the task's Result section (refuses to overwrite existing content)",
            )
            result_group.add_argument("--result-file", help="Read the Result summary from this UTF-8 file")
            validation_group = lc.add_mutually_exclusive_group()
            validation_group.add_argument(
                "--validation",
                help="Concise Validation summary text written to the task's Validation section (refuses to overwrite existing content)",
            )
            validation_group.add_argument("--validation-file", help="Read the validation summary from this UTF-8 file")
            lc.add_argument("--not-verified", metavar="TEXT", help="What was not checked, for the completion evidence (one line)")
            lc.add_argument("--base", metavar="REF", help="First commit of the work, for the completion evidence (default: the commit saved by `task start`)")
        if name in {"start", "resume", "reopen"}:
            lc.add_argument("--standby-current", action="store_true", help="Suspend the scratchpad's current task first instead of refusing")
        if name == "resume":
            lc.add_argument("--from-worktree", metavar="PATH", help="Explicit takeover: copy another linked worktree's unsaved scratchpad into this one, labelled unsaved and possibly outdated; its uncommitted files are listed, not copied; nothing is automatic")
        lc.add_argument("--dry-run", action="store_true", help="Report only; write nothing")
        lc.add_argument("--root", default=argparse.SUPPRESS)
        lc.add_argument("--json", action="store_true")
        lc.set_defaults(func=command_tasks)
    task_evidence_p = task_sub.add_parser(
        "evidence",
        help="Link existing repository files to a task as evidence (add/list/remove), or write its completion evidence (refresh or capture)",
        description="Reference existing files as task evidence. References are portable repository-relative paths; "
        "private references (default) stay in local ignored metadata, --shared ones are written to the task's managed "
        "Evidence section. Removing a reference never deletes the file; availability is not validation. "
        "Exit codes: 0 success, 1 refused (or list --check with missing files), 2 error.",
    )
    evidence_sub = task_evidence_p.add_subparsers(dest="evidence_command", required=True)
    for name, text in (("add", "Link an existing file"), ("list", "List references and detect missing files"),
                       ("remove", "Drop a reference (the file is kept)"),
                       ("capture", "Write the completion evidence again: commits, changed files with hashes, checks")):
        ev = evidence_sub.add_parser(name, aliases=["refresh"] if name == "capture" else [], help=text)
        ev.add_argument("task", help="Task id")
        if name == "capture":
            ev.add_argument("--base", metavar="REF", help="First commit of the work (default: the commit saved by `task start`)")
            ev.add_argument("--commit", metavar="REF", help="Last commit of the work (default: the files as they are now)")
            ev.add_argument("--not-verified", metavar="TEXT", help="What was not checked (one line; default: keep the present text)")
            ev.add_argument("--dry-run", action="store_true", help="Show the block; write nothing")
        elif name != "list":
            ev.add_argument("path", help="Repository file, e.g. wiki/raw/tests/results.log")
            ev.add_argument("--dry-run", action="store_true", help="Report only; write nothing")
        if name == "add":
            ev.add_argument("--type", choices=task_evidence.TYPES, help="Evidence type (default general)")
            ev.add_argument("--description", help="Short single-line description")
            ev.add_argument("--shared", action="store_true", help="Record in the task file (default: private, local only)")
        if name == "list":
            ev.add_argument("--check", action="store_true", help="Exit 1 when a referenced file is missing")
        ev.add_argument("--root", default=argparse.SUPPRESS)
        ev.add_argument("--json", action="store_true")
        ev.set_defaults(func=command_tasks)
    _add_document_actions(task_sub, "wiki/tasks")
    _add_verify_parser(task_sub)
    _add_summary_parser(task_sub)
    tasks.set_defaults(func=command_tasks)
    tasks.add_argument("--root", default=argparse.SUPPRESS)
    tasks.add_argument("--dry-run", action="store_true", help="With -n: show what would be created; write nothing")
    tasks.add_argument("--json", action="store_true", help="With -n: machine-readable result; without a subcommand: the task list as JSON")
    tasks.add_argument("--limit", type=int, default=None,
                       help="With the list: maximum tasks after filters (default: all; 0 = all)")
    tasks.add_argument("--brief", action="store_true",
                       help="With the list: compact output (id, status, title, path)")
    _add_creation_args(tasks, "task")

    notes = sub.add_parser("notes", aliases=["note"], help="Capture notes (notes -n) and work with wiki/notes; a bare `notes` shows the note list")
    notes.add_argument("--root", default=argparse.SUPPRESS)
    notes.add_argument("--dry-run", action="store_true", help="With -n: show what would be created; write nothing")
    notes.add_argument("--json", action="store_true", help="With -n: machine-readable result; without a subcommand: the note list as JSON")
    notes.add_argument("--limit", type=int, default=None,
                       help="With the list: maximum notes after filters (default: all; 0 = all)")
    notes.add_argument("--brief", action="store_true",
                       help="With the list: compact output (path, created date, title)")
    _add_creation_args(notes, "note")
    notes.set_defaults(func=command_notes)
    notes_sub = notes.add_subparsers(dest="notes_command")
    notes_new = notes_sub.add_parser("new", help="Create a note document (same options and defaults as `note -n`)")
    _add_new_subcommand_args(notes_new, "note")
    notes_new.set_defaults(func=command_notes)
    notes_list = notes_sub.add_parser(
        "list",
        help="List all notes in wiki/notes (also what bare `notes` does)",
        description="List every note in wiki/notes, indexed or not, including private (Git-excluded) notes, which "
        "are marked [private]. Generated indexes, temporary files and backups are skipped. Read-only; the order is "
        "deterministic (creation date, then file name). Exit codes: 0 success (also with no notes), 2 error.",
    )
    notes_list.add_argument("--root", default=argparse.SUPPRESS)
    notes_list.add_argument("--json", action="store_true", help="Machine-readable output (schema_version 1)")
    notes_list.add_argument("--tag", dest="tags", action="append", help="Only notes with this tag (repeatable: all must match)")
    notes_list.add_argument("--limit", type=int, default=argparse.SUPPRESS, help="Maximum notes after filters (default: all; 0 = all)")
    notes_list.add_argument("--brief", action="store_true", default=argparse.SUPPRESS,
                            help="Compact output: path, created date and title only")
    visibility = notes_list.add_mutually_exclusive_group()
    visibility.add_argument("--private", action="store_true", help="Only private notes")
    visibility.add_argument("--public", action="store_true", help="Only notes that are not private")
    notes_list.set_defaults(func=command_notes)
    notes_show = notes_sub.add_parser("show")
    notes_show.add_argument("name")
    notes_show.add_argument("--root", default=argparse.SUPPRESS)
    notes_show.add_argument("--json", action="store_true")
    notes_show.set_defaults(func=command_notes)
    notes_append = notes_sub.add_parser("append")
    notes_append.add_argument("name")
    notes_append.add_argument("--file")
    notes_append.add_argument("--heading")
    notes_append.add_argument(
        "--non-interactive", action="store_true", default=argparse.SUPPRESS,
        help="Never prompt: fail fast instead of reading terminal input (pass --file; also LLIKI_NO_INPUT=1)",
    )
    notes_append.add_argument("--root", default=argparse.SUPPRESS)
    notes_append.add_argument("--json", action="store_true")
    notes_append.set_defaults(func=command_notes)
    notes_search = notes_sub.add_parser("search")
    notes_search.add_argument("term")
    notes_search.add_argument("--root", default=argparse.SUPPRESS)
    notes_search.add_argument("--json", action="store_true")
    notes_search.set_defaults(func=command_notes)

    sessions_p = sub.add_parser("sessions", help="Copy a local agent session into wiki/raw/sessions (private, copy only)")
    sessions_p.add_argument("--json", action="store_true")
    sessions_sub = sessions_p.add_subparsers(dest="sessions_command")
    sessions_import = sessions_sub.add_parser("import", help="Import the last session of an agent, or an explicit source file/directory")
    sessions_import.add_argument("--agent", choices=session_import.AGENTS, help="Agent whose sessions to import (destination wiki/raw/sessions/<agent>/)")
    sessions_import.add_argument("--last", action="store_true", help="Most recent session for this repository (Claude Code only; other agents need --source)")
    sessions_import.add_argument("--source", help="Explicit session file or directory (destination manual/ without --agent)")
    sessions_import.add_argument("--dry-run", action="store_true", help="Report only; create no files, folders or ignore entries")
    sessions_import.add_argument("--json", action="store_true")
    sessions_import.add_argument("--root", default=argparse.SUPPRESS)
    sessions_import.set_defaults(func=command_sessions)
    sessions_p.set_defaults(func=command_sessions)

    explore = sub.add_parser("explore", aliases=["exploratory"], help="Exploratory work documents (explore -n); a bare `explore` shows the document list")
    explore.add_argument("--root", default=argparse.SUPPRESS)
    explore.add_argument("--dry-run", action="store_true", help="With -n: show what would be created; write nothing")
    explore.add_argument("--json", action="store_true", help="With -n: machine-readable result; without a subcommand: the exploratory list as JSON")
    explore.add_argument("--limit", type=int, default=None,
                         help="With the list: maximum exploratory documents after filters (default: all; 0 = all)")
    explore.add_argument("--brief", action="store_true",
                         help="With the list: compact output (path, created date, title)")
    _add_creation_args(explore, "exploratory")
    explore.set_defaults(func=command_explore)
    explore_sub = explore.add_subparsers(dest="explore_command")
    explore_new = explore_sub.add_parser("new", help="Create an exploratory document (same options and defaults as `explore -n`)")
    _add_new_subcommand_args(explore_new, "exploratory")
    explore_new.set_defaults(func=command_explore)
    explore_list = explore_sub.add_parser(
        "list",
        help="List all exploratory documents in wiki/exploratory (also what bare `explore` does)",
        description="List every exploratory document in wiki/exploratory, indexed or not, including private "
        "(Git-excluded) documents, which are marked [private]. Generated indexes, temporary files and backups are "
        "skipped. Read-only; the order is deterministic (creation date, then file name). Exit codes: 0 success "
        "(also with no documents), 2 error.",
    )
    _add_document_filters(explore_list)
    _add_document_actions(explore_sub, "wiki/exploratory")
    explore_list.set_defaults(func=command_explore)

    for record_kind in (records.DECISION, records.LESSON):
        _add_records_parser(sub, record_kind)
    _add_issues_parser(sub)
    _add_capture_parser(sub)

    learning = sub.add_parser("learning", help="Sync approved lessons to the configured local folder")
    learning.add_argument("--json", action="store_true")
    _add_learning_sync(learning.add_subparsers(required=True))

    search = sub.add_parser(
        "search",
        help="Deterministic lexical search over wiki knowledge (no AI, no index files)",
        description="Search wiki docs, notes, tasks, decisions, lessons and exploratory documents. "
        "Terms are matched case- and accent-insensitively (all terms must occur); title, id, tags and path matches "
        "outrank body matches. Exit codes: 0 success (also with no matches), 2 invalid usage or error.",
    )
    search.add_argument("query", nargs="?", default="", help="Terms; optional when a filter is given")
    search.add_argument("--scope", action="append", help="docs, notes, tasks, exploratory, decisions, lessons, wiki, index (repeatable or comma-separated; default: all but index)")
    search.add_argument("--tag", action="append", help="Require a tag (repeatable: all must match)")
    search.add_argument("--status", action="append", help="Front-matter status (e.g. active, planned; repeatable = any)")
    search.add_argument("--revision-status", action="append", help="current, stale, revision-needed or unspecified (repeatable = any)")
    search.add_argument("--include-private", action="store_true", help="Also search private documents (local use only; never in tracked output)")
    search.add_argument("--limit", type=int, default=knowledge_search.DEFAULT_LIMIT, help="Maximum results (default 20; 0 = all)")
    search.add_argument("--json", action="store_true", help="Stable machine-readable output (schema_version 1)")
    search.add_argument("--root", default=argparse.SUPPRESS)
    search.set_defaults(func=command_search)

    doc = sub.add_parser(
        "doc",
        help="Create maintained docs, add text to a wiki document or mark existing documents stale, revision-needed or reviewed",
        description="Create a maintained document in wiki/docs with -n, or record the validity of an EXISTING wiki document in front matter (revision_status, "
        "revision_reason, last_reviewed). Content and other metadata are preserved; files without front matter "
        "get a minimal block. Exit codes: 0 success (also when nothing changed), 2 error.",
    )
    doc.add_argument("--root", default=argparse.SUPPRESS)
    doc.add_argument("--dry-run", action="store_true")
    doc.add_argument("--json", action="store_true")
    _add_creation_args(doc, "doc")
    doc_sub = doc.add_subparsers(dest="doc_command")
    _add_new_subcommand_args(doc_sub.add_parser("new", help="Create a maintained document"), "doc")
    _add_document_filters(doc_sub.add_parser("list", help="List maintained documents"))
    _add_document_actions(doc_sub, "wiki/docs")
    for name, text in (
        ("stale", "Mark outdated: excluded from automatic context selection"),
        ("revision-needed", "Mark as needing review: still eligible, with a warning"),
        ("reviewed", "Restore to current and record the review date"),
    ):
        doc_p = doc_sub.add_parser(name, help=text)
        doc_p.add_argument("path", help="Existing Markdown document, e.g. wiki/docs/architecture.md")
        if name == "reviewed":
            doc_p.add_argument("--date", help="Review date YYYY-MM-DD (default: today)")
        else:
            doc_p.add_argument("--reason", help="Why the document is outdated (single line)")
        doc_p.add_argument("--root", default=argparse.SUPPRESS)
        # Suppressed defaults keep --dry-run/--json supplied before the revision subcommand.
        doc_p.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS, help="Report only; write nothing")
        doc_p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        doc_p.set_defaults(func=command_doc)
    doc.set_defaults(func=command_doc, dry_run=False)

    index = sub.add_parser(
        "index",
        help="Refresh named folder indexes",
        description="Older name of `lliki status --fix` (refresh every folder index, then validate) and "
        "`lliki status` (`--check`, read-only); kept for scripts and CI files.",
    )
    index.add_argument("folder", nargs="?", help="wiki subfolder name; omit for all")
    index.add_argument("--all", action="store_true")
    index.add_argument("--root", default=argparse.SUPPRESS)
    index.add_argument("--json", action="store_true")
    index.add_argument("--check", action="store_true", help="Read-only (writes nothing): exit 1 if an index is missing or stale or a knowledge link is broken; add --json for a machine-readable report")
    index.set_defaults(func=command_index)

    integration = sub.add_parser("integration", help="Repository-local agent integration management")
    integration.add_argument("--root", default=argparse.SUPPRESS)
    integration.add_argument("--json", action="store_true")
    integration_sub = integration.add_subparsers(dest="integration_command")
    integration_status = integration_sub.add_parser("status")
    integration_status.add_argument("--root", default=argparse.SUPPRESS)
    integration_status.add_argument("--json", action="store_true")
    integration_status.set_defaults(func=command_integration)
    for name in ("install", "remove"):
        sub_p = integration_sub.add_parser(name, help=f"{name.title()} repository-local agent integrations")
        sub_p.add_argument(
            "names", nargs="+", help="generic, claude, gemini, hermes, or a native AGENTS.md reader (no adapter)"
        )
        sub_p.add_argument("--root", default=argparse.SUPPRESS)
        sub_p.add_argument("--json", action="store_true")
        if name == "install":
            sub_p.add_argument("--claude-hooks", action="store_true", help="Also merge lliki hooks (opt-in)")
            sub_p.add_argument("--capture-hooks", action="store_true",
                               help="Also record failed shell commands for `lliki capture`, in the background (claude only, opt-in)")
        sub_p.set_defaults(func=command_integration)
    integration_hook = integration_sub.add_parser("hook", help="Internal lifecycle hook invoked by agent settings")
    integration_hook.add_argument("event", choices=[
        "claude-session-start", "claude-task-completed", "claude-stop", "claude-command-failed", "claude-command-passed"])
    integration_hook.add_argument("--root", default=argparse.SUPPRESS)
    integration_hook.set_defaults(func=command_hook)
    integration.set_defaults(func=command_integration)

    readme = sub.add_parser("readme", help="Maintain the opt-in managed lliki section in README.md")
    readme.add_argument("--json", action="store_true")
    readme_sub = readme.add_subparsers(dest="readme_command", required=True)
    for name, text in (("update", "Refresh an established README section"), ("remove", "Remove only the managed section")):
        readme_p = readme_sub.add_parser(name, help=text)
        readme_p.add_argument("--root", default=argparse.SUPPRESS)
        readme_p.add_argument("--path", help="README to manage, relative to --root (disambiguates several candidates)")
        readme_p.add_argument("--dry-run", action="store_true")
        readme_p.add_argument("--json", action="store_true")
        readme_p.set_defaults(func=command_readme)

    version = sub.add_parser("version", help="Print the installed version, or check PyPI")
    version.add_argument("--check", action="store_true")
    version.add_argument("--contract", action="store_true", help="Print the extension contract version (see EXTENSIONS.md)")
    version.add_argument("--json", action="store_true")
    version.set_defaults(func=command_version)

    context = sub.add_parser(
        "context",
        help="Show what is needed to continue the active task, or export portable task context (--task/--format/--max-tokens)",
        description="Without export options: show what is needed to continue the active task, also one of another worktree. "
        "This text shows the next action and the blocker of the local scratchpad, marked private; --json leaves them out. "
        "With --task, --format, --max-tokens, --include*, --session or --evidence-content: print a deterministic, "
        "agent-independent context export for a task on stdout (Markdown or JSON). Private content is excluded by "
        "default; --session explicitly includes one local raw session file verbatim (its own consent) and does "
        "not itself enable private wiki content. Exit codes: 0 success, 2 error.",
    )
    context.add_argument("--root", default=argparse.SUPPRESS)
    context.add_argument("--json", action="store_true", help="Routing view as JSON (or the JSON export when an export option is given)")
    context.add_argument("--task", help="Task id (or file name); default: the scratchpad's active task")
    context.add_argument("--format", choices=["markdown", "json"], help="Export format (default markdown)")
    context.add_argument("--max-tokens", type=int,
                         help="Estimated token budget (default: LLIKI_CONTEXT_MAX_TOKENS, else context.max_tokens, "
                              "else 6000; 0 = unlimited; chars/4 estimate)")
    context.add_argument("--include", action="append", help="Also include this document (repeatable); a stale document is included with a warning")
    context.add_argument("--include-stale", action="store_true", help="Include stale documents that automatic selection finds, with a warning")
    context.add_argument("--include-private", action="store_true", help="Include private documents, evidence and local handover resume metadata (local use only; never share the result)")
    context.add_argument("--session", metavar="FILE",
                         help="Include one local raw session UTF-8 file verbatim as a session item (basename label; local use only)")
    context.add_argument("-b", dest="session_start", metavar="POINTER",
                         help="With --session: start at the line containing this literal prompt id/UUID/text, "
                              "or at this 1-based line number when no line contains it; include to EOF")
    context.add_argument("--evidence-content", action="store_true", help="Include the text of available text evidence files (default: references only)")
    context.add_argument("--include-instructions", action="store_true", help="Include the text of AGENTS.md and CLAUDE.md (default: named, not copied)")
    context.add_argument("--include-decision-text", action="store_true", help="Include the full text of decision entries (default: id, title, status and decision sentence)")
    context.add_argument("--include-history", action="store_true", help="Keep the history sections of the task (default: skipped and named)")
    context.set_defaults(func=command_context)

    update = sub.add_parser("update", help="Safely update an existing wiki to the installed Lliki model")
    update.add_argument("--root", default=argparse.SUPPRESS)
    update.add_argument("--dry-run", action="store_true")
    update.add_argument("--json", action="store_true")
    update.add_argument("--max-depth", type=int, default=6)
    update.set_defaults(func=command_update)


    cleanup = sub.add_parser("cleanup", help="Remove expired lliki-owned backups and abandoned temporary files")
    cleanup.add_argument("--root", default=argparse.SUPPRESS)
    cleanup.add_argument("--dry-run", action="store_true", help="Report what would be removed; change nothing")
    cleanup.add_argument("--backups", action="store_true", help="Only consider recovery backups")
    cleanup.add_argument("--temporary", action="store_true", help="Only consider temporary files and stale locks")
    cleanup.add_argument("--retention-days", type=float, default=None, help="Backup retention (default: config backups.retention_days, else 7)")
    cleanup.add_argument("--json", action="store_true")
    cleanup.set_defaults(func=command_cleanup)

    append = sub.add_parser(
        "append",
        help="Append text to a wiki document",
        description="Older name of `lliki doc append`, which accepts every target of `append` and resolves a short "
        "name by its own rule; `append` keeps its rule. "
        "Append text to the end of an EXISTING Markdown document below wiki/ (notes, tasks, exploratory, "
        "docs, ...). TARGET is a repository-relative path such as wiki/notes/idea.md, or a short name resolved like "
        "`notes show` / `tasks show` (a note name, a task id such as TASK-001 or LLIKI-070, an exploratory name); an "
        "ambiguous name is refused with the list of candidates. Existing content is preserved byte for byte and exactly "
        "one blank line separates it from the new text; --heading adds a '## H' line first (--level 3 gives '### H'). "
        "`updated:` in the front matter is refreshed only if the document already has it. Refused, with nothing changed: "
        "paths outside wiki/, symlinks and junctions, non-Markdown, binary or non-UTF-8 files, generated indexes "
        "(*-index.md), wiki/raw, files that end inside a lliki:managed/lliki:generated region, and files that do not "
        "exist (append never creates one). TEXT may be omitted only with --file or --stdin (or typed in an interactive "
        "terminal); start TEXT with -- before it if it begins with a dash. "
        "`append decision` / `append lesson` still take a complete entry beginning with '## ' on stdin or --file and use "
        "the record logic: a heading without an id receives the next DEC-nnn / LL-nnn, an existing id is refused. "
        "Prefer `lliki decisions new` / `lliki lessons new`. Exit codes: 0 success, 2 refused or error.",
    )
    append.add_argument("target", help="Path below wiki/, note name, task id, exploratory name (or decision/lesson for an entry)")
    _add_append_options(append)
    _apply_command_summaries(sub)
    _apply_command_output_defaults(sub)
    return parser


def _apply_command_output_defaults(sub: argparse._SubParsersAction) -> None:
    """Set the output-flag defaults on the top-level command parsers.

    Nested subparsers keep every --json/--no-json/--pretty default suppressed, so
    a flag given before OR after a subcommand keeps the same explicit precedence;
    these defaults apply only when no explicit flag was given anywhere.
    """
    for command_parser in {id(parser): parser for parser in sub.choices.values()}.values():
        actions = command_parser._option_string_actions
        if "--json" not in actions:
            continue
        actions["--json"].default = None
        if "--pretty" in actions:
            actions["--pretty"].default = False
        if "--no-json" in actions:
            actions["--no-json"].default = None


def _apply_command_summaries(sub: argparse._SubParsersAction) -> None:
    """Use the one-line summaries of COMMAND_GROUPS as the listing text. A longer
    original help is kept as the command's own description so ``lliki <command>
    --help`` loses nothing."""
    summaries = {name: text for _, members in COMMAND_GROUPS for name, text in members}
    for action in sub._choices_actions:
        original = action.help
        action.help = summaries.get(action.dest, original)
        command_parser = sub.choices[action.dest]
        if command_parser.description is None and original and original != action.help:
            command_parser.description = original


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _argv_flag(argv: Sequence[str], flag: str) -> bool:
    for token in argv:
        if token == "--":
            break
        if token == flag:
            return True
    return False


def _warn_scratchpad(root: Path) -> None:
    """Say that a command went on without a scratchpad it could not read as a file."""
    problem = not_regular_scratchpad(root)
    if problem:
        print(f"WARNING: {problem}", file=sys.stderr)


def main(argv: Optional[Sequence[str]] = None) -> int:
    global _USAGE_JSON, _USAGE_PRETTY
    _configure_stdio()
    argv = list(argv) if argv is not None else None
    if argv and argv[:1] == ["hook"]:  # alias kept for installed agent settings
        argv = ["integration", "hook"] + argv[1:]
    argv, stored = _split_command(argv if argv is not None else sys.argv[1:])
    raw = argv
    _USAGE_JSON = _argv_flag(raw, "--json") or (
        agent_profile.agent_profile_active() and not _argv_flag(raw, "--no-json")
    )
    _USAGE_PRETTY = _argv_flag(raw, "--pretty")
    parser = build_parser()
    # `--help` prints and exits as soon as argparse meets it, so its `--all` is looked up first.
    leading = list(itertools.takewhile(lambda token: token.startswith("-") and token != "--", raw))
    parser.show_all = "--all" in leading
    try:
        args = parser.parse_args(argv)
    except _CliUsageError as exc:
        _emit_json_error(
            None, "usage", exc.message,
            hint="Run `lliki --help` or `lliki <command> --help` for usage.",
        )
        return 2
    finally:
        _USAGE_JSON = False
        _USAGE_PRETTY = False
    if stored is not None or getattr(args, "verify_command", None) == "run" or args.command == "capture":
        args.argv_command = stored if args.command == "capture" else stored or []
    # Explicit --json/--no-json wins; otherwise commands that accept --json follow
    # the LLIKI_AGENT profile default.
    if hasattr(args, "json"):
        args.json = agent_profile.resolve_json_flag(args.json)
    # The interactive update check writes a launch counter even when offline, so
    # it only runs for a human interactive terminal; JSON, agent (LLIKI_NO_INPUT
    # or LLIKI_AGENT) and non-TTY invocations never touch the network or the update cache.
    bare_list = any(
        getattr(args, key, "") is None and not _wants_creation(args, key)
        for key in ("notes_command", "tasks_command", "explore_command", "records_command", "issues_command")
    )
    non_interactive = bool(getattr(args, "non_interactive", False))
    if (
        args.command not in {None, "version", "init", "update", "doctor", "status", "check", "search", "learning",
                             "issues", "issue", "capture"}
        and args.func is not command_learning
        and not bare_list
        and not _json_enabled(args)
        and not interaction.guard_active(non_interactive)  # LLIKI_NO_INPUT=1, LLIKI_AGENT=1 or --non-interactive
        and not getattr(args, "dry_run", False)  # dry runs have no network side effects
        and not getattr(args, "check", False)  # read-only checks stay offline
        and getattr(args, "session", None) is None  # session exports stay offline
        and getattr(args, "session_start", None) is None  # -b implies a session export (or its error)
        and sys.stdout.isatty()
    ):
        try:
            notice = update_notice(_package_version())
            if notice:
                print(f"NOTE: {notice}", file=sys.stderr)
        except Exception:
            pass
    try:
        with git_info_cache():
            code = int((args.func if args.command else command_overview)(args))
            if args.command in {"task", "tasks", "index", "capture"}:
                _warn_scratchpad(_root(getattr(args, "root", None)))
        if (
            code != 0 and _json_enabled(args) and not getattr(args, "_json_error_emitted", False)
        ):
            _emit_json_error(
                args, "command-failed",
                f"{getattr(args, 'command', 'command')}: command reported a non-zero result (exit {code})",
                hint="Inspect the JSON document on stdout for details.",
            )
        return code
    except KeyboardInterrupt:
        if _json_enabled(args):
            _emit_json_error(args, "interrupted", "Cancelled.")
        else:
            print("\nCancelled.", file=sys.stderr)
        return 130
    except (ValueError, FileNotFoundError, PermissionError, OSError) as exc:
        if _json_enabled(args):
            code_name, hint = _error_details(exc)
            _emit_json_error(args, code_name, str(exc), hint=hint)
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # never leak a traceback in --json mode
        if _json_enabled(args):
            _emit_json_error(args, "internal-error", str(exc) or exc.__class__.__name__)
            return 2
        raise
