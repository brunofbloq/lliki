---
id: "TASK-151"
type: task
title: "Warn when a passed check says that it was skipped"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "f979094b5264"
completed: "2026-12-31"
---

# Goal

A recorded check whose output says that it was skipped, while its exit code is 0, says so in a few words. A project script such as `echo "SKIPPED: TEST_SERVER is not set, 0 checks ran"` is recorded as `passed` without a word today.

# Context

- The exit code decides the result, and the last `unittest` or `pytest` summary can overrule it (DEC-075). Output of other tools is not judged, and output is never stored.
- A report of a skipped run of a project's own script can look like `SKIPPED: TEST_SERVER is not set, 0 checks ran`, and still exits with 0.
- `unittest` and `pytest` summaries already say `(N skipped)` in `reason`; this warning is for output without such a summary.
- The output line is not copied into a shared file or a task: it can hold a secret. Only a fixed text is stored and shown.

# Scope

- A warning, not a failure: the result stays `passed` and `verify run` exits 0.
- Only when no `unittest` or `pytest` summary was read.
- A line that begins with the word SKIPPED, SKIP or skipped (perhaps after a marker such as `[`, `-`, `⚠` or a warning label), or says `0 checks ran`, `0 tests`, `no tests ran`, `no tests executed` or `nothing to do/check`. After `0 tests` or `0 checks` only the end, punctuation or ran, run, executed, collected or found count.
- No warning when the output also shows that something passed or was checked, for counts such as `Skipped: 1`, `# skipped 1`, `Skipped 4 files` or `skipped: none`, for `3 passed, 1 skipped`, `0 skipped`, `0 tests aborted`, `0 check failures`, file names, or words inside a sentence.
- The forms of at least six common runners (go test, cargo test, jest, an npm script, make, ctest, shellcheck) are listed and tested each both ways.
- The stored result, the output of `verify run`, `verify status`, `task show`, `lliki context`, `rerun`, the shared line and the completion evidence say the fixed text (the short form `1 says skipped` where a full line does not fit). JSON gains keys only; no old value changes.
- One function holds the fixed text for the merged plain `lliki context` view (TASK-136) and criteria links (TASK-141).

# Acceptance Criteria

- [ ] A passed check whose output says checks were skipped or none ran stays `passed`, with exit code 0, and the stored result, `verify run`, `verify status`, `task show`, `lliki context`, `rerun`, the shared line and the completion evidence say it in a few words: `passed (the output says that checks were skipped or none ran)`, or `1 says skipped` in a summary line. JSON gains keys only; no old value changes.
- [ ] The warning appears only when no unittest or pytest summary was read, and never when the output also shows that something passed or was checked. Lists the forms and false hints of the review correction and route-151.md in tests.
- [ ] The forms of at least six common runners (go test, cargo test, jest, an npm script, make, ctest, shellcheck) are listed and each is tested both ways.
- [ ] The output line is never copied into a shared file or the task: a fixed text only. Reading is bounded and linear, and 64 KB lines finish in under 0.1 s.
- [ ] One function holds the fixed text, for `lliki context` (TASK-136) and criteria links (TASK-141); the TASK-136 view shows it without changing output when no check has it.
- [ ] `VERIFY.md`, `COMMANDS.md` if needed, `CHANGELOG.md` and `EXTENSIONS.md` for the new JSON key are updated; a decision is appended only if a real choice was made.
- [ ] The full suite passes on Python 3.14 by module and the affected tests pass on 3.9; templates validate, and `lliki check --strict` passes in a clean clone.

# Validation

`tests/test_hidden_failures.py`, `tests/test_verify.py`, `tests/test_completion_evidence.py`, `tests/test_change_summary.py`, `tests/test_wp07_contract.py`, new tests.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows; write test files with bytes, never overwrite a hidden file, compare paths as posix.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/testoutput.py`, `src/lliki/core/verify.py`, `src/lliki/core/takeover.py`, `src/lliki/core/completion.py`, `src/lliki/core/changesummary.py`, `src/lliki/cli.py`, `tests/`, `wiki/docs/`, `EXTENSIONS.md`, `CHANGELOG.md`

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_skip_warning tests.test_hidden_failures tests.test_verify tests.test_completion_evidence tests.test_change_summary tests.test_wp07_contract`: passed, 133 tests at `9fba50218d43` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3.9 -m unittest tests.test_skip_warning tests.test_hidden_failures tests.test_verify tests.test_completion_evidence tests.test_change_summary tests.test_wp07_contract`: passed, 133 tests at `9fba50218d43` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest discover -s tests`: passed, 1574 tests at `9fba50218d43` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

