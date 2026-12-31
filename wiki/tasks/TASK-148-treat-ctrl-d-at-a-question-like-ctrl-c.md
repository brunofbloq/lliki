---
id: "TASK-148"
type: task
title: "Treat Ctrl+D at a question like Ctrl+C"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "fa6a2d753be7"
completed: "2026-12-31"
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

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_cancel_on_eof.py`: passed, 28 tests at `8ae6889645b2` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_ux1_setup.py`: passed, 33 tests at `8ae6889645b2` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_verify.py`: passed, 38 tests at `8ae6889645b2` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_non_interactive_guard.py`: passed, 13 tests at `8ae6889645b2` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_ux1_notes.py`: passed, 17 tests at `8ae6889645b2` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

At the end of input (Ctrl+D) every question cancels like Ctrl+C: "Cancelled." on standard error, exit code 130, no traceback, nothing written and no stored command run. Every question reads its line through one place: `interaction.prompt` in `src/lliki/core/interaction.py` for the questions of `cli.py` and `core/bootstrap.py` (`init` with an own `AGENTS.md`, `templates sync`), and `interaction.ended_line` for the `Title:` and section questions of `task new --template` in `core/creation.py`. A line that ends without its line break in a terminal is a cancel too, never the empty default answer; a piped answer without a final line break still works. Questions about existing managed files are asked before the first write, so a cancel leaves the tree as it was. A test uses the symbol table to find every reference to `input` (calls and defaults); only `prompt` has one. `notes new` and the readers of free text keep Ctrl+D as the end of the text (`COMMANDS.md` names them): text creates the note, no text exits 2 with "Empty input; nothing was created".

The review of `c2134f5` asked for the further questions of `bootstrap.py` and the template sections, the order before the first write and the line without Enter; all are corrected with tests. `tests/test_cancel_on_eof.py` uses a real pseudo terminal for each question on Python 3.14 and 3.9, fake terminal streams where there is no pseudo terminal, and replaces `input` with one that raises `EOFError` in the pipe path; it compares the folder, the recorded checks and the temporary worktrees before and after, and covers Ctrl+C, an empty answer and a wrong answer. `CHANGELOG.md` has the user-facing entry. The validation modules pass on Python 3.14 and on 3.9.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `afc1ebbce47f` to `8ae6889645b2`
- Files changed: 17, fingerprint `ff81c2281909`
  - `CHANGELOG.md` @ `9b242ba019ee`
  - `README.md` @ `51ce3553583d`
  - `src/lliki/branding.py` @ `965225e76b21`
  - `src/lliki/cli.py` @ `19a89997905d`
  - `src/lliki/core/bootstrap.py` @ `fcc85fe9884d`
  - `src/lliki/core/creation.py` @ `68bf2735141c`
  - `src/lliki/core/interaction.py` @ `85bfb9885e7c`
  - `src/lliki/core/overview.py` @ `a0fbd0ae3945`
  - `tests/test_agent_independence.py` @ `26cf4f7f02ed`
  - `tests/test_agent_matrix.py` @ `3ad700260c56`
  - `tests/test_cancel_on_eof.py` @ `b149897c9071`
  - `tests/test_everyday_commands.py` @ `1cfd98bca613`
  - `tests/test_regular_files.py` @ `d5f342c9cf80`
  - `tests/test_verify.py` @ `8120ee803b5a`
  - `wiki/docs/COMMANDS.md` @ `9705ad55ba84`
  - `wiki/docs/CONFIGURATION.md` @ `e3e8530c59de`
  - `wiki/docs/project-overview.md` @ `21376341f379`
- Checks: 5 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI.
<!-- lliki:managed:end id=task-completion -->
