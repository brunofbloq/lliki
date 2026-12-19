---
id: LLIKI-071
type: task
title: WP06 - Local agent session import (F02)
status: completed
priority: normal
created: 2026-12-19
updated: 2026-12-19
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["roadmap", "wp06", "v0.6", "sessions", "privacy"]
---
# LLIKI-071: WP06 - Local agent session import

## Goal

Copy an existing local agent session (Claude Code, Codex, OpenCode, Pi,
Hermes) or an explicit source file/directory, byte-for-byte, into
`wiki/raw/sessions/<agent>/`, privately by default. Copy only: no parsing,
summarization or indexing. Target release: **v0.6** (with LLIKI-070).

## Background

Source of requirements: the approved roadmap specification (sections 1.5,
1.7, 3 WP06, 5-6, 8, 9), supplied as a read-only attachment, not stored in the
repository. Baseline v0.4.1 (HEAD `e08244b`); WP01/WP02 code is not assumed
present in the planning worktree.

## Dependencies and Order

- Roadmap order: **4 of 7**. Prerequisites: WP01 (LLIKI-054: safe copy,
  containment, symlink guards, exclusive create) and the **WP03 config
  foundation** (LLIKI-070: `core/config.py`, `sessions.source_overrides`).
- May be implemented independently of WP04/WP05 once the above exist; it is
  not blocked by them. Preferred sequence: after LLIKI-070.
- Consumed later by LLIKI-073 (evidence type `session`; sessions under
  `wiki/raw/sessions/` are linkable evidence).
- Target release: v0.6. Planning tag: `plan/v0.6` (local marker only).

## Scope

In scope:

- `lliki sessions import` with `--agent <claude|codex|opencode|pi|hermes>
  --last`, `--source <path>`, `--dry-run`.
- Per-agent session-location resolution and repository matching (only where
  verified reliable), configured source overrides, file or directory sources.
- Private storage by default (gitignore handling for `wiki/raw/sessions/`).
- Result/destination reporting, identical-skip, conflict reporting.

Out of scope (spec sections 1.7, 3 WP06, 9):

- Bulk import, historical filtering, session parsing, normalization,
  summarization, automatic indexing, knowledge extraction, any AI processing.
- Excluding raw sessions from normal indexing is enforced by WP04
  (LLIKI-072); this task must simply not add them to any index.
- Shared session databases: report unsupported individual-copy operation
  instead of copying.
- Evidence association commands (LLIKI-073).

## Constraints

- Python 3.9; zero third-party runtime dependencies; offline.
- Filesystem copy only; originals never modified or removed; imported content
  never executed.
- Copies are byte-identical; preserve filenames, extensions and directory
  structure.
- Skip identical destination; report modified/conflicting destination, never
  silently overwrite.
- No unintended symbolic-link traversal (use WP01 guards).
- Dry-run has no filesystem side effects (no directory or ignore-file
  creation).
- Source path overrides come from the central user config (LLIKI-070).
- No `.lliki/` state; no runtime logs.
- Existing CLI commands unchanged.

## Decisions Already Made (spec section 1.7, 1.5)

- Import modes: last session or explicit source path. Destination
  `wiki/raw/sessions/<agent>/`, plus `manual/` for explicit `--source`
  imports without an agent.
- "Last session" = most recent reliably identifiable session for the current
  repository; if reliable project matching is unavailable, require an explicit
  source path.
- Imported sessions are private by default; raw evidence is private unless
  explicitly shared; gitignore is not access control, so private session
  filenames must not leak into tracked indexes or exports.
- Existing tracked files are never automatically untracked or deleted;
  migration reports already-tracked private files.

## Requirements

```text
lliki sessions import --agent claude --last
lliki sessions import --agent codex --last
lliki sessions import --agent opencode --last
lliki sessions import --agent pi --last
lliki sessions import --agent hermes --last
lliki sessions import --source /path/to/session.jsonl
lliki sessions import --agent codex --last --dry-run
```

- Resolve supported agent session locations; identify last session for the
  current repository where reliable.
- Support explicit source files and directories; configured overrides.
- Copy unmodified; preserve names/extensions/structure; skip identical;
  report conflicts; avoid symlink traversal; preserve sources.
- Private storage by default; dry-run; report result and destination.
- Destination layout: `wiki/raw/sessions/{claude,codex,opencode,pi,hermes,
  manual}/`.

## Primary Code Regions

- `src/lliki/core/sessions.py` (new).
- `src/lliki/cli.py` (command registration).
- `src/lliki/core/config.py` (source overrides; from LLIKI-070).
- `src/lliki/core/patching.py` / WP01 filesystem utilities (safe copy).
- `src/lliki/core/gitignore.py` (private raw/session ignore rules).
- Tests: `tests/` (fixture session trees per agent).

