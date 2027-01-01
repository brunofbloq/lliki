---
id: "TASK-149"
type: task
title: "Fold index into status and append into doc"
status: completed
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "39056a38a105"
completed: "2027-01-01"
---

# Goal

A user has fewer commands to know: `lliki status` for indexes and `lliki doc append` for text. Nothing that works today stops working.

# Context

Tried at `8c7993e`:

- `check` is `doctor` plus `index --check`. `check --fix` refreshes all indexes first. DEC-070 allows only `--fix` to write. [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]] makes `status` the name of this command and `check` an older name.
- Only `index` can refresh or check one folder, refresh without validation, and print what it created or refreshed. After a refresh with a broken link left, `index` exits 0 and `check --fix` exits 1. With damaged markers in one index, both exit 2, but `index` has already refreshed other folders and `check --fix` writes nothing.
- `doc append` ends in the code of `append`, but looks only in `wiki/docs/`, takes no path, and accepts a part of a name. With `wiki/docs/idea-long.md` and `wiki/notes/idea.md`, `append idea` writes to the note and `doc append idea` to the document.
- The record targets of `append` are the words `decision` and `lesson` (a new entry), not an ID such as `DEC-001`.
- `index --check --json` is Stable (EXTENSIONS.md 6.2). Hooks, CI files and scripts call `index` and `append`.

# Scope

- `status` is the documented command for indexes, `status --fix` the one that refreshes them. No new option: a refresh of all folders covers one folder, and scripts that need the exit code of `index` keep it.
- `doc append TARGET` accepts every target of `append`. The rule for a name: an exact name in `wiki/docs/` wins over matches elsewhere that are only a part of a name. It is refused with the candidates when two matches are exact, when all are partial and lie in different places, and when `wiki/docs/` has only a partial match while the exact one lies elsewhere. A partial match in `wiki/docs/` counts when nothing else matches. `append` keeps its own rule. This is stricter than today; the changelog says so.
- `index` and `append` leave `lliki --help --all`. COMMANDS.md names each once, as an older name. Their own `--help` names the new form in one line.
- `fix_command` keeps its value, `lliki index` with or without a folder: it exits 0 after a good repair. The text for people names the new form where it does the same: the `hint` texts in `doctor.py` and `indexcheck.py`, the detail of WIKI005, the hints of `status` and `index` and the `tasks` help in `cli.py`, and `records.py`. The result lists every place.
- A new decision that extends DEC-070.

Out of scope: a deprecation warning, removing a command, and the templates ([[tasks/TASK-138-name-lliki-context-as-the-first-call-in-the-agent]]).

# Acceptance Criteria

- `index` with all its options and `append` give the same output, exit codes and file bytes as at `8c7993e`, apart from the `--help` line and the changed hints. No warning is printed.
- `status --fix` and `index` leave the same bytes in all index files of a repository with sound markers.
- For a path, a note name, a task ID, an exploratory name, `decision` and `lesson`, without a match in `wiki/docs/`, `doc append` and `append` give the same output, exit code and file bytes, with `--json` and `--dry-run` too.
- `doc append idea` of the example above exits 2, names both files and writes nothing; so do an exact name in both folders and a name that matches only in part in both. The path of either file works. With `wiki/docs/guide.md` and `wiki/notes/2026-guide-ideas.md`, `doc append guide` writes to the document. A name that matches only in `wiki/docs/`, whole or in part, writes to the same file as today.
- The words `decision` and `lesson` count as exact names of the record logs: with any document that matches the word, `doc append` refuses it and names the document and the log.
- Any other ambiguous name exits 2 with the candidates. Private text, managed regions, `wiki/raw/`, indexes, symbolic links and paths outside `wiki/` are refused as by `append`.
- `lliki --help --all` lists neither `index` nor `append`; both still run, and their `--help` names the new form.
- Every `fix_command` has the value it had at `8c7993e`, runs as printed and repairs its finding. The documentation says that `status --fix` exits with another code than 0 while other problems remain.
- EXTENSIONS.md still lists `index --check --json` as Stable.

