---
id: "TASK-148"
type: task
title: "Treat Ctrl+D at a question like Ctrl+C"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "fa6a2d753be7"
---

# Goal

End of input at a question cancels the command cleanly instead of printing a Python traceback.

# Context

Reproduced at `8c7993e` in a pseudo terminal: Ctrl+D at the first question of `lliki init`, and at "Run them?" of `task verify rerun` and `task verify contrast`, prints a traceback that ends in `EOFError` and exits 1. Ctrl+C at the same questions prints "Cancelled." and exits 130.

- `cli.py` has four `input()` calls: choice, yes or no, agent selection, and "Run them?".
- `main` handles `KeyboardInterrupt` in one place.
- These questions appear only in a terminal. With a closed or redirected standard input, `init` takes the defaults and `rerun` asks for `--yes`, so such a test does not reach `input()`.
- `lliki notes new` reads text until Ctrl+D on purpose. An empty text exits 2 with "Empty input; nothing was created".

# Scope

- One place that handles the end of input for all four questions, with the result of Ctrl+C: in `lliki init`, `task verify rerun` and `task verify contrast`.

Out of scope: `notes new` and other commands that read text to its end, and new questions.

# Acceptance Criteria

- Ctrl+D at each of the four questions prints "Cancelled." on standard error and exits 130, without a traceback.
- "Run them?" is tested for both `task verify rerun` and `task verify contrast`.
- After it, `init` has written no file, and neither `rerun` nor `contrast` has run a stored command, changed a record or left a temporary worktree. A test compares the state before and after.
- Ctrl+C, an empty answer (the default) and a wrong answer behave as before.
- `notes new` with Ctrl+D after a text creates the note; without a text it exits 2.
- The handling is in one place: a test or a search command in the result shows that no `input()` call is outside it.
- Tests use a pseudo terminal where the system has one. Elsewhere they replace `input` with one that raises `EOFError`.

# Validation

New tests, `tests/test_ux1_setup.py`, `tests/test_verify.py`, `tests/test_non_interactive_guard.py`, `tests/test_ux1_notes.py`.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/cli.py`, `src/lliki/core/interaction.py`, `tests/`, `CHANGELOG.md`

# Dependencies

- Done together with [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]], which changes the same file.
