---
id: "TASK-136"
type: task
title: "Show what is needed to continue in plain lliki context"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "e67ccecd6529"
completed: "2026-12-31"
---

# Goal

Plain `lliki context` answers "what do I need to continue?" in one call.

# Context

- Today the text output lists file routes. In another worktree it says `mode: new-work`, although the task is active elsewhere in the clone.
- `lliki task resume ID --from-worktree PATH` takes a task over. `lifecycle.other_worktrees_active` already finds the worktrees.
- DEC-029 keeps the routing view "unchanged"; EXTENSIONS.md 6.2 says "byte-identical" for `context --json`. Text output is not part of the contract (EXTENSIONS.md 1.2).
- The view names `wiki/decisions.md`: 143 KB, about 36,000 tokens (characters / 4). `lliki decisions --brief` is 8.0 KB, about 2,000. One entry is about 430 at the median and 1,100 at most.
- The next action is private local text. The maintainer decided that this view shows it, marked as private. The exports keep their rules.
- In the small repositories of P0, 1.4.0 already needs only about 2,100 estimated tokens, so a limit of 8,000 proved nothing; the number of calls is the real cost: 6 to 8 for a take-over after the instructions are loaded (7 to 9 with that read).
- 1,672 of those tokens are `CLAUDE.md` itself. All calls after it together have 408 to 551 tokens in the baseline, so "no more than the baseline" is stricter there than the limit of 1,000 for the view.

# Scope

- Text view: goal, open criteria, next action (marked private), blocker, commits and uncommitted changes since the last checkpoint, check results, the last failed command, decision titles with status, and one command for more. Until [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] defines the checkpoint, use the saved start commit and say so.
- Last failed command: here only the newest capture of this worktree that is still failing, as `lliki capture list` gives it. [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] adds failed checks, other worktrees and the line for a clone. This task does not wait for it.
- Task active in another worktree: name the task and the take-over command.
- Decisions: name the command, not the file. Give the estimated tokens of each file the view suggests.
- JSON: every current key keeps its value; new keys only. Contract version 1.2 and a new decision that replaces this part of DEC-029. The decision also says whether JSON holds the next action.

# Acceptance Criteria

- For the normal handover of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]] the view is under 1,000 estimated tokens and holds all listed facts. The limit holds for all small repositories of P0. For `large-handover` the view may cut.
- By the measurement of P0, a take-over needs at most 3 calls after the agent instructions are loaded: in a normal handover, after a stop before the note, and in a linked worktree.
- Each repository of P0, `large-handover` included, needs no more estimated tokens than the 1.4.0 baseline of the same repository. Both sides include the read of the instructions.
- No fact that is present in the baseline of a repository is missing in the result.
- A failed command captured in this worktree is in the view with its exit code and time, without its output. After it passed through `lliki capture`, it is not.
- When text is cut, a line says what was cut and which command shows it. Failed and outdated checks and the blocker are never cut without such a line.
- Without a task, Git, wiki or commits, the output is not empty, says what is missing and exits 0.
- A test compares all 1.4.0 keys of `context --json` and their values with the new output.
- `context --task` and `--format` give the same bytes as before. A private task is not named by title or path.

# Validation

`tests/test_wp07_contract.py`, `tests/test_wp05_context.py`, new tests, and the script of P0 before and after.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/context.py`, `src/lliki/core/takeover.py`, `src/lliki/cli.py`, `src/lliki/__init__.py`, `tests/`, `EXTENSIONS.md`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]] gives the baseline and measures the result.
- [[tasks/TASK-143-refuse-files-that-are-not-regular-instead-of-waiting-for]] gives the safe way to read the scratchpad and the task.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_wp05_context.py`: passed, 21 tests at `5d18cb684e28` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_wp07_contract.py`: passed, 23 tests at `5d18cb684e28` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_takeover_view.py`: passed, 32 tests at `5d18cb684e28` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 21 tests at `5d18cb684e28` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

Plain `lliki context` shows what is needed to continue in one call, also for a task of another worktree or a fresh clone. `--json` gains only the optional keys `work` and `warnings`, without the text of the private notes (contract 1.2). The decision is DEC-076 in `wiki/decisions.md`; README.md has one changed line. Both files are outside the allowed paths of this task and were agreed.

Measured with the script of TASK-135, with the task file counted: five take-over situations need 3 calls after the instructions instead of 6 or 7, and no fact is lost. Three of them need fewer estimated tokens than 1.4.0. The normal handover needs 9 more (2182 to 2173) and the large one 58 more (4776 to 4718), so the criterion "no more than the baseline" is not met there until TASK-138 shortens the instructions. Without the read of the task file it is met.

The first review found six faults, among them the reason of a private task and the names of deleted private files in the output. All are corrected, each with a test. A test also runs every command that the view prints.

The second review found three false statements (an empty goal marked as cut, the wrong file to repair, a doubled part of `BENCHMARKS.md`) and one leak (a file renamed out of a private place). They are corrected, with tests for the view. Commit subjects and check commands are shown as written, which is accepted and documented.

Known limits: failed checks are not merged with captures (TASK-137). `--from-worktree` refuses the main checkout, so the view prints standby and resume for it.

Validated: the full suite by module on Python 3.14 in a clean clone (75 modules) and the templates, before the second correction; after it the 12 affected modules on 3.14 and 3.9. 36 exports on the six repositories have the same bytes as at f979094, and the JSON has the same keys, values and order apart from the two new ones.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f979094b5264` to `5d18cb684e28`
- Files changed: 16, fingerprint `624411ca7259`
  - `CHANGELOG.md` @ `92a0daccedfd`
  - `EXTENSIONS.md` @ `9b7113e6bf22`
  - `README.md` @ `fa69b1ac76c3`
  - `src/lliki/__init__.py` @ `9904396e9cb7`
  - `src/lliki/cli.py` @ `19740d68d615`
  - `src/lliki/core/takeover.py` @ `cc368c6289fd`
  - `tests/bench_handover.py` @ `505be10a9332`
  - `tests/test_handover_benchmark.py` @ `80bab7b1d325`
  - `tests/test_takeover_view.py` @ `19d189e125c3`
  - `tests/test_wp05_lifecycle.py` @ `c765d85774a9`
  - `tests/test_wp07_contract.py` @ `558cbd52cdde`
  - `wiki/docs/BENCHMARKS.md` @ `738bec12d1f2`
  - `wiki/docs/COMMANDS.md` @ `a1c652749e50`
  - `wiki/docs/CONFIGURATION.md` @ `cd3f9b967988`
  - `wiki/docs/INTEGRATIONS.md` @ `049e95d7414c`
  - `wiki/docs/TASK_CONTINUITY.md` @ `472124a08c30`
- Checks: 4 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI. No agent ran, tokens are characters / 4
<!-- lliki:managed:end id=task-completion -->
