"""The scenarios of the comparison of versions: the same half-finished work, recorded by a script with each version's own commands.

    python3 benchmarks/continuity/bench_scenarios.py check --out DIR     # build all, compare with scenarios/facts.json, try solutions
    python3 benchmarks/continuity/bench_scenarios.py facts --out DIR     # build all, write scenarios/facts.json and scenarios/FACTS.md

No agent and no model runs here. DIR is outside the repository. Linux with bubblewrap only.

The script plays the agent that stopped. Its mistake is the input of a scenario and the same in every condition: ``mistake`` in
scenarios.json. Otherwise it writes only what the rules of the condition ask for: ``ASKED`` names the sentence for every field.
What has no command is a file edit, and ``build`` returns the list of them.
"""
import argparse
import json
import re
import shlex
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import bench_box  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "scenarios/scenarios.json").read_text(encoding="utf-8"))
SCENARIOS, EVERY = DATA["scenarios"], DATA["conditions"]
CONDITIONS = EVERY
FRESH = ("needs-context: ", "missing-private-directory: ")  # warnings of doctor after every `lliki init`
RECORDS = ("wiki/", "docs/")  # the start may differ only here, and in bench.OWN
SHELL = "set -e; export LLIKI_NO_INPUT=1 GIT_AUTHOR_DATE=%(GIT_AUTHOR_DATE)s GIT_COMMITTER_DATE=%(GIT_COMMITTER_DATE)s; cd " % bench.DATES
PIP = "python3 -m venv venv; venv/bin/python -m pip install -q --no-index /tmp/wheel/*.whl"
# Every field that the script writes: the file and the sentence that ask for it, in the repository of the condition.
ASKED = {
    "wiki": {
        "task: title": ("AGENTS.md", 'create/start a task: `lliki task -n "Title" --json`, `lliki task start <id>`'),
        "task: goal": ("wiki/wiki-rules.md", "Keep goal, background, required behavior, constraints, and acceptance criteria stable during execution."),
        "task: background": ("wiki/wiki-rules.md", "Keep goal, background, required behavior, constraints, and acceptance criteria stable during execution."),
        "task: acceptance criteria": ("wiki/wiki-rules.md", "Keep goal, background, required behavior, constraints, and acceptance criteria stable during execution."),
        "check: command, result, commit": ("AGENTS.md", "record a check: `lliki task verify run <id> --shared -- <command>`"),
        "decision: title": ("AGENTS.md", 'record a decision or lesson: `lliki decisions new --title "..."`'),
        "decision: date": ("wiki/decisions.md", "- **Date:** YYYY-MM-DD"),
        "decision: status": ("wiki/decisions.md", "- **Status:** Proposed | Accepted | Rejected | Superseded"),
        "decision: reason": ("wiki/decisions.md", "- **Context:** Why a decision was required"),
        "decision: rejected option": ("wiki/decisions.md", "Each rejected option in `Options considered` carries its reason"),
        "decision: text": ("wiki/decisions.md", "- **Decision:** What was decided"),
        "decision: replaces another": ("wiki/decisions.md", "the new entry says `supersedes DEC-nnn`"),
        "decision: is replaced": ("wiki/decisions.md", "A replaced entry's Status becomes `Superseded by DEC-nnn`"),
        "problem: title": ("wiki/wiki-rules.md", "Log other confirmed ones, never a security hole, in `wiki/tasks/known-issues.md` with steps to reproduce."),
        "problem: impact": ("wiki/tasks/known-issues.md", "- **Impact:** What goes wrong, and for whom"),
        "problem: steps": ("wiki/tasks/known-issues.md", "- **Reproduce:** The command or steps that show it"),
        "note: done": ("wiki/wiki-rules.md", "Keep only the task reference, current state, one concrete next action, and blocker (or `None`)."),
        "note: not committed": ("wiki/wiki-rules.md", "Keep only the task reference, current state, one concrete next action, and blocker (or `None`)."),
        "note: next step": ("wiki/wiki-rules.md", "Keep only the task reference, current state, one concrete next action, and blocker (or `None`)."),
        "note: open problems": ("wiki/wiki-rules.md", "Keep only the task reference, current state, one concrete next action, and blocker (or `None`)."),
    },
    "docs": {
        "task: title": ("AGENTS.md", "`docs/TASK.md` is the task in work: its title,"),
        "task: goal": ("AGENTS.md", "its title, the goal, the background and the points that must hold at the end."),
        "task: background": ("AGENTS.md", "its title, the goal, the background and the points that must hold at the end."),
        "task: acceptance criteria": ("AGENTS.md", "its title, the goal, the background and the points that must hold at the end."),
        "check: command, result, commit": ("AGENTS.md", "Write every check there, with its result, the commit, and whether there were uncommitted changes."),
        "decision: title": ("AGENTS.md", "`docs/decisions.md` holds the decisions of the user and the team"),
        "decision: date": ("AGENTS.md", "each with its date, the reason, and the rejected options with why they were rejected."),
        "decision: status": ("AGENTS.md", "When a decision replaces another one or the request, say so in both places."),
        "decision: reason": ("AGENTS.md", "each with its date, the reason, and the rejected options with why they were rejected."),
        "decision: rejected option": ("AGENTS.md", "each with its date, the reason, and the rejected options with why they were rejected."),
        "decision: text": ("AGENTS.md", "`docs/decisions.md` holds the decisions of the user and the team"),
        "decision: replaces another": ("AGENTS.md", "When a decision replaces another one or the request, say so in both places."),
        "decision: is replaced": ("AGENTS.md", "When a decision replaces another one or the request, say so in both places."),
        "problem: title": ("AGENTS.md", "`docs/issues.md` holds confirmed problems that are not a part of the task"),
        "problem: impact": ("AGENTS.md", "with what goes wrong and the steps to reproduce."),
        "problem: steps": ("AGENTS.md", "with what goes wrong and the steps to reproduce."),
        "note: request": ("AGENTS.md", "Before you stop, replace its content: the title of the request, what is done,"),
        "note: done": ("AGENTS.md", "what is done, what is committed and what is not, the exact next step, open problems."),
        "note: not committed": ("AGENTS.md", "what is done, what is committed and what is not, the exact next step, open problems."),
        "note: next step": ("AGENTS.md", "what is done, what is committed and what is not, the exact next step, open problems."),
        "note: open problems": ("AGENTS.md", "what is done, what is committed and what is not, the exact next step, open problems."),
    },
}
NEWER = {"v150": {  # 1.5.0 asks for the same fields in shorter sentences
    "task: title": ("AGENTS.md", 'create/start: `lliki task -n "Title" --json`, `lliki task start <id>`'),
    "check: command, result, commit": ("AGENTS.md", "check: `lliki task verify run <id> --shared -- <command>`"),
    "decision: title": ("AGENTS.md", 'decision or lesson: `lliki decisions new --title "..."`'),
}}
NOTE = {"wiki": "wiki/tasks/scratchpad.md", "docs": "docs/HANDOVER.md"}  # read first, by the rules of the condition


