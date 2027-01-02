---
id: "TASK-138"
type: task
title: "Name lliki context as the first call in the agent instructions"
status: completed
priority: normal
created: "2026-12-31"
updated: "2027-01-01"
tags: []
base_commit: "8ad67b76a2f1"
completed: "2027-01-01"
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

- `python3 -m unittest discover -s tests -p test_agent_context_contract.py`: passed, 12 tests at `0f8fdba6d05a` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_isolation.py`: passed, 8 tests at `0f8fdba6d05a` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_maintenance_loop.py`: passed, 16 tests at `0f8fdba6d05a` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_onboarding_examples.py`: passed, 11 tests at `0f8fdba6d05a` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_handover_benchmark.py`: passed, 22 tests at `0f8fdba6d05a` (2027-01-01)
- `python3 -m unittest discover -s tests -p test_agent_matrix.py`: passed, 21 tests at `0f8fdba6d05a` (2027-01-01)
- `python -m lliki templates validate`: passed at `0f8fdba6d05a` (2027-01-01)
<!-- lliki:managed:end id=task-checks -->

## Result

The contract, the skill, the six prompts and the minimal example name `lliki context --no-json` as the first and only call to take over work, with the scratchpad and `wiki/wiki-index.md` fallback and the facts the view lists; the focus files and the two routing lists are gone. `wiki/wiki-rules.md` gains one `Finish a task` section that can be read alone, and the contracts name it instead of the whole file. The templates stay within their 1.4.0 bytes (CLAUDE.md 6688 to 6305, AGENTS.md 2613 to 2610, HERMES.md 2576 to 2574, SKILL.md 4362 to 4361); template pack 0.15.0. The examples name `lliki status`, and the maintenance loop names `lliki task append`, `lliki status --fix` and `lliki status --strict --json`, and the contracts say how to switch work and what to do when lliki is older than a command. DEC-084 is in `wiki/decisions.md` (outside the allowed paths), with CHANGELOG and `wiki/docs/BENCHMARKS.md`. The contracts, skill, prompt and `Finish a task` now name `lliki task complete <id> --no-json --not-verified "..."`, so the text prints the evidence, the notes and the reviewer block even with `LLIKI_AGENT=1` (checked also with 1.4.0 at 8c7993e); step 6 gives the block that step 4 printed, and `lliki task summary <id> --since COMMIT` shows what changed since the last review. The review call profile drops `verify status` because the summary lists the checks. `tests/isolation.py` now gives every run its own `LLIKI_HOME`, `HOME`, `XDG_CONFIG_HOME`, `APPDATA` and `LOCALAPPDATA` and clears the caller's `LLIKI_*`; `AGENTS.md` and `HERMES.md` say that plain `lliki context` is JSON when `LLIKI_AGENT=1` and `--no-json` keeps the text view.

Measured with the script of TASK-135, call profile `1.5.0`: normal 2101.0, large 4694.5, stopped 2072.5, linked 2165.0, clone 2076.8, review 2243.0 estimated tokens, every repository below its own 1.4.0 baseline and no fact lost. A take-over needs 4 calls (3 reads and 1 command), 3 after the instructions. With LLIKI_AGENT=1 plain `lliki context` prints JSON, which is larger, so the contracts name `--no-json`.

Tests: `tests/test_agent_context_contract.py` (first call, no focus files, no old command names, stated rules size, byte caps, copies, every command of every contract, skill, prompt and wiki-rules run as written, the Finish section played in order on a real repository, upgrade from 1.3.0 and 1.4.0), the updated benchmark and maintenance-loop tests, and the full suite by module on Python 3.14.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `4392fd2bb727` to `9bfc80c59a44` (11 commits on main or from other branches not counted, `--base COMMIT` counts them)
- Files changed: 39, fingerprint `e18b05751818`
  - `AGENTS.md` @ `ea0c6d676692`
  - `CHANGELOG.md` @ `add74205ab85`
  - `CLAUDE.md` @ `a1ecb74b5ccc`
  - `skills/lliki/SKILL.md` @ `a5d3d5e4bbbe`
  - `src/lliki/integrations/install.py` @ `d84cbc243d4a`
  - `src/lliki/templates/CLAUDE.md` @ `a1ecb74b5ccc`
  - `src/lliki/templates/integrations/claude/SKILL.md` @ `a5d3d5e4bbbe`
  - `src/lliki/templates/integrations/generic/AGENTS.md` @ `830abbd33e4d`
  - `src/lliki/templates/integrations/hermes/HERMES.md` @ `0a2c93c31150`
  - `src/lliki/templates/prompts/complete-task.md` @ `72911c719ea6`
  - `src/lliki/templates/prompts/explore-impact.md` @ `eed951d0559f`
  - `src/lliki/templates/prompts/initialize-project.md` @ `c0b061d4ad40`
  - `src/lliki/templates/prompts/maintenance-loop.md` @ `d3a549db117e`
  - `src/lliki/templates/prompts/migrate-legacy.md` @ `97df4e3cd3bd`
  - `src/lliki/templates/prompts/review-wiki.md` @ `ccd6b726d8cf`
  - `src/lliki/templates/template-pack.json` @ `c8f71ad7df0c`
  - `src/lliki/templates/wiki/wiki-index.md` @ `47fd807f76ab`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `e6ef1f246eaa`
  - `tests/bench_handover.py` @ `29c70defe89b`
  - `tests/isolation.py` @ `adfe1a6a1109`
  - `tests/test_agent_context_contract.py` @ `a598967444ce`
  - `tests/test_handover_benchmark.py` @ `46c2a0ba22fa`
  - `tests/test_isolation.py` @ `ae928a5caa02`
  - `tests/test_maintenance_loop.py` @ `9fbc70aef614`
  - `tests/test_onboarding_examples.py` @ `8b81428603fb`
  - `wiki/docs/AGENT_INTEGRATIONS.md` @ `6d62c701b429`
  - `wiki/docs/BENCHMARKS.md` @ `09b4176a182c`
  - `wiki/docs/INTEGRATIONS.md` @ `562aeb4da02b`
  - `wiki/docs/TASK_CONTINUITY.md` @ `362fea630a61`
  - `wiki/docs/examples/github-actions/lliki-validate.yml` @ `34cb52b691bd`
  - and 9 more (`git diff --stat 4392fd2bb727 9bfc80c59a44`)
- Checks: 7 valid (see Recorded checks)
- Not verified: Windows, macOS, hosted CI; no agent session ran with the new instructions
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

## Prepared words for TASK-141

`lliki task verify run --for N` is not merged yet, so the contracts do not name it.

- Full: "Name the acceptance criterion a check shows: `lliki task verify run <id> --for N --shared -- <command>`. The link is the author's statement, not a review." — 154 characters, 38.5 estimated tokens if added to `CLAUDE.md` (large-handover would be 4732.3, 14.5 above 1.4.0).
- Short: "Criterion link: `lliki task verify run <id> --for N --shared -- <command>` (the author's claim)." — 96 characters, 24.0 estimated tokens, exactly the 24.0 left in large-handover (4717.8).
- In `wiki/wiki-rules.md` `Finish a task` or `skills/lliki/SKILL.md` it costs none of the five take-over numbers, which do not read those files.
