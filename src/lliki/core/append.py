from __future__ import annotations

from pathlib import Path

from .fsutil import atomic_write, file_lock, safe_join, read_text_exact

TARGETS = {
    "decision": "wiki/decisions.md",
    "lesson": "wiki/lessons_learned.md",
}


def append_entry(root: Path, kind: str, content: str) -> str:
    if kind not in TARGETS:
        raise ValueError(f"Unsupported append kind: {kind}")
    target = safe_join(root, TARGETS[kind], label="append target")
    if not target.exists():
        raise FileNotFoundError(f"Missing target file: {TARGETS[kind]}")
    content = content.strip()
    if not content.startswith("## "):
        raise ValueError("Entry must begin with a level-2 Markdown heading ('## ')")
    # Read-modify-write under a lock so concurrent appends are never lost.
    with file_lock(target):
        existing = read_text_exact(target).rstrip()
        atomic_write(target, f"{existing}\n\n{content}\n")
    return TARGETS[kind]
