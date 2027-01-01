"""Acceptance criteria that the author linked to recorded checks (TASK-141, DEC-085)."""
from __future__ import annotations

import hashlib
import io
import json
import os
import random
import re
import runpy
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import List, NamedTuple, Tuple
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import changesummary, completion, contextexport, criteria, evidence, localstate, patching, takeover, tasks, verify

from test_verify import PY, VerifyCase
from wp03_support import git, mark_private, run

LIST = "- [ ] Value is one.\n  - nested point\n- [x] Ticked thing.\n- Third `code`.\n- Four.\n"
PASS = (PY, "-c", "print('fine')")
FAIL = (PY, "-c", "raise SystemExit(1)")
SKIP = (PY, "-c", "print('SKIPPED: no database')")
JUDGED = re.compile(r"\b(proven|proved|met|verified|covered|reviewed|satisfied|fulfilled)\b", re.IGNORECASE)


class ParseTests(unittest.TestCase):
    def texts(self, body):
        return [(item.number, item.text, item.open) for item in criteria.parse(body)]

    def test_items(self):
        self.assertEqual(self.texts("Intro\n\n" + LIST), [
            (1, "Value is one. - nested point", True), (2, "Ticked thing.", False), (3, "Third `code`.", True), (4, "Four.", True)])
        self.assertEqual(self.texts("1. a\n2) b\n* [X] c\n+ d"), [(1, "a", True), (2, "b", True), (3, "c", False), (4, "d", True)])
        self.assertEqual(self.texts("only text"), [])

    def test_a_list_in_a_code_block_is_no_criterion(self):
        for block in ("```\n- no\n```", "~~~~ text\n- no\n~~~\n- no\n~~~~", "```\n- no\n``` x\n- no\n````"):
            with self.subTest(block=block):
                self.assertEqual([item[0] for item in self.texts(f"- a\n{block}\n- b")], [1, 2])
                self.assertEqual([item[1] for item in self.texts(f"{block}\n- b")], ["b"])
        # A block that is never closed inside an item ends with the item.
        self.assertEqual(len(self.texts("- a\n  ```\n  x\n- b")), 2)
        self.assertEqual(len(self.texts("- ```\n  x\n- b")), 2)

    def test_a_heading_ends_a_criterion_and_records_of_lliki_are_none(self):
        self.assertEqual(self.texts("- a\n\n## Windows\n\nText.\n\n- b\n  ```\n  # no heading\n  ```"), [
            (1, "a", True), (2, "b ``` # no heading ```", True)])
        for name in ("Result", "Validation", "Recorded checks", "Completion Evidence", "Evidence", "Goal"):
            for level, other in ((1, 3), (2, 3), (2, 4)):  # a group of the author has any title
                text = f"{'#' * level} Acceptance Criteria\n\n- a\n\n{'#' * other} {name}\n\n- yes\n\n{'#' * other} More\n\n- b"
                self.assertEqual(([item.text for item in criteria.read(text)], criteria.problem(text)), (["a", "yes", "b"], None), name)

    def test_a_list_below_a_heading_that_lliki_writes_too(self):
        text = "# Acceptance Criteria\n\n- a\n\n## {}\n\n{}\n\n## More\n\n- b\n"
        for name in ("Result", "Validation"):
            self.assertEqual([item.text for item in criteria.read(text.format(name, "- x\n- y"))], ["a", "b"])
            self.assertIn(f"do not count the list under {name} in line 5,", criteria.problem(text.format(name, "- x\n- y")))
            self.assertIsNone(criteria.problem(text.format(name, "Words.")))
        self.assertEqual([item.text for item in criteria.read(text.format("Evidence", "- x"))], ["a", "x", "b"])

    def test_a_section_of_lliki_is_left_out_and_reading_goes_on(self):
        begin, end = patching.marker_pair("task-checks")
        for head, inside in (("##", "# Recorded checks"), ("#", "## Recorded checks"), ("#", "# Recorded checks")):
            text = f"{head} Acceptance Criteria\n\n- a\n{begin}\n{inside}\n\n- no\n{end}\n- b\n"
            self.assertEqual(([item.text for item in criteria.read(text)], criteria.problem(text)), (["a", "b"], None))
            damaged = text.replace(end + "\n", "")
            self.assertIn("the marker in line 4 is damaged", criteria.problem(damaged))
        self.assertEqual([item.text for item in criteria.read(f"## Acceptance Criteria\n\n- a\n{begin}\n- b\n")], ["a", "b"])
        for body in (f"- a\n\n      {begin}\n      red\n- b", f"- a `x\n  {begin}\n  red`\n- b", f"- a\n  {begin}\n  red\n  {end}\n- b",
                     f"- a\n\n  > {begin}\n  > red\n- b", f"- a\n  ```\n  {begin}\n  red\n  {end}\n  ```\n- b", "- a\n  <!-- red\n- b -->"):
            found, other = (criteria.parse(text) for text in (body, body.replace("red", "blue")))
            self.assertEqual((len(found), len(other), found[1].key), (2, 2, other[1].key), body)
            self.assertNotEqual(found[0].key, other[0].key, body)

    def test_windows_line_ends_and_comments(self):
        text = "# Acceptance Criteria\n\n<!-- - hint -->\n- a\n  b\n- c\n"
        self.assertEqual(criteria.read(text), criteria.read(text.replace("\n", "\r\n")))
        self.assertEqual([item.text for item in criteria.read(text)], ["a b", "c"])
        self.assertEqual(criteria.read("# Goal\n\n- a\n"), [])

    def test_malformed_text_takes_linear_time(self):
        size = 200000
        for body in ("`" * size, "```\n" * size, "- ```\n" * (size // 4), "- " * size, " " * size + "```", "- [ ]" + " " * size,
                     "- same\n" * (size // 4), "- a\n" + "  <!--\n" * (size // 4) + "-->", "- <!-- a\n" * (size // 4),
                     "<!-- lliki:managed:start id=task-checks -->\n" * (size // 20)):
            started = time.monotonic()
            items = criteria.parse(body)
            criteria.resolve(items, [item.key for item in items[:3]])
            self.assertLess(time.monotonic() - started, 5, body[:8])


PLAIN = "- x\n- y"
LISTED = {  # what stands in the section: the text of each criterion
    PLAIN: ["x", "y"], "* x\n* y": ["x", "y"], "+ x\n+ y": ["x", "y"], "1. x\n2. y": ["x", "y"], "1) x\n2) y": ["x", "y"],
    " - x\n - y": ["x", "y"], "  - x\n  - y": ["x", "y"], "   - x\n   - y": ["x", "y"], "-\tx\n-\ty": ["x", "y"],
    "  - x\n- y": ["x", "y"], "- x\n  - y": ["x - y"], "  - x\n    - y\n  - z": ["x - y", "z"], "- x\n\t- y\n- z": ["x - y", "z"],
    "1. x\n   - y\n2. z": ["x - y", "z"], "- x\n\n- y": ["x", "y"], "- x\n\n  more\n\n- y": ["x more", "y"],
    "Intro.\n\n- x": ["x"], "- [x] x\n- [ ] y": ["x", "y"], "- <!-- note --> x\n- y": ["x", "y"],
}
LOOSE = {  # the line in the section, and its text
    "    - x\n    - y": (1, "- x"), "\t- x": (1, "- x"), "> - x\n> - y": (1, "> - x"), "| x | y |\n|---|---|": (1, "| x | y |"),
    "Plain text.\nMore.": (1, "Plain text."), "TBD": (1, "TBD"), "### Part\n\nText.": (3, "Text."), "```\n- x\n```": (2, "- x"),
    "* * *": (1, "* * *"), "<!-- hint -->\nText.": (2, "Text."),
}


class FormTests(unittest.TestCase):
    """A section with text is never "none written": it has criteria, or a reason with the line."""

    HEAD = "# T\n\n## Acceptance Criteria\n\n"

    def test_lists(self):
        for body, texts in LISTED.items():
            for text in (f"{self.HEAD}{body}\n\n## Result\n", f"{self.HEAD}{body}".replace("\n", "\r\n")):
                with self.subTest(text=text):
                    items, problem = criteria.find(text)
                    self.assertEqual(([item.text for item in items], problem), (texts, None))

    def test_other_text(self):
        for body, (line, shown) in LOOSE.items():
            with self.subTest(body=body):
                found = criteria.find(f"{self.HEAD}{body}\n\n## Result\n")
                self.assertEqual(found, ([], f"the acceptance criteria cannot be read as a list, line {line + 4}: {shown}"))
        text = f"---\nprivate: true\n---\n{self.HEAD}{'word ' * 99}\n"
        self.assertEqual(criteria.problem(text), "the acceptance criteria cannot be read as a list, line 8")
        self.assertTrue(criteria.problem(text.replace("true", "false")).endswith("word [cut]"))
        for body in ("", "<!-- hint -->", "### Part", "## Result\n\nText."):
            self.assertEqual(criteria.find(self.HEAD + body), ([], None), body)

    def test_a_heading_in_another_form(self):
        for head in ("  ## Acceptance Criteria", "Acceptance Criteria\n---", "Acceptance Criteria\n=="):
            problem = criteria.problem(f"# T\n\n{head}\n\n- x\n") or ""
            self.assertIn("its heading in line 3 is indented or underlined", problem, head)
        for head in ("    ## Acceptance Criteria", "Acceptance Criteria", "> ## Acceptance Criteria"):
            self.assertIsNone(criteria.problem(f"# T\n\n{head}\n\n- x\n"), head)

    def test_only_a_section_of_lliki_ends_the_text(self):
        keys = lambda body: [item.key for item in criteria.read(self.HEAD + body)]
        for body in ("- x\n<!-- lliki: note -->\n  red\n", "- x `a\n<!-- lliki: note -->\n  red`\n", "- x\n<!-- lliki:managed -->\n  red\n",
                     "- x\n  ```\n  <!-- lliki:managed:start id=task-checks -->\n  ```\n  red\n",
                     "- x\n  <!-- a\n  <!-- lliki:managed:start id=task-checks -->\n  red\n"):
            self.assertNotEqual(keys(body), keys(body.replace("red", "blue")), body)
            self.assertNotEqual(keys(body), keys(body.replace("note", "other").replace("managed", "changed").replace("<!-- a", "<!-- b")), body)
        for name in patching.TASK_SECTIONS:
            begin, end = patching.marker_pair(name)
            body = f"- x\n\n{begin}\n- red\n{end}\n"
            self.assertEqual(keys(body), keys("- x\n"), name)
        self.assertEqual({evidence.SECTION_ID, completion.SECTION_ID, verify.SECTION_ID}, set(patching.TASK_SECTIONS))


class Built(NamedTuple):
    text: str
    shown: List[str]  # the text of each criterion that must come out
    spans: List[Tuple[int, int]]  # the characters of each, without its box
    own: List[Tuple[int, int]]  # the characters of the sections of lliki
    damaged: bool  # a marker stands in an item, outside code


def build(seed):
    """A random criteria section, put together with the criteria that a reader sees in it."""
    pick = random.Random(seed)
    level = pick.choice((1, 2))
    parts, shown, spans, own = [f"# T\n\n{'#' * level} Acceptance Criteria\n\n"], [], [], []
    size = len(parts[0])
    begin, end = patching.marker_pair(pick.choice(patching.TASK_SECTIONS))
    region = damaged = False

    def add(text):
        nonlocal size
        parts.append(text)
        size += len(text)

    width = 4  # the next item begins left of this column
    for number in range(pick.randint(1, 6)):
        if pick.random() < 0.3:
            title = pick.choice(("Goal", "Result", "Validation", "Recorded checks", "Completion Evidence", "Evidence", "Inputs"))
            add(f"\n{'#' * pick.randint(3, 5)} {title}\n\n")
            width = 4
        bullet = " " * pick.randint(0, min(width, 4) - 1) + pick.choice(("-", "*", "+", "1.", "2)", "10.")) + " "
        start, word = size, f"item{number}"
        add(bullet)
        box = pick.choice(("", "", "[ ] ", "[x] "))
        add(box)
        add(word + "\n")
        seen, pad = [word], " " * len(bullet)
        literal = [begin, end, "# Validation", "- deep", "<!--", "~~~", "text"]
        for _ in range(pick.randint(0, 4)):
            kind = pick.randrange(10)
            if kind == 0:
                lines, text = [f"{pad}more words"], "more words"
            elif kind == 1:
                lines, text = [f"{pad}- nested"], "- nested"
            elif kind in (2, 3):
                inner = pick.sample(literal, 3)
                lines, text = ["", f"{pad}```", *(pad + line for line in inner), f"{pad}```"], " ".join(["```", *inner, "```"])
            elif kind in (4, 5):
                gap = pick.choice(([""], []))  # without the empty line they belong to the paragraph, and a whole comment is none of it
                inner = pick.sample(literal if gap else literal[2:], 2)
                lines, text = ["", f"{pad}para", *gap, *(f"{pad}    {line}" for line in inner), ""], " ".join(["para", *inner])
            elif kind == 6:
                lines, text = [f"{pad}<!-- a note", f"{pad}- hidden -->"], ""
            elif kind == 7:
                inner = pick.choice(literal)
                lines, text = ["", f"{pad}> quoted", f"{pad}> `{inner}`", ""], f"> quoted > `{inner}`"
            elif kind == 8:
                lines, text, damaged = [f"{pad}{begin}", f"{pad}- inner", f"{pad}{end}"], "- inner", True
            else:
                lines, text = ["", f"{pad}a `{begin}` b"], f"a `{begin}` b"
            add("".join(line + "\n" for line in lines))
            seen.append(text)
        opened = pick.random() < 0.2
        if opened:  # code without an end stops with its item
            add(f"\n{pad}```\n{pad}open\n")
            seen.append("``` open")
        elif pick.random() < 0.2:  # and so does a comment, which is text then
            add(f"\n{pad}<!-- lost\n")
            seen.append("<!-- lost")
        shown.append(" ".join(" ".join(seen).split()))
        spans.append((start, size))
        width = len(bullet)
        if not region and pick.random() < 0.2:
            region, at = True, size
            add(f"{begin}\n{'#' * pick.randint(1, 3)} Recorded checks\n\n- `a`: failed\n{end}\n")
            own.append((at, size))
            width = 4
    if opened or pick.random() < 0.5:
        add(f"\n{'#' * level} Result\n\n- no\n")
    return Built("".join(parts), shown, spans, own, damaged)


def check_built(test, seed, edits):
    """Compare what lliki reads with what was built, and that an edit loses the link of its criterion only."""
    built, pick = build(seed), random.Random(seed)
    items, problem = criteria.find(built.text)
    test.assertEqual(([item.text for item in items], "is damaged" in str(problem)), (built.shown, built.damaged), f"seed {seed}\n{built.text}")
    test.assertEqual([item.number for item in items], list(range(1, len(items) + 1)))
    keys = [item.key for item in items]
    for index, (start, end) in [*enumerate(built.spans), *((None, span) for span in built.own)]:
        places = [at for at in range(start, end) if built.text[at].isalnum() and built.text[at - 1:at + 2] != "[x]"]
        for at in pick.sample(places, min(edits, len(places))):
            new = built.text[:at] + ("7" if built.text[at] != "7" else "8") + built.text[at + 1:]
            if index is None and "lliki:" in built.text[built.text.rfind("\n", 0, at):built.text.find("\n", at)]:
                continue  # a changed marker is no marker
            now = [item.key for item in criteria.read(new)]
            changed = [number for number, (one, two) in enumerate(zip(keys, now)) if one != two]
            test.assertEqual((len(now), changed), (len(keys), [] if index is None else [index]), f"seed {seed}, place {at}\n{new}")


class BuiltSectionTests(unittest.TestCase):
    def test_random_sections(self):
        for seed in range(400):
            check_built(self, seed, 6)


class ExactKeyTests(unittest.TestCase):
    """The link belongs to the exact text of the criterion in the file (TASK-153, DEC-087)."""

    def key(self, body):
        return criteria.read("# Acceptance Criteria\n\n" + body)[0].key

    def test_what_does_not_count(self):
        for place, old, new in (
            ("box", "- [ ] a\n", "- [x] a\n"), ("box, capital", "- [x] a\n", "- [X] a\n"), ("line end", "- a\n  b\n", "- a\r\n  b\r\n"),
            ("empty lines after it", "- a\n- b\n", "- a\n\n  \n- b\n"), ("no line end", "- a", "- a\n"),
            ("a section of lliki after it", "- a\n", "- a\n\n<!-- lliki:managed:start id=task-checks -->\n# Recorded checks\n"
             "<!-- lliki:managed:end id=task-checks -->\n"),
            ("the next heading", "- a\n", "- a\n## More\n\n- b\n"),
        ):
            with self.subTest(place=place):
                self.assertEqual(self.key(old), self.key(new))

    def test_everything_else_counts(self):
        for place, old, new in (
            ("word", "- a b", "- a c"), ("space", "- a b", "- a  b"), ("space at the end", "- a", "- a "), ("wrap", "- a b", "- a\n  b"),
            ("bullet", "- a", "* a"), ("number", "1. a", "2. a"), ("box added", "- a", "- [ ] a"), ("indentation", "- a", " - a"),
            ("comment", "- a <!-- A -->", "- a <!-- B -->"), ("comment of its own", "- a\n<!-- A -->", "- a\n<!-- B -->"),
            ("code span over lines with a bar", "- Keep `a  b\n  c|d`", "- Keep `a b\n  c|d`"), ("code span", "- `<!-- A -->`", "- `<!-- B -->`"),
            ("fence", "- a\n  ```\n  x \n  ```", "- a\n  ```\n  x\n  ```"), ("indented code", "- a\n\n      x  y", "- a\n\n      x y"),
            ("quote", "- a\n  > ~~~\n  > <!-- A -->\n  > ~~~", "- a\n  > ~~~\n  > <!-- B -->\n  > ~~~"),
            ("level", "- a\n  - b\n    - c", "- a\n  - b\n  - c"), ("nested box", "- a\n  - [ ] b", "- a\n  - [x] b"),
            ("empty line inside", "- a\n  b", "- a\n\n  b"), ("tab", "- a\tb", "- a b"),
        ):
            for end in ("\n", "\r\n"):
                with self.subTest(place=place, end=end):
                    self.assertNotEqual(*(self.key(text.replace("\n", end) + end) for text in (old, new)))

    def test_any_edit_of_one_character_inside_loses_the_link_and_none_outside(self):
        rng = random.Random(153)
        before, inside, after = "Intro text\n\n- [x] other\n", "- Keep `a  b\n  c|d` <!-- e -->\n  - f\n\n  ```\n  g  h\n  ```", "\n\n- last one\n"
        (key,) = [item.key for item in criteria.parse(before + inside + after) if item.text.startswith("Keep")]
        for _ in range(3000):
            at, char = rng.randrange(len(inside) + 1), rng.choice("ab -`|*>~<\\\t.1")
            way = rng.randrange(3)
            edited = inside[:at] + ("" if way == 1 else char) + inside[at + (way > 0):]
            if edited == inside:
                continue
            found = [item.key for item in criteria.parse(before + edited + after)]
            self.assertNotIn(key, found, repr(edited))
        for _ in range(500):
            around = []
            for text in (before, after):
                at = rng.choice([number for number, char in enumerate(text) if char.isalpha()])
                around.append(text[:at] + rng.choice("xyz") * rng.randrange(3) + text[at + 1:])
            self.assertIn(key, [item.key for item in criteria.parse(around[0] + inside + around[1])], repr(around))

    def test_an_example_in_a_longer_fence_ends_no_section(self):
        body = "- Alpha\n\n````markdown\n```\n## Example\n```\n````\n- Beta\n\n## Result\n- Done\n"
        for text in (body, body.replace("`", "~"), body.replace("````", "~~~~").replace("```\n##", "~~~\n##")):
            items = criteria.read("## Acceptance Criteria\n\n" + text)
            self.assertEqual([(item.number, item.text.split()[0]) for item in items], [(1, "Alpha"), (2, "Beta")], text)


class LinkCase(VerifyCase):
    def setUp(self):
        super().setUp()
        self.path = next((self.root / "wiki" / "tasks").glob("TASK-001*.md"))
        self.front = self.path.read_bytes()
        self.lliki("task", "start", "TASK-001")
        self.front = self.path.read_bytes()
        self.criteria(LIST)

    def criteria(self, text):
        self.path.write_bytes(self.front + b"\n# Acceptance Criteria\n\n" + text.encode("utf-8"))

    def link(self, *numbers, command=PASS, options=(), code=0):
        chosen = [part for number in numbers for part in ("--for", str(number))]
        return self.record(*command, options=("--watch", "src/mod.py", *chosen, *options), code=code)

    def status(self):
        return json.loads(self.lliki("task", "verify", "status", "TASK-001", "--json"))

    def rows(self):
        return [(row["number"], row["state"], row["checks"]) for row in self.status()["criteria"]]

    def context(self, *extra):
        return self.lliki("context", *extra)

    def summary(self, *extra):
        return self.lliki("task", "summary", "TASK-001", *extra)


class RunTests(LinkCase):
    def test_a_wrong_number_stops_before_the_command(self):
        with mock.patch.object(verify, "execute", side_effect=AssertionError("started")):
            for number in ("0", "-1", "5", "99999999999999999999"):
                self.lliki(
                    "task", "verify", "run", "TASK-001", "--for", "1", "--for", number, "--", *PASS, code=2)
                self.assertIn("from 1 to 4", self.err)
            for number in ("x", "1,2", ""):
                with self.assertRaises(SystemExit) as stopped, redirect_stderr(io.StringIO()):
                    run("task", "verify", "run", "TASK-001", "--root", str(self.root), "--for", number, "--", *PASS)
                self.assertEqual(stopped.exception.code, 2)
            self.criteria("No list.\n")
            self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
            self.assertIn("the acceptance criteria cannot be read as a list, line 17: No list.", self.err)
            self.criteria("- [ ] same\n- other\n- [x] same\n")
            self.lliki("task", "verify", "run", "TASK-001", "--for", "3", "--", *PASS, code=2)
            self.assertIn("criteria 1, 3 of TASK-001 have the same text", self.err)
        self.assertEqual(self.status()["checks"], [])

    def test_several_criteria_and_several_checks(self):
        data = self.link(4, 1, 4)
        self.assertEqual((data["check"]["criteria"], data["check"]["criteria_lost"]), ([1, 4], 0))
        self.link(1, command=FAIL, code=1)
        self.assertEqual(self.rows(), [(1, "failed", [1, 2]), (2, None, []), (3, None, []), (4, "valid", [1])])

    def test_run_says_which_criterion_was_linked(self):
        out = self.lliki("task", "verify", "run", "TASK-001", "--for", "3", "--", *PASS)
        self.assertIn("linked by the author to criterion 3\n   criterion 3: Third `code`.\n", out)

    def test_the_same_command_keeps_its_links_until_a_new_for(self):
        self.link(1)
        self.link()
        self.assertEqual(self.rows()[0], (1, "valid", [1]))
        self.link(2)
        self.assertEqual([row[1] for row in self.rows()], [None, "valid", None, None])

    def test_rerun_keeps_the_links(self):
        self.link(1)
        self.link(3, command=FAIL, code=1)
        before = self.rows()
        self.lliki("task", "verify", "rerun", "TASK-001", "--yes", code=1)
        self.assertEqual(self.rows(), before)
        self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes", code=1)
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.states(), ["valid", "failed"])


class ChangedTextTests(LinkCase):
    def test_moved_and_ticked_criteria_keep_their_link(self):
        self.link(1)
        self.link(4, command=FAIL, code=1)
        self.criteria("- New one.\n- Four.\n\n- [x] Value is one.\n  - nested point\n")
        self.assertEqual(self.rows(), [(1, None, []), (2, "failed", [2]), (3, "valid", [1])])
        self.path.write_bytes(self.path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.rows(), [(1, None, []), (2, "failed", [2]), (3, "valid", [1])])

    def test_a_changed_removed_or_doubled_criterion_has_no_link(self):
        self.link(4)
        for text in (LIST.replace("Four.", "Four!"), LIST.replace("- Four.\n", ""), LIST + "- Four.\n", "No list.\n"):
            with self.subTest(text=text):
                self.criteria(text)
                data = self.status()
                self.assertEqual([row["number"] for row in data["criteria"] if row["checks"]], [])
                self.assertEqual((data["checks"][0]["criteria"], data["checks"][0]["criteria_lost"]), ([], 1))
                self.assertIn("1 link to a criterion is gone", self.lliki("task", "verify", "status", "TASK-001"))
                self.assertIn("1 link to a criterion is gone", self.summary())
        self.criteria(LIST.replace("Four.", "Four!"))
        self.assertIn("- [no check] Four!", self.context())
        self.assertIn("- no check: 4. Four!", self.summary())
        self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes")
        self.assertEqual(self.status()["checks"][0]["criteria_lost"], 1)


class ChangedDuringTheRunTests(LinkCase):
    """The result of a run speaks of the task file as it is after the command (TASK-153, DEC-087)."""

    def setUp(self):
        super().setUp()
        self.criteria("- Alpha\n- Beta\n")

    def during(self, data, *options, code=0):
        """Text and JSON of a run whose command writes ``data`` to the task file, or deletes it."""
        before, found = self.path.read_bytes(), []
        new = self.root.parent / "replacement"
        for json_option in ((), ("--json",)):
            self.path.write_bytes(before)
            script = f"import os; os.remove({str(self.path)!r})"
            if data is not None:
                new.write_bytes(data)
                script = f"import shutil; shutil.copyfile({str(new)!r}, {str(self.path)!r})"
            out = self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--watch", "src/mod.py", *options, *json_option,
                             "--", PY, "-c", script, code=code)
            found.append((out, self.err))
        return found[0][0], found[0][1], json.loads(found[1][0])

    def test_another_text_at_the_same_number_is_a_lost_link(self):
        now = self.path.read_bytes().replace(b"Alpha", b"Gamma")
        out, _, data = self.during(now)
        self.assertNotIn("Gamma", out + json.dumps(data))
        self.assertIn("1 link to a criterion is gone", out)
        self.assertEqual((data["check"]["criteria"], data["check"]["criteria_lost"], data["linked"]), ([], 1, []))
        self.assertEqual(self.rows(), [(1, None, []), (2, None, [])])

    def test_a_criterion_that_moved_is_shown_at_its_new_number(self):
        out, _, data = self.during(self.path.read_bytes().replace(b"- Alpha\n", b"- New\n- Alpha\n"))
        self.assertIn("   criterion 2: Alpha\n", out)
        self.assertNotIn("New", out)
        self.assertEqual(data["linked"], [{"number": 2, "text": "Alpha"}])

    def test_a_task_that_became_private_shows_no_text(self):
        private = self.path.read_bytes().replace(b"---\n", b"---\nprivate: true\n", 1)
        for now in (private, private.replace(b"Alpha", b"PRIVATE_SENTINEL")):
            out, err, data = self.during(now)
            for word in ("Alpha", "PRIVATE_SENTINEL"):
                self.assertNotIn(word, out.split("\n", 1)[1] + err + json.dumps({**data, "check": None}))
            self.assertEqual(data["linked"], [])

    def test_a_task_that_became_private_gets_no_shared_line(self):
        private = self.path.read_bytes().replace(b"---\n", b"---\nprivate: true\n", 1)
        out, err, data = self.during(private, "--shared")
        self.assertIn("TASK-001 is private, so no line was written to its file", err)
        self.assertIn("TASK-001 is private, so no line was written to its file", data["warnings"])
        self.assertEqual((data["shared"], data["check"]["shared"], data["check"]["share"]), (False, False, True))
        self.assertEqual(self.path.read_bytes(), private)
        for option in ((), ("--json",)):
            out = self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes", *option)
            self.assertIn("so no line was written to its file", self.err + out)
            self.assertEqual(self.path.read_bytes(), private)

    def test_the_private_mark_is_read_again_under_the_lock(self):
        private = self.path.read_bytes().replace(b"---\n", b"---\nprivate: true\n", 1)
        real, readings = verify.read_task, []

        def read(record):
            found = real(record)
            readings.append(found)
            if len(readings) == 2:
                self.path.write_bytes(private)  # between the reading and the lock
            return found

        with mock.patch.object(verify, "read_task", read):
            out = self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--shared", "--json", "--", *PASS)
        data = json.loads(out)
        self.assertEqual((self.path.read_bytes(), data["shared"], data["linked"]), (private, False, []))
        self.assertIn("no line was written", data["warnings"][-1])

    def test_shared_means_that_the_line_is_in_the_file(self):
        good = self.path.read_bytes()
        for now in (None, good.replace(b"TASK-001", b"TASK-777")):
            self.path.write_bytes(good)
            data = self.during(now, "--shared")[2]
            self.assertEqual((data["shared"], data["check"]["shared"], data["check"]["share"]), (False, False, True))
            self.path.write_bytes(good)
            self.assertFalse(self.status()["checks"][0]["shared"])
            record = tasks.find_task(self.root, "TASK-001")
            line = completion._checks_line(self.root, record, good.decode("utf-8"))
            self.assertEqual(line, "1 valid; 1 recorded privately, without a line in this file")
            localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": []})

    def test_the_file_is_believed_and_the_wish_is_kept(self):
        self.link(options=("--shared",))
        self.assertEqual((self.stored()[0]["shared"], self.stored()[0]["share"]), (True, True))
        self.assertTrue(self.status()["checks"][0]["shared"])
        self.criteria("- Alpha\n")  # somebody removed the line
        self.assertEqual([(check["shared"], check["share"]) for check in self.status()["checks"]], [(False, True)])
        old = [{key: value for key, value in check.items() if key != "share"} for check in self.stored()]  # as older versions wrote it
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": old})
        self.assertFalse(self.status()["checks"][0]["shared"])
        self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes")
        self.assertIn(b"# Recorded checks", self.path.read_bytes())
        self.assertTrue(self.status()["checks"][0]["shared"])
        self.link()
        self.assertFalse(self.status()["checks"][0]["share"])

    def test_an_older_line_of_the_check_says_nothing_about_its_last_result(self):
        flag = self.root.parent / "fails"
        command = (PY, "-c", f"import os, sys; sys.exit(os.path.exists({str(flag)!r}))")
        record = tasks.find_task(self.root, "TASK-001")
        start = self.path.read_bytes()

        def seen():
            line = completion._checks_line(self.root, record, self.path.read_bytes().decode("utf-8"))
            return self.status()["checks"][0]["shared"], "see Recorded checks" in line

        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                flag.unlink(missing_ok=True)
                self.path.write_bytes(start)
                localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": []})
                self.link(command=command, options=("--shared",))
                if legacy:  # the record and the line as older versions wrote them: no id, no folder
                    check = {key: value for key, value in self.stored()[0].items() if key not in ("share", "line", "published")}
                    localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": [check]})
                    line = verify._line(verify.command_text(check["command"]), check)
                    new = [line if item.startswith("- `") else item for item in self.path.read_bytes().decode("utf-8").split("\n")]
                    self.path.write_bytes("\n".join(new).encode("utf-8"))
                passed = self.path.read_bytes()
                self.assertEqual(seen(), (True, True))
                day = self.stored()[0]["recorded"][:10].encode()
                for old, other in ((b": passed", b": failed"), (day, b"2001-01-01"), (b" at `", b" at `0"), (b"import os", b"import io")):
                    self.path.write_bytes(passed.replace(old, other))
                    self.assertNotEqual(self.path.read_bytes(), passed)
                    self.assertEqual(seen(), (False, False), other)
                self.path.write_bytes(passed)
                flag.write_bytes(b"")
                self.link(command=command, options=("--shared",), code=1)
                self.assertEqual(seen(), (True, True))
                self.path.write_bytes(passed)  # an older version of the file comes back
                self.assertEqual(seen(), (False, False))

    def test_only_a_readable_line_is_worth_a_pointer(self):
        record = tasks.find_task(self.root, "TASK-001")
        begin, end = patching.marker_pair(verify.SECTION_ID)
        for line, words in (("", "none recorded"), ("words", "none recorded"), ("- `x`: passed at `abcd1234` (2001-01-01)", "see Recorded checks")):
            text = self.path.read_bytes().decode("utf-8") + f"\n{begin}\n## Recorded checks\n\n{line}\n{end}\n"
            self.assertEqual(completion._checks_line(self.root, record, text), words)

    def test_text_that_is_no_list_is_named_in_every_view(self):
        self.criteria("| Case | Result |\n|---|---|\n| a | b |\n")
        words = "cannot be read as a list, line "
        self.assertIn(f"Open criteria: {words}", self.context())
        self.assertIn(words, self.summary())
        self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
        self.assertRegex(self.err, words + r"\d+: \| Case \| Result \|")

    def test_another_task_or_no_file_shows_no_text_and_gets_no_line(self):
        other = self.path.read_bytes().replace(b"TASK-001", b"TASK-777").replace(b"Alpha", b"Sentinel")
        for now in (other, b"Sentinel, no task", b"\xff\xfe Sentinel", None):
            with self.subTest(now=now):
                self.path.write_bytes(self.front + b"\n# Acceptance Criteria\n\n- Alpha\n")
                out, err, data = self.during(now, "--shared")
                self.assertIn("no criterion is shown and no line was written to it", err)
                self.assertNotIn("Sentinel", out + err + json.dumps(data))
                self.assertNotIn(self.path.name, err)
                self.assertEqual((data["check"]["criteria_lost"], data["linked"]), (1, []))
                self.assertEqual(self.path.read_bytes() if now else os.path.exists(self.path), now or False)

    def test_the_shared_line_is_written_to_the_new_text(self):
        self.during(self.path.read_bytes() + b"\n# Notes\n\nNew.\n", "--shared")
        self.assertIn(b"\nNew.\n", self.path.read_bytes())
        self.assertEqual(self.path.read_bytes().count(b"Recorded checks"), 1)

    def test_only_a_run_with_for_prints_the_text(self):
        self.link(1)
        self.assertEqual(self.link()["linked"], [])
        data = json.loads(self.lliki("task", "verify", "rerun", "TASK-001", "--all", "--yes", "--json"))
        self.assertEqual([item["linked"] for item in data["results"]], [[]])


class OneReadingTests(LinkCase):
    """The private mark, the id and the text that a view shows come from one reading of the file."""

    def setUp(self):
        super().setUp()
        self.link(1)
        self.private = self.path.read_bytes().replace(b"---\n", b"---\nprivate: true\n", 1).replace(b"Four.", b"SENTINEL")

    def before(self, where, name, data):
        """``where.name`` runs as it does, but the task file becomes ``data`` directly after its first return."""
        real = getattr(where, name)

        def changed(*args, **kwargs):
            result = real(*args, **kwargs)
            self.path.write_bytes(data)
            return result

        return mock.patch.object(where, name, changed)

    def test_summary_and_review_of_a_task_that_became_private(self):
        record = tasks.find_task(self.root, "TASK-001")
        self.path.write_bytes(self.private)
        with self.assertRaisesRegex(ValueError, "is private"):
            changesummary.summarize(self.root, record)
        self.assertIsNone(changesummary.review(self.root, record))

    def test_summary_keeps_one_reading(self):
        record = tasks.find_task(self.root, "TASK-001")
        with self.before(changesummary, "read_task", self.private):
            data = changesummary.summarize(self.root, record)
        self.assertEqual([row["text"] for row in data["criteria"]][3], "Four.")
        self.assertEqual(data["criteria"][0]["checks"], [1])
        self.assertNotIn("SENTINEL", json.dumps(data))

    def test_review_of_a_file_that_is_gone_or_another_task(self):
        record = tasks.find_task(self.root, "TASK-001")
        for data in (None, self.path.read_bytes().replace(b"TASK-001", b"TASK-777")):
            self.path.unlink() if data is None else self.path.write_bytes(data)
            page = changesummary.render_review(changesummary.review(self.root, record))
            self.assertIn("the summary cannot be made: the ", page)
            self.assertNotIn(record.title, page)
            with self.assertRaises(ValueError):
                verify.status(self.root, record)

    def test_plain_context_keeps_one_reading(self):
        with self.before(takeover, "parse_task_text", self.private):
            out = self.context()
        self.assertIn("- [check valid] Value is one.", out)
        self.assertNotIn("SENTINEL", out)
        self.assertNotIn("SENTINEL", self.context())

    def test_export_of_a_task_that_became_private_or_another(self):
        for data, words in ((self.private, "is a private task"), (self.path.read_bytes().replace(b"TASK-001", b"TASK-777"), "does not hold")):
            old = self.path.read_bytes()
            with self.before(contextexport, "find_task", data):
                out = self.lliki("context", "--task", "TASK-001", "--json", code=2)
            self.assertIn(words, self.err + out)
            self.assertNotIn("SENTINEL", self.err + out)
            self.path.write_bytes(old)


class ReaderTests(LinkCase):
    def test_nothing_is_added_without_a_link(self):
        self.link()
        out = self.context()
        self.assertIn("Open criteria: 3 of 4\n- Value is one. - nested point\n- Third `code`.\n- Four.\n", out)
        for word in ("linked", "no check", "[check"):
            self.assertNotIn(word, out)
        self.assertNotIn("linked", json.loads(self.context("--json"))["work"]["criteria"])
        page = self.summary()
        self.assertNotIn("**Acceptance criteria**", page)
        self.assertIn("- 4 of 4 acceptance criteria without a check that the author linked on this machine\n", page)
        self.assertNotIn("criteri", self.lliki("task", "verify", "status", "TASK-001"))

    def test_a_task_without_a_list(self):
        self.criteria("Just text.\n")
        self.link()
        self.assertIn("Open criteria: cannot be read as a list, line 17: Just text.\n", self.context())
        self.criteria("")
        self.assertIn("Open criteria: none written\n", self.context())
        self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
        self.assertIn("no list of acceptance criteria", self.err)
        self.assertNotIn("criteri", self.summary())
        self.assertEqual(self.status()["criteria"], [])

    def test_each_state_is_shown_at_the_criterion(self):
        self.link(1)
        self.link(3, command=SKIP)
        self.link(4, command=FAIL, code=1)
        out = self.context()
        self.assertIn("Open criteria: 3 of 4 (checks linked by the author, all 4: 1 failed, 1 says skipped, 1 valid, 1 no check; "
                      "`lliki task verify status TASK-001", out)
        self.assertIn("- [check valid] Value is one. - nested point\n- [check says skipped] Third `code`.\n- [check failed] Four.\n", out)
        page = self.summary()
        self.assertLess(page.index("- check failed: 4. Four. (linked by the author: `"), page.index("- check says skipped: 3. Third"))
        self.assertLess(page.index("- check says skipped: 3. Third"), page.index("- no check: 2. Ticked thing.\n"))
        self.assertLess(page.index("- no check: 2. Ticked thing.\n"), page.index("- check valid: 1. Value is one."))
        self.write("src/mod.py", "def value():\n    return 2\n")
        self.assertIn("- [check outdated] Value is one.", self.context())
        self.assertIn("- check outdated: 1. Value is one.", self.summary())
        self.assertEqual([row[1] for row in self.rows()], ["outdated", None, "outdated", "failed"])

    def test_no_word_calls_a_criterion_done(self):
        for number, command, code in ((1, PASS, 0), (3, SKIP, 0), (4, FAIL, 1)):
            self.link(number, command=command, code=code)
        for out in (self.context(), self.summary(), self.lliki("task", "verify", "status", "TASK-001")):
            self.assertIn("linked by the author", out)
            self.assertIsNone(JUDGED.search(out.replace(verify.SCOPE_NOTE, "")), out)  # the note is about files

    def test_a_hidden_criterion_without_a_passed_check_is_counted(self):
        self.criteria("".join(f"- Number {number}.\n" for number in range(1, 9)) + "- [x] Done.\n")
        self.link(*range(1, 6))
        self.link(7, command=FAIL, code=1)
        out = self.context()
        self.assertIn("Open criteria: 8 of 9 (checks linked by the author, all 9: 1 failed, 5 valid, 3 no check; `lliki task verify status", out)
        self.assertIn("- 3 more: ", out)
        self.assertIn("Criteria without a linked check: 6, 8, 9 (of 9, counted from the top)\n", self.lliki("task", "verify", "status", "TASK-001"))
        self.criteria("- Number 1.\n- Number 2.\n")
        self.assertIn("all 2: 2 valid)\n", self.context())  # nothing hidden needs attention, so no command

    def test_a_failed_link_is_never_cut_from_the_page(self):
        self.criteria("".join(f"- Number {number}.\n" for number in range(1, 31)))
        self.link(*range(1, 13), command=FAIL, code=1)
        page = self.summary()
        self.assertEqual(page.count("- check failed: "), 12)
        self.assertEqual(page.count("- no check: "), 8)
        self.assertIn("- and 10 more\n", page)
        self.assertEqual(len(json.loads(self.summary("--json"))["criteria"]), 30)

    def test_long_text_is_cut_and_the_mark_is_kept(self):
        self.criteria("- " + "word " * 400 + "end\n")
        self.link(1)
        line = next(line for line in self.context().split("\n") if line.startswith("- [check valid]"))
        self.assertTrue(line.endswith("[cut]"))
        self.assertLess(len(line), 200)
        self.assertIn("[cut] (linked by the author: `", self.summary())

    def test_json(self):
        self.link(1)
        data = json.loads(self.context("--json"))["work"]["criteria"]
        self.assertEqual((data["open"], data["total"], data["items"][1]), (3, 4, "Third `code`."))
        self.assertEqual(data["linked"]["items"], ["valid", None, None])
        self.assertEqual(data["linked"]["counts"], {"failed": 0, "outdated": 0, "skipped": 0, "valid": 1, "none": 3})
        row = json.loads(self.summary("--json"))["criteria"][0]
        self.assertEqual(row, {"number": 1, "open": True, "checks": [1], "state": "valid", "text": "Value is one. - nested point"})

    def test_the_notes_of_task_complete(self):
        self.link(1, options=("--shared",))
        self.link(1, command=(*PASS, "x"))
        out = self.lliki("task", "complete", "TASK-001", "--not-verified", "nothing", "--result", "- Done.")
        self.assertEqual(self.rows()[3], (4, None, []))
        self.assertEqual(len(self.rows()), 4)
        self.assertIn("  - 3 of 4 acceptance criteria without a check that the author linked on this machine\n", out)


class RecordTests(LinkCase):
    def test_the_record_holds_no_text(self):
        self.link(1)
        stored = self.stored()[0]["criteria"]
        self.assertEqual(stored, [criteria.read(self.path.read_bytes().decode("utf-8"))[0].key])
        self.assertNotIn("nested point", json.dumps(self.stored()))

    def test_a_record_of_an_older_version_has_no_link(self):
        self.link(1)
        old = [{key: value for key, value in check.items() if key != "criteria"} for check in self.stored()]
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": old})
        data = self.status()
        self.assertEqual((data["checks"][0]["state"], data["checks"][0]["criteria"], data["checks"][0]["criteria_lost"]), ("valid", [], 0))

    def test_a_key_of_the_rule_before_dec_087_is_a_lost_link(self):
        self.link(4)
        old = [dict(check, criteria=[hashlib.sha256(b"Four.").hexdigest()]) for check in self.stored()]
        localstate.write(self.root, verify.VERIFY, "TASK-001", {"task_id": "TASK-001", "checks": old})
        self.assertEqual([row[1] for row in self.rows()], [None] * 4)
        self.assertIn("1 link to a criterion is gone", self.lliki("task", "verify", "status", "TASK-001"))
        self.link(4)
        self.assertEqual(self.rows()[3], (4, "valid", [1]))

    def test_a_damaged_link_is_said_and_nothing_is_overwritten(self):
        self.link(1)
        good = self.stored()
        for value in (None, "x", {}, [1], [None], ["short"], [[]], ["A" * 64], ["0" * 64 + "\n"]):
            with self.subTest(value=value):
                bad = {"task_id": "TASK-001", "checks": [dict(good[0], criteria=value)]}
                localstate.write(self.root, verify.VERIFY, "TASK-001", bad)
                self.lliki("task", "verify", "status", "TASK-001", code=2)
                self.assertIn("its criteria has the wrong type", self.err)
                self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS, code=2)
                out = self.context()
                self.assertIn("the recorded checks cannot be read", out)
                self.assertNotIn("no check]", out)
                self.assertEqual(self.stored(), bad["checks"])

    def test_the_shared_line_says_nothing_about_a_link(self):
        self.link(options=("--shared",))
        plain = self.path.read_bytes()
        self.link(1, options=("--shared",))
        self.assertEqual(re.sub(rb"at `\w+`", b"", self.path.read_bytes()), re.sub(rb"at `\w+`", b"", plain))
        self.assertEqual(self.rows()[0][1], "valid")  # the block below the criteria is not a part of the last one

    def test_a_private_task_shows_no_criterion(self):
        mark_private(self.root, self.path.relative_to(self.root).as_posix())
        out = self.lliki("task", "verify", "run", "TASK-001", "--for", "1", "--", *PASS)
        out += self.lliki("task", "verify", "status", "TASK-001", "--json") + self.context() + self.context("--json")
        self.assertNotIn("Value is one", out)
        self.assertNotIn("linked", json.loads(self.context("--json"))["work"]["criteria"])

    def test_another_worktree_sees_the_links(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "criteria")
        self.link(1)
        other = self.root.parent / "other"
        self.assertEqual(git(self.root, "worktree", "add", "-q", str(other)).returncode, 0)
        before = os.getcwd()
        os.chdir(other)
        try:
            code, out, err = run("context")
        finally:
            os.chdir(before)
        self.assertEqual(code, 0, err)
        self.assertIn("- [check valid] Value is one.", out)


if __name__ == "__main__":
    unittest.main()
