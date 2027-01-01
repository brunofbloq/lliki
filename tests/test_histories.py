"""Random histories of checks, captures and shared lines against a plain model (TASK-152, DEC-086).

No failure may leave the records, the task file, the context or the summary unless a later pass of the same
check, or an explicit ``forget`` or ``drop``, took it away; "later" is the order in which things happened here,
also when the clock is set back. Every run has a number, which is its exit code and its count of tests, so each
view is compared by which run it names. Two worktrees share a record; two other clones have their own. Each step
compares the records and the task files with the model, what the readers find, every fourth one the pages too.
``LLIKI_HISTORIES=200`` plays that many histories, ``LLIKI_HISTORY_SEED`` starts at another one.
"""
from __future__ import annotations

import json
import os
import random
import re
import runpy
import unittest
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from unittest import mock

# Read first: the isolation removes every variable of lliki.
HISTORIES, FIRST = int(os.environ.get("LLIKI_HISTORIES", "12")), int(os.environ.get("LLIKI_HISTORY_SEED", "1"))
runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import capture, changesummary, localstate, takeover, verify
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
            ["tool", "-u", "-Hello:SECRET", "-o", "docker", "-u", "123:98765", "https://bob:TOPsecret=SECRET@host"])
PLAIN = 2
BEGIN, END = (f"<!-- lliki:managed:{word} id=task-checks -->" for word in ("start", "end"))


class Line:
    """A line of a task file: which run wrote it, for which check, and what somebody made of it."""

    def __init__(self, run, ident, name, folder, failed):
        self.run, self.ident, self.now = run, ident, (name, folder, failed)
        self.written = self.now

    def copy(self):
        line = Line(self.run, self.ident, *self.written)
        line.now = self.now
        return line