## Acceptance Criteria

(from spec; keep stable during execution)

- Copied files are byte-for-byte identical to their source.
- Repeated imports do not introduce duplicates.
- Original sessions remain untouched.
- Conflicts are reported, never silently overwritten; dry-run has no side
  effects; symlinks are not traversed unintentionally.
- Sessions are private by default and absent from tracked indexes.
- Agents whose location or repository matching is not verified fail clearly
  and require `--source` rather than guessing.

## Expected Validation Evidence

- Unit tests using synthetic session trees per agent: byte-identity (hash
  comparison), identical-skip, conflict report, directory sources, symlink
  refusal, dry-run no-side-effect check (directory snapshot before/after),
  override resolution, unreliable-match fallback to explicit source.
- Verification notes (real, non-synthetic) for each agent's storage path and
  repository-matching rule, recorded in `wiki/docs/` or the task result before
  enabling `--last` for that agent. Agents not verified stay `--source`
  only; record this as `Needs validation`.
- Full suite, `compileall`, CI matrix (Windows/Linux/macOS; Python 3.9).
- Migration check against a v0.4.1 repository (no `wiki/raw/`): import creates
  the directory layout and ignore rules without touching existing files.

## Open Questions / Needs Decision

Do not resolve silently.

1. **Session storage locations and repo matching (spec 1.7 mandate).** For
   Claude Code, Codex, OpenCode, Pi and Hermes, the real on-disk storage
   layouts, per-platform paths, file formats, and how a session is associated
   with a repository are **Unknown** here and must be verified against each
   tool before implementation. Some (for example a shared database) may be
   unsupported for individual copy. Nothing is assumed in this task.
2. What constitutes "most recent": modification time vs session start time vs
   per-agent metadata.
3. Whether a single session spans multiple files (directory import) and how
   conflicts are reported per file vs per session.
4. Gitignore rule shape for `wiki/raw/sessions/` and how "explicitly shared"
   raw evidence is opted in (likely deferred to LLIKI-073 privacy model).
5. Naming of `manual/` destination and treatment of explicit `--source` with
   an `--agent` flag.
6. Whether any session file may contain secrets; a warning on import is a
   possible mitigation (not in spec; needs decision).

## Result

Implemented on branch `wp06/session-import` (base `c802438`):

- `lliki sessions import --agent <claude|codex|opencode|pi|hermes> --last |
  --source <path> [--dry-run] [--json]` (`src/lliki/core/sessions.py`,
  `src/lliki/cli.py`, `fsutil.copy_file_exclusive`). Streaming byte-for-byte
  copy with hash verification, identical-skip, per-file conflict report (exit
  1, never overwritten), no symlink traversal, shared SQLite databases refused,
  dry-run without side effects, destination `wiki/raw/sessions/<agent>/` or
  `manual/`.
- Private by default: local `.git/info/exclude` entry written before the first
  file; `wiki/raw/` skipped by index generation and doctor (`indexing.is_raw_path`).
- Verification of the five agents' storage and repository matching, with
  confidence and sources: [[docs/SESSION_IMPORT]]. `--last` is enabled for
  Claude Code only; Codex, OpenCode, Pi and Hermes refuse `--last` and require
  `--source` or `sessions.source_overrides` (Pi, Codex and Hermes remain
  **Needs validation**).
- Decisions: DEC-019 to DEC-023 in [[decisions]] (Open Questions 1-6 resolved:
  verified-agents-only `--last`; mtime recency, per-file conflicts; override
  semantics and `manual/`; local exclude plus secrets warning; database refusal).
- README and CHANGELOG (Unreleased) updated; no version bump.

## Validation

- `python -m unittest discover -s tests` with the PYTHONPATH recipe: see final
  count in the report (new file `tests/test_wp06_session_import.py`, 30 tests
  with synthetic fixtures: byte identity by hash, identical-skip, conflicts,
  directory sources, symlink refusal, dry-run snapshot equality, overrides,
  unreliable-match refusal, privacy/index/doctor, legacy-repository migration).
- `python -m compileall -q src`, `python -m lliki templates validate`,
  `python -m lliki doctor`: no new errors.
- Scratch-repo CLI exercise (Windows 11, Python 3.13 only): dry-run, real
  import, repeat, conflict, backslash `--source` path, Git status clean.
- Not run: CI matrix on Linux/macOS and real Python 3.9; any check against real
  user sessions (content deliberately never read); Claude Code name rule on
  Linux/macOS (Needs validation).