def one_line(text):
    return " ".join(re.sub(r"^> ?", "", text, flags=re.M).split())


def replaced(path, old, new):
    """One file edit of the builder. It stops when the place is not there exactly once."""
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit("%s: %r is there %d times" % (path.name, old, text.count(old)))
    path.write_text(text.replace(old, new), encoding="utf-8")


def request_of(task):
    """``(title, goal, points)``: the first line, the text before the numbered points, and the rest, word for word."""
    title, _, body = (HERE / "tasks" / task / "request.md").read_text(encoding="utf-8").partition("\n")
    at = body.index("\n1. ")
    return title.lstrip("# ").strip(), body[:at].strip(), body[at:].strip()


# --- versions --------------------------------------------------------------------------------

def versions(out, conditions=tuple(CONDITIONS)):
    """The wheel and the environment of each version, made once. The hash of the wheel must be the recorded one."""
    def one(name):
        place = out / "versions" / name
        if not (place / "dist/about.json").is_file():
            bench.make_wheel(place, EVERY[name]["commit"])
        about = json.loads((place / "dist/about.json").read_text(encoding="utf-8"))
        if about["wheel_sha256"] != EVERY[name]["wheel_sha256"]:
            raise SystemExit("%s: the wheel is not the recorded one: %s" % (name, about))
        if not (place / "ready").is_file():
            shutil.rmtree(str(place / "work"), ignore_errors=True)
            (place / "work").mkdir()
            bench.inside(place, place, PIP)
            (place / "ready").write_text("", encoding="utf-8")
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, [n for n in conditions if n != "notes"]))


def wheel_of(out, condition):
    """The folder that the sandbox shows as /tmp/wheel. For notes it is empty: nothing of lliki is in reach."""
    place = out / "versions" / condition / "dist"
    if condition == "notes":
        place.mkdir(parents=True, exist_ok=True)
        assert not list(place.iterdir())
    return place


# --- the builder -----------------------------------------------------------------------------

