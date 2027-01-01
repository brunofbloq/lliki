---
id: "TASK-138"
type: task
title: "Name lliki context as the first call in the agent instructions"
status: active
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "8ad67b76a2f1"
---

# Goal

The agent instructions take over work with one call, and say how to leave work so that another agent can continue.

# Context

- The instructions tell an agent to read the scratchpad, then the task, then more files. After [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] and [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]], `lliki context` gives this in one call.
- `CLAUDE.md` says "Load only the listed focus files"; the generic `AGENTS.md` and `HERMES.md` say "load only relevant focus files". The scratchpad has had no focus list since it was reduced.
- `wiki-rules.md` has 11.7 KB. An agent that finishes a task needs only a small part of it.
- The sources are in `src/lliki/templates/`. This repository has copies: `CLAUDE.md`, `skills/lliki/SKILL.md` and `wiki/wiki-rules.md`. Its own `AGENTS.md` is a short pointer.

# Scope

- `CLAUDE.md`, `AGENTS.md`, `HERMES.md`, the skill copies, the prompts and the example repository name plain `lliki context` as the first and only call to take over work, with a fallback when the CLI is missing.
- They use `lliki task append TASK-... --heading Result --file result.md` and `lliki status --fix` instead of `lliki append` and `lliki index`, and `lliki status` instead of `lliki check`.
- One line gives the rule: `lliki context` once, to take over work; `lliki status` during the work and before finishing; plain `lliki` is for people. No text asks for `context` and `status` one after the other at the start, because `context` already shows the check results.
- They name what the take-over view lists instead of focus files. No large file is named without its size or a smaller command.
- Update the next action and what failed at each milestone. Commit half-finished work with a clear message.
- A short "Finish a task" section in `wiki-rules.md` that can be read alone.
- Review in a new session. Without a second agent, give the user the block that `task complete` prints ([[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]]).

Out of scope: new commands and changed output.

# Acceptance Criteria

- A test finds `lliki context` as the first step of taking over work in each contract, and no contract that names focus files.
- `CLAUDE.md`, `AGENTS.md`, `HERMES.md` and `SKILL.md` each have at most the bytes they had at `8c7993e` (6688, 2613, 2576 and 4362 for the templates).
- No contract, skill, prompt or `wiki-rules.md` names `lliki append`, `lliki index` or `lliki check`, and each command they name runs in a test.
- "Finish a task" is one section, and the contracts name it instead of the whole file.
- The copies in this repository equal their templates, and `lliki update` in a repository made with 1.4.0 brings the new text and keeps text outside the managed sections.
- The script of [[tasks/TASK-135-measure-what-an-agent-needs-to-take-over-work]], with the calls of the new instructions, shows at most 3 calls after the instructions are loaded for a normal handover, a stop before the note and a linked worktree; no more estimated tokens than the 1.4.0 baseline of the same repository, `large-handover` included; and no fact missing that the baseline has.

# Validation

`lliki templates validate`, `lliki check --strict` in a clean clone, `tests/test_agent_matrix.py`, `tests/test_maintenance_loop.py`, `tests/test_onboarding_examples.py`, new tests.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/templates/`, `src/lliki/integrations/install.py`, `skills/lliki/SKILL.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`, `wiki/wiki-rules.md`, `wiki/wiki-index.md`, `tests/`, `wiki/docs/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-136-show-what-is-needed-to-continue-in-plain-lliki-context]] and [[tasks/TASK-137-derive-the-state-of-a-task-from-git-since-its-last]] give the view that the instructions name.
- [[tasks/TASK-139-show-a-reviewer-only-the-work-of-the-task-and-what-no-check]] gives the block for a reviewer.
- [[tasks/TASK-149-fold-index-into-status-and-append-into-doc]] and [[tasks/TASK-150-rename-check-to-status-and-show-the-short-status-in-it]] make the new command forms the documented ones.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_agent_context_contract.py`: passed, 9 tests at `c80c163ec61b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_maintenance_loop.py`: passed, 16 tests at `c80c163ec61b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `c80c163ec61b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 22 tests at `c80c163ec61b` (2027-01-01)
- `python -m lliki templates validate`: passed at `c80c163ec61b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_agent_matrix.py`: passed, 21 tests at `c80c163ec61b` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->
