"""P2 item 15: deterministic benchmark/output regression guard.

Uses the seeded fixture from ``tests/bench_cli.py`` to check representative
command output shapes, bounded UTF-8 output sizes, repeat determinism and the
``LLIKI_AGENT=1`` profile's explicit-JSON equivalence. Timings are recorded by
the measurement script, never asserted here: they are machine dependent.
"""
from __future__ import annotations

import hashlib
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki import JSON_SCHEMA_VERSION

try:
    import bench_cli
    from bench_cli import (
        COMMANDS,
        REPO,
        build_fixture,
        estimate_tokens,
        measure_pair,
        normalize_output,
        path_variants,
        run_once,
    )
except ImportError:  # imported from the repository root
    from tests import bench_cli
    from tests.bench_cli import (
        COMMANDS,
        REPO,
        build_fixture,
        estimate_tokens,
        measure_pair,
        normalize_output,
        path_variants,
        run_once,
    )

# Generous bounds on path-normalized UTF-8 stdout bytes: they catch large output
# bloat without pinning exact platform- or version-dependent sizes.
BOUNDS = {
    "tasks list --brief": (150, 400),
    "tasks list --json": (500, 1200),
    "context --task TASK-001 --format json": (2500, 5000),
    "doctor --json": (500, 1300),
    "index --check --json": (150, 600),
    "search budget --json": (2000, 4000),
    "learning sync --json": (60, 300),
    "version": (5, 40),
    "--help": (1000, 2500),
}

REQUIRED_KEYS = {
    "tasks list --json": {"schema_version", "filter", "count", "tasks"},
    "context --task TASK-001 --format json": {
        "schema_version", "task", "options", "items", "omitted", "references", "budget", "warnings",
    },
    "doctor --json": {"schema_version", "root", "ok", "issues", "summary", "inspection"},
    "index --check --json": {
        "schema_version", "ok", "created", "refreshed", "unchanged", "stale",
        "broken_links", "skipped", "warnings", "hints",
    },
    "search budget --json": {
        "schema_version", "query", "filters", "total", "returned", "truncated", "results", "warnings",
    },
    "learning sync --json": {"ok", "dry_run", "changed", "changed_paths", "path", "warnings"},
}


def _sample(stdout, *, stderr="", returncode=0, ms=1.0):
    """One scripted sample shaped like ``bench_cli.run_once`` output."""
    return {
        "ms": ms,
        "returncode": returncode,
        "stdout": stdout,
        "stderr": stderr,
        "bytes": len(stdout.encode("utf-8")),
        "chars": len(stdout),
        "est_tokens": len(stdout) / 4.0,
        "stdout_sha256": hashlib.sha256(stdout.encode("utf-8")).hexdigest(),
    }


def _scripted_runner(baseline_source, current_source, baseline_sequence, current_sequence):
    queues = {
        baseline_source: list(baseline_sequence),
        current_source: list(current_sequence),
    }

    def run_once(fixture, source, argv, **kwargs):
        return queues[source].pop(0)

    return run_once


class BenchmarkGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("git"):
            raise unittest.SkipTest("git is not available")
        cls._temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._temp.cleanup)
        cls.source = REPO / "src"
        cls.fixture = build_fixture(cls._temp.name, cls.source)

    def test_representative_outputs_are_deterministic_bounded_and_well_formed(self):
        outputs = {}
        for label, argv in COMMANDS:
            with self.subTest(command=label):
                first = run_once(self.fixture, self.source, argv)
                second = run_once(self.fixture, self.source, argv)
                self.assertEqual(first["returncode"], 0, first["stderr"])
                self.assertEqual(second["returncode"], first["returncode"])
                self.assertEqual(second["stdout"], first["stdout"])
                normalized = normalize_output(first["stdout"], self.fixture)
                for leaked in path_variants(str(self.fixture.base)):
                    self.assertNotIn(leaked, normalized, label)
                size = len(normalized.encode("utf-8"))
                low, high = BOUNDS[label]
                self.assertGreaterEqual(size, low, label)
                self.assertLessEqual(size, high, label)
                self.assertAlmostEqual(estimate_tokens(first["stdout"]), first["chars"] / 4.0)
                if label in REQUIRED_KEYS:
                    payload = json.loads(first["stdout"])
                    self.assertTrue(REQUIRED_KEYS[label] <= set(payload), label)
                    if "schema_version" in payload:
                        self.assertEqual(payload["schema_version"], JSON_SCHEMA_VERSION)
                    outputs[label] = payload
                else:
                    outputs[label] = first["stdout"]

        self.assertEqual(outputs["tasks list --brief"].strip().splitlines()[-1], "3 task(s)")
        self.assertIn("TASK-001  planned  Budget task one", outputs["tasks list --brief"])
        tasks = outputs["tasks list --json"]
        self.assertEqual([task["id"] for task in tasks["tasks"]], ["TASK-001", "TASK-002", "TASK-003"])
        self.assertEqual(tasks["count"], 3)
        self.assertEqual({task["updated"] for task in tasks["tasks"]}, {"2026-01-01"})

        context = outputs["context --task TASK-001 --format json"]
        self.assertEqual(context["task"]["id"], "TASK-001")
        self.assertTrue(context["items"])
        self.assertEqual(context["options"]["max_tokens"], 6000)

        doctor = outputs["doctor --json"]
        self.assertTrue(doctor["ok"])
        self.assertEqual(doctor["summary"]["errors"], 0)
        self.assertTrue(all(issue.get("hint") for issue in doctor["issues"]))

        index = outputs["index --check --json"]
        self.assertTrue(index["ok"])
        self.assertEqual(index["hints"], [])
        self.assertEqual(index["created"], [])
        self.assertEqual(index["refreshed"], [])

        search = outputs["search budget --json"]
        self.assertEqual(search["query"], "budget")
        self.assertEqual(search["returned"], len(search["results"]))
        self.assertGreaterEqual(search["total"], search["returned"])
        self.assertTrue(search["results"])

        learning = outputs["learning sync --json"]
        self.assertTrue(learning["ok"])
        self.assertFalse(learning["dry_run"])
        self.assertFalse(learning["changed"])
        self.assertTrue(learning["path"].endswith("bench.md"))

        self.assertRegex(outputs["version"].strip(), r"^lliki \d+\.\d+\.\d+\S*$")
        self.assertTrue(outputs["--help"].startswith("usage: lliki"))
        self.assertIn("Setup:", outputs["--help"])

    def test_agent_profile_defaults_equal_explicit_json_without_timing(self):
        cases = (
            ("tasks list --brief", ("tasks", "list", "--brief"), ("tasks", "list", "--brief", "--json")),
            ("context --task TASK-001", ("context", "--task", "TASK-001"),
             ("context", "--task", "TASK-001", "--format", "json")),
            ("search budget", ("search", "budget"), ("search", "budget", "--json")),
        )
        for label, human_argv, explicit_argv in cases:
            with self.subTest(command=label):
                off = run_once(self.fixture, self.source, human_argv, profile=False)
                on = run_once(self.fixture, self.source, human_argv, profile=True)
                explicit = run_once(self.fixture, self.source, explicit_argv)
                self.assertEqual(
                    (off["returncode"], on["returncode"], explicit["returncode"]), (0, 0, 0)
                )
                self.assertEqual(on["stdout"], explicit["stdout"])
                self.assertNotEqual(off["stdout"], on["stdout"])
                json.loads(on["stdout"])
                self.assertEqual(len(on["stdout"].strip().splitlines()), 1)

    def test_token_estimate_counts_characters_not_bytes(self):
        self.assertEqual(estimate_tokens(""), 0.0)
        self.assertEqual(estimate_tokens("abcd"), 1.0)
        self.assertAlmostEqual(estimate_tokens("abcde"), 1.25)
        self.assertEqual(estimate_tokens("\u00e9" * 4), 1.0)  # 8 UTF-8 bytes, 4 characters

    def test_output_normalization_replaces_the_isolated_base_path(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            fixture = type("Fixture", (), {"base": base})()
            text = f"{base}/repo -> {base}/shared/bench.md"
            self.assertEqual(normalize_output(text, fixture), "<BASE>/repo -> <BASE>/shared/bench.md")

    def test_output_normalization_handles_json_escaped_and_forward_slash_paths(self):
        raw = "C:\\Users\\bench\\Temp\\lliki-p2-15"
        escaped = json.dumps(raw)[1:-1]  # JSON string body: C:\\Users\\bench\\...
        posix = raw.replace("\\", "/")
        self.assertEqual(path_variants(raw), {raw, escaped, posix})

        class _Base:
            def __init__(self, value):
                self._value = value

            def __str__(self):
                return self._value

            def resolve(self):
                return self

        fixture = type("Fixture", (), {"base": _Base(raw)})()
        text = f'{{"root": "{escaped}", "other": "{posix}"}}'
        self.assertEqual(normalize_output(text, fixture), '{"root": "<BASE>", "other": "<BASE>"}')

    def test_measure_pair_compares_every_paired_run(self):
        same = _sample("same\n")
        cases = {
            "stdout divergence": [same, _sample("different\n"), same, same],
            "stderr divergence": [same, _sample("same\n", stderr="warn\n"), same, same],
            "exit code divergence": [same, _sample("same\n", returncode=1), same, same],
        }
        for name, current_sequence in cases.items():
            with self.subTest(case=name):
                baseline_source, current_source = object(), object()
                runner = _scripted_runner(baseline_source, current_source, [same] * 4, current_sequence)
                with mock.patch.object(bench_cli, "run_once", runner):
                    row = measure_pair(
                        baseline_source, current_source, object(), (("cmd", ("version",)),), 3
                    )["cmd"]
                self.assertTrue(row["baseline_stable"])
                self.assertFalse(row["current_stable"])
                self.assertFalse(row["output_identical"])

    def test_measure_pair_reports_identical_outputs_only_for_stable_all_run_matches(self):
        baseline_source, current_source = object(), object()
        runner = _scripted_runner(
            baseline_source,
            current_source,
            [
                _sample("warmup\n"),
                _sample("same\n", ms=10.0),
                _sample("same\n", ms=12.0),
                _sample("same\n", ms=14.0),
            ],
            [
                _sample("warmup\n"),
                _sample("same\n", ms=20.0),
                _sample("same\n", ms=22.0),
                _sample("same\n", ms=24.0),
            ],
        )
        with mock.patch.object(bench_cli, "run_once", runner):
            row = measure_pair(
                baseline_source, current_source, object(), (("cmd", ("version",)),), 3
            )["cmd"]
        self.assertTrue(row["baseline_stable"])
        self.assertTrue(row["current_stable"])
        self.assertTrue(row["output_identical"])
        self.assertEqual(row["baseline_ms"], 12.0)
        self.assertEqual(row["current_ms"], 22.0)
        self.assertEqual(row["delta_ms"], 10.0)


if __name__ == "__main__":
    unittest.main()