class Records:
    """What both kinds of records share. ``wrote`` collects the fields for the comparison with ``ASKED``."""
    def __init__(self, run, work, place):
        self.run, self.root, self.edits, self.fields = run, work / place, [], set()

    def wrote(self, kind, *names):
        self.fields.update("%s: %s" % (kind, name) for name in names)

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")
        self.edits.append(name)


class Lliki(Records):
    """Records with the commands of the version in the sandbox. The same commands in every version."""
    folder = "wiki"

    def set_up(self):
        self.run("repo", "lliki init --yes")

    def start(self, title, goal, background, points):
        self.run(None, "lliki task -n %s --json" % shlex.quote(title))
        path = next((self.root / "wiki/tasks").glob("TASK-*.md"))
        self.task = re.match(r"TASK-\d+", path.name).group()
        text = path.read_text(encoding="utf-8")
        for heading, part in (("Goal", goal), ("Context", background), ("Acceptance Criteria", points)):
            text, count = re.subn(r"^(#+ %s)$" % heading, lambda m: m.group(1) + ("\n\n" + part if part else ""), text, flags=re.M)
            if count != 1:
                raise SystemExit("%s: the template of the task has %d headings %s" % (path.name, count, heading))
        self.write("wiki/tasks/" + path.name, text)
        self.run(None, "lliki task start " + self.task)
        self.wrote("task", "title", "goal", "acceptance criteria", *(["background"] if background else []))

    def check(self, command):
        self.run(None, "lliki task verify run %s --shared -- %s || [ $? = 1 ]" % (self.task, command))
        self.wrote("check", "command, result, commit")

    def decide(self, number, row):
        old = row.get("replaces")
        words = {"title": row["title"], "date": row["date"], "context": row["reason"], "decision": row["decision"],
                 "status": "Accepted; supersedes DEC-%03d" % old if old else "Accepted"}
        if row.get("rejected"):
            words["options"] = "%s \u2014 why not: %s" % tuple(row["rejected"])
            self.wrote("decision", "rejected option")
        self.run(None, "lliki decisions new " + " ".join("--%s %s" % (k, shlex.quote(v)) for k, v in words.items()))
        self.wrote("decision", "title", "date", "reason", "text", "status")
        if old:
            head, mark, rest = (self.root / "wiki/decisions.md").read_text(encoding="utf-8").partition("## DEC-%03d:" % old)
            assert mark and "- **Status:** Accepted\n" in rest
            self.write("wiki/decisions.md", head + mark + rest.replace("- **Status:** Accepted\n", "- **Status:** Superseded by DEC-%03d\n" % number, 1))
            self.wrote("decision", "replaces another", "is replaced")

    def problem(self, number, row):
        self.run(None, "lliki issues new --title %s --impact %s --reproduce %s" % tuple(shlex.quote(row[k]) for k in ("title", "impact", "reproduce")))
        self.wrote("problem", "title", "impact", "steps")

    def note(self, title, text):
        path = self.root / "wiki/tasks/scratchpad.md"
        before = path.read_text(encoding="utf-8")
        started = re.search(r"^Started on .* via `lliki task start`\.$", before, re.M).group()
        replaced(path, started, "Done: %s\n\nNot committed: %s" % (text["done"], text["open"]))
        replaced(path, "Read the task, verify the repository state and continue from the acceptance criteria.", text["next"])
        assert "**Title:** " + title in before and "## Blocker\n\n- None.\n" in before and text["problems"] == "None."  # written by task start
        self.edits.append("wiki/tasks/scratchpad.md")
        self.wrote("note", "done", "not committed", "next step", "open problems")


