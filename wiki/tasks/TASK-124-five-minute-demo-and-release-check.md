---
id: "TASK-124"
type: task
title: "Five-minute demo and release check"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "ad563d5aff09"
---

# Goal

Turn the onboarding example into a walkthrough that people can trust and copy, and check that the package is ready for a release.

# Scope

README first use, the minimal-repo example, `assets/demo.tape`, a first-use guide, command tables, known issues and the PyPI classifier. No change to `src/`, no version bump, no upload.

# Acceptance Criteria

- Install, setup, task, context and the next action for a second agent run as written in clean Bash, with the task ID that was created.
- A test runs the documented commands and compares the shown output.
- The demo script is tested; a missing recording is named.
- The mismatches listed in TASK-112 are fixed, or the reason is given.
- Wheel and sdist build, pass `twine check`, and the wheel works in a fresh environment.
- `tests/bench_cli.py` against `c9f7f4c` with at least 15 repeats, raw values kept here.
- A first-use guide that a newcomer agent can follow alone.
