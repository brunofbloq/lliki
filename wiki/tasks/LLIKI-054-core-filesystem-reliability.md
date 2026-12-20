---
id: LLIKI-054
type: task
title: WP01 - Core Filesystem Reliability
status: completed
priority: high
created: 2026-12-18
updated: 2026-12-18
baseline_commit: e08244b30a2f2a9c1183946975d6ed95c326fd1f
tags: ["filesystem", "reliability"]
---
# LLIKI-054: WP01 - Core Filesystem Reliability

## Goal

Harden Lliki core filesystem reliability and add the required new cleanup CLI
with seven-day default retention as specified by the user.

Implementation complete; acceptance pending platform verification.

## Background

Confirmed source risks from a read-only audit (not claimed comprehensive):

- `core/patching.py`: timestamp backups and fixed `.lliki.tmp`.
- `core/documents.py`: existence check races, including task ID
  read-modify-write.
- `core/migration.py`: deletes source on backup-name collision.
- `core/bootstrap.py`: init dry-run creates root.

Baseline verified: package v0.4.1 (`pyproject.toml:7`), HEAD
`e08244b30a2f2a9c1183946975d6ed95c326fd1f`, `python -m pytest -q` exited 0
with 51 passed.

## Scope

WP01 scope:

- Harden shared filesystem operations and exclusive document creation.
- Add path containment / symlink protections for managed destinations and
  template-pack paths, preserving explicit external sources.
- Add a reusable bounded cross-platform lock only where necessary.
- Use metadata-backed owned backup/temporary state and conservative
  cleanup/doctor behavior.
- Make dry-runs side-effect-free.
- Preserve migration collisions.
- Include the required new cleanup CLI with seven-day default retention as
  specified by the user.
- Add regression tests and docs.

## Plan

1. Harden shared filesystem operations and exclusive document creation.
2. Add path containment / symlink protections for managed destinations and
   template-pack paths, preserving explicit external sources.
3. Add a reusable bounded cross-platform lock only where necessary.
4. Use metadata-backed owned backup/temporary state and conservative
   cleanup/doctor behavior.
5. Make dry-runs side-effect-free.
6. Preserve migration collisions.
7. Add regression tests and docs.

## Acceptance Criteria

Pending / not verified:

- Shared filesystem operations and exclusive document creation are hardened.
- Managed destinations and template-pack paths have containment / symlink
  protections while explicit external sources are preserved.
- Any lock is reusable, bounded, cross-platform, and used only where necessary.
- Backup/temporary state is metadata-backed and owned; cleanup and doctor
  behavior is conservative.
- Dry-runs are side-effect-free and migration collision preservation is
  implemented.
- The new cleanup CLI exists with seven-day default retention as specified by
  the user.
- Regression tests and docs are added and validation passes.

## Validation

- Baseline: verified — package v0.4.1 (`pyproject.toml:7`), HEAD
  `e08244b30a2f2a9c1183946975d6ed95c326fd1f`; `python -m pytest -q` exited 0
  with 51 passed.
- Final Windows checks (all exited 0): `python -m unittest discover -s tests -v`
  ran 111 tests, OK with one POSIX-only skip (`test_replace_preserves_permissions`);
  `python -m compileall -q src`, `python -m lliki templates validate` (Template
  pack is valid), and `git diff --check` passed.
- `python -m lliki cleanup --dry-run --json` exited 0: 0 removed, 0 would
  remove, 23 legacy backups without ownership metadata retained for manual review.
- Read-only `python -m lliki doctor --json` exited 0: 0 errors, 25 warnings
  (the 23 backups, pre-existing stale exploratory index and orphan roadmap).
- Pending: `.github/workflows/ci.yml:11-12` matrix (Ubuntu, macOS, Windows;
  Python 3.9, 3.11, 3.13) has not run for this diff. Local interpreters are
  3.11–3.13; Python 3.9 and POSIX (Linux/macOS) were not tested locally.
- Audit coverage: read-only audit confirmed the risks above; not claimed
  comprehensive.
- Independent verification: WP01 was verified by a separate verifier: the
  snapshot was hash-identical, 228 tests passed at the time, and the cleanup,
  doctor, atomic-write, containment, interrupted-write and Windows exercises
  passed. One gap (uppercase `.BAK` reporting) was fixed by LLIKI-060
  (commit `daedbdb`). Not run: real Python 3.9, Linux and macOS.

## Result

WP01 is closed on the independent local verification below; the CI matrix result is still outstanding. New `core/fsutil.py` provides
unique same-directory atomic writes, exclusive creation, bounded owner-aware
locks and path/symlink guards. Task and document allocation no longer overwrite
existing files; task ID handling, migration collision preservation, dry-run
side effects and template export safety were addressed.

New `core/backups.py` and `core/cleanup.py` support metadata-backed backups
and seven-day default retention. `cli.py` exposes `cleanup --dry-run`,
`--backups`, `--temporary`, `--retention-days` and `--json`. Doctor reports
artifact issues. Regression coverage: `tests/test_filesystem_reliability.py`.

Atomicity covers individual files only, not power failure or multi-file
transactions. Locks are cooperative; conservative PID recovery can retain a
lock after PID reuse. Windows junction detection is limited before Python 3.12.
Legacy backups require manual review.
