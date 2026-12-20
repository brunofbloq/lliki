---
id: LLIKI-076
type: task
title: Final functional test of roadmap features v0.5-v0.9
status: active
priority: high
created: 2026-12-19
updated: 2026-12-19
baseline_commit: 1d435f8
tags: ["functional-test", "v0.5-v0.9", "verification"]
---
# LLIKI-076: Final functional test of roadmap features v0.5-v0.9

## Goal

Exercise the final implementation as a user would in fresh synthetic Git
repositories, record evidence for the nine roadmap use cases and requested
extra checks, and identify any behavior gaps without changing source code.

## Constraints

- Tested commit: `1d435f8` on `feat/optimus-plan`.
- All CLI checks use `python -m lliki`, `PYTHONPATH=<worktree>/src`, and
  synthetic scratch repositories under the system temp directory.
- Do not inspect real agent session contents or change source code.
- Keep the worktree commit limited to task documentation.

## Results

| # | Use case | Verdict | Evidence |
|---|---|---|---|
| 1 | Agent-neutral setup | Pass | `init --default --agent` for `none`, `opencode`, `hermes`, `auto`, `claude`, and `codex` with `--non-interactive`; non-Claude runs produced `AGENTS.md`, no `CLAUDE.md`, and no Claude references. Doctor JSON and integration status expose neutral agent state. Existing-file preservation is covered by the full suite. |
| 2 | Session copy to `wiki/raw/` | Partial | Synthetic `--source` imports for Claude, Codex, OpenCode, Pi, Hermes were SHA-256 identical; repeats reported `identical`; `.git/info/exclude` excludes `/wiki/raw/sessions`; Codex `--last` refused with exit 2. Docs and CLI permit `--last` for Claude only; other agents require `--source` or configured overrides. |
| 3 | Notes | Fail | Inline creation generated Markdown, `created` date, private metadata and local Git exclusion; `--index` produced a notes-index link. But `note -n 'This body differs' --filename chosen-name.md` created `chosen-name.md` with title `This body differs` (first line), contrary to requested filename-stem title precedence when no H1 or explicit title is given. |
| 4 | Tasks | Pass | `task -n` created `TASK-001-smoke-task.md` with priority/status metadata and indexed it. Start, standby, resume with ID, and complete with ID all succeeded. |
| 5 | User templates | Pass | `LLIKI_HOME` was isolated to a temp directory. `templates new task pasted --stdin`, list, set-default, validate, and task creation worked; a manual template file appeared in the same user templates directory; `lliki update` preserved templates. A double-brace placeholder remained literal template text and was not executed; invalid placeholders are validated. |
| 6 | External integration story | Pass | `version --contract --json`, doctor/search/index/context JSON and the extension health example ran against scratch repos. `EXTENSIONS.md` describes ccc/CocoIndex as optional external tooling; core/example ran without invoking third-party integration code. Full contract tests passed. |
| 7 | Task prefix and index | Pass | Five tasks allocated `TASK-001`..`TASK-005`; after deleting `TASK-003`, next was `TASK-006`; `--prefix BUG` allocated `BUG-007`. Counter lived in scratch repo `.git/lliki/task-counter.json`; rebuild reported highest 7. Full suite covers 8 concurrent creations and LLIKI-prefixed IDs. |
| 8 | README integration | Pass | Existing README retained user text; init added links to wiki index, decisions, lessons, docs and tasks. Repeated update reported unchanged; remove restored the original README byte-for-byte. |
| 9 | Leftover backup files | Pass | With user-owned `x.BAK` and `x.bak.1`, cleanup dry-run and cleanup both reported manual review and removed neither. Update and other scratch flows ran without stray temporary backup files; full suite covers owned-backup cleanup behavior. |

## Extra Checks

- Clean clone at `1d435f8`: `python -m lliki doctor --strict` exited 2 with
  4 warnings; `python -m lliki index --check` exited 1 due to the generated
  tasks-index link to absent `wiki/tasks/scratchpad.md`. Refreshing the index
  removed that link and made index check exit 0; strict doctor still exits 2
  for the expected absent-scratchpad warnings. Follow-up:
  [[tasks/LLIKI-092-clean-clone-scratchpad-link]].
- `MANIFEST.in` contains `recursive-include src/lliki/templates *` and
  `include README.md LICENSE CHANGELOG.md`; built sdist `lliki-0.4.1.tar.gz`
  contains neither `EXTENSIONS.md` nor `examples/`.
- DEC-015 is at `wiki/decisions.md:212` (heading); its decision text at line
  218 says a repository with `LLIKI-054` allocates `TASK-055`. No `TASK-077`
  or `TASK-076` text occurs in `wiki/decisions.md`, so the stated discrepancy
  could not be reproduced there.
- `ast.parse(feature_version=(3, 9))` passed for 68 Python files under `src/`
  and `tests/`. `compileall`, `python -m lliki templates validate`, and the
  full unittest suite passed: 523 tests, 1 skipped.
- No ENOSPC occurred. A test counter rebuild was initially invoked from the
  worktree and created a shared Git counter when none existed; that exact
  test-created file was removed, and the counter check was repeated from the
  scratch repo. No shared counter remains.

## Follow-up

- Session `--last` support remains Claude-only; see [[tasks/LLIKI-090-session-last-for-all-agents]].
- Note title resolution does not follow the roadmap's filename-before-first-line
  order; see [[tasks/LLIKI-091-note-filename-title-precedence]].
- Clean-clone task index links to an ignored scratchpad; see
  [[tasks/LLIKI-092-clean-clone-scratchpad-link]].

## Follow-up Resolution

All three follow-ups and the packaging gap are resolved on branch
`fix/functional-followups`: LLIKI-091 (filename-stem title, DEC-037), LLIKI-092
(clean-clone scratchpad link, DEC-038), LLIKI-090 (documented source-only,
DEC-039) and `MANIFEST.in` now includes `EXTENSIONS.md` and `examples/` (sdist
verified). No `TASK-077` text exists in DEC-015 or elsewhere in `wiki/`, so no
DEC-015 change was made.

## Validation

Validated on Windows with Python 3.13 at commit `1d435f8`. No source code was
changed. Commands used included `python -m unittest discover -s tests -v`,
`python -m compileall -q src`, Python 3.9 AST parsing, `python -m build --sdist`,
and the CLI commands summarized above. No ENOSPC or failed writes affected the
final results.
