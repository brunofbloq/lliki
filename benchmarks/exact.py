"""Exact figures for lliki 1.3.0, 1.4.0 and plain notes: what taking over work prints, shows and takes. No agent, no model.

    python3 benchmarks/exact.py measure    # writes data/exact.json; start it on an idle computer, the timings run first and alone
    python3 benchmarks/exact.py check      # measures all but the timings again, exit 1 when something differs from data/exact.json

Linux with bubblewrap only, about two minutes. The versions are wheels with a recorded hash.
In this file and in ``continuity/``, ``v150`` is what is released as 1.4.0, and ``v140`` an earlier state that was never released; ``NAMES`` gives the public names.

* ``take_over``: the six situations of ``tests/bench_handover.py`` of the 1.4.0 commit. That file builds them for lliki; ``Notes`` here builds
  the same work with plain notes. Every condition follows its own instructions, and every call quotes the sentence that asks for it; a call
  that no sentence asks for is marked. The two files that the task names are read in every condition. ``shortest`` is the cheapest choice out of a fixed list of calls that shows every fact that any call
  of this list can show, found by trying all choices.
* ``scenarios``: the facts of the 12 scenarios of the comparison, counted from the rows of ``scenarios/facts.json`` after they were built again.
* ``seconds``: lliki's own commands in a take-over, the versions in turn.
"""
import argparse
import datetime
import itertools
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "continuity"))
import bench_scenarios  # noqa: E402

FILE = HERE / "data" / "exact.json"
CONDITIONS = bench_scenarios.CONDITIONS  # v130, v140, v150, notes
# What is measured as 1.4.0; scenarios.json keeps the commit of the prepared comparison. When a later commit of the release changes src, put it here
# and measure again, here and with evidence.py. `evidence.py check --ref COMMIT` compares src; changes outside src do not count.
CONDITIONS["v150"].update(commit="66be2cb5b5fa", wheel_sha256="6987f2cf810837ce19233d3a9591c5caf399acec07ca4f670a18cafeac0843a4", name="1.4.0")
NAMES = {"v130": "1.3.0", "v150": "1.4.0", "notes": "plain notes", "v140": "earlier development state, never released", "notes, handover committed": "plain notes, handover committed",
         "may go against 1.5.0": "may go against the newer version", "1.4.0, before the version number was changed": "earlier development state, never released"}
LLIKI = [c for c in CONDITIONS if c != "notes"]
COMMITTED = "notes, handover committed"  # only where the handover is in another working copy
ELSEWHERE = ("linked-worktree", "clone-other-machine")
TASK, TITLE = "TASK-001", "Measure handover"
ROUNDS = 21
SOURCE = "src/widget.py"  # the task says: Read [[docs/focus-note]] and `src/widget.py`
FOLDER = "<BASE>/repo"  # where the other working copy is: `git worktree list` says it
# The sentence of AGENTS.md, which every `lliki init` writes, for each call that CLAUDE.md asks for.
OLDER = {"read the scratchpad": "read `wiki/tasks/scratchpad.md` first.", "git log": "verify the snapshot", "git status": "verify the snapshot", "read the task": "read that task",
         "read the wiki index": "start from `wiki/wiki-index.md` and follow only relevant links.", "read the tasks index": "Follow named folder indexes before scanning folders.",
         "read the named files": "load only relevant focus files", "check status": "before repeating one, `lliki task verify status <id>` shows whether it still holds",
         "task summary": "summarise a change for its reviewer: `lliki task summary <id>`"}
LINKS = "start from `wiki/wiki-index.md` and follow only relevant links."  # for a task that no scratchpad names
NEWER = {"context view": "Take over: `lliki context --no-json`", "read the task": "read the files it names", "read the named files": "read the files it names",
         "task summary": "summarise: `lliki task summary <id>`"}
GIT = {"log": ["git", "log", "--oneline", "-5"], "status": ["git", "status", "--short"]}


def load_handover(out):
    """``tests/bench_handover.py`` of the 1.4.0 commit, as it stands there, with one change for 1.3.0."""
    folder = out / "handover" / "tests"
    folder.mkdir(parents=True)
    for name in ("bench_handover.py", "isolation.py"):
        (folder / name).write_bytes(subprocess.run(["git", "-C", str(HERE.parent), "show", "%s:tests/%s" % (CONDITIONS["v150"]["commit"], name)],
                                                   check=True, stdout=subprocess.PIPE).stdout)
    sys.path.insert(0, str(folder))
    import bench_handover
    original = bench_handover._cli

    def cli(env, cwd, *argv, **more):
        """1.3.0 has no ``capture``: there the failed command is recorded as a check, the place that its instructions name for a result."""
        if argv[:2] == ("capture", "record") and Path(env["PYTHONPATH"]).name == "v130":
            argv, more = ("task", "verify", "run", TASK, "--shared", "--", *bench_handover._CAPTURED_COMMAND.split()), {"check": False}
        return original(env, cwd, *argv, **more)
    bench_handover._cli = cli
    return bench_handover


