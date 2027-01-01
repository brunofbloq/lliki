"""Low-level, byte-preserving append to the end of a Markdown document.

Shared by ``lliki append`` and ``lliki notes append``. It never rewrites
existing content: the new block is added after the last byte of the file with
the separator needed for exactly one blank line (in the file's own newline
style), and only an ``updated`` front-matter key that is already present is
touched.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Optional

from . import frontmatter, patching
from .gitinfo import git_info, run_git
from .patching import append_block


class AppendRefused(ValueError):
    """The document cannot be appended to safely; nothing was changed."""


def refuse_private(content: str, target: str, label: str, path: Optional[Path] = None) -> None:
    """Refuse ``content`` whose own front matter says private, unless the text ``target`` is private too
    and Git confirms that it ignores the file ``path``. Without any ``.git`` entry at or above the file the
    flag decides. Other text starts no Git process."""
    if not frontmatter.is_private(content):
        return
    reason = f"{label} is shared"
    if frontmatter.is_private(target):
        if path is None:
            return
        folder = path.parent.resolve()
        # A .git entry counts also when Git cannot use it or cannot run: no answer is not "outside Git".
        if not any(os.path.lexists(parent / ".git") for parent in (folder, *folder.parents)) and git_info(folder) is None:
            return
        # Git reports a tracked file as not ignored, also when a pattern matches it.
        ignored = run_git(path.parent, "check-ignore", "-q", "--", f"./{path.name}")
        if ignored is not None and ignored.returncode == 0:
            return
        if ignored is None or ignored.returncode != 1:
            reason = f"Git could not confirm that {label} is ignored"
        else:
            tracked = run_git(path.parent, "--literal-pathspecs", "ls-files", "--error-unmatch", "--", path.name)
            known = tracked is not None and tracked.returncode == 0
            reason = f"{label} is {'tracked' if known else 'not ignored'} by Git"
    raise AppendRefused(
        f"Nothing was written: the text has a `private` key that is not false in its front matter, but "
        f"{reason}. Remove that front matter to share the text on purpose"
    )


def check_regions(text: str, label: str = "the file") -> None:
    """Refuse a document with damaged ``lliki:managed``/``lliki:generated`` markers (:func:`patching.regions`), so that
    new text never lands inside a region. After a region that is closed it may."""
    try:
        patching.check(text, label)
    except patching.DamagedMarkers as exc:
        raise AppendRefused(str(exc)) from None


def touch_updated(text: str, today: date) -> str:
    """Set ``updated: "YYYY-MM-DD"`` in the front matter, only when the document
    already has an ``updated`` key. Anything the line-based editor cannot round-trip
    safely is left untouched."""
    if "updated" not in frontmatter.parse(text):
        return text
    try:
        return frontmatter.update(text, {"updated": frontmatter.quote(today.isoformat())})
    except frontmatter.FrontMatterError:
        return text


def append_to_text(existing: str, block: str, today: date) -> str:
    """``existing`` plus ``block`` after exactly one blank line, byte for byte;
    ``updated`` refreshed when present. Raises ``ValueError`` when the file ends
    inside an unclosed code fence."""
    return touch_updated(append_block(existing, block), today)


def heading_line(heading: str, level: int = 2) -> str:
    text = (heading or "").strip()
    if not text or "\n" in text or "\r" in text:
        raise ValueError("--heading must be a single non-empty line")
    if not 2 <= level <= 6:
        raise ValueError("--level must be between 2 and 6")
    return f"{'#' * level} {text}"
