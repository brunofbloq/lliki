"""The parts of the hosted checks together are the whole suite, each module once."""
from __future__ import annotations

import re
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    import ci_parts
except ImportError:  # imported from the repository root
    from tests import ci_parts

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


class PartTests(unittest.TestCase):
    def test_every_module_is_in_exactly_one_part(self):
        on_disk = sorted(path.name[:-3] for path in Path(__file__).parent.iterdir()
                         if path.name.startswith("test") and path.suffix == ".py")
        parts = ci_parts.split(ci_parts.modules())
        self.assertEqual(sorted(name for part in parts for name in part), on_disk)
        self.assertEqual(ci_parts.faults(parts, on_disk), [])
        self.assertEqual([path.parent.name for path in Path(__file__).parent.rglob("test*.py") if path.parent != Path(__file__).parent], [])

    def test_a_module_in_no_part_or_in_two_is_a_fault(self):
        self.assertEqual(ci_parts.faults([["test_a"], ["test_a", "test_c"]], ["test_a", "test_b"]),
                         ["test_b is in no part", "test_a is in 2 parts", "test_c is not in tests/"])

    def test_the_times_name_modules_that_exist(self):
        self.assertEqual(set(ci_parts.SECONDS) - set(ci_parts.modules()), set())

    def test_the_workflow_runs_every_part(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        numbers = ", ".join(str(number) for number in range(1, ci_parts.COUNT + 1))
        self.assertEqual(re.findall(r"^ +part: \[(.*)\]$", text, re.M), [numbers])
        self.assertEqual(re.findall(r"^ +- run: (.*ci_parts.*)$", text, re.M), ["python tests/ci_parts.py ${{ matrix.part }}"])
        self.assertNotIn("exclude:", text)
        self.assertNotIn("continue-on-error", text)


if __name__ == "__main__":
    unittest.main()
