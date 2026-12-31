"""Keep the tests away from the caller's Git repository and configuration.

Importing this module changes the environment of the process, which every ``git``
and ``lliki`` the tests start inherits. A Git hook sets ``GIT_DIR``: without this,
a fixture command such as ``git -C <temp> commit`` acts on the caller's repository.
Every test and benchmark file imports it (``test_isolation.py`` checks that), so it
also works for one file run alone.
"""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile

# Everything else that starts with GIT_ is dropped: a list of the harmful names
# would miss new ones. These two only say where Git is and where a search stops.
KEEP = ("GIT_EXEC_PATH", "GIT_CEILING_DIRECTORIES")


def isolate() -> None:
    for name in list(os.environ):
        if name.upper().startswith("GIT_") and name.upper() not in KEEP:
            del os.environ[name]
    for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME"):  # would win over HOME
        os.environ.pop(name, None)
    home = tempfile.mkdtemp(prefix="lliki-test-home-")
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    os.environ.update(HOME=home, USERPROFILE=home,
                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)


isolate()
