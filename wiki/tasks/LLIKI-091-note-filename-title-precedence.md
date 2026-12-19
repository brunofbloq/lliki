---
id: LLIKI-091
type: task
title: Use an explicit note filename stem before the body first line for title
status: planned
priority: normal
created: 2026-12-19
updated: 2026-12-19
tags: ["notes", "functional-gap", "v0.6"]
---
# LLIKI-091: Note filename title precedence

## Goal

Make note creation follow the approved title order when an explicit filename
is supplied without an H1 or `--title`.

## Exact Gap

The roadmap specifies explicit filename stem before first non-empty body line.
In a scratch Git repo, `python -m lliki note -n 'This body differs' --filename
chosen-name.md` created `chosen-name.md` with title `This body differs`.

## Acceptance Criteria

- Title precedence is `--title`, first H1, explicit filename stem, first
  non-empty line, generated fallback.
- Preserve body Markdown and do not duplicate an existing H1.
- Continue adding creation date and respecting privacy/index flags.

## Expected Evidence

- CLI fixture with filename differing from body first line yields filename stem
  in front matter and generated H1.
- Fixtures for explicit title, H1, first-line and fallback cases remain correct.
- Scratch-repo checks cover date metadata, Git exclusion and `--index`; focused
  and full unit suites pass.
