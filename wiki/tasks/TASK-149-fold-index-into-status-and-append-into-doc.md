---
id: "TASK-149"
type: task
title: "Fold index into status and append into doc"
status: planned
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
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

# Dependencies

- [[tasks/TASK-147-show-the-logo-and-a-short-status-on-plain-lliki]] and [[tasks/TASK-148-treat-ctrl-d-at-a-question-like-ctrl-c]] change the same file and come first.
- [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]] comes first: this task documents `status`.
