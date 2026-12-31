"""The recorder that ``lliki task verify run`` loads into Python test processes.

:func:`source` returns the text of a ``sitecustomize.py``. It is written to a
temporary directory placed first on ``PYTHONPATH`` for the checked command only,
so Python loads it at start-up in that process and in every Python process that
inherits the environment. It installs an audit hook (``sys.addaudithook``) that
appends the path of each repository file the process opens to a report file, the
name of each child process it cannot see into, and the name of each compiled
module that can open files without Python's ``open`` (DEC-063). It never reads,
changes or blocks anything, except that standard output is written line by line when it
goes to the same file as standard error. Then it loads the project's own ``sitecustomize``, if any.

The text must run on Python 3.8 and later without importing lliki. Without
``addaudithook`` it does nothing, and the caller watches every file instead.
"""
from __future__ import annotations

from typing import Sequence

_SOURCE = r'''
import os, sys

_DIR = {directory!r}
_ROOTS = {roots!r}
_DATA_ONLY = {data_only!r}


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

    here = os.path.realpath(os.path.dirname(os.__file__))
    own = tuple(os.path.normcase(folder) + os.sep for folder in (
        here, os.path.join(os.path.realpath(sys.base_prefix), "DLLs")))
    packages = tuple(os.path.normcase(os.path.join(here, name)) + os.sep for name in ("site-packages", "dist-packages"))

    def compiled(name, path):
        """A module in machine code: Python reports that it loads, not which files it opens."""
        if not path or not path.endswith((".so", ".pyd", ".dylib")):
            return
        full = os.path.normcase(os.path.realpath(path))
        if full.startswith(own) and not full.startswith(packages):
            if name in ("_dbm", "_gdbm"):
                emit("x", name)
            return
        package = name.split(".", 1)[0]
        if package not in _DATA_ONLY and not name.endswith("__mypyc"):  # mypyc code opens files through Python
            emit("x", package)

    def library(name):
        if isinstance(name, (str, bytes)) and name:
            name = os.path.basename(os.fsdecode(name)).lower()
            if not name.startswith(("libc.", "libsystem", "kernel32", "user32", "msvcrt", "ntdll", "advapi32", "shell32", "ole32")):
                emit("x", name)

    def database(path):
        path = os.fsdecode(path)
        if path.startswith("file:"):
            from urllib.parse import unquote, urlsplit

            parts = urlsplit(path)
            path = "" if "mode=memory" in parts.query else unquote(parts.path)
            if os.name == "nt" and path[2:3] == ":":  # /C:/data.db
                path = path[1:]
        if path and path != ":memory:":
            for name in (path, path + "-wal"):  # recent rows can still be in the -wal file
                name = os.path.normcase(os.path.abspath(name))
                if name.startswith(_ROOTS) and skip not in name:
                    emit("d", name)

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
            elif event == "import":
                compiled(args[0], args[1])
            elif event == "sqlite3.connect":
                database(args[0])
            elif event == "ctypes.dlopen":
                library(args[0])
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
    for name, module in list(sys.modules.items()):  # loaded before this file, for example by a .pth file
        compiled(name, getattr(getattr(module, "__spec__", None), "origin", None))


def _keep_order():
    """Python holds back what it prints to a file, so text that a test prints would land after
    the final test summary. Only where both streams are lliki's own output file."""
    import stat

    out, err = os.fstat(sys.stdout.fileno()), os.fstat(sys.stderr.fileno())
    if stat.S_ISREG(out.st_mode) and os.path.samestat(out, err):
        sys.stdout.reconfigure(line_buffering=True)


for _step in (_install, _keep_order):
    try:
        _step()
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


# Compiled modules that work on data they are given and take no file path, or (numpy,
# pandas) open files through Python. Checked on Linux builds: except for numpy,
# pandas and pydantic_core, none of them imports a function that opens a file.
DATA_ONLY = (
    "charset_normalizer", "coverage", "frozenlist", "greenlet", "markupsafe", "msgpack", "multidict", "numpy", "orjson", "pandas",
    "propcache", "pydantic_core", "regex", "ujson", "wrapt", "yaml", "yarl",
)


def source(directory: str, roots: Sequence[str]) -> str:
    """The recorder for one run. ``roots`` are normalised path prefixes ending in a separator."""
    values = {"{directory!r}": directory, "{roots!r}": tuple(roots), "{data_only!r}": DATA_ONLY}
    text = _SOURCE
    for name, value in values.items():
        text = text.replace(name, repr(value))
    return text
