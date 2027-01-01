"""Safe filesystem primitives shared by every lliki write path.

Provides: path containment checks, atomic single-file writes (unique temp file
in the destination directory, optional exclusive creation), a bounded advisory
lock, and a no-clobber move.

Limitations (deliberate): writes are atomic per file only. There is no
multi-file transaction and no power-failure durability guarantee beyond a
best-effort ``fsync`` of the temporary file before replacement. Locks are
advisory and only coordinate cooperating lliki processes.
"""
from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import secrets
import socket
import stat
import tempfile
import time
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import BinaryIO, Iterator, List, Optional, Tuple, Union

TEMP_MARKER = "lliki"
# Strictly formatted temp name: .<original>.lliki-<pid>-<epoch>-<token>.tmp
TEMP_NAME = re.compile(r"^\.(?P<orig>.+)\.lliki-(?P<pid>\d+)-(?P<ts>\d+)-(?P<token>[0-9a-f]{16})\.tmp$")
LEGACY_TEMP_NAME = re.compile(r"^\..+\.lliki\.tmp$")
LOCK_SUFFIX = ".lliki.lock"
LOCK_TIMEOUT_SECONDS = 10.0
LOCK_STALE_SECONDS = 3600.0
LOCK_DENIED_GRACE_SECONDS = 2.0  # how long "access denied" with no visible lock is treated as transient


class PathSafetyError(ValueError):
    """A path escapes its authorized root or traverses a symlink."""


class NotRegularFile(OSError):
    """A file lliki has to read is a FIFO, a device, a socket or a folder.

    The text is made only when it is shown, because it can need Git: most readers
    skip the file and never show it."""

    def __init__(self, path: Path, mode: int) -> None:
        super().__init__(errno.EINVAL, "not a regular file")
        self.path = Path(path)
        self.kind = ("a FIFO" if stat.S_ISFIFO(mode) else "a folder" if stat.S_ISDIR(mode)
                     else "a socket" if stat.S_ISSOCK(mode) else "a device")
        self.advice = (f"not a regular file but {self.kind}, so lliki does not read it; "
                       "move it aside or delete it, then run the command again")
        self._shown: Optional[Path] = None

    @property
    def shown(self) -> Path:
        """The path, with ``*`` for the part of the name that may be private."""
        if self._shown is None:
            self._shown = self.path.with_name(_shareable_name(self.path))
        return self._shown

    def __str__(self) -> str:
        return f"{_repository_path(self.shown)} is {self.advice}"


class LockTimeout(OSError):
    """A lock could not be acquired within the bounded timeout."""


# --------------------------------------------------------------------- paths

def _looks_absolute(value: str) -> bool:
    return (
        os.path.isabs(value)
        or PureWindowsPath(value).is_absolute()
        or PurePosixPath(value).is_absolute()
        or value.startswith(("\\", "/"))
        or bool(PureWindowsPath(value).drive)
    )


def safe_relative(relative: str, *, label: str = "path") -> PurePosixPath:
    """Validate a user/template-controlled *relative* path (no I/O)."""
    if not isinstance(relative, str) or not relative.strip() or "\x00" in relative:
        raise PathSafetyError(f"Invalid {label}: {relative!r}")
    if _looks_absolute(relative):
        raise PathSafetyError(f"Absolute {label} is not allowed: {relative!r}")
    parts = [part for part in re.split(r"[\\/]+", relative) if part not in {"", "."}]
    if not parts:
        raise PathSafetyError(f"Invalid {label}: {relative!r}")
    if ".." in parts:
        raise PathSafetyError(f"{label.capitalize()} escapes its root: {relative!r}")
    return PurePosixPath(*parts)


