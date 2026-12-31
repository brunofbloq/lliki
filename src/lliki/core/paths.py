from __future__ import annotations

from pathlib import Path
from typing import List

SCRATCHPAD_RELATIVE_PATH = "wiki/tasks/scratchpad.md"
LEGACY_SCRATCHPAD_RELATIVE_PATH = "wiki/scratchpad.md"
WIKI_INDEX_RELATIVE_PATH = "wiki/wiki-index.md"
LEGACY_WIKI_INDEX_RELATIVE_PATH = "wiki/index.md"
TASKS_INDEX_RELATIVE_PATH = "wiki/tasks/tasks-index.md"
LEGACY_RESUME_RELATIVE_PATH = "wiki/tasks/resume.md"
LEGACY_DASHBOARD_RELATIVE_PATH = "wiki/tasks/dashboard.md"
DOCS_INDEX_RELATIVE_PATH = "wiki/docs/docs-index.md"
LEGACY_DOCS_INDEX_RELATIVE_PATH = "wiki/docs/README.md"
EXPLORATORY_INDEX_RELATIVE_PATH = "wiki/exploratory/exploratory-index.md"
LEGACY_EXPLORATORY_INDEX_RELATIVE_PATH = "wiki/exploratory/index.md"
NOTES_INDEX_RELATIVE_PATH = "wiki/notes/notes-index.md"
RAW_RELATIVE_PATH = "wiki/raw"
# Local-only directories every wiki gets (DEC-040); a template pack without a
# ``private_directories`` key falls back to these.
DEFAULT_PRIVATE_DIRECTORIES = (RAW_RELATIVE_PATH,)

# Legacy path -> current replacement path (doctor WIKI004, migrations).
LEGACY_PATHS = {
    LEGACY_WIKI_INDEX_RELATIVE_PATH: WIKI_INDEX_RELATIVE_PATH,
    LEGACY_DASHBOARD_RELATIVE_PATH: TASKS_INDEX_RELATIVE_PATH,
    LEGACY_RESUME_RELATIVE_PATH: TASKS_INDEX_RELATIVE_PATH,
    LEGACY_DOCS_INDEX_RELATIVE_PATH: DOCS_INDEX_RELATIVE_PATH,
    LEGACY_EXPLORATORY_INDEX_RELATIVE_PATH: EXPLORATORY_INDEX_RELATIVE_PATH,
}


def missing_wiki_warnings(root: Path, folder: str = "wiki") -> List[str]:
    """One warning when ``folder`` does not exist, so an empty result is not read as "nothing recorded"."""
    if (root / folder).is_dir():
        return []
    missing = folder if (root / "wiki").is_dir() else "wiki"
    fix = "update" if missing != "wiki" else "init"
    return [
        f"no {missing} folder found here, so nothing was read; an empty result does not mean that nothing "
        f"is recorded. Run `lliki {fix}`, or use --root for another repository."
    ]


def scratchpad_path(root: Path) -> Path:
    return root / SCRATCHPAD_RELATIVE_PATH


def legacy_scratchpad_path(root: Path) -> Path:
    return root / LEGACY_SCRATCHPAD_RELATIVE_PATH


def index_name_for(folder: Path) -> str:
    return f"{folder.name}-index.md"


def index_path_for(folder: Path) -> Path:
    return folder / index_name_for(folder)
