"""The recorder that ``lliki task verify run`` loads into Python test processes.

:func:`source` returns the text of a ``sitecustomize.py``. It is written to a
temporary directory placed first on ``PYTHONPATH`` for the checked command only,
so Python loads it at start-up in that process and in every Python process that
inherits the environment. It installs an audit hook (``sys.addaudithook``) that
appends the path of each repository file the process opens to a report file, and
the name of each child process it cannot see into. It never reads, changes or
blocks anything, then loads the project's own ``sitecustomize``, if any.

The text must run on Python 3.8 and later without importing lliki. Without
``addaudithook`` it does nothing, and the caller watches every file instead.
"""
from __future__ import annotations

from typing import Sequence

_SOURCE = r'''
import os, sys

_DIR = {directory!r}
_ROOTS = {roots!r}


def _install():
    import json

    add = getattr(sys, "addaudithook", None)
    if add is None:
        return
    seen = set()
    busy = []
    skip = os.sep + ".git" + os.sep
    report_dir = os.path.join(_DIR, "reports")

    def emit(kind, value):
        if (kind, value) in seen or busy:
            return
        seen.add((kind, value))
        busy.append(1)
        try:
            pid = os.getpid()
            line = json.dumps([kind, value, pid, os.getppid()]) + "\n"
            fd = os.open(os.path.join(report_dir, str(pid)), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(fd, line.encode("utf-8", "surrogatepass"))
            finally:
                os.close(fd)
        finally:
            busy.pop()

    def opened(path, mode, flags):
        if isinstance(path, int):
            return
        path = os.path.normcase(os.path.abspath(os.fsdecode(path)))
        prefix = getattr(sys, "pycache_prefix", None)
        if prefix and path.endswith(".pyc") and path.startswith(os.path.normcase(os.path.abspath(prefix)) + os.sep):
            # PYTHONPYCACHEPREFIX keeps the cache of /repo/src/x.py in PREFIX/repo/src/.
            if os.name == "nt":  # the drive is not part of that path
                emit("c", "python with a cache directory")
                return
            folder, name = os.path.split(path[len(os.path.abspath(prefix)):])
            path = os.path.join(folder, name.split(".", 1)[0] + ".py")
            mode = "r"
        if not path.startswith(_ROOTS) or skip in path:
            return
        flags = flags or 0
        if isinstance(mode, str):
            write = any(c in mode for c in "wax+")
            both = "+" in mode and not any(c in mode for c in "wx")
        else:
            write = bool(flags & (os.O_WRONLY | os.O_RDWR))
            both = bool(flags & os.O_RDWR) and not flags & (os.O_TRUNC | os.O_EXCL)
        if path.endswith(".pyc") and not write:
            # Python skips the source when its cache is current: watch the source.
            folder, name = os.path.split(path)
            if os.path.basename(folder) == "__pycache__":
                path = os.path.join(os.path.dirname(folder), name.split(".", 1)[0] + ".py")
        if both:  # opened to update: what it held before can be read
            emit("r", path)
        emit("w" if write else "r", path)

    def child(executable, argv, env):
        if isinstance(argv, (str, bytes)):
            argv = [argv]
        argv = [os.fsdecode(a) for a in argv or []]
        name = os.path.basename(os.fsdecode(executable or (argv[0] if argv else "?"))).lower()
        if name.endswith(".exe"):
            name = name[:-4]
        if name.startswith(("python", "pypy")):
            isolated = False
            for arg in argv[1:]:
                if not arg.startswith("-") or arg in ("-", "-m", "-c"):
                    break
                if not arg.startswith("--") and any(c in arg for c in "IES"):
                    isolated = True
            value = (os.environ if env is None else env).get("PYTHONPATH") or ""
            if not isolated and _DIR in value.split(os.pathsep):
                return
        emit("c", name)

    def hook(event, args):
        if busy:
            return
        try:
            if event == "open":
                opened(*args[:3])
            elif event == "subprocess.Popen":
                child(args[0], args[1], args[3])
            elif event in ("os.posix_spawn", "os.exec"):
                child(args[0], args[1], None if event == "os.exec" and len(args) < 3 else args[2])
            elif event == "os.spawn":
                child(args[1], args[2], args[3])
            elif event in ("os.system", "os.startfile"):
                emit("c", "shell")
        except Exception:
            try:
                emit("c", "unreadable event " + event)
            except Exception:
                pass

    emit("p", sys.executable or "")
    add(hook)


try:
    _install()
except Exception:
    pass

# Hand over to the project's own sitecustomize, as if this file were not here.
sys.path[:] = [p for p in sys.path if p != _DIR]
_this = sys.modules.pop("sitecustomize", None)
try:
    import sitecustomize  # noqa: F401
except ImportError as _error:
    if _error.name != "sitecustomize":
        raise
    if _this is not None:  # Python reports an error when the module it is loading is gone
        sys.modules["sitecustomize"] = _this
'''


def source(directory: str, roots: Sequence[str]) -> str:
    """The recorder for one run. ``roots`` are normalised path prefixes ending in a separator."""
    return _SOURCE.replace("{directory!r}", repr(directory)).replace("{roots!r}", repr(tuple(roots)))