# --- the same work with plain notes ----------------------------------------------------------

class Notes:
    """The situations of ``bench_handover.py`` with the files that ``continuity/conditions/notes/AGENTS.md`` asks for."""
    def __init__(self, tool):
        self.tool = tool

    def check(self, env, repo, command, result):
        commit = self.tool._git(env, repo, "rev-parse", "--short=12", "HEAD").stdout.decode().strip()
        path = repo / "docs/CHECKS.md"
        text = path.read_text(encoding="utf-8").rstrip("\n")
        self.tool._write(repo, "docs/CHECKS.md", "%s\n%s- `%s`: %s at `%s`\n" % (text, "" if "\n- `" in text else "\n", command, result, commit))

    def build(self, name, base, committed):
        tool, repo, env = self.tool, base / "repo", self.tool.env_for(base, base / "nothing")
        large, source = name == "large-handover", HERE / "continuity/conditions/notes"
        shutil.copytree(str(source), str(repo))
        tool._git(env, repo, "init", "-q", "-b", "main")
        if large:  # the same decisions and documents as in the wiki, in docs/
            (repo / "wiki/docs").mkdir(parents=True)
            tool._write_large_decisions(repo, tool.LARGE_DECISIONS_BYTES, tool.LARGE_DECISIONS_ENTRIES)
            tool._write_large_docs(repo)
            shutil.move(str(repo / "wiki/decisions.md"), str(repo / "docs/decisions.md"))
            for path in sorted((repo / "wiki/docs").iterdir()):
                shutil.move(str(path), str(repo / "docs" / path.name))
            shutil.rmtree(str(repo / "wiki"))
        else:
            tool._write(repo, "docs/focus-note.md", tool.FOCUS_BODY)
        tool._write(repo, "src/widget.py", "VALUE = 'widget v1'\n")
        tool._write(repo, tool.WATCHED_FILE, "VALUE = 'watched v1'\n")
        tool._commit(env, repo, "seed handover fixture")
        tool._git(env, repo, "checkout", "-q", "-b", "feature/handover")
        body = tool.LARGE_TASK_BODY if large else tool.TASK_BODY.partition("\n# Result")[0]
        body = "# Task: %s\n\n%s" % (TITLE, body.replace("[[docs/focus-note]]", "`docs/focus-note.md`").replace("\n# ", "\n## ").replace("# Goal", "## Goal", 1))
        tool._write(repo, "docs/TASK.md", tool._pad_to_bytes(body, tool.LARGE_TASK_BYTES, "detail") if large else body)
        tool._commit(env, repo, "start the task")
        tool._write(repo, "src/widget.py", "VALUE = 'widget v2'\n")
        tool._commit(env, repo, "COMMIT-135-ECHO change the widget")
        self.check(env, repo, "python -c \"print('check passed')\"", "passed")
        self.check(env, repo, 'python -c "%s"' % tool._FAILED_COMMAND, "failed")
        tool._commit(env, repo, "record the checks")
        tool._write(repo, tool.WATCHED_FILE, "VALUE = 'watched v2'\n")
        tool._commit(env, repo, "change the watched file")
        self.check(env, repo, tool._CAPTURED_COMMAND, "failed")
        review = name == "review-finished-task"
        if name != "stopped-before-note":
            tool._write(repo, "docs/HANDOVER.md", "# Handover\n\nRequest: %s\n\n## Done\n\nThe widget change is in and one check failed.\n\n## Not committed\n\n%s\n\n"
                        "## Next step\n\nNEXT-135-CHARLIE: fix the failed check, then rerun the outdated one.\n\n"
                        "## Open problems\n\nBLOCKER-135-DELTA: waiting for the review of the widget change.\n"
                        % (TITLE, "Nothing." if review else "`%s`" % tool.UNCOMMITTED_FILE))
        if review or committed:
            tool._commit(env, repo, "finish the task" if review else "hand over")
        if not review:
            tool._write(repo, tool.UNCOMMITTED_FILE, "uncommitted work\n")
        if name == "linked-worktree":
            tool._git(env, repo, "worktree", "add", "-q", "-b", "teammate-135", str(base / "other-worktree"), "HEAD")
            return base / "other-worktree", env
        if name == "clone-other-machine":
            tool._git(env, repo, "clone", "-q", str(repo), str(base / "clone"))
            return base / "clone", env
        return repo, env


