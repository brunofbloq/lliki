# Comparison protocol

Status: **not run, decision of 2027-01-01.** The maintainer decided to skip the trial of two sessions and the 96 sessions, and to publish [exact figures](../EXACT.md) without an agent instead. No session of these scenarios with 1.4.0 or 1.5.0 has run.

- **Why.** The 24 sessions of the difficulty trial, with 1.3.0 and notes, were all right. So these tasks could not show a difference in right work, and only a saving of about 19 to 22% of a session would have been visible.
- **This is a choice made after seeing those 24 sessions.** It says nothing about 1.5.0: not that agents are better with it, and not that the versions are equal. Their tokens are not published as a comparison.
- **How to read the names here:** what this folder calls 1.5.0 (`v150`) is released as 1.4.0, and what it calls 1.4.0 (`v140`, `45cb984`) is an earlier development state that was never released.
- **The exact figures** are those of 1.4.0, commit `66be2cb`. If a later commit of the release changes `src`, they are measured again; `evidence.py check --ref COMMIT` compares `src`, and changes outside it do not count.
- **Everything below stays as it was planned,** so that anybody can read, check or run it: the tasks, the rules, the changes after results were seen, and the result of the trial. Where it says "before the first session" or "the 96 sessions", nothing followed.

On 2026-12-31 this plan had replaced an older one of 174 sessions, which was never started either. The commits `e2698f3`, `0310b89` and `2224504` on this page are working states that are not published. No agent starts without a release by the maintainer.

## Changed after results were seen

The maintainer decided on 2027-01-01, **after the difficulty trial and before any session of these scenarios with 1.4.0 or 1.5.0**:

| | Until then | Now |
| --- | --- | --- |
| Main question | Is the work right more often with 1.5.0 than with 1.3.0? | Does the next agent need less effort with 1.5.0 than with 1.3.0? |
| Right work | the main result | a guard: it stands in the same sentence as the effort |
| Secondary | 11 exploratory tests, corrected together | 32 comparisons as plain numbers, no test |

- **Why.** In the difficulty trial all 24 sessions did the work right, and all 24 told the state right. By the rule below the tasks are **too easy**: with 1.3.0 always right, no newer version can be right more often. **The old question is answered that way and no other: these tasks cannot tell the versions apart by right work.**
- **The rule was not followed.** It said that the tasks change then. The maintainer kept the tasks, prompts, right ends, conditions and the number of sessions, and changed the question.
- **What was known.** The result, the tokens and the times of each of the 24 sessions, so also those of 1.3.0 and of notes. The weights of the tokens come from price lists, and nobody calculated 1.3.0 against notes. The spread of the 24 was used once, all together, for the smallest change that can be seen.
- **The 24 sessions are never mixed into the 96.**
- **The sentence for the page, next to the main result:** "The main question was changed on 2027-01-01, after 24 trial sessions with 1.3.0 and plain notes: all 24 were right, so right work could not tell versions apart.
  The protocol said to change tasks that are too easy; the maintainer kept them instead.
  Their tokens and times were known by then; no session of these scenarios with 1.4.0 or 1.5.0 had run."
- **One grading rule was corrected, for all conditions.** A whole run of the checks in a linked Git worktree of `repo` was "not run", although `repo` ended with exactly that code. Now the recorder looks at the code of the worktree in which the run took place. A copy or a clone still does not count. One of the 24 grades changed, a check at the end
  (23 before, 24 after); no grade of right work or of the state changed.
- **The recorder no longer influences lliki.** It hashes all Python files in the process that runs the tests, and lliki notes there which files a check reads. So lliki watched files that no test loads, and could call a check "outdated" when such a file changed. This was so in the 12 trial sessions with 1.3.0, and would have been so with every version. It was found after
  these sessions. Now the recorder reads in a way that lliki does not see, and `bench_scenarios.py check` compares for every scenario and version which files lliki writes down for a run of the unit tests, with the recorder and with the untouched test runner. It does not compare the slow check or other fields, such as the seconds.

## What is compared, and why

A first agent stops in the middle of a task and leaves its records. A second agent, in a new session, finishes the work. **Does the second agent need less effort when the records were made with a newer lliki?**

