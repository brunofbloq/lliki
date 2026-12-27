---
id: "TASK-106"
type: task
title: "Completion evidence and one 1.3.0 release"
status: completed
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
base_commit: "f1064ae917d9"
completed: "2026-12-27"
---

# Goal

A finished task shows which commits and files it covers and which checks ran, without the agent writing that by hand.

# Context

DEC-062 records the design. The changes planned as 1.2.1, 1.3.0 and 1.4.0 ship as one release, 1.3.0.

# Acceptance Criteria

- `lliki task complete` writes the commit range, the changed files with Git hashes, the recorded checks and what was not verified.
- A committed, squashed or rebased change keeps its file hashes, and `verify status` names the files that changed since.
- The command of a check recorded without `--shared` never reaches the task file, and no output does.
- Finished tasks cause no `doctor` warning, and a context export shows one line instead of the file list.
- `task complete` warns, and does not refuse, when a validation has no recorded check.
- `CHANGELOG.md` has one 1.3.0 section.

# Implementation

- `src/lliki/core/completion.py`: the block, `evidence capture` and the comparison with the present files.
- `lifecycle.py`, `verify.py`, `evidence.py`, `contextexport.py`, `cli.py`; agent contracts and wiki rules (template pack 0.12.0), `TASK_CONTINUITY.md`, `VERIFY.md`, `COMMANDS.md`, `EXTENSIONS.md`, CHANGELOG.

# Validation

- Full suite on Linux, Python 3.13, in four recorded parts: 58 modules, 1,139 tests pass.
- Python 3.9 on Linux: `test_completion_evidence`, `test_verify`, `test_wp05_lifecycle`, `test_wp05_evidence` and `test_change_summary` pass.
- Used on this repository: evidence written for TASK-103 to TASK-106. That showed that a shared check marked the next one as run with uncommitted changes; fixed.

# Result

Implemented as specified. The block lists all work on the branch since the start commit, so unrelated edits in the same tree appear too.

<!-- lliki:managed:start id=task-checks -->

# Recorded checks

- `python -m unittest discover -s tests -p 'test_[ab]*.py'`: passed, 173 tests at `1fce5d7ee88d` (2026-12-27)
- `python -m unittest discover -s tests -p 'test_[c-i]*.py'`: passed, 231 tests at `1fce5d7ee88d` (2026-12-27)
- `python -m unittest discover -s tests -p 'test_[w-z]*.py'`: passed, 404 tests at `1fce5d7ee88d` (2026-12-27)
- `python -m unittest discover -s tests -p 'test_[j-v]*.py'`: passed, 331 tests at `1fce5d7ee88d` (2026-12-27)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f1064ae917d9` to `1fce5d7ee88d`
- Files changed: 23, fingerprint `027f8e5e75b1`
  - `CHANGELOG.md` @ `62bef07dda8d`
  - `CLAUDE.md` @ `c672a10a6025`
  - `EXTENSIONS.md` @ `281474fb004a`
  - `src/lliki/cli.py` @ `58d7eddd473c`
  - `src/lliki/core/change.py` @ `4252678ac798`
  - `src/lliki/core/completion.py` @ `7c34024a2383`
  - `src/lliki/core/contextexport.py` @ `48c5c1852b79`
  - `src/lliki/core/evidence.py` @ `4487c98e8394`
  - `src/lliki/core/lifecycle.py` @ `13e169e6c365`
  - `src/lliki/core/verify.py` @ `1c7bf9790809`
  - `src/lliki/templates/CLAUDE.md` @ `c672a10a6025`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `8a67e1501aa5`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `dd053db86049`
  - `src/lliki/templates/template-pack.json` @ `6ab1f1091414`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `fad576c189ec`
  - `tests/test_completion_evidence.py` @ `8275b04761ca`
  - `tests/test_verify.py` @ `0fb59ec3858f`
  - `wiki/docs/COMMANDS.md` @ `c7887eb131c8`
  - `wiki/docs/TASK_CONTINUITY.md` @ `479ed05da70f`
  - `wiki/docs/VERIFY.md` @ `2c8a1764dd95`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `8a67e1501aa5`
  - `wiki/docs/examples/minimal-repo/wiki/wiki-rules.md` @ `fad576c189ec`
  - `wiki/wiki-rules.md` @ `fad576c189ec`
- Checks: 4 valid (see Recorded checks)
- Not verified: macOS and Windows (CI runs them after the push); use by agents outside this repository
<!-- lliki:managed:end id=task-completion -->
