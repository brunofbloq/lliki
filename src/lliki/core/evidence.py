"""Task evidence references (placeholder replaced in the evidence step)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional


def list_evidence(root: Path, record, *, include_private: bool = False) -> Dict[str, Any]:
    return {"references": [], "private_omitted": 0, "warnings": []}


def read_text_for_context(root: Path, relative: str, limit: int) -> Optional[str]:
    return None
