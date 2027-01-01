"""One rule for the sections that lliki keeps in a file: where they are, and when nobody can tell (TASK-153)."""
from __future__ import annotations

import json
import random
import re
import runpy
import shutil
import time
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import completion, patching, readme

from test_verify import PY, VerifyCase
from wp03_support import run

IDS = ("task-evidence", "task-completion", "task-checks", "lliki-readme", "other")


def block(ident, *inside):
    begin, end = patching.marker_pair(ident)
    return "\n".join([begin, *(inside or ("old",)), end])


def build(seed):
    """``(parts, place, damage)``: a random file as the text of each part, the number of the part that is the right section
    of each id, and the kinds of damage in it."""
    pick = random.Random(seed)
    parts, place, damage = [], {}, []
    for ident in pick.sample(IDS, pick.randint(1, 3)):
        begin, end = patching.marker_pair(ident)
        other = patching.marker_pair("third")
        for _ in range(pick.randint(0, 2)):  # text, with examples of markers that are text too
            parts.append(pick.choice((
                "Words.", "- item\n- item", "# Heading", f"```\n{begin}\n{end}\n```", f"~~~~\n{end}\n~~~\n{begin}\n~~~~", f"> {begin}\n> {end}",
                f"Write `{begin}` first.", f"Words.\n\n    {begin}\n    x\n    {end}", f"- a\n\n      {begin}\n      x\n\n- b", f"- a\n  ```\n  {begin}\n  ```",
                "<!-- a note\n- of two lines -->")))
        kind = pick.randrange(18)
        deep = " " * pick.randint(4, 8)
        wrong = {
            0: f"Words.\n{deep}{begin}\nold\n{end}", 1: f"- a\n  {begin}\n  old\n  {end}", 2: f"1. a\n\n   {begin}\n   old\n\n   {end}", 3: f"- {begin}\n  old\n{end}",
            4: f"{begin}\nold", 5: f"old\n{end}", 6: f"{block(ident)}\n\n{block(ident)}", 7: f"{end}\nold\n{begin}", 8: f"{begin}\nold words {end}",
            9: f"{begin}\n{other[0]}\nkeep\n{other[1]}\n{end}", 10: f"{begin}\n{other[0]}\nkeep\n{end}\n{other[1]}",
            12: f"{begin}\n- old\n  {end}", 13: f" {begin}\n- old\n\n   {end}",
            11: f"{begin.replace('<!-- ', '<!--')}\nold\n{end}",
        }.get(kind)
        if wrong is None or pick.random() < 0.6:
            place[ident] = len(parts)
            inside = pick.choice(("old", "# Old", "- old", ""))
            # Two spaces after a list item are inside the item, but an end closes a start after the same spaces.
            spaces = [" " * pick.randint(0, 1 if before.startswith("- ") else 3) for before in (parts[-1] if parts else "", inside)]
            if pick.random() < 0.5:
                spaces[1] = spaces[0]
            parts.append(f"{spaces[0]}{begin}\n{inside}\n{spaces[1]}{end}")
        else:
            damage.append(kind)
            parts.append(wrong)
    if pick.random() < 0.5:
        parts.append("The end.")
    return parts, place, damage


def check_file(test, seed):
    parts, place, damage = build(seed)
    nl = random.Random(seed).choice(("\n", "\r\n"))

    def whole(items):
        return ("\n\n".join(items) + "\n").replace("\n", nl)

    text, words = whole(parts), f"seed {seed}, {damage}\n" + whole(parts)
    test.assertEqual(bool(patching.regions(text).damage), bool(damage), words)
    for ident in IDS:
        new = block(ident, "new")
        writers = {
            "replace": lambda: patching.replace_section(text, new, ident)[0],
            "remove": lambda: patching.remove_section(text, ident)[0],
            "append": lambda: patching.append_block(text, "More."),
        }
        if ident not in place:
            writers["add"] = lambda: patching.append_section(text, new, ident)
        if ident == completion.SECTION_ID:
            writers["evidence"] = lambda: completion.insert(text, new)
        if ident == readme.SECTION_ID:
            writers["readme"] = lambda: readme._with_section(text, True, [])[0]
        for name, write in writers.items():
            if damage:
                with test.assertRaises(patching.DamagedMarkers, msg=f"{name} {ident} {words}"):
                    write()
                continue
            after = write()
            test.assertLessEqual(sum((mark.id, mark.edge) == (ident, "start") for mark in patching.regions(after).markers), 1)
            if name == "append" or ident not in place and name not in ("replace", "remove"):
                test.assertTrue(after.startswith(text), words)
            elif ident not in place:
                test.assertEqual(after, text, words)
            elif name == "remove":
                test.assertEqual([item for item in after.replace(nl, "\n").rstrip("\n").split("\n\n") if item],
                                 whole(parts[:place[ident]] + parts[place[ident] + 1:]).replace(nl, "\n").rstrip("\n").split("\n\n")
                                 if len(parts) > 1 else [], words)
            else:
                made = readme._section([]) if name == "readme" else new
                test.assertEqual(after, whole([*parts[:place[ident]], made, *parts[place[ident] + 1:]]), words)


