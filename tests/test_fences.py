"""One rule for fenced code, comments and headings (TASK-153, DEC-087)."""
from __future__ import annotations

import runpy
import time
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import contextexport, criteria, docrefs, issues, lifecycle, links, notes, patching
from lliki.core.fences import Fences, headings, scan


def code(text):
    """The numbers of the lines that are fenced code."""
    fences = Fences()
    return [number for number, line in enumerate(text.split("\n")) if fences.step(line)]


class FenceTests(unittest.TestCase):
    """The expected lines are those of the CommonMark reference implementation."""

    def test_the_closing_line(self):
        for text, lines in (
            ("```\nx\n```\ny", [0, 1, 2]), ("~~~\n```\n~~~\ny", [0, 1, 2]), ("````\n```\n````\ny", [0, 1, 2]),
            ("```\n`````\ny", [0, 1]), ("```\n``` x\n```  \ny", [0, 1, 2]), ("```\n    ```\n   ```\ny", [0, 1, 2]),
            ("```\nx", [0, 1]), ("```\r\nx\r\n```\r\ny", [0, 1, 2]), ("~~~\nx\n\n~~~~\ny", [0, 1, 2, 3]),
        ):
            self.assertEqual(code(text), lines, text)

    def test_the_first_line(self):
        for text, lines in (
            ("``` a`b\nx", []), ("~~~ a`b\nx", [0, 1]), ("``\nx", []), ("    ```\nx", []), ("   ```\nx", [0, 1]),
            ("\t```\nx", []), ("text\n```\nx", [1, 2]), ("> ```\nx", []),
        ):
            self.assertEqual(code(text), lines, text)

    def test_lists(self):
        for text, lines in (
            ("- a\n  ```\n  x\n- b", [1, 2]), ("- ```\n  x\n  ```\n- b", [0, 1, 2]), ("1. a\n\n     ```\n     x\n     ```\nb", [2, 3, 4]),
            ("- a\n  ```\n  x\n```\ny", [1, 2, 3, 4]), ("- - ```\n    x\n  y", [0, 1]), ("-     ```\n  x", []),
            ("- a\n\t```\n\tx\n\t```\nb", [1, 2, 3]),
            # the next line of a paragraph can begin further left
            ("    10) x\n   - a\n    ```\n     ~~~~\n  ~~~\n ```", [3, 4, 5]), ("   1. b\n     ~~~ a`b\n         ```", [2]),
            # an item without text ends at an empty line, and cannot interrupt a paragraph
            ("   -\n\n     - ```", []), ("a\n  -\n     ```", []), ("a\n2. b\n     ```", []), ("* * *\n      ```", []),
        ):
            self.assertEqual(code(text), lines, text)


class TextTests(unittest.TestCase):
    def test_headings(self):
        text = "# A #\n```\n## no\n```\n## B\r\n ## no\n#no\n####### no\n### C#\n##\tD ##\n"
        self.assertEqual([(item.level, item.title) for item in headings(text)], [(1, "A"), (2, "B"), (3, "C#"), (2, "D")])

    def test_comments(self):
        for text, rest in (
            ("a <!-- b --> c", "a  c"), ("a `<!-- b -->` c", "a `<!-- b -->` c"), ("```\n<!-- b -->\n```", "```\n<!-- b -->\n```"),
            ("<!--\n```\n\n-->\n# A", "\n\n\n\n# A"), ("a <!-- b", "a <!-- b"), ("a <!-- b\n\nc -->", "a <!-- b\n\nc -->"),
            ("- <!-- a\n\n  b --> c", "- \n\n c"), ("- <!-- a\n\nb --> c", "- <!-- a\n\nb --> c"),
            ("a\n\n    <!-- b\n\nc -->", "a\n\n    <!-- b\n\nc -->"), ("a \\<!-- b -->", "a \\<!-- b -->"), ("`a <!-- ` --> b", "`a <!-- ` --> b"),
        ):
            self.assertEqual("\n".join(scan(text).lines), rest, text)
        self.assertEqual(scan("a\n<!-- b\n\nc --> d\ne").lines, ["a", "", "", " d", "e"])

    def test_one_reading_gives_the_lines_the_code_and_the_open_block(self):
        found = scan("<!-- a -->```\nb\n\n~~~\nc <!-- d -->\n")  # what follows a comment begins no block
        self.assertEqual((found.lines[0], found.code, found.opened), ("```", [False, False, False, True, True, True], 4))
        self.assertEqual(list(scan("a\n```\nb\n```\nc").outside(gap=True)), ["a", "", "c"])
        self.assertIn("seen", links.visible_text("<!-- x -->```\nseen\n"))


class ReaderTests(unittest.TestCase):
    """Every reader takes the same lines for code: a shorter or another fence ends no block."""

    EXAMPLES = ("````md\n```\nIN\n```\n````", "~~~\n```\nIN\n~~~", "```\n~~~\nIN\n``` x\nIN\n```")

    def test_what_is_in_an_example_is_not_read(self):
        for example in self.EXAMPLES:
            def text(inside):
                return f"{example.replace('IN', inside)}\n"

            with self.subTest(example=example):
                heading = text("## Inside") + "## After\n"
                self.assertEqual([item.title for item in headings(heading)], ["After"])
                self.assertEqual(list(criteria.sections(heading)), ["after"])
                self.assertEqual([item[-1] for item in lifecycle._headings(heading)], ["After"])
                self.assertEqual(notes._first_h1(text("# Inside") + "# After\n"), "After")
                self.assertNotIn("inside", links.visible_text(text("[[inside]]")))
                self.assertNotIn("DEC-001", contextexport._strip_fences(text("DEC-001")))
                self.assertEqual(issues.references(text("KI-001") + "KI-002\n"), ["KI-002"])
                self.assertNotIn("INSIDE", "".join(docrefs._outside_fences(text("INSIDE"))))
                marker = text("<!-- lliki:managed:start id=x -->\n<!-- lliki:managed:end id=x -->")
                self.assertIsNone(patching.extract_section(marker, "x"))

    def test_malformed_text_takes_linear_time(self):
        front = "---\nid: TASK-001\n---\n## Acceptance criteria\n\n- a\n"
        size = 60000
        cases = ["`" * size, "` " * size, "<!--" * size, "<!--\n" * size, "a <!--\n" * size, "<!-- a -->" * size, "- " * size, "```\n" * size,
                 "~~~ `\n" * size, "# a\n" * size, "# " + "#" * size + " x", "- `" + " " * size + "x`", "- a" + " " * size + "x", "- a\n" + " " * size + "x\n", "- a\n" + "- " * size + "|", "- " + "<!-->" * size,
                 "- a\n" + "> <!--\n" * size, "- a\n" + "  \n  a  \n" * size, "- - - " * size + "x", "- `a\n" * size,
                 " ".join("`" * number for number in range(1, 400)), "\n".join(" " * number + "- a" for number in range(0, 800, 2))]
        for case in cases:
            for read in (criteria.read, links.visible_text, issues.references, contextexport._strip_fences,
                         lambda text: list(docrefs._outside_code(scan(text).outside(gap=True))), lambda text: patching.extract_section(text, "x")):
                started = time.monotonic()
                try:
                    read(front + case)
                except ValueError:
                    pass
                self.assertLess(time.monotonic() - started, 5, case[:12])


if __name__ == "__main__":
    unittest.main()
