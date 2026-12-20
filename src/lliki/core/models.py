from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Tuple


@dataclass(frozen=True)
class TemplateFile:
    template: str
    target: str
    strategy: str
    section_id: Optional[str] = None
    needs_context: bool = False
    # Agent entry-point contract files apply only when their agent is selected
    # or established ("generic" -> AGENTS.md, "claude" -> CLAUDE.md,
    # "hermes" -> .hermes.md). None = always applied.
    agent: Optional[str] = None


@dataclass(frozen=True)
class TemplatePack:
    schema_version: int
    version: str
    directories: Tuple[str, ...]
    files: Tuple[TemplateFile, ...]
    # Local-only directories (wiki/raw): created by init/update and excluded from
    # Git locally, but never required by doctor in a clean clone (DEC-040).
    private_directories: Tuple[str, ...] = ()


@dataclass
class SetupConfig:
    setup_mode: str = "default"
    integrations: Tuple[str, ...] = field(default_factory=tuple)
    claude_hooks: bool = False
    legacy_prompt: bool = False
    # None = neutral default (generic AGENTS.md plus any established agent);
    # otherwise agent names, "auto" or "none" (see core.agents.resolve_agents).
    agents: Optional[Tuple[str, ...]] = None
    readme: bool = False
    readme_path: Optional[str] = None  # explicit README (relative to root) when several candidates exist


@dataclass
class OperationResult:
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    preserved: list[str] = field(default_factory=list)
    backups: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    needs_context: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PromptTemplate:
    prompt_id: str
    title: str
    expected_total_tokens: str
    body: str
    source: Path
