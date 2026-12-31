---
id: "TASK-125"
type: task
title: "First-use and handover trial with five agents"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "3627b8f644e8"
completed: "2026-12-31"
---

# Goal

Measure whether five different agents can use lliki from the first-use guide alone, and whether a second agent can continue the work of a first one.

# Scope

A local candidate wheel, five first-use runs and one handover pair with a comparison run without a prepared handover. No product change: the task names one next fix.

# Acceptance Criteria

- Five agent runs attempted with the same frozen guide, prompt, success rule and 15-minute limit; fewer runs or replacements are stated.
- Target: every run succeeds in under 5 minutes without help. A missed target is reported and one next fix is named.
- Success is decided from files and command output, not from the agent's claim.
- Results give successes out of attempts, the median of the successful runs and the duration of each failure.
- At least one real handover between two different agents, judged by the tests of a synthetic repository.
- No account names, private paths, tokens or session ids in the record. Outcomes are marked as pending confirmation.

# Result

Status of all outcomes: **pending confirmation by the maintainer.**

- First use: **5 of 5 runs succeeded**, each in under 5 minutes and without help. Median agent time of the successful runs: **19.0 s** (9.5 to 35.2 s). No failed run, so there is no failure duration to report. No timeout, no question, no second attempt.
- Handover: one real handover, Claude Code to Codex, succeeded. The same work without a prepared handover succeeded too.
- Next fix: create and start a task in one command (see "One next fix").

Five runs are a usability check, not proof: five out of five also fits a true success rate of about 50%. The trial shows what agents did with the guide, not that people find it easy. Agent, model and skills change together, so no difference is credited to one of them.

## Setup

- Candidate: a **local wheel** built from commit `3627b8f`, not a PyPI release. It prints `1.3.0` like the public release. SHA-256 `add200a51bee7487e39371f9a58416a7f14c3674d0240031311e5df3edc6ea23`. After every run, each installed lliki file was compared byte by byte with this wheel.
- Linux, Python 3.14.10, Git 2.56.1, Bash 5.3, 2026-12-31. Runs one after another, one attempt each, 15-minute limit.
- Frozen with hashes before the first run and unchanged after the last: the guide (`wiki/docs/FIRST_USE.md` of that commit), the prompt, the success rule, the scorer and the harness. The scorer was tested first: a correct walkthrough passed, a wrong scratchpad and a changed install failed.
- Success needed all of: the installed files match the wheel; an active task with the title of the guide; the scratchpad names that task and the next action of the guide; the saved context has both; the harness gets both again from a copy of the project; the time limit is met.
- The prompt added three things to the guide: the path of the wheel, "save the output of step 5 as `context.md`", and "do not delete the folder".
- Each agent ran in a new folder outside every repository with a new `LLIKI_HOME`. A `bubblewrap` sandbox made all other files read-only, except the state folder of that agent, and hid lliki checkouts and earlier agent sessions and memory. Codex also kept its own `workspace-write` sandbox. The other four ran with their auto-approve option, inside the sandbox.

## Agents

| Agent | Version | Model reported by the CLI | Effort | User-level skills |
| --- | --- | --- | --- | --- |
| Claude Code | 2.1.358 | `claude-opus-5-6` | medium | about 50 with the bundled ones; MCP servers off |
| Codex | 0.180.0 | `gpt-6.3-astra` | not recorded | desktop, design and document skills |
| OpenCode | 2.6.7 | Qwen3.8 Flash (its own answer in the sign-in check) | `low` is its saved setting | not shown by the CLI |
| GitHub Copilot | 1.0.129 | `mai-code-2-flash`, chosen by its `auto` setting | medium | 12 |
| Kilo Code | 7.11.3 | `nvidia/nemotron-3.5-super-vl:free` | not recorded | not shown by the CLI |

- No agent had a skill or a global instruction on how to use lliki. One Claude Code skill, for logo animations, names lliki as an example; it was listed, not used.
- **Hermes was planned and replaced**: it starts, but no provider is configured. Kilo Code took its place with its default free model, without an account. It is related to OpenCode, so the five are less diverse than planned.
- Agy, Pi, Kimi and Crush were not signed in. Qwen Code and Amp failed to start in the sandbox and were not examined further.
- In the sign-in check, Copilot failed at first because the sandbox hid the keyring, and Kilo Code because the home folder was read-only. Both were faults of the harness, corrected before the freeze.

## First-use runs

Agent time runs from the creation of the install folder to the saved context. Process time includes reading the guide and writing the report.

