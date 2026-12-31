"""Non-interactive input guard for agents and scripts.

When ``LLIKI_NO_INPUT=1`` is set, the ``LLIKI_AGENT=1`` profile is active, or a
prompt-capable command receives ``--non-interactive``, lliki refuses to wait
for terminal input. The caller gets a concise, actionable error naming the
input to pass instead. Explicit input (inline text, ``--file``, ``--stdin``)
keeps working unchanged, with one exception: ``--stdin`` (and ``--file -``)
read from a pipe or redirect, so when stdin is a terminal the guard refuses
that read too instead of blocking until end-of-input; nothing is read or
written.
"""
from __future__ import annotations

import sys
from typing import Optional, TextIO

from .profile import AGENT_ENV, agent_profile_active, env_flag

NO_INPUT_ENV = "LLIKI_NO_INPUT"


def prompt(text: str) -> str:
    """Read one line from the user at ``text``; the end of input (Ctrl+D) cancels like Ctrl+C.

    Every question of lliki goes through here, so an empty read ends the command with the same
    "Cancelled." line and exit code 130 as Ctrl+C, in one place: the ``KeyboardInterrupt``
    handler of ``cli.main``. Text read to its end on purpose (``notes new``) does not use this.
    """
    try:
        return input(text)
    except EOFError:
        raise KeyboardInterrupt from None


def env_guard_active() -> bool:
    """True when ``LLIKI_NO_INPUT`` or the agent profile asks lliki never to prompt."""
    return env_flag(NO_INPUT_ENV) or agent_profile_active()


def guard_active(flag: bool = False) -> bool:
    """True when the environment guard or the ``--non-interactive`` flag is set."""
    return bool(flag) or env_guard_active()


class InputGuardError(ValueError):
    """A prompt was requested while the non-interactive guard is active."""


def _active_labels(flag: bool) -> str:
    labels = []
    if env_flag(NO_INPUT_ENV):
        labels.append(f"{NO_INPUT_ENV}=1")
    if agent_profile_active():
        labels.append(f"{AGENT_ENV}=1")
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


def refuse_tty_stdin(
    context: str,
    guidance: str,
    *,
    flag: bool = False,
    stream: Optional[TextIO] = None,
) -> None:
    """Refuse an explicit stdin read that would wait on a terminal.

    ``--stdin`` and ``--file -`` are explicit input, so a pipe or redirect is
    read even when the guard is active. When stdin is a terminal the read would
    block for input that a script never sends, so under the guard it fails fast
    instead.
    """
    if not guard_active(flag):
        return
    stream = stream or sys.stdin
    if not stream.isatty():
        return
    raise InputGuardError(
        f"Non-interactive guard is active ({_active_labels(flag)}); "
        f"lliki would wait for {context} on stdin because stdin is a terminal. {guidance}"
    )


def ensure_prompt_allowed(context: str, guidance: str) -> None:
    """Environment-only check for the lowest-level prompt helpers."""
    if env_guard_active():
        raise InputGuardError(
            f"Non-interactive guard is active ({_active_labels(False)}); "
            f"lliki would prompt for {context}. {guidance}"
        )
