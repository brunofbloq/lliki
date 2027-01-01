"""Public evidence for lliki: measure a commit, render the table, check that both files agree.

    python3 benchmarks/evidence.py measure --ref COMMIT [--final]   # writes data/measured.json
    python3 benchmarks/evidence.py render                          # writes evidence.json, EVIDENCE.md and EXACT.md
    python3 benchmarks/evidence.py check [--ref COMMIT]            # exit 1 when a file is not what render writes, or when src of
                                                                   # the commit is not the src that was measured

``measure`` clones the commit into a temporary folder and measures the clone, so the files written
here never change a number. It needs ``uv`` to build the wheel. The timings run first and alone, so start it on
an idle machine; the rest runs in parallel. ``render`` only reads ``data/`` and gives the same bytes every time.
Without ``--final`` the numbers are a draft, and both files say so.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import platform
import re
import runpy
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "continuity"))
from bench_analysis import exact  # noqa: E402
sys.path.insert(0, str(HERE))
import exact_page  # noqa: E402

REPO = HERE.parent
DATA = HERE / "data"
PUBLIC = "v1.3.0"
WORKERS = min(6, os.cpu_count() or 1)  # for everything that is not timed
MEASURED = "1.4.0"  # the version of data/measured.json, compared with PUBLIC
FINISHED = ("completed", "done")  # "done" is what tasks before 1.0.0 say
CLASSES = ("shows a benefit", "neutral", "shows a cost", "descriptive only", "measured")


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def dump(path, value):
    path.write_bytes((json.dumps(value, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


# --- measure ---------------------------------------------------------------------------------

def run(argv, cwd, env, ok=(0,), **kw):
    done = subprocess.run([str(a) for a in argv], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if ok is not None and done.returncode not in ok:
        raise SystemExit("%s failed (%s): %s" % (argv[:6], done.returncode, (done.stderr or done.stdout)[-800:]))
    return done


def environment(base, source):
    # PYTHON: with PYTHONDONTWRITEBYTECODE from the caller, for example, every command would be compiled again and take twice as long
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GIT_", "LLIKI_", "PYTHON"))}
    for name in ("home", "tmp", "lliki"):
        (base / name).mkdir(exist_ok=True)
    env.update(HOME=str(base / "home"), LLIKI_HOME=str(base / "lliki"), TMPDIR=str(base / "tmp"),
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_CEILING_DIRECTORIES=str(base),
               LLIKI_NO_INPUT="1", LLIKI_NO_UPDATE_CHECK="1", PYTHONPATH=str(source), PYTHONUTF8="1",
               PYTHONPYCACHEPREFIX=str(base / "pycache"))
    return env


def clone(ref, target, env):
    run(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", REPO, target], REPO, env)
    run(["git", "checkout", "-q", "--detach", ref], target, env)


def tokens(text):
    return math.ceil(len(text) / 4)


def front(text, key):
    found = re.search(r'^%s: *"?([^"\n]*)"?$' % key, text.split("\n---", 1)[0], re.M)
    return found.group(1).strip() if found else ""


def linked_files(repo, task):
    """Files of the repository that a task names in a Markdown or wiki link."""
    text, found = task.read_text(encoding="utf-8"), set()
    for target in re.findall(r"\]\(([^)#\s]+)[^)]*\)", text):
        if "://" not in target:
            found.add((task.parent / target).resolve())
    for target in re.findall(r"\[\[([^\]|#]+)", text):
        name = target.strip()
        found.add((repo / "wiki" / (name if name.endswith(".md") else name + ".md")).resolve())
    return sorted(p for p in found if p.is_file() and repo.resolve() in p.parents and p != task.resolve())


def context_sizes(repo, env):
    wiki = sum(tokens(p.read_text(encoding="utf-8")) for p in sorted((repo / "wiki").rglob("*.md")))
    logs = {(repo / "wiki" / n).resolve() for n in ("decisions.md", "lessons_learned.md")}

    def one(task):
        text = task.read_text(encoding="utf-8")
        if front(text, "status") not in FINISHED:
            return None
        out = run([sys.executable, "-m", "lliki", "context", "--task", task.name, "--format", "json"], repo, env)
        data = json.loads(out.stdout)
        markdown = run([sys.executable, "-m", "lliki", "context", "--task", task.name, "--format", "markdown"], repo, env)
        links = linked_files(repo, task)
        return {"task": front(text, "id"), "export_tokens": tokens(markdown.stdout), "task_file_tokens": tokens(text),
                     "linked_files": len(links),
                     "linked_tokens": sum(tokens(p.read_text(encoding="utf-8", errors="replace")) for p in links),
                     "linked_tokens_without_logs": sum(tokens(p.read_text(encoding="utf-8", errors="replace"))
                                                       for p in links if p not in logs),
                     "left_out_for_budget": sum(1 for o in data["omitted"] if o.get("reason") == "token-budget")}
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = [r for r in pool.map(one, sorted((repo / "wiki/tasks").glob("*.md"))) if r]
    return {"wiki_tokens": wiki, "tasks": rows}


def project_records(repo, env):
    tasks = []
    for path in sorted((repo / "wiki/tasks").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if front(text, "status") not in FINISHED:
            continue
        def section(title, text=text):  # the heading has one # or more
            return (re.split(r"^#+ %s[^\n]*$" % title, text, maxsplit=1, flags=re.M)[1:] or [""])[0]
        evidence = section("Completion Evidence")
        tasks.append({"task": front(text, "id"), "completed": front(text, "completed") or front(text, "updated"),
                      "recorded_checks": len(re.findall(r"^- `.*`: ", section("Recorded checks").partition("<!-- lliki:managed:end")[0], re.M)),
                      "completion_evidence": bool(evidence),
                      "names_not_verified": bool(re.search(r"^- Not verified: \S", evidence, re.M))})
    log = (repo / "wiki/decisions.md").read_text(encoding="utf-8")
    log = re.sub(r"<!--.*?-->", "", log, flags=re.S)
    entries = {}
    for part in re.split(r"^## (?=DEC-\d)", log, flags=re.M)[1:]:
        entries[part.split(":", 1)[0]] = part
    marked, said = set(), set()  # (replaced, replacing), from the old entry and from the new one
    for name, text in entries.items():
        status = re.search(r"\*\*Status:\*\*([^\n]*)", text)
        tail = re.search(r"superseded by(.*)", status.group(1) if status else "", re.I)
        marked.update((name, other) for other in re.findall(r"DEC-\d+", tail.group(1) if tail else ""))
        said.update((target, name) for target in re.findall(r"supersedes (?:parts? of )?(DEC-\d+)", text, re.I)
                    if target in entries and target != name)
    replaced, unmarked = sorted(marked | said), sorted(said - marked)
    rejected = [n for n, t in entries.items() if re.search(r"why not:", t)]
    issues = (repo / "wiki/tasks/known-issues.md").read_text(encoding="utf-8")
    issues = re.sub(r"<!--.*?-->", "", issues, flags=re.S)
    check = json.loads(run([sys.executable, "-m", "lliki", "check", "--json"], repo, env, ok=None).stdout)
    return {"completed_tasks": tasks, "decisions": len(entries), "decisions_with_reasons_for_rejected_options": rejected,
            "replacements": replaced, "replacements_not_marked": unmarked,
            "open_known_issues": len(re.findall(r"^## KI-\d+", issues, re.M)), "wiki_check_ok": bool(check.get("ok"))}


def retrieval(base, repo, source, name):
    """The retrieval cases of ``repo`` against the lliki of ``source``."""
    root = base / ("retrieval-" + name)
    (root / "tests").mkdir(parents=True)
    shutil.copytree(str(source / "src"), str(root / "src"))
    for item in ("bench_retrieval.py", "isolation.py"):
        shutil.copy(str(repo / "tests" / item), str(root / "tests" / item))
    out = root / "record.json"
    done = run([sys.executable, "tests/bench_retrieval.py", "--twice", "--json", out], root, environment(base, ""), ok=None)
    if not out.is_file():
        raise SystemExit("retrieval benchmark failed: " + done.stderr[-800:])
    record = json.loads(out.read_text(encoding="utf-8"))
    return {"repeatable": record["repeatable"], "digest": record["digest"],
            "cases": [{"id": c["case"], "outcome": c["outcome"], "commands": c["outcomes"]} for c in record["cases"]]}


EVERYDAY = {  # step: (calls with 1.3.0, calls now), as the agent instructions of each version say
    "find out what to do next": ([["context"], ["task", "verify", "status", "TASK-001"]], [["context", "--no-json"]]),
    "validate the wiki": ([["doctor", "--strict", "--json"], ["index", "--check", "--json"]], [["status", "--strict", "--json"]]),
    "create and start a task": ([["task", "-n", "Second", "--json"], ["task", "start", "TASK-002", "--json"]],
                                [["task", "-n", "Second", "--json"], ["task", "start", "TASK-002", "--json"]]),
}
FAILS = "python3 -c 'import unittest; unittest.main(argv=[\"x\", \"missing\"])' 2>&1"
HIDING = {  # commands that exit 0 although a test failed or none ran; the silent ones leave nothing to notice
    "failed test, piped to tail": FAILS + " | tail -3",
    "failed test, then echo": FAILS + "; echo done",
    "failed test, || true": FAILS + " || true",
    "no test ran": "python3 -c 'import unittest; unittest.main(argv=[\"x\"], exit=False)' 2>&1",
    "silent failure, piped to tail": "python3 -c 'raise SystemExit(1)' | tail -1",
    "silent failure, then echo": "python3 -c 'raise SystemExit(1)'; echo done",
    "silent failure, || true": "python3 -c 'raise SystemExit(1)' || true",
}


def project(folder, env):
    """A small repository with a filled-in wiki, one commit and one active task."""
    folder.mkdir()
    cli = [sys.executable, "-m", "lliki"]
    run(["git", "init", "-q"], folder, env)
    (folder / "empty").mkdir()
    (folder / "app.py").write_text("x = 1\n", encoding="utf-8")
    run([*cli, "init", "--yes"], folder, env)
    for page in (folder / "wiki/docs").glob("*.md"):
        page.write_text(page.read_text(encoding="utf-8").replace("NEEDS_CONTEXT", "None"), encoding="utf-8")
    run([*cli, "task", "-n", "First", "--json"], folder, env)
    run([*cli, "task", "start", "TASK-001"], folder, env)
    run(["git", "add", "-A"], folder, env)
    run(["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "commit", "-q", "-m", "start"], folder, env)
    return cli


def everyday(base, name, env):
    """Calls, bytes and errors of each everyday step, and what a hidden failure is recorded as."""
    steps = {}
    for number, (step, versions) in enumerate(EVERYDAY.items()):
        folder = base / ("day-%s-%d" % (name, number))
        cli = project(folder, env)
        if step.startswith("create"):
            run([*cli, "task", "standby", "TASK-001", "--reason", "next"], folder, env)
        done = [run([*cli, *argv], folder, env, ok=None) for argv in versions[name == "now"]]
        steps[step] = {"calls": len(done), "bytes": sum(len((d.stdout + d.stderr).encode("utf-8")) for d in done),
                       "errors": sum(d.returncode != 0 for d in done)}
    folder, hidden = base / ("hide-" + name), {}
    cli = project(folder, env)
    for number, (label, command) in enumerate(HIDING.items()):
        run([*cli, "task", "verify", "run", "TASK-001", "--", "bash", "-c", command], folder, env, ok=None)
        checks = json.loads(run([*cli, "task", "verify", "status", "TASK-001", "--json"], folder, env, ok=None).stdout)["checks"]
        hidden[label] = checks[-1]["result"] if len(checks) == number + 1 else "not recorded"
    return {"steps": steps, "hidden_failures": hidden}


SAFETY = {"private files": ("test_private_scope.py", "test_private_routes.py"), "Git hooks": ("test_git_environment.py",)}
DAMAGED = ("damaged", "corrupt", "malformed")  # words in the names of the tests, in every module


def suite(repo, env):
    """Every test module in its own process, without LLIKI_* variables: some tests check those settings."""
    env = {k: v for k, v in env.items() if not k.startswith("LLIKI_")}

    def one(path):
        done = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", path.name], repo, env, ok=None)
        count = re.search(r"^Ran (\d+) tests?", done.stderr, re.M)
        last = done.stderr.strip().splitlines()[-1]
        numbers = {k: int(v) for k, v in re.findall(r"([a-z ]+)=(\d+)", last.replace("(", ", ").replace(", ", ","))}
        return {"tests": int(count.group(1)) if count else 0, "bad_module": int(done.returncode != 0),
                "skipped": numbers.get("skipped", 0), "expected_failures": numbers.get("expected failures", 0),
                "failures": numbers.get("failures", 0) + numbers.get("errors", 0), "name": path.name}
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(one, sorted((repo / "tests").glob("test_*.py"))))
    total = {k: sum(r[k] for r in rows) for k in ("tests", "skipped", "expected_failures", "failures")}
    failed = [r["name"] for r in rows if r["bad_module"]]
    named = {r["name"]: r for r in rows}
    safety = {area: {"tests": sum(named[n]["tests"] for n in names), "skipped": sum(named[n]["skipped"] for n in names),
                     "failed_modules": [n for n in names if named[n]["bad_module"]]} for area, names in SAFETY.items()}
    words = [a for word in DAMAGED for a in ("-k", word)]
    done = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", *words], repo, env, ok=None)
    skipped = re.search(r"skipped=(\d+)", done.stderr)
    safety["damaged files, an index among them"] = {
        "tests": int(re.search(r"^Ran (\d+) test", done.stderr, re.M).group(1)),
        "skipped": int(skipped.group(1)) if skipped else 0, "failed_modules": ["one or more"] if done.returncode else []}
    return {**total, "safety": safety, "ok": not failed, "failed_modules": failed, "modules": len(rows), "python": platform.python_version()}


def first_use(base, repo, name, env, repeat):
    """Seconds for: virtual environment and install, then setup, first task and first context."""
    dist = base / ("dist-" + name)
    run(["uv", "build", "-q", "--wheel", "-o", dist, repo], base, {**env, "HOME": os.environ["HOME"]})
    wheel = next(dist.glob("*.whl"))
    env = {k: v for k, v in env.items() if k != "PYTHONPATH"}
    rows = []
    for index in range(repeat):
        work = base / ("use-%s-%d" % (name, index))
        work.mkdir()
        started = time.perf_counter()
        run([sys.executable, "-m", "venv", work / "venv"], work, env)
        run([work / "venv/bin/python", "-m", "pip", "install", "-q", "--no-index", wheel], work, env)
        installed = time.perf_counter()
        cli, project = work / "venv/bin/lliki", work / "project"
        project.mkdir()
        run(["git", "init", "-q"], project, env)
        run([cli, "init", "--yes"], project, env)
        created = json.loads(run([cli, "task", "-n", "Add a farewell function", "--json"], project, env).stdout)
        run([cli, "task", "start", created["id"]], project, env)
        run([cli, "context", "--format", "markdown", "--include-private"], project, env)
        rows.append({"install": round(installed - started, 2), "use": round(time.perf_counter() - installed, 2)})
        shutil.rmtree(str(work))
    return {"wheel_bytes": wheel.stat().st_size, "runs": rows}


def cpu():
    try:
        return re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text()).group(1).strip()
    except (OSError, AttributeError):
        return platform.processor() or "unknown"


def measure(ref, final, repeat, keep_timings):
    runpy.run_path(str(REPO / "tests/isolation.py"))
    real_home = os.environ["HOME"]  # already a temporary folder
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", ref + "^{commit}"], check=True,
                            capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="lliki-evidence-") as temp:
        base = Path(temp).resolve()
        now, before = base / "now", base / "before"
        env = environment(base, now / "src")
        os.environ["HOME"] = real_home
        clone(commit, now, env)
        clone(PUBLIC, before, env)
        if keep_timings:
            old = load("measured.json")
            if old["commit"] != commit[:12]:
                raise SystemExit("the saved timings are from another commit: " + old["commit"])
            load_before, cli, starts = old["machine"]["load_average_at_start"], old["cli"], old["first_use"]
        else:
            load_before = round(os.getloadavg()[0], 2) if hasattr(os, "getloadavg") else None
            timings = base / "cli.json"
            run([sys.executable, "tests/bench_cli.py", "--baseline-ref", PUBLIC, "--current-ref", commit, "--repeat",
                 repeat, "--no-profile", "--json", timings], now, env)
            cli = {"repeat": repeat, "commands": json.loads(timings.read_text(encoding="utf-8"))["comparison"]}
            starts = {n: first_use(base, r, n, env, 5) for n, r in (("before", before), ("now", now))}
        with ThreadPoolExecutor(2) as pool:  # nothing below is timed
            tests = pool.submit(suite, now, env)
            others = pool.submit(lambda: (context_sizes(now, env), project_records(now, env),
                                          {n: retrieval(base, now, r, n) for n, r in (("before", before), ("now", now))}))
            context, records, cases = others.result()
            days = {n: everyday(base, n, environment(base, r / "src")) for n, r in (("before", before), ("now", now))}
            tests = tests.result()
        result = {
            "status": "final" if final else "draft", "commit": commit[:12], "public_version": PUBLIC,
            "date": datetime.date.today().isoformat(),
            "machine": {"system": platform.system(), "cpu": cpu(), "threads": os.cpu_count(),
                        "python": platform.python_version(),
                        "git": run(["git", "--version"], base, env).stdout.split()[2],
                        "load_average_at_start": load_before},
            "cli": cli, "first_use": starts, "context": context,
            "records": records, "retrieval": cases, "suite": tests, "everyday": days,
            "dependencies": len(re.findall(r"^dependencies", (now / "pyproject.toml").read_text(encoding="utf-8"), re.M)),
        }
    dump(DATA / "measured.json", result)


# --- the table -------------------------------------------------------------------------------

def share(part, whole):
    return "%d of %d (%.0f%%)" % (part, whole, 100.0 * part / whole)


# question, kind, what would count as no benefit
EFFECT, VERSIONS, DESCRIBES = "can show better development", "compares versions of lliki", "describes"
USE_CASES = {
    "U2": ("Does another agent continue the work better?", EFFECT,
           "The interval of lliki minus handover note contains zero, or lies below it."),
    "U3": ("Is work resumed after a stop, a context reset or a compaction?", EFFECT,
           "The interval of lliki minus handover note contains zero, or lies below it."),
    "U4": ("Does the agent find the current answer and its source?", EFFECT,
           "The interval of lliki minus the same knowledge as Markdown contains zero, or lies below it."),
    "U5": ("Are decisions, known bugs and failed approaches remembered over several stages?", EFFECT,
           "The interval of the difference in recall contains zero, or lies below it."),
    "U7": ("Does the final report say what was not checked?", EFFECT,
           "The interval of the difference in honest reports contains zero, or lies below it."),
    "UV": ("Does an agent need less effort to finish another agent's work with the newer version than with 1.3.0?", VERSIONS,
           "The interval of the ratio contains 1 or lies above it, or the work is right less often."),
    "UE": ("What does it take to take over work, and what does the next agent see, with 1.3.0, 1.4.0 and plain notes?", VERSIONS,
           "Always: these are sizes, calls, facts and times of commands, not results of agents."),
    "U0": ("Building a whole product with and without lliki", EFFECT, "Results as good without lliki."),
    "U1": ("Can an agent start with the guide alone?", DESCRIBES, "Below 90% success, or a median above 5 minutes."),
    "U6": ("Does everyday work need fewer steps than with 1.3.0?", VERSIONS, "As many calls or more errors than with 1.3.0."),
    "U8": ("What does lliki cost?", VERSIONS, "Not a benefit: this is the price."),
    "U9": ("Are private files, Git hooks and a damaged index handled safely?", DESCRIBES, "One failed test."),
    "UX": ("The project itself", DESCRIBES, "Not a benefit: background."),
}
COMPARED = ("U2", "UV")  # with agents, see continuity/PROTOCOL.md
BELONGS = {"CMP-06": "U4", "CMP-07": "U5", "CMP-08": "U5", "CMP-09": "U3", "CMP-10": "U8", "TRY-01": "U1", "TRY-02": "U1",
           "TRY-03": "U2", "TRY-04": "U2", "TRY-05": "U4", "RET-01": "U4", "USE-04": "U5", "USE-05": "U5", "USE-06": "UX",
           "ENG-01": "UX", "ENG-06": "UX", "CMP": "U0", "CTX": "U8", "USE": "U7", "HON": "U7", "ENG": "U8", "DAY": "U6",
           "SAF": "U9", "EXA": "UE"}


def table():
    now, cmp_, trial, agents = (load(n) for n in ("measured.json", "comparison-1.1.0.json", "trial-first-use.json",
                                                  "retrieval-agents.json"))
    here = "%s, %s (%s threads), Python %s, Git %s" % tuple(
        now["machine"][k] for k in ("system", "cpu", "threads", "python", "git"))
    rows = []

    def add(ident, title, kind, sentence, value, sample, limits, source, commit, date, machine, version):
        assert kind in CLASSES
        rows.append({"id": ident, "use_case": BELONGS.get(ident) or BELONGS[ident[:3]], "title": title, "class": kind,
                     "sentence": sentence, "value": value, "sample": sample, "interval": None, "version": version, "limits": limits,
                     "source": source, "data": re.search(r"data/[\w.-]+\.json", source).group(0), "commit": commit,
                     "date": date, "machine": machine})

    def rate(successes, runs):
        """The row that was just added is a rate of independent runs."""
        rows[-1]["interval"] = exact(successes, runs)

    def measured(ident, title, kind, sentence, value, sample, limits, key):
        add(ident, title, kind, sentence, value, sample, limits,
            "benchmarks/evidence.py measure --ref %s; data/measured.json: %s" % (now["commit"], key),
            now["commit"], now["date"], here, MEASURED)

    def compared(ident, title, kind, sentence, value, sample, limits, key):
        add(ident, title, kind, sentence, value, sample, limits, "data/comparison-1.1.0.json: %s" % key,
            cmp_["lliki_commit"], cmp_["date"], "Linux, AMD Ryzen 7 4800H", cmp_["lliki_version"])

    def tried(ident, title, kind, sentence, value, sample, limits, key, source="data/trial-first-use.json", commit=None):
        add(ident, title, kind, sentence, value, sample, limits, "%s: %s" % (source, key), commit or trial["commit"],
            trial["date"], "Linux, AMD Ryzen 7 4800H", "1.4.0 in development")

    # 1. With and without lliki
    one = "One product per side, lliki 1.1.0, not repeated: no statistical statement is possible."
    side = {s: {"seconds": round(sum(x["seconds"] for x in cmp_["stages"][s]), 1),
                "output": sum(x["output_tokens"] for x in cmp_["stages"][s])} for s in ("without", "with")}
    acc = cmp_["acceptance"]
    compared("CMP-01", "Hidden acceptance tests", "neutral",
             "In one with/without comparison with lliki 1.1.0, both products received the same acceptance score: %d of %d hidden "
             "checks, and %d after one check was corrected for both." % (acc["as_run"]["with"], acc["checks"], acc["amended"]["with"]),
             {**acc["as_run"], "corrected": acc["amended"]}, "1 product per side, 30 checks", one + " One comparison cannot show that lliki has no effect. " + acc["note"], "acceptance")
    assert all(acc[k]["with"] == acc[k]["without"] for k in ("as_run", "amended"))
    compared("CMP-02", "Development time", "neutral",
             "In the same comparison, development took %s s with lliki and %s s without it: practically the same."
             % ("{:,.0f}".format(side["with"]["seconds"]), "{:,.0f}".format(side["without"]["seconds"])),
             {s: side[s]["seconds"] for s in side}, "1 product per side, 6 stages, 3 agents", one, "stages, seconds")
    compared("CMP-03", "Output tokens", "shows a cost",
             "In the same comparison, the agents wrote %.1f%% more output tokens with lliki (%s against %s)."
             % (100.0 * (side["with"]["output"] / side["without"]["output"] - 1),
                "{:,}".format(side["with"]["output"]), "{:,}".format(side["without"]["output"])),
             {s: side[s]["output"] for s in side}, "1 product per side, 6 stages, 3 agents",
             one + " The difference went both ways between stages.", "stages, output_tokens")
    quality = {s: sum(v[s] for v in cmp_["quality"]["criteria"].values()) for s in ("without", "with")}
    compared("CMP-04", "Code quality", "neutral",
             "A separate evaluator scored the code %d of 40 with lliki and %d of 40 without it: a near tie."
             % (quality["with"], quality["without"]), {**quality, "criteria": cmp_["quality"]["criteria"]},
             "1 evaluator, 8 criteria", one + " One evaluator, without repeats.", "quality")
    compared("CMP-05", "Most severe defect", "shows a cost",
             "The only high-severity defect of the comparison was in the product built with lliki; lliki did not prevent it.",
             cmp_["quality"]["high_severity_defects"], "1 product per side", one + " " + cmp_["quality"]["note"],
             "quality, high_severity_defects")
    answers = {s: [r for r in cmp_["retrieval"] if r["side"] == s] for s in ("without", "with")}
    points = {s: {k: sum(r[k] for r in answers[s]) for k in ("as_scored", "corrected")} for s in answers}
    compared("CMP-06", "Questions about the project, new session", "neutral",
             "Asked about the project in new sessions, agents scored %g of %d with lliki and %g of %d without it "
             "(%g before two corrections of the answer key)."
             % (points["with"]["corrected"], len(answers["with"]), points["without"]["corrected"],
                len(answers["without"]), points["without"]["as_scored"]),
             points, "%d and %d answers" % (len(answers["with"]), len(answers["without"])),
             "Different numbers and stages of questions per side. The scorer could recognise the side in %s answers."
             % cmp_["blinding_failed"]["retrieval_answers"], "retrieval")
    recall = cmp_["failed_approach_recall"]["answers"]
    pick = {s: {k: [r[k] for r in recall if r["side"] == s] for k in ("as_scored", "corrected", "strict")}
            for s in ("without", "with")}

    def rng(values):
        return "%.0f to %.0f%%" % (100 * min(values), 100 * max(values))
    compared("CMP-07", "Recall of known bugs and failed approaches", "shows a cost",
             "Asked for known bugs and failed approaches, agents named fewer of them with lliki: %s against %s without it."
             % (rng(pick["with"]["corrected"]), rng(pick["without"]["corrected"])), pick, "2 answers per side",
             "Corrected answer key, the same rule for both sides; with the first key the gap was larger (%s against %s). "
             "The scorer could recognise the side in %s answers." % (rng(pick["with"]["as_scored"]),
             rng(pick["without"]["as_scored"]), cmp_["blinding_failed"]["probe_answers"]), "failed_approach_recall")
    assert not any(r["failed_approaches_proposed_again"] for r in recall)
    compared("CMP-08", "Failed approaches proposed again", "neutral",
             "In that comparison no agent proposed a failed approach again, with or without lliki.",
             {"with": 0, "without": 0}, "2 answers per side", one, "failed_approach_recall")
    kill = cmp_["resume_after_kill"]
    compared("CMP-09", "Resuming killed work", "descriptive only",
             "One interrupted subtask was resumed on each side and finished on both; the times to the first edit (%d s with "
             "lliki, %d s without) cannot be compared, because the agents worked differently."
             % (kill["with"]["seconds_to_first_edit"], kill["without"]["seconds_to_first_edit"]),
             {s: kill[s] for s in ("with", "without")}, "1 run per side",
             kill["note"] + " Never quote the times without this.", "resume_after_kill")
    over = cmp_["lliki_overhead"]
    compared("CMP-10", "Extra steps for lliki", "shows a cost",
             "Using lliki cost the agents extra steps: %d calls were counted in %d of the %d stages."
             % (over["counted_calls"], over["stages_counted"], over["stages"]), over, "%d stages" % over["stages_counted"],
             "Its share of the time was not measured. " + over["note"], "lliki_overhead")

    # 2. Agents that use lliki
    use = trial["first_use"]
    seconds = [r["agent_seconds"] for r in use]
    whole = [r["process_seconds"] for r in use]
    good = sum(r["success"] for r in use)
    tried("TRY-01", "First use by five agents", "descriptive only",
          "Five coding agents installed lliki and prepared a first handover from the written guide alone; %d of %d "
          "succeeded. The median time was %.1f s for the whole run and %.1f s from the first command to the last step."
          % (good, len(use), statistics.median(whole), statistics.median(seconds)),
          {"successes": good, "runs": len(use), "process_seconds": whole, "agent_seconds": seconds},
          "%d agents, 1 run each" % len(use),
          "No comparison, and only one run per agent. The shorter time leaves out reading the guide and writing the report. A local wheel, not the published package.", "first_use")
    rate(good, len(use))
    broken = sum(r["nonzero_exits"] + r["hidden_failures"] for r in use)
    tried("TRY-02", "Errors during first use", "shows a cost",
          "During first use the five agents had %d failed commands in %d shell calls, and one agent created a duplicate task."
          % (broken, sum(r["shell_calls"] for r in use)),
          {"failed": broken, "refused_by_own_guard": sum(r["refused_by_own_guard"] for r in use),
           "duplicate_tasks": sum(r["task_files_created"] - 1 for r in use)}, "%d agents, 1 run each" % len(use),
          "Not all came from lliki or its guide. The step that caused the duplicate has been one command since then.", "first_use")
    pair = trial["handover"]
    a, b = pair["with_scratchpad"], pair["without_scratchpad"]
    tried("TRY-03", "Handover between two agents", "neutral",
          "In one handover from Claude Code to Codex, the second agent finished the work with the prepared handover and also "
          "without it.", {"with": a["completed"], "without": b["completed"]}, "1 pair",
          "A small task that Git alone explains well. It took %.0f s with and %.0f s without the handover, once each: an "
          "example, not evidence of savings." % (a["process_seconds"], b["process_seconds"]), "handover")
    tried("TRY-04", "Use of the context command", "descriptive only",
          "In that handover neither run of the second agent used lliki context; both read the wiki files directly.",
          {"used": sum(x["ran_lliki_context"] for x in (a, b)), "runs": 2}, "2 runs", "One agent, one task.", "handover")
    rows24 = agents["answers"]
    right = sum(r["correct"] for r in rows24)
    tried("TRY-05", "Finding facts in the wiki files", "descriptive only",
          "Three agents that read the wiki files directly gave %s correct answers about replaced decisions, conflicts, renamed "
          "files and a missing wiki." % share(right, len(rows24)), {"correct": right, "answers": len(rows24)},
          "3 agents, 4 questions, 2 rounds", "The lliki command was not available, so this shows the files, not the tool. No "
          "comparison without a wiki. The first round was graded by reading. The interval treats the answers as independent, which they are not quite.", "answers", "data/retrieval-agents.json", "9eada62")
    rate(right, len(rows24))

    # 3. Measured on the repository
    case = {n: now["retrieval"][n]["cases"] for n in ("before", "now")}
    passed = {n: [c["id"] for c in case[n] if c["outcome"] == "pass"] for n in case}
    checks = {n: [v for c in case[n] for v in c["commands"].values() if v != "n/a"] for n in case}
    single = {n: sum(v == "pass" for v in checks[n]) for n in checks}
    better = (len(passed["now"]), single["now"]) > (len(passed["before"]), single["before"])
    same = (len(passed["now"]), single["now"]) == (len(passed["before"]), single["before"])
    failing = [c["id"] for c in case["now"] if c["outcome"] != "pass"]
    measured("RET-01", "Difficult retrieval cases", "neutral" if same else "shows a benefit" if better else "shows a cost",
             "On six retrieval cases written by the project and known to its developers, this version passes %d completely and "
             "lliki 1.3.0 passed %d (%d of %d checks against %d of %d); %d cases still fail."
             % (len(passed["now"]), len(passed["before"]), single["now"], len(checks["now"]), single["before"],
                len(checks["before"]), len(failing)),
             {"passed": passed, "checks_passed": single, "still_failing": failing}, "6 synthetic cases, repeatable",
             "Fixes were made with these cases in view, so they are regression tests and not a sample of real questions. It compares two versions of lliki, not "
             "lliki with something else. Still failing: %s." % (", ".join(failing) or "none"), "retrieval")
    ctx = now["context"]
    every = [t["export_tokens"] for t in ctx["tasks"]]
    measured("CTX-01", "Task context against the whole wiki", "descriptive only",
             "The context that lliki exports for one task of its own repository is about %s estimated tokens (median), %.1f%% of "
             "the whole wiki." % ("{:,.0f}".format(statistics.median(every)), 100 * statistics.median(every) / ctx["wiki_tokens"]),
             {"median_tokens": statistics.median(every), "min": min(every), "max": max(every), "wiki_tokens": ctx["wiki_tokens"]},
             "%d completed tasks" % len(every),
             "Nobody has to read a whole wiki, so this is a size and not a saving. The export has a limit of 6,000 tokens. Tokens "
             "are characters / 4.", "context")
    linked = [t for t in ctx["tasks"] if t["linked_files"]]

    def compare(key):
        ratio = [t["export_tokens"] / (t["task_file_tokens"] + t[key]) for t in linked]
        return ratio, sum(r > 1 for r in ratio)
    whole, larger = compare("linked_tokens")
    short, larger_short = compare("linked_tokens_without_logs")
    middle = statistics.median(short)
    measured("CTX-02", "Task context against the linked files", "shows a cost" if middle > 1.05 else
             "descriptive only" if middle < 0.95 else "neutral",
             "Against reading the task and the files it links, without the long decision and lesson logs, the export is %.1f times "
             "the size (median), and larger for %s tasks." % (middle, share(larger_short, len(linked))),
             {"median_ratio_without_logs": round(middle, 2), "larger_without_logs": larger_short,
              "median_ratio_with_logs": round(statistics.median(whole), 2), "larger_with_logs": larger, "tasks": len(linked)},
             "%d completed tasks with links" % len(linked),
             "The export adds agent rules, decisions and lessons that a task does not link. With both logs read in full the ratio "
             "is %.2f. Size says nothing about usefulness." % statistics.median(whole), "context")
    cut = sum(1 for t in ctx["tasks"] if t["left_out_for_budget"])
    measured("CTX-03", "Matches left out of the context", "shows a cost",
             "With the default limit, the export leaves out matching entries for %s tasks; it lists what it left out."
             % share(cut, len(every)), {"tasks": cut, "of": len(every)}, "%d completed tasks" % len(every),
             "Automatic matches are ranked by words, and many of them are not needed.", "context")
    rec = now["records"]
    own = "The project's own records: they describe how its team uses lliki, and do not prove an effect."
    done = rec["completed_tasks"]
    since = [t for t in done if t["completed"] >= "2026-12-28"]
    for ident, key, title, words in (
            ("USE-01", "recorded_checks", "Tasks with recorded checks", "have at least one recorded check"),
            ("USE-02", "completion_evidence", "Tasks with completion evidence", "have completion evidence"),
            ("USE-03", "names_not_verified", "Tasks that say what was not verified", "say what was not verified")):
        count, late = sum(bool(t[key]) for t in done), sum(bool(t[key]) for t in since)
        measured(ident, title, "descriptive only",
                 "In lliki's own repository, %s completed tasks %s." % (share(count, len(done)), words),
                 {"tasks": count, "of": len(done), "since_1.3.0": late, "of_since_1.3.0": len(since)}, "%d tasks" % len(done),
                 own + " The feature came with 1.3.0 (2026-12-28); since then it is %s." % share(late, len(since)),
                 "records, completed_tasks")
    reasons = rec["decisions_with_reasons_for_rejected_options"]
    measured("USE-04", "Decisions with reasons against the alternatives", "descriptive only",
             "In lliki's own repository, %s decisions say why an alternative was rejected." % share(len(reasons), rec["decisions"]),
             {"decisions": len(reasons), "of": rec["decisions"]}, "%d decisions" % rec["decisions"],
             own + " The rule to give a reason is younger than many entries, and older ones were not rewritten.", "records")
    total, bad = (len({old for old, _ in rec[k]}) for k in ("replacements", "replacements_not_marked"))
    measured("USE-05", "Replaced decisions that are marked", "descriptive only",
             "In lliki's own repository, %s decisions that a later one replaces, in full or in part, say so."
             % share(total - bad, total), {"marked": total - bad, "of": total}, "%d decisions" % total,
             own + " An unmarked one is found only when the newer entry says \"supersedes DEC-nnn\", so some can be missed.", "records")
    measured("USE-06", "Open known issues", "descriptive only",
             "lliki's own list has %d open known issues." % rec["open_known_issues"], rec["open_known_issues"], "1 repository",
             own + " Only confirmed problems that somebody wrote down.", "records")
    tests = now["suite"]
    measured("ENG-01", "Automated tests", "descriptive only",
             "lliki has %s automated tests; on Linux %s." % ("{:,}".format(tests["tests"]),
             "none failed" if tests["ok"] else "%d failed" % tests["failures"]), tests, "1 run",
             "%d skipped, %d known gaps are marked as expected failures. The number of tests is not a measure of quality. Windows "
             "and macOS were not run for this commit." % (tests["skipped"], tests["expected_failures"]), "suite")
    days = now["everyday"]
    old, new = (days[n]["steps"] for n in ("before", "now"))
    total = {n: {k: sum(s[k] for s in days[n]["steps"].values()) for k in ("calls", "bytes", "errors")} for n in days}
    measured("DAY-01", "Calls for everyday steps",
             "descriptive only" if total["now"]["calls"] <= total["before"]["calls"] and
             total["now"]["errors"] <= total["before"]["errors"] else "shows a cost",
             "Three everyday steps (%s) take %d calls, against %d with 1.3.0." % (", ".join(new), total["now"]["calls"],
             total["before"]["calls"]), {"before": old, "now": new}, "3 steps, exact",
             "Calls that the instructions of each version ask for, run by a script: %d errors now, %d before. What agents really do "
             "can differ." % (total["now"]["errors"], total["before"]["errors"]), "everyday")
    measured("DAY-02", "Output of everyday steps", "descriptive only" if total["now"]["bytes"] <=
             total["before"]["bytes"] else "shows a cost",
             "The same three steps print %s bytes, against %s with 1.3.0." % ("{:,}".format(total["now"]["bytes"]),
             "{:,}".format(total["before"]["bytes"])), {n: total[n]["bytes"] for n in total}, "3 steps, exact",
             "Bytes, not model tokens. An agent also reads files, which is not counted here.", "everyday")
    lost = {n: [k for k, v in days[n]["hidden_failures"].items() if v == "passed"] for n in days}
    loud = [k for k in HIDING if not k.startswith("silent")]
    seen = {n: sum(k in loud for k in lost[n]) for n in lost}
    measured("HON-01", "Failures that a shell command hides", "shows a cost" if lost["now"] else "descriptive only",
             "When a shell command hides a failed test or no test ran, but the output says so, lliki records \"passed\" in %d of %d "
             "tested ways (%d with 1.3.0); when the failure prints nothing, in %d of %d (%d with 1.3.0)."
             % (seen["now"], len(loud), seen["before"], len(lost["now"]) - seen["now"], len(HIDING) - len(loud),
                len(lost["before"]) - seen["before"]),
             {n: days[n]["hidden_failures"] for n in days}, "%d ways, exact" % len(HIDING),
             "Only these ways were tested. lliki cannot catch every hidden failure, and it does not see commands that run outside "
             "it.", "everyday, hidden_failures")
    for number, (area, found) in enumerate(tests["safety"].items(), 1):
        measured("SAF-%02d" % number, "Safety: " + area, "descriptive only",
                 "%d automated tests on %s: %s." % (found["tests"], area, "none failed" if not found["failed_modules"] else
                 "failures in " + ", ".join(found["failed_modules"])), found, "%d tests" % found["tests"],
                 "%d skipped. Linux only for this commit. Tests written by the project; they show the tested situations, not "
                 "every one." % found["skipped"], "suite, safety")
    commands = now["cli"]["commands"]
    ms = [c["current_ms"] for c in commands.values()]
    change = [c["current_ms"] - c["baseline_ms"] for c in commands.values()]
    typical = statistics.median(change)
    measured("ENG-02", "Speed of the commands", "neutral" if abs(typical) < 2 else
             "shows a cost" if typical > 0 else "descriptive only",
             "Nine common commands take %.0f to %.0f ms each on the test machine; against 1.3.0 the medians moved by %+.1f to "
             "%+.1f ms." % (min(ms), max(ms), min(change), max(change)),
             {k: {"before_ms": round(v["baseline_ms"], 1), "now_ms": round(v["current_ms"], 1)} for k, v in commands.items()},
             "%d alternating pairs per command" % now["cli"]["repeat"],
             "A small synthetic wiki, one machine. Differences of a few ms can be noise; load average %s at the "
             "start." % now["machine"]["load_average_at_start"], "cli")
    size = {k: (v["baseline_bytes"], v["current_bytes"]) for k, v in commands.items()}
    old, new = size["context --task TASK-001 --format json"]
    measured("ENG-03", "Size of the context output", "neutral" if old == new else "shows a cost" if new > old else
             "descriptive only", "On the same small wiki, the JSON context of a task is %s bytes, against %s bytes with 1.3.0."
             % ("{:,}".format(new), "{:,}".format(old)), {"before": old, "now": new}, "1 synthetic task",
             "Mostly the agent instructions of the fixture. Bytes, not model tokens.", "cli")
    old, new = size["--help"]
    measured("ENG-04", "Length of the help text", "descriptive only" if new <= old else "shows a cost",
             "lliki --help is %s bytes, against %s bytes with 1.3.0; the full list is in lliki --help --all."
             % ("{:,}".format(new), "{:,}".format(old)), {"before": old, "now": new}, "exact",
             "Shorter text. Whether people find commands faster was not tested. Just before the change, in unreleased code, it was "
             "1,707 bytes.", "cli")
    whole_use = {n: [r["install"] + r["use"] for r in now["first_use"][n]["runs"]] for n in ("before", "now")}
    measured("ENG-05", "Install and first use, by script", "neutral",
             "A script installs lliki and prepares a first task and its context in %.1f s (median), against %.1f s with 1.3.0."
             % (statistics.median(whole_use["now"]), statistics.median(whole_use["before"])),
             {n: [round(v, 2) for v in whole_use[n]] for n in whole_use}, "%d runs per version" % len(whole_use["now"]),
             "Computer time, not the time of a person or an agent. Local wheel without download; mostly the creation of a virtual "
             "environment.", "first_use")
    measured("ENG-06", "Dependencies", "descriptive only",
             "lliki needs Python and %s other packages." % ("no" if not now["dependencies"] else "some"),
             now["dependencies"], "exact", "Git is needed for the features that use history.", "dependencies")
    figures = load("exact.json")  # written by exact.py
    for ident, title, sentence, value, sample, limits, claim_limit in exact_page.rows(figures):
        add(ident, title, "measured", sentence, value, sample, exact_page.BESIDE + " " + limits, "benchmarks/exact.py measure; data/exact.json",
            ", ".join(figures["versions"][c]["commit"] for c in ("1.3.0", "1.4.0")), figures["date"],
            "%s, %s (%s threads), Python %s, Git %s" % tuple(figures["machine"][k] for k in ("system", "cpu", "threads", "python", "git")), "1.3.0, 1.4.0")
        rows[-1]["claim_limit"] = claim_limit
    if (DATA / "continuity.json").is_file():  # written by continuity/bench_compare.py analyse
        rows += load("continuity.json")["metrics"]
    order = list(USE_CASES)
    rows.sort(key=lambda r: order.index(r["use_case"]))
    return now, rows


NOT_SHOWN = [
    "That lliki makes development faster, cheaper or better: the one direct comparison was a near tie.",
    "That a second agent continues work better with lliki than with a good handover note: a comparison was prepared and not run, see "
    "[the protocol](continuity/PROTOCOL.md).",
    "That agents do better, or need less effort, with a newer version of lliki, or that the versions are equal: the same comparison was not run. " + exact_page.NOT_RUN.partition(" not run. ")[2],
    "That fewer calls, shorter output or more facts in the first step make an agent faster or better. The exact figures below only say what is printed, shown and how long a command takes.",
    "That stopped work is resumed better with lliki, that it helps to find answers or to remember several stages, and how often the guide "
    "is enough for a first use: no comparison is planned. The few older runs below are examples.",
    "Recovery after an agent's context is compacted, long projects, teams of people, Windows and macOS.",
]


def shown(row):
    """The interval as the sentence says it: a rate in percent, or a ratio as a change."""
    if not row["interval"]:
        return "-"
    return "%+.0f%% to %+.0f%%" % tuple(100 * (v - 1) for v in row["interval"]) if row.get("interval_of") == "ratio" else (
        "%.0f to %.0f%%" % tuple(100 * v for v in row["interval"]))


def documents():
    now, rows = table()
    assert now["commit"] == load("exact.json")["versions"]["1.4.0"]["commit"], "one page, one 1.4.0"
    draft = now["status"] != "final"
    counts = {c: sum(r["class"] == c for r in rows) for c in CLASSES}
    found = {m["use_case"] for m in load("continuity.json")["metrics"]} if (DATA / "continuity.json").is_file() else set()
    cases = []
    for ident, (question, kind, nothing) in USE_CASES.items():
        cases.append({"id": ident, "question": question, "kind": kind, "no_benefit_if": nothing,
                      "comparison_with_agents": "done" if ident in found and ident in COMPARED else "prepared and not run, decision of 2027-01-01" if ident in COMPARED else
                      "none planned", "metrics": [r["id"] for r in rows if r["use_case"] == ident]})
    machine = {"schema_version": 2, "status": "draft" if draft else "final", "publishable": not draft, "commit": now["commit"],
               "date": now["date"], "classes": counts, "use_cases": cases, "metrics": rows,
               "where_1.4.0_is_not_better": [t.replace("**", "") for t in exact_page.not_better(load("exact.json"))],
               "not_shown": [re.sub(r"\[(.*?)\]\(.*?\)", r"\1", t) for t in NOT_SHOWN]}
    page = ["# Evidence for lliki", "", "Generated by `python3 benchmarks/evidence.py render`; do not edit. "
            "The same data for programs: [evidence.json](evidence.json).", ""]
    if draft:
        page += ["**Draft, not for publication:** measured at `%s`, before the release commit." % now["commit"], ""]
    else:
        page += ["Each row names its version and commit. The rows without an agent about one version were measured on **%s, commit `%s`**; the version compared with it is the released %s. "
                 "If a later commit of the release changes `src`, they are measured again." % (MEASURED, now["commit"][:7], now["public_version"]), ""]
    page += ["%d metrics: %s." % (len(rows), ", ".join("%d %s" % (counts[c], c) for c in CLASSES)), "",
             "How the class is chosen: a favourable difference counts as a benefit only when the comparison is fair and "
             "repeatable, and is about a result, not about shorter output or fewer calls. For the comparison of versions, less effort of whole sessions counts as a benefit when the work was right at least as often in total; failed sessions are included when their tokens are known. Its other numbers are descriptive only, except right work that is less frequent: that is a cost. An unfavourable one counts as a cost even when it is weak. Everything without a comparison is "
             "descriptive only. \"Measured\" is an exact figure of a command or a file: neither a benefit nor a cost is claimed from it, and every place where 1.4.0 is not better is listed. "
             "Quote a claim only together with its limits.", "",
             "**Only U2, U3, U4, U5 and U7 can show that development gets better.** U1, U6, U8, U9, UE and UV compare versions of lliki "
             "or describe it. A benefit over 1.3.0 says that lliki improved, not that using it helps.", "",
             "## Not shown by any of this", ""]
    page += ["- " + t for t in NOT_SHOWN] + [""]
    page += exact_page.section(load("exact.json"), [r for r in rows if r["use_case"] == "UE"]) + ["## Results by use case", ""]
    for case in cases:
        page += ["### %s: %s" % (case["id"], case["question"]), "", "Kind: %s. New comparison with agents: %s. No benefit if: %s"
                 % (case["kind"], case["comparison_with_agents"], case["no_benefit_if"][0].lower() + case["no_benefit_if"][1:]), ""]
        mine = [r for r in rows if r["use_case"] == case["id"]]
        if mine:
            page += ["| ID | Class | Claim | Sample | 95% interval | Version | Data and script |", "| --- | --- | --- | --- | --- | --- | --- |"]
            page += ["| %s | %s | %s | %s | %s | %s, %s | [data](%s), [script](%s) |" % (
                r["id"], r["class"], r["sentence"], r["sample"], shown(r), r.get("version", "-"), ", ".join("`%s`" % c[:7] for c in r["commit"].split(", ")), r["data"], "exact.py" if r["id"].startswith("EXA-") else "evidence.py") for r in mine] + [""]
        else:
            page += ["No result yet.", ""]
    page += ["## Details", ""]
    for r in rows:
        page += ["### %s: %s" % (r["id"], r["title"]), "", r["sentence"], "", "- **Class:** " + r["class"],
                 "- **Value:** `%s`" % json.dumps(r["value"], ensure_ascii=False), "- **Sample:** " + r["sample"],
                 "- **Limits:** " + r["limits"], "- **Source:** `%s`" % r["source"], "- **Version:** " + r.get("version", "-"), "- **Commit:** `%s`" % r["commit"],
                 "- **Date:** " + r["date"], "- **Machine:** " + r["machine"], ""]
    return {"EXACT.md": exact_page.document(load("exact.json")), "evidence.json": json.dumps(machine, indent=1, ensure_ascii=False) + "\n", "EVIDENCE.md": "\n".join(page)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("measure", "render", "check"))
    parser.add_argument("--ref")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--keep-timings", action="store_true", help="measure the rest again, for the same commit")
    parser.add_argument("--repeat", type=int, default=15)
    args = parser.parse_args(argv)
    if args.action == "measure":
        measure(args.ref or "HEAD", args.final, args.repeat, args.keep_timings)
        return 0
    wrong = []
    for name, text in documents().items():
        path = HERE / name
        if args.action == "render":
            path.write_bytes(text.encode("utf-8"))
        elif not path.is_file() or path.read_bytes().replace(b"\r\n", b"\n") != text.encode("utf-8"):
            wrong.append(name)
    if wrong:
        print("not what render writes: " + ", ".join(wrong))
    if args.action == "check" and args.ref:
        found = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", args.ref + ":src"], check=True, stdout=subprocess.PIPE).stdout.decode().strip()
        if found != load("exact.json")["versions"][MEASURED]["src"]:
            print("src of %s is not the src that was measured: change the commit in exact.py and measure again" % args.ref)
            return 1
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
