"""Random histories of checks, captures and shared lines against a plain model (TASK-152, DEC-086).

No failure may leave the records, the task file, the context or the summary unless a later pass of the same
check, or an explicit ``forget`` or ``drop``, took it away; "later" is the order in which things happened here,
whatever the clocks say: each place has its own, and it jumps. Every run has a number, which is its exit code and its
count of tests, so each view is compared by which run it names. Two worktrees share a record; two other clones have
their own. A hook can tell a result late and in another order, and a store can come back from a copy. While a run goes on, or before it writes its line, another one can begin, end, or do both, and somebody can
edit the task file, where any character of the section can change. The model knows each byte of the task files. Each step
compares the files, the records and what the readers find; the pages every fourth step, and in every fourth history always.
``LLIKI_HISTORIES=200`` plays that many histories, ``LLIKI_HISTORY_SEED`` starts at another one.
"""
from __future__ import annotations

import json
import os
import random
import re
import runpy
import threading
import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from unittest import mock

# Read first: the isolation removes every variable of lliki.
HISTORIES, FIRST = int(os.environ.get("LLIKI_HISTORIES", "12")), int(os.environ.get("LLIKI_HISTORY_SEED", "1"))
runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import capture, changesummary, localstate, patching, verify
from lliki.core.tasks import find_task

try:
    import test_checkpoint as point_tests
    from test_takeover_view import REL
except ImportError:  # run as tests.test_histories
    from tests import test_checkpoint as point_tests
    from tests.test_takeover_view import REL

STEPS = 20
FOLDERS = (".", "src")
# Of the first two only the secret and the account differ, of the fourth and fifth only the account: they are shown alike.
COMMANDS = (["tool", "--token=firstSECRET", "/home/annaACCOUNT/file"], ["tool", "--token=second,SECRET x", "/home/bob ACCOUNT/file"], ["tool", "plain"],
            ["tool", "/home/annaACCOUNT/file"], ["tool", "/home/bob ACCOUNT/file"],
            ["tool", "-u", "-Hello:SECRET", "-o", "docker", "-u", "123:98765", "https://bob:TOPsecret=SECRET@host"],
            ["tool", "-auBOB:SECRET=TOP", "-4sXPOSTUbob:98765", "-sHX-Api-Key:SECRET"])
PLAIN = 2
BEGIN, END = (f"<!-- lliki:managed:{word} id=task-checks -->" for word in ("start", "end"))
CHARACTERS = " -*`:\n\tx0(,#\x0b\u2028"
# The form that the documentation names, as far as these histories write it; another line can still be about a check.
FORM = re.compile(r"- `([^`]+)`: (passed|failed), (?:1 test|(?:0|[2-9]|[1-9][0-9]+) tests) at `[0-9a-f]{4,64}`(?: with uncommitted changes)?"
                  r" \(([0-9]{4}-[0-9]{2}-[0-9]{2})\)(?: in `([^`]+)`, id ([0-9a-f]{8}))?")


class Line:
    """What a line of a task file says: which run wrote it, for which command, and the id of its check."""

    def __init__(self, run, ident, name, folder, failed):
        self.run, self.ident, self.name, self.folder, self.failed = run, ident, name, folder, failed

    def but(self, **changes):
        line = Line(self.run, self.ident, self.name, self.folder, self.failed)
        line.__dict__.update(changes)
        return line


class Run:
    """A command that runs in ``place``. ``during`` is what happens meanwhile, ``before_line`` what happens between
    its record and its line."""

    def __init__(self, number, place, key, passes, during=lambda: None, before_line=lambda: None):
        self.number, self.place, self.key, self.passes = number, place, key, passes
        self.during, self.before_line, self.settle = during, before_line, lambda: None


def form(text):
    """The name, whether it failed, the folder and the id of a line; None when its form is another one."""
    found = FORM.fullmatch(text)
    try:
        datetime.strptime(found.group(3), "%Y-%m-%d")
    except (AttributeError, ValueError):
        return None
    return found.group(1), found.group(2) == "failed", found.group(4), found.group(5)


def tests(number):
    return f"{number} test{'' if number == 1 else 's'}"


