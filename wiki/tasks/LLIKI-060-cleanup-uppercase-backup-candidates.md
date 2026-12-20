---
id: LLIKI-060
type: task
title: WP01 cleanup identifies uppercase legacy backup candidates
status: completed
priority: high
created: 2026-12-19
updated: 2026-12-19
tags: ["filesystem", "cleanup", "wp01"]
---
# LLIKI-060: WP01 cleanup identifies uppercase legacy backup candidates

## Goal

Make cleanup report likely uppercase `.BAK` leftovers for manual review while
preserving files unless Lliki ownership and safe removal are established.

## Background

Roadmap F09 explicitly includes cleanup of `.BAK`, `.bak.*`, and temporary
files, while also prohibiting deletion of unrelated user files. Current cleanup
recognizes lowercase names matching `.bak.` only. The regression fixture
creates `notes.BAK` and verifies it survives, but does not verify that cleanup
reports it. This is a confirmed classification gap, not authorization to delete
unknown files.

## Scope

- Extend conservative cleanup classification to recognize uppercase `.BAK`
  candidates in the directories Lliki scans.
- Keep unowned candidates for manual review; do not delete by suffix alone.
- Add regression coverage for dry-run reporting and preservation of candidate
  bytes.
- Update relevant cleanup documentation if behavior changes.

## Acceptance Criteria

- `lliki cleanup --dry-run` identifies uppercase `.BAK` candidates and explains
  that ownership cannot be proven.
- Cleanup does not delete an unowned `.BAK` candidate, even after the retention
  period.
- Repeated dry runs are side-effect-free and deterministic for an unchanged
  repository.
- Tests distinguish uppercase candidates from unrelated files and verify that
  original bytes remain unchanged.

## Expected Evidence

- Focused unittest coverage for uppercase `.BAK` classification and preservation.
- `python -m unittest discover -s tests -v` passes.
- Scratch-repository `lliki cleanup --dry-run --json` output reports the
  candidate while leaving it byte-identical.

## Exact Gap Found

`src/lliki/core/cleanup.py` uses case-sensitive `_LEGACY_BACKUP = re.compile(r"\.bak\.")` and only scans names matching that pattern. Consequently `notes.BAK` in
`tests/test_filesystem_reliability.py` is preserved but omitted from cleanup's
manual-review report, although F09 specifically names `.BAK` leftovers.

## Result

`_LEGACY_BACKUP` in `src/lliki/core/cleanup.py` is now case-insensitive and
matches `.bak` followed by `.` or end of name, so `notes.BAK`, `a.md.BAK.1` and
`b.Bak` are reported as `legacy-backup` / `manual-review` ("ownership cannot be
proven"). Nothing without a valid ownership sidecar is ever removed. Lowercase
`x.bak` is now reported for review as well (same class of leftover). Unrelated
names such as `bakery.md`, `*.orig`, `fake.tmp` are not reported.

## Validation

- New `test_uppercase_bak_candidates_are_reported_and_preserved` (dry-run twice
  deterministic, real run past retention removes nothing, bytes unchanged, CLI
  `--dry-run --json` lists the candidate); existing legacy-file test adjusted.
- `python -m unittest discover -s tests`: 229 tests OK (1 skipped).
- `python -m compileall -q src` OK; `lliki templates validate`: pack valid.
- Scratch git repo: `lliki cleanup --dry-run --json` reported `notes.BAK` as
  manual-review, output identical across two runs, file content unchanged.
- Not run: other OS/Python versions (only local Python 3.13 on Windows).

