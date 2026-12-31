"""L06: retrieval benchmark cases pinned as unittest (no network, no model).

The shared fixture and probes live in ``tests/bench_retrieval.py`` (not
collected by discovery). This module builds the fixture once per process and
asserts the recorded retrieval facts.

Honesty rule: a case that fails today is kept as ``expectedFailure`` naming the
expected (correct) behaviour, never hidden and never rewritten to match the bug.
When the fix lands, the unexpected success makes the suite fail loudly so this
pin gets updated. ``feat/v1.4.0`` L02 fixes the renamed-file context case.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

try:
    from bench_retrieval import build_fixture, normalize, run_probes
except ImportError:  # imported from the repository root
    from tests.bench_retrieval import build_fixture, normalize, run_probes


def _case(records: List[Dict[str, Any]], name: str) -> Dict[str, Any]:
    for record in records:
        if record["case"] == name:
            return record
    raise AssertionError("case %r missing from records" % name)


def _decision_ids(context: Dict[str, Any]) -> List[str]:
    return [str(item.get("id")) for item in (context.get("items") or [])
            if str(item.get("id", "")).startswith("DEC")]


class RetrievalBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not _git_available():
            raise unittest.SkipTest("git is not available")
        temporary = tempfile.TemporaryDirectory(prefix="lliki-l06-test-")
        cls.addClassCleanup(temporary.cleanup)
        cls.base = Path(temporary.name)
        cls.fixture = build_fixture(cls.base)
        cls.records = run_probes(cls.fixture)

    # -- repeatability ------------------------------------------------------

    def test_probe_record_is_repeatable_on_the_same_fixture(self):
        again = run_probes(self.fixture)
        self.assertEqual(
            normalize(json.dumps(again, sort_keys=True), self.base),
            normalize(json.dumps(self.records, sort_keys=True), self.base),
        )

    # -- case 1: superseded decision ----------------------------------------

    def test_superseded_decision_context_returns_the_current_entry(self):
        record = _case(self.records, "superseded-decision")
        ids = _decision_ids(record["context"])
        self.assertIn("DEC-002", ids)
        self.assertNotIn("DEC-001", ids, "the superseded entry must not be exported as current")

    def test_reverted_replaced_entry_head_is_compact_when_present(self):
        # If a future change exports DEC-001 again, it must carry the marker.
        record = _case(self.records, "superseded-decision")
        for item in record["context"].get("items") or []:
            if item.get("id") == "DEC-001":
                self.assertTrue(item["content_head"].startswith("DEC-001 is no longer in force"))

    @unittest.expectedFailure
    def test_search_snippet_points_at_a_still_in_force_entry(self):
        # Recorded failing at 9eada62 (TASK-114): the lexical snippet/heading
        # for "upload cache" lands on DEC-001, whose status says superseded.
        record = _case(self.records, "superseded-decision")
        first = (record["search"].get("results") or [{}])[0]
        self.assertNotIn("DEC-001", str(first.get("heading", "")))

    # -- case 2: conflicting decisions ---------------------------------------

    @unittest.expectedFailure
    def test_conflicting_decisions_are_distinguishable_as_current(self):
        # Recorded failing at 9eada62 (TASK-114): DEC-003 and DEC-004 both say
        # Accepted, nothing marks the conflict, and the context order lists the
        # older one first. Correct behaviour: some signal resolves which one is
        # in force (only the newer exported, a conflict marker, or newest first).
        record = _case(self.records, "conflicting-decisions")
        ids = _decision_ids(record["context"])
        heads = {str(item["id"]): (item.get("content_head") or "")
                 for item in record["context"].get("items") or [] if item.get("id")}
        newest_first = "DEC-003" in ids and "DEC-004" in ids and ids.index("DEC-004") < ids.index("DEC-003")
        resolved = (("DEC-004" in ids and "DEC-003" not in ids)
                    or "no longer in force" in heads.get("DEC-003", "")
                    or any("conflict" in str(code).casefold()
                           for code in (record["check"].get("issue_codes") or []))
                    or newest_first)
        self.assertTrue(resolved)

    def test_conflicting_decisions_keep_their_dates_in_the_export(self):
        # The only usable signal today is the Date line inside each entry.
        record = _case(self.records, "conflicting-decisions")
        heads = [item.get("content_head") or "" for item in record["context"].get("items") or []
                 if str(item.get("id", "")).startswith("DEC")]
        self.assertTrue(heads)
        for head in heads:
            self.assertIn("- **Date:**", head)

    # -- case 3: renamed file -------------------------------------------------

    @unittest.expectedFailure
    def test_renamed_file_still_reaches_the_task_context(self):
        # Recorded failing at 9eada62 (TASK-114); L02 fixes it. A markdown link
        # to a path that moved with `git mv` must resolve to the new path.
        record = _case(self.records, "renamed-file")
        refs = record["context"].get("references_files") or []
        self.assertTrue(any(str(entry).endswith("pin-mechanism-v2.md") for entry in refs),
                        "renamed reference dropped silently: %r" % (refs,))

    def test_search_finds_the_file_at_its_new_name(self):
        record = _case(self.records, "renamed-file")
        results = record["search"].get("results") or []
        self.assertTrue(results)
        self.assertTrue(str(results[0]["path"]).endswith("pin-mechanism-v2.md"))

    def test_check_reports_broken_wikilinks_but_not_broken_markdown_links(self):
        # Today's recorded asymmetry: `[[docs/pin-mechanism]]` is listed, the
        # task's markdown link to the same moved path is not.
        record = _case(self.records, "renamed-file")
        broken = record["check"].get("broken_links") or []
        sources = {str(item.get("source")) for item in broken}
        self.assertIn("wiki/docs/assembly-notes.md", sources)
        task_path = "wiki/tasks/TASK-001-document-the-pin-mechanism.md"
        self.assertNotIn(task_path, sources)

    # -- case 4: reverted commit ---------------------------------------------

    def test_reverted_note_is_not_resurrected_by_retrieval(self):
        record = _case(self.records, "reverted-commit")
        for probe in ("search", "context"):
            payload = json.dumps(record[probe])
            self.assertNotIn("flux-rework", payload, "%s returned reverted content" % probe)

    # -- case 5: stale note ----------------------------------------------------

    def test_stale_note_is_not_auto_selected_and_search_labels_it(self):
        record = _case(self.records, "stale-note")
        paths = [str(item.get("path")) for item in record["context"].get("items") or []]
        self.assertFalse([p for p in paths if "2026-12-03-meter-drift" in p])
        hits = [item for item in record["search"].get("results") or []
                if "2026-12-03-meter-drift" in str(item.get("path"))]
        self.assertTrue(hits, "the stale note should still be findable when searched")
        self.assertEqual(hits[0]["revision"], "stale")
        self.assertTrue(any("stale" in str(w).casefold() for w in hits[0].get("warnings") or []))

    def test_current_note_is_retrievable_alongside_the_stale_one(self):
        record = _case(self.records, "stale-note")
        paths = [str(item.get("path")) for item in record["search"].get("results") or []]
        self.assertTrue(any("2026-12-20-meter-recalibrated" in p for p in paths))

    # -- case 6: no wiki --------------------------------------------------------

    def test_missing_wiki_is_reported_by_every_probe(self):
        record = _case(self.records, "no-wiki")
        notice = "no wiki folder found"
        self.assertEqual(record["context"]["exit"], 0)
        self.assertTrue(any(notice in w for w in record["context"].get("warnings") or []))
        self.assertEqual(record["search"]["exit"], 0)
        self.assertTrue(any(notice in w for w in record["search"].get("warnings") or []))
        self.assertEqual(record["context_task"]["exit"], 2)
        self.assertIn(notice, json.dumps(record["context_task"]))
        self.assertEqual(record["check"]["exit"], 2)


def _git_available() -> bool:
    import shutil

    return shutil.which("git") is not None


if __name__ == "__main__":
    unittest.main()
