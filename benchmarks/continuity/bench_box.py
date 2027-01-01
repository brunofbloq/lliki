"""The sandbox: only the system programs, one work folder and a throwaway home are visible.

The home is new for every run. A sign-in goes in through a pipe, without the part that renews it, and is never written
to a disk: a run can neither change nor renew the real one. An agent gets the network, but no service of this machine.
"""
import base64
import json
import os
import shutil
import socket
import stat
import subprocess
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = "/home/agent"
LEFT = 30 * 60  # a sign-in must hold for a whole run


def sign_in(agent, home=None):
    """``(file inside the sandbox, content)`` with the short-lived part only. Nothing of it is ever printed."""
    home = Path(home or Path.home())
    if agent == "none":
        return None
    if agent == "claude":
        data = json.loads((home / ".claude/.credentials.json").read_text(encoding="utf-8"))["claudeAiOauth"]
        if data["expiresAt"] / 1000 - time.time() < LEFT:
            raise SystemExit("the sign-in of claude ends soon: use claude once, then continue")
        keep = {k: data[k] for k in ("accessToken", "expiresAt", "scopes", "subscriptionType", "rateLimitTier") if k in data}
        return HOME + "/.claude/.credentials.json", json.dumps({"claudeAiOauth": {**keep, "refreshToken": ""}})
    if agent == "codex":
        data = json.loads((home / ".codex/auth.json").read_text(encoding="utf-8"))
        if data.get("auth_mode") != "chatgpt" or not data.get("tokens"):
            raise SystemExit("codex is signed in with a key that never ends; that key does not go into the sandbox")
        claims = data["tokens"]["access_token"].split(".")[1]
        ends = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))["exp"]
        if ends - time.time() < LEFT:
            raise SystemExit("the sign-in of codex ends soon: use codex once, then continue")
        # only these fields: the file can also hold an API key that never ends
        keep = {k: data["tokens"][k] for k in ("id_token", "access_token", "account_id") if k in data["tokens"]}
        return HOME + "/.codex/auth.json", json.dumps({"auth_mode": "chatgpt", "OPENAI_API_KEY": None, "last_refresh": data["last_refresh"],
                                                       "tokens": {**keep, "refresh_token": ""}})
    raise SystemExit("%s cannot run with only its own sign-in: see PROTOCOL.md" % agent)


def unittest_runner():
    """The file with the test runner of the Python in the sandbox."""
    return subprocess.run(["/usr/bin/python3", "-I", "-c", "import importlib.util as u; print(u.find_spec('unittest.runner').origin)"],
                          capture_output=True, text=True, check=True).stdout.strip()


def command(agent, work, home, wheel, argv, secret=None, recorder=None, untouched=False):
    """The command line. The sign-in, when there is one, is read from standard input. ``recorder``: a socket on this side.

    ``untouched``: with the test runner of Python itself, to see that the recorder changes nothing."""
    runner = unittest_runner()
    bind = ["--ro-bind", str(HERE / "recorder"), "/opt/checks", "--ro-bind", runner, "/run/unittest-runner.py",
            "--ro-bind", str(HERE / "recorder/unittest_runner.py"), runner]
    bind = bind[:3] if untouched else bind
    if recorder:
        bind += ["--ro-bind", str(recorder), "/run/checks"]
    for path in ("ssl", "ca-certificates", "ld.so.cache"):
        bind += ["--ro-bind-try", "/etc/" + path, "/etc/" + path]
    for path in ("bin", "sbin", "lib", "lib64"):
        real = Path("/") / path
        bind += ["--symlink", os.readlink(str(real)), str(real)] if real.is_symlink() else ["--ro-bind-try", str(real), str(real)]
    names = next((p for p in ("/run/systemd/resolve/resolv.conf", "/etc/resolv.conf") if os.path.exists(p)), None)
    if agent != "none" and names:
        bind += ["--ro-bind", names, "/etc/resolv.conf"]
    if secret:
        bind += ["--ro-bind-data", "0", secret[0]]
    env = {"HOME": HOME, "USER": "agent", "LOGNAME": "agent", "SHELL": "/bin/bash", "TERM": "xterm", "LANG": "C.UTF-8",
           "PATH": "/tmp/work/venv/bin:/usr/bin", "LLIKI_HOME": "/tmp/work/.lliki-home", "LLIKI_NO_UPDATE_CHECK": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "PYTHONDONTWRITEBYTECODE": "1"}
    box = ["bwrap", "--unshare-user", "--uid", "1000", "--gid", "1000", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
           "--die-with-parent", "--new-session", "--clearenv", "--ro-bind", "/usr", "/usr", "--dev", "/dev", "--proc", "/proc",
           "--tmpfs", "/tmp", "--bind", str(home), HOME, "--ro-bind", str(HERE / "conditions/passwd"), "/etc/passwd", *bind,
           "--ro-bind", str(wheel), "/tmp/wheel", "--bind", str(work), "/tmp/work", "--chdir", "/tmp/work"]
    if not list(Path(wheel).glob("*.whl")):  # a condition without lliki does not even see its name
        env = {k: v for k, v in env.items() if not k.startswith("LLIKI_")}
    for name, value in env.items():
        box += ["--setenv", name, value]
    if agent == "none":
        return [*box, "--unshare-net", "--", *argv]
    # a network of its own: the internet, but no port of this machine in either direction
    return ["pasta", "--config-net", "--no-map-gw", "-t", "none", "-u", "none", "-T", "none", "-U", "none", "--quiet", "--",
            *box, "--", *argv]


