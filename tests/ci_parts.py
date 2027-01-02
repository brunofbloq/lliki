"""Run one part of the test suite, so that the hosted checks can run the parts side by side.

    python tests/ci_parts.py 1      # part 1 of 4, whole modules
    python tests/ci_parts.py        # list the parts

Every ``test*.py`` of this folder is in exactly one part: the slowest go first, each to the part
with the least work so far. A new module needs no entry here. Before it runs anything the script
compares the parts with the folder, and ``test_ci_parts.py`` compares them with the workflow.
"""
from __future__ import annotations

import runpy
import sys
import unittest
from collections import Counter
from pathlib import Path
from typing import Dict, List, Sequence

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

TESTS = Path(__file__).resolve().parent
COUNT = 4
# Seconds on the slowest system, Windows with Python 3.13. They only balance the parts.
SECONDS = {
    "test_review_scope": 450, "test_meeting_points": 385, "test_checkpoint": 365, "test_hidden_sections": 360,
    "test_handover_benchmark": 300, "test_criteria_links": 175, "test_worktree_handover": 165,
    "test_damaged_check_records": 150, "test_managed_regions": 120, "test_takeover_view": 115, "test_private_routes": 80,
    "test_verify": 75, "test_everyday_commands": 60, "test_knowledge_hygiene": 50, "test_wp05_lifecycle": 46,
    "test_agent_compatibility_evidence": 46, "test_change_summary": 45, "test_completion_evidence": 44,
    "test_skip_warning": 42, "test_hidden_failures": 42, "test_status_command": 37,
}
OTHER = 11


def modules(folder: Path = TESTS) -> List[str]:
    """What ``unittest discover -s tests`` loads: the folder has no packages."""
    return sorted(path.stem for path in folder.glob("test*.py"))


def split(names: Sequence[str], count: int = COUNT, seconds: Dict[str, int] = SECONDS) -> List[List[str]]:
    parts: List[List[str]] = [[] for _ in range(count)]
    load = [0] * count
    for name in sorted(names, key=lambda name: (-seconds.get(name, OTHER), name)):
        least = load.index(min(load))
        parts[least].append(name)
        load[least] += seconds.get(name, OTHER)
    return parts


def faults(parts: Sequence[Sequence[str]], names: Sequence[str]) -> List[str]:
    """The modules that no part or more than one part would run, and names that are no module."""
    found = Counter(name for part in parts for name in part)
    return ([f"{name} is in no part" for name in names if not found[name]]
            + [f"{name} is in {times} parts" for name, times in sorted(found.items()) if times > 1]
            + [f"{name} is not in {TESTS.name}/" for name in sorted(found) if name not in names])


def main(argv: Sequence[str]) -> int:
    names = modules()
    parts = split(names)
    wrong = faults(parts, names)
    if wrong:
        print("\n".join(wrong), file=sys.stderr)
        return 2
    if not argv:
        for number, part in enumerate(parts, 1):
            print(f"part {number}: {len(part)} modules, about {sum(SECONDS.get(name, OTHER) for name in part)} s: {' '.join(part)}")
        return 0
    if len(argv) != 1 or argv[0] not in [str(number) for number in range(1, COUNT + 1)]:
        print(f"usage: ci_parts.py [1-{COUNT}]", file=sys.stderr)
        return 2
    part = sorted(parts[int(argv[0]) - 1])
    print(f"part {argv[0]} of {COUNT}: {len(part)} of {len(names)} modules", flush=True)
    sys.path[:0] = [str(TESTS), str(TESTS.parent)]  # as with discovery from the repository root
    return 0 if unittest.main(module=None, argv=["unittest", "-v", *part], exit=False).result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