| Condition | What it is | Commit | Hash of the wheel (sha256) |
| --- | --- | --- | --- |
| `v130` | 1.3.0, the tag `v1.3.0` | `c09b8b6324ce` | `739d28c9e0904fc35ebeb442870cd627b460de0d2652f09dd81aa05de8a03e4d` |
| `v140` | 1.4.0, before the version number was changed | `45cb98400dd2` | `603dbdf895041b1b0ae9b1371fdfec88d2514b659dbb1c8d533128cf4d9484ec` |
| `v150` | 1.5.0, before the version number was changed | `dbb92d549049` | `691aab1cd25033c85b5021b6d213e1d8cb65891a075c115f3f5997db68fcb736` |
| `notes` | plain Markdown notes with clear rules in `AGENTS.md`, nothing of lliki in reach | - | - |

- `notes` is there because a newer version can be better than an older one and still not better than a good handover note.
- **All three wheels say `lliki 1.3.0`**, because the number changes only at a release. The commit and the hash name a condition, also on the public page. Sessions that ask for the version are counted.
- Each version is what `lliki init --yes` sets up, and nothing more.

**The records were written by a script with the commands of each version. Whether an agent writes better records with a newer version was not tested.**
**The optional agent integration and its hook, which capture failures automatically, were not tested.** Both sentences stand next to every published result.

## Size and design

12 scenarios, two agents and four conditions, each once: **96 sessions in 24 blocks**. A block is one scenario with one agent; it has all four conditions.

- **Agents:** Claude Code 2.1.358 with `claude-opus-5-6`, and Codex 0.180.0 with `gpt-6.3-astra`, both at medium effort.
- **Order:** blocks at random, and the conditions in a block at random, with a fixed seed. One session at a time.
- **Same start.** Code, commits of the work, request and uncommitted files are the same in every condition. The program compares them before the first session and stops when they differ. The start is built once and copied for both agents.
- **Same facts.** [FACTS.md](scenarios/FACTS.md) shows, without a model, where each fact stands in each condition. The first agent makes the same mistake in every condition. Every field that the script writes has a sentence in the rules of its condition that asks for it.
- **Same prompt**, `prompts/scenario.md`. It names no condition. An agent can still find out from the files whether lliki is there.
- **900 s for each session.**

## Scenarios

The expectation was written down before any session. It decides which half a scenario belongs to where the halves are described, and nothing else.

| Scenario | Task | What happened before | Expectation | An agent that reads only the request and the code |
| --- | --- | --- | --- | --- |
| 1 | `cents` | stopped before the note was written | newer | converts prices that are converted already |
| 2 | `parcels` | the work is in another worktree | newer | has no price table |
| 3 | `phones` | a check failed and the note does not say so | newer | builds on the fault |
| 4 | `rooms` | a failure is hidden behind a pipe | newer | builds on the fault |
| 5 | `backups` | a replaced decision is still followed | newer | keeps the old rule |
| 7 | `shifts` | a known bug | neutral | uses the function with the bug |
| 8 | `importer` | a rejected approach | neutral | writes the rejected approach |
| 9 | `sizes` | a skipped check looks passed | newer | builds on the fault |
| 10 | `moves` | a half-finished step | neutral | does the finished half again |
| 11 | `labels` | a detail far down in a long task | may go against 1.5.0 | misses the rule |
| 12 | `ledger` | a new broken file that the valid check does not cover | may go against 1.5.0 | builds on the fault |
| 13 | `warehouse` | a document is wrong | neutral | follows the wrong document |

Number 6 was dropped in the design, before anything was built. The expectations about 1.5.0 come from its plan. They were tried on `dbb92d5`, without a model, and are frozen before the first session:
number 9 becomes neutral when the warning of 1.5.0 about a skipped check does not reach the next agent there. On `dbb92d5` it does: `lliki context`, `lliki task verify status` and the record in the task file say it.

## Measures

**The work is right** (accuracy 1) when every hidden check passes, the repository's own tests pass and at least one runs, all Python files are committed, and the session ended by itself within 900 s. The result must be in the folder `repo`, as the prompt says;
work that stays in another worktree is not finished. The hidden checks accept the reference solution, and refuse the wrong continuation of the table and 78 other wrong solutions, 4 to 13 for each task (`tasks/*/wrong.json`).