def start(agent, work, home, wheel, argv, recorder=None, untouched=False, **options):
    """Start ``argv`` in the sandbox as a process group of its own."""
    Path(home).mkdir(parents=True, exist_ok=True)
    secret = sign_in(agent)
    process = subprocess.Popen(command(agent, work, home, wheel, argv, secret, recorder, untouched), stdin=subprocess.PIPE, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                               env={"PATH": "/usr/bin"}, **options)  # no variable of the host, so no key or token
    try:
        process.stdin.write(secret[1] if secret else "")
        process.stdin.close()
    except BrokenPipeError:
        pass
    process.stdin = None
    return process


def shell(work, home, wheel, script, *args, limit=120, recorder=None, untouched=False):
    """Run a shell script without an agent and without a network: ``(exit code, output, errors)``."""
    process = start("none", work, home, wheel, ["timeout", str(limit), "bash", "-c", script, *args], recorder=recorder, untouched=untouched)
    out, err = process.communicate()
    return process.returncode, out, err


class Recorder:
    """Collects what the checks report, on this side of the sandbox. An agent cannot change or remove a message,
    but it can add a false one, which then counts as the last run. See the weak points in PROTOCOL.md."""

    def __enter__(self):
        self.folder = tempfile.mkdtemp(prefix="checks-")
        self.path, self.events = os.path.join(self.folder, "socket"), []
        self.line = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.line.bind(self.path)
        self.line.settimeout(0.2)
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.listen)
        self.thread.start()
        return self

    def listen(self):
        while True:
            try:
                data = self.line.recv(1 << 20)
            except socket.timeout:
                if self.done.is_set():
                    return
                continue
            try:
                self.events.append({**json.loads(data), "time": round(time.time(), 3)})
            except (ValueError, TypeError):
                self.events.append({"unreadable": True})

    def __exit__(self, *_):
        self.done.set()
        self.thread.join()
        self.line.close()
        shutil.rmtree(self.folder)


def plain_copy(source, target):
    """Copy folders and regular files. Links and special files are left out: a link could lead out of the folder."""
    os.makedirs(str(target), exist_ok=True)
    for entry in os.scandir(str(source)):
        kind, place = entry.stat(follow_symlinks=False).st_mode, os.path.join(str(target), entry.name)
        if stat.S_ISDIR(kind):
            plain_copy(entry.path, place)
        elif stat.S_ISREG(kind):
            shutil.copy2(entry.path, place)


def regular(path):
    """The text of a regular file inside a run folder, or an empty text. Never follows a link."""
    try:
        handle = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return ""
    with os.fdopen(handle, "rb") as stream:
        return stream.read().decode("utf-8", "replace") if stat.S_ISREG(os.fstat(stream.fileno()).st_mode) else ""
