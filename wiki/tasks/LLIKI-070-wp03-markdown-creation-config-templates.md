---
id: LLIKI-070
type: task
title: WP03 - Markdown creation, configuration and templates (F03, F04, F05, F07)
status: completed
priority: high
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["roadmap", "wp03", "v0.6", "config", "templates", "notes", "tasks"]
---
# LLIKI-070: WP03 - Markdown creation, configuration and templates

## Goal

Deliver one shared Markdown document-creation engine, one persistent user
`config.json`, user and repository template libraries, and configurable task
identifiers, exposed through `note -n`, `task -n` and `exploratory -n`.
Target release: **v0.6** (together with LLIKI-071 / WP06).

## Background

Source of requirements: the approved roadmap specification (sections 1.1-1.3,
1.5, 3 WP03, 4-6, 8, 9), supplied to the planning worker as a read-only
attachment; it is not stored in this repository. Where this task and the
specification differ, the specification is authoritative for requirements and
repository evidence is authoritative for current behavior.

Baseline is v0.4.1 (HEAD `e08244b`). The WP01 (LLIKI-054; filesystem safety
layer) and WP02 (v0.5 setup/interoperability) code is **not** assumed present
in the planning worktree; LLIKI-054's recorded result names `core/fsutil.py`,
`core/backups.py` and `core/cleanup.py` as WP01 deliverables (unverified here;
Needs validation when implementation starts).

## Dependencies and Order

- Roadmap order: **3 of 7**. Prerequisite: WP01 (LLIKI-054, safe filesystem
  layer). WP02 (v0.5) is released before v0.6; verify its `config`/init
  assumptions when starting.
- Blocks: LLIKI-071 (WP06, needs the config foundation), LLIKI-072 (WP04),
  LLIKI-073 (WP05).
- WP03, WP04 and WP05 must be implemented **sequentially** (heavy overlap in
  `documents.py`, `tasks.py`, `indexing.py`, `cli.py`).
- Target release: v0.6. Planning tag: `plan/v0.6` (local marker only).

## Scope

In scope:

- **F03 note capture**: `lliki note -n` with inline text, Markdown, multiline,
  `--file`, `--stdin`, bare `-n`, `--title`, `--template`, `--index`.
- **F04 task/exploratory creation**: `task -n`, `exploratory -n` reusing the
  same engine; `--priority`; `--template` (for example `bug`).
- **F05 configuration and templates**: central `config.json`, user templates,
  repository templates, `config` and `templates` command groups.
- **F07 task identifiers**: prefix, width, counter, `--prefix`, `--filename`,
  `task counter rebuild`, conflict detection.
- Shared pieces: common input handler, title extraction, filename generation,
  metadata rendering, privacy policy, indexing policy.

Out of scope (spec section 9 and WP03 exclusions):

- `lliki doc -n`, `lliki markdown -n`, `lliki decision -n`; Markdown editor
  integration; generic Markdown creation commands.
- Decisions and lessons keep using `lliki append decision|lesson --file ...`.
- Web dashboard, full project-management platform, built-in LLM, dynamic
  plugin execution, template code execution.
- Task lifecycle commands (`start`, `standby`, ...) - LLIKI-073.
- Search and `index --check` - LLIKI-072.
- Session import - LLIKI-071 (it only consumes `sessions.source_overrides`
  from the config defined here).
- Evidence management - LLIKI-073.

## Constraints

- Python 3.9 compatible; zero mandatory third-party runtime dependencies
  (JSON, not TOML; no PyYAML).
- No `.lliki/` directory, `state.json` or runtime logs in the repository tree
  (`wiki/docs/repository-rules.md`). See Open Question 1 for the counter.
- Offline; no network, LLM or embedding dependency.
- Preserve every existing CLI command and alias: `notes new`, `notes append`,
  `notes search`, existing `task`/`tasks` routing, `append`, template-pack
  commands (`templates validate|diff|sync|export`) and the existing
  `LLIKI_TEMPLATE_DIR` override.
- Preserve single-brace placeholders (`{id}`, `{title}`, `{created}`, ...);
  templates must never execute code.
- Use the WP01 safe-write and exclusive-create primitives; refuse overwrite
  and report the conflict.
- User configuration and templates must survive `lliki update` and package
  upgrades (never stored inside the installed package).