def read(label, path, instruction="", reason=""):
    return {"kind": "read", "label": label, "path": path, "instruction": instruction, "assumed": not instruction, "assumed_reason": reason, "source": "AGENTS.md"}


def command(label, argv, reason):
    return {"kind": "command", "label": label, "argv": argv, "instruction": "", "assumed": True, "assumed_reason": reason, "source": "AGENTS.md"}


def notes_calls(name):
    """What the notes' own AGENTS.md says to read, and what an agent needs although no sentence says so."""
    task = read("read the task", "docs/TASK.md", reason="AGENTS.md says that it is the task in work, not when to read it")
    git = [command("git log", GIT["log"], "an agent needs to see the commits"), command("git status", GIT["status"], "an agent needs to see uncommitted files")]
    checks = read("read the checks", "docs/CHECKS.md", reason="AGENTS.md says that it is the log of the checks, not when to read it")
    named = [read("read the focus doc", "docs/focus-note.md", reason="the task names it"), read("read the source", SOURCE, reason="the task names it")]
    if name == "review-finished-task":  # a review does not continue the work, so no condition reads its first step: not the handover, the scratchpad or `lliki context`
        return [task, checks] + git + named
    return [read("read the handover", "docs/HANDOVER.md", "Read it first when you continue work."), task,
            read("read the decisions", "docs/decisions.md", "Read it before you change behaviour."), checks] + git + named


def lliki_calls(tool, contract, name):
    """The list of ``bench_handover.py`` for this version, without the instructions themselves, and with both files that the task names, also in a review."""
    listed = [dict(c) for c in tool.choose_profile(contract)["calls_by_scenario"][name] if c.get("path") != "CLAUDE.md"]
    new = any(c["label"] == "context view" or c["instruction"].startswith("summarise: ") for c in listed)
    task = next(c for c in listed if c["label"] == "read the task")
    focus = next((c for c in listed if c["label"] == "read the focus doc"), {**task, "label": "read the focus doc", "path": tool.FOCUS_DOC})
    resumed = any(c["label"] == "read the scratchpad" for c in listed)
    listed = [c for c in listed if c["label"] != "read the focus doc"] + [focus, {**focus, "label": "read the source", "path": SOURCE}]
    for call in listed:
        label = "read the named files" if call["label"] in ("read the focus doc", "read the source") else call["label"]
        if not call.get("assumed"):
            call["default"] = NEWER[label] if new else LINKS if label in ("read the task", "read the named files") and not resumed else OLDER[label]
    return listed


# --- the shortest way ------------------------------------------------------------------------

def pool(condition, name):
    """``{key: (call, what must be known first)}``: everything that a careful agent could use to take over, in this version."""
    def r(path):
        return {"kind": "read", "label": "read " + path, "path": path}

    def c(*argv):
        return {"kind": "command", "label": " ".join(argv), "argv": list(argv)}
    linked = {"worktrees": (c("git", "worktree", "list"), ""), "other status": (c("git", "-C", "../repo", "status", "--short"), FOLDER)}
    calls = {"log": (c(*GIT["log"]), ""), "status": (c(*GIT["status"]), "")}
    if condition == "notes":
        calls.update({n: (r("docs/%s.md" % n), "") for n in ("HANDOVER", "TASK", "CHECKS")})
        linked.update({"other " + n: (r("../repo/docs/%s.md" % n), FOLDER) for n in ("HANDOVER", "CHECKS")})
        return {**calls, **(linked if name == "linked-worktree" else {})}
    # An agent must know the number of the task before it can ask for it. A reviewer has it.
    known = "" if name == "review-finished-task" else TASK
    calls.update({"note": (r("wiki/tasks/scratchpad.md"), ""), "index": (r("wiki/tasks/tasks-index.md"), ""), "list": (c("lliki", "task", "list"), ""),
                  "context": (c("lliki", "context", *(["--no-json"] if condition == "v150" else [])), ""),
                  "task": (r("wiki/tasks/TASK-001-measure-handover.md"), known), "checks": (c("lliki", "task", "verify", "status", TASK), known),
                  "summary": (c("lliki", "task", "summary", TASK), known), "export": (c("lliki", "context", "--task", TASK), known)})
    linked["other note"] = (r("../repo/wiki/tasks/scratchpad.md"), FOLDER)
    if condition != "v130":
        calls["captures"] = (c("lliki", "capture", "list"), "")
        linked["other captures"] = (c("lliki", "capture", "list", "--root", "../repo"), FOLDER)
    return {**calls, **(linked if name == "linked-worktree" else {})}


