---
id: LLIKI-091
type: task
title: Use an explicit note filename stem before the body first line for title
status: completed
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

## Result

Completed 2026-12-19. `create()` now passes the explicit `--filename` stem (then
the `--file` name) to `resolve_title`, so `note -n 'This body differs'
--filename chosen-name.md` yields title `Chosen name` in front matter and the
generated H1 while the body is preserved once. Order: `--title`, first H1,
front-matter title, filename stem, first line, generated. Amends DEC-017 via
[[decisions#DEC-037: An Explicit `--filename` Stem Is a Title Source (Amends DEC-017)|DEC-037]].

## Validation

New `FilenameTitlePrecedenceTests` in `tests/test_wp03_note_creation.py` cover
each precedence case, no duplicated H1, creation date, private Git exclusion
and `--index` through the CLI in a scratch Git repo. Full suite at completion: 540 tests, OK, 1
skipped (baseline 523); compileall, Python 3.9 AST parse, `templates validate`,
`doctor`/`doctor --strict` and `index --check` all exit 0.
