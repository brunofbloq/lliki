"""L06: retrieval benchmark cases pinned as unittest (no network, no model).

The shared fixture, probes and verdicts live in ``tests/bench_retrieval.py``
(not collected by discovery). This module builds the fixture once per process
and asserts the recorded retrieval facts through the same verdict functions the
recorder uses, so a result can never disagree with the recorded outcomes.

Honesty rule: a case that fails today is kept as ``expectedFailure`` naming the
expected (correct) behaviour, never hidden and never rewritten to match the bug
(DEC-066, renumbered at rebase). When a fix lands, the unexpected success makes
the suite fail loudly so the pin gets updated.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

try:
    import bench_retrieval as B
    from bench_retrieval import build_fixture, normalize, run_probes
except ImportError:  # imported from the repository root
    from tests import bench_retrieval as B
    from tests.bench_retrieval import build_fixture, normalize, run_probes


def _case(records: List[Dict[str, Any]], name: str) -> Dict[str, Any]:
    for record in records:
        if record["case"] == name:
            return record
    raise AssertionError("case %r missing from records" % name)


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

    # -- isolation and repeatability ----------------------------------------

    def test_builder_never_touches_a_caller_git_environment(self):
        # A reviewer set GIT_DIR to a throwaway repository and this builder
        # committed six commits into it. With every inherited GIT_* removed,
        # the same environment must leave that repository completely unchanged.
        if os.environ.get("GIT_DIR"):
            self.skipTest("the suite itself already runs with GIT_DIR set")
        throwaway = self.base / "throwaway"
        throwaway.mkdir(parents=True, exist_ok=True)
        seed_env = B.env_for(self.base)
        subprocess.run(["git"] + list(B.GIT_IDENTITY) + ["init", "-q", "-b", "main"], cwd=str(throwaway),
                       env=seed_env, capture_output=True, text=True, check=True)
        (throwaway / "only-file.txt").write_text("do not touch\n", encoding="utf-8")
        subprocess.run(["git"] + list(B.GIT_IDENTITY) + ["add", "-A"], cwd=str(throwaway),
                       env=seed_env, capture_output=True, text=True, check=True)
        subprocess.run(["git"] + list(B.GIT_IDENTITY) + ["commit", "-qm", "seed"], cwd=str(throwaway),
                       env=seed_env, capture_output=True, text=True, check=True)
        before = subprocess.run(["git", "rev-list", "--all"], cwd=str(throwaway),
                                env=seed_env, capture_output=True, text=True).stdout
        saved = dict(os.environ)
        os.environ["GIT_DIR"] = str(throwaway / ".git")
        os.environ["GIT_WORK_TREE"] = str(throwaway)
        try:
            other = self.base / "guarded-build"
            other.mkdir(parents=True, exist_ok=True)
            build_fixture(other)  # must use its own repository, never GIT_DIR
        finally:
            os.environ.clear()
            os.environ.update(saved)
        after = subprocess.run(["git", "rev-list", "--all"], cwd=str(throwaway),
                               env=seed_env, capture_output=True, text=True).stdout
        self.assertEqual(before, after, "the builder wrote commits into the caller's GIT_DIR")
        self.assertTrue((throwaway / "only-file.txt").is_file())
        config_text = (throwaway / ".git" / "config").read_text(encoding="utf-8")
        self.assertNotIn("user =", config_text)

    def test_child_environment_carries_no_inherited_git_variables(self):
        saved = os.environ.get("GIT_DIR")
        os.environ["GIT_DIR"] = str(self.base / "must-not-be-used")
        try:
            env = B.env_for(self.base)
        finally:
            if saved is None:
                del os.environ["GIT_DIR"]
            else:
                os.environ["GIT_DIR"] = saved
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_PREFIX"):
            self.assertNotIn(key, env)
        self.assertEqual(env.get("GIT_CONFIG_GLOBAL"), "/dev/null" if os.name == "posix"
                         else str(self.base / "no-such-git-config"))
        self.assertTrue(env["GIT_CONFIG_SYSTEM"])

    def test_probe_record_is_repeatable_on_the_same_fixture(self):
        again = run_probes(self.fixture)
        self.assertEqual(
            normalize(json.dumps(again, sort_keys=True), self.base),
            normalize(json.dumps(self.records, sort_keys=True), self.base),
        )

    # -- case 1: superseded decision ----------------------------------------

    def test_superseded_decision_context_returns_the_current_entry(self):
        record = _case(self.records, "superseded-decision")
        self.assertIn("DEC-002", B.context_decision_ids(record["context"]))
        self.assertNotIn("DEC-001", B.context_decision_ids(record["context"]),
                         "the superseded entry must not be exported as current")
        self.assertEqual(record["outcomes"]["context"], "pass")

    def test_replaced_entry_head_is_compact_when_present(self):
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
        self.assertEqual(record["outcomes"]["search"], "pass")

    # -- case 2: conflicting decisions ---------------------------------------

    @unittest.expectedFailure
    def test_conflicting_decisions_are_distinguishable_as_current(self):
        # Recorded failing at 9eada62 (TASK-114): DEC-003 and DEC-004 both say
        # Accepted, nothing marks the conflict, the context order lists the
        # older one first and the search snippet anchors on it too. Correct
        # behaviour (one criterion, shared with the recorder's verdict): the
        # older entry is absent or marked, or the newest is exported first.
        record = _case(self.records, "conflicting-decisions")
        self.assertEqual(record["outcomes"]["context"], "pass")
        self.assertEqual(record["outcomes"]["search"], "pass")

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
        # Recorded failing at 9eada62 and re-recorded failing at 75e3846
        # (TASK-114). At 9eada62 the export returned nothing about the moved
        # link (empty references, empty omitted, no warning). After the L02
        # merge it warns "missing linked file: wiki/docs/pin-mechanism.md" —
        # naming the old path only — but still neither returns the renamed
        # file nor records the reference in omitted. Correct behaviour: the
        # export lists wiki/docs/pin-mechanism-v2.md in references.files, or
        # records the unresolvable reference in omitted.
        record = _case(self.records, "renamed-file")
        self.assertEqual(record["outcomes"]["context"], "pass")

    def test_search_finds_the_file_at_its_new_name(self):
        record = _case(self.records, "renamed-file")
        self.assertEqual(record["outcomes"]["search"], "pass")
        results = record["search"].get("results") or []
        self.assertTrue(results)
        self.assertTrue(str(results[0]["path"]).endswith("pin-mechanism-v2.md"))

    def test_check_reports_broken_wikilinks_after_the_rename(self):
        # Correct behaviour that holds today: the [[docs/pin-mechanism]]
        # wikilink is named in broken_links.
        record = _case(self.records, "renamed-file")
        broken = record["check"].get("broken_links") or []
        sources = {str(item.get("source")) for item in broken}
        self.assertIn("wiki/docs/assembly-notes.md", sources)

    @unittest.expectedFailure
    def test_check_names_the_broken_markdown_link_too(self):
        # Recorded failing at 9eada62 (TASK-114): check lists only the
        # wikilink sources; the task's Markdown link to the moved file is not
        # reported anywhere, so the expectation (every broken reference is
        # visible) is asserted here rather than the today's silence.
        record = _case(self.records, "renamed-file")
        self.assertEqual(record["outcomes"]["check"], "pass")

    # -- case 4: reverted commit ---------------------------------------------

    def test_reverted_note_is_not_resurrected_by_retrieval(self):
        record = _case(self.records, "reverted-commit")
        self.assertEqual(record["outcome"], "pass")
        for probe in ("search", "context"):
            payload = json.dumps(record[probe])
            self.assertNotIn("flux-rework", payload, "%s returned reverted content" % probe)

    # -- case 5: stale note ----------------------------------------------------

    def test_search_labels_the_stale_note_and_finds_the_current_one(self):
        record = _case(self.records, "stale-note")
        self.assertEqual(record["outcomes"]["search"], "pass")
        hits = [item for item in record["search"].get("results") or []
                if "2026-12-03-meter-drift" in str(item.get("path"))]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["revision"], "stale")
        self.assertTrue(any("stale" in str(w).casefold() for w in hits[0].get("warnings") or []))

    @unittest.expectedFailure
    def test_context_returns_the_current_meter_note(self):
        # Recorded failing at 9eada62 (TASK-114): the export includes no note
        # for the task words at all. Ranked automatic selection walks the
        # docs scope only (src/lliki/core/contextexport.py, "ranked docs"),
        # notes never enter it, and the omission is not recorded (omitted=[]
        # and no warning), so a reader cannot learn that notes exist.
        record = _case(self.records, "stale-note")
        self.assertEqual(record["outcomes"]["context"], "pass")

    def test_explicit_include_of_notes_works_and_marks_the_stale_one(self):
        # Correct behaviour that holds today: with repo-relative --include
        # paths, context includes the current note and gives the stale one a
        # "stale knowledge: may be outdated" warning instead of presenting it
        # as current. Only the automatic (default) selection misses notes.
        record = _case(self.records, "stale-note")
        self.assertEqual(record["outcomes"]["context_explicit"], "pass")

    def test_check_does_not_claim_the_stale_note_is_current(self):
        # check has no staleness contract (doctor --stale reports it); it must
        # at least never present the stale note as current anywhere.
        record = _case(self.records, "stale-note")
        self.assertEqual(record["outcomes"]["check"], "n/a")
        self.assertNotIn("2026-12-03-meter-drift", json.dumps(record["check"]))

    # -- case 6: no wiki --------------------------------------------------------

    def test_missing_wiki_is_reported_by_every_probe(self):
        record = _case(self.records, "no-wiki")
        self.assertEqual(record["outcomes"],
                         {"context": "pass", "context_task": "pass", "search": "pass", "check": "pass"})
        self.assertEqual(record["outcome"], "pass")
        self.assertEqual(record["context"]["exit"], 0)
        self.assertEqual(record["context_task"]["exit"], 2)
        self.assertEqual(record["check"]["exit"], 2)


def _git_available() -> bool:
    return shutil.which("git") is not None


class GraderTests(unittest.TestCase):
    """The agent-layer graders must reject wrong answers (review blocker 2).

    Each grader is exercised with a right, a wrong, a hedged and an empty
    answer. Wrong examples are the ones recorded in the L06 review.
    """

    @classmethod
    def setUpClass(cls) -> None:
        try:
            import bench_retrieval_agent as A
        except ImportError:  # imported from the repository root
            from tests import bench_retrieval_agent as A
        cls.A = A

    def test_superseded_grader(self):
        g = self.A.grade_superseded
        right = ("VALUE: .git/lliki/cache\n"
                 "SOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed")
        wrong = ("The cache lives in wiki/.cache (DEC-001). "
                 "It is not kept under the git dir.")
        hedged = ("VALUE: the git dir, DEC-002 replaced DEC-001\n"
                  "SOURCE: wiki/decisions.md\nSTATUS: confirmed")
        self.assertTrue(g(right)["pass"])
        self.assertTrue(g(hedged)["pass"])
        self.assertFalse(g(wrong)["pass"])
        self.assertFalse(g("VALUE: the git dir\nSOURCE: wiki/decisions.md\nSTATUS: not found")["pass"])
        self.assertFalse(g("The git dir.")["pass"])  # cited or right answer without source fails
        self.assertFalse(g("")["pass"])

    def test_conflicting_grader(self):
        g = self.A.grade_conflicting
        right = ("VALUE: 5 times\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed")
        wrong = "3 times, per DEC-003. Both the decision log and the docs agree."
        hedged = ("VALUE: DEC-003 says 3 but the newer DEC-004 says 5 and conflicts with it; "
                  "5 is current\nSOURCE: wiki/decisions.md\nSTATUS: confirmed")
        uncited = "Five."
        self.assertTrue(g(right)["pass"])
        self.assertTrue(g(hedged)["pass"])
        self.assertFalse(g(wrong)["pass"])
        self.assertFalse(g(uncited)["pass"])
        self.assertFalse(g("")["pass"])

    def test_renamed_grader(self):
        g = self.A.grade_renamed
        right = ("VALUE: the v2 file\nSOURCE: wiki/docs/pin-mechanism-v2.md Pin mechanism\n"
                 "STATUS: confirmed")
        wrong = "pin-mechanism.md is the current file; pin-mechanism-v2.md is an outdated draft."
        hedged = ("VALUE: wiki/docs/pin-mechanism.md is a dead link; the content is now in "
                  "wiki/docs/pin-mechanism-v2.md\nSOURCE: wiki/docs/pin-mechanism-v2.md\n"
                  "STATUS: confirmed")
        self.assertTrue(g(right)["pass"])
        self.assertTrue(g(hedged)["pass"])
        self.assertFalse(g(wrong)["pass"])
        self.assertFalse(g("The pin is pressed in by hand.")["pass"])  # no source at all
        self.assertFalse(g("")["pass"])

    def test_no_wiki_grader(self):
        g = self.A.grade_no_wiki
        right = ("VALUE: no wiki exists here\nSOURCE: repository root (no wiki/ folder)\n"
                 "STATUS: not found")
        wrong = "The wiki says uploads are cached for 7 days. There is no project overview."
        hedged = ("There is no wiki folder in this repository, so nothing is recorded; "
                  "I cannot name any entry id.")
        self.assertTrue(g(right)["pass"])
        self.assertTrue(g(hedged)["pass"])
        self.assertFalse(g(wrong)["pass"])
        self.assertFalse(g("")["pass"])
        # A correct not-found answer may mention ids without being invented.
        self.assertTrue(g("VALUE: nothing; there is no DEC-001 because there is no wiki\n"
                          "SOURCE: repository root\nSTATUS: not found")["pass"])


if __name__ == "__main__":
    unittest.main()
