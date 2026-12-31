---
id: "TASK-151"
type: task
title: "Warn when a passed check says that it was skipped"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "f979094b5264"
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
- A line that begins with the word SKIPPED, SKIP or skipped (perhaps after a marker such as `[` or `-`), or says `0 checks ran`, `0 tests`, `no tests ran` or `nothing to do/check`.
- No warning for `3 passed, 1 skipped` of other runners, `0 skipped`, `skipped: 0`, file names, or words inside a sentence.
- The forms of at least six common runners (go test, cargo test, jest, an npm script, make, ctest, shellcheck) are listed and tested each both ways.
- The stored result, the output of `verify run`, `verify status`, `rerun`, the shared line and the completion evidence say the fixed text. JSON gains one new key; no old value changes.
- One function holds the fixed text, for the plain `lliki context` view (TASK-136) and criteria links (TASK-141).

# Acceptance Criteria

- [ ] A passed check whose output says that it was skipped stays `passed`, with exit code 0, and the stored result, `verify run`, `verify status`, `rerun`, the shared line and the completion evidence say it in a few words: `passed (the output says SKIPPED: check that something ran)`. JSON gains a new key only; no old value changes.
- [ ] The warning appears only when no unittest or pytest summary was read. A line that begins with SKIPPED, SKIP or skipped (also after a marker such as `[` or `-`), or says `0 checks ran`, `0 tests`, `no tests ran` or `nothing to do/check` gives it; `3 passed, 1 skipped` of another runner, `0 skipped`, `skipped: 0`, file names and words inside a sentence do not.
- [ ] The forms of at least six common runners (go test, cargo test, jest, an npm script, make, ctest, shellcheck) are listed and each is tested both ways.
- [ ] The output line is never copied into a shared file or the task: a fixed text only. Reading is bounded and linear, and 64 KB lines finish in under 0.1 s.
- [ ] One function holds the fixed text, for `lliki context` (TASK-136) and criteria links (TASK-141); `takeover.py` is not touched.
- [ ] `VERIFY.md`, `COMMANDS.md` if needed, `CHANGELOG.md` and `EXTENSIONS.md` for the new JSON key are updated; a decision is appended only if a real choice was made.
- [ ] The full suite passes on Python 3.14 by module and the affected tests pass on 3.9; templates validate, and `lliki check --strict` passes in a clean clone.

# Validation

`tests/test_hidden_failures.py`, `tests/test_verify.py`, `tests/test_completion_evidence.py`, `tests/test_change_summary.py`, `tests/test_wp07_contract.py`, new tests.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows; write test files with bytes, never overwrite a hidden file, compare paths as posix.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/testoutput.py`, `src/lliki/core/verify.py`, `src/lliki/core/completion.py`, `src/lliki/core/changesummary.py`, `src/lliki/cli.py`, `tests/`, `wiki/docs/`, `EXTENSIONS.md`, `CHANGELOG.md`
