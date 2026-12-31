"""Terminal branding: the logo of plain ``lliki`` and the interactive setup welcome."""

from __future__ import annotations

import os
import shutil
import sys
from typing import TextIO
from lliki import __version__


LARGE_LOGO = r"""
 __         __         __     __  __     __    
/\ \       /\ \       /\ \   /\ \/ /    /\ \   
\ \ \____  \ \ \____  \ \ \  \ \  _"-.  \ \ \  
 \ \_____\  \ \_____\  \ \_\  \ \_\ \_\  \ \_\ 
  \/_____/   \/_____/   \/_/   \/_/\/_/   \/_/ 
                                               
""".strip("\n").splitlines()

COMPACT_LOGO = r"""
 _       _       ___  _  __ ___
| |     | |     |_ _|| |/ /|_ _|
| |     | |      | | | ' /  | |
| |___  | |___   | | | . \  | |
|_____| |_____| |___||_|\_\|___|
""".strip("\n").splitlines()

PURPOSE = "Local-first repository wiki setup and maintenance for humans and coding tools."
PRIVACY = "No LLM API required; repository content stays local by default."
AUTHOR = "brunofbloq"
VERSION = __version__

def banner_enabled() -> bool:
    """Return whether the interactive welcome banner is enabled."""
    value = os.environ.get("LLIKI_NO_BANNER", "").strip().lower()
    return value not in {"1", "true", "yes", "on"}


def _logo_lines(columns: int) -> list:
    return LARGE_LOGO if columns >= 78 else COMPACT_LOGO


def render_logo(width: int | None = None) -> str:
    """Just the ASCII logo, large or compact by width, without purpose, rule or version."""
    columns = width or shutil.get_terminal_size(fallback=(100, 24)).columns
    return "\n".join(_logo_lines(columns))


def print_logo(stream: TextIO | None = None, width: int | None = None) -> None:
    """Print the logo and a blank line: plain ``lliki`` in a terminal."""
    stream = stream or sys.stdout
    print(render_logo(width=width), file=stream)
    print(file=stream)


def render_welcome(width: int | None = None) -> str:
    """Render a width-aware welcome block without terminal control sequences."""
    columns = width or shutil.get_terminal_size(fallback=(100, 24)).columns
    logo = _logo_lines(columns)
    rule_width = min(max(len(PURPOSE), len(PRIVACY), 48), max(columns, 48))
    rule = "─" * rule_width
    return "\n".join(
        (
            *logo,
            "",
            PURPOSE,
            PRIVACY,
            f"Version: {VERSION}",
            rule,
        )
    )


def print_welcome(stream: TextIO | None = None, width: int | None = None) -> None:
    """Print the welcome block for a human-facing interactive setup."""
    stream = stream or sys.stdout
    print(render_welcome(width=width), file=stream)
    print(file=stream)
