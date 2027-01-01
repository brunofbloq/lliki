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

- `python3 -m unittest discover -s tests -p test_agent_context_contract.py`: passed, 12 tests at `a85e18d83b4b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_maintenance_loop.py`: passed, 16 tests at `a85e18d83b4b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `a85e18d83b4b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 22 tests at `a85e18d83b4b` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_agent_matrix.py`: passed, 21 tests at `a85e18d83b4b` (2027-01-01)
- `python -m lliki templates validate`: passed at `a85e18d83b4b` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

## Result

The contract, the skill, the six prompts and the minimal example name `lliki context --no-json` as the first and only call to take over work, with the scratchpad and `wiki/wiki-index.md` fallback and the facts the view lists; the focus files and the two routing lists are gone. `wiki/wiki-rules.md` gains one `Finish a task` section that can be read alone, and the contracts name it instead of the whole file. The templates stay within their 1.4.0 bytes (CLAUDE.md 6688 to 6302, AGENTS.md 2613 to 2611, HERMES.md 2576 to 2575, SKILL.md 4362 to 4360); template pack 0.15.0. The examples name `lliki status`, and the maintenance loop names `lliki task append`, `lliki status --fix` and `lliki status --strict --json`, and the contracts say how to switch work and what to do when lliki is older than a command. DEC-084 is in `wiki/decisions.md` (outside the allowed paths), with CHANGELOG and `wiki/docs/BENCHMARKS.md`.

Measured with the script of TASK-135, call profile `1.5.0`: normal 2100.2, large 4693.8, stopped 2071.8, linked 2164.2, clone 2076.0, review 2195.8 estimated tokens, every repository below its own 1.4.0 baseline and no fact lost. A take-over needs 4 calls (3 reads and 1 command), 3 after the instructions. With LLIKI_AGENT=1 plain `lliki context` prints JSON, which is larger, so the contracts name `--no-json`.

Tests: `tests/test_agent_context_contract.py` (first call, no focus files, no old command names, stated rules size, byte caps, copies, every command of every contract, skill, prompt and wiki-rules run as written, the Finish section played in order on a real repository, upgrade from 1.3.0 and 1.4.0), the updated benchmark and maintenance-loop tests, and the full suite by module on Python 3.14.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `8ad67b76a2f1` to `9a69d54b9abf`
- Files changed: 33, fingerprint `82dab3580ae9`
  - `AGENTS.md` @ `ea0c6d676692`
  - `CHANGELOG.md` @ `0b3d84e416e9`
  - `CLAUDE.md` @ `7e58b06c4910`
  - `skills/lliki/SKILL.md` @ `9e5b2e3fc2d6`
  - `src/lliki/templates/CLAUDE.md` @ `7e58b06c4910`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `9e5b2e3fc2d6`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `f2218c4ef7d3`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `79bb5bd79b66`
  - `src/lliki/templates/prompts/complete-task.md` @ `72911c719ea6`
  - `src/lliki/templates/prompts/explore-impact.md` @ `eed951d0559f`
  - `src/lliki/templates/prompts/initialize-project.md` @ `c0b061d4ad40`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `1ee6b7bd17b0`
  - `src/lliki/templates/prompts/migrate-legacy.md` @ `97df4e3cd3bd`
  - `src/lliki/templates/prompts/review-wiki.md` @ `ccd6b726d8cf`
  - `src/lliki/templates/template-pack.json` @ `c8f71ad7df0c`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `0eea2f287a5c`
  - `tests/bench_handover.py` @ `2c0d15bc79e7`
  - `tests/test_agent_context_contract.py` @ `7c984a599b43`
  - `tests/test_handover_benchmark.py` @ `b739c45b5328`
  - `tests/test_maintenance_loop.py` @ `b34054126d75`
  - `tests/test_onboarding_examples.py` @ `8b81428603fb`
  - `wiki/docs/AGENT_INTEGRATIONS.md` @ `6d62c701b429`
  - `wiki/docs/BENCHMARKS.md` @ `bbecfd71bb5f`
  - `wiki/docs/INTEGRATIONS.md` @ `9475eac046a9`
  - `wiki/docs/TASK_CONTINUITY.md` @ `29f4dff40dd1`
  - `wiki/docs/examples/github-actions/lliki-validate.yml` @ `34cb52b691bd`
  - `wiki/docs/examples/minimal-repo/AGENTS.md` @ `f2218c4ef7d3`
  - `wiki/docs/examples/minimal-repo/README.md` @ `83b89dd7ddbe`
  - `wiki/docs/examples/minimal-repo/wiki/docs/development-workflow.md` @ `94c7af1e1f25`
  - `wiki/docs/examples/minimal-repo/wiki/docs/project-overview.md` @ `5e2a584cf667`
  - and 3 more (`git diff --stat 8ad67b76a2f1 9a69d54b9abf`)
- Checks: 6 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI; no agent session ran with the new instructions; the review-block sentence of TASK-139 is added after its merge
<!-- lliki:managed:end id=task-completion -->

## Removed or shortened sentences

| Removed or shortened in `CLAUDE.md` | Where the rule still stands |
| --- | --- |
| `When resuming active local work:` 6-step list (scratchpad, task, snapshot, focus files) | One `lliki context --no-json` call sentence; snapshot check in "verify the commit it records"; focus files gone (the scratchpad has none); same in `AGENTS.md`, `HERMES.md`, `SKILL.md` and the prompts |
| `For new work, a missing or inactive scratchpad...` 5-step list | `else start from wiki/wiki-index.md and named folder indexes` and `Start or replace it for new work.`; folder-index rule in `wiki-rules.md` Entry Points |
| `Read wiki/wiki-rules.md when maintaining...` and `Detailed ingest... belong in wiki/wiki-rules.md.` | `wiki/wiki-rules.md` (about 14 KB): read only its `Finish a task` section, or the section for the document type, placement or maintenance; the sections remain in `wiki-rules.md` |
| `The scratchpad is local... Parallel tasks...` and `Replace the previous state; do not append a log of steps.` | Compressed into `Active Task Handover`; `Replace the previous state` in `wiki-rules.md` Scratchpad Workflow |
| Long maintenance-loop bullets and `Run non-interactively with...` | Shorter shared loop; full command detail in `skills/lliki/SKILL.md` and `lliki --help`; no-secrets, no-pipe, no-`\|\| true` and verify-status-first rules kept |
| `The final report must identify...` | `The final report names the changed files, validation performed, verified results, omitted checks...` — same list |
| Long `Wiki Updates` bullet list | Compressed paragraph; detailed workflow in `wiki-rules.md` |