def output(tool, call, cwd, env, base):
    if call["kind"] == "read":
        path = cwd / call["path"]
        return path.read_text(encoding="utf-8") if path.is_file() else ""
    done = tool._call_paths(env, cwd, call["argv"])
    if done.returncode:
        raise SystemExit("%s ends with %d: %s" % (call["label"], done.returncode, done.stderr.decode()[-300:]))
    return tool.normalize_output((done.stdout + done.stderr).decode("utf-8"), base)


def present(tool, name, texts):
    return {k: v for k, v in tool.evaluate_facts(texts, tool.NOT_APPLICABLE.get(name, ())).items() if v != "not applicable"}


def summary(tool, name, calls, texts, more):
    size = sum(len(t.encode("utf-8")) for t in texts)
    facts = present(tool, name, texts)
    return {"calls": len(calls), **more, "bytes": size, "estimated_tokens": round(size / 4), "facts": facts, "facts_present": sum(v == "present" for v in facts.values()),
            "facts_of": len(facts)}


def shortest(tool, condition, name, cwd, env, base):
    calls = pool(condition, name)
    texts = {k: output(tool, call, cwd, env, base) for k, (call, _) in calls.items()}
    shows = {k: {f for f, v in present(tool, name, [t]).items() if v == "present"} for k, t in texts.items()}
    target, best = set().union(*shows.values()), None
    for count in range(1, len(calls) + 1):
        for chosen in itertools.combinations(calls, count):
            learned = "".join(texts[k] for k in chosen if not calls[k][1])
            if set().union(*(shows[k] for k in chosen)) != target or any(calls[k][1] not in learned for k in chosen):
                continue
            size = sum(len(texts[k].encode("utf-8")) for k in chosen)
            if best is None or size < best[0]:
                best = (size, chosen)
    chosen = best[1]
    return {**summary(tool, name, chosen, [texts[k] for k in chosen], {}), "list": [
        {"call": calls[k][0]["label"], "bytes": len(texts[k].encode("utf-8"))} for k in chosen]}


def take_over(tool, sources, out):
    """Part A. ``(results, {condition: size of the instruction files}, folders for the timings)``."""
    def one(job):
        condition, name = job
        base = out / "situations" / condition.replace(" ", "-").replace(",", "") / name
        base.mkdir(parents=True)
        plain = condition not in LLIKI
        cwd, env = Notes(tool).build(name, base, condition == COMMITTED) if plain else tool.build_scenario(name, base, sources[condition])
        default = (cwd / "AGENTS.md").read_text(encoding="utf-8")
        contract = default if plain else (cwd / "CLAUDE.md").read_text(encoding="utf-8")
        calls = notes_calls(name) if plain else lliki_calls(tool, contract, name)
        for call in calls:
            for text, said in ((contract, call["instruction"]), (default, call.get("default", ""))):
                if tool._normalized(said) not in tool._normalized(text):
                    raise SystemExit("%s: its instructions do not say: %s" % (condition, said))
        texts = [output(tool, call, cwd, env, base) for call in calls]
        own = summary(tool, name, calls, texts, {"asked": sum(not c.get("assumed") for c in calls)})
        own.update(bytes_with_agents_md=own["bytes"] + len(default.encode("utf-8")), bytes_with_claude_md=own["bytes"] + len(contract.encode("utf-8")), list=[
            {"call": " ".join(call["argv"]) if "argv" in call else "read " + call["path"], "bytes": len(text.encode("utf-8")),
             **({"not_asked_for": call["assumed_reason"]} if call.get("assumed") else {"instruction": call["instruction"], **({"instruction_in_agents_md": call["default"]} if "default" in call else {})})} for call, text in zip(calls, texts)])
        files = {n: (cwd / n).stat().st_size for n in ("CLAUDE.md", "AGENTS.md") if (cwd / n).is_file()}
        return condition, name, {"as_instructed": own, "shortest": shortest(tool, "notes" if plain else condition, name, cwd, env, base)}, files, (cwd, env)
    jobs = [(c, n) for n in tool.SCENARIOS for c in CONDITIONS] + [(COMMITTED, n) for n in ELSEWHERE]
    with ThreadPoolExecutor(4) as workers:
        done = list(workers.map(one, jobs))
    results = {n: {c: got for c, m, got, _, _ in done if m == n} for n in tool.SCENARIOS}
    return results, {c: files for c, _, _, files, _ in done}, {(c, n): place for c, n, _, _, place in done}


