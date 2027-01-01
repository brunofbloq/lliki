---
id: "TASK-156"
type: task
title: "Release the work of 1.5.0 as 1.4.0"
status: completed
priority: normal
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "05a145a16759"
completed: "2027-01-01"
---

# Goal

One release, 1.4.0, holds the earlier 1.4.0 state on main and the work planned as 1.5.0, and its texts are right for someone who comes from 1.3.0.

# Scope

Names in comments, one message, tests, maintained documents, changelog and known issues. Not the version number, a tag or a release, and no change of behaviour.

# Acceptance Criteria

- No maintained text uses "1.5.0" for the coming release, and "1.4.0" means only the release; an older state is called a development state.
- `src` differs from `dbb92d5` only in comments and texts.
- The unreleased part of the changelog is written from 1.3.0, and its statements about faults were tried on 1.3.0 and here.
- Documents say for which instruction file a take-over needs no more tokens than with 1.3.0.
- The full suite passes on Python 3.14 and 3.9, and repositories of 1.3.0 and of `46a870f` can be updated.

# Validation

Full suite, strict check in a clean clone, both upgrades, package build, and the commands of README and the first-use guide.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_ux1_version.py`: passed, 18 tests at `eca8fa48c6b9` (2027-01-01) in `.`, id bb4a098c
- `python3 -m unittest discover -s tests -p test_agent_context_contract.py`: passed, 19 tests at `eca8fa48c6b9` (2027-01-01) in `.`, id 70a83c09
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 22 tests at `eca8fa48c6b9` (2027-01-01) in `.`, id 786ac2bb
<!-- lliki:managed:end id=task-checks -->

## Result

The branch `release/1.4.0` holds `dbb92d5` and main (`46a870f`), merged without a conflict and without a difference in content, and has the version 1.4.0.

- `src` differs from `dbb92d5` in six files, only in comments and three texts: the label of a worktree "recorded before the release of 1.4.0", docstrings, and an internal word in the identity of older results that is neither printed nor stored. The syntax trees without comments and texts are equal.
- The unreleased part of the changelog is written from 1.3.0. Faults were tried on 1.3.0, on `46a870f` and here; nearly all of them were in 1.3.0 already, so they stay listed. KI-012, KI-013, KI-014 and KI-016 are new since 1.3.0, the other known issues were there before.
- Found on the way: a failed shared line of 1.3.0 stays when its check passes, and has to be deleted by hand. It is in the changelog now.
- A take-over needs 32 to 90 estimated tokens less than with 1.3.0 for agents that read `CLAUDE.md`, and about the same to 57 more for those that read `AGENTS.md` or `HERMES.md`. `wiki/docs/BENCHMARKS.md` says so.
- Full suite at `eca8fa4`, 91 modules, 2014 tests, 4 skipped: Python 3.14, 3.9, and 3.14 with the agent variables. One test failed in all three because the temporary folder of the run had the word "hidden" in its name, which the test looks for; with another folder name its module passed in all three.
- `lliki update` from 1.3.0 and from `46a870f`: no error, recorded checks, captures, handover and own text kept, a second update changes nothing. Package build and `twine check` pass, and the installed wheel reports 1.4.0.
- The tag commit still has to date the heading `## Unreleased` in `CHANGELOG.md`.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `05a145a16759` to `eca8fa48c6b9`
- Files changed: 23, fingerprint `234d5ef832fd`
  - `CHANGELOG.md` @ `33cc0dba5542`
  - `EXTENSIONS.md` @ `8a94a3e3e28e`
  - `pyproject.toml` @ `c4550e36dd13`
  - `src/lliki/cli.py` @ `5d1db989ea86`
  - `src/lliki/core/capture.py` @ `a4a1e983b60e`
  - `src/lliki/core/contextexport.py` @ `65bd1e895400`
  - `src/lliki/core/doctor.py` @ `8a524aef74ae`
  - `src/lliki/core/lifecycle.py` @ `a1b6c132e284`
  - `src/lliki/core/verify.py` @ `6b9e989b7b0a`
  - `tests/bench_handover.py` @ `84338d9710a0`
  - `tests/test_agent_context_contract.py` @ `76a83f5959e1`
  - `tests/test_checkpoint.py` @ `45bbefa6fe40`
  - `tests/test_criteria_links.py` @ `6b48f82e4ac0`
  - `tests/test_damaged_check_records.py` @ `eca7092e7a8f`
  - `tests/test_handover_benchmark.py` @ `91334d9f34dc`
  - `tests/test_histories.py` @ `37f413eefc7a`
  - `tests/test_meeting_points.py` @ `2217d3de2f50`
  - `tests/test_skip_warning.py` @ `887325ab38de`
  - `wiki/docs/BENCHMARKS.md` @ `1f8180995d39`
  - `wiki/docs/CAPTURE.md` @ `5576aaf297ec`
  - `wiki/docs/COMMANDS.md` @ `ac5dd74dc5cf`
  - `wiki/docs/TASK_CONTINUITY.md` @ `9db441206639`
  - `wiki/docs/VERIFY.md` @ `d67f431d0b63`
- Checks: 3 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; the PowerShell examples; a run with a real agent.
<!-- lliki:managed:end id=task-completion -->
