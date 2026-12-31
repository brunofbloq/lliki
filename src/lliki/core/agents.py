"""Agent selection for the repository entry-point contract files.

lliki is agent-neutral: the managed contract in ``AGENTS.md`` always exists and is
the shared entry point. Adapter files are additional and only managed when the
agent is chosen explicitly or its lliki-managed file already exists:

* ``claude``  -> ``CLAUDE.md`` (Claude Code reads CLAUDE.md natively);
* ``gemini``  -> ``GEMINI.md`` holding only an ``@./AGENTS.md`` import (Gemini
  CLI loads GEMINI.md by default; its ``context.fileName`` setting is global
  configuration and is never changed by lliki).

An unmanaged ``CLAUDE.md`` / ``GEMINI.md`` on its own never selects that agent.

Codex, Cursor, OpenCode, Pi, JetBrains Junie and Hermes read ``AGENTS.md`` per
their documentation, so they select the generic contract and lliki generates no
adapter for them. GitHub Copilot reads ``AGENTS.md`` only on some surfaces (see
``PARTIAL_NATIVE``): it also selects the generic contract, but lliki reports it
as partial and does not generate ``.github/copilot-instructions.md``. Evidence,
sources and review dates: ``wiki/docs/AGENT_INTEGRATIONS.md``. JetBrains *AI
Assistant chat* rules
(``.aiassistant/rules``) are a different mechanism from Junie: lliki neither
generates nor modifies them. ``.hermes.md`` is only a legacy adapter, written by
``--integrate hermes`` / ``integration install hermes`` and maintained when it is
already lliki-managed. None of this claims anything about agent runtime behavior.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .patching import locate_section

# canonical agent -> (contract file, managed section id)
CONTRACTS = {
    "generic": ("AGENTS.md", "generic-agent-contract"),
    "claude": ("CLAUDE.md", "lliki-contract"),
    "hermes": (".hermes.md", "hermes-agent-contract"),  # legacy adapter (Hermes reads AGENTS.md natively)
    "gemini": ("GEMINI.md", "gemini-agent-contract"),
}
CLAUDE_SKILL = ".claude/skills/lliki/SKILL.md"
CLAUDE_SETTINGS = ".claude/settings.json"
CLAUDE_HOOK_EVENTS = ("SessionStart", "TaskCompleted", "Stop")
CLAUDE_HOOK_COMMANDS = (
    "lliki integration hook claude-session-start",
    "lliki integration hook claude-task-completed",
    "lliki integration hook claude-stop",
)
# Opt-in separately: they store the output of failed commands on this machine (DEC-064).
CLAUDE_CAPTURE_HOOKS = (
    ("PostToolUseFailure", "lliki integration hook claude-command-failed"),
    ("PostToolUse", "lliki integration hook claude-command-passed"),
)
CLAUDE_ALL_HOOKS = tuple(zip(CLAUDE_HOOK_EVENTS, CLAUDE_HOOK_COMMANDS)) + CLAUDE_CAPTURE_HOOKS
# Tools documented to read AGENTS.md natively: selection maps to the generic contract.
NATIVE_READERS = {
    "codex": "Codex",
    "cursor": "Cursor",
    "copilot": "GitHub Copilot",
    "opencode": "OpenCode",
    "hermes": "Hermes",
    "pi": "Pi",
    "junie": "JetBrains Junie",
    "jetbrains": "JetBrains Junie",  # alias; AI Assistant *chat* rules are not managed (see below)
}
# Documented AGENTS.md readers on only some surfaces (GitHub Docs, "Support for
# different types of custom instructions", reviewed 2026-12-19). Reported as
# ``support: partial``; lliki neither generates nor modifies their other files.
PARTIAL_NATIVE = {
    "copilot": (
        "reads AGENTS.md in Copilot cloud agent, Copilot CLI and VS Code chat only; Copilot chat on "
        "github.com, Visual Studio, JetBrains, Eclipse and Xcode uses .github/copilot-instructions.md, "
        "which lliki does not generate"
    ),
}
JETBRAINS_CHAT_RULES = ".aiassistant/rules"
ALIASES = {name: "generic" for name in NATIVE_READERS}
ALIASES["agents"] = "generic"
CHOICES = ("auto", "none", "generic", "claude", "gemini") + tuple(NATIVE_READERS)


@dataclass(frozen=True)
class MenuAgent:
    """One selectable entry of the interactive agent menu. Choosing it installs
    BOTH the contract file and the repository-local integration artifacts."""

    key: str
    label: str
    contract: Optional[str]  # agent contract file besides AGENTS.md
    artifacts: Tuple[str, ...]  # repository-local integration files/directories
    detail: str


# Single registry behind the interactive menu, the setup summary and the
# integration commands. AGENTS.md is always maintained and is not an entry.
MENU_AGENTS: Tuple[MenuAgent, ...] = (
    MenuAgent("claude", "Claude Code", "CLAUDE.md", (".claude/skills/lliki/",), "CLAUDE.md + .claude/skills/lliki/"),
    MenuAgent("gemini", "Gemini CLI", "GEMINI.md", (), "GEMINI.md (imports AGENTS.md)"),
    MenuAgent("hermes", "Hermes Agent", None, (".hermes.md",), ".hermes.md (legacy adapter)"),
)
MENU_KEYS = tuple(entry.key for entry in MENU_AGENTS)
_MENU_NOOP = {"generic", "agents", "none"} | (set(NATIVE_READERS) - set(MENU_KEYS))


def native_compatible_labels() -> List[str]:
    """Agents that read AGENTS.md natively and need no extra file (menu-free)."""
    labels: List[str] = []
    for name, label in NATIVE_READERS.items():
        if name in MENU_KEYS or name == "jetbrains":
            continue
        labels.append(label + (" (partial)" if name in PARTIAL_NATIVE else ""))
    return sorted(labels)


def parse_menu_selection(raw: str) -> Tuple[str, ...]:
    """Parse the answer to the agent menu: numbers (``1,3`` / ``1, 3`` / ``1 3``)
    and/or typed names, deduplicated and returned in menu order. An empty answer
    selects nothing beyond AGENTS.md. Native AGENTS.md readers and ``generic``
    are accepted and need no extra files. Raises ``ValueError`` on anything else."""
    selected: Set[str] = set()
    invalid: List[str] = []
    for token in re.split(r"[,\s]+", raw.strip()):
        if not token:
            continue
        lowered = token.lower()
        if token.isascii() and token.isdigit():
            number = int(token)
            if 1 <= number <= len(MENU_AGENTS):
                selected.add(MENU_AGENTS[number - 1].key)
            else:
                invalid.append(token)
        elif lowered in MENU_KEYS:
            selected.add(lowered)
        elif lowered in _MENU_NOOP:
            continue
        else:
            invalid.append(token)
    if invalid:
        raise ValueError(
            f"Invalid selection: {', '.join(invalid)}. Enter numbers 1-{len(MENU_AGENTS)} "
            "separated by commas (e.g. 1,3), or press Enter for AGENTS.md only."
        )
    return tuple(key for key in MENU_KEYS if key in selected)


def parse_agents(raw: Iterable[str]) -> Tuple[str, ...]:
    """Normalize ``--agent`` values (repeatable and/or comma-separated)."""
    values: list = []
    for item in raw:
        for value in item.split(","):
            value = value.strip().lower()
            if not value:
                continue
            if value not in CHOICES:
                raise ValueError(f"Unknown agent: {value} (choose from {', '.join(CHOICES)})")
            value = ALIASES.get(value, value)
            if value not in values:
                values.append(value)
    if "none" in values and len(values) > 1:
        raise ValueError("--agent none cannot be combined with other agents")
    return tuple(values)


def section_file_state(path: Path, section_id: str) -> str:
    """``managed`` (exactly one well-formed marker pair, outside code fences),
    ``malformed`` (duplicated/unbalanced/reversed markers: ambiguous, never
    treated as managed), ``unmanaged`` (file without markers) or ``absent``.
    Never raises on unreadable or non-UTF-8 files."""
    if not path.is_file():
        return "absent"
    try:
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return "unmanaged"
    try:
        return "managed" if locate_section(text, section_id) is not None else "unmanaged"
    except ValueError:
        return "malformed"


def file_state(root: Path, agent: str) -> str:
    """State of an agent contract file (see :func:`section_file_state`)."""
    target, section_id = CONTRACTS[agent]
    return section_file_state(root / target, section_id)


def _claude_hooks_installed(root: Path) -> bool:
    """True when ``.claude/settings.json`` parses and holds an exact lliki hook
    command (a mere mention in text does not count)."""
    try:
        text = (root / CLAUDE_SETTINGS).read_bytes().decode("utf-8-sig", errors="replace")
        data = json.loads(text)
    except (OSError, ValueError):
        return False
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict):
        return False
    for groups in hooks.values():
        for group in groups if isinstance(groups, list) else []:
            handlers = group.get("hooks") if isinstance(group, dict) else None
            for handler in handlers if isinstance(handlers, list) else []:
                if isinstance(handler, dict) and handler.get("command") in {command for _, command in CLAUDE_ALL_HOOKS}:
                    return True
    return False

def established_agents(root: Path) -> Set[str]:
    """Agents whose lliki-managed integration already exists (read-only,
    conservative: unmanaged files such as a plain CLAUDE.md do not count)."""
    found: Set[str] = {a for a in CONTRACTS if file_state(root, a) == "managed"}
    if (root / CLAUDE_SKILL).is_file() or _claude_hooks_installed(root):
        found.add("claude")
    return found


def resolve_agents(
    root: Path,
    requested: Optional[Iterable[str]] = None,
    integrations: Iterable[str] = (),
) -> Set[str]:
    """Which agent contracts to manage. ``generic`` (AGENTS.md) is always
    included.

    ``None`` / ``auto``  adds every established agent (default and ``auto``).
    ``none``             nothing beyond the neutral contract.
    explicit names       are added on top of the neutral contract.
    Selected integrations always count.
    """
    selected = {"generic"} | {ALIASES.get(name, name) for name in integrations}
    names = set(requested) if requested is not None else {"auto"}
    if "auto" in names:
        selected |= established_agents(root)
    return selected | (names - {"auto", "none"})

# Concrete repository-local evidence only (never executables or global settings).
# A trailing "/" means a directory. AGENTS.md alone is not evidence for any
# specific AGENTS.md reader (Codex, Cursor, ...): it cannot be told apart.
DETECTION_SIGNALS = {
    "generic": ("AGENTS.md",),
    "claude": ("CLAUDE.md", ".claude/", CLAUDE_SKILL, CLAUDE_SETTINGS),
    "gemini": ("GEMINI.md", ".gemini/settings.json"),
    "copilot": (".github/copilot-instructions.md",),
    "cursor": (".cursor/rules/", ".cursorrules"),
    "codex": (".codex/",),
    "pi": (".pi/",),
    "hermes": (".hermes.md", "HERMES.md"),
    "jetbrains-ai-assistant": (JETBRAINS_CHAT_RULES + "/",),
}


def detect_signals(root: Path) -> Dict[str, List[str]]:
    """Read-only: agent -> repo-local files/directories that exist. Detection
    is evidence for reporting and proposals, never permission to modify."""
    found: Dict[str, List[str]] = {}
    for agent, paths in DETECTION_SIGNALS.items():
        hits = []
        for rel in paths:
            path = root / rel.rstrip("/")
            try:
                present = path.is_dir() if rel.endswith("/") else path.is_file()
            except OSError:
                present = False
            if present:
                hits.append(rel)
        if hits:
            found[agent] = hits
    return found


def agent_report(root: Path) -> Dict[str, Dict[str, Any]]:
    """Per-target view for ``integration status``. Read-only; claims nothing
    about runtime behavior.

    * ``selected``  what ``lliki init``/``update`` will manage (neutral AGENTS.md
      always; claude/gemini/hermes adapters only when already lliki-managed or
      explicitly chosen on the command line);
    * ``detected``  repo-local evidence exists (see ``evidence``), which is never
      permission to modify it;
    * ``state``     managed / unmanaged / malformed / absent (native readers:
      ``native``);
    * ``adapter`` / ``adapter_required``  the extra file the target needs beyond
      AGENTS.md, if any;
    * ``proposal``  an actionable next step when something was detected but is
      not managed.
    """
    selected = resolve_agents(root, ("auto",))
    established = established_agents(root)
    signals = detect_signals(root)
    generic_state = file_state(root, "generic")
    report: Dict[str, Dict[str, Any]] = {
        "generic": {
            "kind": "neutral-contract",
            "files": ["AGENTS.md"],
            "state": generic_state,
            "detected": "generic" in signals,
            "evidence": signals.get("generic", []),
            "selected": True,
            "adapter": None,
            "adapter_required": False,
            "note": "always created and maintained; shared by every native AGENTS.md reader",
        }
    }
    for agent, adapter, note in (
        ("claude", "CLAUDE.md", "Claude Code reads CLAUDE.md natively; v2.1.277+ reads AGENTS.md only when no CLAUDE.md exists (a "
                   "CLAUDE.md hides it), so the adapter carries the full contract; managed only when claude is selected "
                   "or already lliki-managed"),
        ("gemini", "GEMINI.md", "project-local GEMINI.md that imports ./AGENTS.md; the global context.fileName setting is never changed"),
        ("hermes", ".hermes.md", "legacy .hermes.md adapter (optional); Hermes reads AGENTS.md natively but loads only the "
                         "first match of .hermes.md, AGENTS.override.md, AGENTS.md, CLAUDE.md, so .hermes.md hides AGENTS.md"),
    ):
        state = file_state(root, agent)
        report[agent] = {
            "kind": "adapter",
            "files": [CONTRACTS[agent][0]],
            "state": state,
            "detected": agent in signals or agent in established,
            "evidence": signals.get(agent, []),
            "selected": agent in selected,
            "adapter": adapter,
            "adapter_required": agent != "hermes",
            "note": note,
        }
    for name, label in NATIVE_READERS.items():
        if name == "hermes":
            report["hermes"]["native_agents_md"] = True
            continue
        evidence = signals.get(name, [])  # junie/opencode/jetbrains: no concrete local signal defined
        report[name] = {
            "kind": "native-agents-md",
            "files": ["AGENTS.md"],
            "state": "native",
            "detected": bool(evidence),
            "evidence": evidence,
            "selected": True,
            "adapter": None,
            "adapter_required": False,
            "support": "partial" if name in PARTIAL_NATIVE else "full",
            "note": (
                f"{label} {PARTIAL_NATIVE[name]}"
                if name in PARTIAL_NATIVE
                else f"{label} reads AGENTS.md per its documentation; no adapter is generated"
            ),
        }
    chat = signals.get("jetbrains-ai-assistant", [])
    report["jetbrains-ai-assistant"] = {
        "kind": "unsupported-manual",
        "files": [JETBRAINS_CHAT_RULES],
        "state": "present (untouched)" if chat else "absent",
        "detected": bool(chat),
        "evidence": chat,
        "selected": False,
        "adapter": None,
        "adapter_required": False,
        "note": "AI Assistant chat rules are separate from Junie (which reads AGENTS.md); not generated or modified",
    }
    for name, info in report.items():
        info["proposal"] = _proposal(name, info)
    return report


def _proposal(name: str, info: Dict[str, Any]) -> Optional[str]:
    state = info["state"]
    if state == "malformed":
        return f"{info['files'][0]} has duplicated/unbalanced lliki markers; fix them manually (nothing is written until then)"
    if name == "generic":
        if state == "unmanaged":
            return "AGENTS.md exists without a lliki section; `lliki init` appends one and keeps your content"
        return None
    if name in ("claude", "gemini") and info["detected"] and not info["selected"]:
        reason = {
            "claude": "Claude Code reads CLAUDE.md instead of AGENTS.md when a CLAUDE.md exists",
            "gemini": "Gemini CLI reads GEMINI.md, not AGENTS.md, unless context.fileName is configured",
        }[name]
        return (
            f"detected ({', '.join(info['evidence'])}) but not lliki-managed, so it is left untouched; "
            f"{reason}, so it will not see the lliki contract; "
            f"to adopt it (existing content preserved) run `lliki init --agent {name}`"
        )
    if name == "hermes" and info["detected"] and not info["selected"]:
        return (
            f"detected ({', '.join(info['evidence'])}) but not lliki-managed, so it is left untouched; "
            "Hermes reads AGENTS.md (but loads .hermes.md first and only one of them), so no action is needed unless you want the legacy adapter: "
            "`lliki integration install hermes`"
        )
    if name in PARTIAL_NATIVE and info["detected"]:
        return (
            f"{', '.join(info['evidence'])} is not managed by lliki (read by the Copilot surfaces that do not read "
            "AGENTS.md); copy guidance from AGENTS.md manually if those surfaces matter"
        )
    if name == "jetbrains-ai-assistant" and info["detected"]:
        return (
            f"{JETBRAINS_CHAT_RULES} (AI Assistant chat rules) is not managed by lliki; "
            "copy guidance from AGENTS.md manually if chat should use it"
        )
    return None


def agent_proposals(root: Path) -> List[str]:
    """Human-readable, actionable lines for detected-but-unmanaged agent files."""
    return [f"{name}: {info['proposal']}" for name, info in agent_report(root).items() if info.get("proposal")]