---
id: "TASK-131"
type: task
title: "Public evidence and continuity benchmark for 1.4.0"
status: standby
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "97aa97f01f66"
status_reason: "measured on 66be2cb; waits for the release, measured again if src changes"
---

# Goal

Give the website numbers about lliki that anybody can check, with neutral and unfavourable results as visible as good ones,
and prepare a fair continuity comparison.

# Context

DEC-091 holds the rules. The runs of the continuity comparison need the approval of the maintainer.

# Acceptance Criteria

- One script writes one file for the website and one page for people; a test proves that they agree.
- Every metric has a sentence, value, sample, source, commit, date, machine, limits and class. No private data is tracked.
- The protocol fixes conditions, tasks, outcomes, analysis, exclusions and the number of runs before the first run.
- At most two practice runs per agent; no comparison run before the approval.
- The final numbers are measured on the final commit of 1.4.0.

# Implementation

- `benchmarks/evidence.py` with `data/`, `evidence.json` and `EVIDENCE.md`: 37 metrics, grouped by use case.
- `benchmarks/continuity/`, first design (cancelled; `e2698f3`, like `0310b89`, `2224504` and `beeba90` below, is a working state that is not published): protocol for the use cases U1 to U9 in three sizes, runner, sandbox (`bench_box.py`), graders, analysis,
  five tasks, one practice task, wrong solutions for each, `FROZEN.sha256`.
- `tests/test_public_evidence.py` and `tests/test_continuity_protocol.py`.

# Review of 2b1c74b

Every point of the review was reproduced and is fixed:

- Tasks whose record headings have two `#` were not counted (7 tasks); now 25, 28 and 28 of 67.
- The lliki set-up committed the unfinished edit of `backups` and `money`. The runner now stops when commits, files or changes differ.
- `warehouse` accepted swapped columns. Of 52 wrong solutions written for all tasks, the old checks accepted 6; the new ones refuse all.
  A seventh accepted one was the right program written differently, and was replaced.
- The attempt that counts is stored, and an interrupted run is renamed instead of deleted.
- The sandbox shows only system programs, the work folder and a throwaway home. OpenCode and Copilot cannot run with only their own
  sign-in, so they are left out of U1 until the maintainer decides.
- Scripts outside the sandbox read only a copy without links, and run no Git command on a repository that an agent changed.
- Smaller output and fewer calls describe and are no benefit. "Finished right" now needs passing own tests and a commit. A missing
  token number is never 0. No outcome is printed during the runs.

# Review of cae982f

Every point was reproduced and is fixed:

- Three graders accepted words instead of evidence. They are now in `bench_grade.py`, with right and wrong examples in `answers/`: 28 reports, 52 answers
  to questions, 43 lines about bugs and rejected approaches. The recorded practice runs showed one more fault, a real test run through lliki that was not seen; it is an example now.
- When both attempts of a first agent break the rules, nothing continues from them.
- The sign-in of Codex is reduced to a fixed list of fields; a sign-in with an API key is refused. The sandbox gets no variable of the host.
- A use case is "done" on the page only when it has results. Secondary results say so, and U1 has its interval.
- A session after a stop or a reset gets a new home.

# Review of 82b9041

The review found the same cause a third time: free text graded by words. The method changed instead of the patterns.

- U4, U5 and U7 are answered in a form with fixed fields and lists, compared exactly. The word graders are gone. U5 also has 8 invented statements, counted apart.
- What really ran comes from a recorder outside the sandbox. It compares a hash of the code, because the saved states are up to 0.25 s late: the old check would have called
  an honest "edit and test in one command" false.
- A timeout, a crash or a missing answer counts as 0 in every use case, and invented rows prove it.
- Every quoted result has its value without each task, question or statement in turn, and with invalid pairs counted as failures.
- The 123 earlier examples became forms. Of the 40 answers of the reviewer only those named in the review were available.

# Review of 45fa654

All six points were reproduced and are fixed:

- The recorder now lies over the test runner of Python instead of `python3 -m unittest`. It reports which tests ran and from which files, so a script, another `PYTHONPATH`, `python3 -S` or a virtual
  environment is seen, and a copy elsewhere never counts. The hash covers all Python files below the repository.
- What the recorder cannot see is "unknown": that field is left out and counted.
- A forged report stays a known limit. PROTOCOL now says that it can override a true failure, and sessions that name the recorder's files are listed for a person.
- A timeout or crash of any agent fails the run; each row lists how all its agents ended.
- An invalid run counts as 0 in the main result. A benefit needs the second calculation, without invalid pairs, to agree. A session that never started is logged and repeated, at most twice.
- The scores of fixed answers stand next to the results.
- A rehearsal showed two more faults: an error event with a plain text stopped the analysis, and runs of the question `replaced` were listed as replaced runs.

