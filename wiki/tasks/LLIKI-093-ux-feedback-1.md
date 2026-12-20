---
id: LLIKI-093
type: task
title: UX feedback 1 - numbered agent menu, unified setup, summary, wiki/raw, notes list, grouped help, single version source
status: completed
priority: high
created: 2026-12-20
updated: 2026-12-20
tags: ["ux", "init", "help", "version", "notes"]
---
# LLIKI-093: UX feedback 1 from manual testing of the installed build

## Goal

Fix the usability bugs and gaps a user found while manually testing the
installed build (items BF01-BF07 of an external review that the user accepted).
Work is local only (branch `fix/ux-feedback-1`, no push or PR).

## Scope

Package 1 - setup and agent integration

- BF02: custom setup selects agents from a numbered menu (`1,3`; Enter =
  `AGENTS.md` only; typed names still accepted; invalid input re-asked). The
  non-interactive `--integrate`/`--agent` flags are unchanged. `generic` is not a
  menu entry.
- BF03: the two overlapping prompts become one multi-select; choosing an agent
  installs its contract file and its repository-local integration. Existing
  integrations are never deleted; update/init/integration share the installers.
- BF04: a summary built from the executed `SetupConfig` is printed before
  `Proceed with this setup? [Y/n]` (default and custom) and for `--dry-run`;
  cancelling leaves the repository unchanged.
- BF06: `init` and `update` create `wiki/raw/` (no `.gitkeep`), excluded from Git
  locally; `doctor` checks it without failing clean clones.

Package 2 - CLI consistency

- BF05: `notes list` (and bare `notes`) consistent with `tasks list`: columns,
  `--tag`/`--private` filters, `--json`, deterministic order, includes
  non-indexed and Git-ignored notes, excludes generated indexes, temp files and
  backups, writes nothing.
- BF07: grouped top-level `--help` generated from the registered commands, every
  command exactly once, per-command help unchanged.

Package 3 - version consistency

- BF01: one version source. `pyproject.toml` is set to `0.9.0` (authorized by the
  user for this change only); `lliki.__version__`, `lliki version`,
  `lliki --version` and the init banner read the installed distribution metadata
  (fallback for editable/`PYTHONPATH=src` runs), verified from a freshly built
  wheel.

## Acceptance Criteria

- The 20-item release validation checklist of the review passes (default setup,
  numeric multi-select, invalid/duplicate handling, one selection creates all
  artifacts, user content preserved, summary matches the plan, cancel leaves the
  repository unchanged, `wiki/raw/` created and repaired, idempotent init, notes
  list including non-indexed notes and excluding backups/indexes, aliases, valid
  JSON, grouped help, command-specific help, one version everywhere, clean wheel,
  existing tests).
- No change to the documented extension contract (JSON shapes, exit codes,
  contract version).
- `doctor`, `doctor --strict` and `index --check` still exit 0 in the repository
  and in a `git clone --no-local` of it.

## Expected Evidence

- New tests in `tests/test_ux1_setup.py` and the files added for packages 2 and 3.
- Full unittest suite, `compileall`, Python 3.9 grammar check, `templates validate`.
- A scripted interactive custom-mode run and a clean-clone fixture.
- Wheel build and install into a temporary virtual environment (when `build` is
  available).

## Result

Completed 2026-12-20 on local branch `fix/ux-feedback-1` (no push, no PR). Decisions:
[[decisions#DEC-040: One Numbered Agent Menu, a Setup Summary Before Confirmation, and a Private `wiki/raw/` Created by init/update|DEC-040]],
[[decisions#DEC-041: One Version Source - `pyproject.toml`, Read at Runtime from Installed Metadata or the Source Checkout|DEC-041]],
[[decisions#DEC-042: `notes list` Follows `tasks list` and Reads the Folder; Top-Level Help Is Generated and Grouped|DEC-042]].

- **Setup (BF02-BF04, BF06):** custom setup has one numbered agent menu
  (`1,3`, Enter = `AGENTS.md` only, names accepted, invalid input re-asked);
  choosing Claude Code / Gemini CLI / Hermes installs its contract file and
  integration; `generic` is not an entry; `update` refreshes an installed Claude
  skill. A summary from the executed `SetupConfig` precedes the confirmation
  (default, custom and `--dry-run`); cancelling writes nothing. `init`/`update`
  create `wiki/raw/` (no placeholder, local Git exclude); `doctor` checks it and
  reports it missing only where this checkout set it up.
- **CLI (BF05, BF07):** `notes list` / bare `notes` follow `tasks list`
  (folder-based, includes non-indexed and private notes, `--tag`, `--private`,
  `--public`, `--json`, read-only); `lliki --help` is the grouped layout,
  generated from the registered commands.
- **Version (BF01):** the version is declared only in `pyproject.toml`
  (`0.9.0`, the single authorized edit of that file); `src/lliki/_version.py`
  resolves it for `lliki.__version__`, `lliki version`, `lliki --version`, the
  init banner and `version --contract`. The old hardcoded string lived in
  `src/lliki/__init__.py` (not `init.py`).
- **Out of scope / unchanged:** `integration install claude` still installs the
  skill (and hooks) only, as `tests/test_wp02_safety.py` requires; the
  extension contract (JSON shapes, exit codes, contract version 0.9) did not
  change; `packaging/`, `scripts/` and `.github/` were not touched. One
  unrelated test (`test_collision_refuses_overwrite_and_reports_conflict`) was
  made independent of the current date.
- **Residual:** `notes list --json` changed from a bare array to an object
  (documented in the changelog); shared evidence kept under `wiki/raw/` needs
  `git add -f`; Python 3.9 was not available locally (3.11-3.13 only), so
  3.9 compatibility is checked by grammar only.

## Validation

- Full suite: `python -m unittest discover -s tests` - 615 tests, OK, 1 skipped
  (baseline 540 + 75 new; an earlier run of the same tree had one outdated
  expectation, `test_notes_bare_command_explains`, fixed and rerun green).
- `python -m compileall src tests` clean; `ast.parse(feature_version=(3, 9))`
  over 75 files in `src` and `tests` clean.
- In the working tree: `lliki templates validate` exit 0 (valid), `doctor` exit 0
  (0 errors, 0 warnings), `doctor --strict` exit 0, `index --check` exit 0.
- Clean clone: `git clone --no-local --branch fix/ux-feedback-1` (no
  `wiki/raw/`, no scratchpad): `doctor` exit 0, `doctor --strict` exit 0,
  `index --check` exit 0, `templates validate` exit 0.
- Wheel: `python -m build --wheel --no-isolation` from a temporary copy of the
  tree produced `lliki-0.9.0-py3-none-any.whl`; installed into a fresh virtual
  environment (outside the repository), `lliki version`, `lliki --version`,
  `python -c "import lliki; print(lliki.__version__)"`,
  `importlib.metadata.version('lliki')`, `pip show lliki` and the init banner
  all reported `0.9.0`. The wheel's `lliki init --yes` created `wiki/raw/`.
- A scripted interactive custom run (fake TTY, answers `2`, `7,x`, `1, 3,3`,
  `n`, `n`, `y`) re-asked after `7,x`, printed the summary before the
  confirmation and created `AGENTS.md`, `CLAUDE.md`,
  `.claude/skills/lliki/SKILL.md`, `.hermes.md` and `wiki/raw/` (no
  `GEMINI.md`).
- Not performed: Python 3.9 runtime, Linux/macOS runs, real agent sessions
  (synthetic fixtures only), publishing.