# Validation

`tests/test_append.py`, `tests/test_group_documents.py`, `tests/test_combined_check.py`, `tests/test_validation_hints.py`, `tests/test_index_consistency.py`, `tests/test_ux1_help.py`, `tests/test_wp07_contract.py`, new tests.

# Constraints

- Python 3.9 or later, no new dependency, and the same result on Windows.
- JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/cli.py`, `src/lliki/core/append.py`, `src/lliki/core/notes.py`, `src/lliki/core/doctor.py`, `src/lliki/core/indexcheck.py`, `src/lliki/core/records.py`, `tests/`, `EXTENSIONS.md`, `README.md`, `wiki/docs/`, `CHANGELOG.md`
- Added for this task: `src/lliki/core/overview.py` (the brief: the leftover of TASK-150) and `wiki/decisions.md` (DEC-081).

# Dependencies

- [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]] and [[tasks/TASK-148-treat-ctrl-d-at-a-question-like-ctrl-c]] change the same file and come first.
- [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]] comes first: this task documents `status`.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_fold_names.py`: passed, 23 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_append.py`: passed, 30 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_group_documents.py`: passed, 7 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_combined_check.py`: passed, 10 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_validation_hints.py`: passed, 10 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_index_consistency.py`: passed, 24 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_ux1_help.py`: passed, 9 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_wp07_contract.py`: passed, 24 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_status_command.py`: passed, 12 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_private_routes.py`: passed, 11 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_lliki.py`: passed, 47 tests at `fb190adbcfa4` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_everyday_commands.py`: passed, 48 tests at `fb190adbcfa4` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

## Result

`lliki status` and `lliki status --fix` are the documented names for indexes; `lliki index` stays as the older name with the same options, output, JSON and exit codes (it exits 0 after a good refresh, while `status --fix` exits 1 or 2 while other problems remain). `lliki doc append` is the documented form for text and accepts every target of `append` (a path, a note, exploratory, task or document name, a task id, `decision` or `lesson`); it resolves a short name by the doc rule — an exact name in `wiki/docs/` wins over matches elsewhere that are only part of a name, and two exact matches, partial matches in different folders and a partial match in `wiki/docs/` against an exact match elsewhere are refused with the candidates and write nothing; the words `decision` and `lesson` count as exact names of the record logs, so a document whose name matches such a word is refused with the log. `append` keeps its own rule. `index` and `append` leave `lliki --help --all`, their `--help` names the new form in one line, and COMMANDS.md names each once as an older name. DEC-081.

Measured against 8c7993e (exported to a temporary tree; 92 cases on identical repositories, 36 `index` and 56 `append`): every `index` case has the same output, exit code and file bytes apart from the hint texts (5 cases); every `append` case is byte-identical; the 17 differences are `doc append` cases that now accept a note name, a task id, an exploratory name, `decision`/`lesson` or a path, or refuse with the refusals of `append`.

Changed hints (`fix_command` values unchanged: `lliki index <folder>`, `lliki update`, `lliki doc reviewed <path>`, `git rm --cached <path>`): doctor.py WIKI001, WIKI003, WIKI005 and WIKI007 hints name `lliki status --fix`; the WIKI005 detail reads `run lliki status --fix`; indexcheck.py `missing-index` and `stale-index` hints name `lliki status --fix`; the cli.py `index --check --json` and `status --json` (`index-stale`) error hints name `lliki status --fix` and `lliki status`; the `tasks` help names `lliki status --fix`; records.py names `lliki doc append`. The cut line of `status` keeps `lliki index --check` as the command that shows all items of a cut list, because no text form of `status` lists every item.

Leftover of TASK-150: with only `wiki/wiki-index.md` missing, the short status of `status` and plain `lliki` says `Next: lliki update`, the same command as the doctor hint: `lliki update` restores the file byte-identically without a question in a pipe and in a terminal, while `lliki init` asks its setup questions on a terminal (Ctrl-D cancels, exit 130); a folder without a `wiki/` folder still says `lliki init`.

Validated: affected modules on 3.14 and 3.9; the full suite by module on 3.14; templates validate; `check --strict` in a clean clone.

Corrections after the review of 51fa85b: with only `wiki/wiki-index.md` missing the short status says `wiki/wiki-index.md is missing.` (never the false `No lliki wiki in this folder.`) and keeps `Next: lliki update`; an ID-like name keeps the partial matches below `wiki/docs/` (`doc append TASK-001` with a `wiki/docs/TASK-001-design.md` and the task refuses naming both; `doc append DEC-004` still writes a docs document); a symlinked document in `wiki/docs/` is refused and named; a task file that is not UTF-8 no longer blocks `doc append` (a clear docs, note or readable task target resolves; an ID-like name that no readable task has names the unreadable file with its relative path); `doc append decision.md` and `lesson.md` behave like the words (loose text refused), while `decisions.md` keeps the path behaviour; a damaged generated region stops `status`, `status --fix` and `index` with an error that names the index file to repair first, and `status --fix` writes nothing; a refusal of `doc append` counts a private note without naming it (`and 1 private note (give its path to write there)`), while `lliki append` keeps the output of 8c7993e; FIRST_USE.md and the cheat sheet use `lliki status`.

Last correction after e295572: a symlink in `wiki/docs/` blocks a target only when its whole name matches (with `wiki/docs/guide.md` and a symlink `wiki/docs/guide-latest.md`, `doc append guide` writes `guide.md` as before), and a partial link is the named reason only when nothing else matches; an unreadable task file matters for an ID-like name only when its file name is the id or starts with id- (an unrelated `TASK-900-broken.md` no longer blocks `docs/ADR-7.md` or `docs/DEC-004-storage.md`); refusals of an unreadable or non-UTF-8 file name the repository path, never the absolute path; `Tuple` is imported.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `39056a38a105` to `fb190adbcfa4`
- Files changed: 21, fingerprint `293821b1c3a2`
  - `CHANGELOG.md` @ `e25a89eb3bf4`
  - `EXTENSIONS.md` @ `d0ce3793261e`
  - `src/lliki/cli.py` @ `995953e29a73`
  - `src/lliki/core/append.py` @ `b09981f1b467`
  - `src/lliki/core/doctor.py` @ `60474eee3893`
  - `src/lliki/core/indexcheck.py` @ `a51292cb9d64`
  - `src/lliki/core/indexing.py` @ `1d23895e6b8c`
  - `src/lliki/core/overview.py` @ `d0ef781cd2fc`
  - `src/lliki/core/records.py` @ `2be09ee0f6b7`
  - `tests/test_fold_names.py` @ `655eb9fbc5cd`
  - `tests/test_lliki.py` @ `b09c5cf5e69d`
  - `tests/test_status_command.py` @ `f49835e1e23b`
  - `tests/test_ux1_help.py` @ `675734766d42`
  - `tests/test_validation_hints.py` @ `b90dc812cb97`
  - `wiki/docs/COMMANDS.md` @ `a342a2b0cfb0`
  - `wiki/docs/CONFIGURATION.md` @ `eb3b1c018104`
  - `wiki/docs/FIRST_USE.md` @ `98033a9f3908`
  - `wiki/docs/INTEGRATIONS.md` @ `99b17f9956ba`
  - `wiki/docs/KNOWLEDGE_SEARCH.md` @ `659ad59bf2af`
  - `wiki/docs/development-workflow.md` @ `fb90ba20e7fc`
  - `wiki/docs/lliki-demo-cheatsheet.md` @ `b03689741c51`
- Checks: 12 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI.
<!-- lliki:managed:end id=task-completion -->
