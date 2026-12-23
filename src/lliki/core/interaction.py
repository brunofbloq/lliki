"""Non-interactive input guard for agents and scripts.

When ``LLIKI_NO_INPUT=1`` is set or a prompt-capable command receives
``--non-interactive``, lliki refuses to wait for terminal input. The caller
gets a concise, actionable error naming the input to pass instead. Explicit
input (inline text, ``--file``, ``--stdin``) never goes through this guard and
keeps working unchanged.
"""
from __future__ import annotations

import os

NO_INPUT_ENV = "LLIKI_NO_INPUT"
_TRUTHY = {"1", "true", "yes", "on"}


def env_guard_active() -> bool:
    """True when ``LLIKI_NO_INPUT`` asks lliki never to prompt."""
    return os.environ.get(NO_INPUT_ENV, "").strip().lower() in _TRUTHY


def guard_active(flag: bool = False) -> bool:
    """True when the environment guard or the ``--non-interactive`` flag is set."""
    return bool(flag) or env_guard_active()


class InputGuardError(ValueError):
    """A prompt was requested while the non-interactive guard is active."""


def _active_labels(flag: bool) -> str:
    labels = []
    if env_guard_active():
        labels.append(f"{NO_INPUT_ENV}=1")
    if flag:
        labels.append("--non-interactive")
    return "/".join(labels) or f"{NO_INPUT_ENV}=1"


def refuse_prompt(context: str, guidance: str, *, flag: bool = False) -> None:
    """Raise ``InputGuardError`` instead of prompting when the guard is active."""
    if guard_active(flag):
        raise InputGuardError(
            f"Non-interactive guard is active ({_active_labels(flag)}); "
            f"lliki would prompt for {context}. {guidance}"
        )


def ensure_prompt_allowed(context: str, guidance: str) -> None:
    """Environment-only check for the lowest-level prompt helpers."""
    if env_guard_active():
        raise InputGuardError(
            f"Non-interactive guard is active ({NO_INPUT_ENV}=1); "
            f"lliki would prompt for {context}. {guidance}"
        )