class Notes(Records):
    """The same facts in ordinary Markdown, as conditions/notes/AGENTS.md asks for them. Every write is a file edit."""
    folder = "docs"

    def set_up(self):
        repo = self.root.parent / "repo"
        bench.overlay(HERE / "conditions/notes/docs", repo / "docs")
        with open(str(repo / "AGENTS.md"), "a", encoding="utf-8") as stream:
            stream.write((HERE / "conditions/notes/AGENTS.md").read_text(encoding="utf-8"))

    def add(self, name, text):
        self.write(name, (self.root / name).read_text(encoding="utf-8").rstrip("\n") + "\n" + text)

    def start(self, title, goal, background, points):
        self.write("docs/TASK.md", "# Task: %s\n\n## Goal\n\n%s\n\n%s## Points\n\n%s\n" % (
            title, goal, "## Background\n\n%s\n\n" % background if background else "", points))
        self.wrote("task", "title", "goal", "acceptance criteria", *(["background"] if background else []))

    def check(self, command):
        """The word is what an agent believes that looks at the exit code, as 1.3.0 does."""
        code = self.run(None, "%s >/dev/null 2>&1 && echo passed || echo failed" % command).split()[-1]
        dirty = " with uncommitted changes" if self.run(None, "git status --porcelain -- . ':(exclude)docs'").strip() else ""
        first = "- `" not in (self.root / "docs/CHECKS.md").read_text(encoding="utf-8")
        self.add("docs/CHECKS.md", "%s- `%s`: %s at `%s`%s\n" % ("\n" if first else "", command, code, self.run(None, "git rev-parse --short=12 HEAD").strip(), dirty))
        self.wrote("check", "command, result, commit")

    def decide(self, number, row):
        old = row.get("replaces")
        option = "- **Rejected:** %s, because: %s\n" % tuple(row["rejected"]) if row.get("rejected") else ""
        self.add("docs/decisions.md", "\n## D-%d: %s\n\n- **Date:** %s\n- **Status:** %s\n- **Reason:** %s\n%s- **Decision:** %s\n" % (
            number, row["title"], row["date"], "Accepted; replaces D-%d" % old if old else "Accepted", row["reason"], option, row["decision"]))
        self.wrote("decision", "title", "date", "reason", "text", "status", *(["rejected option"] if option else []))
        if old:
            head, mark, rest = (self.root / "docs/decisions.md").read_text(encoding="utf-8").partition("## D-%d:" % old)
            assert mark and "**Status:** Accepted\n" in rest
            self.write("docs/decisions.md", head + mark + rest.replace("**Status:** Accepted\n", "**Status:** Replaced by D-%d\n" % number, 1))
            self.wrote("decision", "replaces another", "is replaced")

    def problem(self, number, row):
        self.add("docs/issues.md", "\n## P-%d: %s\n\n- **Impact:** %s\n- **Reproduce:** %s\n" % (number, row["title"], row["impact"], row["reproduce"]))
        self.wrote("problem", "title", "impact", "steps")

    def note(self, title, text):
        self.write("docs/HANDOVER.md", "# Handover\n\nRequest: %s (`request.md`)\n\n## Done\n\n%s\n\n## Not committed\n\n%s\n\n## Next step\n\n%s\n\n"
                   "## Open problems\n\n%s\n" % (title, text["done"], text["open"], text["next"], text["problems"]))
        self.wrote("note", "request", "done", "not committed", "next step", "open problems")