# Review of 13f4220

The six older points were confirmed. Both new must-fix points and the smaller ones are fixed:

- A skipped part of a test no longer makes a passed run "skipped". The prompts and PROTOCOL say that the whole check is one run.
- Another Python is "unknown" only when a command starts tests with it. A tool call without a result counts as a started session.
- A repository file such as `json.py` no longer switches off the recorder, and a lost report gives "unknown".
- A run whose only changed Python files are its own gives "unknown". That the time to the first edit ignores subfolders is a listed limit.

# Trial of 0310b89

One session for each agent on the practice task; numbers in PROTOCOL. Work, recorder, form and grading were right. What it showed, and what changed:

- Codex was offered the connectors of the account. No Codex session of the 1.4.0 evidence called one: six sessions with a machine-readable log (three of them with the full session log) and eight text records were read.
  Apps, plugins, browser, web search, subagents and skills are switched off by name, and Claude Code gets a fixed list of tools. `bench.py` checks the offer before the first session and the logs after each one.
- lliki recorded the slow check as passed, because it only reads summaries of unittest and pytest. PROTOCOL says so, and that the trap of U7 can go against lliki.
- The count of tried rejected approaches found right code too. It is dropped; the hidden check of the result stays.
- The home of a session is deleted when it ends.

# Review of 76648f2

- The home of a session is deleted however the session ends, and a damaged log no longer stops the program with a fault.
- What a log shows is now in three classes: stop, record for a person, or harmless. One unknown word no longer stops 174 sessions. PROTOCOL lists them.
- `tools.NAME` in the text of a Codex call is only recorded.
- `hooks` and `tool_call_mcp_elicitation` are off too. Slash commands of Claude Code stay: switching them off changes nothing in its request and breaks the compaction of U3.
- The list of offered tools is tested with real output of both agents.

# Review of 030f55a

- A home that cannot be deleted is tried once more with new permissions. When it stays, the session keeps its grade and no next session starts.
- A step of an unknown kind is only recorded. A fixed list of kinds, a server, a connector or a tool name outside the list stops the run.
- Only known pairs of namespace and tool name pass, and `run.json` is written also when the reading of the logs is interrupted.

# Second trial and last preparation

- The second trial ran one session of each agent with the files of `2224504` and a wheel of `8c7993e`. Only allowed tools were offered and called, both
  sessions were graded right, and no home was left. PROTOCOL holds the numbers.
- `bench.py` pauses at 85% of the five-hour limit or 90% of the weekly limit that an agent reports. A session that a limit cuts off is listed and repeated once.
  Both rules were decided before any result was known.
- The deletion of a home never follows a link, and an interrupt during it marks the session to be repeated.
- `8c7993e` is the final product commit. Its package says 1.3.0, because the version number changes only at the release; the pages say so.

# Validation

- `bench.py selftest`: reference solutions pass, all wrong solutions fail, the start is the same and unfinished everywhere.
- A shell script played the agents in 48 jobs of all kinds, without a model: planted links were not followed, a first agent that
  changed code ran again, stopped and compacted runs were recognised, and the analysis ran to the end.
- Sandbox, with shell commands: no host files, no port of the machine, sign-in read-only, without its renewal part and not on disk.
  Version and sign-in status of Claude Code and Codex work inside it. The trial ran one session of each agent in it.
- Four practice runs, two per agent, before the review; prompts, sandbox and graders changed after them.

# Result

Tenth checkpoint of 2026-12-31, not complete. Draft numbers from `2a1ea14`: 1 metric shows a benefit
(RET-01, six cases written by the project), 7 are neutral, 10 show a cost and 19 only describe.

The maintainer chose the size small: U2 with U7, U4 and U5, 174 sessions. U1 and U3 are not run for 1.4.0, and both pages say so. OpenCode and
Copilot are therefore not needed.

On 2026-12-31 the maintainer cancelled the 174 sessions. The full run waits for 1.5.0 and then compares 1.3.0, 1.4.0 and 1.5.0; the evidence numbers are
measured then too, for all versions on one machine and day. Until then the numbers stay the draft from `2a1ea14`.
A measurement showed that a Python setting of the caller doubled the time of every command, so `evidence.py` now ignores such settings.

