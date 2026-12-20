---
id: LLIKI-095
type: task
title: Bare category commands print help and list; decisions/lessons command groups; generic append
status: completed
priority: high
created: 2026-12-20
updated: 2026-12-20
tags: ["cli", "ux", "records", "append"]
---
# LLIKI-095: Bare lists, decision/lesson records, generic append

## Goal

Make the knowledge commands discoverable and safe to script: a bare category
command shows its help and its list without writing anything, decisions and
lessons become command groups with an automatic id allocator, and `lliki append`
becomes a generic, safe "add text to a wiki document" command.

## Scope

- **Bare lists (user feedback):** a bare `lliki notes`, `tasks`, `explore` (and
  the `note`, `task`, `exploratory` aliases) with no subcommand and no
  `-n`/`--file`/`--stdin` prints the current command help, a blank line and the
  category list. It never writes (no index refresh, no counter); `--json` prints
  only the list. Before: bare `notes` listed without help, bare `tasks`
  refreshed the tasks index, bare `explore` was an error. New `explore list`.
- **Records:** `lliki decisions` / `lliki lessons` (aliases `decision`,
  `lesson`) with `list`, `search`, `show` (read-only) and `new`; bare = help +
  list. `new` follows the file's structure, `--title` required, one flag per
  field plus `--file`/`--stdin`, `--dry-run`, `--json`; unsupplied fields are
  `TBD`. Id = highest `DEC-`/`LL-` number + 1 (3 digits minimum), ignoring HTML
  comments and fenced code, allocated and written under the file lock; never
  reused; existing entries never rewritten; no index refresh.
- **Generic append:** `lliki append <target> [TEXT] [--file F | --stdin]
  [--heading H [--level N]] [--dry-run] [--json]` appends to an existing
  Markdown document below `wiki/` (path or short name; ambiguity is an error
  listing candidates), preserving bytes, refusing unsafe targets, updating
  `updated:` only when the key exists. `append decision|lesson` keeps working
  through the record logic (user decision). `notes append` shares the write path.
- **Help and docs:** the top-level help lists `decisions` and `lessons` under
  Knowledge and moves `append` to Maintain; README, CHANGELOG and wiki docs.
- Out of scope: `pyproject.toml`, packaging, `.github/`, `scripts/`, and any
  `EXTENSIONS.md` field, JSON shape or exit code (the contract is unchanged).

## Acceptance Criteria

- Bare `notes`/`tasks`/`explore` (and aliases) print exactly
  `<command> --help`, a blank line and the output of the category's `list`;
  nothing in the tree changes (hash identical) and the tasks index is not
  refreshed; `--json` prints only the list; a missing wiki folder is a clear
  error with nothing on stdout.
- `decisions new` / `lessons new` allocate `DEC-001..` in a fresh repository and
  `DEC-044` after a repository whose highest id is `DEC-043`, are robust to gaps,
  out-of-order entries, the commented template and fenced code, give distinct ids
  under concurrent threads and processes, and leave `doctor` and `index --check`
  as healthy as before.
- `decisions|lessons list|search|show` and every bare command are read-only
  (tree hash identical); search reuses `core/search.py` scoring.
- `append` preserves bytes, adds exactly one blank line, refuses outside-wiki
  paths, symlinks/junctions, generated indexes, managed/generated regions,
  binary or non-UTF-8 files and missing files; `append decision|lesson` assigns
  ids and refuses an existing id.
- The grouped help test (every registered command exactly once, `append` under
  Maintain and not under Knowledge) passes; the extension contract is unchanged.

## Expected Evidence

- Unit tests (`tests/test_bare_lists.py`, `tests/test_records.py`,
  `tests/test_append.py`) with fake clocks and tree hashes.
- Full suite, compile/AST 3.9, `templates validate`, `doctor`,
  `doctor --strict`, `index --check` in the worktree and a `git clone --no-local`
  fixture, and a scripted end-to-end in a temporary repository.

## Result

