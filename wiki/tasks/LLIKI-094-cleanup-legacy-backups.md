---
id: LLIKI-094
type: task
title: lliki cleanup resolves lliki's own legacy backups instead of leaving them for manual review
status: completed
priority: high
created: 2026-12-20
updated: 2026-12-20
tags: ["cleanup", "backups", "filesystem"]
---
# LLIKI-094: Cleanup resolves legacy lliki backups

## Goal

`lliki cleanup` removes backups that lliki itself wrote before ownership
sidecars existed (`<name>.bak.<YYYYMMDD-HHMMSS-micro6>` next to the file, or in
`wiki/tasks/.backup/`) once they pass the retention period, instead of
reporting them forever as "ownership cannot be proven".

## Exact Gap

User run of `lliki cleanup` in a test repository: 23 files reported as
`manual-review backup ... (legacy backup candidate without lliki ownership
metadata; ownership cannot be proven, review manually)` and `Removed: 0`,
for example `CLAUDE.md.bak.20260929-144905-512024`,
`wiki/wiki-rules.md.bak.20260929-144905-528800`,
`wiki/notes/notes-index.md.bak.20260929-183959-430309`,
`wiki/tasks/.backup/dashboard.md.bak.20260801-170713-663798`,
`wiki/tasks/.backup/resume.md.bak.*`. Backups of the current format with a
sidecar were correctly `skipped (within retention period)`. User decision:
backups named `<name>.bak.<something>` (also upper-case `.BAK`) for an existing
file with that name prefix are cleaned up, not left for manual review.

## Scope

- Recognise lliki's historical names deterministically
  (`<base>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits|6 hex>`, `bak` in any case) and treat
  them as lliki-owned when the base file exists in the same directory or the
  file is inside a lliki backup folder (`wiki/tasks/.backup`, `.git/lliki/backups`).
- Age from the timestamp in the name (fallback: mtime); same retention as
  current backups; younger files are `skipped (within retention period)`.
- Keep every other `.bak` / `.BAK` candidate (`x.BAK`, `x.bak.1`, `x.bak.old`, a
  strict name whose base file is missing outside a backup folder) as manual
  review (functional test case 9 of LLIKI-076); never delete them.
- Keep symlink/junction, containment, dry-run, result-line, exit-code, JSON and
  safe-delete behavior unchanged.
- Out of scope: `pyproject.toml`, packaging, `.github/`, `scripts/`, the
  `EXTENSIONS.md` contract fields.

## Acceptance Criteria

- The user's observed shapes (legacy micro6 in place, legacy in `.backup/` with
  and without the base file, upper-case `.BAK` matching the pattern) are removed
  after retention, each with a per-row reason.
- Current-format backups keep their sidecar-based handling.
- `x.BAK`, `x.bak.1`, `x.bak.old`, near-miss names and strict names without a base
  file outside backup folders are reported as manual review and survive.
- Symlinks and junctions are not followed or removed through; nothing outside the
  repository root or the lliki backup folders is touched.
- `--dry-run` changes nothing (tree hash identical); a second run is a no-op.
- Decision recorded; README, CHANGELOG and wiki docs describe the behavior.

## Expected Evidence

- Unit tests with synthetic fixtures and a fake clock.
- Full suite, compile/AST 3.9 checks, `templates validate`, `doctor`,
  `doctor --strict`, `index --check` in the worktree and a `git clone --no-local`
  fixture.
- Scripted end-to-end dry-run and real cleanup in a temporary repository that
  reproduces the reported file list.

Related: [[decisions#DEC-043: Strict-Name Legacy Backups in a Lliki Backup Folder or Next to Their Base File Are Lliki-Owned|DEC-043]],
[[tasks/LLIKI-054-core-filesystem-reliability]], [[tasks/LLIKI-060-cleanup-uppercase-backup-candidates]],
[[tasks/LLIKI-076-final-functional-test]].

## Result

Completed 2026-12-20 ([[decisions#DEC-043: Strict-Name Legacy Backups in a Lliki Backup Folder or Next to Their Base File Are Lliki-Owned|DEC-043]]).
`src/lliki/core/cleanup.py` treats a sidecar-less backup as lliki-owned when its
name matches `<base>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits|6 hex>` (`bak` any case, real
calendar date) and it lies in `wiki/tasks/.backup` or the Git-private
`lliki/backups` directory, or `<base>` exists as a regular file beside it. Such
files use the name timestamp (mtime as fallback), the normal retention, and
report `skipped (within retention period)` or are removed with the reason
`legacy lliki backup (name pattern + base file present)` / `(... + lliki backup
folder)` under the existing `expired-backup` / `retained-backup` codes. `x.BAK`,
`x.bak.1`, `x.bak.old`, near-miss names, strict names without a base file outside
a backup folder, symlinks and directories stay `manual-review` and are never
deleted. The scan now also refuses Windows junctions (Python 3.12+) and the
removal step refuses a parent that became a link. Result lines, exit codes, JSON
shape and `--dry-run` purity are unchanged. `doctor` no longer warns about proven
legacy backups; it still warns (`legacy-backup`) about unproven ones. Residual: a
user file named exactly like a lliki backup next to its base file is removed after
retention (accepted in DEC-043; review with `--dry-run`).

## Validation

- New `tests/test_cleanup_legacy_backups.py` (19 tests, synthetic fixtures, fake
  clock, ages from names far from the real clock): all reported shapes, current
  format within/after retention, upper-case `.BAK`, non-matching names kept, base
  absent outside backup folders kept, symlink/junction/directory/symlinked-base
  cases, dry-run tree hash identical, second run idempotent, retention override,
  mtime fallback, unlink failure reported as `failed` (CLI exit 1), swapped-file
  refusal, JSON/CLI lines, doctor read-only. Against the previous `cleanup.py` 11
  of the 19 fail, so the fixture is sensitive. Two existing tests now use the
  non-strict name `CLAUDE.md.bak.old`.
- `python -m unittest discover -s tests`: 634 tests OK (1 skipped; baseline 615 + 19).
- `python -m compileall -q src tests` exit 0; `ast.parse` with
  `feature_version=(3,9)` over 76 files OK. Real Python 3.9, Linux and macOS were
  not run (local Python 3.13 on Windows).
- Worktree: `templates validate`, `doctor` (0 errors), `doctor --strict` and
  `index --check` exit 0 (`doctor --strict` needed the local ignored `wiki/raw`
  directory that this worktree lacked).
- `git clone --no-local` of the branch (no scratchpad): `templates validate`,
  `doctor`, `doctor --strict`, `index --check` all exit 0.
- Scripted end-to-end in a temporary repository reproducing the reported list
  (23 legacy backups in place and in `wiki/tasks/.backup/`, 3 current-format
  backups with sidecars, `x.BAK`, `x.bak.1`, a strict name without base file):
  `--dry-run` exit 0, `Removed: 0  Would remove: 23  Skipped: 3  Manual review: 3
  Failed: 0`, tree hash identical; real run exit 0, `Removed: 23  Skipped: 3
  Manual review: 3  Failed: 0`; second run `Removed: 0  Skipped: 3  Manual review: 3`.
