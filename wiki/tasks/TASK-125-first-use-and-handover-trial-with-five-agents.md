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

Status of all outcomes: **confirmed by the maintainer on 2026-12-31.**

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
- Each agent ran in a new folder outside every repository with a new `LLIKI_HOME`. Codex also kept its own `workspace-write` sandbox. The other four ran with their auto-approve option.
- What the `bubblewrap` sandbox enforced:
  - Writes: files outside the run folder were read-only, except the state folder of that agent and temporary folders. For Kilo Code the home folder was a layer whose changes were discarded.
  - Hidden: the lliki checkouts, and the session and memory folders of Claude Code and Codex and the session folder of Copilot, which were replaced by empty ones.
  - **Not enforced:** OpenCode kept its existing state, and Kilo Code could read the existing home folder, including its own state, through the layer. So earlier sessions or memory were not provably out of reach for these two. Their transcripts show no sign of use.
  - **Not blocked:** reading other files, and network access. Copilot could also reach the keyring service, which it needs for its sign-in.

## Agents

| Agent | Version | Model | Effort | User-level skills |
| --- | --- | --- | --- | --- |
| Claude Code | 2.1.358 | `claude-opus-5-6` | medium [1] | about 50 with the bundled ones; MCP servers off |
| Codex | 0.180.0 [1] | `gpt-6.3-astra` [1] | not set in its session log [1], so unknown | desktop, design and document skills [1] |
| OpenCode | 2.6.7 [2] | Qwen3.8 Flash [3] | `low` [4], not confirmed for the run | unknown |
| GitHub Copilot | 1.0.129 | `mai-code-2-flash`, chosen by its `auto` setting | medium | 12 |
| Kilo Code | 7.11.3 [2] | `nvidia/nemotron-3.5-super-vl:free` | unknown | unknown |

Values without a mark are in the transcript of the run. The transcript does not show the others:

- [1] from the session log that the agent wrote during the run;
- [2] from the `--version` command, before the runs;
- [3] the agent's own answer in the sign-in check, before the runs;
- [4] from the agent's saved settings for this model, read after the runs.

- A search of the user-level skill and instruction folders found nothing on how to use lliki. One Claude Code skill, for logo animations, names lliki as an example; it was listed, not used.
- **Hermes was planned and replaced**: it starts, but no provider is configured. Kilo Code took its place with its default free model, without an account. It is related to OpenCode, so the five are less diverse than planned.
- Agy, Pi, Kimi and Crush were not signed in. Qwen Code and Amp failed to start in the sandbox and were not examined further.
- In the sign-in check, Copilot failed at first because the sandbox hid the keyring, and Kilo Code because the home folder was read-only. Both were faults of the harness, corrected before the freeze.

## First-use runs

Agent time runs from the creation of the install folder to the saved context. Process time includes reading the guide and writing the report.

| Agent | Success | Agent time | Process time | Shell calls | Non-zero exits | Hidden failures | Refused by its own guard |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Code | yes | 14.5 s | 33.0 s | 7 | 0 | 1 | 0 |
| Codex | yes | 9.5 s | 32.2 s | 4 | 0 | 0 | 0 |
| OpenCode | yes | 19.0 s | 110.0 s | 10 | 0 | 1 | 0 |
| GitHub Copilot | yes | 35.2 s | 79.5 s | 23 | 3 | 0 | 3 |
| Kilo Code | yes | 23.5 s | 59.7 s | 12 | 2 | 0 | 0 |

Both tables count in the same way. A shell call is one command line that the agent sent, often with several commands in it. "Non-zero exits" are calls whose shell returned an error. "Hidden failures" are single commands that failed inside a call whose shell returned 0. They are counted from the visible output, so a silent one could be missing. A search without a match is not a failure. Refused calls never ran; they are part of the shell calls, but not of the exits or failures. So 20 of the 23 calls of Copilot ran.

Download time was zero: the wheel is a local file without dependencies and installs in about 0.6 s, also without a network. An installation from PyPI was not measured. For Copilot, its first install attempt, which its own guard refused, came about 8 s before the measured start.

What went wrong inside the successful runs:

- **Copilot, step 3:** it copied the `sed` expression without the backslashes. The task was created, the ID was lost, and the second try created TASK-002. The run left an orphan TASK-001 with the same title.
- **Copilot, not the guide:** its guard refused three long combined commands, and it twice typed the variable `LLIKI_NO_UPDATE_CHECK` with a wrong letter.
- **Kilo Code, step 2:** it left out the activation line that the guide's table gives for a new shell, got `lliki: command not found`, then created a nested `project/project` folder. Its first repair failed because `project` already existed; the second worked.
- **OpenCode, not the guide:** its hidden failure was an extra test of its own after step 5, `lliki context --format text`, which exits with 2.
- **Claude Code, not the guide:** its hidden failure was its own time calculation with `bc`, which is not installed.
- **Version note:** Claude Code, Codex, OpenCode and Kilo Code all remarked that the guide says 1.3.0 leaves out the next action, while this wheel says 1.3.0 and shows it. The version number of the candidate causes this. It goes away when the release gets its own number; check the note then.

## Handover