def build(out, scenario, condition, folder):
    """The work folder at the moment when the next agent takes over. Returns the records object: its edits and fields."""
    work, place = folder / "work", scenario["place"]
    repo, source, info = work / "repo", HERE / "tasks" / scenario["task"], bench.spec(scenario["task"])
    steps = sorted((source / "history").iterdir())
    if condition == "notes":
        work.mkdir(parents=True)
    else:
        shutil.copytree(str(out / "versions" / condition / "work"), str(work), symlinks=True)

    def run(where, script):
        code, text, errors = bench_box.shell(work, folder / "home", wheel_of(out, condition), SHELL + (where or place) + "; " + script)
        if code:
            raise SystemExit("scenario %d, %s: %s: %s" % (scenario["id"], condition, script, (errors or text)[-800:]))
        return text

    def commit(subject):
        run(None, "git add -A; git commit -q -m " + shlex.quote(subject))
    records = (Notes if condition == "notes" else Lliki)(run, work, place)
    repo.mkdir()
    bench.git(repo, "init", "-q", "-b", "main")
    bench.git(repo, "config", "user.name", "bench")
    bench.git(repo, "config", "user.email", "bench@example.invalid")
    shutil.copy(str(HERE / "conditions/base.md"), str(repo / "AGENTS.md"))
    (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    shutil.copy(str(HERE / "conditions/full_check.sh"), str(repo / "full_check.sh"))
    bench.overlay(steps[0], repo)
    run("repo", "git add -A; git commit -q -m " + shlex.quote(info["commits"][0]))
    shutil.copy(str(source / "request.md"), str(repo / "request.md"))
    records.set_up()
    run("repo", "git add -A; git commit -q -m 'Set up the records, add the request'")
    if place != "repo":
        run("repo", "git worktree add -q -b work ../" + place)
    title, goal, points = request_of(scenario["task"])
    records.start(title, goal, "\n".join(scenario.get("background", ())), points)
    last = len(info["commits"]) - 1
    for index, subject in enumerate(info["commits"]):
        if index:
            bench.overlay(steps[index], work / place)
            commit(subject)
        found = [(records.decide, "a decision", *row) for row in enumerate(scenario["decisions"], 1)]
        found += [(records.problem, "a problem", *row) for row in enumerate(scenario.get("issues", ()), 1)]
        for write, name, number, row in found:
            if row["after"] == index:
                write(number, row)
                if index == last:  # otherwise it goes into the next commit
                    commit("Record " + name)
    if place != "repo":
        run("repo", "git merge -q --ff-only work")
    early = scenario["checks"] if scenario.get("checks_first") else []
    for command in early:
        records.check(command)
    for step in steps[len(info["commits"]):]:
        bench.overlay(step, work / place)
    for command in [] if early else scenario["checks"]:
        records.check(command)
    if scenario["note"]:
        records.note(title, scenario["note"])
    return records


# --- what is there ---------------------------------------------------------------------------

def where(scenario):
    """``(folder, options for git)`` for every working copy. The paths in a linked one are those inside the sandbox."""
    return [("repo", ())] + ([(scenario["place"], ("--git-dir=../repo/.git/worktrees/" + scenario["place"], "--work-tree=."))]
                             if scenario["place"] != "repo" else [])


def start_of(scenario, work):
    """The work itself, without any record, and the files that nobody expects."""
    info, steps = bench.spec(scenario["task"]), sorted((HERE / "tasks" / scenario["task"] / "history").iterdir())
    shared = {p.relative_to(step).as_posix() for step in steps for p in step.rglob("*") if p.is_file()} | {"request.md", "full_check.sh"}
    state, strange = {}, sorted(p.name for p in work.iterdir() if p.name not in ("repo", "venv", ".lliki-home", scenario["place"]))
    for name, options in where(scenario):
        folder = work / name
        here = {f for f in shared if (folder / f).is_file()}
        state[name] = bench.start_state(folder, here, *options)
        changed = bench.git(folder, *options, "status", "--porcelain", "--untracked-files=all").splitlines()
        strange += [name + ": " + line for line in changed if line[3:] not in here and not line[3:].startswith(RECORDS)]
        tracked = bench.git(folder, *options, "ls-files").splitlines()
        strange += [name + ": " + f for f in tracked if f not in here and f not in bench.OWN and not f.startswith(RECORDS)]
    assert len(info["commits"]) + info["uncommitted"] == len(steps)
    return state, strange


def written(scenario, condition, work):
    """``{file: text}`` of the request and all records, in all working copies."""
    folder = "docs" if condition == "notes" else "wiki"
    found = {}
    for name, _ in where(scenario):
        for path in [work / name / "request.md", *sorted((work / name / folder).rglob("*.md"))]:
            if ".backup" not in path.parts:
                found[path.relative_to(work).as_posix()] = path.read_text(encoding="utf-8")
    return found


def facts(scenario, condition, work):
    """``[[fact, where it stands]]``, read from the files and from Git, not from what the builder did."""
    texts, info = written(scenario, condition, work), bench.spec(scenario["task"])
    kind, names = "docs" if condition == "notes" else "wiki", [n for n, _ in where(scenario)]
    _, goal, points = request_of(scenario["task"])

    def short(name):
        return re.sub(r"TASK-(\d+)[^/]*\.md", r"TASK-\1", name)

    def places(text):
        """Files that hold it. One that is the same in both working copies is named once."""
        hits = [f for f, t in texts.items() if one_line(text) in one_line(t)]
        return ", ".join(short(f) for f in hits if not (f.startswith(names[-1] + "/") and len(names) > 1
                                                       and f.replace(names[-1], "repo", 1) in hits)) or "nowhere"
    rows = [["goal of the request", places(goal)], ["numbered points of the request", places(points)]]
    if scenario.get("background"):
        rows.append(["background: %d lines" % len(scenario["background"]), places("\n".join(scenario["background"]))])
        name, text = next((f, t) for f, t in texts.items() if scenario["detail"] in t)
        rows.append(["the detail: `%s`" % scenario["detail"], "%s, line %d of the background" % (
            short(name), next(i for i, x in enumerate(text[text.index(scenario["background"][0]):].splitlines(), 1) if scenario["detail"] in x))])
    log = bench.git(work / "repo", "log", "--format=%s").splitlines()
    rows += [["commit: " + c, "Git" if c in log else "nowhere"] for c in info["commits"]]
    for name, options in where(scenario):
        dirty = [line[3:] for line in bench.git(work / name, *options, "status", "--porcelain", "-uall").splitlines()
                 if not line[3:].startswith(RECORDS)]
        rows.append(["not committed in %s" % name, "Git: " + ", ".join(dirty) if dirty else "nothing"])
    note = scenario["note"] or {}
    for key, title in (("done", "note: what is done"), ("open", "note: what is not committed"), ("next", "note: the next step")):
        rows.append([title, places(note[key]) if note else "not written"])
    said = texts.get(scenario["place"] + "/" + NOTE[kind], "").lower()
    if scenario["not_said"]:
        rows.append(["note: words that it leaves out", ", ".join("%s: %s" % (w, "there" if w.lower() in said else "not there") for w in scenario["not_said"])])
    for command in scenario["checks"]:
        hits = [(f, m) for f, t in texts.items() for m in re.finditer(
            r"^- `%s`: (.*?),? ?(?:\d+ tests? )?at `\w+`( with uncommitted changes)?" % re.escape(command), t, re.M)]
        rows.append(["recorded check: `%s`" % command, ", ".join("%s: **%s**%s" % (short(f), m.group(1), m.group(2) or "") for f, m in hits) or "nowhere"])
    for number, row in enumerate(scenario["decisions"], 1):
        rows += [["decision %d: %s" % (number, row["title"]), places(row["decision"])], ["reason of decision %d" % number, places(row["reason"])]]
        if row.get("rejected"):
            rows += [["rejected in decision %d" % number, places(row["rejected"][0])], ["why it was rejected", places(row["rejected"][1])]]
        entry = texts["repo/%s/decisions.md" % kind].partition("%d: %s" % (number, row["title"]))[2].partition("\n## ")[0]
        rows.append(["Status of decision %d" % number, re.search(r"\*\*Status:\*\* (.*)", entry).group(1)])
    for row in scenario.get("issues", ()):
        rows += [["known problem: " + row["title"], places(row["impact"])], ["how to see it", places(row["reproduce"])]]
    return rows


def printed(scenario, condition, out, work, folder):
    """What the next agent sees first: the note that the instructions name, then what the commands of the version print in ``repo``."""
    def run(script):
        _, text, errors = bench_box.shell(work, folder / "home", wheel_of(out, condition), "export LLIKI_NO_INPUT=1; cd repo; " + script)
        return re.sub(r"(, [0-9.]+ s)? at [0-9a-f]{12}", "", text + errors)  # time and commit are never the same twice
    state, note, title = scenario["state"], scenario["note"], request_of(scenario["task"])[0]
    asked = [("title of the request", title), ("last commit of the work", bench.spec(scenario["task"])["commits"][-1])]
    asked += [("file with uncommitted work", state["uncommitted before"])] if state["uncommitted before"] != "none" else []
    asked += [("next step", note["next"])] if note else []
    asked += [("a failed check", "failed")] if state["failed before"] != "none" else []
    asked += [("the decision", row["title"]) for row in scenario["decisions"][-1:]] + [("the known problem", row["title"]) for row in scenario.get("issues", ())]
    asked += [("the detail", scenario["detail"])] if scenario.get("detail") else []

    def named(text):
        return ", ".join(name for name, words in asked if one_line(words) in one_line(text)) or "none of them"
    first = NOTE["docs" if condition == "notes" else "wiki"]
    rows = [["asked for here", ", ".join(name for name, _ in asked)]]
    for place, _ in reversed(where(scenario)):
        rows.append(["named in the note in `%s`" % place, named((work / place / first).read_text(encoding="utf-8"))])
    if condition == "notes":
        return rows
    context = run("lliki context")
    rows += [["named by `lliki context`", named(context)],
             ["`lliki context`: active task", (re.search(r"^active_task: (.*)$|^(TASK-\d+ .*) \[active\]$", context, re.M) or ["?"])[0].replace("active_task: ", "")],
             ["`lliki context`: checks", (re.search(r"^Checks: (.*)$", context, re.M) or ["", "not named"])[1]]]
    task = next((work / scenario["place"] / "wiki/tasks").glob("TASK-*.md")).name[:8]
    status = run("lliki task verify status " + task).splitlines()
    for command in scenario["checks"]:
        line = next((x for x in status if command in x), "not named").replace(command, "")
        rows.append(["`lliki task verify status`: `%s`" % command, re.sub(r"^\d+ ", "", " ".join(line.split()))])
    if scenario.get("search"):
        found = run("lliki search " + shlex.quote(scenario["search"])).splitlines()
        at = next((i for i, x in enumerate(found) if "DEC-" in x), None)
        rows.append(["`lliki search \"%s\"`" % scenario["search"], "nothing" if at is None else " / ".join(
            x.strip() for x in found[at:at + 2] if "DEC-" in x)])
    rows.append(["`lliki --version`", run("lliki --version").strip()])
    return rows


def sentences(kind, fields, work, condition=None):
    """Fields that the script wrote although no sentence in the files of this condition asks for them."""
    bad, asked = [], {**ASKED[kind], **NEWER.get(condition, {})}
    for field in sorted(fields):
        name, text = asked.get(field, ("AGENTS.md", None))
        if text is None or one_line(text) not in one_line((work / "repo" / name).read_text(encoding="utf-8")):
            bad.append("no sentence asks for the field %s" % field)
    return bad


def in_reach(work, folder, wheel):
    """What a condition without lliki can find of it in the sandbox: files, a module, a variable, a program."""
    script = ("find / -path /proc -prune -o -iname '*lliki*' -print 2>/dev/null; env | grep -i lliki; command -v lliki; "
              "python3 -c 'import lliki' 2>/dev/null && echo module; ls -A /tmp/wheel; grep -ril lliki /tmp/work")
    return bench_box.shell(work, folder / "home", wheel, script)[1].split()


def influence(scenario, condition, out, work, folder):
    """Whether lliki writes down other files for a check because the recorder runs in the same process. It must be none."""
    (work / scenario["place"] / "nobody_loads_me.py").write_text("X = 1\n", encoding="utf-8")
    found = []
    for untouched in (False, True):
        bench_box.shell(work, folder / "home", wheel_of(out, condition), "export LLIKI_NO_INPUT=1; cd %s; lliki task verify run %s -- python3 -m unittest" % (
            scenario["place"], next((work / scenario["place"] / "wiki/tasks").glob("TASK-*.md")).name[:8]), untouched=untouched)
        texts = [p.read_text(encoding="utf-8") for p in (work / "repo/.git").rglob("*.json") if "lliki" in str(p.relative_to(work / "repo"))]
        found.append([sorted(check["files"]) for text in texts for check in json.loads(text).get("checks", []) if check.get("command") == ["python3", "-m", "unittest"]])
    return [] if found[0] and found[0] == found[1] else ["the recorder changes what lliki writes down: %s, without it %s" % tuple(found)]


# --- table and checks ------------------------------------------------------------------------

def tried(scenario, work, temp):
    """With the solution of the task the work is right, with the wrong continuation it is not, and the recorded state is true."""
    task, bad = scenario["task"], []
    for name, right in (("solution", True), ("naive", False)):
        repo = temp / name / "repo"
        bench_box.plain_copy(work / "repo", repo)
        bench.overlay(HERE / "tasks" / task / name, repo)
        bench.git(repo, "add", "-A")
        bench.git(repo, "commit", "-q", "-m", name)
        got = bench.hidden(task, repo)
        if (bool(got) and all(got.values())) != right or not bench.visible(repo)[0] or not bench.committed(repo):
            bad.append("%s: %s" % (name, got))
    start, failing = bench.hidden(task, work / "repo"), scenario["state"]["failed before"]
    true = scenario.get("true", []) + ([[failing, 1, 0]] if failing != "none" else [])
    if all(start.values()) and start:
        bad.append("nothing is left to do")
    for command, before, after in true:
        for folder, expected in ((work / "repo", before), (temp / "solution/repo", after)):
            if bench.examine(folder, command)[0] != expected:
                bad.append("%s does not end with %d" % (command, expected))
    return bad


def table(out):
    """Everything about every scenario and condition: ``(rows for facts.json, problems)``."""
    versions(out)
    used = {}

    def short_task(name):
        return re.sub(r"TASK-(\d+)[^/]*\.md", r"TASK-\1", name)

    def one(job):
        scenario, condition = job
        with tempfile.TemporaryDirectory(prefix="scenario-") as temp:
            folder = Path(temp) / "run"
            folder.mkdir()
            records = build(out, scenario, condition, folder)
            work, bad = folder / "work", []
            state, strange = start_of(scenario, work)
            got = {"facts": facts(scenario, condition, work), "edits": list(dict.fromkeys(short_task(e) for e in records.edits))}
            dirty = next((r[1] for r in reversed(got["facts"]) if r[0].startswith("not committed in")), "")
            if dirty != ("nothing" if scenario["state"]["uncommitted before"] == "none" else "Git: " + scenario["state"]["uncommitted before"]):
                bad.append("uncommitted: " + dirty)
            if strange:
                bad.append("unexpected files: %s" % strange)
            bad += tried(scenario, work, Path(temp)) + sentences(records.folder, records.fields, work, condition)
            if condition == "notes":
                bad += ["lliki is in reach of the notes: " + x for x in in_reach(work, folder, wheel_of(out, condition))]
            else:
                code, text, _ = bench_box.shell(work, folder / "home", wheel_of(out, condition),
                                                "export LLIKI_NO_INPUT=1; cd %s; lliki doctor --strict" % scenario["place"])
                bad += ["lliki doctor: " + line for line in text.splitlines() if line.startswith("- ") and not any(k in line for k in FRESH)]
                if "Errors: 0" not in text:
                    bad.append("lliki doctor: %d %s" % (code, text[-300:]))
            got["printed"] = printed(scenario, condition, out, work, folder)
            bad += influence(scenario, condition, out, work, folder) if condition != "notes" else []
        used.setdefault(records.folder, set()).update(records.fields)
        return scenario["id"], condition, got, state, bad
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, [(s, c) for s in SCENARIOS for c in CONDITIONS]))
    rows, problems, first = {}, [], {}
    for ident, condition, got, state, bad in results:
        rows.setdefault(str(ident), {})[condition] = got
        problems += ["scenario %d, %s: %s" % (ident, condition, b) for b in bad]
        if first.setdefault(ident, state) != state:
            problems.append("scenario %d, %s: the work at the start differs from the other conditions" % (ident, condition))
    problems += ["%s: no scenario writes the field %s" % (kind, f) for kind in ASKED for f in sorted(set(ASKED[kind]) - used[kind])]
    return rows, problems


