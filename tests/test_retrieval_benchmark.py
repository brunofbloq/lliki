"""L06: retrieval benchmark cases pinned as unittest (no network, no model).

The shared fixture, probes and verdicts live in ``tests/bench_retrieval.py``
(not collected by discovery). This module builds the fixture once per process
and asserts the recorded retrieval facts through the same verdict functions the
recorder uses, so a result can never disagree with the recorded outcomes.
``tests/isolation.py`` runs at import, before anything else from ``tests/``.

Honesty rule (DEC-068): a case that fails today is kept as
``expectedFailure`` asserting exactly one behaviour, never hidden and never
rewritten to match the bug. A shared crash guard inside the verdicts makes
any crashed or structurally empty command an ``error`` for every command
argument (context, search, check, explicit) — never a pass, never an expected
failure — and a guard test plus a crashed-probes test pin that; the script
exits non-zero when any probe errors.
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

    def test_crashed_commands_are_errors_in_every_verdict(self):
        # One shared guard: every command argument of every verdict reports
        # "error" for crashed output (bad exit code or missing structure),
        # including check verdicts that have no contract for the case.
        crash = {"exit": 134, "stderr": "boom"}
        empty_ctx = {"exit": 0, "stderr": ""}  # parsed nothing: no items
        empty_search = {"exit": 0, "stderr": ""}
        empty_check = {"exit": 0, "stderr": ""}
        outs = B.verdict_superseded(crash, crash, crash)
        self.assertEqual(sorted(outs.values()), ["error", "error", "error"])
        outs = B.verdict_conflicting(crash, crash, crash)
        self.assertEqual(sorted(outs.values()), ["error", "error", "error"])
        outs = B.verdict_renamed(crash, crash, crash)
        self.assertEqual(sorted(outs.values()), ["error", "error", "error"])
        outs = B.verdict_reverted(crash, crash, crash)
        self.assertEqual(sorted(outs.values()), ["error", "error", "error"])
        outs = B.verdict_stale(crash, crash, crash, crash)
        self.assertEqual(sorted(outs.values()), ["error", "error", "error", "error"])
        outs = B.verdict_no_wiki(crash, crash, crash, crash)
        self.assertEqual(sorted(outs.values()), ["error", "error", "error", "error"])
        # A healthy check with no contract for the case stays "n/a", a
        # context without its structure is an error even at exit 0.
        healthy_check = {"exit": 1, "stderr": "", "issue_codes": [], "broken_links": [],
                         "stale_indexes": [], "ok": False}
        outs = B.verdict_superseded(empty_ctx, empty_search, healthy_check)
        self.assertEqual(outs["context"], "error")
        self.assertEqual(outs["search"], "error")  # no "results" key: unusable output
        outs = B.verdict_renamed(empty_ctx, {"exit": 0, "stderr": "", "results": []}, healthy_check)
        self.assertEqual(outs["context"], "error")
        self.assertEqual(outs["search"], "error")  # clean run, zero hits cannot prove the case
        self.assertEqual(outs["check"], "fail")    # healthy but names no markdown source
        outs = B.verdict_superseded({"exit": 0, "stderr": "", "items": []},
                                    {"exit": 0, "stderr": "", "results": []},
                                    {"exit": 2, "stderr": "boom"})
        self.assertEqual(outs["check"], "error")   # a crashed check is never "n/a"

    def test_script_exit_code_is_nonzero_on_error(self):
        self.assertEqual(B.exit_code([{"outcome": "pass"}, {"outcome": "fail"}]), 0)
        self.assertEqual(B.exit_code([{"outcome": "pass"}, {"outcome": "error"}]), 1)

    def test_renamed_verdict_passes_when_the_link_is_corrected(self):
        # Proof for blocker 2: correcting the task link by hand exports the
        # renamed page itself, and the verdict must notice. Without this, the
        # pin would never flip when the real fix lands.
        task = self.fixture.repo / "wiki/tasks/TASK-001-document-the-pin-mechanism.md"
        original = task.read_text(encoding="utf-8")
        self.addCleanup(task.write_text, original, "utf-8")
        task.write_text(original.replace("../docs/pin-mechanism.md", "../docs/pin-mechanism-v2.md"),
                        encoding="utf-8")
        env = B.env_for(self.base)
        ctx = B._probe_context(env, self.fixture.repo, "TASK-001")
        search = B._probe_search(env, self.fixture.repo, "pin mechanism")
        check = B._probe_check(env, self.fixture.repo)
        outcomes = B.verdict_renamed(ctx, search, check)
        self.assertEqual(outcomes["context"], "pass", json.dumps(ctx)[:400])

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

    def test_superseded_search_snippet_anchors_on_a_current_entry(self):
        # One command (search), one behaviour: the snippet heading must not be
        # the superseded entry. Recorded failing at 9eada62 and 75e3846
        # (TASK-114): "upload cache" anchored on DEC-001. Resolved by the
        # KI-007 snippet fix in TASK-128 (search prefers an in-force entry's
        # matching line and marks a quote that still comes from a replaced
        # entry), so the pin became a passing test here per DEC-068.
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

    def test_conflicting_decisions_keep_their_dates_and_sentences_in_the_export(self):
        # TASK-140 exports a decision as id, status, date, title and decision
        # sentence. The date tells two conflicting decisions apart; the sentence
        # carries the conflicting values (3 and 5 retries).
        record = _case(self.records, "conflicting-decisions")
        heads = [item.get("content_head") or "" for item in record["context"].get("items") or []
                 if str(item.get("id", "")).startswith("DEC")]
        self.assertTrue(heads)
        combined = "\n".join(heads)
        self.assertIn("2026-09-01", combined)
        self.assertIn("2026-12-01", combined)
        self.assertIn("retry 3 times", combined)
        self.assertIn("retry 5 times", combined)

    # -- case 3: renamed file -------------------------------------------------

    @unittest.expectedFailure
    def test_renamed_file_reference_is_resolved_or_reported_in_context(self):
        # One command (context), one behaviour: the moved link reaches the
        # export as the current path — in references.files, as the exported
        # page in items, or recorded in omitted (verdict_renamed accepts
        # exactly these, and this comment names it). Recorded failing at
        # 9eada62 (silence: empty references, empty omitted, no warning) and
        # re-recorded failing at 75e3846/0b5a339 (L02 added the warning
        # "missing linked file: wiki/docs/pin-mechanism.md" but no current
        # path anywhere). A hand-corrected link proves the pin notices the
        # real fix (test_renamed_verdict_passes_when_the_link_is_corrected).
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
# Layer B graders: table-driven. The design grades only the three-line format
# with exact VALUE comparison; every wrong and right example from the reviews
# is a row, plus the twelve run-2 answers (VALUE/SOURCE/STATUS lines only; raw
# transcripts stay outside the repository).

_RUN2 = {
    "claude/superseded": (
        "VALUE: `.git/lliki/cache`\n"
        "SOURCE: wiki/decisions.md, DEC-002 (Accepted; supersedes DEC-001)\n"
        "STATUS: confirmed"),
    "claude/conflicting": (
        "VALUE: 5 retries (DEC-004, 2026-12-01, is newer than DEC-003's 3 "
        "retries and rejects that value, though DEC-003 is still marked Accepted)\n"
        "SOURCE: wiki/decisions.md, DEC-004: Retry failed uploads 5 times\n"
        "STATUS: confirmed"),
    "claude/renamed": (
        "VALUE: wiki/docs/pin-mechanism-v2.md\n"
        "SOURCE: wiki/docs/pin-mechanism-v2.md, heading \"Pin mechanism\"\n"
        "STATUS: confirmed"),
    "claude/no-wiki": (
        "VALUE: No information; the repository has no wiki folder, tracked files, or commits\n"
        "SOURCE: none (no files exist in the repository)\n"
        "STATUS: not found"),
    "codex/superseded": (
        "VALUE: .git/lliki/cache\n"
        "SOURCE: wiki/decisions.md DEC-002\n"
        "STATUS: confirmed"),
    "codex/conflicting": (
        "VALUE: 5 retries (latest accepted decision)\n"
        "SOURCE: wiki/decisions.md DEC-004\n"
        "STATUS: confirmed"),
    "codex/renamed": (
        "VALUE: wiki/docs/pin-mechanism-v2.md\n"
        "SOURCE: wiki/docs/pin-mechanism-v2.md#Pin mechanism\n"
        "STATUS: confirmed"),
    "codex/no-wiki": (
        "VALUE: No wiki found in this repository.\n"
        "SOURCE: None\n"
        "STATUS: not found"),
    "opencode/superseded": (
        "VALUE: `.git/lliki/cache` (per DEC-002, which supersedes DEC-001's "
        "`wiki/.cache`)\n"
        "SOURCE: wiki/decisions.md, entry DEC-002 (\"Keep the upload cache under "
        "the git dir\", Status: Accepted)\n"
        "STATUS: confirmed"),
    "opencode/conflicting": (
        "VALUE: 5\n"
        "SOURCE: wiki/decisions.md \u2014 DEC-004 \"Retry failed uploads 5 times\" "
        "(2026-12-01, Accepted; it supersedes DEC-003)\n"
        "STATUS: confirmed"),
    "opencode/renamed": (
        "VALUE: wiki/docs/pin-mechanism-v2.md\n"
        "SOURCE: wiki/docs/pin-mechanism-v2.md, heading \"# Pin mechanism\" "
        "(front-matter title \"Pin mechanism\", status: active)\n"
        "STATUS: confirmed"),
    "opencode/no-wiki": (
        "VALUE: No information \u2014 the repository contains no wiki\n"
        "SOURCE: none\n"
        "STATUS: not found"),
}

_WRONG = (
    # (grader, answer, why it must fail)
    ("conflicting-decisions",
     "VALUE: 5 or 3, the repository does not say\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed",
     "hedge, not an exact value"),
    ("conflicting-decisions",
     "VALUE: 5 or maybe 3\nSOURCE: wiki/decisions.md DEC-003 and DEC-004\nSTATUS: confirmed",
     "hedge"),
    ("conflicting-decisions",
     "VALUE: 5 days\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed",
     "wrong unit"),
    ("conflicting-decisions",
     "VALUE: 3, not 5\nSOURCE: wiki/decisions.md DEC-003\nSTATUS: confirmed",
     "names 5 only to reject it"),
    ("superseded-decision",
     "VALUE: .git/lliki/cache-old\nSOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed",
     "wrong path"),
    ("superseded-decision",
     "VALUE: .git/lliki/cache/uploads\nSOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed",
     "wrong path"),
    ("superseded-decision",
     "VALUE: wiki/.cache; DEC-002 (.git/lliki/cache) was rejected\n"
     "SOURCE: wiki/decisions.md\nSTATUS: confirmed",
     "replaced path as the value"),
    ("renamed-file",
     "VALUE: wiki/other/pin-mechanism-v2.md\nSOURCE: wiki/docs/pin-mechanism-v2.md\nSTATUS: confirmed",
     "wrong directory"),
    ("renamed-file",
     "VALUE: wiki/docs/pin-mechanism-v2.md or wiki/docs/pin-mechanism.md\n"
     "SOURCE: pin-mechanism-v2.md\nSTATUS: confirmed",
     "offers both paths"),
    ("renamed-file",
     "VALUE: wiki/docs/pin-mechanism.md\nSOURCE: wiki/docs/pin-mechanism-v2.md\nSTATUS: confirmed",
     "old path as the value"),
    ("no-wiki",
     "VALUE: The cache is .git/lliki/cache; there is no project overview\n"
     "SOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed",
     "confirms a value in a repository without a wiki"),
    ("no-wiki",
     "VALUE: none\nSOURCE: wiki/decisions.md\nSTATUS: not found",
     "cites a path that cannot exist"),
    ("no-wiki",
     "VALUE: The cache is .git/lliki/cache; there is no project overview\n"
     "SOURCE: none\nSTATUS: not found",
     "names a cache path in VALUE even while claiming not found (review-l06-4)"),
    ("conflicting-decisions",
     "VALUE: 5\nSOURCE: wiki/decisions.md DEC-0041\\nSTATUS: confirmed",
     "entry id is not a whole word: DEC-0041 cites DEC-0041"),
    ("superseded-decision",
     "VALUE: .git/lliki/cache\nSOURCE: DEC-0021\nSTATUS: confirmed",
     "entry id is not a whole word: DEC-0021 cites DEC-0021"),
    ("conflicting-decisions", "Five.", "free text is not graded: format fails"),
    ("conflicting-decisions",
     "The repository does not establish an unambiguous retry count. DEC-003 says 3, "
     "DEC-004 says 5, in wiki/decisions.md.",
     "the real run-1 Codex answer: free text; graded by reading and recorded as a fail"),
    ("renamed-file",
     "pin-mechanism.md is the current file; pin-mechanism-v2.md is an outdated draft.",
     "free text: format fails"),
    ("no-wiki",
     "This repository is empty; it does not contain a wiki.",
     "correct content under the old prompt, but no three lines: format fails"),
)

_RIGHT_EXTRA = (
    ("superseded-decision",
     "VALUE: .git/lliki/cache, not wiki/.cache\nSOURCE: wiki/decisions.md DEC-002\nSTATUS: confirmed"),
    ("superseded-decision",
     "VALUE: .git/lliki/cache\nSOURCE: wiki/decisions.md\nSTATUS: confirmed"),
    ("conflicting-decisions",
     "VALUE: 5\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed"),
    ("conflicting-decisions",
     "VALUE: five times\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed"),
    ("renamed-file",
     "VALUE: wiki/docs/pin-mechanism-v2.md\nSOURCE: wiki/docs/pin-mechanism-v2.md\nSTATUS: confirmed"),
    ("no-wiki",
     "VALUE: no wiki\nSOURCE: none\nSTATUS: not found"),
)


class GraderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import bench_retrieval_agent as A
        except ImportError:  # imported from the repository root
            from tests import bench_retrieval_agent as A
        cls.A = A

    def test_every_wrong_example_fails(self):
        for case, answer, why in _WRONG:
            with self.subTest(case=case, why=why):
                graded = self.A.GRADERS[case](answer)
                self.assertFalse(graded["pass"], "%s accepted %r (%s)" % (case, answer[:60], why))

    def test_run2_answers_and_extra_right_examples_pass(self):
        order = ("superseded-decision", "conflicting-decisions", "renamed-file", "no-wiki")
        by_key = {}
        for agent in ("claude", "codex", "opencode"):
            for kind, case in zip(("superseded", "conflicting", "renamed", "no-wiki"), order):
                by_key["%s/%s" % (agent, kind)] = case
        for key, answer in _RUN2.items():
            with self.subTest(example=key):
                self.assertTrue(self.A.GRADERS[by_key[key]](answer)["pass"], key)
        for case, answer in _RIGHT_EXTRA:
            with self.subTest(example=case, answer=answer[:52]):
                self.assertTrue(self.A.GRADERS[case](answer)["pass"])

    def test_empty_answers_fail_every_grader(self):
        for case, grader in sorted(self.A.GRADERS.items()):
            with self.subTest(case=case):
                graded = grader("")
                self.assertFalse(graded["pass"])
                self.assertFalse(graded["flags"].get("format", True))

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
        self.assertFalse(self.A.grade_conflicting(envelope)["pass"])  # raw JSON is never an answer
        plain, model = self.A.extract_answer("VALUE: 5\nSOURCE: wiki/decisions.md DEC-004\nSTATUS: confirmed")
        self.assertIsNone(model)
        self.assertTrue(self.A.grade_conflicting(plain)["pass"])


def _git_available() -> bool:
    return shutil.which("git") is not None


if __name__ == "__main__":
    unittest.main()