# --- the 12 scenarios ------------------------------------------------------------------------

STEP = {"v130": "wiki/tasks/scratchpad.md", "v140": "wiki/tasks/scratchpad.md", "v150": "lliki context --no-json", "notes": "docs/HANDOVER.md"}
READS = {"v130": ("TASK-001",), "v140": ("TASK-001",), "v150": ("TASK-001",), "notes": ("TASK.md", "CHECKS.md", "decisions.md")}  # then, by its instructions
FIRST, THEN, ONLY, NOWHERE = "first step", "later step of the instructions", "only elsewhere", "not recorded"


def scenarios(rows):
    """Part B: where each fact stands for the next agent, from the rows that ``bench_scenarios.py`` made."""
    def one(scenario, condition):
        got = {part: dict(rows[str(scenario["id"])][condition][part]) for part in ("facts", "printed")}
        facts, shown = got["facts"], got["printed"]
        checks = " ".join(v for k, v in facts.items() if k.startswith("recorded check"))
        named = shown["named by `lliki context`" if condition == "v150" else "named in the note in `repo`"].split(", ")
        place = {"title of the request": facts["goal of the request"], "last commit of the work": "Git", "next step": facts["note: the next step"],
                 "file with uncommitted work": next((v if k.endswith("repo") else v + " in another worktree" for k, v in facts.items()
                                                     if k.startswith("not committed in") and v != "nothing"), ""),
                 "a failed check": checks if "**failed" in checks else "", "the detail": next((v for k, v in facts.items() if k.startswith("the detail")), ""),
                 "the decision": next((v for k, v in reversed(list(facts.items())) if k.startswith("decision ")), ""),
                 "the known problem": next((v for k, v in facts.items() if k.startswith("known problem")), ""),
                 "a skipped check": checks if "skipped" in checks else "", "that no test covers the new file": ""}
        asked = shown["asked for here"].split(", ")
        asked += [n for n, here in (("next step", not scenario["note"]), ("a skipped check", scenario["state"]["skipped before"] != "none"),
                                    ("that no test covers the new file", scenario["id"] == 12)) if here]
        found = {}
        for name in asked:
            text = place[name]
            if name in named:  # for a skipped check, `lliki context` of 1.4.0 says only "1 says skipped" and not which, so this is no fact shown there
                found[name] = FIRST
            elif not text or text in ("not written", "nowhere"):
                found[name] = NOWHERE
            else:  # a file of the other worktree is not read by the instructions of any condition
                mine = [p for p in text.split(", ") if p.startswith("repo/") or p.startswith("Git")]
                found[name] = THEN if any((p.startswith("Git") and "another worktree" not in p) or any(r in p for r in READS[condition]) for p in mine) else ONLY
        return found
    table = [{"id": s["id"], "title": s["title"], "expectation": s["expectation"], "facts": {c: one(s, c) for c in CONDITIONS}} for s in bench_scenarios.SCENARIOS]
    for row in table:
        assert len({tuple(f) for f in row["facts"].values()}) == 1  # the same list for all
    count = {c: {w: sum(v == w for row in table for v in row["facts"][c].values()) for w in (FIRST, THEN, ONLY, NOWHERE)} for c in CONDITIONS}
    return {"first_step": STEP, "count": count, "facts": sum(count["notes"].values()), "scenarios": table}


# --- time ------------------------------------------------------------------------------------