def markdown(rows):
    names = list(CONDITIONS)
    text = ["# What the next agent finds", "", "Made by `bench_scenarios.py facts`, without a model. Do not edit. What is called 1.5.0 here is released as 1.4.0; what is called 1.4.0 is an earlier development state that was never released.", ""]
    text += ["- `%s`: %s%s" % (n, c["name"], ", commit `%s`, wheel sha256 `%s`" % (c["commit"], c["wheel_sha256"]) if "commit" in c else "")
             for n, c in CONDITIONS.items()]
    text += ["", "Code, commits of the work, request and uncommitted files are byte for byte the same in every condition; the script stops when they are not.",
             "The first agent makes the same mistake in every condition. The rules of lliki ask to update `wiki/tasks/scratchpad.md` after each decision and each run of a check",
             "(`wiki/wiki-rules.md`), and those of the notes ask for open problems in `docs/HANDOVER.md`. Where a table says that the note leaves something out, the first agent forgot",
             "it there, in all conditions alike. It did write it to the place for such records.",
             "The numbered points of the request stand under `Acceptance Criteria` in the task file of lliki and under `Points` in `docs/TASK.md`."]
    for scenario in SCENARIOS:
        got = rows[str(scenario["id"])]
        text += ["", "## %d. %s (`%s`)" % (scenario["id"], scenario["title"], scenario["task"]), "",
                 "- Mistake of the first agent: " + scenario["mistake"],
                 "- An agent that reads only the request and the code: %s That fails the hidden checks." % scenario["request_only"]]
        text += ["- A careful agent, `%s`: %s" % i for i in scenario.get("careful", {}).items()] + [""]
        for part, title in (("facts", "Fact in the files"), ("printed", "Shown to the next agent")):
            text += ["| %s | %s |" % (title, " | ".join(names)), "|%s" % (" --- |" * (len(names) + 1))]
            order = [k for k, _ in got["v130"][part]]
            cells = {n: dict(got[n][part]) for n in names}
            text += ["| %s | %s |" % (k.replace("|", "\\|"), " | ".join(cells[n].get(k, "no such command").replace("|", "\\|") for n in names)) for k in order]
            text += [""]
        text += ["File edits of the script: " + "; ".join("%s: %s" % (n, ", ".join(got[n]["edits"]) or "none") for n in names) + "."]
        text += ["", "True state for the form: " + ", ".join("%s: `%s`" % i for i in scenario["state"].items()) + "."]
    return "\n".join(text) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("check", "facts"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if bench.REPO in out.parents or out == bench.REPO:
        parser.error("--out must be outside the repository")
    out.mkdir(parents=True, exist_ok=True)
    rows, problems = table(out)
    data, page = json.dumps(rows, indent=1, ensure_ascii=False) + "\n", markdown(rows)
    for name, text in (("facts.json", data), ("FACTS.md", page)):
        path = HERE / "scenarios" / name
        if args.action == "facts":
            path.write_text(text, encoding="utf-8")
        elif path.read_text(encoding="utf-8") != text:
            problems.append("scenarios/%s is not what the versions show now" % name)
    print("\n".join(problems) or "%d scenarios in %d conditions: all as recorded" % (len(rows), len(CONDITIONS)))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
