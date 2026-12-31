---
id: "TASK-133"
type: task
title: "Release documentation for 1.4.0"
status: active
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "c0ebbbee6533"
---

# Goal

Make the user documentation right for the 1.4.0 release: minimum version, changelog, skill refresh and shared evidence.

# Scope

`README.md`, `CHANGELOG.md`, `wiki/docs/FIRST_USE.md`, `wiki/docs/INTEGRATIONS.md` and `wiki/docs/COMMANDS.md`. Text only.

# Acceptance Criteria

- The README and the guide name 1.4.0 as the minimum version, and the guide does not confuse a tester whose wheel prints an older number.
- The changelog reads for a user of 1.3.0: behavior and privacy, then new, then fixed. No fact that changes behavior is lost.
- Each statement was checked against the code or by running it.

# Result

- `FIRST_USE.md` gives a test that does not depend on the version text: `lliki task new --help` lists `--start`. The published 1.3.0 does not have it.
- The changelog drops one entry that was not new, `search --scope`, and internal details of the search and note matching. It adds a line on what to run after the upgrade.
- `lliki update` from a real 1.3.0 setup replaced the managed text of the Claude skill and kept the old description; deleting the file and installing again gave the new one.
- A shared evidence link to a file below `wiki/raw/` writes its path into the task file; the file stays ignored by Git.

# Validation

- The commands named in the changelog for private documents, checks, capture, search, context, missing wiki and `check --fix` were run on this branch, in throwaway repositories. The entries on worktrees, handover, `doc-backing-changed` and hooks were kept as written and not run again.
