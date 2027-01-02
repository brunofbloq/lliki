"""Keep the tests away from the caller's Git repository and configuration.

Running this file changes the environment of the process, which every ``git`` and
``lliki`` the tests start inherits. A Git hook sets ``GIT_DIR``: without this, a
fixture command such as ``git -C <temp> commit`` acts on the caller's repository.

Every Python file below ``tests/`` runs it before it loads anything else from here::

    runpy.run_path(str(Path(__file__).with_name("isolation.py")))

By path and not with ``import``, because an unrelated ``isolation`` module on
``PYTHONPATH`` could win the import, and then nothing would be isolated. It works the
same for discovery, ``tests.test_x``, one file run alone and the benchmarks, and may
run many times in one process. ``test_isolation.py`` checks that no file forgets it.
"""
from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Everything else that starts with GIT_ is dropped: a list of the harmful names
# would miss new ones. These two only say where Git is and where a search stops.
KEEP = ("GIT_EXEC_PATH", "GIT_CEILING_DIRECTORIES")
HOME_PREFIX = "lliki-test-home-"
TESTS = os.path.dirname(os.path.abspath(__file__))


def clean_environment() -> None:
    """Own Git, home, config and lliki state for every run, and none of the caller's LLIKI_*."""
    for name in list(os.environ):
        upper = name.upper()
        if (upper.startswith("GIT_") and upper not in KEEP) or upper.startswith("LLIKI_"):
            del os.environ[name]
    for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                 "APPDATA", "LOCALAPPDATA"):  # would win over HOME
        os.environ.pop(name, None)
    home = os.environ.get("HOME", "")
    if not (os.path.basename(home).startswith(HOME_PREFIX) and os.path.isdir(home)):
        home = tempfile.mkdtemp(prefix=HOME_PREFIX)
        atexit.register(shutil.rmtree, home, ignore_errors=True)
    folders = {
        "XDG_CONFIG_HOME": os.path.join(home, ".config"),
        "XDG_CACHE_HOME": os.path.join(home, ".cache"),
        "APPDATA": os.path.join(home, "AppData", "Roaming"),
        "LOCALAPPDATA": os.path.join(home, "AppData", "Local"),
        "LLIKI_HOME": os.path.join(home, "lliki-home"),
    }
    for folder in folders.values():
        os.makedirs(folder, exist_ok=True)
    os.environ.update(HOME=home, USERPROFILE=home, **folders,
                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)


def use_own_helpers() -> None:
    """``import wp03_support`` and the like find the file in this folder, or stop."""
    if sys.path[:1] != [TESTS]:
        sys.path.insert(0, TESTS)
    for path in Path(TESTS).glob("*.py"):
        loaded = sys.modules.get(path.stem)
        if loaded is None or path.stem == "isolation":  # never imported by name
            continue
        origin = getattr(loaded, "__file__", None)
        if not origin or Path(origin).resolve() != path.resolve():
            raise ImportError(f"another module named {path.stem} is already loaded from {origin}; "
                              "the tests need their own: check PYTHONPATH")


clean_environment()
use_own_helpers()