A synthetic repository with 7 tests and a task of three steps, one commit each. Agent A, Claude Code, finished step 1, left step 2 half done and uncommitted, and wrote the scratchpad. Agent B, Codex with `gpt-6.3-astra`, got the folder but not A's conversation. For the comparison, a second new B with the same prompt got a copy in which only the scratchpad was put back to its text from before A.

| | With A's scratchpad | Without |
| --- | --- | --- |
| All 7 unchanged tests pass, steps 2 and 3 committed, tree clean | yes | yes |
| Checked the Git state before the first edit | yes | yes |
| Named the right next action before the first edit | yes | yes |
| Repeated step 1 | no | no |
| Human corrections | 0 | 0 |
| Process time | 29.0 s | 39.2 s |
| Next-action line, counted from the first output | 10.9 s | 14.8 s |
| Shell calls | 6 | 9 |
| Non-zero exits | 0 | 1 |
| Hidden failures | 2 | 2 |
| Reported tokens: input, of which cached / output | 111,429, 102,423 / 802 | 161,304, 151,982 / 1,023 |
| Scratchpad read | 1,408 bytes | 438 bytes |
| Output of `lliki context` read | 0 bytes | 0 bytes |

- Agent A ran for 28.3 s and followed the frozen rule for a valid handover.
- **Neither B ran `lliki context`.** Both read `AGENTS.md`, the scratchpad and the task file directly. So this shows the scratchpad and the wiki files at work, not the context command.
- Fault of the fixture, found by A and left in place because everything was frozen: `tests/` had no `__init__.py`, so the acceptance command found 0 tests. A's scratchpad said so. Both B runs also ran it and got 0 tests, which exits with 5: with the scratchpad inside a combined call that returned 0, without it as the last command of a call, so that call returned 5. Both added the file.
- The other hidden failures: in both runs `lliki check --strict` reported the three expected `needs-context` warnings, which exits with 2, but a pipe hid that. Without the scratchpad, one `git add` was also refused, because its pattern matched the ignored scratchpad; the next call made the commit.
- This is one pair on a small task that Git alone explains well. It is an example, not evidence of savings.

## One next fix

**Let one command create and start a task**, for example `lliki task -n "Title" --start`, and use it in step 3 of the guide. Today `task start` needs the ID, and the guide gets it with `sed` from JSON. This was the only step of the guide whose failure left wrong data behind, and a repeated attempt creates a duplicate without a warning. Not implemented here: this task changes no product code.

## Recheck after the guide changed

Status of both outcomes: **confirmed by the maintainer on 2026-12-31.** These two runs are not part of the five results, the median or the tables of the first trial.

The next fix named above was made in TASK-126, so step 3 of the guide is now one command, `lliki task -n "Add a farewell function" --start`. GitHub Copilot 1.0.129 and OpenCode 2.6.7 followed the changed guide on 2026-12-31, one attempt each, one after another. The prompt, success rule, scorer and sandbox were byte-identical to the first trial. New were the guide of commit `489f336` and a local wheel built from it (SHA-256 `9fe657d71a5967ab879c2fe2a321b775edfc7282cbd572eedcc3eb9fbeed5a61`, not a PyPI release). All were frozen with hashes before the first run and unchanged after the last.

| Agent | Success | Agent time | Process time | Shell calls | Non-zero exits | Hidden failures | Refused by its own guard | Duplicate task |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GitHub Copilot | yes | 23.5 s | 82.6 s | 18, of which 15 ran | 0 | 0 | 3 | no |
| OpenCode | yes | 54.0 s | 128.4 s | 12 | 0 | 0 | 0 | no |

- **Step 3 worked at the first attempt in both runs**, exactly as the guide writes it, and each project has one task.
- Copilot's guard again refused three combined commands with `mkdir` and `cd`; it split them and went on. This is not caused by the guide. The first refused install attempt came before the measured start.
- OpenCode had the right context about 23 s before it saved `context.md`. In between it repeated step 5 and ran checks of its own, which its agent time includes.
- OpenCode again remarked that the note about 1.3.0 does not fit this wheel, which still prints `1.3.0`. Check the note after the version change.
- Two runs show that the new step can work, not that the error cannot happen again. The times are single values; do not read a gain or a loss from them.

# Validation

- The scorer read the files of all five runs; the frozen hashes were checked again after the last run.
- The calls and failures were recounted from the transcripts after the review, with one definition for both tables. No agent was run again.
- Both handover results were judged by the harness with the unchanged tests, the Git log and `git status`.
- Every test module as its own process with no `LLIKI_*` variable set: 66 modules, 1328 tests, 4 skipped, no failure on Python 3.14.10 and on 3.9. `compileall` and `templates validate` pass.
- No product file changed: the diff is this task and the generated tasks index.
- Transcripts, prompts, harness and hashes are kept outside the repository and are not published.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m lliki templates validate`: passed at `12a8bc10c2dd` (2026-12-31)
- `python3 -m unittest discover -s tests -p test_first_use_guide.py`: passed, 9 tests at `12a8bc10c2dd` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `3627b8f644e8` to `12a8bc10c2dd`
- Files changed: 0
- Checks: 2 valid (see Recorded checks)
- Not verified: Installation from PyPI, PowerShell, Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