- CLI arguments override user config, which overrides built-in defaults.
- Existing `LLIKI-xxx` identifiers are preserved and never renamed.

## Decisions Already Made (spec section 1)

- Config: single `config.json`, `schema_version: 1`, in the platform user
  directory: Linux `~/.config/lliki/` (honour explicit `XDG_CONFIG_HOME`),
  macOS `~/Library/Application Support/lliki/`, Windows `%APPDATA%\lliki\`.
  `LLIKI_HOME` overrides the user directory; `LLIKI_TEMPLATE_DIR` stays
  supported.
- User templates: `<user dir>/templates/{notes,tasks,exploratory}/`. Repository
  shared templates: `wiki/templates/`.
- Creation commands are `note -n`, `task -n`, `exploratory -n` only.
- Input methods: inline, Markdown, multiline paste, file, stdin. No editor.
- Title resolution order: explicit `--title`; first valid H1 (ignoring
  headings inside fenced code blocks); explicit filename stem; first non-empty
  text line; generated fallback.
- Default note template uses the resolved title, auto-fills the creation date
  and preserves the original Markdown without duplicating its H1.
- Filename convention configurable per document type; collision refuses
  overwrite and reports the conflict.
- Indexing: notes opt-in (`--index`) for the new shorthand; tasks and
  exploratory automatic. Notes are private by default (gitignored); existing
  index-refresh commands keep compatible behavior subject to the privacy
  policy; private note metadata must not leak into tracked indexes.
- Template resolution precedence: explicit selection > repository default >
  user configured default > existing configured template pack > built-in.
  For an explicit name at several levels: repository > user > built-in.
- Task IDs: default prefix `TASK`, format `TASK-001`, custom prefixes via
  config/`--prefix`, repository-local counter shared across prefixes, one
  locked allocation per creation, reconcile against existing IDs on recovery,
  deleted IDs not intentionally reused, independent clones: detect collisions
  without promising global uniqueness. Task ID independent of an overridden
  `--filename`.
- Recommended config shape (documents.{notes,tasks,exploratory} with
  `filename_pattern`, `default_template`, `private`, `auto_index`; `tasks`
  with `prefix`, `index_width`; `sessions.source_overrides`; `backups`).

## Requirements

### F03 - Universal note capture

```text
lliki note -n "Investigate memory allocation"
lliki note -n '# Battery Research ... multiline Markdown'
lliki note -n "Initial findings" --title "Research"
lliki note -n --file research.md
cat research.md | lliki note -n --stdin
lliki note -n                      # multiline terminal input
lliki note -n "# Meeting" --template meeting
lliki note -n "# Research" --index
```

- Inline plain text and formatted Markdown; multiline input; file and stdin.
- Automatic title and filename resolution; creation metadata included;
  Markdown formatting preserved; existing H1 not duplicated; fenced-code
  headings ignored during title extraction.
- Configurable filename patterns and user-defined templates.
- Notes stored under `wiki/notes/`; private by default; indexing opt-in;
  no private metadata leakage; existing `notes ...` commands preserved.

### F04 - Structured task and exploratory creation

```text
lliki task -n "# Improve indexing"
lliki task -n --file task-spec.md
lliki task -n "# Fix parser" --template bug
lliki task -n "# Implement API" --priority high
lliki exploratory -n "# Investigate semantic search"
```

- Reuse the common creation engine and the same input methods as notes.
- Preserve existing task/exploratory metadata requirements; automatic task ID
  assignment; configurable templates/filenames; task-specific metadata
  (priority).
- Task and exploratory indexes refresh automatically by default; compatible
  with task routing and scratchpad; existing commands and aliases preserved.

### F05 - Configuration and templates

```text
lliki config path | show | validate
lliki templates path | list | new note meeting
lliki templates import task bug ./bug.md
lliki templates set-default note meeting
lliki templates validate
```

- One central user config; persistent user templates; repository templates;
  create templates by pasting content or editing files; import templates.
- Default template per document type; configurable filename conventions;
  task prefix/ID width; privacy and indexing defaults; optional session
  source overrides (consumed by WP06).
- Validate configuration and template placeholders; preserve existing
  template-pack compatibility; no arbitrary code execution; config and
  templates preserved across updates.

### F07 - Configurable task identifiers

```text
lliki task -n "# Improve indexing"
lliki task -n "# Fix parser" --prefix BUG
lliki task -n "# Implement API" --filename custom-task.md
lliki task counter rebuild
```

- Default prefix `TASK`; configurable index width; prefix override per
  creation; custom filename patterns.
- Persist the highest locally allocated index; allocate once per creation;
  avoid full metadata scans in the normal path; reconcile when needed;
  prevent concurrent local duplication.
- Preserve `LLIKI-xxx` and other IDs; detect conflicts from Git merges or
  manual changes; IDs independent of overridden filenames.
- Example outputs: `TASK-001-improve-indexing.md`, `BUG-002-fix-parser.md`,
  `FEAT-003-implement-api.md`.

## Primary Code Regions

- `src/lliki/cli.py` - `-n` flags, `config`, `templates`, `task counter`.
- `src/lliki/core/config.py` (new) - config path resolution, load, validate.
- `src/lliki/core/documents.py`, `notes.py`, `tasks.py`, `resources.py`,
  `indexing.py`, `gitignore.py` - engine, privacy, index policy.
- `src/lliki/templates/content/{note,task,exploratory}.md` and template pack
  (`template-pack.json`).
- Counter persistence location: see Open Question 1.
- Tests: `tests/`.

## Acceptance Criteria

(from spec; keep stable during execution)

- F03: a developer can create a complete formatted note with a single terminal
  command without giving an explicit title or filename.
- F04: documents from the new commands remain compatible with existing
  indexing, task discovery and context-routing mechanisms.
- F05: a user can customize document creation once and reuse the preferences
  across repositories without re-passing arguments.
- F07: task creation allocates the identifier consistently, never silently
  overwrites another task, and preserves existing links and identifiers.
- Global: existing CLI commands, documents and identifiers remain valid;
  config and templates survive updates; no silent overwrite; private metadata
  excluded from shared indexes; no mandatory third-party dependency; offline.

## Expected Validation Evidence

- Targeted unit tests per feature: title resolution order (incl. fenced code),
  filename patterns and collision refusal, input methods (inline, file,
  stdin, multiline), template precedence across the five levels, placeholder
  validation, config precedence (CLI > user > built-in), config path per OS
  incl. `LLIKI_HOME`/XDG, counter allocation, concurrent allocation,
  reconciliation, conflict detection, privacy/no-leak into tracked indexes.
- Regression: existing `notes`, `task`/`tasks`, `append`, `templates *` tests
  and the full `python -m unittest discover -s tests -v` suite pass.
- Migration test against a v0.4.1-initialized repository (including existing
  `LLIKI-xxx` tasks and tracked notes): identifiers and links preserved,
  tracked private files reported rather than untracked.
- `python -m compileall -q src`, `lliki templates validate`, `lliki doctor`.
- CI matrix on Windows, Linux and macOS (Python 3.9 included); local runs
  cannot substitute for it. Record omitted platforms explicitly.
- Docs for new commands, config schema and metadata conventions updated.

## Open Questions / Needs Decision

Do not resolve silently; confirm with the owner before implementation.

1. **RESOLVED (2026-12-19, [[decisions#DEC-011]]): exception allowed for the
   task counter only (`.git/lliki/task-counter.json`, `.git/lliki/locks/`,
   resolved via Git; no `.lliki/`, no logs, no other state).
   `repository-rules.md` updated. Non-Git fallback and counter details: [[decisions#DEC-015]].**
   Original question: **Counter state location vs repository rule.** The spec proposes
   `.git/lliki/task-counter.json` and `.git/lliki/locks/` (resolved through
   Git, not assuming `.git` is a directory) and an "explicitly excluded local
   state directory" for non-Git repositories. `wiki/docs/repository-rules.md`
   says new behavior must not create `.lliki/`, `state.json` or runtime logs.
   The `.git/lliki/` location is not `.lliki/` in the repo tree, but the rule
   wording is broad; the non-Git fallback location is Unknown. Needs decision
   and, if accepted, a `wiki/decisions.md` entry and a repository-rules
   update.
2. **RESOLVED (2026-12-19, [[decisions#DEC-012]]): default prefix `TASK`
   (`TASK-001` style); existing `LLIKI-xxx` IDs stay valid and are never
   renamed; the counter reconciles across both. Initial counter value and migration
   validated: [[decisions#DEC-015]].**
   Original question: **Existing `LLIKI-xxx` IDs vs new `TASK-001` default.** This repository's
   tasks use `LLIKI-nnn` and the counter is shared across prefixes. Needs
   decision: initial counter value for existing repos (max of all numeric
   suffixes?), whether this repository sets `prefix` to `LLIKI`, and how
   `TASK-001` coexists with `LLIKI-054`. Migration behavior Needs validation.
3. **RESOLVED ([[decisions#DEC-017]]):** a bare `-n` without an interactive
   terminal is refused; piped input needs `--stdin`.
4. **RESOLVED ([[decisions#DEC-016]]):** built-in named templates are `meeting`
   (note) and `bug`, `feature` (task), embedded in code; `default` is the pack
   file.
5. **RESOLVED ([[decisions#DEC-017]]):** existing front matter fields plus
   `private: true`; no new metadata fields.
6. **RESOLVED ([[decisions#DEC-018]]):** `backups.retention_days` is part of the
   config and is the `cleanup` default.
7. **RESOLVED (2026-12-19, [[decisions#DEC-010]]): `CLAUDE.md` stays a
   protected managed contract; F01 only stops new init from creating it
   unconditionally (`AGENTS.md` primary); existing managed sections are never
   removed or overwritten wholesale.**
   Original question: Repository rule protects `CLAUDE.md`; roadmap F01 (WP02) removes
   unconditional creation. Confirm WP03 templates reference the final
   agent-contract file name after WP02.

## Result

Completed on branch `wp03/markdown-creation` (baseline `feat/optimus-plan`
`af65edb`), one commit per feature:

- F05: `core/config.py`, `core/doctemplates.py`; `config path|show|validate|init|set`;
  `templates path|list|new|import|set-default`; `templates validate` covers
  user/repository templates and config; `wiki/templates/` excluded from indexes.
- F03: `core/creation.py` shared engine, `core/gitinfo.py`; `note -n` with
  inline/file/stdin/terminal input, title and filename resolution, templates,
  private-by-default notes, opt-in `--index`, doctor tracked-private warning.
- F04: `task -n`, `exploratory -n` (`--priority`, `--template`, skeleton-free
  content placement, automatic indexing, private tasks excluded from the index).
- F07: `core/taskids.py`; `TASK-001` ids, `--prefix`, width, `--filename`,
  counter in `<git-common-dir>/lliki/`, scan fallback, `tasks counter [rebuild]`,
  duplicate/mismatch detection.
- Docs: README (capture, config schema, templates, metadata), CHANGELOG
  (Unreleased), repository-rules note. Decisions DEC-014..DEC-018.

Acceptance criteria F03, F04, F05, F07 and the global criteria are met with the
evidence below. Not done here: CI on Windows/Linux/macOS and real Python 3.9
runs; the version bump and release are out of scope.

## Validation

- `python -m unittest discover -s tests`: 366 tests OK, 1 skipped (257 before WP03,
  derived as 285 after F05 minus its 28 new tests); WP03 adds `tests/test_wp03_*.py` (config location
  per OS incl. `LLIKI_HOME`/XDG/APPDATA, config precedence and validation,
  template precedence across five levels, placeholder validation, title order
  incl. fenced code, filename patterns and collision refusal, inline/file/stdin
  (cp1252 pipe)/terminal input, privacy and no-leak, tracked private reporting,
  counter allocation, 8-process concurrency (Git and non-Git), reconciliation,
  conflict detection, worktrees, interrupted writes, dry-run side effects,
  v0.4.1-style migration, Windows-style path rejection, spaced/non-ASCII roots).
- `python -m compileall -q src` OK; `ast.parse(feature_version=(3, 9))` over
  `src/` and `tests/` OK (syntax only).
- `lliki templates validate` OK; `templates diff` reports only the existing
  `unmanaged AGENTS.md`; `lliki doctor`: 0 errors (only the tasks index stale
  warning before refresh).
- Scratch repository exercise (temp Git repo, `LLIKI_HOME` isolated): `note -n`,
  `task -n` (with `--prefix`, `--template bug`, `--filename`), `exploratory -n`,
  `config set/show/validate`, `templates new/list/set-default`, `tasks counter`.
- Omitted: real Python 3.9, Linux and macOS runs (local host is Windows,
  Python 3.13); CI matrix must confirm. No network used.
