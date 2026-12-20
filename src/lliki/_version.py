"""Single source of the lliki version (BF01, DEC-041).

``pyproject.toml`` declares the version once. At runtime it is read, in this
order, so every interface (``lliki.__version__``, ``lliki version``,
``lliki --version``, the init banner) reports the same value:

1. the installed distribution metadata, when that distribution really provides
   this very package (a wheel/sdist install, never a stale copy elsewhere);
2. ``pyproject.toml`` of the source checkout this package was loaded from
   (editable installs and ``PYTHONPATH=src`` runs, whose recorded metadata can
   be older than the code);
3. any installed ``lliki`` distribution;
4. ``0+unknown`` (never raises).

No version number is written anywhere else in the code.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

DISTRIBUTION = "lliki"
UNKNOWN_VERSION = "0+unknown"

_PACKAGE_DIR = Path(__file__).resolve().parent
_VERSION_LINE = re.compile(r"""^version\s*=\s*["']([^"']+)["']""")
_NAME_LINE = re.compile(r"""^name\s*=\s*["']([^"']+)["']""")


def _distribution():
    try:
        from importlib import metadata

        return metadata.distribution(DISTRIBUTION)
    except Exception:  # PackageNotFoundError, broken metadata, no importlib.metadata
        return None


def _owns_this_package(dist) -> bool:
    """True when ``dist`` lists this package's ``__init__.py`` at this very
    location. Editable installs and an unrelated copy elsewhere do not."""
    here = _PACKAGE_DIR / "__init__.py"
    try:
        for entry in dist.files or ():
            if entry.parts[-2:] != (DISTRIBUTION, "__init__.py"):
                continue
            if Path(dist.locate_file(entry)).resolve() == here:
                return True
    except Exception:
        return False
    return False


def read_pyproject_version(path: Path) -> Optional[str]:
    """``[project] version`` of ``path`` for a ``lliki`` project, else ``None``.
    Python 3.9 has no ``tomllib``, so the one needed key is read line by line."""
    try:
        text = path.read_text(encoding="utf-8-sig")  # tolerate a BOM (LL-007)
    except (OSError, UnicodeDecodeError):
        return None
    in_project = False
    name = version = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_project = stripped == "[project]"
            continue
        if not in_project:
            continue
        if (match := _NAME_LINE.match(stripped)) and name is None:
            name = match.group(1)
        elif (match := _VERSION_LINE.match(stripped)) and version is None:
            version = match.group(1)
    return version if name == DISTRIBUTION else None


def _source_checkout_version() -> Optional[str]:
    """Version from ``<repo>/pyproject.toml`` when this package is ``<repo>/src/lliki``."""
    src = _PACKAGE_DIR.parent
    if src.name != "src":
        return None
    return read_pyproject_version(src.parent / "pyproject.toml")


def get_version() -> str:
    dist = _distribution()
    if dist is not None and _owns_this_package(dist):
        try:
            return str(dist.version)
        except Exception:
            pass
    from_source = _source_checkout_version()
    if from_source:
        return from_source
    if dist is not None:
        try:
            return str(dist.version)
        except Exception:
            pass
    return UNKNOWN_VERSION