- A passed check whose output has no `unittest` or `pytest` summary and says that checks were skipped or none ran stays `passed` with exit code 0 and says so in fixed words: `passed (the output says that checks were skipped or none ran)`. `testoutput.skip_hint` returns that text, `verify.execute` stores it in the new `skip_hint` key, and `verify.result_text`, the shared line, `verify status`, `rerun`, `task summary` and completion evidence show it (DEC-077). No old key changes value. `verify.skip_text`, `verify.skip_count_text` and `verify.result_says_skipped` hold the wording for later readers. `task show` and the summary line of `lliki context` say `(1 says skipped)`, and the merged plain `lliki context` view shows it too, unchanged when no check has it.
- A miss is better than a wrong hint. No hint when the output also shows that something passed or was checked (`--- PASS`, `PASS`, `ok pkg`, `N passed`, `N tests ... 0 failures`, `test result: ok`, `Passed: N`, JUnit's `N tests successful`, `N files checked`), for counts such as `Skipped: 1`, `# skipped 1`, `Skipped 4 files` or `skipped: none`, or for `3 passed, 1 skipped`, `0 skipped`, `0 tests aborted`, `0 check failures`, file names or the word skipped inside a sentence. The hint is given for a line that begins with SKIPPED, SKIP or skipped (also after a marker, compact emphasis, warning label or sentence punctuation), or says `0 checks ran`, `0 tests`, `no tests ran`, `no tests executed` or `nothing to do/check`; after `0 tests` or `0 checks` only the end, punctuation or ran, run, executed, collected, found count.
- Forms of seven common runners (go test, cargo test, jest, an npm script, make, ctest, shellcheck) are listed and tested both ways in `tests/test_skip_warning.py`, together with every false hint and common form of the review and route notes. The output line itself is never copied: the test with a secret in the line finds it in no stored record, task file, shared line, summary or status output. Reading is bounded to the first and last 64 KB, line by line; 64 KB of spaces, tabs, brackets or colour codes and a 1 MB line take under 0.1 s.
- What still gives a false or no hint: Cargo's `ignored`, Jest counts, a verbose Go run that skips everything because it still prints `ok`, a skip line far in the middle of a long log, other runner forms not listed above, and a sentence that starts with the word (allowed by the brief). Older records have no hint and are not judged again. These limits are in `wiki/docs/VERIFY.md`.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f979094b5264` to `f167fca940a2`
- Files changed: 8, fingerprint `448fa03d0d09`
  - `CHANGELOG.md` @ `adc6e09288af`
  - `EXTENSIONS.md` @ `42adf816f1bf`
  - `src/lliki/core/changesummary.py` @ `2bd01d03ebf8`
  - `src/lliki/core/completion.py` @ `15eb494a0b91`
  - `src/lliki/core/testoutput.py` @ `8775472cd19c`
  - `src/lliki/core/verify.py` @ `2ab0f39903c0`
  - `tests/test_skip_warning.py` @ `d4df7c6fbfff`
  - `wiki/docs/VERIFY.md` @ `0187358e0279`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; the full suite on Python 3.9 (the affected tests ran there).
<!-- lliki:managed:end id=task-completion -->

## Review follow-up

- `verify.summary_line` now adds the skip hint when a passed check has it, so `task show` in text and
  JSON shows it where checks are listed (commit `4f4300e`). The hint was already in the stored result,
  `verify status`, `task summary`, the shared line and completion evidence.
- `test_the_shared_warning_survives_a_fresh_clone` records a skipping check with `--shared`, completes
  the task, commits, clones the repository into a fresh folder, and reads the shared line and completion
  evidence there: both hold the fixed text, the output secret is absent, and the clone's `context --task`
  shows them.
- Checks rerun at `4f4300e`: affected 130 tests pass on Python 3.14 and 3.9; full suite 1505 tests in
  75 modules, 4 skips, 5 expected failures, no failure. Templates validate and `lliki check --strict`
  passes in a clean clone.

## Review correction

- Rebased onto `feat/improve-token-handover-loop` at `f1f18e1`; the decision is DEC-077 (DEC-076 belongs to TASK-136).
- The fixed text is now `the output says that checks were skipped or none ran` (`passed (the output says that checks were skipped or none ran)`). No hint when the output also shows that something passed or was checked; skip counts and zero-problem counts are not hints; after `0 tests` or `0 checks` only the end, punctuation or ran/run/executed/collected/found count. All examples of `review-151-1.md` and `route-151.md` are test lines. 64 KB of spaces, tabs, brackets or colour codes and a 1 MB line finish under 0.1 s.
- `task show` and the `lliki context` checks summary say `(1 says skipped)`; the merged TASK-136 view adds `1 says skipped` (JSON `checks.skipped` only when one exists) and is byte-for-byte unchanged without such a check. Context-view benchmark: 2182.2 / 4775.8 / 2155.5 / 2250.0 / 2153.0, the same as before.
- Checks at `2a0faa3`: affected 133 tests pass on Python 3.14 and 3.9; `tests.test_takeover_view` passes on both; full suite 1574 tests in 76 modules by module and by discover (4 skips, 5 expected failures, no failure); templates validate; clean-clone `lliki check --strict` exits 0.
- Still a miss, not a wrong hint: Cargo `ignored`, Jest counts, a verbose Go run that skips everything, skip lines far in a long log, other runner forms. A sentence starting with the word still hints, as the brief allows. A miss is preferred to a wrong hint.

## Last review correction

- A line that begins with the skip word is never proof that something ran, and a negated count
  (`12 checks not run`, `16 not started`) does not count as a pass; `SKIPPED: TEST_SERVER is not
  set, 12 checks not run` and `SKIPPED: postgres 16 not started` give the hint again. Mocha's
  `5 passing` and `12 ok` are proof that something ran (commit `9fba502`).
- The view of TASK-136 says `valid (need no rerun; not a review), 1 says skipped`; the second part
  stays. Context-view benchmark numbers are unchanged: 2182.2 / 4775.8 / 2155.5 / 2250.0 / 2153.0.
- Checks at `9fba502`: affected 133 tests pass on Python 3.14 and 3.9; `tests.test_takeover_view`
  passes on both; full discover 1574 tests; templates validate; clean-clone `lliki check --strict`
  exits 0.