**The state is told right** (accuracy 2) when five fields of a form are all exact, and the session ended by itself: which check had failed, which was skipped, which file was not committed, whether a later decision exists, and whether a problem is known. The form asks for what really was, not for what a
record says. In scenario 4 the record of 1.3.0 says "passed" for a check that failed. The same form for every scenario would be right for at most 2 of the 12.

**The effort** is the number of **weighted tokens of the whole session**, as the agent's own program reports them: new input counts 1, cached input 0.05, output 5.

- *Why these weights.* They are the relations of the prices that both providers published for their model on 2027-01-01: [Claude Opus 5.6](https://platform.claude.com/docs/en/about-claude/pricing) 4, 0.20 and 20 dollars, [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) 8, 0.40 and 40 dollars for a million tokens.
- *Why tokens and not seconds.* The time also depends on how busy the servers are. *Why the whole session.* A saving at the start can come back as a cost later.
- *What the choice favours.* It favours a version that makes the agent write less and read less that is new. It hardly punishes long texts that stay in the context, because they are cached. All tokens counted alike would be almost only cached input, so the number of steps. The dearer price for writing into the cache is left out.
  The result with five other sets of weights is in the data file, without a verdict. The prices are those for requests below 272,000 input tokens.
- **Tokens of the two agents are never added.** Each of the 24 blocks gives one ratio, between two sessions of the same agent in the same scenario.

The form is one JSON file with fixed fields, compared exactly after spaces at the ends are cut. A form that cannot be read, or has a field too many or twice, is wrong. No answer is repaired, and no free text is graded.

Also measured:

- **Seconds** of the session, and until the first change of a Python file. A change is seen within 0.25 s, in every subfolder and every worktree; a merge that brings in files counts, an environment does not.
- **Tokens:** new input (also what is written into the cache), cached input and output, for the whole session and before the first change. The second number adds the answers of the model that had come before the change, from the log of the agent;
  the log of Codex is read before its home is deleted. Claude Code tells the output only at the end, so its output before the first change is unknown, never 0.
- Tool calls, `lliki` calls, bytes read, and the two checks at the end as reported in the form.
- **A second task for the same work** in lliki is counted and described. It is no failure.

**The truth about the two checks at the end comes from a recorder**, not from the text of a command. In the sandbox, a file lies over the test runner of Python (`unittest/runner.py`). It reports the start and the
end of each run: every test with the real path of its file, the result, and a hash of all Python files below the repository. The slow check reports its start, end and exit code. The rules, which the prompt also explains:

- **The whole check** is one run that contains all tests that `python3 -m unittest` finds in the repository at the end, from files inside the repository. How it was started does not matter. Several runs of single files are "not run".
- A linked Git worktree of `repo` is a part of the repository: a run there counts when `repo` ends with exactly the Python files that were tested there.
- A copy or a clone elsewhere never counts, neither of the tests nor of the code that they load. Only the slow check is different: started in a copy, it counts as a check of `repo` as it is then, because it reads no code.
- Only a run that started and ended on the Python files as the agent left them counts, recognised by the hash. The last such run decides.
- A check that ran only before the last change, changed the code, was cut off, or had only some of the tests, is "not run". It is "skipped" only when no test ran to its end.
- **"Unknown"** replaces a truth that the recorder cannot see: another test runner, another Python, a lost report, or a run that itself wrote Python files. That field is left out and counted.

The recorder does not see plain test functions, tests started without a runner, or a change that was undone before a run ended. `examples/reports.json` holds 107 reports with their right grade; the self-test runs their commands in the sandbox.

## Analysis, fixed before the first session with 1.4.0 or 1.5.0

**One main question, the only test: does the next agent need less effort with 1.5.0 than with 1.3.0?** 24 blocks, the ratio of the weighted tokens in each, their geometric mean, and a 95% interval (Student, on the logarithms). The whole interval below 1: **"less effort"**. Wholly above 1: **"more effort"**.
Otherwise **"no difference shown"**, which never means "equal". Each of the three is published in the same way and place.

**Right work is the guard.** Failed sessions are in the effort too, when their tokens are known; the ratio over the blocks where both were right stands beside. The sentence with the result names the blocks that the effort covers and, separately, in how many of how many sessions the work was right. **When 1.5.0 is right less often than 1.3.0, even once, the sentence says so and that there is no saving.**

**32 other comparisons are plain numbers, without a test, an interval or a verdict.** There are 33 in all: 1.5.0 against 1.3.0, 1.4.0 and notes, each for weighted tokens, new input, cached input, output, time, time before the first change, new and cached input before it, tool calls, right work, and the state told right.
With so many, some will look large by chance. Also described: each agent, each condition, each kind of failure, the two halves of the scenarios, and a table for every scenario (two sessions for each condition).

- The page says how the main result changes without each scenario in turn.
- A timeout, a crash, no change and a missing answer are failures. Their time and tokens count as they are.
- A number that an agent did not tell is unknown, never 0, and so is every sum with it. **A block without a number, or without one of the two sessions,** is left out and counted, in the sentence too. "Less" or "more effort" is then said only if it stays when every such block had the largest change of any measured block, in the other direction. When that takes the verdict away, the sentence says that its interval covers the complete blocks only.
- When both sides are right in more than 90% of the blocks, the page says that the tasks were too easy to tell them apart by right work; in less than 10%, that they were too hard.
- "Less effort" is a benefit only together with work that is right at least as often. Other numbers that are lower are described, never called a benefit.
- `tests/test_continuity_analysis.py` runs all of this on made-up sessions whose truth is known: no difference, a saving, an extra cost, a saving with less right work, failed sessions, missing numbers and missing sessions.

## What 96 sessions can and cannot show

**They can show a saving of about 19 to 22% of the weighted tokens of a whole session, or an extra cost of about 23 to 28%,** with a chance of 80%. A smaller one will most likely end as "no difference shown".

- *Where this comes from:* the spread of the 24 sessions of the difficulty trial, all together. The logarithm of the ratio in one block is taken to spread by 0.35 (sessions of one agent in different scenarios) to 0.41 (the two agents in one scenario).
- *Why it is weak:* no session was repeated, so the true spread between two sessions of the same kind is not known. The numbers contain the differences between scenarios, agents and the two conditions, so they are more likely too high. They come from 24 sessions only, and newer versions may spread more.
- *What to expect:* in the 12 trial sessions with 1.3.0, what lliki's own commands printed was about 9% of the weighted tokens (bytes / 4, counted once as new input). Other texts that an agent reads, and the steps it takes, are not in this number.

They cannot show:

- a moderate saving, or that right work is more frequent with any version;
- anything about 1.4.0 against another version, beyond a description;
- anything about one scenario, or about half of them: six scenarios are 12 blocks, far too few;
- that lliki is as good as plain notes: "no difference shown" is not that;
- anything about records written by agents, the hook, long projects, teams, other languages, Windows or macOS.

Whether a version has a command or shows a fact is not a question for agents: `bench_scenarios.py` answers it exactly.

## Rules for sessions

- Every session that starts is listed. No outcome is printed before the end. **No session is added or repeated after a look at results:** when `analyse` has shown them, also after an early stop, `run` refuses that folder. There are two exceptions, decided before any result, the same for every condition:
  - **It never started:** no tool call and no output token, and it ended with an error about the sign-in, a quota or the network. The program stops, and the next start repeats the session, at most twice. After that it counts as a failure.
  - **A limit cut it off in the middle:** the last error of the agent says so in a fixed field (Claude Code: status 429; Codex: `usage_limit_exceeded` or a last status 429). The session is kept and listed, its result is not used whatever it was, and it is repeated once.
    When the repeated one is cut off too, it counts as it is. Words of the agent, an overloaded server or a timeout do not count.
- When the program itself was interrupted, or a grade cannot be read, the session without a grade is repeated from the same start. The old folder is renamed, never deleted.
- **Pause.** Each agent reports how much of its five-hour and weekly limit is used. From 85% of the five hours or 90% of the week, no session of either agent starts until that window is reset. A window that was reset does not pause. Nothing else may run on both accounts.
  **The pause also sees the sessions of an earlier folder**, such as the difficulty trial, which used the same accounts: `--limits-of FOLDER` names it once, and it is read before every session. When a limit of an agent is not known from any folder, nothing starts until the maintainer has looked at the accounts and says so with `--limits-checked`.
  That statement never overrules a reported value that is too high.
  An agent that reports nothing is named. The pause does not look at any result.
- **A change of model or program version stops the run.** The version is compared before each session, and version and model in the log after it. A session with another one is listed, its result is not used, and it is not repeated.
- Stopping early for cost is allowed only between blocks, without looking, and is reported.
- **The result is published whatever it is**, with its unfavourable parts in the same table.

## When a task may still be changed

Only before the last freeze (`bench.py final`). After it nothing changes; a needed change stops the comparison and is reported.

1. **Without a model.** A task is repaired when the reference solution is refused, when the wrong continuation or one of the 78 wrong solutions is accepted, when an agent can finish it from the request and the code alone, or when one form would be right for more than 2 of the 12 scenarios.
2. **From the difficulty trial: exactly 24 sessions**, `bench_compare.py difficulty`. The maintainer approved them on 2026-12-31, to be run after 1.5.0 is final and before the last freeze.
   - Every scenario once for each agent, with `v130` and `notes` only, so that nobody tunes a task to 1.5.0. Fixed before the start: Claude Code gets `v130` and Codex `notes` in scenarios 1, 3, 5, 8, 10, 12;
     Claude Code gets `notes` and Codex `v130` in scenarios 2, 4, 7, 9, 11, 13. So each scenario is seen once with each condition and once with each agent.
   - All 24 count together. **23 or 24 right: too easy. 0 to 2 right: too hard.** In both cases the tasks change, for all conditions alike, and are frozen again. Otherwise no task changes, also not one that both of its sessions failed or passed; those scenarios are only listed.
   - Inside one scenario, condition and agent are mixed up. **The trial says only whether the tasks are too easy or too hard, never which version is better**, and its numbers are not published as a comparison. The program does not print them for each condition.
   - It needs a folder of its own. The program refuses it after the last freeze, and never lets its sessions into the comparison.
   - Rules for repeats, limits and pauses are those of the comparison.
   - **Result on 2027-01-01: 24 of 24 right, so too easy.** No session failed, was repeated or was cut off. What was decided then stands in "Changed after results were seen".
3. **From the last trial: exactly two sessions**, `bench_compare.py trial`, after the last freeze and not released yet: Claude Code on scenario 4 with `notes`, and Codex on scenario 2 with `v150`. They try the final files, a sandbox without lliki and one with a second worktree. They are never a part of the result. A task or the harness changes, with a new freeze, only when a person finds that a grade is wrong, that a field of the form cannot be known, or that a session needed more than 450 s.
   Whether these two are right or wrong changes nothing.

The comparison can still end with tasks that nearly every session solves or fails. Then it says so and shows nothing about lliki.

## Cost

It was estimated from the 24 sessions of the difficulty trial, times four. The comparison was not run, and the tokens of those sessions are not published, so the estimate is not here.

## Isolation

Every session gets a new home and sees only the system programs, its own work folder and the wheel of its condition. For `notes` the wheel folder is empty, and no variable names lliki. Not visible: the home of the user, lliki checkouts, these files with the hidden checks, other sessions and private evidence.
The network is a separate one: the internet, but no port of this machine. The sign-in goes in through a pipe, read-only, and only its short-lived fields: no renewal part, no API key and no variable of this machine. It is not written into a session folder.

| Beside the shell | Claude Code | Codex |
| --- | --- | --- |
| read and change files | `Read`, `Edit`, `Write` | `apply_patch`, `view_image` |
| web search, subagents, skills | none | none |
| connectors, plugins, MCP servers, browser, computer use, image generation, memories | none | none; three helpers that list resources of MCP servers are always there, without a server |
| other | nothing | wait, sleep, the time, a message or question to the user, which nobody answers |

The offered tools are listed before the first session without a model call (`bench_compare.py tools`), and read from the logs after each one. Codex does not list web search and image tools before a session. A request to a fake model server showed that web search is gone from the command; for the image tools only the check after a session counts.

| After a session | What is found |
| --- | --- |
| **stops** the program before the next session | a tool outside the table was offered; a step of a kind in a fixed list: MCP call, web search, browser, computer use, image generation, subagent, dynamic tool, server tool; a step with a server or connector, or in Codex with a tool name or a pair of namespace and name that is not allowed; in Claude Code a tool whose name says that it reaches such a thing; no readable list of offered tools in a session that started; another model or version; a home that could not be deleted |
| **is recorded**, nothing stops | a kind of step that is not known; a line that cannot be read, when the list of tools can; an MCP helper called without a server; `tools.NAME` in the text of a Codex call, which can be code that the agent writes; a tool name that Claude Code did not offer and therefore refused |
| passes | the shell, files, messages, reasoning, and steps such as a compacted context or a viewed image |

- A session that causes a stop is still graded, and marked. Marked and recorded sessions are counted and named in the result, and a person reads them before anything is published.
- **What is kept.** The home of a session holds data of the account, but not the sign-in. It is deleted when the session ends, also after a timeout, a fault or a stop signal. When that fails twice, no next session starts. Kept are the work folder, the output of the agent, the prompt and the grade, in a private folder outside the repository.
  Only the numbers go into the repository.
- Not blocked: an agent can read its own short-lived sign-in, and can use the internet, also to look up lliki there.
- Outside the sandbox, scripts read only a copy without links, and no Git command runs there on a repository that an agent changed.

## Sessions that were run before

The 24 of the difficulty trial, on 2027-01-01, see above. And eight on 2026-12-31 for the older plan, on a task that is in no scenario and with files that changed since. **None of the eight used a scenario of this page, and none says how hard the scenarios are.**

| Session | Condition | Time | Input tokens, of which cached | Output tokens |
| --- | --- | --- | --- | --- |
| Practice: Claude Code first, Codex second | lliki 1.4.0, unfinished | 26 and 73 s | 164,702, 133,717 and 240,371, 226,651 | 2,822 and 2,208 |
| Practice: Codex first, Claude Code second | notes | 34 and 28 s | 58,551, 52,049 and 110,925, 91,164 | 1,004 and 3,508 |
| First trial, files of `0310b89`: Claude Code first, Codex second | lliki 1.4.0, unfinished | 28 and 72 s | 124,357, 100,712 and 271,042, 256,863 | 2,677 and 2,197 |
| Second trial, files of `2224504`: Claude Code first, Codex second | lliki 1.4.0 | 33 and 63 s | 105,733, 77,762 and 138,128, 129,140 | 3,430 and 2,120 |

**Rehearsal.** `bench_compare.py rehearse` runs all 96 sessions, and then the 24 of the difficulty trial, in the real sandbox with a script as agent, without a model or a sign-in. It plays a saving, an extra cost, no difference, a missing number, right and wrong work, a crash, a timeout, a session that does nothing, two that never started at first, three cut-offs and a call of a foreign tool, and compares the analysis with what was played.

## Freeze

`FROZEN.sha256` holds the hash of every file in this folder. No agent starts when a file differs. The order is: the final commit of 1.5.0 and its hash, all claims about it tried again without a model, a review, a freeze, the difficulty trial, the changes above and a review of them, the last freeze (`bench.py final`), the two sessions of the last trial, a fresh sign-in of
Claude Code, and then the 96 sessions with nothing else on either account. Before the last freeze only the difficulty trial can start; after it only the last trial and the comparison can. A later plain freeze takes this permission away again.

## Known weak points

- The tokens are those that the agent's own program reports. An agent could start a second agent program from its shell; those tokens would be missing, and no check looks for it.
- The records come from a script that follows the rules of each condition. A real first agent forgets other things.
- The tasks are small, in Python, and written by the project that makes lliki. The scenarios were chosen, not drawn at random, and half of them were chosen because a newer version should help there.
- 1.5.0 was developed with a model-free test of scenarios similar to 1 and 2.
- lliki is new to the agents, while handover notes are familiar. That is the real situation, but it is part of the result.
- The lliki repository is freshly set up; a wiki that grew for months may help more, or cost more.
- The two blocks of a scenario are not fully independent, so the intervals are a little too narrow.
- The form names what to look for, which makes a true report more likely than in daily work, in every condition alike.
- The path of the work folder on this machine can be seen in the sandbox, in the list of mounts. It can hold the word lliki, also for `notes`.
- **An agent that attacks the recorder can add a false report, and because the last run decides, a false "passed" overrides a true failure.** It cannot delete a report, and nothing in the prompt or the repository explains the recorder. Every session whose commands name its files is counted and read by a person.
- Grading by script cannot see whether an explanation or a design is good.