def check_no_symlink_components(root: Path, target: Path) -> None:
    """Raise when ``target`` (under ``root``) or any component between them is a
    symlink/junction, or resolves outside ``root``."""
    root_resolved = root.resolve()
    try:
        rel = target.relative_to(root)
    except ValueError:
        try:
            rel = target.resolve().relative_to(root_resolved)
            target = root / rel
        except ValueError:
            raise PathSafetyError(f"Path is outside the authorized root: {target}") from None
    current = root
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise PathSafetyError(f"Refusing to traverse symlink: {current}")
        if not os.path.lexists(current):
            break
    resolved = target.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        raise PathSafetyError(f"Path resolves outside the authorized root: {target}") from None


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _alias_anchors() -> Tuple[Path, ...]:
    """Locations whose path to the filesystem root may hold ordinary OS aliases."""
    values = [os.environ.get(name) for name in ("TMPDIR", "TMP", "TEMP")]
    try:
        values.append(tempfile.gettempdir())
    except (OSError, RuntimeError):
        pass
    try:
        values.append(str(Path.home()))
    except (OSError, RuntimeError):
        pass
    if os.name != "nt":
        # Well-known POSIX alias roots (macOS /tmp -> /private/tmp,
        # /var -> /private/var and /etc -> /private/etc).
        values.extend(("/tmp", "/var", "/etc"))
    anchors: list = []
    for value in values:
        if not value:
            continue
        try:
            anchors.append(Path(os.path.abspath(value)))
        except (OSError, RuntimeError):
            continue
    return tuple(anchors)


def _is_alias_ancestor(link: Path, anchors: Tuple[Path, ...]) -> bool:
    """True when ``link`` is an explicit anchor or one of its ancestors."""
    return any(_is_within(anchor, link) for anchor in anchors)


def resolve_alias_components(path: Path, *, boundary: Optional[Path] = None) -> Path:
    """Resolve ordinary OS/anchor alias ancestors of ``path`` and refuse all other links.

    An ordinary alias is a symlink/junction on the path to the user's home or
    temporary directory, or a well-known OS alias root such as macOS
    ``/tmp`` -> ``/private/tmp``, ``/var`` -> ``/private/var`` and
    ``/etc`` -> ``/private/etc``. Only link
    components that are explicit anchors or ancestors of an anchor are resolved.
    Every other symlink or junction component, including a sibling alias and any
    link component at or inside ``boundary``, raises :class:`PathSafetyError`.
    The final component is never followed and must not be a link.
    """
    path = Path(path)
    if not path.is_absolute():
        path = Path.cwd() / path
    if boundary is not None:
        try:
            boundary = boundary.resolve()
        except (OSError, RuntimeError):
            boundary = None
    anchors = _alias_anchors()
    parts = path.parts
    if not parts:
        return path
    current = Path(parts[0])
    lexical = Path(parts[0])
    for index, part in enumerate(parts[1:], start=1):
        candidate = current / part
        lexical = lexical / part
        if not is_link_like(candidate):
            current = candidate
            continue
        if index == len(parts) - 1:
            raise PathSafetyError(f"Refusing symlink or junction: {lexical}")
        if boundary is not None and _is_within(current, boundary):
            raise PathSafetyError(f"Refusing symlink or junction inside the repository: {lexical}")
        try:
            target = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            raise PathSafetyError(f"Cannot resolve symlink or junction: {lexical}") from None
        if not _is_alias_ancestor(lexical, anchors):
            raise PathSafetyError(f"Refusing symlink or junction outside an ordinary alias: {lexical}")
        current = target
    return current


def safe_join(root: Path, relative: str, *, label: str = "path") -> Path:
    """Join a relative path below ``root`` rejecting absolute paths, ``..`` and
    symlink traversal."""
    rel = safe_relative(relative, label=label)
    target = root.joinpath(*rel.parts)
    check_no_symlink_components(root, target)
    return target