class RandomFileTests(unittest.TestCase):
    def test_writers_change_their_section_only_or_nothing(self):
        for seed in range(1500):
            check_file(self, seed)

    def test_malformed_text_takes_linear_time(self):
        begin, end = patching.marker_pair("x")
        for text in (f"{begin}\n" * 20000, f"{end}\n" * 20000, f"{begin}\n{end}\n" * 10000, f"- {begin}\n" * 20000,
                     "".join(patching.marker_pair(str(number))[0] + "\n" for number in range(20000))):
            started = time.monotonic()
            self.assertTrue(patching.problem(text))
            patching.read_section(text, "x")
            self.assertLess(time.monotonic() - started, 5, text[:60])


class CommandTests(VerifyCase):
    """Each command that writes a section, on each form of damage: the file keeps every byte, and the message names it."""

    FORMS = {
        "in a list": lambda text, begin, end: text.replace(begin, f"- x\n  {begin}"),
        "no end": lambda text, begin, end: text.replace(end, ""),
        "no start": lambda text, begin, end: text.replace(begin, ""),
        "twice": lambda text, begin, end: f"{text}\n{begin}\nmine\n{end}\n",
        "another inside": lambda text, begin, end: text.replace(end, f"{block('third', 'mine')}\n{end}"),
        "another across": lambda text, begin, end: f"{text.replace(end, patching.marker_pair('third')[0])}\nmine\n{end}\n"
                                                   f"{patching.marker_pair('third')[1]}\n",
        "another one damaged": lambda text, begin, end: f"{text}\n{patching.marker_pair('third')[0]}\nmine\n",
    }

    def setUp(self):
        super().setUp()
        self.path = next((self.root / "wiki" / "tasks").glob("TASK-001*.md"))
        self.lliki("task", "start", "TASK-001")

    def each(self, relative, ident, kind, commands):
        path = self.root / relative
        good = path.read_bytes().decode("utf-8")
        begin, end = patching.marker_pair(ident, kind)
        self.assertIn(begin, good)
        for form, change in self.FORMS.items():
            for command in commands:
                with self.subTest(file=relative, form=form, command=command[:3]):
                    bad = change(good, begin, end).encode("utf-8")
                    self.assertNotEqual(bad, good.encode("utf-8"))
                    path.write_bytes(bad)
                    at = command.index("--") if "--" in command else len(command)
                    code, out, err = run(*command[:at], "--root", str(self.root), *command[at:])
                    self.assertEqual(path.read_bytes(), bad, out + err)
                    self.assertRegex(out + err, rf"{re.escape(relative)}.*line \d+: ", f"exit {code}")
        path.write_bytes(good.encode("utf-8"))

    def test_the_task_file(self):
        pass_ = (PY, "-c", "print('fine')")
        self.lliki("task", "verify", "run", "TASK-001", "--shared", "--", *pass_)
        rel = self.path.relative_to(self.root).as_posix()
        self.each(rel, "task-checks", "managed", (
            ("task", "verify", "run", "TASK-001", "--shared", "--", *pass_), ("task", "evidence", "capture", "TASK-001"),
            ("task", "evidence", "add", "TASK-001", "AGENTS.md", "--shared"), ("task", "append", "TASK-001", "--heading", "More", "x"),
            ("task", "complete", "TASK-001", "--result", "Done.")))

    def test_contracts_indexes_and_the_issue_list(self):
        self.lliki("integration", "install", "generic")
        self.each("AGENTS.md", "generic-agent-contract", "managed", (("integration", "install", "generic"), ("integration", "remove", "generic")))
        self.lliki("integration", "install", "hermes")
        self.each(".hermes.md", "hermes-agent-contract", "managed", (("integration", "install", "hermes"), ("integration", "remove", "hermes")))
        self.each("wiki/docs/docs-index.md", "folder-index", "generated", (("index",), ("status", "--fix"), ("update",)))
        issues = self.root / "wiki" / "tasks" / "known-issues.md"
        self.lliki("issues", "new", "--title", "One", "--reproduce", "true")
        issues.write_bytes(issues.read_bytes() + f"\n{block('part')}\n".encode("utf-8"))
        self.each("wiki/tasks/known-issues.md", "part", "managed", (("issues", "new", "--title", "Two", "--reproduce", "true"),
                                                                     ("issues", "resolve", "KI-001", "--task", "TASK-001")))

    def test_markers_with_up_to_three_spaces_come_back_to_the_margin(self):
        self.lliki("integration", "install", "generic")
        for relative, ident, command in (("AGENTS.md", "generic-agent-contract", ("integration", "install", "generic")),
                                         ("wiki/docs/docs-index.md", "folder-index", ("status", "--fix"))):
            path = self.root / relative
            good = path.read_bytes()
            for nl in (b"\n", b"\r\n"):
                path.write_bytes(good.replace(b"<!-- lliki:", b" <!-- lliki:").replace(b"\n", nl))
                self.lliki(*command)
                self.assertEqual(path.read_bytes().replace(b"\r\n", b"\n"), good, relative)

    def test_a_failure_in_a_damaged_section_is_said_in_another_clone(self):
        self.lliki("task", "verify", "run", "TASK-001", "--shared", "--", PY, "-c", "raise SystemExit(1)", code=1)
        good = self.path.read_bytes().decode("utf-8")
        shutil.rmtree(self.root / ".git" / "lliki")  # another clone has no records
        begin, end = patching.marker_pair("task-checks")
        forms = {**self.FORMS, "two spaces": lambda text, begin, end: text.replace("<!-- lliki:", "  <!-- lliki:"),
                 "all two spaces": lambda text, begin, end: text.replace("<!-- lliki:", "  <!-- lliki:").replace("- `", "  - `")}
        for form, change in forms.items():
            with self.subTest(form=form):
                self.path.write_bytes(change(good, begin, end).encode("utf-8"))
                data = json.loads(self.lliki("task", "summary", "TASK-001", "--base", "HEAD", "--json"))
                self.assertEqual([item["result"].split(" ")[0] for item in data["shared_checks"]], ["failed"])
                damaged = "two spaces" not in form
                self.assertEqual(any("markers are damaged: line" in item for item in data["missing"]), damaged)
                out = self.lliki("context")
                self.assertIn("failed: ", out)
                self.assertEqual("markers are damaged: line" in out, damaged)
                self.assertEqual("markers are damaged" in self.lliki("task", "verify", "status", "TASK-001") + self.err, damaged)
                self.assertEqual("damaged-managed-markers" in self.lliki("doctor", "--json"), damaged)

    def test_a_line_changes_in_place_in_a_section_that_was_moved_in(self):
        """The markers and the line of lliki come back to the margin; the text of a person and the line ends stay."""
        command = ("task", "verify", "run", "TASK-001", "--shared", "--", PY, "-c", "print('fine')")
        self.lliki(*command)
        good = self.path.read_bytes().decode("utf-8")
        begin, end = patching.marker_pair("task-checks")
        first, rest = good.split(begin)
        inside, after = rest.split(end)
        for spaces in ("", " ", "  ", "   "):
            for nl in ("\n", "\r\n"):
                with self.subTest(spaces=len(spaces), nl=nl):
                    moved = "".join(f"{spaces}{line}\n" for line in f"{begin}{inside}\nMine.\n{end}".split("\n"))
                    kept = re.sub(r"(?m)^ +(<!-- lliki:|- `)", r"\1", moved).rstrip("\n")
                    self.path.write_bytes(f"{first}{moved}{after.lstrip(chr(10))}".replace("\n", nl).encode("utf-8"))
                    self.lliki(*command)
                    now = self.path.read_bytes().decode("utf-8")
                    self.assertEqual(now.count("\r\n"), now.count("\n") if nl == "\r\n" else 0)
                    self.assertEqual(now.replace("\r\n", "\n"), f"{first}{kept}\n{after.lstrip(chr(10))}")
                    status = json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))
                    self.assertEqual([check["shared"] for check in status["checks"]], [True])
