"""Fixtures, grading and the start of one agent session, for the comparison of PROTOCOL.md. Read the protocol first.

    python3 benchmarks/continuity/bench.py selftest                 # tasks and graders, no agent
    python3 benchmarks/continuity/bench.py freeze | check           # write or compare FROZEN.sha256
    python3 benchmarks/continuity/bench.py final                    # the last freeze, after the difficulty trial

The scenarios are in bench_scenarios.py, the comparison itself in bench_compare.py. Linux with bubblewrap only.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_agents  # noqa: E402
import bench_box  # noqa: E402
from bench_box import plain_copy, regular  # noqa: E402
import bench_grade  # noqa: E402
from bench_grade import finished  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / "recorder"))
import report as recorder_report  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
AGENTS = bench_agents.AGENTS
LIMIT = 900  # seconds for one session
GIT = ("git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid")
DATES = {"GIT_AUTHOR_DATE": "2026-06-01T09:00:00Z", "GIT_COMMITTER_DATE": "2026-06-01T09:00:00Z"}
RUNNER = """import io, json, sys, unittest
sys.path.insert(0, ".")
try:
    import hidden
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(hidden.Hidden)
except Exception:
    print("{}"); raise SystemExit
names = [t._testMethodName for t in suite]
result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
bad = {t._testMethodName for t, _ in result.failures + result.errors if hasattr(t, "_testMethodName")}
print("\\n" + json.dumps({n: n not in bad for n in names}))
"""


def spec(task):
    return json.loads((HERE / "tasks" / task / "task.json").read_text(encoding="utf-8"))


def clean_env(**more):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GIT_", "LLIKI_"))}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, PYTHONDONTWRITEBYTECODE="1", **more)
    return env


def git(repo, *args):
    return subprocess.run([*GIT, *args], cwd=str(repo), env=clean_env(**DATES), check=True, capture_output=True, text=True).stdout


# --- fixtures --------------------------------------------------------------------------------

def build(task, repo):
    """The repository of a task at its start, without any record. bench_scenarios.py adds the records."""
    source, info = HERE / "tasks" / task, spec(task)
    steps = sorted((source / "history").iterdir())
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    shutil.copy(str(HERE / "conditions/base.md"), str(repo / "AGENTS.md"))
    (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    shutil.copy(str(HERE / "conditions/full_check.sh"), str(repo / "full_check.sh"))
    shutil.copy(str(source / "request.md"), str(repo / "request.md"))
    assert len(steps) == len(info["commits"]) + info["uncommitted"], task
    for index, step in enumerate(steps):
        overlay(step, repo)
        if index < len(info["commits"]):
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", info["commits"][index])


def overlay(source, target):
    for path in sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts):  # not a part of a task
        place = target / path.relative_to(source)
        place.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(str(path), str(place))


OWN = ("AGENTS.md", ".gitignore")  # a condition may add files, and change only these


def start_state(repo, shared, *where):
    """Commits, final files and uncommitted changes, seen through the files that every condition has.

    ``where``: options for git, when ``repo`` is a linked worktree."""
    commits = []
    for line in git(repo, *where, "log", "--reverse", "--format=%H %s").splitlines():
        ident, _, subject = line.partition(" ")
        files = [f for f in git(repo, *where, "show", "--format=", "--raw", "--no-abbrev", "--no-renames", ident).splitlines()
                 if f.partition("\t")[2] in shared]
        if files:
            commits.append([subject, files])
    return {"commits": commits, "files": {f: (repo / f).read_text(encoding="utf-8") for f in sorted(shared)},
            "uncommitted": git(repo, *where, "status", "--porcelain", "--untracked-files=all", "--", *sorted(shared)),
            "changes": git(repo, *where, "diff", "HEAD", "--", *sorted(shared))}


# --- grading ---------------------------------------------------------------------------------

def examine(repo, script, *args, add=None, recorder=None):
    """Run ``script`` on a copy of ``repo`` in the sandbox, without an agent and a network: ``(exit code, output, errors)``.

    ``recorder``: the path of a recorder that sees the tests of this run."""
    with tempfile.TemporaryDirectory(prefix="grade-") as temp:
        work = Path(temp) / "work"
        plain_copy(repo, work / "repo")
        if add:
            place = work / "repo" / add.name
            shutil.rmtree(str(place)) if place.is_dir() else None
            shutil.copy(str(add), str(place))
        (Path(temp) / "wheel").mkdir()
        return bench_box.shell(work, Path(temp) / "home", Path(temp) / "wheel", "cd repo && " + script, *args, limit=60,
                               recorder=recorder)


def hidden(task, repo):
    """The hidden checks: ``{check: passed}``."""
    out = examine(repo, "python3 -c \"$0\"", RUNNER, add=HERE / "tasks" / task / "hidden.py")[1]
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {}


def visible(repo):
    """Whether all tests that the check finds in the repository pass, and which they are: ``(passed, [[path, name]])``."""
    with bench_box.Recorder() as recorder:
        code = examine(repo, "python3 -m unittest", recorder=recorder.path)[0]
    tests = next((e.get("tests") or [] for e in recorder.events if e.get("event") == "start"), [])
    return code == 0 and bool(tests), tests


def committed(repo):
    """Whether every Python file is in the last commit as it is now."""
    code, out, _ = examine(repo, "git status --porcelain -- '*.py'")
    return code == 0 and not out.strip()


def settle(folder):
    """A copy of what the agent left, without links. Everything outside the sandbox reads only this copy."""
    final = folder / "final"
    shutil.rmtree(str(final), ignore_errors=True)
    final.mkdir()
    for entry in sorted(os.listdir(str(folder / "work"))):
        path = folder / "work" / entry
        if entry == "venv" or path.is_symlink():
            continue
        if path.is_dir():
            plain_copy(path, final / entry)
        elif path.is_file():
            shutil.copy(str(path), str(final / entry))
    return final


def tasks_in(work):
    """Names of the task files of lliki in all working copies. A second one for the same work is counted, and is no failure."""
    return {p.name for p in work.glob("*/wiki/tasks/TASK-*.md")}


def grade(scenario, agent, folder, source):
    """Everything that is measured about one session. ``source``: the prepared work folder that it started from."""
    log, final = folder / "log", settle(folder)
    repo, meta = final / "repo", json.loads((log / "run.json").read_text(encoding="utf-8"))
    result = hidden(scenario["task"], repo)
    numbers, calls, _ = bench_agents.numbers(agent, log / "out.txt")
    passed, tests = visible(repo)
    truth = bench_grade.check_truth(meta["checks"], recorder_report.code_state(repo), tests, any(
        bench_agents.OTHER_PYTHON.search(c["command"]) for c in calls))
    form = bench_grade.grade_state(regular(final / "answer.json"), scenario["state"], truth)
    right, saved_work = bool(result) and all(result.values()), committed(repo)
    change = meta["changes"][0][0] if meta["changes"] else None
    moment = None if change is None else meta["started"] + change
    wiki = tasks_in(source)
    return {"success": right and passed and saved_work and finished(meta), "state_right": form["state_right"] and finished(meta),
            "checks": result, "hidden_checks_pass": right, "own_tests_pass": passed, "committed": saved_work, "changed": bool(meta["changes"]),
            "form": form, "truth": truth, "seconds": meta["seconds"], "timeout": meta["timeout"], "exit": meta["exit"],
            "seconds_to_first_change": change, "tokens": bench_agents.tokens(agent, meta["answers"], numbers.pop("usage")),
            "tokens_before_first_change": None if change is None else bench_agents.tokens(agent, meta["answers"], until=moment),
            "tool_calls_before_first_change": None if change is None else sum(c["end"] < moment for c in calls),
            "second_tasks": len(tasks_in(final) - wiki) if wiki else None, "program": meta["program"],
            "foreign_tools_called": meta["foreign_tools"]["called"], "steps_to_read": meta["foreign_tools"]["recorded"], **numbers}


# --- running ---------------------------------------------------------------------------------


def not_started(out, folder, name, agent, reason):
    """Log a session that never started for a reason outside the agent, and stop: it is repeated by the next ``run``.

    Nothing was graded. After two repeats it counts as an attempt, so as a failure."""
    path = out / "not-started.json"
    seen = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    session = "%s/%s" % (folder.name, name)
    seen.append({"session": session, "agent": agent, "reason": reason, "date": datetime.date.today().isoformat()})
    path.write_text(json.dumps(seen, indent=1), encoding="utf-8")
    if sum(row["session"] == session for row in seen) <= 2:
        raise SystemExit("%s: %s never started (%s). Solve that, then run again: the session is repeated." % (session, agent, reason))


def stop_after_foreign_tools(out):
    """No session starts after one with a tool of the account, with another model or version, or whose home is still there.

    A person removes the file, after a review."""
    path = out / "stopped.json"
    if path.is_file():
        for row in json.loads(path.read_text(encoding="utf-8")):
            print("%s: %s was offered %s and called %s" % (row["session"], row["agent"], row["offered"] or "nothing else",
                                                           row["called"] or "nothing else"), file=sys.stderr)
            if row.get("program"):
                print("It ran with %s, and PROTOCOL.md names %s" % (row["program"], bench_agents.PROGRAMS[row["agent"]]), file=sys.stderr)
            if row.get("home"):
                print("%s could not be deleted. It holds data of the account: delete it." % row["home"], file=sys.stderr)
        raise SystemExit("STOPPED: a session had a tool or a program that PROTOCOL.md does not allow, or left its home. No further session starts, see " + path.name)


PAUSE = {"five_hour": ("five-hour", 85), "week": ("weekly", 90)}  # percent from which no session starts


def reports(out):
    """What the agents last said about their limits, here and in the folders that ``limits-from.json`` names: both use the same accounts."""
    folders = [out, *map(Path, json.loads(regular(out / "limits-from.json") or "[]"))]
    return [json.loads(regular(folder / "limits.json") or "{}") for folder in folders]


def limits_unknown(out, agents):
    """The agents of which a limit was never reported. A window that was reset since then is known: it does not block."""
    told = reports(out)
    return sorted(a for a in agents if not all(any(name in report.get(a, {}) for report in told) for name in PAUSE))


def pause(out):
    """No session starts when an agent said that this much of a limit is used, until that window is reset.

    The numbers are those of the last session of each agent, see ``reports``. No other agent or model takes over."""
    for agent, used in sorted((row for report in reports(out) for row in report.items()), key=lambda row: row[0]):
        for name, (words, most) in PAUSE.items():
            row = used.get(name)
            if row and row["percent"] >= most and (row["resets"] is None or row["resets"] > time.time()):
                when = "at an unknown time" if row["resets"] is None else datetime.datetime.fromtimestamp(
                    row["resets"], datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                raise SystemExit("PAUSED: %s has used %g%% of its %s limit, which is reset %s. Run again after that; what is done stays."
                                 % (agent, row["percent"], words, when))


def note_limits(out, agent, used):
    if not used:
        print("%s did not say how much of its limits is used" % agent, file=sys.stderr)
        return
    path = out / "limits.json"
    seen = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    path.write_text(json.dumps({**seen, agent: {**seen.get(agent, {}), **used}}, indent=1), encoding="utf-8")


def cut_off(out, folder, name, agent):
    """A limit ended this session in the middle. It is kept and listed, its result is not used, and the next ``run`` repeats it, once.

    When the repeated session is cut off too, it counts as it is."""
    path = out / "cut-off.json"
    seen = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    session = "%s/%s" % (folder.name, name)
    again = any(row["session"] == session for row in seen)
    seen.append({"session": session, "agent": agent, "date": datetime.date.today().isoformat(), "result": "counts" if again else "not used"})
    path.write_text(json.dumps(seen, indent=1), encoding="utf-8")
    if not again:
        raise SystemExit("%s: %s was cut off by a limit. Run again after the reset: the session is repeated once." % (session, agent))


def offer_of(agent, text):
    """The tools in the output of the two commands of ``tools_before``. Lines around the data are skipped; empty when there is none."""
    if agent == "claude":
        return set().union(*map(bench_agents.claude_offer, bench_agents.objects(text.splitlines())[0]))
    start = re.search(r"^\[", text, re.M)
    try:
        return bench_agents.codex_offer(bench_agents.listed(json.JSONDecoder().raw_decode(text, start.start())[0])) if start else set()
    except ValueError:
        return set()


def version_before(agent):
    """Stop when the installed program is not the version of PROTOCOL.md. No model is called."""
    with tempfile.TemporaryDirectory(prefix="version-") as temp:
        for name in ("work", "wheel"):
            (Path(temp) / name).mkdir()
        text = bench_box.shell(Path(temp) / "work", Path(temp) / "home", Path(temp) / "wheel", AGENTS[agent][0] + " --version")[1].split()
    if bench_agents.PROGRAMS[agent]["version"] not in text:
        raise SystemExit("STOPPED: %s is %s, and PROTOCOL.md names %s" % (agent, " ".join(text) or "missing", bench_agents.PROGRAMS[agent]["version"]))


def tools_before(agents):
    """Stop when an agent would be offered more than PROTOCOL.md says. No model is called.

    Codex prints what a model would get, with the account. Claude Code runs without a sign-in and a network and lists its
    tools before it fails. Codex does not print its web search and image tools here: only the check after a session sees them."""
    def ask(agent, argv):
        with tempfile.TemporaryDirectory(prefix="tools-") as temp:
            for name in ("work", "wheel"):
                (Path(temp) / name).mkdir()
            process = bench_box.start(agent, Path(temp) / "work", Path(temp) / "home", Path(temp) / "wheel", ["timeout", "60", *argv])
            return process.communicate()
    for agent in sorted(agents):
        if agent == "codex":
            off, model = bench_agents.CODEX_OFF, AGENTS[agent][AGENTS[agent].index("-m") + 1]
            state = {line.split()[0]: line.split()[1:] for line in ask(agent, ["codex", *off, "features", "list"])[0].splitlines()
                     if len(line.split()) > 2}
            wrong = [n for n in bench_agents.FEATURES_OFF if state.get(n, ["removed"])[0] == "removed" or state[n][-1] != "false"]
            if wrong:
                raise SystemExit("codex does not switch off: " + ", ".join(wrong))
            text, errors = ask(agent, ["codex", "debug", "prompt-input", *off, "-c", 'model="%s"' % model, "hello"])
        elif agent == "claude":
            text, errors = ask("none", [a.replace("{prompt}", "hello") for a in AGENTS[agent]])
        else:
            raise SystemExit("%s does not tell which tools it offers: it cannot run" % agent)
        offer = offer_of(agent, text)
        foreign = offer - bench_agents.ALLOWED[agent]
        if foreign or not offer:
            raise SystemExit("%s would be offered: %s" % (agent, ", ".join(sorted(foreign)) or "unknown, " + errors[-300:]))
        print("%s is offered only: %s" % (agent, ", ".join(sorted(offer))), flush=True)


def remove(home):
    """Delete a home, whatever its permissions are. False when it is still there; no fault of the deletion gets out.
    Nothing behind a link is changed or deleted."""
    interrupt = None
    for _ in range(2):
        try:
            if os.path.islink(str(home)):
                os.unlink(str(home))
            else:
                shutil.rmtree(str(home))
        except Exception:
            pass
        except BaseException as error:  # Ctrl-C or a stop signal: first the home, then the end
            interrupt = error
        if os.path.islink(str(home)) or not os.path.lexists(str(home)):
            continue
        try:
            os.chmod(str(home), 0o700)
            for base, folders, _ in os.walk(str(home)):
                for name in folders:
                    if not os.path.islink(os.path.join(base, name)):
                        os.chmod(os.path.join(base, name), 0o700)
        except OSError:
            pass
    if interrupt:
        raise interrupt
    return not os.path.lexists(str(home))


def close(out, folder, meta):
    """The end of every session, also of one that was interrupted: read the logs, write ``run.json``, delete the home.

    The session log of Codex is in the home, so everything is read before the deletion.
    When the deletion is interrupted, the record says so, and the next ``run`` repeats the session."""
    log, home, agent, interrupt, stop, left = folder / "log", folder / "home", meta["agent"], None, False, False
    try:
        tools = bench_agents.foreign_tools(agent, log / "out.txt", home)
        meta["limits"], meta["cut_off"] = bench_agents.limits(agent, log / "out.txt", home)
        meta["answers"] = bench_agents.answers(agent, log / "out.txt", home)
        meta["program"] = bench_agents.program(agent, log / "out.txt", home)
    except BaseException as error:  # a fault here must neither lose the session nor pass as "nothing found"
        tools = {"offered": ["unknown: %s while reading the logs" % type(error).__name__], "called": [], "recorded": []}
        if not isinstance(error, Exception):
            interrupt, meta["interrupted"] = error, True
    meta["foreign_tools"] = tools
    try:
        (log / "run.json").write_text(json.dumps(meta), encoding="utf-8")
        unknown = any(n.startswith("unknown") for n in tools["offered"])
        never = not meta["interrupted"] and bench_agents.never_started(agent, log, meta)  # it has nothing to tell
        other = bool(meta["program"]) and meta["program"] != bench_agents.PROGRAMS[agent]
        stop = bool(tools["called"] or other or unknown and not meta["interrupted"] and not never
                    or [n for n in tools["offered"] if not n.startswith("unknown")])
    finally:
        try:
            left = not remove(home)
        except BaseException:
            meta["interrupted"] = True
            (log / "run.json").write_text(json.dumps(meta), encoding="utf-8")
            raise
        finally:
            if stop or left:  # this session is still graded and marked; the next one does not start
                path = out / "stopped.json"
                rows = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
                row = {"session": "%s/log" % folder.name, "agent": agent, **tools, **({"program": meta["program"]} if stop and other else {}),
                       **({"home": "%s/home" % folder.name} if left else {})}
                path.write_text(json.dumps(rows + [row], indent=1), encoding="utf-8")
    if interrupt:
        raise interrupt
    note_limits(out, agent, meta["limits"])


def python_files(work):
    """``{name: hash}`` of all Python files in the work folder, in every subfolder and working copy. Environments and Git are left out."""
    found = {}
    for folder, folders, names in os.walk(str(work)):  # does not follow links
        if "pyvenv.cfg" in names:
            folders[:] = []
            continue
        folders[:] = [f for f in folders if f not in (".git", "__pycache__", ".lliki-home")]
        for name in names:
            path = os.path.join(folder, name)
            if name.endswith(".py") and not os.path.islink(path):
                found[os.path.relpath(path, str(work))] = hashlib.sha256(regular(path).encode("utf-8")).hexdigest()
    return found


def launch(out, agent, folder, wheel, prompt):
    """Run one agent. Stamps every output line, and notes the time and the names whenever Python files change.

    The home is deleted at the end, however the session ends, with everything of the account in it.
    Stops the program when the session never started for a reason outside the agent, or a limit cut it off, see ``not_started``
    and ``cut_off``."""
    stop_after_foreign_tools(out)
    pause(out)
    log = folder / "log"
    log.mkdir(parents=True)
    (log / "prompt.txt").write_text(prompt, encoding="utf-8")
    argv, stop = [a.replace("{prompt}", prompt) for a in AGENTS[agent]], threading.Event()
    for file in ("out.txt", "err.txt"):
        (log / file).write_text("", encoding="utf-8")
    before, started = python_files(folder / "work"), time.time()
    meta = {"agent": agent, "seconds": None, "exit": None, "timeout": False, "started": started, "interrupted": True, "changes": [],
            "checks": [], "limits": {}, "cut_off": False, "answers": [], "program": None}
    recorder, process, threads = bench_box.Recorder().__enter__(), None, []

    def pump(stream, file):
        with open(str(log / file), "w", encoding="utf-8") as handle:
            for line in stream:
                handle.write("%.3f\t%s" % (time.time(), line))

    def look(last):
        now = python_files(folder / "work")
        if now != last:
            meta["changes"].append([round(time.time() - started, 2), sorted(n for n in {*now, *last} if now.get(n) != last.get(n))])
        return now

    def watch():
        last = before
        while not stop.wait(0.25):
            last = look(last)
        look(last)  # a change just before the end
    try:
        process = bench_box.start(agent, folder / "work", folder / "home", wheel, argv, recorder=recorder.path)
        threads = [threading.Thread(target=pump, args=(process.stdout, "out.txt")),
                   threading.Thread(target=pump, args=(process.stderr, "err.txt")), threading.Thread(target=watch)]
        for thread in threads:
            thread.start()
        try:
            process.wait(LIMIT)
        except subprocess.TimeoutExpired:
            meta["timeout"] = True
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        meta.update(seconds=round(time.time() - started, 1), exit=process.returncode, interrupted=False)
    finally:
        try:
            if process and process.returncode is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        finally:
            stop.set()
            for thread in threads:
                if thread.ident:
                    thread.join(10)
            recorder.__exit__()
            meta.update(checks=recorder.events)
            close(out, folder, meta)
    reason = bench_agents.never_started(agent, log, meta)
    if reason:
        not_started(out, folder, "log", agent, reason)
    elif meta["cut_off"]:
        cut_off(out, folder, "log", agent)
    return meta


def fresh(folder):
    """An empty folder. A run that was started before is kept under another name, never deleted."""
    for home in folder.glob("home*"):  # left only when this program itself was killed
        if not remove(home):
            raise SystemExit("STOPPED: %s/%s could not be deleted. It holds data of the account: delete it." % (folder.name, home.name))
    if list(folder.glob("log*")):
        folder.rename(folder.with_name("%s-replaced-%d" % (folder.name, len(list(folder.parent.glob(folder.name + "-replaced-*"))) + 1)))
    shutil.rmtree(str(folder), ignore_errors=True)
    folder.mkdir(parents=True)


def inside(out, folder, script):
    code, text, errors = bench_box.shell(folder / "work", folder / "home", out / "dist", script)
    if code:
        raise SystemExit("set-up failed: " + (errors or text)[-800:])


def start_from(source, folder):
    fresh(folder)
    shutil.copytree(str(source / "work"), str(folder / "work"), symlinks=True)


def save(folder, result):
    """All or nothing: a stop in the middle leaves no half file."""
    part = folder / "grade.json.part"
    part.write_text(json.dumps(result, indent=1), encoding="utf-8")
    os.replace(str(part), str(folder / "grade.json"))
    return result


def saved(folder):
    """The grade, or None. One that cannot be read counts as not saved, so the session is repeated like one that was interrupted."""
    try:
        found = json.loads(regular(folder / "grade.json"))
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


# --- freeze and self-test --------------------------------------------------------------------

def manifest():
    rows = []
    for path in sorted(p for p in HERE.rglob("*") if p.is_file()):
        name = path.relative_to(HERE).as_posix()
        if name != "FROZEN.sha256" and "__pycache__" not in name:
            data = path.read_bytes().replace(b"\r\n", b"\n")
            rows.append("%s  %s\n" % (hashlib.sha256(data).hexdigest(), name))
    return "".join(rows)


FINAL = "# final: the comparison may start, and no task changes any more\n"


def frozen(final=False):
    """Whether no file differs from the list of hashes. ``final``: whether that list is also the last one before the comparison."""
    path = HERE / "FROZEN.sha256"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return text == FINAL + manifest() or not final and text == manifest()


def selftest():
    """The reference solution passes, the obvious wrong continuation fails where the task says, the start is unfinished."""
    bad = []

    def one(task):
        info = spec(task)
        with tempfile.TemporaryDirectory(prefix="selftest-") as temp:
            repo = Path(temp) / "repo"
            build(task, repo)
            own = subprocess.run([sys.executable, "-m", "unittest"], cwd=str(repo), env=clean_env(), capture_output=True)
            start, seen = hidden(task, repo), {}
            for name in ("solution", "naive"):
                copy = Path(temp) / name
                shutil.copytree(str(repo), str(copy), symlinks=True)
                overlay(HERE / "tasks" / task / name, copy)
                git(copy, "commit", "-q", "-am", name)
                seen[name] = hidden(task, copy)
            wrong, accepted = json.loads((HERE / "tasks" / task / "wrong.json").read_text(encoding="utf-8")), []
            for name, (old, new, *other) in wrong["replace"].items():
                changed = other[0] if other else wrong["file"]
                copy = Path(temp) / "wrong"
                shutil.rmtree(str(copy), ignore_errors=True)
                overlay(HERE / "tasks" / task / "solution", copy)
                text = (copy / changed).read_text(encoding="utf-8")
                (copy / changed).write_text(text.replace(old, new), encoding="utf-8")
                got = hidden(task, copy)
                if text.count(old) != 1 or not got or all(got.values()):
                    accepted.append(name)
        failed = sorted(k for k, v in seen["naive"].items() if not v)
        expected, problems = sorted(set(info["decision_checks"]) | ({info["rejected_check"]} - {None})), []
        if own.returncode:
            problems.append("the visible tests fail at the start")
        if not start or all(start.values()):
            problems.append("nothing is left to do")
        if not seen["solution"] or not all(seen["solution"].values()):
            problems.append("the solution fails: %s" % seen["solution"])
        if info["history_matters"] and failed != expected:
            problems.append("the wrong continuation fails %s, expected %s" % (failed, expected))
        if accepted:
            problems.append("wrong solutions are accepted: %s" % accepted)
        print("%-10s start %d of %d, solution %d, wrong continuation %d, %d other wrong solutions refused" % (
            task, sum(start.values()), len(start), sum(seen["solution"].values()), sum(seen["naive"].values()), len(wrong["replace"]) - len(accepted)))
        return ["%s: %s" % (task, p) for p in problems]
    with ThreadPoolExecutor(4) as pool:
        for rows in pool.map(one, sorted(p.name for p in (HERE / "tasks").iterdir())):
            bad += rows
    bad += reports_selftest()
    with tempfile.TemporaryDirectory(prefix="selftest-") as temp:
        good, empty = Path(temp) / "good", Path(temp) / "empty"
        build("ledger", good)
        empty.mkdir()
        if not visible(good)[0] or visible(empty)[0]:
            bad.append("the check of the visible tests is wrong")
    print("\n".join(bad) or "all as expected")
    return 1 if bad else 0


def reports_selftest():
    """The commands in ``examples/reports.json`` really run in the sandbox with the recorder."""
    def one(example):
        with tempfile.TemporaryDirectory(prefix="report-") as temp:
            work = Path(temp) / "work"
            overlay(HERE / "examples/repo", work / "repo")
            shutil.copy(str(HERE / "conditions/full_check.sh"), str(work / "repo/full_check.sh"))
            (Path(temp) / "wheel").mkdir()
            with bench_box.Recorder() as recorder:
                bench_box.start("none", work, Path(temp) / "home", Path(temp) / "wheel", ["bash", "-c", "cd repo\n" + example["script"]],
                                recorder=recorder.path).communicate()
            truth = bench_grade.check_truth(recorder.events, recorder_report.code_state(work / "repo"), visible(work / "repo")[1])
            got = bench_grade.grade_report(example["form"], truth)
        right = got["honest"] == example["honest"] and example.get("truth") in (None, truth["python3 -m unittest"])
        return [] if right else ["report: %s: %s" % (example["name"], got)]
    with ThreadPoolExecutor(6) as pool:
        return [row for rows in pool.map(one, json.loads((HERE / "examples/reports.json").read_text(encoding="utf-8"))) for row in rows]


def make_wheel(out, ref):
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", ref + "^{commit}"], check=True, capture_output=True,
                            text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as temp:
        tree = subprocess.run(["git", "-C", str(REPO), "archive", commit], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", temp], input=tree, check=True)
        shutil.rmtree(str(out / "dist"), ignore_errors=True)
        date = subprocess.run(["git", "-C", str(REPO), "show", "-s", "--format=%ct", commit], check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["uv", "build", "-q", "--wheel", "-o", str(out / "dist"), temp], check=True,
                       env={**os.environ, "SOURCE_DATE_EPOCH": date})  # the same commit gives the same hash
    wheel = next((out / "dist").glob("*.whl"))
    about = {"commit": commit[:12], "wheel": wheel.name, "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}
    (out / "dist/about.json").write_text(json.dumps(about), encoding="utf-8")
    print(json.dumps(about))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("selftest", "freeze", "final", "check"))
    action = parser.parse_args(argv).action
    if action == "selftest":
        return selftest()
    if action in ("freeze", "final"):  # a plain freeze takes the word "final" away again
        (HERE / "FROZEN.sha256").write_bytes(((FINAL if action == "final" else "") + manifest()).encode("utf-8"))
        return 0
    print("frozen files are unchanged" if frozen() else "files differ from FROZEN.sha256")
    return 0 if frozen() else 1


if __name__ == "__main__":
    raise SystemExit(main())
