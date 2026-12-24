"""lliki package."""

from __future__ import annotations

from ._version import get_version

# The only version declaration is `version` in pyproject.toml (DEC-041); it is
# read from the installed distribution metadata, or from the source checkout.
# Resolved on first access (P2-13) so commands that never print the version do
# not pay the importlib.metadata import cost at startup.

# Extension contract version (EXTENSIONS.md): "MAJOR.MINOR", independent of the
# package version. JSON_SCHEMA_VERSION is the `schema_version` shared by the
# documented machine-readable outputs; it only changes on a breaking change.
EXTENSION_CONTRACT_VERSION = "1.0"
JSON_SCHEMA_VERSION = 1


def __getattr__(name: str) -> str:
    if name == "__version__":
        value = get_version()
        globals()["__version__"] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | {"__version__"})
