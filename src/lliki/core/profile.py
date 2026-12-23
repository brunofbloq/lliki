"""Output-aware agent environment profile (``LLIKI_AGENT=1``).

One opt-in environment switch gives agents and scripts a low-token,
non-interactive default: the non-interactive guard is active (as with
``LLIKI_NO_INPUT=1``), commands that accept ``--json`` print compact JSON
unless told otherwise, and context exports keep the documented default
budget/config precedence. Explicit CLI flags always win, and nothing is
persisted, cached or fetched.
"""
from __future__ import annotations

import os
from typing import Mapping, Optional

AGENT_ENV = "LLIKI_AGENT"
_TRUTHY = {"1", "true", "yes", "on"}


def env_flag(name: str, environ: Optional[Mapping[str, str]] = None) -> bool:
    """True when the named environment variable has a documented truthy value."""
    env = os.environ if environ is None else environ
    return env.get(name, "").strip().lower() in _TRUTHY


def agent_profile_active(environ: Optional[Mapping[str, str]] = None) -> bool:
    """True when ``LLIKI_AGENT`` opts into the agent output profile."""
    return env_flag(AGENT_ENV, environ)


def resolve_json_flag(value: Optional[bool], environ: Optional[Mapping[str, str]] = None) -> bool:
    """An explicit ``--json``/``--no-json`` wins; otherwise the profile default."""
    if value is not None:
        return bool(value)
    return agent_profile_active(environ)
