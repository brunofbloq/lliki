"""Shared Markdown document-creation engine (notes, tasks, exploratory).

This module owns input capture (inline, file, stdin, terminal), title
resolution, filename generation, rendering, privacy and indexing policy.
Everything is deterministic and offline; templates are data, never code.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional, TextIO

MAX_INPUT_BYTES = 2 * 1024 * 1024


def _decode(data: bytes, label: str) -> str:
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError(f"{label} is larger than {MAX_INPUT_BYTES // (1024 * 1024)} MiB; refusing to capture it")
    try:
        text = data.decode("utf-8-sig")  # a BOM is dropped (LL-007)
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} is not valid UTF-8 text ({exc.reason})") from exc
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_file_text(path: str) -> str:
    source = Path(path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")
    return _decode(source.read_bytes(), str(source))


def read_stdin_text(stream: Optional[TextIO] = None) -> str:
    """Whole stdin as UTF-8. Reads the byte buffer so a legacy console code
    page (for example cp1252 on Windows pipes) never mangles the content."""
    stream = stream or sys.stdin
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        return _decode(buffer.read(MAX_INPUT_BYTES + 1), "stdin")
    return _decode(stream.read().encode("utf-8"), "stdin")


def read_tty_text(prompt: str, stream: Optional[TextIO] = None) -> str:
    """Multiline terminal input until end-of-input. The prompt goes to stderr
    so stdout stays machine-readable."""
    print(prompt, file=sys.stderr, flush=True)
    stream = stream or sys.stdin
    return _decode(stream.read().encode("utf-8"), "terminal input")
