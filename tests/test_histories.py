"""Random histories of checks, captures and shared lines against a plain model (TASK-152, DEC-086).

No failure may leave the records, the task file, the context or the summary unless a later pass of the same
check, or an explicit ``forget`` or ``drop``, took it away. Each step compares the records and the task files with the model, every fourth one the pages too.
``LLIKI_HISTORIES=200`` plays that many histories, ``LLIKI_HISTORY_SEED`` starts at another one.
"""
from __future__ import annotations

import json
import os
import random
import runpy
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

# Read first: the isolation removes every variable of lliki.
HISTORIES, FIRST = int(os.environ.get("LLIKI_HISTORIES", "6")), int(os.environ.get("LLIKI_HISTORY_SEED", "1"))
runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import capture, changesummary, verify
from lliki.core.tasks import find_task

try:
    import test_checkpoint as point_tests
    from test_takeover_view import REL
except ImportError:  # run as tests.test_histories
    from tests import test_checkpoint as point_tests
    from tests.test_takeover_view import REL

STEPS = 16
SECRETS, ACCOUNTS, FOLDERS = ("firstSECRET", "second,SECRET x"), ("annaACCOUNT", "bob ACCOUNT"), (".", "src")


@point_tests.without_inherited
class HistoryTests(point_tests.Case):
    def setUp(self):
        super().setUp()
        self.start_on_branch()
        self.roots = [self.root, self.worktree()]
        self.same_task = False
        self.clean = [(root / REL).read_bytes() for root in self.roots]

    # ------------------------------------------------------------------ the clock and the program that runs

    def stamp(self, moment=None, shift=0.0):
        when = self.now if moment is None else datetime.strptime(moment, verify._STAMP)
        return (when + timedelta(seconds=shift)).strftime(verify._STAMP)

    def sleep(self, seconds):
        self.now += timedelta(seconds=1)

    def execute(self, *args, **kwargs):
        self.now += timedelta(seconds=self.lasts)
        return (verify.Outcome(*self.outcome._replace(result="passed" if self.passes else "failed", exit_code=0 if self.passes else 1)),
                verify.Seen(True, set(), set(), ""))

    # ------------------------------------------------------------------ what happens, in the product and in the model

    def command(self, key):
        secret, _ = key
        return ["tool", f"--token={SECRETS[secret]}", f"/home/{ACCOUNTS[secret]}/file"]

    def close(self, place, key, began, for_task):
        """A pass of ``key`` in the worktree ``place``, whose run began at ``began``."""
        for other, entries in enumerate(self.captures):
            entry = entries.get(key)
            if entry and entry["failed"] < began and (other == place or (entry["task"] and for_task)):
                del entries[key]

    def works(self, place):
        return place == 0 or self.same_task

    def do_verify(self, place, key, passes, shared):
        seconds = [item[key]["failed"] for item in (self.checks, *self.captures) if key in item and item[key]["failed"]]
        began = self.now + timedelta(seconds=1 if self.now in seconds else 0)
        self.passes = passes
        root = self.roots[place]
        found = verify.run(root, find_task(root, "TASK-001"), self.command(key), watch=["src/a.py"], cwd=FOLDERS[key[1]], shared=shared)
        self.assertEqual(found["ok"], passes)
        check = self.checks.setdefault(key, {"id": None})
        check.update(failed=None if passes else self.now, later=False, place=place)
        if passes:  # every check is of the one task
            self.close(place, key, began, True)
        if shared:
            check["id"] = check["id"] or object()
            lines = self.lines[place]
            once = sum(line[0] is check["id"] for line in lines) == 1
            self.lines[place] = [line for line in lines if not (line[0] is check["id"] and (once or not line[2]))]
            self.lines[place].append((check["id"], key[1], not passes))

    def do_hook(self, place, key, passes):
        folder = self.roots[place] / FOLDERS[key[1]]
        capture.record(self.roots[place], verify.command_text(self.command(key)), 0 if passes else 1, cwd=folder)
        if passes:
            self.close(place, key, self.now, self.works(place))
            check = self.checks.get(key)
            if check and check["failed"] and check["failed"] < self.now and (self.works(place) or check.get("place") == place):
                check["later"] = True
        else:
            self.captures[place][key] = {"failed": self.now, "task": self.works(place)}

    def do_forget(self, key):
        if key in self.checks:
            number = next(item["number"] for item in self.stored() if self.key_of(item) == key)
            verify.forget(self.root, find_task(self.root, "TASK-001"), number)
            del self.checks[key]

    def do_drop(self, place, key):
        if key in self.captures[place]:
            found = [item["number"] for item in capture._load(self.roots[place])["captures"] if item["state"] == capture.FAILING]
            capture.drop(self.roots[place], found)
            self.captures[place].clear()

    def do_merge(self, place):
        """A line of the other task file comes into this one, as by a merge that kept both."""
        other = self.lines[1 - place]
        if other:
            chosen = self.random.randrange(len(other))
            text = self.file_lines(1 - place)[chosen]
            path = self.roots[place] / REL
            body, mark = path.read_text(encoding="utf-8"), "<!-- lliki:managed:end id=task-checks -->"
            if mark in body:
                path.write_text(body.replace(mark, f"{text}\n{mark}"), encoding="utf-8")
                self.lines[place].append(other[chosen])

    # ------------------------------------------------------------------ what can be seen

    def stored(self):
        return verify._load(self.root, find_task(self.root, "TASK-001"))

    def key_of(self, check):
        return next((secret, FOLDERS.index(check["cwd"])) for secret in (0, 1) if SECRETS[secret] in check["command"][1])

    def file_lines(self, place):
        return [line for line in (self.roots[place] / REL).read_text(encoding="utf-8").split("\n") if line.startswith("- `tool ")]

    def compare(self, pages):
        """The records and the task files, and with ``pages`` also what the commands print, which takes longer."""
        self.assertEqual({self.key_of(item): item["result"] != "passed" for item in self.stored()},
                         {key: bool(check["failed"]) for key, check in self.checks.items()})
        outputs, kept = [self.view()] if pages else [], []
        for place, root in enumerate(self.roots):
            self.assertEqual(sum(item["state"] == capture.FAILING for item in capture._load(root)["captures"]), len(self.captures[place]))
            lines = self.file_lines(place)
            self.assertEqual([(f" in `{FOLDERS[folder]}`, id " in line and ("`: failed" in line) == failed)
                              for line, (_, folder, failed) in zip(lines, self.lines[place])], [True] * len(self.lines[place]), lines)
            self.assertEqual(len(lines), len(self.lines[place]), lines)
            path = self.records(capture.KIND, root=root)
            kept += [path.read_text(encoding="utf-8")] if path.exists() else []
            outputs.append((root / REL).read_text(encoding="utf-8"))
            if not pages:
                continue
            data = changesummary.summarize(root, find_task(root, "TASK-001"), base_ref="HEAD")
            known = [check["id"] for check in self.checks.values() if check["id"]]
            ids = [line[0] for line in self.lines[place]]
            strange = sum(failed and (ident not in known or ids.count(ident) > 1) for ident, _, failed in self.lines[place])
            self.assertEqual(sum(not item["result"].startswith("passed") for item in data["shared_checks"]), strange)
            self.assertEqual(sum(check["state"] == "failed" for check in data["checks"]), sum(bool(c["failed"]) for c in self.checks.values()))
            open_ones = {key for entries in self.captures for key, entry in entries.items() if entry["task"]}
            self.assertEqual(len(data["failures"]["never_passed"]), len(open_ones))
            outputs += [changesummary.render(data), json.dumps(data), json.dumps(capture.listing(root))]
        for text in outputs:
            self.assertNotRegex(text, "SECRET|ACCOUNT")
        for text in kept:  # a capture keeps the path on this machine, and never the secret
            self.assertNotIn("SECRET", text)
        failing = any(self.captures) or any(check["failed"] and not check["later"] for check in self.checks.values())
        if pages:
            self.assertEqual("Last failure (exit" in outputs[0], failing, outputs[0])

    def play(self, seed):
        self.random = choose = random.Random(seed)
        self.now = datetime(2030, 1, 1)
        self.checks, self.captures, self.lines = {}, [{}, {}], [[], []]
        self.same_task = choose.random() < 0.5
        pad = self.roots[1] / "wiki/tasks/scratchpad.md"
        pad.write_bytes((self.root / "wiki/tasks/scratchpad.md").read_bytes()) if self.same_task else pad.unlink() if pad.exists() else None
        for root, text in zip(self.roots, self.clean):
            (root / REL).write_bytes(text)
            self.records(capture.KIND, root=root).unlink() if self.records(capture.KIND, root=root).exists() else None
        path = self.records(verify.VERIFY, "TASK-001")
        path.unlink() if path.exists() else None
        self.outcome = verify.Outcome(*[None] * len(verify.Outcome._fields))._replace(seconds=0.0, output="", reason="", skip_hint="")
        story = []
        for number in range(1, STEPS + 1):
            self.now += timedelta(seconds=choose.choice((0, 0, 1)))
            self.lasts = choose.choice((0, 1))
            place, key, passes = choose.randrange(2), (choose.randrange(2), choose.randrange(2)), choose.random() < 0.5
            if story and choose.random() < 0.6:  # often the same check in the same place again
                place, key = latest
            latest = place, key
            name, step = choose.choices((
                ("verify --shared", lambda: self.do_verify(place, key, passes, True)), ("verify", lambda: self.do_verify(place, key, passes, False)),
                ("hook", lambda: self.do_hook(place, key, passes)), ("forget", lambda: self.do_forget(key)), ("drop", lambda: self.do_drop(place, key)),
                ("merge", lambda: self.do_merge(place))), (6, 3, 6, 1, 1, 2))[0]
            story.append(f"{self.now:%S} {name} worktree {place}, secret {key[0]}, folder {key[1]}, {'passes' if passes else 'fails'}")
            try:
                step()
                self.compare(number % 4 == 0)
            except Exception as exc:
                raise AssertionError("\n".join([f"history {seed}:", *story, f"{type(exc).__name__}: {exc}"])) from exc

    def test_no_failure_disappears_and_no_secret_is_shown(self):
        played = 0
        with mock.patch.object(verify, "stamp", self.stamp), mock.patch.object(verify, "execute_watched", self.execute), \
                mock.patch.object(capture.time, "sleep", self.sleep):
            for seed in range(FIRST, FIRST + HISTORIES):
                self.play(seed)
                played += 1
        self.assertEqual(played, HISTORIES)
        if (HISTORIES, FIRST) != (6, 1):
            print(f"{played} histories from seed {FIRST}")


if __name__ == "__main__":
    unittest.main()