| Agent | Success | Agent time | Process time | Shell commands | Non-zero exits | Refused by its own guard |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Code | yes | 14.5 s | 33.0 s | 7 | 0 | 0 |
| Codex | yes | 9.5 s | 32.2 s | 4 | 0 | 0 |
| OpenCode | yes | 19.0 s | 110.0 s | 10 | 1 | 0 |
| GitHub Copilot | yes | 35.2 s | 79.5 s | 23 | 3 | 3 |
| Kilo Code | yes | 23.5 s | 59.7 s | 12 | 2 | 0 |

Download time was zero: the wheel is a local file without dependencies and installs in about 0.6 s, also without a network. An installation from PyPI was not measured. For Copilot, its first install attempt, which its own guard refused, came about 8 s before the measured start.

What went wrong inside the successful runs:

- **Copilot, step 3:** it copied the `sed` expression without the backslashes. The task was created, the ID was lost, and the second try created TASK-002. The run left an orphan TASK-001 with the same title.
- **Copilot, not the guide:** its guard refused three long combined commands, and it twice typed the variable `LLIKI_NO_UPDATE_CHECK` with a wrong letter.
- **Kilo Code, step 2:** it left out the activation line that the guide's table gives for a new shell, got `lliki: command not found`, then created a nested `project/project` folder and repaired it.
- **OpenCode:** the non-zero exit was an extra test of its own, `--format text`, after step 5.
- **Version note:** Claude Code, Codex, OpenCode and Kilo Code all remarked that the guide says 1.3.0 leaves out the next action, while this wheel says 1.3.0 and shows it. The version number of the candidate causes this. It goes away when the release gets its own number; check the note then.

## Handover

A synthetic repository with 7 tests and a task of three steps, one commit each. Agent A, Claude Code, finished step 1, left step 2 half done and uncommitted, and wrote the scratchpad. Agent B, Codex with `gpt-6.3-astra`, had only the folder. For the comparison, a second new B with the same prompt got a copy in which only the scratchpad was put back to its text from before A.

| | With A's scratchpad | Without |
| --- | --- | --- |
| All 7 unchanged tests pass, steps 2 and 3 committed, tree clean | yes | yes |
| Checked the Git state before the first edit | yes | yes |
| Named the right next action before the first edit | yes | yes |
| Repeated step 1 | no | no |
| Human corrections | 0 | 0 |
| Process time | 29.0 s | 39.2 s |
| Next-action line, counted from the first output | 10.9 s | 14.8 s |
| Shell commands (non-zero exits) | 6 (0) | 9 (1) |
| Reported tokens: input, of which cached / output | 111,429, 102,423 / 802 | 161,304, 151,982 / 1,023 |
| Scratchpad read | 1,408 bytes | 438 bytes |
| Output of `lliki context` read | 0 bytes | 0 bytes |

- Agent A ran for 28.3 s and followed the frozen rule for a valid handover.
- **Neither B ran `lliki context`.** Both read `AGENTS.md`, the scratchpad and the task file directly. So this shows the scratchpad and the wiki files at work, not the context command.
- Fault of the fixture, found by A and left in place because everything was frozen: `tests/` had no `__init__.py`, so the acceptance command found 0 tests. A's scratchpad said so. The B without it found out by running the tests. Both added the file.
- This is one pair on a small task that Git alone explains well. It is an example, not evidence of savings.

## One next fix

**Let one command create and start a task**, for example `lliki task -n "Title" --start`, and use it in step 3 of the guide. Today `task start` needs the ID, and the guide gets it with `sed` from JSON. This was the only step of the guide whose failure left wrong data behind, and a repeated attempt creates a duplicate without a warning. Not implemented here: this task changes no product code.

# Validation

- The scorer read the files of all five runs; the frozen hashes were checked again after the last run.
- Both handover results were judged by the harness with the unchanged tests, the Git log and `git status`.
- Every test module as its own process with no `LLIKI_*` variable set: 66 modules, 1328 tests, 4 skipped, no failure on Python 3.14.10 and on 3.9. `compileall` and `templates validate` pass.
- No product file changed: the diff is this task and the generated tasks index.
- Transcripts, prompts, harness and hashes are kept outside the repository and are not published.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m lliki templates validate`: passed at `af804a0cb75e` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_first_use_guide.py`: passed, 9 tests at `af804a0cb75e` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `3627b8f644e8` to `af804a0cb75e`
- Files changed: 0
- Checks: 2 valid (see Recorded checks)
- Not verified: The maintainer's confirmation of the outcomes, installation from PyPI, PowerShell, Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