- **Bare commands:** `lliki notes|tasks|explore` (and the `note`, `task`,
  `exploratory` aliases) print their help, a blank line and the list; they never
  write. Bare `tasks` no longer refreshes `tasks-index.md` (use `lliki index
  tasks`); `explore list` is new; `--json` prints only the list; a missing wiki
  folder is `ERROR: Missing wiki/<folder> (run lliki init/update first)`, exit 2,
  empty stdout. `--file`/`--stdin` without a subcommand imply `-n`. (DEC-044)
- **Records:** `lliki decisions|lessons` (aliases `decision`, `lesson`) with
  `list`, `search`, `show`, `new` in `src/lliki/core/records.py`. Ids are
  `max + 1` (3 digits minimum) allocated and written under `file_lock`; commented
  templates and fenced samples are ignored; entries are never rewritten; no index
  refresh. `search` reuses `core/search.py` scoring. A field label with a
  parenthetical (`Decision (user decision)`) fills its field and keeps its
  wording. (DEC-045)
- **Generic append:** `lliki append <target> [TEXT] [--file|--stdin] [--heading H
  --level N] [--dry-run] [--json]` in `src/lliki/core/append.py` and
  `src/lliki/core/docappend.py`; refusals for anything outside `wiki/`, links and
  junctions, non-Markdown, binary/non-UTF-8, generated indexes, managed or
  generated regions, unclosed fences and missing files; `updated:` only when the
  key exists. `append decision|lesson` and a `## ` block appended to the record
  files use the record logic (a heading without an id gets the next one, an
  existing id is refused). `notes append` shares the byte-preserving write.
  Options may precede TEXT (`append T --heading H TEXT`). (DEC-046)
- **Help:** Knowledge lists `decisions` and `lessons`; `append` moved to Maintain.
- **Contract:** `EXTENSIONS.md`, its JSON shapes and exit codes are unchanged
  (`tests/test_wp07_contract.py` passes); `pyproject.toml`, packaging, `.github/`
  and `scripts/` untouched.
- **Documentation:** README, CHANGELOG, `wiki/docs/development-workflow.md`,
  `wiki/docs/project-overview.md`, DEC-044 to DEC-046 (recorded with the new
  `lliki decisions new`).

## Validation

- Full suite: `python -m unittest discover -s tests` ran 715 tests in 679 s, OK (skipped=1); baseline before this task was 634 tests, 1 skip.
- `python -m compileall -q src tests` exit 0; `ast.parse(feature_version=(3, 9))`
  over 82 files in `src` and `tests` OK.
- Focused new tests: `tests/test_bare_lists.py`, `tests/test_records.py`
  (threads and processes for the id allocator, tree hashes for every read-only
  command), `tests/test_append.py` (refusals, byte preservation, CRLF, junction
  and symlink escapes where the platform allows), updated `tests/test_ux1_help.py`
  (every command once; `append` under Maintain, not Knowledge).
- Scripted end-to-end in a temporary repository (`lliki init --default --yes
  --non-interactive`): bare outputs and a tree hash proving they write nothing;
  `DEC-001`, `DEC-002`, `LL-001` in a fresh repository; `DEC-044` after seeding
  `DEC-043`; `new` without `--title` exits 2; `doctor` 0 and `index --check` 0
  after the records; append to a note (both option orders) and a task; refusals
  (`..`, README, generated index, missing file, non-Markdown, junction) all exit 2.
- Worktree checks: `templates validate` 0, `doctor` 0; `doctor --strict` exits 2
  only because the worktree lacks the ignored local `wiki/raw/` (the other
  warnings at that point were this task's own pending index refresh).
- Clean `git clone --no-local` fixture: `templates validate` 0, `doctor` 0,
  `doctor --strict` 0, `index --check` 0 (clone of the final commit).
- Omitted: no push, no PR, no tag (local-only task); the globally installed
  `lliki` was never run.

Related: [[tasks/LLIKI-093-ux-feedback-1]], [[tasks/LLIKI-070-wp03-markdown-creation-config-templates]],
[[tasks/LLIKI-074-wp07-open-extension-contract]].
