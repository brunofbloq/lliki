---
title: "Recorded Checks"
created: "2026-12-27"
updated: "2027-01-01"
tags: []
---

# Recorded Checks

`lliki task verify` records what a check returned and which files it read, so the
next agent or colleague session can see whether a "tests pass" still holds without
running anything. See DEC-058.

```text
lliki task verify run [TASK] [--watch PATH]... [--timeout SECONDS] [--cwd PATH] [--for N]... [--shared] [--json] -- COMMAND [ARG ...]
lliki task verify status [TASK] [--check] [--json]
lliki task verify rerun [TASK [N ...]] [--all] [--yes] [--json]
lliki task verify contrast [TASK [N]] [--base REF] [--yes] [--json]
lliki task verify forget TASK N [--json]
```

Without `TASK`, the task that this worktree's scratchpad names is used and its name is
printed. With no such task, more than one, or one that is completed or cancelled,
the command stops with exit 2 (`no-active-task` with `--json`) and runs nothing.

| State | Meaning | Next step |
| --- | --- | --- |
| `valid` | It passed, and the files it watches are unchanged | Skip it |
| `outdated` | It passed, but a file it watches changed | Repeat this one |
| `failed` | The last run failed or timed out | Start here |

A check passed when its exit code is 0 and the test summary it printed, if any, agrees; see
[Exit code 0 is not always a pass](#exit-code-0-is-not-always-a-pass).

`status` also reports `unrecorded` when a task describes a validation and this
machine has no record of one, and which files of a finished task's
[completion evidence](TASK_CONTINUITY.md) changed since. `task complete` warns when
a task describes a validation and no check is recorded.

## Link a check to an acceptance criterion

A check says what ran, not what it is meant to show. `--for N` links it to criterion `N` of the
task's `Acceptance Criteria` section, counted from the top, ticked ones included:

```bash
lliki task verify run TASK-042 --for 1 --for 3 -- python -m unittest tests.test_auth
```

`run` prints the text of the criteria it linked, so a wrong number is seen at once. A number that
does not exist stops with exit 2 before the command runs. The link is a statement of the author:
lliki stores it and does not judge whether the check shows the criterion (DEC-085).

- `status` names the linked criteria of each check and the criteria without one.
  [`task summary`](CHANGE_SUMMARY.md) lists each criterion with the state of its checks, and plain
  [`lliki context`](TASK_CONTINUITY.md) marks the open criteria. With several checks for one
  criterion the state that needs attention first is shown: failed, outdated, says skipped, valid.
- The link belongs to the exact text of the criterion in the file, from its bullet to the next one. It stays
  when the criterion is moved or its box is ticked. Any other edit in it, also a space, a line break or a
  comment, removes the link: `status` and the summary say so, and the criterion is listed as without a
  check. Link it again with `--for`. lliki does not guess which edits change the meaning (DEC-087).
- `run` reads the task file again after the command and shows only what it finds then. A criterion that
  changed meanwhile is a lost link, whatever its number. When the task is private then, no criterion text
  is shown and `--shared` writes nothing into its file; a warning says so. When the file cannot be read or holds another task, a warning says so and `--shared` writes nothing.
- When a code block that is never closed hides criteria, `--for` and `status` say so with its line.
- A criterion is an item of an outer list, as CommonMark reads it: any bullet or number, indented by at most
  three spaces. An item that is indented to the text of the one above belongs to that one. It ends at the next item
  or a heading. A section that lliki writes between its markers is left out, and reading goes on after it. A
  sub-heading with any title is a group like the others, and its items count from the top. One case is not clear:
  below `# Acceptance Criteria` (level 1), `issues resolve` and `task append` write `## Result` and `## Validation`
  (level 2). A list there does not count, and lliki says so with the line. When the section has text but no such list (a table, a quote, plain text),
  `--for`, `status`, `task summary` and `lliki context` say so, with the line and its text.
- Criteria with the same text cannot be linked, because nothing tells them apart after a move.
- `rerun`, and a `run` of the same command without `--for`, keep the links. A new `--for` replaces them.
- Links are part of the private record, as a hash of the text. `--shared` does not write them to the
  task file, so a clone has none.

## Exit code 0 is not always a pass

`bash -c "python -m unittest | tail -3"` exits with the code of `tail`. So lliki also reads
the last `unittest` or `pytest` summary in the output. With exit code 0 the check is still
`failed`, and `verify run` exits 1, when that summary

- reports failures, errors or unexpected successes, also when only the line
  `FAILED (failures=1)` is left; or
- says that no test ran: `Ran 0 tests`, `NO TESTS RAN`, `no tests ran`, or only deselected tests. A collection error also counts when pytest prints
  `no tests collected, 1 error`.

The reason is in the command output, in `reason` with `--json`, and in the shared line:
`failed, 1 test (exit code 0, but the test summary reports 1 failure)`. Completion evidence,
`status`, `rerun`, `contrast` and the change summary use the same stored result (DEC-075).

A run whose tests were all skipped passes, because a skip is written in the tests on purpose,
but it checked nothing. The line says so: `passed, 2 tests (2 skipped)`. Every count line
(`lliki status`, plain `lliki`, `lliki context`, `task show` and completion evidence) counts it
as `1 says skipped`; a run with only some tests skipped does not say so (DEC-077: no false
hints).

A passed check whose output has no `unittest` or `pytest` summary and shows that checks were
skipped or none ran stays `passed`, with exit code 0, and says so in fixed words:
`passed (the output says that checks were skipped or none ran)`. The same text is in `skip_hint`
with `--json`, the shared line, `task summary` and completion evidence; `task show` and the
checks summary of `lliki context` add the short `(1 says skipped)`, and plain `lliki context`
adds `1 says skipped` (JSON only when one exists). The output line itself is never stored or
copied. It is stored with the record, so the next agent in a worktree of the same repository
sees it in `verify status`; in a fresh clone the shared line in the task file and the completion
evidence carry it.

A recorded-check file that is damaged is never dropped silently and never crashes a reader. One
validator in `verify._load`, driven by one list of fields, checks every field that a reader uses
and its type. A check entry without `number`, `command`, `cwd`, `result`, `exit_code`, `seconds`,
`timeout`, `commit`, `uncommitted`, `recorded`, `files`, `watch`, `everything`, `tests` or
`shared`, a value of the wrong type, `checks` missing or not a list, the record of another task
and a file that is not readable JSON are all damaged, and so is a `contrast` record with a field
missing or of the wrong type, and a number that two checks have. A count, number or exit code is a whole number, never `true` or `0.0`. Every time has to be exact (`2027-01-31T12:00:00Z`) and a real date. Keys that only newer versions write stay optional (`reason`, `skip_hint`, `run`, `order` and
`pass_reported` from 1.4.0, `contrast` after `verify contrast`, `criteria` after
`verify run --for`), so records of 1.3.0 and of the development states before the release of 1.4.0
stay readable. Plain `lliki` and `lliki status` say `Checks: unknown`; `lliki context` and `task
show` say that the checks cannot be read; `task complete` warns that it cannot tell whether a
check is recorded, never that none is; and `task verify run|status|rerun|contrast|forget` stop
with exit 2 and an error that names the record and its place (the git common directory, or
`.lliki-state/` without Git), without an absolute path. The texts of `lliki context`, the task
export and `task show` never carry a path or the error text: they show the fixed words `cannot be
read` and name `lliki task verify status` for the reason. No command overwrites the file.
Only a missing file means that nothing was recorded. When the project is in a Git repository and Git
does not answer, for example because the program is missing, every command that needs the records says
so. It does not start a second record in `.lliki-state/`.

It gives the hint when a line begins with SKIPPED, SKIP or skipped (also after a marker,
emphasis, warning label or sentence punctuation; such a line is never proof that something ran),
or says `0 checks ran`, `0 tests`,
`no tests ran`, `no tests executed` or `nothing to do/check`. After `0 tests` or `0 checks` only
the end, punctuation or `ran`, `run`, `executed`, `collected`, `found` count. It gives no hint
when the output also shows that something passed or was checked (`--- PASS`, `PASS`, `ok pkg`,
`N passed`, `N tests ... 0 failures`, `test result: ok`, `Passed: N`, `N passing`, `N ok`,
JUnit's `N tests successful`, `N files checked`), with a negation such as `N checks not run`
not counting as a pass, for counts such as `Skipped: 1`, `# skipped 1`,
`Skipped 4 files`, `skipped: none`, for `3 passed, 1 skipped`, `0 skipped`, `0 tests aborted`,
`0 check failures`, a file name, or the word skipped inside a sentence. A sentence that starts
with the word still gives the hint, such as `Skip to main content`. Only the first and last
64 KB of output are read, one line at a time; a skip line far in the middle of a long log is not
seen.

`verify run` also warns when the command is a call of `sh`, `bash`, `dash`, `zsh`, `ksh`, `cmd /c` or
PowerShell `-Command` whose text can hide a failure: a pipe without `pipefail`, `;` or a
line break without `set -e`, a background command without `wait ID`, `|| true` and the like. It is a hint from the text, not a
shell parser, and does not change the result. Give the test command itself:

```bash
lliki task verify run --shared -- python -m unittest tests.test_auth
```

What lliki does not notice:

- a command that hides its error and prints no summary, such as `make test || true`,
  `pytest -qq | tail -1` or `python -m unittest 2>/dev/null; true`;
- the summaries of other test tools, such as Jest, `go test` or Cargo. The exit code decides.
  The skip hint reads a few forms of their output (above), not every form: Cargo's `ignored`,
  Jest's counts, a verbose Go run that skips everything (it still prints `ok`), other skip forms
  and skip lines in the middle of a long log are not noticed, and a hint is left out when the
  output also says that something passed or was checked;
- a failed run followed by another run that passed: only the last summary counts, because a
  test can print the summary of a run that it started itself. For example,
  `bash -c "failing; passing"` with two summaries passes with a shell warning;
- a warning-only summary of `pytest -q`, and a script file that hides a failure;
- commands that run outside `verify run`, and results recorded by an older version. Those
  are not judged again, because their output was never stored: run them again.

The other way round, a wrapper such as a shell script or `make` can print the summary of an
inner run after the real one, because Python holds back standard output that goes to a file. Such
a check fails, with the reason. For a Python command lliki makes standard output
line-buffered, so the order is right; use the direct command there.

## Which files are watched

1. **Python commands** (`python ...`, or a script such as `pytest` that starts with
   Python): an audit hook lists the repository files the process opens, and follows
   child Python processes that keep the environment. The hook is a `sitecustomize`
   module in a temporary directory, for that run only.
2. **`--watch PATH`**: files or directories you name. A new file in a named
   directory also makes the result outdated. For a submodule its checked out commit is
   watched, not uncommitted changes inside it.
3. **Otherwise every tracked or new file**, except `wiki/tasks/`. This is also the
   fallback when a Python check starts a child that cannot be followed, such as
   Node, a shell or `python -I`, or loads compiled code that can open files unseen
   (below). It is safe and saves little, so prefer `--watch` for those. Git as a
   child is ignored.

### Compiled code

Python reports the files that Python code opens. A compiled module can open files
without that, so a check that loads one watches every file, and `run` says which
module it was (DEC-063). `--watch PATH` narrows it again: name the files that module
reads. Three cases do not need it:

- SQLite: the database a check connects to is watched, with its `-wal` file. A
  database attached with `ATTACH` is not seen;
- the standard library, except `dbm` and libraries loaded with `ctypes`;
- packages that only work on data they are given, or open files through Python:
  the list is `DATA_ONLY` in `src/lliki/core/verifyhook.py`.

Dependency lockfiles in the repository root are always added. Files that Git
ignores, and files the command wrote itself, are not watched unless you name them.
A tracked file that the command read and then changed makes the result outdated: it
passed for the content from before.

The environment is not stored. A command that needs `PYTHONPATH` or another variable
needs it again for `rerun`.

`contrast` runs a check on the code from before the change; see
[CHANGE_SUMMARY.md](CHANGE_SUMMARY.md).

## What `valid` does not cover

- files that did not exist and were not looked for by name, such as a new test;
- installed packages without a lockfile, environment variables, the interpreter,
  services and the network;
- files opened by compiled code when `--watch` names other files, and the
  certificates `ssl` loads;
- anything the check itself does not test.

Hashes are compared, not times or commits, so an edit that is reverted, or a commit
of the same content, leaves a result valid.

## Safety

- Only `run`, `rerun` and `contrast` start a command. `status`, `doctor`, `context`, the
  lifecycle commands and the agent hooks never do.
- `rerun` and `contrast` print the stored commands and ask. Without a terminal they
  need `--yes`.
- Commands run without a shell, without standard input, and stop after 900 seconds
  (`--timeout`).
- Records live in `<git-common-dir>/lliki/verify/`, which Git never tracks or
  pushes, so a clone or a fork cannot bring a command with it. The command line is
  stored as it is, because `rerun` needs it: do not put a secret in it. Output is shown when a
  check fails and is never stored.
- `verify run`, `status` and `rerun` print the command as it runs, because you read it there before you
  add `--yes`. Every other output can be shared, so it masks what looks like a secret and writes a
  home folder as `~`: plain `lliki`, `lliki status`, `lliki context`, `task summary`, the task file
  and the exports, also with `--json`.
- `--shared` adds one line (command, result, number of `unittest` or `pytest` tests,
  commit, date, folder, id) to the task file. Another machine can read that line but cannot
  check it. See [the line in the task file](#the-line-in-the-task-file). Without it the completion evidence counts the check and does not show
  its command.
- A default context export shows only counts; `--include-private` adds the commands.
- A pass replaces a failure only when the failure was recorded before the run began. When another process records a
  failure of the same check during the run, the record stays failed and a line says so: run it once more. Each
  result has its own random id (`run`), also when the same check fails again. A run remembers the ids of the failures
  that are there when it begins and closes no other one. No clock and no count decides: a quick repeat counts at once,
  and a wrong clock or a record that comes back from a copy closes nothing. The times and `order` only say what to show.

Before a Python run lliki deletes cache files (`__pycache__/*.pyc`) of the
repository that would hide an edit of the same size made in the same second.

Exit codes: `0` passed, or a successful query; `1` a check did not pass, or
`status --check` found none or one that is not valid; `2` error.

### What is masked

A command is judged word by word, and the whole name decides. The value is masked up to the end of its word,
whatever it contains, also when it is the next word.

- **Names of options, variables, headers and JSON keys** that contain `password`, `passwd`, `passphrase`, `passcode`,
  `secret`, `credential`, `authorization`, `token`, or `key` after `api`, `access`, `auth`, `private`, `encryption`,
  `signing`, `master`, `account`, `storage`, `shared`, `license`, `ssh` or `deploy`; and names that end in `auth`,
  `cookie`, `creds`, `jwt`, `pass` or `pwd`. `-`, `_`, `.` and capitals part the words of a name.
- **Not masked:** `--tokenizer` and other forms of tokenize, names that end in a measure (`--token-count`, also `limit`,
  `length`, `size`, `type`, `mode`, `timeout`, `ttl`, `usage`, `budget`), and amounts of tokens (`--max-tokens`, also
  `min`, `num`, `total`, `avg`).
- **Values in any place:** private keys, the formats of GitHub, GitLab, Slack, PyPI, AWS and `sk-` keys, JSON web tokens,
  what follows `Bearer` or `Basic`, the name and password in a URL, and the password in `-u NAME:PASSWORD`.
- **Home folders:** the account folder below `/home`, `/Users` and `C:\Users`, also when its name has spaces, and your own.

A script after `sh -c` and a line that a hook recorded are split into words as a shell does it. Where the end
of a value is not clear, as in `TOKEN=$(...)`, everything after it is masked. This is no secret detector: a
short option such as `-pSECRET`, or a value without a name, is not found.

Each of these rules reads the whole word with the words before it, and everything that any of them finds is masked:

- After `-H` or `--header` the name of the header decides, and everything after its colon is the value.
- After `-u` or `--user` everything after the first colon is the password. Only `docker`, `podman` and `nerdctl` with `run`,
  `exec` or `create` take `1000:1000` before the image as a user and a group, and only as `-u 1:1`, `-u1:1` or `--user=1:1`. An
  option that lliki does not know ends that.
- Short options can stand in one word, as in `-auNAME:PASSWORD`. In a word with one leading dash a `u`, `U` or `H` anywhere
  before the first colon is enough. There is no list of the letters that may stand before it, so a little more is masked than needed.
- In a word with spaces, such as the command after `ssh HOST`, everything after the first value that is found is masked.

### The line in the task file

```text
- `curl --token=[masked] x`: failed, 3 tests at `4f93a92b1c2d` (2027-01-31) in `.`, id 3f9a1c2e
```

The id is a random number that the record of this check keeps, also after a run without `--shared`. It names no
worktree, no account and no command, and no other output shows it.

**Reading.** A line belongs to a check recorded on this machine only when it is, with its id and its whole text, the
line that this record wrote last. Every other line is shown as what the task file says, with its result: it
came from another clone or worktree, or somebody edited it. A pass here does not hide it, also when the command is the same.
A line can be read only when lliki, writing again what it read, gets exactly the same line, in this form or in the older one without folder and id. In
brackets after the result stand only the words that lliki writes there, such as `(3 skipped)`. Another line that still has an id, a
result or a command with its colon, as `passed failed at`, is never removed or replaced and is shown as `a line that cannot be read`: a failure can be in it (`"readable": false` in the JSON of `lliki context` and `task summary`). Other text in the section is not
about checks and is left out.

**Writing.** `verify run --shared` replaces the lines that its own record wrote. After a pass it also removes the failed
lines of the same command and folder that were in the file when the run began, whoever wrote them: one clone shares a
failure, the next one fixes it, and one passed line is left. The new line takes the place of the first line that goes, or
comes last. Every other byte of the section stays as it is: text, lists, line ends and the order. The section
stands between two markers of lliki, each alone on its line with at most three spaces before it; when they were moved
in, a run puts them and the lines of lliki back at the margin. When a marker of any section in the file stands
elsewhere (also inside a list item, except an end after the same spaces as its start), has no partner, is there twice, is misspelled, or lies inside another section, nothing is written
and a line says where and how to repair it; the check itself is recorded, and readers still show the results they
find. These lines stay too:

- a failed line in which a part of the command is `[masked]` or `~`, because two commands can look the same then;
- a failed line of 1.3.0 or of a development state of 1.4.0, which has no folder and no id;
- a failed line that came into the file while the check ran;
- a line of this check that somebody edited.

`verify run` names them when they look like this check. Delete such a line by hand when you know that it is wrong.

Do not use lliki 1.4.0 and an older version in turn on the same task: the older one writes the line again without its folder and id.

`shared` with `--json` and "see Recorded checks" in the completion evidence speak of the last result only:
its own line, unchanged, must be in the file. So they are off when somebody edited the line, or when an older
version of the task file was restored after the check failed.

## Tests

`tests/test_verify.py`, `tests/test_hidden_failures.py` and `tests/test_skip_warning.py`. A test process that rebuilds `PYTHONPATH` for its children
falls back to watching every file.