@point_tests.without_inherited
class HistoryTests(point_tests.Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()
        self.roots = [self.root, self.worktree(), *(self.root.parent / name for name in ("clone", "clone2"))]
        for root in self.roots[2:]:
            self.ok("clone", "-q", str(self.root), str(root))
        self.stores = (0, 0, 1, 2)  # the record that each place uses
        self.clean = [(root / REL).read_bytes() for root in self.roots]

    # ------------------------------------------------------------------ the clock and the program that runs

    def stamp(self, moment=None, shift=0.0):
        when = self.now if moment is None else datetime.strptime(moment, verify._STAMP)
        return (when + timedelta(seconds=shift)).strftime(verify._STAMP)

    def sleep(self, seconds):
        self.now += timedelta(seconds=1)

    def execute(self, *args, **kwargs):
        self.now += timedelta(seconds=self.lasts)
        self.arrives()
        return (verify.Outcome(*self.outcome._replace(result="passed" if self.passes else "failed", exit_code=0 if self.passes else self.number,
                                                      tests=self.number)), verify.Seen(True, set(), set(), ""))

    # ------------------------------------------------------------------ what happens, in the product and in the model

    def near(self, place):
        return [other for other, store in enumerate(self.stores) if store == self.stores[place]]

    def close(self, place, key, began, for_task):
        """A pass of ``key`` in ``place``, whose run began at ``began``."""
        for other in self.near(place):
            entry = self.captures[other].get(key)
            if entry and entry["time"] < began and (other == place or (entry["task"] and for_task)):
                del self.captures[other][key]
                self.marks[other][key] = began

    def latest(self, place, key):
        """The time of a failure: never before a pass that is recorded already, whatever the clock says."""
        check = self.checks[self.stores[place]].get(key)
        return max([self.now, *(self.marks[other][key] for other in self.near(place) if key in self.marks[other])]
                   + ([check["began"]] if check and check["passes"] else []))

    def do_verify(self, place, key, passes, shared):
        store = self.stores[place]
        checks = self.checks[store]
        known = [item[key]["time"] for item in (checks, *(self.captures[other] for other in self.near(place))) if key in item and not item[key].get("passes")]
        began = self.now + timedelta(seconds=1 if self.now in known else 0)
        there = {(line.run, line.now) for line in self.lines[place]}  # a second copy that comes later is the same failure
        self.passes, command, root = passes, COMMANDS[key[0]], self.roots[place]
        found = verify.run(root, find_task(root, "TASK-001"), command, watch=["src/a.py"], cwd=FOLDERS[key[1]], shared=shared)
        old = checks.get(key)
        kept = bool(passes and old and not old["passes"] and began <= old["time"])
        self.assertEqual((found["ok"], found["shared"]), (passes and not kept, shared and not kept))
        if not kept:
            check = checks[key] = {"ident": None, "line": None, **(old or {}), "run": self.number, "passes": passes, "later": False, "place": place, "began": began,
                                   "time": self.now if passes else self.latest(place, key)}
        if passes:  # every check is of the one task
            self.close(place, key, began, True)
        if shared and not kept:
            check["ident"] = check["ident"] or object()
            check["line"] = self.number
            self.lines[place] = [line for line in self.lines[place] if not self.replaces(check["ident"], key, passes, line, there)]
            self.lines[place].append(Line(self.number, check["ident"], capture.shown(command), key[1], not passes))

    def replaces(self, ident, key, passes, line, there):
        name, folder, failed = line.now
        if line.ident is ident:
            return line.now == line.written
        if name != capture.shown(COMMANDS[key[0]]):
            return False
        return not failed if folder is None else passes and failed and folder == key[1] and key[0] == PLAIN and (line.run, line.now) in there

    def do_hook(self, place, key, passes):
        works = self.works[place]
        capture.record(self.roots[place], verify.command_text(COMMANDS[key[0]]), 0 if passes else self.number, cwd=self.roots[place] / FOLDERS[key[1]])
        store = self.stores[place]
        if passes:
            self.close(place, key, self.now, works)
            check = self.checks[store].get(key)
            if check and not check["passes"] and check["time"] < self.now and (works or check["place"] == place):
                check["later"] = True
        else:
            old = self.captures[place].get(key)
            self.captures[place][key] = {"run": self.number, "task": works, "time": max(self.latest(place, key), old["time"] if old else self.now)}
            self.marks[place].pop(key, None)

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

    def rewrite(self, place, texts, lines):
        """The task file as a merge or a person leaves it."""
        path = self.roots[place] / REL
        body = path.read_text(encoding="utf-8")
        if BEGIN not in body:
            body += f"\n{BEGIN}\n## Recorded checks\n\n{END}\n"
        before, _, rest = body.partition(BEGIN)
        rest = rest.partition(END)[2]
        path.write_text("\n".join([before + BEGIN, "## Recorded checks", "", *texts, END]) + rest, encoding="utf-8")
        self.lines[place] = lines

    def do_merge(self, place):
        """A line of another task file comes into this one, as by a merge that kept both, or of this one again."""
        other = self.random.randrange(len(self.roots))
        if self.lines[other]:
            chosen = self.random.randrange(len(self.lines[other]))
            where = self.random.randrange(len(self.lines[place]) + 1)
            texts, lines = self.file_lines(place), list(self.lines[place])
            texts.insert(where, self.file_lines(other)[chosen])
            lines.insert(where, self.lines[other][chosen].copy())
            self.rewrite(place, texts, lines)

    def do_edit(self, place, how):
        if not self.lines[place]:
            return
        chosen = self.random.randrange(len(self.lines[place]))
        texts, lines = self.file_lines(place), list(self.lines[place])
        text, line = texts[chosen], lines[chosen].copy()
        name, folder, failed = line.now
        if how == "delete":
            del texts[chosen], lines[chosen]
        else:
            if how == "command":
                old, name = name, "other" + name[4:] if name.startswith("tool") else "tool" + name[5:]
                text = text.replace(f"- `{old}`", f"- `{name}`")
            elif how == "result" or folder is None:
                text = text.replace("`: failed", "`: passed") if failed else text.replace("`: passed", "`: failed")
                failed = not failed
            else:
                folder, text = 1 - folder, text.replace(f" in `{FOLDERS[folder]}`", f" in `{FOLDERS[1 - folder]}`")
            line.now = (name, folder, failed)
            texts[chosen], lines[chosen] = text, line
        self.rewrite(place, texts, lines)

    def do_legacy(self, place, passes):
        """A line of 1.4.0, without a folder and an id."""
        line = Line(self.number, None, "tool plain", None, not passes)
        self.rewrite(place, self.file_lines(place) + [f"- `tool plain`: {'passed' if passes else 'failed'}, {self.number} tests at `abc` (2030-01-01)"],
                     self.lines[place] + [line])

    # ------------------------------------------------------------------ what can be seen

    def stored(self, place):
        return verify._load(self.roots[place], find_task(self.roots[place], "TASK-001"))

    def key_of(self, check):
        return COMMANDS.index(check["command"]), FOLDERS.index(check["cwd"])

    def file_lines(self, place):
        return [line for line in (self.roots[place] / REL).read_text(encoding="utf-8").split("\n") if re.match(r"- `(?:tool|other) ", line)]

    def compare(self, acted, pages):
        """The records and the task files, what the readers say where the step ``acted``, and for the places ``pages``
        also what the commands print, which takes longer."""
        texts, kept = [], []
        for place, root in enumerate(self.roots):
            checks = self.checks[self.stores[place]]
            self.assertEqual({self.key_of(item): (item["tests"], item["result"] == "passed") for item in self.stored(place)},
                             {key: (check["run"], check["passes"]) for key, check in checks.items()})
            self.assertEqual(sorted(item["exit_code"] for item in capture._load(root)["captures"] if item["state"] == capture.FAILING),
                             sorted(entry["run"] for entry in self.captures[place].values()))
            self.assertEqual([self.read_line(line) for line in self.file_lines(place)], [(line.run, *line.now) for line in self.lines[place]])
            path = self.records(capture.KIND, root=root)
            kept += [path.read_text(encoding="utf-8")] if path.exists() else []
            texts.append((root / REL).read_text(encoding="utf-8"))
            said = self.readers(place, root, checks) if place in self.near(acted) else ()
            if place in pages:
                texts += self.pages(place, root, checks, *said)
        for text in texts:
            self.assertNotRegex(text, "SECRET|ACCOUNT|98765|TOP")
        for text in kept:  # a capture keeps the path on this machine, and never the secret
            self.assertNotRegex(text, "SECRET|98765|TOP")

    def read_line(self, line):
        name, state, run, folder = re.match(r"- `(.*?)`: (passed|failed), (\d+) tests? at `[^`]*`[^(]*\([^)]*\)(?: in `([^`]*)`, id \w{8})?$", line).groups()
        return int(run), name, None if folder is None else FOLDERS.index(folder), state == "failed"

    def readers(self, place, root, checks):
        """What every page is made from, compared by which run it names."""
        record = find_task(root, "TASK-001")
        published = {check["ident"]: check["line"] for check in checks.values() if check["ident"]}
        strange = [line for line in self.lines[place] if line.ident is None or line.now != line.written or published.get(line.ident) != line.run]
        found = verify.shared_elsewhere(root, record, (root / REL).read_text(encoding="utf-8"))
        self.assertEqual([(self.run_of(item.result), item.passed) for item in found], [(line.run, not line.now[2]) for line in strange])
        open_ones, stored = {}, verify._load(root, record)  # the same command in two worktrees is one entry
        for entries in (self.captures[other] for other in self.near(place)):
            for key, entry in entries.items():
                if entry["task"]:
                    open_ones.setdefault(key, set()).add(entry["run"])
        named = [item["exit_code"] for item in capture.task_failures(root, "TASK-001", stored)["never_passed"]]
        self.assertEqual([sum(run in runs for run in named) for runs in open_ones.values()] + [len(named)], [1] * len(open_ones) + [len(open_ones)])
        last = capture.last_failed(root, "TASK-001", stored)["last"]
        runs = {entry["run"] for other in self.near(place) for entry in self.captures[other].values()}
        runs |= {check["run"] for check in checks.values() if not check["passes"] and not check["later"]}
        self.assertIn(last["exit_code"] if last else None, runs or {None})
        return strange, named, last

    def run_of(self, result):
        return int(re.search(r", (\d+) test", result).group(1))

    def pages(self, place, root, checks, strange, named, last):
        data = changesummary.summarize(root, find_task(root, "TASK-001"), base_ref="HEAD")
        self.assertEqual([self.run_of(item["result"]) for item in data["shared_checks"]], [line.run for line in strange])
        failed = {check["run"] for check in checks.values() if not check["passes"]}
        self.assertEqual({check["tests"] for check in data["checks"] if check["state"] == "failed"}, failed)
        self.assertEqual([item["exit_code"] for item in data["failures"]["never_passed"]], named)
        texts = [changesummary.render(data), json.dumps(data), json.dumps(capture.listing(root))]
        if self.works[place]:
            found = json.loads(self.view("--json", root=root))["work"]
            self.assertEqual(found["checks"]["attention_count"], len(failed) + sum(line.now[2] for line in strange))
            self.assertEqual(found["last_failed"] and found["last_failed"]["exit_code"], last and last["exit_code"])
            texts += [self.view(root=root), json.dumps(found)]
        return texts

    def play(self, seed):
        self.random = choose = random.Random(seed)
        self.now = datetime(2030, 1, 1)
        self.checks, self.captures, self.marks, self.lines = [{}, {}, {}], [{}, {}, {}, {}], [{}, {}, {}, {}], [[], [], [], []]
        self.works = [True] + [choose.random() < 0.5 for _ in self.roots[1:]]  # whether it has the task open
        for place, (root, text) in enumerate(zip(self.roots, self.clean)):
            (root / REL).write_bytes(text)
            pad = root / "wiki/tasks/scratchpad.md"
            if place and self.works[place]:
                pad.write_bytes((self.root / "wiki/tasks/scratchpad.md").read_bytes())
            for path in ([pad] if not self.works[place] else []) + [self.records(capture.KIND, root=root), self.records(verify.VERIFY, "TASK-001", root)]:
                if path.exists():
                    path.unlink()
        self.outcome = verify.Outcome(*[None] * len(verify.Outcome._fields))._replace(seconds=0.0, output="", reason="", skip_hint="")
        first, folder = seed % len(COMMANDS), choose.randrange(2)
        story, keys = [], [(first, folder), ({0: 1, 1: 0, 3: 4, 4: 3}.get(first, first), folder), (PLAIN, choose.randrange(2)), (PLAIN, 0)]
        latest = None
        for self.number in range(1, STEPS + 1):
            self.now += timedelta(seconds=choose.choice((0, 0, 1, 1, 2, -3)))
            self.lasts = choose.choice((0, 1))
            place, key, passes = choose.choice((0, 0, 1, 1, 2, 3)), choose.choice(keys), choose.random() < 0.5
            if latest and choose.random() < 0.4:  # often the same check in the same place again
                place, key = latest
            latest, how = (place, key), choose.choice(("command", "result", "folder", "delete"))
            self.arrives = (lambda: self.do_merge(place)) if choose.random() < 0.35 else lambda: None
            name, step = choose.choices((
                ("verify --shared", lambda: self.do_verify(place, key, passes, True)), ("verify", lambda: self.do_verify(place, key, passes, False)),
                ("hook", lambda: self.do_hook(place, key, passes)), ("forget", lambda: self.do_forget(place, key)), ("drop", lambda: self.do_drop(place, key)),
                ("merge", lambda: self.do_merge(place)), (how, lambda: self.do_edit(place, how)), ("1.4.0", lambda: self.do_legacy(place, passes))),
                (8, 3, 6, 1, 1, 4, 3, 1))[0]
            story.append(f"{self.number}: {self.now:%M:%S} {name} place {place}, command {key[0]}, folder {key[1]}, {'passes' if passes else 'fails'}")
            try:
                step()
                self.compare(place, (place,) if self.number % 4 == 0 else ())
            except Exception as exc:
                raise AssertionError("\n".join([f"history {seed}:", *story, f"{type(exc).__name__}: {exc}"])) from exc

    def test_no_failure_disappears_and_no_secret_is_shown(self):
        played = 0
        for where, name, value in ((verify, "stamp", self.stamp), (verify, "execute_watched", self.execute), (capture, "_pause", self.sleep),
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
