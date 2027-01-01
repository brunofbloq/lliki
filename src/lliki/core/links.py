"""Wiki-link extraction and resolution shared by doctor and index checks."""
from __future__ import annotations

import re
from pathlib import Path

# A link has no ending, and a page can have any of these (see fsutil.is_markdown).
ENDINGS = (".md", ".MD", ".Md", ".mD")
WIKI_LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_FENCED_CODE = re.compile(r"^(`{3,}|~{3,}).*?\n.*?\n\1[ \t]*$\n?", re.DOTALL | re.MULTILINE)


def visible_text(text: str) -> str:
    """Text with HTML comments, fenced code blocks, and inline code spans
    removed; example links in comments or code are not real references."""
    stripped = _FENCED_CODE.sub("", _HTML_COMMENT.sub("", text))
    return re.sub(r"`[^`\n]*`", "", stripped)


def linked_targets(text: str) -> set:
    return {match.group(1).split("#", 1)[0] for match in WIKI_LINK.finditer(visible_text(text))}


def resolve_wiki_link(root: Path, source: Path, target: str) -> bool:
    target = target.strip()
    if not target:
        return True
    candidates = []
    if target.startswith("wiki/"):
        candidates += [root / f"{target}{ending}" for ending in ENDINGS]
        candidates.append(root / target)
    else:
        candidates += [source.parent / f"{target}{ending}" for ending in ENDINGS]
        candidates.append(source.parent / target)
        candidates += [root / "wiki" / f"{target}{ending}" for ending in ENDINGS]
        candidates.append(root / "wiki" / target)
    return any(candidate.exists() for candidate in candidates)
