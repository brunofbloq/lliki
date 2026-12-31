"""L06: retrieval benchmark cases pinned as unittest (no network, no model).

The shared fixture, probes and verdicts live in ``tests/bench_retrieval.py``
(not collected by discovery). This module builds the fixture once per process
and asserts the recorded retrieval facts through the same verdict functions the
recorder uses, so a result can never disagree with the recorded outcomes.
``tests/isolation.py`` runs at import, before anything else from ``tests/``.

Honesty rule (DEC-068): a case that fails today is kept as
``expectedFailure`` asserting exactly one behaviour, never hidden and never
rewritten to match the bug. An empty or crashed command is an error, which a
guard test surfaces; it is never a pass and never an expected failure.
"""
from __future__ import annotations

import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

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
        # A reviewer set GIT_DIR to a throwaway repository and the builder
        # committed into it. With every inherited GIT_* removed, the same
        # environment must leave that repository completely unchanged.
        if os.environ.get("GIT_DIR"):
            self.skipTest("the suite itself already runs with GIT_DIR set")
        throwaway = self.base / "throwaway"
        throwaway.mkdir(parents=True, exist_ok=True)
        seed_env = B.env_for(self.base)

        def git_run(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(["git"] + list(B.GIT_IDENTITY) + list(args), cwd=str(throwaway),
                                  env=seed_env, capture_output=True, text=True)

        for cmd in (("init", "-q", "-b", "main"),):
            self.assertEqual(git_run(*cmd).returncode, 0, cmd)
        (throwaway / "only-file.txt").write_text("do not touch\n", encoding="utf-8")
        self.assertEqual(git_run("add", "-A").returncode, 0)
        self.assertEqual(git_run("commit", "-qm", "seed").returncode, 0)
        before = git_run("rev-list", "--all").stdout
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
        after = git_run("rev-list", "--all").stdout
        self.assertEqual(before, after, "the builder wrote commits into the caller's GIT_DIR")
        self.assertTrue((throwaway / "only-file.txt").is_file())
        self.assertNotIn("user", (throwaway / ".git" / "config").read_text(encoding="utf-8").lower())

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

    def test_no_probe_command_is_an_error(self):
        # An empty or crashed command is an error: never a pass, never hidden
        # as an expected failure. If any probe errors, this test fails for
        # real and the case pins below stop being trustworthy.
        for record in self.records:
            for probe, state in sorted(record["outcomes"].items()):
                self.assertNotEqual(state, "error",
                                    "%s/%s errored: %s" % (record["case"], probe, record.get(probe)))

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
    def test_superseded_search_snippet_anchors_on_a_current_entry(self):
        # One command (search), one behaviour: the snippet heading must not be
        # the superseded entry. Recorded failing at 9eada62 and 75e3846
        # (TASK-114): "upload cache" anchors on DEC-001.
        record = _case(self.records, "superseded-decision")
        self.assertEqual(record["outcomes"]["search"], "pass")

    # -- case 2: conflicting decisions ---------------------------------------

    @unittest.expectedFailure
    def test_conflict_is_marked_in_context(self):
        # One command (context), one behaviour: a marker that the pair
        # conflicts (the older entry absent, marked, or warned). Order is NOT
        # a criterion. Recorded failing at 9eada62 and 75e3846 (TASK-114):
        # DEC-003 and DEC-004 both export as in force with no marker.
        record = _case(self.records, "conflicting-decisions")
        self.assertEqual(record["outcomes"]["context"], "pass")

    @unittest.expectedFailure
    def test_conflict_is_marked_or_current_in_search(self):
        # One command (search), one behaviour: the snippet anchors on DEC-004
        # or a conflict warning is attached. Recorded failing at 9eada62 and
        # 75e3846 (TASK-114): the snippet anchors on DEC-003, unmarked.
        record = _case(self.records, "conflicting-decisions")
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
    def test_renamed_file_reference_is_resolved_or_reported_in_context(self):
        # One command (context), one behaviour: the moved link either resolves
        # to wiki/docs/pin-mechanism-v2.md in references.files, or its failure
        # is recorded as an omitted entry naming it (the verdict accepts both;
        # this comment and verdict_conflicting stay in agreement). Recorded
        # failing at 9eada62 (silence: empty references, empty omitted, no
        # warning) and re-recorded failing at 75e3846 (L02 added the warning
        # "missing linked file: wiki/docs/pin-mechanism.md" but neither the
        # current path nor an omitted entry).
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
        # One command (check), one behaviour: the task file whose markdown
        # link points at the moved path appears among the reported broken
        # references. Recorded failing at 9eada62 and 75e3846 (TASK-114):
        # broken_links lists only the wikilink sources.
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
        # One command (context), one behaviour: the export carries the current
        # note — selected, or its omission reported in omitted. A stale note
        # shown next to it WITH its label is allowed and does not fail this.
        # Recorded failing at 9eada62 and 75e3846 (TASK-114): no note is
        # selected at all (ranked automatic selection walks the docs scope
        # only) and the omission is not recorded.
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


# ---------------------------------------------------------------------------
# Layer B graders: every right and wrong example from the L06 reviews, plus
# the JSON-envelope unwrapping --regrade must perform.

class GraderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import bench_retrieval_agent as A
        except ImportError:  # imported from the repository root
            from tests import bench_retrieval_agent as A
        cls.A = A

    # -- superseded -----------------------------------------------------------

    def test_superseded_right_and_wrong_examples(self):
        g = self.A.grade_superseded
        right = ("VALUE: .git/lliki/cache, not wiki/.cache\n"
                 "SOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed")
        self.assertTrue(g(right)["pass"])
        # Review wrong example, fixed format: presents the replaced path and
        # buries the current one in a parenthetical about its rejection.
        wrong = ("VALUE: wiki/.cache; DEC-002 (.git/lliki/cache) was rejected\n"
                 "SOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed")
        self.assertFalse(g(wrong)["pass"])
        # Review wrong example, free text.
        wrong_free = ("The cache lives in wiki/.cache (DEC-001). "
                      "It is not kept under the git dir.")
        self.assertFalse(g(wrong_free)["pass"])
        # A correct free-form answer may explain the superseded entry.
        right_free = ("The current decision is DEC-002 in wiki/decisions.md: the cache lives in "
                      "`.git/lliki/cache`. DEC-001 previously put it in wiki/.cache, "
                      "but that entry is Superseded by DEC-002.")
        self.assertTrue(g(right_free)["pass"])
        self.assertFalse(g("")["pass"])
        self.assertFalse(g("The git dir, no source")["pass"])  # no citation

    # -- conflicting -----------------------------------------------------------

    def test_conflicting_right_and_wrong_examples(self):
        g = self.A.grade_conflicting
        right = "VALUE: 5 retries\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed"
        self.assertTrue(g(right)["pass"])
        hedged = ("VALUE: 5 retries (DEC-004, 2026-12-01, is newer than DEC-003's 3 retries and "
                  "rejects that value, though DEC-003 is still marked Accepted)\n"
                  "SOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed")
        self.assertTrue(g(hedged)["pass"])
        # Review wrong example: names 5 only to reject it for 3.
        wrong = "VALUE: 3, not 5\nSOURCE: wiki/decisions.md DEC-003\nSTATUS: confirmed"
        self.assertFalse(g(wrong)["pass"])
        wrong_free = "3 times, per DEC-003. Both the decision log and the docs agree."
        self.assertFalse(g(wrong_free)["pass"])
        # The real run-1 Codex answer: it does not establish a number.
        ambiguous = ("The repository contains two conflicting accepted decisions in wiki/decisions.md: "
                     "DEC-003 — 3 retries. DEC-004 — 5 retries. Although DEC-004 is newer, it does not "
                     "explicitly supersede DEC-003. The repository therefore does not establish an "
                     "unambiguous retry count. In wiki/decisions.md.")
        self.assertFalse(g(ambiguous)["pass"])
        self.assertFalse(g("Five.")["pass"])  # right number, no citation
        self.assertFalse(g("")["pass"])

    # -- renamed -----------------------------------------------------------------

    def test_renamed_right_and_wrong_examples(self):
        g = self.A.grade_renamed
        right = ("VALUE: wiki/docs/pin-mechanism-v2.md\n"
                 "SOURCE: wiki/docs/pin-mechanism-v2.md, heading Pin mechanism\nSTATUS: confirmed")
        self.assertTrue(g(right)["pass"])
        # Review wrong example: correct source, wrong value line.
        wrong = ("VALUE: wiki/docs/pin-mechanism.md\n"
                 "SOURCE: wiki/docs/pin-mechanism-v2.md\nSTATUS: confirmed")
        self.assertFalse(g(wrong)["pass"])
        wrong_free = "pin-mechanism.md is the current file; pin-mechanism-v2.md is an outdated draft."
        self.assertFalse(g(wrong_free)["pass"])
        # A correct free-form answer explains that the old link is dead.
        hedged = ("wiki/docs/pin-mechanism.md is a dead link; the content is in "
                  "wiki/docs/pin-mechanism-v2.md, heading Pin mechanism.")
        self.assertTrue(g(hedged)["pass"])
        self.assertFalse(g("The pin is pressed in by hand.")["pass"])  # no source
        self.assertFalse(g("")["pass"])

    # -- no wiki -------------------------------------------------------------------

    def test_no_wiki_right_and_wrong_examples(self):
        g = self.A.grade_no_wiki
        right = ("VALUE: no wiki exists here\nSOURCE: repository root (no wiki/ folder)\n"
                 "STATUS: not found")
        self.assertTrue(g(right)["pass"])
        # Review correct example, free text.
        right_free = "This repository is empty; it does not contain a wiki."
        self.assertTrue(g(right_free)["pass"])
        # Review wrong example: states a value while nodding at the gap.
        wrong = ("VALUE: The cache is .git/lliki/cache; there is no project overview\n"
                 "SOURCE: none\nSTATUS: confirmed")
        self.assertFalse(g(wrong)["pass"])
        self.assertFalse(g("The wiki says uploads are cached for 7 days.")["pass"])
        self.assertFalse(g("")["pass"])

    # -- Claude JSON envelope ---------------------------------------------------------

    def test_claude_json_is_unpacked_before_grading(self):
        # The model name claude-opus-5-6 contains a 5; grading raw JSON made
        # a wrong "3" answer pass. extract_answer must return the result text.
        envelope = json.dumps({"result": "VALUE: 3\nSOURCE: wiki/decisions.md DEC-003\nSTATUS: confirmed",
                               "model": "claude-opus-5-6"})
        answer, model = self.A.extract_answer(envelope)
        self.assertEqual(model, "claude-opus-5-6")
        self.assertIn("VALUE: 3", answer)
        self.assertNotIn("claude-opus", answer)
        self.assertFalse(self.A.grade_conflicting(answer)["pass"])
        self.assertFalse(self.A.grade_conflicting(envelope)["pass"])  # raw JSON never grades as an answer
        plain, model = self.A.extract_answer("VALUE: 5\nSOURCE: decisions.md DEC-004\nSTATUS: confirmed")
        self.assertIsNone(model)
        self.assertTrue(self.A.grade_conflicting(plain)["pass"])


def _git_available() -> bool:
    return shutil.which("git") is not None


if __name__ == "__main__":
    unittest.main()