def display_path(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()


# -------------------------------------------------------------------- writes

def _repository_path(path: Path) -> str:
    """``path`` relative to its repository, for a message that can be shared. The readers do not
    know the root, so it is the folder above ``wiki/``: the outermost one with an index, because
    ``wiki/`` can hold a folder of that name. Never the absolute path."""
    parts = path.parts
    found = [number for number, part in enumerate(parts[:-1]) if part == "wiki"]
    if found:
        start = next((n for n in found if os.path.isfile(Path(*parts[:n + 1], "wiki-index.md"))), found[-1])
        return PurePosixPath(*parts[start:]).as_posix()
    from .gitinfo import run_git

    prefix = run_git(path.parent, "rev-parse", "--show-prefix")
    if prefix is None or prefix.returncode != 0:
        return path.name
    return prefix.stdout.decode("utf-8", errors="replace").strip("\r\n") + path.name


_FIXED_NAMES = {"scratchpad.md", "resume.md", "dashboard.md", "known-issues.md", "index.md",
                "decisions.md", "lessons_learned.md", "wiki-rules.md"}


def _shareable_name(path: Path) -> str:
    """How a message names a file whose content, and so its ``private`` flag, cannot be read.
    A document name repeats the title. It is shown only when Git tracks the file with a text
    that is not private; otherwise only the task id and the folder are."""
    if "wiki" not in path.parts or path.name in _FIXED_NAMES or path.name.endswith("-index.md"):
        return path.name
    from .frontmatter import is_private
    from .gitinfo import run_git

    known = run_git(path.parent, "cat-file", "blob", f":./{path.name}")
    if known is not None and known.returncode == 0 and not is_private(known.stdout.decode("utf-8", errors="replace")):
        return path.name
    match = re.match(r"[A-Za-z]+-\d+(?![A-Za-z0-9])", path.name)
    return f"{match.group(0) if match else ''}*.md"


def open_regular(path: Path) -> BinaryIO:
    """Open ``path`` for reading, or raise :class:`NotRegularFile`. Never waits.

    Opening a FIFO waits for a writer, so the type is checked first, and the file is opened
    without waiting and checked again: it can be replaced between the two. Links are followed.
    Every read of the scratchpad or a task file goes through here, so an error that stops the
    command, such as a missing permission, names the file as :class:`NotRegularFile` does: the
    message can be shared, and the absolute path holds the name of the home folder."""
    try:
        return _open_regular(path)
    except (FileNotFoundError, NotADirectoryError, NotRegularFile):
        raise
    except OSError as exc:
        if exc.errno is None:
            raise
        raise OSError(exc.errno, exc.strerror, _repository_path(path.with_name(_shareable_name(path)))) from None


def _open_regular(path: Path) -> BinaryIO:
    mode = os.stat(path).st_mode
    if not stat.S_ISREG(mode):
        raise NotRegularFile(path, mode)
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(str(path), flags)
    try:
        mode = os.fstat(fd).st_mode
        if not stat.S_ISREG(mode):
            raise NotRegularFile(path, mode)
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def is_markdown(name: Union[str, Path]) -> bool:
    """Whether a file name or path ends like a Markdown file, in any case: ``.md``, ``.MD``, ``.Md``. The one
    test for every scan: a file that one scan finds and another does not can pass a check for private files."""
    return str(name).lower().endswith(".md")


def markdown_files(folder: Path) -> List[Path]:
    """What is named like a Markdown file directly in ``folder``, sorted. Empty without the folder."""
    return sorted(path for path in folder.glob("*") if is_markdown(path.name))


def read_regular_bytes(path: Path) -> bytes:
    """``Path.read_bytes`` through :func:`open_regular`."""
    with open_regular(path) as handle:
        return handle.read()


def read_regular_text(path: Path) -> str:
    """``Path.read_text(encoding="utf-8")`` through :func:`open_regular`, line ends translated."""
    return read_regular_bytes(path).decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def read_text_exact(path: Path) -> str:
    """Read UTF-8 text without newline translation (CRLF files stay CRLF) and
    with an actionable error for non-UTF-8 content."""
    try:
        return read_regular_bytes(path).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not valid UTF-8 text ({exc.reason}); refusing to modify it") from exc

def _temp_path(path: Path) -> Path:
    token = secrets.token_hex(8)
    return path.with_name(f".{path.name}.{TEMP_MARKER}-{os.getpid()}-{int(time.time())}-{token}.tmp")


def _encode(content: str) -> bytes:
    try:
        return content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Content cannot be encoded as UTF-8: {exc}") from exc


def atomic_write(path: Path, content: str, *, exclusive: bool = False) -> None:
    """Write text atomically (UTF-8). See :func:`atomic_write_bytes` for semantics."""
    atomic_write_bytes(path, _encode(content), exclusive=exclusive)


def refuse_damaged(path: Path, root: Optional[Path] = None) -> None:
    """Raise ``patching.DamagedMarkers`` when ``path`` is a Markdown file in which nobody can tell for certain where the
    sections of lliki are: no command changes any part of it then. :func:`atomic_write_bytes` asks here, so no writer can
    go around it."""
    if not is_markdown(path) or not path.is_file():
        return
    from .patching import check

    text = read_regular_bytes(path).decode("utf-8", errors="replace")
    root = root or next((parent for parent in path.parents if (parent / "wiki").is_dir()), path.parent)
    check(text, path.relative_to(root).as_posix() if root in path.parents else path.name)


def atomic_write_bytes(path: Path, data: bytes, *, exclusive: bool = False) -> None:
    """Write ``content`` (UTF-8, ``\\n`` line endings left untouched) atomically.

    * A uniquely named temp file is created in the destination directory, so
      the final rename stays on one filesystem.
    * The original destination is untouched until replacement; on any failure
      the temp file is removed and the original is preserved.
    * Existing permission bits are preserved when replacing.
    * ``exclusive=True`` creates a new file and raises ``FileExistsError``
      instead of overwriting (no race with concurrent creators).
    * Writing through a symlink destination is refused, and so is a Markdown file with damaged markers.
    """
    if path.is_symlink():
        raise PathSafetyError(f"Refusing to write through symlink: {path}")
    if path.exists() and not path.is_file():
        raise IsADirectoryError(f"Destination is not a regular file: {path}")
    if exclusive and os.path.lexists(path):
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    refuse_damaged(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode: Optional[int] = None
    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
    tmp = _temp_path(path)
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass  # best effort; not all filesystems support fsync
        if mode is not None:
            try:
                os.chmod(tmp, mode)
            except OSError:
                pass
        if exclusive:
            _publish_exclusive(tmp, path)
        else:
            _replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _replace(tmp: Path, path: Path) -> None:
    """os.replace, retrying briefly on Windows sharing violations (another
    process/thread momentarily holding the destination open for reading)."""
    attempts = 40 if os.name == "nt" else 1
    for attempt in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.025)


def is_link_like(path: Path) -> bool:
    """True for symlinks and (Python 3.12+) Windows junctions."""
    isjunction = getattr(os.path, "isjunction", None)
    return path.is_symlink() or bool(isjunction and isjunction(path))


def _publish_exclusive(tmp: Path, path: Path) -> None:
    """Atomically move ``tmp`` to ``path`` only if ``path`` does not exist."""
    try:
        os.link(tmp, path)
    except FileExistsError:
        raise FileExistsError(f"Refusing to overwrite existing file: {path}") from None
    except OSError:
        # Hard links unsupported (e.g. some filesystems): fall back to O_EXCL create.
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            with os.fdopen(fd, "wb") as out, open(tmp, "rb") as src:
                out.write(src.read())
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(path)
            raise
    os.unlink(tmp)


def copy_file_exclusive(source: Path, destination: Path) -> str:
    """Copy ``source`` to a new ``destination`` byte for byte, streaming, and
    return the SHA-256 of the bytes read. Never overwrites (``FileExistsError``),
    never writes through a symlink, and publishes the file atomically: a failure
    leaves no partial destination. The source is only opened for reading; its
    modification time is carried over to the copy (best effort)."""
    if os.path.lexists(destination):
        raise FileExistsError(f"Refusing to overwrite existing file: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    tmp = _temp_path(destination)
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(fd, "wb") as out, open(source, "rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(chunk)
                out.write(chunk)
            out.flush()
            try:
                os.fsync(out.fileno())
            except OSError:
                pass
        with contextlib.suppress(OSError):
            info = os.stat(source)
            os.utime(tmp, ns=(info.st_atime_ns, info.st_mtime_ns))
        _publish_exclusive(tmp, destination)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return digest.hexdigest()


def move_no_clobber(source: Path, destination: Path) -> None:
    """Move a file without ever overwriting ``destination``."""
    if os.path.lexists(destination):
        raise FileExistsError(f"Refusing to overwrite existing file: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except FileExistsError:
        raise FileExistsError(f"Refusing to overwrite existing file: {destination}") from None
    except OSError:
        if os.path.lexists(destination):
            raise FileExistsError(f"Refusing to overwrite existing file: {destination}") from None
        os.rename(source, destination)
        return
    os.unlink(source)


def unique_sibling(path: Path) -> Path:
    """First non-existing ``name``, ``name.1``, ``name.2`` ... next to ``path``."""
    candidate = path
    counter = 0
    while os.path.lexists(candidate):
        counter += 1
        candidate = path.with_name(f"{path.name}.{counter}")
    return candidate


# --------------------------------------------------------------------- locks

def lock_path_for(path: Path) -> Path:
    return path.with_name(f".{path.name}{LOCK_SUFFIX}")


@contextlib.contextmanager
def file_lock(
    target: Path,
    *,
    timeout: float = LOCK_TIMEOUT_SECONDS,
    stale_after: float = LOCK_STALE_SECONDS,
    poll: float = 0.05,
) -> Iterator[Path]:
    """Bounded advisory lock keyed on ``target`` (works on every platform).

    The lock is an exclusively created sibling file carrying owner metadata.
    Waiting is bounded by ``timeout`` (``LockTimeout`` afterwards). A lock that is
    older than ``stale_after`` seconds is treated as abandoned and
    broken once - but only when its owner PID is proven not running (see
    ``inspect_lock``). The lock is always released, including on exceptions.
    """
    lock = lock_path_for(target)
    lock.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(8)
    payload = json.dumps({
        "owner": "lliki",
        "pid": os.getpid(),
        "host": _hostname(),
        "created": time.time(),
        "token": token,
    })
    deadline = time.monotonic() + timeout
    denied_since: Optional[float] = None
    while True:
        try:
            fd = os.open(str(lock), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            if _break_if_stale(lock, stale_after):
                continue
            if time.monotonic() >= deadline:
                raise LockTimeout(f"Timed out after {timeout:g}s waiting for lock: {lock.name} (another lliki operation may be running)") from None
            time.sleep(poll)
            continue
        except PermissionError as exc:
            # On Windows, creating a lock that another process holds open or has
            # just deleted (delete-pending) fails with "access denied" rather
            # than FileExistsError. That is contention, not failure: keep waiting
            # within the same bounded timeout. Nothing is ever acquired here.
            if os.path.lexists(lock):
                if _break_if_stale(lock, stale_after):
                    continue
                if time.monotonic() >= deadline:
                    raise LockTimeout(f"Timed out after {timeout:g}s waiting for lock: {lock.name} (another lliki operation may be running)") from None
            else:
                # No lock visible: transient only briefly; a persistent denial is a
                # genuine permission problem and is reported as such.
                if denied_since is None:
                    denied_since = time.monotonic()
                if time.monotonic() - denied_since >= LOCK_DENIED_GRACE_SECONDS or time.monotonic() >= deadline:
                    raise exc
            time.sleep(poll)
            continue
        _write_lock_owner(fd, lock, payload, token)
        break
    try:
        yield lock
    finally:
        _release_lock(lock, token)


def _release_lock(lock: Path, token: str) -> None:
    """Remove the lock if it is still ours; retry briefly on transient sharing
    violations (Windows) so a release is never silently skipped."""
    for _ in range(40):
        try:
            current = json.loads(lock.read_text(encoding="utf-8"))
            if current.get("token") != token:
                return
            os.unlink(lock)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            time.sleep(0.025)
        except (OSError, ValueError, AttributeError):
            return


def _hostname() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return ""


def _write_lock_owner(fd: int, lock: Path, payload: str, token: str) -> None:
    """Write owner metadata into a lock this caller just created.

    On any failure (including interrupts) the lock is removed again, but only
    if it is still the file this caller created - never another process's lock.
    """
    identity = None
    handle = None
    try:
        info = os.fstat(fd)
        identity = (info.st_dev, info.st_ino)
        handle = os.fdopen(fd, "w", encoding="utf-8")
    except BaseException:
        if handle is None:
            with contextlib.suppress(OSError):
                os.close(fd)
        _remove_own_lock(lock, identity, token)
        raise
    try:
        with handle:
            handle.write(payload)
    except BaseException:
        _remove_own_lock(lock, identity, token)
        raise


def _remove_own_lock(lock: Path, identity: Optional[Tuple[int, int]], token: str) -> None:
    try:
        try:
            ours = json.loads(lock.read_text(encoding="utf-8")).get("token") == token
        except (OSError, ValueError, AttributeError):
            ours = False
        if not ours and identity is not None:
            info = os.stat(lock)
            ours = (info.st_dev, info.st_ino) == identity
        if ours:
            os.unlink(lock)
    except OSError:
        pass


def _pid_state_posix(pid: int) -> str:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return "dead"
    except PermissionError:
        return "alive"  # exists but belongs to someone else: never treat as dead
    except OSError:
        return "unknown"
    return "alive"


def _pid_state_windows(pid: int) -> str:
    # os.kill(pid, 0) would terminate the process on Windows, so use the Win32 API.
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return "dead" if ctypes.get_last_error() == 87 else "unknown"  # 87 = ERROR_INVALID_PARAMETER
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return "unknown"
            return "alive" if code.value == 259 else "dead"  # 259 = STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return "unknown"


def pid_state(pid: int) -> str:
    """'alive', 'dead' (proven not running) or 'unknown' (cannot be verified)."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return "unknown"
    return _pid_state_windows(pid) if os.name == "nt" else _pid_state_posix(pid)


def inspect_lock(lock: Path, stale_after: float = LOCK_STALE_SECONDS, now: Optional[float] = None) -> Tuple[str, str]:
    """Classify a lock file: (verdict, reason).

    verdict is 'abandoned' only when the lock carries the lliki owner marker, is
    older than ``stale_after`` AND its owner PID is proven not running on this
    host. 'recent'/'active' locks and anything unverifiable (malformed JSON,
    missing/invalid PID, foreign host, permission-denied or unknown PID state)
    are never abandoned.
    """
    try:
        age = (time.time() if now is None else now) - lock.stat().st_mtime
    except OSError:
        return "unverifiable", "lock metadata is missing or unreadable"
    if age < stale_after:
        # Do not even open it: waiters polling a live lock must not interfere
        # with its owner releasing it (open handles block deletion on Windows).
        return "recent", "recent lock; operation may be active"
    try:
        data = json.loads(lock.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unverifiable", "lock metadata is missing, unreadable or malformed"
    if not isinstance(data, dict) or data.get("owner") != "lliki":
        return "unverifiable", "lock ownership cannot be proven"
    pid = data.get("pid")
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return "unverifiable", "lock has no valid owner PID"
    host = data.get("host")
    if host is not None and host != _hostname():
        return "unverifiable", f"lock was created on another host ({host!r})"
    state = pid_state(pid)
    if state == "alive":
        return "active", f"owner process {pid} is still running"
    if state == "unknown":
        return "unverifiable", f"owner process {pid} cannot be verified"
    return "abandoned", f"owner process {pid} is not running"


def _break_if_stale(lock: Path, stale_after: float) -> bool:
    if not os.path.lexists(lock):
        return True  # vanished: retry immediately
    if inspect_lock(lock, stale_after)[0] != "abandoned":
        return False
    graveyard = lock.with_name(f"{lock.name}.{secrets.token_hex(4)}.stale")
    try:
        os.replace(lock, graveyard)
        os.unlink(graveyard)
    except OSError:
        return False
    return True
