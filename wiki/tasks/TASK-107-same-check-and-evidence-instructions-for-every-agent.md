---
id: "TASK-107"
type: task
title: "Same check and evidence instructions for every agent"
status: active
priority: normal
created: "2026-12-27"
updated: "2026-12-27"
tags: []
base_commit: "55ab653f0587"
---

# Goal

Every supported coding agent gets the same instructions for recorded checks, the change summary and completion evidence.

# Context

The three agent contracts already carried them. `lliki prompt show maintenance-loop` and `INTEGRATIONS.md`, which describe the same loop for any agent, did not. The README badge that counts agents is replaced by total downloads in the same change.

# Acceptance Criteria

- The maintenance loop is word for word the same in the generic, Claude and Hermes contracts, and names no agent. A test checks it.
- The instruction file each supported agent reads holds the new commands after `lliki init --agent`.
- The prompt and `INTEGRATIONS.md` name the same commands.
- The README shows the all-time download badge.

# Validation

# Result
