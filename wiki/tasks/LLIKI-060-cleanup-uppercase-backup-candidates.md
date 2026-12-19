---
id: LLIKI-060
type: task
title: WP01 cleanup identifies uppercase legacy backup candidates
status: planned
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