def pieces(text):
    """The lines of the section with their line ends; the last one is what stands before the end marker."""
    return re.split(r"(?<=\n)", text.partition(BEGIN)[2].partition(END)[0])


def bare(piece):
    return piece.rstrip("\r\n")


def readable(text):
    lines = [line.rstrip() for line in text.split("\n")]  # a marker stands alone in its line
    return lines.count(BEGIN) == lines.count(END) == 1 and patching.problem(text) is None


@point_tests.without_inherited
class HistoryTests(point_tests.Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()
        self.roots = [self.root, self.worktree(), *(self.root.parent / name for name in ("clone", "clone2"))]
        for root in self.roots[2:]:
            self.ok("clone", "-q", str(self.root), str(root))
        self.stores = (0, 0, 1, 2)  # the record that each place uses
        self.clean = [(root / REL).read_bytes().decode("utf-8") for root in self.roots]
        self.here = threading.local()  # the run of this thread

    # ------------------------------------------------------------------ the clocks and the program that runs

    def stamp(self, moment=None, shift=0.0):
        run = getattr(self.here, "run", None)
        when = self.clocks[run.place if run else 0] if moment is None else datetime.strptime(moment, verify._STAMP)
        return (when + timedelta(seconds=shift)).strftime(verify._STAMP)

    def execute(self, *args, **kwargs):
        run = self.here.run
        run.during()
        return (self.outcome._replace(result="passed" if run.passes else "failed", exit_code=0 if run.passes else run.number, tests=run.number),
                verify.Seen(True, set(), set(), ""))

    def write_line(self, *args):
        run = self.here.run
        run.settle()
        run.before_line()
        return self.real_share(*args)

    # ------------------------------------------------------------------ what happens, in the product and in the model

    def near(self, place):
        return [other for other, store in enumerate(self.stores) if store == self.stores[place]]

    def failure(self, before=0):
        """A number for a failure, as its id: unique, and it grows, which only says which one to show. With another
        id, ``before`` keeps its place."""
        self.stored_failures += 1
        return int(before) + self.stored_failures / 1e6 if before else self.stored_failures

    def seen(self):
        """The failures that are stored now. Each one has its own number, also when the same command fails again."""
        return {item["at"] for store in (*self.checks, *self.captures) for item in store.values() if item["at"]}

    def close(self, place, key, seen, for_task):
        """A pass of ``key`` in ``place``; ``seen``: what was stored when its run began. None: it is only reported."""
        for other in self.near(place):
            entry = self.captures[other].get(key)
            if entry and (seen is None or entry["at"] in seen) and (other == place or (entry["task"] and for_task)):
                if seen is None:
                    entry["reported"] = True
                else:
                    del self.captures[other][key]
        check = self.checks[self.stores[place]].get(key)
        if check and not check["passes"] and (seen is None or check["at"] in seen) and (for_task or check["place"] == place):
            check["reported" if seen is None else "later"] = True

    def as_run(self, run, work):
        before, self.here.run = getattr(self.here, "run", None), run
        try:
            return work()
        finally:
            self.here.run = before

    def do_verify(self, run, shared):
        place, key, root = run.place, run.key, self.roots[run.place]
        checks, command, began = self.checks[self.stores[place]], COMMANDS[key[0]], self.seen()
        # A second copy of a line that comes later is the same failure.
        there = {bare(piece) for piece in pieces(self.files[place])} if readable(self.files[place]) else set()
        state = {}

        def settle():
            """The record of this run, when it is stored: before its line is written."""
            if not state:
                old = checks.get(key)
                state["kept"] = bool(run.passes and old and not old["passes"] and old["at"] not in began)
                if not state["kept"]:
                    checks[key] = {"id": None, "texts": [], **(old or {}), "run": run.number, "passes": run.passes, "later": False, "reported": False, "place": place,
                                   "at": 0 if run.passes else self.failure()}
                    state["at"] = checks[key]["at"]
                if run.passes:  # every check is of the one task
                    self.close(place, key, began, True)

        run.settle = settle
        found = self.as_run(run, lambda: verify.run(root, find_task(root, "TASK-001"), command, watch=["src/a.py"], cwd=FOLDERS[key[1]], shared=shared))
        settle()
        check = checks.get(key)
        written = shared and not state["kept"] and bool(check) and (check["run"], check["at"]) == (run.number, state["at"])
        if written and self.files[place].count(BEGIN) + self.files[place].count(END) and not readable(self.files[place]):
            written = False
            self.assertIn("no line was written to the task file", " ".join(found["warnings"]))
        self.assertEqual((found["ok"], found["shared"]), (run.passes and not state["kept"], written))
        if written:
            self.line_was_written(run, check, there)

    def line_was_written(self, run, check, there):
        """Every byte of the task file is as the model says, and the new line is right; its text is taken over."""
        place, name = run.place, capture.shown(COMMANDS[run.key[0]])
        old, new = self.files[place], (self.roots[place] / REL).read_bytes().decode("utf-8")
        if BEGIN in old:
            lines = pieces(old)
            gone = [index for index, piece in enumerate(lines) if self.replaces(run, check, name, bare(piece), there)]
            where = gone[0] if gone else len(lines) - 1
            lines = [piece for index, piece in enumerate(lines) if index not in gone]
            text = pieces(new)[where]
            lines.insert(where, text)
            self.assertEqual(new, old.partition(BEGIN)[0] + BEGIN + "".join(lines) + END + old.partition(END)[2])
        else:
            self.assertTrue(readable(new) and new.startswith(old.rstrip()), new)
            text = pieces(new)[-2]
        self.assertRegex(text, r"\n\Z")
        text = bare(text)
        self.assertIsNotNone(form(text), text)
        ident = form(text)[3]
        self.assertTrue(text.startswith(f"- `{name}`: {'passed' if run.passes else 'failed'}, {run.number} test"), text)
        self.assertTrue(text.endswith(f" in `{FOLDERS[run.key[1]]}`, id {ident}"), text)
        self.assertIn(check["id"], (None, ident))
        check["id"] = ident
        check["texts"].append(text)
        self.lines[text] = Line(run.number, ident, name, FOLDERS[run.key[1]], not run.passes)
        self.files[place] = new

    def replaces(self, run, check, name, text, there):
        line = self.lines.get(text)
        if line is None:
            found = form(text)
            if not found:
                return False
            line = Line(None, found[3], found[0], found[2], found[1])
        if line.ident and line.ident == check["id"]:
            return text in check["texts"]
        if line.name != name:
            return False
        if line.folder is None:
            return not line.failed
        return run.passes and line.failed and line.folder == FOLDERS[run.key[1]] and run.key[0] == PLAIN and text in there

    def do_capture(self, run, hook=False):
        """A hook knows only the end of a run."""
        place, key, root = run.place, run.key, self.roots[run.place]

        def work():
            known = None if hook else capture.seen(root)
            began = None if hook else self.seen()
            if not hook:
                run.during()
            capture.record(root, verify.command_text(COMMANDS[key[0]]), 0 if run.passes else run.number, cwd=root / FOLDERS[key[1]], known=known)
            if run.passes:
                self.close(place, key, began, self.works[place])
            else:
                self.captures[place][key] = {"run": run.number, "task": self.works[place], "at": self.failure(), "reported": False}

        self.as_run(run, work)

    def do_forget(self, place, key):
        checks, root = self.checks[self.stores[place]], self.roots[place]
        if key in checks:
            verify.forget(root, find_task(root, "TASK-001"), next(item["number"] for item in self.stored(place) if self.key_of(item) == key))
            del checks[key]

    def do_drop(self, place, key):
        root = self.roots[place]
        for item in capture._load(root)["captures"]:
            if item["state"] == capture.FAILING and item["exit_code"] == self.captures[place].get(key, {}).get("run"):
                capture.drop(root, [item["number"]])
                del self.captures[place][key]

    def do_report(self, place, key, passes, number):
        """A hook tells the result of a run. Some come later, in any order, when others have run."""
        self.reports.append((Run(number, place, key, passes), self.random.random() < 0.5))
        while self.reports and (not self.reports[-1][1] or self.random.random() < 0.3):
            self.do_capture(self.reports.pop(self.random.randrange(len(self.reports)) if self.reports[-1][1] else -1)[0], hook=True)

    def do_store(self, place):
        """A store is copied, comes back from a copy, is gone, or gives a failure another id."""
        kind = self.random.choice((verify.VERIFY, capture.KIND))
        states, index = (self.checks, self.stores[place]) if kind == verify.VERIFY else (self.captures, place)
        path = self.records(kind, "TASK-001" if kind == verify.VERIFY else None, self.roots[place])
        how, copy = self.random.choice(("copy", "back", "back", "gone", "gone", "id")), self.copies.get((kind, index))
        if how == "copy":
            self.copies[kind, index] = path.read_bytes() if path.exists() else None, deepcopy(states[index])
        elif how == "back" and copy:
            states[index].clear()  # the same object: a run that goes on holds it
            states[index].update(deepcopy(copy[1]))
            if copy[0] is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(copy[0])
            elif path.exists():
                path.unlink()
        elif how == "gone" and path.exists():
            path.unlink()
            states[index].clear()
        elif how == "id" and path.exists():
            data = json.loads(path.read_bytes())
            for item in data["checks" if kind == verify.VERIFY else "captures"]:
                for entry in states[index].values():
                    if entry["at"] and entry["run"] == (item["tests"] if kind == verify.VERIFY else item["exit_code"]) and item.get("run"):
                        item["run"], entry["at"] = f"{self.random.getrandbits(64):016x}", self.failure(entry["at"])
                        if kind == verify.VERIFY and self.random.random() < 0.4:
                            del item["run"]  # as older versions wrote it
            path.write_bytes(json.dumps(data).encode("utf-8"))

    # ------------------------------------------------------------------ what a merge or a person does to the task file

    def save(self, place, text):
        self.files[place] = text
        (self.roots[place] / REL).write_bytes(text.encode("utf-8"))

    def usable(self, place):
        """The lines of the section, which is made when it is not there; None while its markers are damaged."""
        if BEGIN not in self.files[place] and END not in self.files[place]:
            self.save(place, self.files[place] + "\n".join(["", BEGIN, "## Recorded checks", "", "Text of a person.", "  - a note", "* other", "", END, ""]))
        return pieces(self.files[place]) if readable(self.files[place]) else None

    def rebuild(self, place, lines):
        text = self.files[place]
        self.save(place, text.partition(BEGIN)[0] + BEGIN + "".join(lines) + END + text.partition(END)[2])

    def about_checks(self, lines):
        return [index for index, piece in enumerate(lines or ()) if bare(piece) in self.lines or bare(piece) in self.strange]

    def do_merge(self, place, key):
        """A line of another task file comes into this one, as by a merge that kept both, or of this one again."""
        lines, name = self.usable(place), f"- `{capture.shown(COMMANDS[key[0]])}`: failed"
        files = [self.usable(other) or [] for other in range(len(self.roots))]
        found = [bare(other[index]) for other in files for index in self.about_checks(other)]
        alike = [text for text in found if text.startswith(name) and text not in {bare(piece) for piece in lines or ()}]
        found = alike if alike and self.random.random() < 0.8 else found  # often a failure of the command of this step
        if not alike and self.random.random() < 0.6:  # of a clone that is not here
            self.number, ident = self.number + 1, f"{self.random.getrandbits(32):08x}"
            found = [f"{name}, {tests(self.number)} at `abcd` (2030-01-01) in `{FOLDERS[key[1]]}`, id {ident}"]
            self.lines[found[0]] = Line(self.number, ident, capture.shown(COMMANDS[key[0]]), FOLDERS[key[1]], True)
        if lines and found:
            lines.insert(self.random.randrange(1, len(lines)), self.random.choice(found) + "\n")
            self.rebuild(place, lines)

    def do_edit(self, place, how):
        lines = self.usable(place)
        found = [index for index in self.about_checks(lines) if how == "delete" or bare(lines[index]) in self.lines]
        if not found:
            return
        chosen = self.random.choice(found)
        text = bare(lines[chosen])
        end = lines[chosen][len(text):]
        if how == "words":  # a result that says more, or two things
            line, word = self.lines[text], self.random.choice((" failed", " passed", ", but slow", " (exit 1)", ", 3 tests"))
            text = re.sub(r"(`: (?:passed|failed))", lambda match: match.group(1) + word, text, count=1)
            self.assertEqual((verify._read_line(text).result, form(text)), (verify.UNREADABLE, None), text)
            self.strange.add(text)
            lines[chosen] = text + end
        elif how == "delete":
            del lines[chosen]
            if not end:  # it stood before the end marker
                lines.append("")
        else:
            line = self.lines[text]
            if how == "command":
                name = "other" + line.name[4:] if line.name.startswith("tool") else "tool" + line.name[5:]
                text, line = text.replace(f"- `{line.name}`", f"- `{name}`"), line.but(name=name)
            elif how == "result" or line.folder is None:
                text = text.replace("`: failed", "`: passed") if line.failed else text.replace("`: passed", "`: failed")
                line = line.but(failed=not line.failed)
            else:
                folder = FOLDERS[1 - FOLDERS.index(line.folder)]
                text, line = text.replace(f" in `{line.folder}`", f" in `{folder}`"), line.but(folder=folder)
            self.lines.setdefault(text, line)
            lines[chosen] = text + end
        self.rebuild(place, lines)

    def do_character(self, place):
        """Any character of the section and its markers goes, comes or changes. A failed line may not become nothing."""
        if self.whole[place] is not None:  # the damaged marker is repaired
            self.save(place, self.whole[place])
            self.whole[place] = None
            return
        self.usable(place)
        text, choose = self.files[place], self.random
        start, end = text.index(BEGIN), text.index(END) + len(END)
        about = [match.start() for match in re.finditer(r"(?m)^.*(?:passed|failed).*$", text[start:end])]
        at = start + (choose.choice(about) + choose.choice((-1, choose.randrange(90), choose.randrange(90), choose.randrange(90))) if about and choose.random() < 0.7 else choose.randrange(end - start))
        at, extra = min(at, end - 1), choose.choice(CHARACTERS)
        new = text[:at] + ("" if text[at] == "\n" else choose.choice(("", extra, extra + text[at]))) + text[at + 1:]
        if not readable(new):
            if patching.problem(new) is None:
                return  # a marker that was only moved in: test_managed_regions
            self.whole[place] = text
            self.save(place, new)
            return
        before, after = [bare(piece) for piece in pieces(text)], [bare(piece) for piece in pieces(new)]
        while before and after and before[0] == after[0]:
            del before[0], after[0]
        while before and after and before[-1] == after[-1]:
            del before[-1], after[-1]
        if any(line in self.strange for line in before):
            return  # one change for each line: many could make anything of it
        now = [line for line in after if line not in self.lines and verify._read_line(line) is not None]
        failed = [line for line in before if line in self.lines and self.lines[line].failed]
        if failed:
            self.assertTrue([line for line in after if line in self.lines and self.lines[line].failed] or [line for line in now if not verify._read_line(line).passed],
                            f"{failed} became {after}, and nobody sees it")
        self.strange.update(now)
        self.save(place, new)

    def do_legacy(self, place, passes, number):
        """A line of an older version, without a folder and an id."""
        lines = self.usable(place)
        if lines:
            text = f"- `tool plain`: {'passed' if passes else 'failed'}, {tests(number)} at `abcd` (2030-01-01)"
            self.lines[text] = Line(number, None, "tool plain", None, not passes)
            lines.insert(len(lines) - 1, text + "\n")
            self.rebuild(place, lines)

    # ------------------------------------------------------------------ what can be seen

    def stored(self, place):
        return verify._load(self.roots[place], find_task(self.roots[place], "TASK-001"))

    def key_of(self, check):
        return COMMANDS.index(check["command"]), FOLDERS.index(check["cwd"])

    def compare(self, acted, pages):
        """The records and the task files, what the readers say where the step ``acted``, and for the places ``pages``
        also what the commands print, which takes longer."""
        texts, kept = [], []
        for place, root in enumerate(self.roots):
            checks = self.checks[self.stores[place]]
            self.assertEqual({self.key_of(item): (item["tests"], item["result"] == "passed", bool(item.get("passed_later")), bool(item.get("pass_reported"))) for item in self.stored(place)},
                             {key: (check["run"], check["passes"], check["later"], check["reported"]) for key, check in checks.items()})
            self.assertEqual(sorted((item["exit_code"], bool(item["pass_reported"])) for item in capture._load(root)["captures"] if item["state"] == capture.FAILING),
                             sorted((entry["run"], entry["reported"]) for entry in self.captures[place].values()))
            self.assertEqual((root / REL).read_bytes().decode("utf-8"), self.files[place])
            path = self.records(capture.KIND, root=root)
            kept += [path.read_text(encoding="utf-8")] if path.exists() else []
            texts.append(self.files[place])
            said = self.readers(place, root, checks) if place in self.near(acted) else ()
            if place in pages:
                texts += self.pages(place, root, checks, *said)
        for text in texts:
            self.assertNotRegex(text, "SECRET|ACCOUNT|98765|TOP")
        for text in kept:  # a capture keeps the path on this machine, and never the secret
            self.assertNotRegex(text, "SECRET|98765|TOP")

    def lines_of_others(self, place, root, checks):
        """What the readers have to say about each line that no check here published last: (run, passed), and for a line
        with a changed character whether it passed. While the markers are damaged: what was found, with each failed line."""
        record, text = find_task(root, "TASK-001"), self.files[place]
        last = {check["texts"][-1] for check in checks.values() if check["texts"]}
        if (BEGIN in text or END in text) and not readable(text):
            found = [(self.run_of(item.result), item.passed) for item in verify.shared_elsewhere(root, record, text)]
            for line in map(bare, text.split("\n")):
                if line in self.lines and self.lines[line].failed and line not in last:
                    self.assertIn((self.lines[line].run, False), found)
            return found
        expected = []
        for line in (bare(piece) for piece in pieces(text)):
            if line in self.lines:
                expected += [] if line in last else [(self.lines[line].run, not self.lines[line].failed)]
            elif line in self.strange:
                expected.append((None, verify._read_line(line).passed))
        found = [(self.run_of(item.result), item.passed) for item in verify.shared_elsewhere(root, record, text)]
        self.assertEqual([(run if known else None, passed) for (run, passed), (known, _) in zip(found, expected)] + found[len(expected):], expected)
        return expected

    def readers(self, place, root, checks):
        """What every page is made from, compared by which run it names."""
        strange = self.lines_of_others(place, root, checks)
        open_ones, stored = {}, self.stored(place)  # the same command in two worktrees is one entry
        for entries in (self.captures[other] for other in self.near(place)):
            for key, entry in entries.items():
                if entry["task"]:
                    open_ones.setdefault(key, {})[entry["run"]] = entry["reported"]
        never = capture.task_failures(root, "TASK-001", stored)["never_passed"]
        named = [item["exit_code"] for item in never]
        self.assertEqual(sorted(item["pass_reported"] for item in never), sorted(all(runs.values()) for runs in open_ones.values()))
        self.assertEqual([sum(run in runs for run in named) for runs in open_ones.values()] + [len(named)], [1] * len(open_ones) + [len(open_ones)])
        last = capture.last_failed(root, "TASK-001", stored)["last"]
        sources = [list(self.captures[other].values()) for other in self.near(place)]
        sources.append([check for check in checks.values() if not check["passes"] and not check["later"]])
        surely = [[item for item in source if not item["reported"]] for source in sources]
        sources = surely if any(surely) else sources  # one with a reported pass only when there is no other
        runs = {max(source, key=lambda item: item["at"])["run"] for source in sources if source}  # the last one of each store
        self.assertEqual(bool(last and last["pass_reported"]), bool(runs) and not any(surely))
        self.assertIn(last["exit_code"] if last else None, runs or {None})
        return strange, named, last

    def run_of(self, result):
        found = re.search(r", (\d+) test", result)
        return int(found.group(1)) if found else None

    def pages(self, place, root, checks, strange, named, last):
        data = changesummary.summarize(root, find_task(root, "TASK-001"), base_ref="HEAD")
        damaged = patching.problem(self.files[place]) is not None
        self.assertEqual([item["result"].startswith("passed") for item in data["shared_checks"]], [passed for _, passed in strange])
        failed = {check["run"] for check in checks.values() if not check["passes"]}
        self.assertEqual({check["tests"] for check in data["checks"] if check["state"] == "failed"}, failed)
        self.assertEqual([item["exit_code"] for item in data["failures"]["never_passed"]], named)
        page = changesummary.render(data)
        unreadable = [item for item in data["shared_checks"] or () if not item["readable"]]
        self.assertEqual(page.count(f"- {verify.UNREADABLE} in the task file"), len(unreadable))
        self.assertEqual("markers are damaged: line" in page, damaged)
        texts = [page, json.dumps(data), json.dumps(capture.listing(root))]
        if self.works[place]:
            shown = json.loads(self.view("--json", root=root))
            found = shown["work"]
            self.assertEqual(found["checks"]["attention_count"], len(failed) + sum(not passed for _, passed in strange))
            self.assertEqual("markers are damaged: line" in json.dumps(shown), damaged)
            self.assertEqual(found["last_failed"] and found["last_failed"]["exit_code"], last and last["exit_code"])
            texts += [self.view(root=root), json.dumps(shown)]
        return texts

    # ------------------------------------------------------------------ one history

    def rival(self, place, key, story):
        """Something else that happens in the middle of a run of ``key`` in ``place``. Returns what to call there,
        and what to call when that run has ended."""
        choose, here = self.random, (place, key)
        if choose.random() < 0.8:
            place = choose.choice(self.near(place))
        else:
            place = choose.randrange(len(self.roots))
        if choose.random() < 0.3:
            key = choose.choice(self.keys)
        what = choose.choices(("verify --shared", "verify", "capture", "hook", "merge", "character", "delete", "forget", "drop", "store"), (6, 4, 3, 2, 4, 2, 1, 1, 1, 7))[0]
        if what == "merge" and choose.random() < 0.8:
            place, key = here
        self.number += 1
        run, crossed = Run(self.number, place, key, choose.random() < 0.4), what in ("verify --shared", "verify", "capture") and choose.random() < 0.4
        story.append(f"   meanwhile {run.number}: {what} place {place}, {key}, {'passes' if run.passes else 'fails'}{', ends after it' if crossed else ''}")
        work = {"verify --shared": lambda: self.do_verify(run, True), "verify": lambda: self.do_verify(run, False), "capture": lambda: self.do_capture(run),
                "hook": lambda: self.do_capture(run, hook=True), "merge": lambda: self.do_merge(place, key), "character": lambda: self.do_character(place),
                "delete": lambda: self.do_edit(place, "delete"), "forget": lambda: self.do_forget(place, key), "drop": lambda: self.do_drop(place, key),
                "store": lambda: self.do_store(place)}[what]
        if what in ("store", "verify") and choose.random() < 0.7:  # the command of the run that goes on fails, after a check and for a hook
            place, key = here
            run = Run(self.number, place, key, False)
            story[-1] += f": {key} fails twice in place {place}"
            return lambda: (what == "store" and self.do_store(place), self.do_verify(run, False), self.do_capture(run, hook=True)), lambda: None
        if not crossed:
            return work, lambda: None
        begun, release, problems = threading.Event(), threading.Event(), []

        def wait():
            begun.set()
            if not release.wait(60):
                raise RuntimeError("the other run did not end")

        def thread():
            try:
                work()
            except BaseException as exc:
                problems.append(exc)
            finally:
                begun.set()

        run.during = wait
        other = threading.Thread(target=thread, daemon=True)

        def start():
            other.start()
            begun.wait(60)

        def finish():
            release.set()
            if other.ident is not None:
                other.join(60)
            if problems:
                raise problems[0]

        return start, finish

    def play(self, seed):
        self.random = choose = random.Random(seed)
        self.clocks = [datetime(2030, 1, 1) + timedelta(days=choose.choice((0, 0, -400, 400))) for _ in self.roots]
        self.checks, self.captures, self.stored_failures = [{}, {}, {}], [{}, {}, {}, {}], 0
        self.reports, self.copies = [], {}
        self.lines, self.strange, self.files, self.whole = {}, set(), [""] * 4, [None] * 4
        self.works = [True] + [choose.random() < 0.5 for _ in self.roots[1:]]  # whether it has the task open
        for place, (root, text) in enumerate(zip(self.roots, self.clean)):
            self.save(place, text.replace("\n", "\r\n") if place == 3 and seed % 2 else text)
            pad = root / "wiki/tasks/scratchpad.md"
            if place and self.works[place]:
                pad.write_bytes((self.root / "wiki/tasks/scratchpad.md").read_bytes())
            for path in ([pad] if not self.works[place] else []) + [self.records(capture.KIND, root=root), self.records(verify.VERIFY, "TASK-001", root)]:
                if path.exists():
                    path.unlink()
        self.outcome = verify.Outcome(*[None] * len(verify.Outcome._fields))._replace(seconds=0.0, output="", reason="", skip_hint="")
        first, folder = seed % len(COMMANDS), choose.randrange(2)
        self.keys = [(first, folder), ({0: 1, 1: 0, 3: 4, 4: 3}.get(first, first), folder), (PLAIN, choose.randrange(2)), (PLAIN, 0)]
        if choose.random() < 0.5:  # only one command and its twin, so that more happens to each of them
            del self.keys[2:]
        story, latest, self.number = [], None, 0
        for step in range(1, STEPS + 1):
            for place in range(len(self.roots)):
                self.clocks[place] += timedelta(seconds=choose.choice((0, 0, 0, 1, 1, -3, 90000, -90000)))
            self.number += 1
            place, key, passes = choose.choice((0, 0, 1, 1, 2, 3)), choose.choice(self.keys), choose.random() < 0.5
            if latest and choose.random() < 0.6:  # often the same check in the same place again
                place, key = latest
            failing = sorted({(other, name) for other in range(len(self.roots)) for store in (self.captures[other], self.checks[self.stores[other]])
                              for name, item in store.items() if item["at"]})
            if failing and choose.random() < 0.4:  # often the pass that an open failure waits for
                (place, key), passes = choose.choice(failing), True
            latest, how = (place, key), choose.choice(("command", "result", "folder", "words", "words", "delete"))
            run, finish = Run(self.number, place, key, passes), lambda: None
            name, work = choose.choices((
                ("verify --shared", lambda: self.do_verify(run, True)), ("verify", lambda: self.do_verify(run, False)), ("capture", lambda: self.do_capture(run)),
                ("hook", lambda: self.do_report(place, key, passes, run.number)), ("store", lambda: self.do_store(place)), ("forget", lambda: self.do_forget(place, key)), ("drop", lambda: self.do_drop(place, key)),
                ("merge", lambda: self.do_merge(place, key)), (how, lambda: self.do_edit(place, how)), ("character", lambda: self.do_character(place)),
                ("older", lambda: self.do_legacy(place, passes, run.number))), (10, 2, 4, 6, 2, 1, 1, 4, 3, 4, 1))[0]
            story.append(f"{self.number}: {name} place {place}, {key}, {'passes' if passes else 'fails'}")
            if name in ("verify --shared", "verify", "capture") and choose.random() < 0.6:
                start, finish = self.rival(place, key, story)
                if name == "verify --shared" and choose.random() < 0.4:
                    run.before_line = start
                    story[-1] += ", before the line is written"
                else:
                    run.during = start
            try:
                try:
                    work()
                finally:
                    finish()
                self.compare(place, (place,) if step % 4 == 0 or seed % 4 == 0 else ())
            except Exception as exc:
                raise AssertionError("\n".join([f"history {seed}:", *story, f"{type(exc).__name__}: {exc}"])) from exc

    def test_no_failure_disappears_and_no_secret_is_shown(self):
        played, self.real_share = 0, verify._share
        for where, name, value in ((verify, "stamp", self.stamp), (verify, "execute_watched", self.execute), (verify, "_share", self.write_line),
                                   # The repositories stay where they are, so Git has to say that only once.
                                   *((where, name, lru_cache(None)(getattr(where, name))) for where, name in (
                                       (localstate, "state_base"), (capture, "worktree_id"), (capture, "label"), (capture, "git_info"), (capture, "linked_worktrees")))):
            patch = mock.patch.object(where, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for seed in range(FIRST, FIRST + HISTORIES):
            self.play(seed)
            played += 1
        self.assertEqual(played, HISTORIES)
        if (HISTORIES, FIRST) != (12, 1):
            print(f"{played} histories from seed {FIRST}")


if __name__ == "__main__":
    unittest.main()
