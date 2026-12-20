"""lliki package."""

from ._version import get_version

# The only version declaration is `version` in pyproject.toml (DEC-041); it is
# read from the installed distribution metadata, or from the source checkout.
__version__ = get_version()

# Extension contract version (EXTENSIONS.md): "MAJOR.MINOR", independent of the
# package version. JSON_SCHEMA_VERSION is the `schema_version` shared by the
# documented machine-readable outputs; it only changes on a breaking change.
EXTENSION_CONTRACT_VERSION = "0.9"
JSON_SCHEMA_VERSION = 1
