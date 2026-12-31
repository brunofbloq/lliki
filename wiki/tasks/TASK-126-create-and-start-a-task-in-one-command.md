---
id: "TASK-126"
type: task
title: "Create and start a task in one command"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "42df3af63b5f"
completed: "2026-12-31"
---

# Goal

Start a newly created task without extracting an ID (TASK-125).

# Acceptance Criteria

Both creation forms reuse start checks before writing, explain recovery on late failure and support JSON and dry runs. The first-use walkthrough works from a wheel.

# Validation

Python 3.14 ran 1335 tests across 66 modules with 4 skips. Python 3.9 ran 142 tests across 8 affected modules with 2 skips. Both passed. A local wheel completed all five steps with a fresh Bash shell per block. The skill copies match.

# Result

Both task creation forms accept --start. The lifecycle preview checks the rendered task before creation. A later start failure gives the existing ID and retry command. The first-use guide, demo and skills use one command.

<!-- lliki:managed:start id=task-checks -->

# Recorded checks

- `python3 -m lliki templates validate`: passed at `42df3af63b5f` with uncommitted changes (2026-12-31)
- `python3 -m compileall -q src tests`: passed at `42df3af63b5f` with uncommitted changes (2026-12-31)
- `python3 -m unittest tests.test_wp03_task_creation tests.test_first_use_guide`: passed, 35 tests at `e6bdddcfd374` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `42df3af63b5f` to `e6bdddcfd374`
- Files changed: 14, fingerprint `af870513d9bc`
  - `CHANGELOG.md` @ `3645ec4b59ee`
  - `README.md` @ `a2494fc79fa1`
  - `assets/demo.tape` @ `d414265d7f1c`
  - `skills/lliki/SKILL.md` @ `c6d49eb8743f`
  - `src/lliki/cli.py` @ `4bf4a9f30540`
  - `src/lliki/core/creation.py` @ `fe9b2132e2f2`
  - `src/lliki/core/lifecycle.py` @ `ed3898d4aa35`
  - `src/lliki/core/tasks.py` @ `fe9c77d30e4d`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `c6d49eb8743f`
  - `tests/test_first_use_guide.py` @ `a981ab2451ac`
  - `tests/test_wp03_task_creation.py` @ `062c0a616206`
  - `wiki/docs/COMMANDS.md` @ `5e3e6bdd627b`
  - `wiki/docs/FIRST_USE.md` @ `f530ab9473b7`
  - `wiki/docs/lliki-demo-cheatsheet.md` @ `7cf8b19bff26`
- Checks: 3 valid (see Recorded checks)
- Not verified: PowerShell, Windows, macOS, hosted CI and PyPI installation.
<!-- lliki:managed:end id=task-completion -->