def seconds(tool, places):
    """Part C: every lliki command that the instructions ask for, the versions in turn, each time in another order. Nothing else runs."""
    jobs = []
    for name in tool.SCENARIOS:
        for condition in LLIKI:
            cwd, _ = places[(condition, name)]
            calls = lliki_calls(tool, (cwd / "CLAUDE.md").read_text(encoding="utf-8"), name)
            jobs.append((name, condition, [c["argv"] for c in calls if c.get("argv", [""])[0] == "lliki"]))
    for _ in range(90):  # until the work before has left the load average
        if os.getloadavg()[0] < 0.7:
            break
        time.sleep(1)
    load, got = os.getloadavg()[0], {}
    for turn in range(ROUNDS + 1):  # the first one fills the caches and is not counted
        for at in range(len(jobs)):
            name, condition, commands = jobs[(at + turn) % len(jobs)]
            cwd, env = places[(condition, name)]
            begin = time.perf_counter()
            for argv in commands:
                tool._call_paths(env, cwd, argv)
            if turn:
                got.setdefault((name, condition), []).append(time.perf_counter() - begin)
        begin = time.perf_counter()
        subprocess.run([sys.executable, "-c", "pass"], check=True)
        if turn:
            got.setdefault(("python", ""), []).append(time.perf_counter() - begin)

    def numbers(values):
        quarter = statistics.quantiles(values, n=4)
        return {"median_ms": round(1000 * statistics.median(values)), "middle_half_ms": [round(1000 * quarter[0]), round(1000 * quarter[2])],
                "range_ms": [round(1000 * min(values)), round(1000 * max(values))]}
    return {"runs": ROUNDS, "load_average_at_start": round(load, 2), "load_average_at_end": round(os.getloadavg()[0], 2),
            "python_alone": numbers(got[("python", "")]), "take_over": {name: {
                c: {"commands": [" ".join(a) for a in commands], **numbers(got[(name, c)])} for n, c, commands in jobs if n == name} for name in tool.SCENARIOS}}


def machine():
    cpu = next(line.partition(":")[2].strip() for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines() if line.startswith("model name"))
    return {"system": platform.system(), "cpu": cpu, "threads": os.cpu_count(), "python": platform.python_version(),
            "git": subprocess.run(["git", "--version"], stdout=subprocess.PIPE, check=True).stdout.decode().split()[2]}


def public(value):
    """The same data with the public names, in the keys and in the values."""
    if isinstance(value, dict):
        return {NAMES.get(k, k): public(v) for k, v in value.items()}
    return [public(v) for v in value] if isinstance(value, (list, tuple)) else NAMES.get(value, value) if isinstance(value, str) else value


def recorded(rows):
    """The fact table without the version number, which changes at a release."""
    return {i: {c: {part: [r for r in found if r[0] != "`lliki --version`"] for part, found in got[c].items() if part != "edits"} for c in got} for i, got in rows.items()}


def source_hash(commit):
    """Git's hash of everything in ``src`` at a commit."""
    return subprocess.run(["git", "-C", str(HERE.parent), "rev-parse", "--verify", commit + ":src"], stdout=subprocess.PIPE, check=True).stdout.decode().strip()


def measure(timed):
    with tempfile.TemporaryDirectory(prefix="exact-") as temp:
        out = Path(temp)
        bench_scenarios.versions(out)  # stops when a wheel has not the recorded hash
        CONDITIONS["v150"]["src"] = source_hash(CONDITIONS["v150"]["commit"])
        sources = {}
        for name in LLIKI:
            sources[name] = out / "sources" / name
            with zipfile.ZipFile(str(next((out / "versions" / name / "dist").glob("*.whl")))) as wheel:
                wheel.extractall(str(sources[name]))
        environment = dict(os.environ)
        tool = load_handover(out)  # its isolation changes the environment of this process
        result, instructions, places = take_over(tool, sources, out)
        time_of = seconds(tool, places) if timed else None
        os.environ.clear()
        os.environ.update(environment)
        rows, problems = bench_scenarios.table(out)
        if recorded(json.loads(json.dumps(rows))) != recorded(json.loads((HERE / "continuity/scenarios/facts.json").read_text(encoding="utf-8"))):
            problems.append("scenarios/facts.json is not what the versions show now")
        if problems:
            raise SystemExit("\n".join(problems))
    return public({"schema_version": 1, "date": datetime.date.today().isoformat(), "machine": machine(), "versions": CONDITIONS,
            "tokens": "bytes / 4, an estimate and not a tokenizer", "fact_labels": tool.FACT_LABELS, "instruction_files": instructions,
            "take_over": result, "scenarios": scenarios(rows), "seconds": time_of})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("measure", "check"))
    args = parser.parse_args(argv)
    got = measure(args.action == "measure")
    if args.action == "measure":
        FILE.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    old = json.loads(FILE.read_text(encoding="utf-8"))
    parts = [k for k in got if k not in ("date", "machine", "seconds")]
    wrong = [k for k in parts if json.loads(json.dumps(got[k])) != old[k]]
    print("differs from data/exact.json: " + ", ".join(wrong) if wrong else "the same as data/exact.json: " + ", ".join(parts))
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
