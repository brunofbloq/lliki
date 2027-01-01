---
id: "TASK-156"
type: task
title: "Release the work of 1.5.0 as 1.4.0"
status: active
priority: normal
created: "2027-01-01"
updated: "2027-01-01"
tags: []
base_commit: "05a145a16759"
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