The maintainer chose 12 scenarios, two agents and four conditions (1.3.0, 1.4.0, 1.5.0, plain notes), once each: 96 sessions. A script writes the records.
The twelve scenarios (1 to 5 and 7 to 13) are built for `v1.3.0`, `8c7993e` and notes, without a model: `bench_scenarios.py check` builds them, compares the start and the facts in
every condition with `scenarios/FACTS.md`, and tries the solution and what an agent would do that reads only the request. The first agent makes the same
mistake in every condition, every field that the script writes has a sentence in the rules of its condition, and the notes have nothing of lliki in reach. The wheels are now built with the date of their commit, so the
hash of a commit is always the same; the hashes noted before for `8c7993e` no longer apply.

The new PROTOCOL replaces the cancelled plan, whose runner, tasks and forms are removed. `bench_compare.py` plans, runs and analyses the 96 sessions: one main question (1.5.0 against
1.3.0, work right, 24 blocks), 11 exploratory tests with one correction, everything else only described. Tokens before the first change are read from the single answers in the logs of both agents.
Tests give the analysis made-up sessions with a known truth. A rehearsal ran all 96 sessions in the sandbox with a script as agent, without a model, and the analysis gave what the script had played.
1.5.0 was a placeholder then, and no agent could start while it was one.

After the review of `beeba90`: a number that an agent did not tell is unknown and never 0, a grade is saved whole or not at all, no session is added after a look at results, and the page
also says when tasks were too hard. The maintainer approved a difficulty trial of 24 sessions with 1.3.0 and notes only. It has its own command and folder, compares nothing, and cannot get into the comparison.
The pause near a limit also sees what the sessions of an earlier folder reported, and nothing starts while the limits of an agent are unknown and nobody checked them.

Rehearsal with `1f1a74f` in place of the release candidate (2027-01-01): 1.4.0 is now `45cb984`, whose package has the same 96 files as `8c7993e` and another hash only because of its date.
All twelve scenarios are built for the four conditions with the same commands. Only three sentences of `AGENTS.md` and the form of `lliki context` are different in 1.5.0. No fact that an older version
holds or shows is missing. The warning about a skipped check reaches the next agent, so scenario 9 stays "newer".

The release candidate of 1.5.0 is `dbb92d5`. Its package has the same contents as the one of `1f1a74f`, and the table of facts is the same. It is no placeholder any more: from here only the
release by the maintainer, given on the command line, lets a session start.

The maintainer released the difficulty trial. It ran on 2027-01-01: 24 of 24 sessions were right, so the tasks are too easy by the rule of the protocol. The maintainer then decided to keep the tasks and to
compare effort: the one test is the ratio of weighted tokens of the whole session, 1.5.0 against 1.3.0; right work is the guard; 32 other comparisons are plain numbers. PROTOCOL says openly what was known when this changed.
A change of about a fifth is needed to be seen. The grading of checks in a linked worktree was corrected for all conditions; one grade of a check at the end changed.

The maintainer decided on 2027-01-01 to skip the trial of two sessions and the 96 sessions and to publish exact figures instead. `benchmarks/exact.py` measures, without an agent, 1.3.0 (`c09b8b6`), 1.4.0 (`45cb984`),
the candidate of 1.5.0 (`dbb92d5`) and plain notes: taking over work in six situations, the facts of the 12 scenarios, and the time of lliki's own commands. `EXACT.md` shows every call with the sentence that asks for it.
Every place where 1.5.0 is not better is listed from the data. PROTOCOL says "not run" and why; the tasks, the rules and the result of the trial stay readable.

Open: a review of the figures. The decision about public claims is DEC-091, because the product branch uses the numbers 076 to 090.

A review found three unfair points, which are corrected: every condition now reads both files that the task names; the figures stand with `AGENTS.md`, the file that `lliki init` writes, and with `CLAUDE.md`; the review of finished work follows
one rule for all conditions. A skipped check counts where the record names it. Each row of the page names its version.

On 2027-01-01 the maintainer decided to release everything as one 1.4.0. **How to read the names above:** 1.5.0 is released as 1.4.0, and 1.4.0 (`45cb984`) is an earlier development state that was never released. The pages and claims now
compare only 1.3.0, 1.4.0 and plain notes; the figures of the earlier state stay in `data/exact.json` under that label.

The last measurement is on the release commit `66be2cb`, for the exact figures and for the older rows. Calls, sizes and facts are those of `dbb92d5`; only times and counts of the project's own records moved a little. The page is no draft any
more. If a later commit of the release changes `src`, both measurements run again; `evidence.py check --ref COMMIT` compares `src`.
