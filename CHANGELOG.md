# Changelog

## Unreleased

After the upgrade, run `lliki update` for the new agent instructions, `lliki index tasks` to remove
private titles from the tasks index, and `lliki doctor` to find private files that need a decision.

### What a user of 1.4.0 notices

Details of each point are in the sections below.

- Run `lliki update` once: the agent instructions are new. Agents take over with one call,
  `lliki context --no-json`, and validate with `lliki status --strict --json`.
- Plain `lliki` shows a short status and four commands. `lliki status` is the new name of `lliki check`;
  `lliki index` and `lliki append` became `lliki status --fix` and `lliki doc append`. The older names still work.
- Plain `lliki context` shows the work itself: goal, open criteria, next action, commits, failed checks
  and files to read. `lliki context --task` is shorter and says what it leaves out.
- `lliki task summary` shows only the work of its task, and `--since COMMIT` what changed after a review.
- A pass that a hook reports no longer closes a captured failure. Run the command with `lliki capture -- COMMAND`.
- A Markdown file with damaged lliki markers is no longer changed: the message names the lines and the repair.
- Do not use 1.4.0 and 1.5.0 in turn on the same task.

### Changed behaviour and privacy

- Only notes and `wiki/raw/` can be private. `--private` for a task, a maintained document or an
  exploratory document now exits 2 and creates nothing. So does `private: true` in the
  configuration, the text or the template; `--public` overrides the first two. Use `lliki note -n`.
  Existing private files stay protected, and `lliki doctor` says how to share them or move them to
  a note. The extension contract is now 1.1.
- Every command reads the `private` key in the same way. Only `false`, `no`, `off` or `0` is shared,
  with or without quotes or a comment. Any other value is private, for example `true  # note`, `on`
  or an empty value. Some commands read these as shared before.
- Appending text whose front matter says private exits 2 and writes nothing when the file is shared,
  or when Git tracks it, does not ignore it or cannot answer. Remove that front matter to share the
  text on purpose. A new note whose text says private stays private, also when the configuration
  shares notes, and is refused with `--index`.
- Starting a private task no longer writes its ID and title into the shared `tasks-index.md`. Its file
  name also no longer reaches `known-issues.md` (`issues new --found-in`), the decision and lesson
  logs (`--task`) or, for a task without an ID, the task that it replaced. Text that is already
  committed stays in the Git history.
- Private files are no longer named in messages, change summaries, completion evidence and
  `lliki doctor`. `lliki context --json` shows the ID, not the path, of a private active task.
  `task evidence add --shared` refuses a private wiki document. The list of uncommitted files after
  `task resume --from-worktree` counts private wiki files instead of naming them.
- Every command uses the repository that contains the project root, also when `GIT_DIR` or
  `GIT_COMMON_DIR` is set, as in a Git hook. Before, `lliki init --root B` wrote the `wiki/raw`
  exclusion to the repository they name, so private files in `B` could be committed, and the task
  counter and other local state went there too. To repair `B`, run `lliki update --root B`. A project
  that Git reaches only through variables needs `GIT_WORK_TREE` (or `core.worktree`) as well as `GIT_DIR`.
- Recorded checks are stricter. `lliki task verify run` fails a check with exit code 0 when its last
  `unittest` or `pytest` summary reports failures or collection errors, or says that no test ran, for
  example with `bash -c "python -m unittest | tail -3"`. `reason` says why, and the task file, completion
  evidence, `status`, `rerun` and `contrast` follow. A run with only skipped tests passes and says so.
  lliki also warns when a shell command can hide a failure. It does not notice a failure that prints no
  summary, or other test tools. A check that loads a compiled module or a `ctypes` library which can open
  files unseen now watches every file, and `verify run` names it; `--watch PATH` narrows it. A SQLite
  database that the check connects to is watched too. Before, such a check could stay `valid` after the
  file had changed. Older records are not corrected: run those checks again. See `wiki/docs/VERIFY.md`.
- A passed check whose output says that checks were skipped or none ran now says so in fixed words,
  without copying the output line: `passed (the output says that checks were skipped or none ran)`.
  The result stays `passed` and `lliki task verify run` exits 0; the new `skip_hint` key with
  `--json`, the shared line, `verify status`, `task show`, `lliki context`, `rerun`, `task summary`
  and completion evidence show it. A run that also shows a pass or a check, skip counts and zero
  problem counts get no hint. Only output without a `unittest` or `pytest` summary is read, at most
  the first and last 64 KB, and other skip forms are still not noticed. See `wiki/docs/VERIFY.md`.
- A failure is hidden less easily. The same command in another folder is another check in the task file
  too: each shared line now ends with its folder and a random id, which tells lines apart that look the same. A line that
  another clone wrote or that somebody edited is always shown with its result. A failed
  line of 1.4.0 has neither, so it stays: when the check passes, `verify run` says that you can delete it. A line
  that lliki cannot read any more is named as such, and no run changes other text in that section. A failure that is
  recorded while the same check runs stays when that run passes: run it once more. No clock decides that.
- A pass that a hook or `lliki capture record` reports no longer closes a captured failure, because nobody knows whether
  it ran after the failure. The entry stays `failing` and says that a pass was reported; `lliki capture -- COMMAND`,
  `lliki task verify run` or `lliki capture drop N` closes it. Such entries are listed last. JSON gains `pass_reported`.
  Commands that differ only in a masked part or a home folder are two commands. An entry of `lliki capture`
  from 1.4.0 with a masked part no longer turns into `passed later`: drop it by hand.
- Stored commands are printed with recognizable secrets masked and home folders as `~` in `task summary`,
  the task file, known issues and exports. `task verify run`, `status` and `rerun` show them as they run.
  A value is masked up to the end of its word, also with spaces, commas or quotes in it, and the whole name of
  an option decides: `--tokenizer` and `--max-tokens` are no secrets. Short options in one word, as in
  `curl -auNAME:PASSWORD`, are read too. The list is in `wiki/docs/VERIFY.md`.
- A failure recorded after the clock was set back is no longer hidden by an older pass with a later time, and a
  later pass now closes a failure with a time in the future.
- Do not use 1.4.0 and 1.5.0 in turn on the same task: 1.4.0 writes a shared check line again without its folder and id.
- When a Git repository is there and Git does not answer, for example because `git` is not installed,
  commands that need the local records stop with exit 2. Before, they used an empty second record in
  `.lliki-state/` and said that nothing was recorded. Projects without Git work as before.
- The agent instructions validate with one call, `lliki status --strict --json`, instead of
  `lliki doctor --strict` plus `lliki index --check`. The verdict is the same, but a missing or stale
  index exits 2, where `index --check` exits 1. Both older commands are unchanged. The instructions
  also name `lliki capture` and say to record the test command itself.
- The agent instructions take over work with one call, `lliki context --no-json` (the text view;
  with `LLIKI_AGENT=1`, plain `lliki context` prints the larger JSON), then read the task and the
  files the view names with their estimated size. The two routing lists and the focus files are
  gone, and so is the whole-file read of `wiki/wiki-rules.md`: the contracts name its new
  `Finish a task` section, which can be read alone; the prompts and the minimal example name the
  same first call and `lliki status`. The contracts got shorter: `CLAUDE.md` 6688 to 6330 bytes,
  `AGENTS.md` 2613 to 2611, `HERMES.md` 2576 to 2575, `SKILL.md` 4362 to 4358; the maintenance loop
  names `lliki task append`, `lliki status --fix` and `lliki status --strict --json` and says what to do when the user asks for other work or lliki is older than the command. A
  repository made with 1.3.0 or 1.4.0 gets the new managed text from `lliki update` and keeps its
  own text outside the managed sections. Template pack 0.15.0. The measured take-over needs three
  calls after the instructions and is at or below the 1.4.0 cost in all six situations
  (`wiki/docs/BENCHMARKS.md`). The Finish section says that `lliki task complete <id> --no-json`
  prints the reviewer block, and that `lliki task summary <id> --since COMMIT` shows what changed since the last
  review.
- The instructions agree with the commands: the skill says plain `lliki` prints the short status
  (failed or outdated checks and the next command) and the active task comes from
  `lliki context --no-json`; only a missing `wiki/` folder asks before `lliki init`, while a wiki
  that lacks only its index is repaired with `lliki update`; and finishing uses
  `lliki task complete <id> --no-json`, whose success clears the scratchpad, with a manual reset
  only without the CLI after completing.
- Plain `lliki` shows the logo in a terminal (large from 78 columns, compact below) and then a short
  status: the version, the recorded checks that failed or are outdated, the next command and four
  everyday commands. No line names the task of the scratchpad, which can be out of date: its ID and
  title are gone, and with them `lliki task complete`; when all checks are valid, or the task is
  planned, standby or blocked, or the checks cannot be read, the next command is `lliki context`. A
  pipe or agent gets the same status without the logo, and `LLIKI_NO_BANNER=1` turns the logo off in a
  terminal too. Of a private task only the number and state of its checks are shown. The four
  commands are `lliki context`, `lliki search TEXT`, `lliki task` and `lliki notes`, always the same.
  It writes nothing, stays offline and works without a wiki, Git or commits.
- `lliki --help` lists the eight everyday commands: `init`, `update`, `integration`, `tasks`,
  `context`, `capture`, `search` and `status`. `lliki --help --all` lists all of them, and every command
  still works.
- `lliki status` shows the current state in one call: the short status of plain `lliki` (the
  recorded checks that failed or are outdated, a check that says it was skipped, and `Next:`), then
  the wiki and index validation of `lliki check`. Its exit code speaks about the wiki only: a failed
  or outdated recorded check does not change it, and the text says so when one failed, is outdated
  or passed with a "skipped" mark; a run whose every counted test was skipped counts as one that
  says skipped in every count line. A sound wiki takes one line; a cut list gives the number left
  out and the command that shows all; in a folder without a wiki folder only `lliki init` is
  named, and a wiki folder without its index names the missing file in the issue list. A damaged
  recorded-check file is never dropped silently: one validator checks every field a reader uses
  (presence and type), readers say the checks cannot be read or stop with a clean error, no
  command overwrites it, and the texts of `lliki context`, the export and `task show` keep the
  fixed words without a path or error text. `--json` keeps every key of `check
  --json` and adds `short_status`, the lines of the short status. `lliki check` stays as the older
  name of the same command, without a warning, and leaves both help lists; `lliki --help` lists
  `status` in its place.
- `lliki search`, `context`, `task list` and `task counter` warn when there is no wiki instead of
  looking like an empty one. Exit codes stay the same. With `--json` the notice is in `warnings`; the
  plain `context` view prints it on stderr. "No such task" also says when there is no wiki.
- Plain `lliki context` shows what is needed to continue instead of a list of files: goal, open criteria,
  next action, blocker, commits since the last checkpoint, uncommitted files, failed and outdated checks, the last
  failed command, the decisions the task names, and files to read with their estimated tokens. When the
  task is active in another worktree it shows the state from there and the commands to take it over. The
  next action and the blocker are private local notes and are marked so; do not paste this text in public.
  `--json` keeps all its keys and values and gains `work`, without the text of these notes, and `warnings`
  when the active task is unclear. Private files, also deleted ones, are counted and not named. That view
  change left the task exports as they were. The extension contract is now 1.2.
- Plain `lliki context` says what happened since the last checkpoint, the last handover save or else the
  start of the task: its commits and the files they changed. Work that a merge, a rebase or a fast forward
  brought in, or that is on main, is counted only; a line says so when Git cannot tell. A next
  action that is still the default text is "not written", and a note that is older than a later commit or
  edit is marked, also after `task standby` and `task resume`. The last failed command now comes from captures in every worktree of the clone and from
  failed checks, and goes away when the same command passes in the same worktree or for the same task. A
  clone without local records says that none are here. Another worktree is named by its path from the
  current folder when that is shorter, and one line names the command that shows each `[cut]` text in full.
- `lliki capture` lists the failures of the other worktrees too, with their folder name; `show` and `drop`
  take `--worktree NAME`. Records of 1.4.0 stay readable. `--json` gains `other_worktrees`.
- `task standby` and `task block` no longer lose the note of a scratchpad without its `- **File:**` line: it
  is saved by its ID line, or the command refuses and changes nothing. `task resume` names the file that
  holds a text it replaced.
- Messages about damaged local records and unreadable task files no longer contain the absolute path, which
  holds the name of the home folder, in `lliki context`, the exports, `task show` and `task complete`. `task standby` and
  `task resume` name a saved text without it too; the JSON keys `handover.kept` and `handover.others` are
  unchanged. Deeply
  nested JSON or a folder in place of a record is "cannot be read", not a crash or "none recorded".
- The task export `lliki context --task` is shorter and names what it leaves out. `AGENTS.md` and
  `CLAUDE.md` are named instead of copied (`--include-instructions` copies their text). A current
  decision entry is its id, status, date, title and decision sentence, with the `lliki decisions show`
  command for the full text (`--include-decision-text` exports the whole entry); a replaced decision
  keeps its one-line "no longer in force" mark. A finished history-only section of the task (a
  repair round, review round, review follow-up, correction after, recheck after, rebase onto,
  history or earlier, also after an ordinal) is skipped and named in one line and in
  `skipped_sections` (`--include-history` keeps it), and so is a part with an open checkbox or a
  task section heading; goal, acceptance criteria, blocker, validation and result are never skipped. Every existing JSON key keeps its
  meaning; `options` gains the three flags and shortened items gain additive keys. The rule and the
  new keys are in `wiki/docs/TASK_CONTINUITY.md`.
- `lliki task summary` shows only the work of its task. It compared the branch with `main`, so on a branch
  with several tasks a reviewer saw the files of all of them. Work that a merge, a rebase or a fast forward
  brought in is counted and not listed, a completed task ends where its completion evidence says, and a line
  says so when Git cannot tell, for example in a clone or when another task ran on the same branch at the same time. `--base REF` works as before. The completion evidence
  and the notes of `task complete` about documents follow the same rule.
- `lliki task summary` also lists the changed files, those that no valid check watched (such as a new test
  file), the commands that repeat the checks, and the captured failures of the task that never passed. A
  failed or outdated check is never cut from the page. `--since COMMIT` shows only what changed after that
  commit, for a second look. `--json` keeps its keys and gains new ones. See `wiki/docs/CHANGE_SUMMARY.md`.
- `lliki task verify run --for N` links a check to acceptance criterion `N` of the task. `task summary`
  and plain `lliki context` then show each criterion with the state of its checks, and the criteria without
  one. A link is your statement: lliki does not judge it, and it is gone with any edit of the criterion
  except a tick. Without links `lliki context` is as long as before, and `task summary` says in one line how many
  criteria have none. Links stay on this machine. See `wiki/docs/VERIFY.md`.
- Plain `lliki context` no longer counts list items in code blocks, or in a `Result` that lliki wrote
  below the criteria, as acceptance criteria.
- `lliki task complete` ends with a short text to copy for the reviewer: commit range, open points and the
  summary command. With `--json` it is in `review`.
- Before the first commit or outside Git, `task complete --not-verified` completes with a warning that
  no evidence was written. An explicit `--base` still requires a commit.
- `lliki index` and `lliki append` are the older names of `lliki status` (with `lliki status --fix`
  to refresh every folder index) and `lliki doc append`. Both still work with the same options,
  output, JSON and exit codes, without a warning, and leave `lliki --help --all`; their own `--help`
  names the new form, and COMMANDS.md names each once as an older name. `lliki doc append` now
  accepts every target of `lliki append` (a path, a note, exploratory, task or document name, a task
  id, `decision` or `lesson`); `lliki append` keeps its own name rule. This is stricter than today:
  `doc append` resolves a short name by the doc rule — an exact name in `wiki/docs/` wins over
  matches elsewhere that are only part of a name, and it is refused, naming the candidates and
  writing nothing, when two matches are exact, when all matches are partial and lie in different
  folders, and when `wiki/docs/` has only a partial match while the exact match lies elsewhere. The
  words `decision` and `lesson` count as exact names of the record logs, so a document that matches
  the word is refused with the log. Hints for people name the new form where it does the same
  (`lliki status --fix`, `lliki doc append`); `fix_command` keeps its value (`lliki index <folder>`,
  `lliki update`, `lliki doc reviewed <path>`, `git rm --cached <path>`) and still repairs its
  finding. `lliki status --fix` exits 1 or 2 while other problems remain; `lliki index` exits 0
  after a good refresh. With only `wiki/wiki-index.md` missing, the short status of `lliki status`
  and plain `lliki` says `wiki/wiki-index.md is missing.` and `Next: lliki update` (not the false
  `No lliki wiki in this folder.`), the same command as the doctor hint, which restores the file
  without a question (`lliki init` asks on a terminal); a folder without a `wiki/` folder still
  says `lliki init`. An ID-like name only matches inside `wiki/docs/` by part of a name, a
  symlinked document there and a damaged generated region (the error names the index file to repair
  first) are refused and named, an unreadable task file blocks only an ID-like name, and a refusal
  of `doc append` counts a private note without naming it (`and 1 private note (give its path to
  write there)`); `lliki append` keeps its output.

### New

- `tests/bench_handover.py` measures, without running an agent, what six fixed handover situations cost, including one at real-project sizes: asked and assumed calls, bytes and an estimated token count (`characters / 4`) for the calls the agent instructions ask for, the characters of each call, and which of nine facts are present in the output. One call list exists per contract version (`1.4.0`, `1.5.0`) and is chosen by the measured contract; `--profile NAME` forces one. `--ref` repeats it on another commit of lliki, `--sizes REF` prints the sizes read from a commit; the 1.4.0 baseline is in `wiki/docs/BENCHMARKS.md`.
- `lliki task -n "Title" --start` creates and starts a task. `lliki task new "Title" --start` does the same.
- `lliki capture -- COMMAND` runs a command and keeps it when it fails: command, exit code and the end
  of its output, on this machine only, with recognizable secrets masked. The entry says when the same
  command passes later; exit code 0 does not count when the test summary reports failures.
  `lliki issues new --from-capture N` turns one into a known issue, and `task complete` names what still
  fails. `lliki integration install claude --capture-hooks` records failures in the background;
  `lliki capture record` does it for other agents' hooks. See `wiki/docs/CAPTURE.md`.
- One lliki skill for every agent: `npx skills add brunofbloq/lliki`. `lliki integration install claude`
  installs the same text. `lliki update` refreshes the text of an older copy in `.claude/skills/lliki/`
  and keeps its description and other front matter.
- The task ID is optional in `task verify run`, `status`, `rerun` and `contrast` and in `task summary`:
  without it they use the task that this worktree's scratchpad names, and print its name. Without exactly
  one such task they stop and list the tasks marked active; they also stop when it is completed or
  cancelled. A check number still needs the ID, and so does `task verify forget`.
- `lliki context --task ID --include-private` shows the current state and next action in Markdown too. Markdown
  and JSON report their size separately from the item budget.
- `lliki context` warns when a linked file is missing, and when notes match the task by title, tags or
  headings but were left out. That warning gives the commands to find and export the notes. Notes are
  still not exported automatically, and a private one is named only with `--include-private`.
- `lliki search` marks a replaced decision or lesson as `SUPERSEDED`, and quotes the entry in force unless
  the replaced one matches more of your words. `decisions search` and `lessons search` name the entry that
  replaced it. An entry replaced only in part stays in force. `search --json` gains `entry`, `entry_status`,
  `superseded_by` and `superseded_target_replaced`. Scores and order are unchanged.
- `lliki check --fix` refreshes folder indexes before validation. Plain `check` stays read-only.
- `lliki doc` has `new`, `list` and `show`, and `lliki explore` has `show`, for example `lliki doc show api`.
- `task append`, `explore append` and `doc append` take Markdown as text, `--stdin` or `--file PATH`, with
  the rules of `lliki append`. `task append` takes a task ID or full file name.
- `lliki lessons sync` and `lliki task evidence refresh ID` also work as `lliki learning sync` and
  `lliki task evidence capture ID`.
- New guide `wiki/docs/FIRST_USE.md`: install, task and handover in five minutes, for Bash and PowerShell.
- PyPI lists lliki as `Production/Stable` instead of `Alpha`; it has been stable since 1.0.0.

### Fixed

- `lliki task verify run --shared` and `rerun` write no line into the file of a private task, and say so. The
  `shared` key of a check is true only when the task file has its line, and the completion evidence names
  "Recorded checks" only then. The new key `share` says that `--shared` was asked for.
- One rule decides what fenced code is, that of CommonMark, in every command that reads sections, headings,
  criteria, links, records or markers. Before, a block of four backticks could end at three, or a block of
  `~~~` at a line with text after it, and what followed was read wrongly. A block that is never closed hides
  the headings after it.
- A goal, criteria, next action or blocker that a code block hides is no longer called "not written".
  `lliki context`, `task summary`, `task complete` and `task verify` say "cannot be read" with the line where
  the block opens, and `lliki context` still shows the next action and blocker that stand in it. `lliki doctor`
  reports `unclosed-code-block` for the scratchpad and task files. Starting a task keeps such a scratchpad, and `standby`, `cancel` and
  `complete` say that its notes went into the saved handover as they stand.
- Acceptance criteria may be indented by up to three spaces. Criteria that are written but are no list (a table, a
  quote, plain text), or whose heading is indented or underlined, are named with their line and no longer called
  "none written". A group with a title such as `### Validation` counts like any other.
- One rule says where the sections are that lliki keeps in a file, for every command and every file. A marker counts
  with up to three spaces before it, and comes back to the margin when its section is written. Inside code or a quote
  it is an example. When a marker stands elsewhere, has no partner, is there twice, lies inside or across another
  section, or is misspelled (a missing `>` too), no command changes any part of that Markdown file, and the message names the file, the lines and
  the repair. A command that changes several files asks for all of them first, so a refused `task complete` changes
  none. Only `update` goes on without the README section, with a warning. Before, some commands added a second copy or
  overwrote the section inside. A file that begins with a BOM keeps it, and its first marker counts. `task summary`, `lliki context` and `task verify status` still show the
  results they find there, with a warning, and `lliki doctor` reports `damaged-managed-markers`.
- The completion evidence of a task without local checks names "Recorded checks" only when a line there can be read.
- Two recorded checks with the same number, for example after a merge by hand, count as damage. Before,
  `task verify forget` removed both.
- In a shallow clone, `task summary` and the completion evidence listed every file of the repository as
  work of the task. They now leave out the commit at the cut and name `git fetch --unshallow`.
- A Markdown file that ends in `.MD` or `.Md` is found by every command. Before, `lliki doctor --strict`
  passed with a tracked private one. It can now appear in an index: run `lliki index`.
- A list of known issues or a handover save that cannot be read is named, not treated as empty.
- `lliki doctor` and `lliki check` now warn `doc-missing-link` for an ordinary relative Markdown link or
  image in a shared wiki document whose target does not exist, such as `[the guide](missing-guide.md)` or
  `[two](../docs/gone.md)`, whatever the file extension, with a query cut off before looking. They cover
  every shared wiki document, not only `wiki/docs/`, and a link target is no longer reported as
  `doc-missing-path` as well. Code (including lines indented by four spaces or a tab), HTML comments,
  examples, placeholders, web and mail links, pure anchors and reference-style links are not checked, a
  destination with parentheses is not read, the existence of an anchor is not checked, and a link that
  leaves the repository is not followed. A missing target that Git ignores, one in `wiki/raw` and one under
  `wiki/notes/` are silent. Names are compared by exact case and Unicode form (NFC and NFD are the same) on
  every system. A private note keeps its name in a message about itself and is hidden in a message about
  another file. `--strict` can fail on links that were silent before.
- A saved task handover could be lost. After `task resume --from-worktree`, the advised `task standby` in
  the source worktree overwrote the newer text saved by the other one. Different texts are now both kept,
  `resume` restores the newer one, and the output names the file with the other.
- `lliki task verify contrast` in a pre-commit hook could change the commit: it could empty it, and a check
  that runs `git add` put the old code in it. The check now runs without the hook's Git variables, so its
  Git commands use the temporary checkout of the old code.
- `task resume --from-worktree` and `task show` accepted an unrelated repository that sits where a deleted
  worktree was. `resume` also followed a linked `wiki/` or `wiki/tasks` in the source worktree; it now
  refuses it, like a linked scratchpad.
- Worktrees made with `git worktree add --relative-paths` were not recognised.
- `lliki check --strict` could fail only because a local `.claude/` folder exists, as Claude Code creates in
  a worktree. Paths under `.claude/` are no longer checked.
- `doc-backing-changed` compares the file with its content in the reviewed commit. It no longer warns after
  a revert, squash or amend that leaves the same content, reads brackets in a path literally, and sees a
  difference when that commit is on another branch. A `backed-by` marker inside inline code is ignored.
- Brackets in task titles no longer break links in the tasks index.
- `decision-supersession-unmarked` misses fewer sentences that replace a decision and warns less
  on ordinary prose. It knows `replaces` with the decision as its direct object, a target on the
  next line of the same paragraph or list item, and sentences with an unrelated `no` or `not`, and
  credits `DEC-003 supersedes DEC-001` to DEC-003. It is an allowlist: only an allowed subject in a
  main clause counts, so conditions, questions, options and negated or limiting wording stay quiet,
  as do code, comments and the `Options considered` field. Partial replacements still warn. It is
  still a text heuristic and stays silent when in doubt.
- `lliki init --agent claude` creates `CLAUDE.md` but not the Claude skill, and did not say so. It now names
  the command that adds it, `lliki integration install claude`. `--integrate claude` installs both.
- Example paths in `wiki/docs/SESSION_IMPORT.md` and `wiki/docs/CONFIGURATION.md` use neutral names.
- No command waits forever when the scratchpad or a task file is a FIFO (named pipe). `doctor`, `check`,
  `context`, `update`, `index`, `search`, `capture`, most `task` commands and the agent hooks did. The
  message names the file by its path in the repository and says to move it aside or delete it; a name
  that may be private is cut to `TASK-002*.md`. Exit codes are those for a file without read permission.
  Task commands that skipped such a task file without a word, such as `task list`, now exit 2.
- `lliki issues new` could give the number of a resolved issue again when the task file that names it could
  not be read. It now stops with exit code 2.
- Ctrl+D at a question of `lliki init`, `lliki templates sync`, at "Run them?" of `task verify rerun`
  and `task verify contrast`, or at the `Title:` and section questions of `task new --template` printed
  a Python traceback, or left the wiki half written, or created an empty task. Like Ctrl+C it now
  prints "Cancelled." on standard error and exits 130, with nothing written: questions about an
  existing managed file come before the first write. Text followed by Ctrl+D without Enter is a cancel
  too, never the default answer, while a piped answer without a final line break still works. `notes
  new` and the other readers of free text keep Ctrl+D as the end of the text; `wiki/docs/COMMANDS.md`
  names them.

### Known issues

How to reproduce each one and what to do instead is in `wiki/tasks/known-issues.md`. New in 1.5.0:

- KI-014: a count of more than 4300 digits in "Recorded checks", possible only after an edit by hand, stops `lliki context`.
- KI-016: markers in `wiki/wiki-index.md` that are moved in by 2 or 3 spaces are refused. Move them to the margin.

Also in 1.4.0:

- KI-012, KI-013, KI-015: a recorded failure can be lost when the same command fails again while an issue is made
  from it, when more than 50 failures are captured, or when a second copy of its line arrives during a check.
- KI-017, KI-019, KI-020: a completed standby or blocked task leaves its note in the scratchpad; `lliki task start`
  drops an own section of an inactive scratchpad without a copy; Windows line ends there are changed.
- KI-018: `lliki update` takes over a `wiki/` folder of another tool and renames its `index.md`.
- KI-021, KI-022: two starts at the same moment can both succeed, and a killed command can leave a lock for an hour.
- KI-023, KI-024: an issue number can be given twice across worktrees, and an ID with more than 4300 digits stops its list.
- KI-025: a tasks index that was committed while a task was active is stale in a clone.

## 1.3.0 - 2026-12-28

- `lliki task verify run TASK -- COMMAND` records a check: command, exit code,
  commit and a hash of each repository file the command read. `verify status` says
  whether the result is still `valid`, `outdated` or `failed` without running
  anything, `verify rerun` repeats the ones that are not valid after showing the
  commands, and `verify forget` drops a record. Files read by Python commands are
  detected; other commands watch every file unless `--watch PATH` names them.
  Records stay in the Git directory and never hold command output; `--shared` adds
  one line to the task file. See `wiki/docs/VERIFY.md` and DEC-058.
- `lliki issues` lists, adds, shows and resolves known issues, and
  `lliki task new --from-issue KI-003` creates the task that fixes one. An issue
  stays listed until `lliki issues resolve` records the fix in a task. See DEC-059.
- `task show` and `lliki context --task` show the number of recorded checks per
  state, and `task complete` advises when one is failed or outdated, or when a
  known issue the task was created for is still listed.
- `lliki task complete` writes the completion evidence into the task file: the
  commits since `task start`, each changed file with its Git hash, the recorded
  checks and what was not verified (`--not-verified`). `lliki task evidence capture TASK-001`
  writes it again, for example for a commit range. `task verify status` names the
  files that changed since. See `wiki/docs/TASK_CONTINUITY.md` and DEC-062.
- `task complete` warns when a task describes a validation but has no recorded check.
- `lliki task summary TASK` prints a short Markdown page for the reviewer of a
  change: goal, decisions, recorded checks and whether they still hold, what is
  missing, open known issues and the size of the change. It runs no check. See
  `wiki/docs/CHANGE_SUMMARY.md` and DEC-060.
- A task can list the paths it may change in an `Allowed Paths` section. The
  summary then names every changed file outside them.
- `lliki task verify contrast TASK` runs a recorded check on the code from before
  the change with the new tests, in a temporary worktree, and reports for each new
  `unittest` or `pytest` test whether it fails, passes or cannot run there. A test
  that passes there protects existing behaviour but does not show that the change
  works. See DEC-061.
- Context export: a task that links `wiki/decisions.md` or
  `wiki/lessons_learned.md` no longer pulls in the whole log, which could use the
  entire budget and push out the decisions the task names. Only entries named by
  id are exported; the log is listed under `omitted` (reason `record-log`) and
  `--include` still exports it. See TASK-103 and DEC-057.
- Context export: current decisions, known issues and lessons named by the task
  come before linked documents. A decision whose Status starts with `Superseded`
  is one line with that Status instead of its replaced text, and is never ranked.
  Omitted entries show their title.
- Context export: a task that names `KI-001` gets that known issue and no other
  one. An id that is not listed is a warning.
- Context export: the commented template entry of a new `decisions.md` is no
  longer exported as a decision.
- `doctor` warns `duplicate-record-id` for the known-issues list too, and
  `known-issue-missing` when an unfinished task names an issue that is not listed.
- Wiki rules: while testing, agents log confirmed problems outside the task in the
  known-issues list with steps to reproduce, and never a security hole.
- Agent contracts and wiki rules name `task verify`, `task summary`, `lliki issues`
  and the completion evidence. Template pack 0.12.0 carries this through
  `lliki update`.
- Fixed: a shared evidence list at the end of a task with top-level headings was
  counted as part of its Result, so `task complete --result` was refused.

## 1.2.0 - 2026-12-26

- Task lifecycle commands preflight every file they will write before the first
  change. A symlinked (or other non-regular) scratchpad, task file, tasks index,
  handover snapshot or switched-out task now refuses the whole command with
  `unsafe-target` (exit 1 instead of a generic exit 2) and leaves the tree
  unchanged, so `lliki task start` no longer marks a task `active` and then fails
  on the scratchpad. The message says what to do (copy the content, replace the
  link with a regular file, rerun; hand over with `standby`/`resume`). See
  TASK-097 and DEC-050.
- Linked worktrees: `standby` in one worktree and `start`/`resume` in another
  already restore the handover (snapshots live in the Git common directory);
  this is now tested and documented. A task left active in another worktree
  without a standby is now named: `task show --json` gains
  `active_in_other_worktrees` (text output adds a line), and an activation that
  leaves the task active elsewhere warns with the `standby` step. Nothing is
  copied, linked or refused; scratchpads stay per worktree. See TASK-098 and
  DEC-051.

- Lessons may carry an optional `Type` (`pitfall`, `failed approach` or
  `confirmed behaviour`; other spellings are normalized and unknown values are
  refused with nothing written). `lliki lessons new --type` sets it and
  `lliki lessons list --type` filters; untyped lessons stay valid and the JSON
  adds a `type` key only to typed lessons. Decisions do not take `--type`. See
  TASK-099 and DEC-052.
- `wiki/tasks/known-issues.md` is one list of open issues that no task owns.
  An entry leaves it only when resolved; handovers and task files link to it.
  It is a new managed create-only file (template pack 0.4.0 to 0.6.0): run
  `lliki update` in existing repositories to create it. Until then `doctor`
  reports `missing-file` as a warning, so plain `doctor` still exits 0 (other
  missing managed files stay errors). The file is ignored by the task loader.
- `doctor` warns `doc-missing-path` for a repository path named in `wiki/docs/`
  that does not exist, and `decision-supersession-unmarked` when a decision says
  it supersedes another whose Status does not say so. Negated mentions ("supersedes
  nothing from DEC-001", "we do not write `supersedes DEC-001`") are not counted.
  Both are text heuristics: examples, historical wording, fenced code, placeholders
  and globs are skipped,
  and mismatches between a document and the code are not detected.
- `lliki task complete` returns advisory notes (`advisories` in the JSON result,
  `NOTE:` lines in text) for maintained docs that name a file the task changed
  or still have unticked checkboxes. Nothing is edited.
- Wiki rules: progress and status wording belongs only in task files, the tasks
  index and the scratchpad; superseded decisions are marked in their Status.
  Six partially superseded decisions (DEC-005, DEC-009, DEC-017, DEC-035,
  DEC-042, DEC-047) are marked, and stale repository statements in
  `wiki/docs/` (DESIGN, docs-index, SAFETY, TRIAL_EVIDENCE,
  IMPLEMENTATION_CHECKPOINTS) are corrected.

- Decisions give a reason for every rejected option: `Options considered` is
  written `Option — why not: reason`, options separated by `; ` (a reason is written without `; `), and the chosen
  option goes in `Decision`. `lliki decisions new --options` refuses an option
  without a reason, or with `; ` inside it (exit 2, nothing written). `lliki doctor` reports an option
  without a reason as advisory `info` (`decision-option-without-reason`) only in
  an entry that already gives reasons for some options; existing entries are not
  rewritten and `--strict` is unaffected. The template, the managed rules and the
  header of `wiki/decisions.md` show the format; template pack 0.6.0 carries the
  rules to existing repositories through `lliki update`. DEC-050 to DEC-053 were
  rewritten in this form, and DEC-054 records the rule. See DEC-054.

- Explicit takeover: `lliki task resume TASK --from-worktree PATH` copies another
  linked worktree's unsaved scratchpad into this one, labelled as unsaved and
  possibly outdated. The source's uncommitted files are listed by name, never
  copied; this worktree's own saved handover is kept and any unsaved local
  content is preserved first. The source is never changed. A PATH that is not a
  linked worktree of this repository, this worktree itself, a symlinked or
  non-regular source scratchpad, or one that does not name the task is refused
  (exit 1, nothing changed). It is never automatic, and the flag is only for
  `resume`. See TASK-100 and DEC-055.

- The wiki rules and the agent contract (`CLAUDE.md`) say to update the scratchpad after each
  meaningful step, so a stop leaves a current task reference, state and next action. Template pack
  0.7.0 carries the rule to existing repositories through `lliki update`. See TASK-101.

- A maintained statement can name the file that backs it with an HTML comment
  reading `backed-by: path[, path]; reviewed: COMMIT` placed after the statement.
  `lliki doctor` warns `doc-backing-changed` when a named file changed after COMMIT
  (committed or uncommitted) and `doc-backing-missing` when a named path does not
  exist; an unknown COMMIT is reported as information. Only explicit markers are
  read; the marker records a person's check and does not verify the statement.
  Template pack 0.8.0 carries the rule through `lliki update`. See TASK-102 and DEC-056.
- A FIFO, device or oversized file named as a task file no longer blocks
  `task show` or `task start`. In this worktree and in other linked worktrees only
  regular files are read as task records or foreign task files, and foreign reads
  are size-bounded; a special file is skipped.
- `wiki/docs/lliki-demo-cheatsheet.md` is a short cheat sheet for demonstrating
  lliki, linked from `wiki/docs/docs-index.md`.

## 1.1.0 - 2026-12-24

- Reorganized documentation and examples, and made the `ccc` agent skill
  local-only: moved the root `docs/*.md` pages (`BENCHMARKS`, `COMMANDS`,
  `CONFIGURATION`, `INTEGRATIONS`, `OBSIDIAN`, `SAFETY`, `TRIAL_EVIDENCE`)
  into `wiki/docs/` and the root `examples/` tree into `wiki/docs/examples/`,
  updating repository, test, packaging (`MANIFEST.in`) and relative links.
  The `wiki/docs/examples` fixture tree is excluded from wiki indexing,
  doctor, doctor's repository inspection, search, context collections and
  append short-name resolution so its nested `minimal-repo/wiki` does not
  create indexes or diagnostics in this repository. The local
  `.agents/skills/ccc/` skill and its `skills-lock.json` are no longer tracked
  (both stay in the checkout through `.git/info/exclude`).

- Pruned the `wiki/` traversals behind folder indexes and `doctor`:
  `indexing.iter_wiki_dirs` and the two doctor document loops (main loop and
  `_check_orphans`) now walk with `os.walk(..., followlinks=False)` and prune
  excluded trees in place instead of listing the whole tree with `rglob` and
  filtering afterwards, so excluded trees are never entered. Each function
  keeps its own exclusions: hidden folders (including `.backup`) are pruned as
  whole subtrees by `iter_wiki_dirs`, which also no longer lists symlinked
  folders (previously only the hidden folder entry was dropped, so e.g.
  `wiki/.hidden/sub` was still listed and reported as a missing folder index);
  the doctor main loop still scans `templates` and hidden folders other than
  `.backup`/`raw`, and the orphan check still scans hidden folders and nested
  `notes/templates` or `notes/raw`. Doctor document discovery is sorted by
  path, and a folder named `*.md` is traversed instead of being read as a
  document.

- Fixed UTF-8 BOM handling in the three legacy front-matter readers
  (`tasks.parse_frontmatter`, `indexing.frontmatter_value` and
  `doctor._frontmatter_data`): a single leading BOM is now stripped before the
  legacy line parser, so BOM-prefixed front matter (including BOM + CRLF files)
  parses exactly like its BOM-free twin. The shared compatibility helper in
  `frontmatter.py` keeps every other legacy behaviour unchanged — quotes and
  escaped/doubled quotes, flow/block lists, inline comments, empty/unclosed
  blocks, duplicate-key precedence (last-wins for tasks/doctor, first-wins for
  indexing), block scalars and invalid UTF-8 errors. Added characterization
  tests for all 31 Phase 0 front-matter matrix cases.

- Fixed content loss when creating a note, task or exploratory document from a
  long single-line first text line: the line is still truncated for the title
  (80 chars at a word for a plain line, 120 for an H1), but when the title was
  truncated or rewritten the full original line now stays in the body instead
  of being deleted.

- Fixed the `lliki context --format markdown` header claiming private content
  was excluded while `--session FILE` embeds the selected raw session file
  verbatim. With a session item the privacy note now says private wiki content
  is excluded unless `--include-private` was given and the explicitly selected
  session file is included verbatim; the no-session header is unchanged.

- Tightened the P2 benchmark fixture and guard methodology. `tests/bench_cli.py`
  now normalizes the temporary fixture base path in raw, forward-slash and
  JSON-escaped forms (so JSON payloads with Windows backslashes normalize on
  any platform) and bounds the normalized output consistently; paired
  baseline/current comparisons now check all timed pairs for identical stdout,
  stderr and exit code and require repeat stability on both sides instead of
  comparing only the last pair. `wiki/docs/BENCHMARKS.md` now states what
  `tests/test_gitinfo_overhead.py` actually asserts (one combined
  `git rev-parse` for `git_info`, in-scope cache reuse and one combined
  `rev-parse` per `task show` invocation, not every benchmark command's Git
  call count) and clarifies raw byte counts and the all-run comparison method.
  No runtime behavior changed.

- Fixed `lliki version --json` being ignored and `LLIKI_AGENT=1` not applying
  its JSON default to `lliki version`: `version --json` now prints the stable
  version document (`schema_version`, `version`, `extension_contract`) shared
  with `version --contract --json`, `--pretty` indents it, and under
  `LLIKI_AGENT=1` `lliki version` defaults to compact JSON while `--no-json`
  restores the `lliki <version>` text. Plain `lliki version`, `lliki --version`
  and the `version --check`/`--contract` text output are unchanged.

- Clarified documentation to match actual behavior: `EXTENSIONS.md` section 6.3
  no longer claims every provisional result exposes `ok`/`changed_paths` (and
  drops `config show` from that provisional list because it is Stable),
  `wiki/docs/COMMANDS.md` describes the nested `doctor` report of `lliki check`,
  `new` creation wording no longer implies `lliki doc new` (`lliki doc -n`
  only), and the README environment table now lists
  `LLIKI_CONTEXT_MAX_TOKENS`.

- Fixed the non-interactive guard (`LLIKI_NO_INPUT=1`, `LLIKI_AGENT=1` or
  `--non-interactive`) hanging when an explicit stdin input was selected on a
  terminal: `note`/`task`/`explore` `-n`/`new --stdin` and `doc -n --stdin`,
  `append --stdin`, `notes append --file -`, `templates new --stdin` and
  `decisions`/`lessons new --stdin` now exit `2` with an actionable message
  before reading the terminal or writing anything. Piped stdin still works
  under the guard, and behavior without the guard is unchanged.

- Fixed explicit output-flag precedence when `--json`, `--no-json` or
  `--pretty` is placed before a subcommand. Nested subparsers no longer reset
  an explicit parent flag with their own defaults, so
  `lliki notes --no-json list`, `lliki tasks --json list`,
  `LLIKI_AGENT=1 lliki notes --no-json list` and
  `LLIKI_AGENT=1 lliki tasks --pretty list` now behave the same as placing the
  flag after the subcommand: explicit `--json`/`--no-json`/`--pretty` first,
  then the `LLIKI_AGENT` profile default, then the command default. Commands
  where only a child (or no command) accepts `--json` keep their existing
  behavior; exit codes, JSON schemas and human output are unchanged.

- Added a deterministic CLI benchmark fixture and output regression guard for
  the P2 performance work. `tests/bench_cli.py` (not collected by discovery)
  builds a deterministic seeded temporary repository, runs representative
  read-only commands (`tasks list --brief`/`--json`, `context --task ... --format
  json`, `doctor --json`, `index --check --json`, `search ... --json`,
  `learning sync --json`, `version`, `--help`) and reports median wall time,
  UTF-8 stdout bytes and a characters/4 token estimate, with repeat runs and
  alternating paired comparisons between `git archive` copies of two refs under
  isolated `TMPDIR`/`GIT_CEILING_DIRECTORIES`/`LLIKI_HOME`.
  `tests/test_benchmark_guard.py` guards repeated-output determinism, JSON
  shapes and output-byte bounds without timing assertions, and checks that
  `LLIKI_AGENT=1` defaults equal the explicit JSON output. Method, limitations
  and the consolidated P2-12–P2-15 before/after results are recorded in
  [wiki/docs/BENCHMARKS.md](wiki/docs/BENCHMARKS.md); on this Linux/Python 3.14.10/Git
  2.56.1 machine, median wall time from `6aa604f` to `ceb6759` fell 15.2–37.1 ms
  across the nine commands with identical outputs, while `LLIKI_AGENT=1`
  changed default human commands to compact JSON without a measured wall-time
  change and increased their bytes (+183 to +2141). P2-15 adds only fixture,
  guard tests and documentation; no runtime change.

- Added an opt-in output-aware agent profile, `LLIKI_AGENT=1`: one environment
  switch enables the non-interactive guard (as `LLIKI_NO_INPUT=1`, including
  off-TTY update-check suppression), defaults every command that accepts
  `--json` to compact single-line JSON, and keeps the documented
  `lliki context` budget/config precedence (`--max-tokens` >
  `LLIKI_CONTEXT_MAX_TOKENS` > `context.max_tokens` > built-in 6000) with the
  default budget applied when nothing overrides it. Explicit flags win:
  `--no-json` restores human-readable output, `--json`/`--pretty` keep machine
  output, and `--format markdown` or `--max-tokens` still override context
  defaults. Truthy values are `1`, `true`, `yes` and `on`; an unset, empty or
  false value leaves every existing human default, output, prompt and budget
  unchanged. The profile is a pure environment switch: no state, daemon or
  network request.

- Reduced CLI startup time by deferring imports that common commands do not
  need. `lliki.__version__` resolves on first access instead of importing
  `importlib.metadata` at package import; `lliki.core.updatecheck` imports
  `urllib.request` only when a network check runs; `lliki.cli` imports the
  welcome banner helpers on the no-command path; and command-only modules
  (`contextexport`, `creation`, `doctemplates`, `exploratory`, `notes`,
  `append`, `update`) load inside their commands. `--version`, `version`, the
  banner and all command output stay identical. The interactive PyPI update
  notice also stays off for `--json` and agent (`LLIKI_NO_INPUT=1`) runs even
  on a terminal, so they never write the launch cache or make a network
  request. Measured on Linux, Python 3.14.10 (20 alternating paired CLI runs
  per command against the previous commit): median `import lliki.cli` fell
  from 84.1 ms to 63.5 ms, and end-to-end median startup fell 17.2–28.5 ms
  (`task list --json` 142.7 → 116.7 ms, `context` 137.7 → 117.3 ms, `search`
  144.7 → 119.2 ms, `doctor --json` 297.8 → 269.3 ms, `index --check --json`
  143.6 → 120.3 ms, `version` 139.3 → 122.1 ms) with identical exit codes.

- Reduced Git subprocess overhead in root discovery and repository helpers.
  `git_info()` now resolves the top level, common directory and
  `info/exclude` path with one combined `git rev-parse` call instead of three,
  and a CLI invocation reuses that result across helpers (for example list,
  context, task show and doctor commands). Worktree, nested Git boundary,
  explicit `--root` and non-Git wiki behavior are unchanged, and direct library
  callers outside a CLI invocation still read fresh Git state. On a seeded
  repository fixture (Linux, Python 3.14.10, Git 2.56.1; 20 alternating paired
  CLI runs and 31 in-process dispatches per command), Git invocations dropped
  from 3 to 1 for `tasks list --brief`, `notes list --brief`, `search --json`
  and `index --check --json`, from 6 to 1 for `context --task ... --format
  json`, and from 9 to 1 for `task show ... --json`; `doctor --json` dropped
  from 9 to 4 (the remaining three are distinct `git ls-files` queries).
  `git_info()` median time fell from 5.38 ms to 1.71 ms, in-process command
  dispatch improved by 3.4–14.5 ms, and end-to-end paired median wall time
  improved by 3.1–19.9 ms with identical exit codes and stdout lengths.

- Added read-only `lliki check [--strict] [--json]`, a combined validation
  convenience that runs `doctor` and `index --check` together and returns one
  structured result (`schema_version`, `root`, `ok`, plus the unchanged
  reports nested under `doctor` and `index` with their validation hints) and
  one exit code: `0` pass, `1` index missing/stale/broken, `2` doctor errors
  or warnings under `--strict` (doctor takes precedence). It writes nothing
  and takes no locks, composes the existing `doctor`/`index --check` logic
  without changing their commands, schemas or exit codes, and with `--json`
  emits the existing `doctor-errors`, `doctor-strict-warnings` or
  `index-stale` structured error object on stderr on failure.

- `lliki context --task ... --format json` now adds two optional, additive
  top-level objects and never changes the Markdown export or existing keys.
  With `--include-private`, `resume` carries the local handover context of the
  selected task: `source` (`scratchpad` or `handover`), `summary` (the
  `## Current State` section) and `next_action` (the `## Next Action` section)
  when they are non-empty and not placeholders, plus `path`/`active_task` for
  the active scratchpad or `saved_status`/`reason` for a saved handover
  snapshot. The key is absent when the scratchpad is inactive, belongs to
  another task, no handover exists, or `--include-private` is not given
  (scratchpad and handover text are local content; an unreadable handover file
  is ignored). With `--session FILE`, `session` reports `basename` (never the
  directory), `start_line`, `pointer` (`-b` value or `null`) and `whole_file`
  (true when the export starts at line 1, so `-b` resolving to line 1 counts).
  `--session` metadata needs no `--include-private` (the flag is its own
  consent) and the `session` item keeps its existing fields.

- `lliki context` task exports can now take their default token budget from
  user config `context.max_tokens` (built-in 6000, `0` = unlimited) or the
  `LLIKI_CONTEXT_MAX_TOKENS` environment variable; explicit `--max-tokens`
  still overrides both (precedence: CLI > env > config > built-in 6000).
  Values must be non-negative integers; an invalid `context.max_tokens` or
  `LLIKI_CONTEXT_MAX_TOKENS` exits 2 with a clear error. Existing behavior is
  unchanged when neither is set, and `lliki config set|show|validate` cover the
  new key.

- Added additive `--limit N` and `--brief` options to the list commands for
  `tasks`, `notes`, `explore`, `decisions` and `lessons` (including bare
  category commands). `--limit N` keeps at most `N` items after the existing
  filters and ordering (`0` = all; a negative value exits 2 with
  `--limit must be 0 (all) or positive`; a non-integer is a usage error).
  Truncated text footers append `(showing N; use --limit 0 for all)`; `--json`
  for tasks, notes and exploratory documents adds `returned` and `truncated`
  only when `--limit` is supplied (decisions and lessons already had them).
  `--brief` reduces each item to stable compact fields in text and JSON
  (tasks: `id`/`status`/`title`/`path`; notes and exploratory:
  `path`/`created`/`title`; decisions: `id`/`date`/`status`/`title`; lessons:
  `id`/`date`/`title`) without changing the JSON envelope. Default text and
  `--json` schemas are unchanged when the new options are absent. On
  representative seeded lists `--brief --json` reduced bytes by 15–49% and
  `--brief --json --limit 3` by 67–84%; brief text removes padding, flags and
  reasons but includes the path, so its size depends on the default line.

- `lliki task complete` can record the task's concise Result and Validation
  summary in the same command with `--result TEXT`/`--result-file FILE` and
  `--validation TEXT`/`--validation-file FILE`. Empty sections are filled under
  their existing heading (a missing section is appended as `## Result` /
  `## Validation`), identical content is an idempotent no-op, and a section
  that already has different content is refused (`summary-conflict`, exit 1)
  instead of being overwritten. Missing, empty, directory or non-UTF-8 files
  and duplicate target headings exit 2 with nothing changed. Without summary
  options the lifecycle behavior and `--json` output are unchanged; with them
  `--json` adds a `summary` object for the supplied fields and `--dry-run`
  previews the same actions without writing. Completion still never verifies
  acceptance criteria or validation (`validation_checked` stays `false`).

- Added a concise LLIKI maintenance loop to the managed agent contracts
  (`AGENTS.md`, `CLAUDE.md`, `.hermes.md`) and a `maintenance-loop` entry for
  `lliki prompt`. It lists the canonical commands for creating/starting a task
  (`lliki task -n ... --json`, `lliki task start`), exporting context
  (`lliki context --task ... --format json`), creating docs (`lliki doc -n`),
  recording decisions and lessons (`lliki decisions new` / `lliki lessons new`),
  appending a task result (`lliki append TASK-... --heading Result --file ...`),
  completing a task (`lliki task complete --json`), and validating with
  `lliki doctor --strict --json` and `lliki index --check --json`, plus
  non-interactive (`LLIKI_NO_INPUT=1` / `--non-interactive`) and compact
  `--json` usage. It states that ordinary wiki Markdown is edited directly
  under repository rules while the CLI handles IDs, records, locks, indexes and
  validation. Existing repositories receive the updated managed content through
  `lliki update` (or `lliki templates sync`).

- Validation output now suggests the next action: every `doctor --json`/`doctor
  --stale --json` issue carries a stable `hint` and, where a single command
  repairs it, `fix_command` (for example `lliki index tasks`,
  `git rm --cached <path>`, `lliki update` or `lliki doc reviewed <path>`);
  `index --check --json` adds a top-level `hints` array (`code`, `path`,
  `hint`, optional `fix_command`) for missing or stale indexes and broken
  links. Hints are additive: existing keys, issue codes, read-only behavior,
  `doctor --strict` (warnings still exit 2) and exit codes are unchanged, and
  non-JSON output appends the hint where useful.

- Unified machine-readable output: `--json` is now compact single-line JSON by
  default, with `--pretty` on every command that accepts `--json` for indented
  output. New `--json` coverage was added to `learning sync`, `init`,
  `config path|init|validate|set`, `templates export|validate|path|new|import|set-default`,
  `notes show|append`, and `prompt list|show`. Mutation and validation results
  add stable fields such as `ok` and `changed_paths` without removing existing
  keys. When a `--json` command exits non-zero, stderr carries a compact
  structured error object (`code`, `message`, `hint` when known) instead of
  `ERROR:` text; non-JSON error output and existing exit codes are unchanged.

- Added a non-interactive guard for agents and scripts: `LLIKI_NO_INPUT=1`
  and `--non-interactive` on prompt-capable commands make every interactive
  prompt (creation capture and template section/title prompts, `init` setup
  menus, `append`, `templates new --paste`, `templates sync` and
  `notes append` terminal reads) fail fast with a concise actionable error and
  no writes instead of waiting for terminal input. Explicit input (inline text,
  `--file`, `--stdin`) and the existing `init --non-interactive`/`--yes`
  behavior are unchanged; managed agent guidance mentions the guard.

- Added raw-session linking to `lliki context`: `--session FILE` includes one
  local UTF-8 session file verbatim, and `-b POINTER` starts at the line
  matching a literal prompt id/UUID/text (or a valid 1-based line number
  fallback) through EOF. `--session` is its own consent and needs no
  `--include-private`; it never opts private wiki content in. Session exports
  label the file by basename only, write nothing to the wiki or shared
  learning, and stay offline (no update check or launch cache). Mandatory
  context including the session must fit the optional `--max-tokens` budget
  (default 6000; 0 disables it; optional ranked items yield first; overflow
  exits 2 with no export). The previous per-file local selection option is
  removed.

- Recorded representative cross-agent handover and shared-learning
  receiving-agent trial evidence in
  [wiki/docs/TRIAL_EVIDENCE.md](wiki/docs/TRIAL_EVIDENCE.md).

- Added optional user-local sharing for approved lessons. `lesson new
  --share-learning` marks a reusable lesson and `learning sync` reconciles
  edits or withdrawals. [Snapshot v1](EXTENSIONS.md#47-shared-learning-snapshot-v1)
  defines the portable Markdown format. Sharing defaults to off.

- `doctor` warns about duplicate decision and lesson IDs with file and line
  locations, and reports incomplete or unreadable logs without editing them.

- Bare categories now print only their lists. Use `--help` for usage.
- Project commands discover the current Git worktree or nearest initialized
  non-Git wiki. Explicit `--root` wins. Outside Git, `init` stays in the current directory.
- Long options require their full spelling. Documented aliases and `-n` still work.
  Task paths must match exactly. Append refuses empty names, partial matches
  for missing task IDs and writes to generated note indexes.

- Added `doc -n` for maintained Markdown in `wiki/docs/` with the existing
  capture, template, privacy and indexing options.
- `new` and `-n` are now one creation path for notes, tasks, exploratory
  documents and (with `-n`) maintained docs: the same inline/`--file`/`--stdin`/
  terminal input sources, options, configured defaults, privacy, task prefix
  and index behavior. The legacy title-only `new` path, its shared/indexed
  overrides, its `LLIKI` task prefix and the `note new` sharing warning are
  removed.
- Inferred titles are normalized the same way with or without a leading `#`:
  the title line is removed from the body and the template or front matter
  renders the title; an explicit `--title` keeps the supplied content as
  written. The default exploratory template now prints `# {title}` so new
  exploratory documents list with their title.
- With an explicit `--template NAME` and no content in a terminal, creation
  prompts for the title first (unless `--title`) and then for each template
  section heading with simple plain-text line prompts; blank answers leave
  sections blank, and content supplied inline, via `--file` or `--stdin` never
  prompts.

## 1.0.0 - 2026-12-20

First stable release. Versions 0.5 to 0.9 were never published, so this entry
covers everything that changed since 0.4.1. The open extension contract is
documented in `EXTENSIONS.md` (contract version 1.0).

### Upgrade notes / behavior changes

- A bare `lliki tasks` no longer refreshes `wiki/tasks/tasks-index.md` and no
  longer prints `created/refreshed/unchanged`. It prints the command help, a
  blank line and the task list, and writes nothing. Refresh the index with
  `lliki index tasks` (or `lliki index`); creating a task with `-n` still
  refreshes it. `lliki tasks --json` now prints the `tasks list --json` shape.
- `lliki notes list --json` prints an object (`schema_version`, `filter`,
  `location`, `count`, `notes`, `warnings`) instead of a bare array. Read
  `notes[]`.
- `lliki init` and `lliki update` create the private `wiki/raw/` directory
  (no placeholder file) and exclude it from Git locally. A fresh clone without
  it still passes `doctor --strict`.
- `lliki cleanup` now removes lliki's own older backups that have no ownership
  sidecar when their name is exactly `<name>.bak.<YYYYMMDD>-<HHMMSS>-<6 digits
  or 6 hex>` and they sit in a lliki backup folder or next to their existing
  base file, once older than the retention period. Other `.bak`/`.BAK` files
  stay listed for manual review. Run `lliki cleanup --dry-run` first.
- `lliki append decision|lesson` now assigns the next `DEC-nnn`/`LL-nnn` to a
  heading without an id and refuses an id that already exists in the file.
- Interactive custom `lliki init` asks one numbered agent menu instead of two
  typed prompts; `generic` is no longer a menu entry (`AGENTS.md` is always
  created). The `--integrate`/`--agent` flags are unchanged.
- Existing repositories: run `lliki update`. Existing task ids and documents are
  preserved.

### Safe filesystem, backups and cleanup

- Same-directory atomic writes, exclusive creation, owner-aware file locks and
  path/symlink guards; task and document creation never overwrite existing
  files. Atomicity is per file, not across files.
- Metadata-backed backups with a seven-day default retention and
  `lliki cleanup` (`--dry-run`, `--backups`, `--temporary`, `--retention-days`,
  `--json`); symlinks and junctions are never followed. `doctor` reports
  artifact issues.

### Agent compatibility and setup

- `AGENTS.md` is always created and managed; Claude Code (`CLAUDE.md`), Gemini
  CLI (`GEMINI.md`) and Hermes get their contract file and repository-local
  integration together, and agents that read `AGENTS.md` natively (Codex,
  Cursor, OpenCode, Pi, Junie) are documented as compatible. GitHub Copilot is
  reported as partial support (`wiki/docs/AGENT_INTEGRATIONS.md`).
- `lliki init` shows a setup summary before `Proceed with this setup? [Y/n]`
  (default, custom and `--dry-run`), supports `--non-interactive`, and the
  managed README section links the knowledge base, documentation, decisions,
  lessons and tasks index. `wiki/docs/examples/minimal-repo/` and
  `wiki/docs/examples/github-actions/` are copyable onboarding examples.
- `lliki --help` shows the commands in groups (Setup, Knowledge, Maintain,
  Config) with one-line summaries and aliases, identical on every Python
  version.
- One version source: `pyproject.toml`. `lliki.__version__`, `lliki version`,
  `lliki --version` and the `lliki init` banner all report it, also from a
  source checkout or an editable install.

### Notes, tasks, templates and exploratory documents

- One-command Markdown capture: `lliki note -n`, `task -n` and `exploratory -n`
  from inline text, `--file`, `--stdin` or terminal input, with automatic title
  and file name, `--template`, `--priority`, `--filename`, `--index`/`--no-index`,
  `--private`/`--public`, `--dry-run` and `--json`. `notes new`, `tasks new` and
  `explore new` are unchanged. An explicit `--filename` stem titles a document
  before its first body line.
- A user `config.json` (`lliki config path|show|validate|init|set`) and
  repository/user document templates (`lliki templates path|list|new|import|
  set-default`; `templates validate` also checks them).
- Notes are private by default (`private: true`, local Git exclude, never in
  generated indexes); `doctor` reports tracked private documents.
- Configurable task ids (`TASK-001` default, `--prefix`, width), a shared
  counter under `.git/lliki/` and `lliki tasks counter [rebuild]` with
  duplicate-id detection. Existing ids are preserved.
- `lliki notes list` and the new `lliki explore list` read the folder (indexed
  or not) with `--tag`, `--private`/`--public`, a count footer and `--json`.
- A fresh `git clone` passes `doctor --strict` and `index --check`: the
  generated tasks index no longer links the git-ignored scratchpad.
- Fix: creating a private note or exploratory document no longer leaves its
  folder index one blank line off, so `index --check` passes right away.

### Session import

- `lliki sessions import` (`--agent ... --last`, `--source`, `--dry-run`,
  `--json`) makes a byte-for-byte private copy of a local agent session under
  `wiki/raw/sessions/<agent>/` (`manual/` without an agent). `--last` works for
  Claude Code only; other agents require `--source` or a configured override.
  Identical files are skipped, conflicts are reported, symlinks and shared
  SQLite databases are refused.

### Search, index check and revisions

- `lliki search`: deterministic lexical search over docs, notes, tasks,
  decisions, lessons and exploratory documents (`--scope`, `--tag`, `--status`,
  `--revision-status`, `--json`); private documents are hidden unless
  `--include-private`.
- `lliki doc stale|revision-needed|reviewed` (explicit validity metadata in
  front matter), `lliki doctor --stale`, and a stricter read-only
  `lliki index --check` that also reports broken knowledge links (`--json`).
  See `wiki/docs/KNOWLEDGE_SEARCH.md`.

### Context export, task lifecycle and evidence

- `lliki context --task ID [--format markdown|json] [--max-tokens N]`: a
  deterministic, agent-independent context export with a token budget,
  truncation reporting and private content excluded by default.
- Task lifecycle `lliki task list|show|start|standby|block|resume|complete|
  reopen|cancel` with a `standby` status, validated idempotent transitions,
  scratchpad synchronisation and local task-scoped handover snapshots.
- `lliki task evidence add|list|remove`: portable references to existing
  repository files (private by default, `--shared` in a managed `Evidence`
  section); files are never modified or deleted. See
  `wiki/docs/TASK_CONTINUITY.md`.

### Open extension contract

- `EXTENSIONS.md`: the versioned contract for tools built around lliki
  (filesystem layout, front matter metadata, stable `--json` output and exit
  codes, safe write interfaces), a standalone example in
  `wiki/docs/examples/extension-integration/` and CocoIndex/`ccc` as an optional external
  reference. `schema_version` is now also present in `doctor --json`,
  `sessions import --json` and `config show --json`, and
  `lliki version --contract [--json]` prints the contract version.
- The extension contract is version `1.0`, shipped with lliki 1.0.0 (only the
  version number changed from the unpublished `0.9` draft; shapes and exit
  codes are as documented in `EXTENSIONS.md`).
- The source distribution includes `EXTENSIONS.md` and the `wiki/docs/examples/` tree.

### Decisions, lessons and append

- `lliki decisions` and `lliki lessons` (aliases `decision`, `lesson`): `list`,
  `search`, `show` and `new`. `new` appends `## DEC-<nnn>` / `## LL-<nnn>` with
  the next id (highest number + 1, never reused), allocated and written under
  the file lock; unsupplied fields are written as `TBD`; existing entries are
  never rewritten.
- `lliki append <target> [TEXT]` appends text to the end of an existing
  Markdown document below `wiki/` (`--file`/`--stdin`, `--heading`, `--level`,
  `--dry-run`, `--json`), preserving existing bytes and refusing paths outside
  `wiki/`, symlinks and junctions, generated indexes, managed regions and
  missing files.
- A bare `notes`, `tasks`, `explore`, `decisions` or `lessons` (and their
  aliases) prints its help and its list and never writes; `--json` prints only
  the list.

## 0.4.1 - 2026-09-30

- Fixed `print_welcome` binding its output stream at import time; it now
  resolves `sys.stdout` at call time, so redirected streams no longer crash
  with `UnicodeEncodeError` on Windows cp1252 consoles.

## 0.4.0 - 2026-09-30

- Reorganized the wiki around named folder indexes (`wiki-index.md` plus
  `<folder>-index.md` per directory) with deterministic, LLM-free generation
  and preserved manual content outside generated regions.
- `wiki/index.md` renamed to `wiki/wiki-index.md`; project documentation and
  assets migrated under `wiki/docs/` and `assets/`.
- Task workflow rebuilt: `tasks-index.md` is the single execution entry with a
  generated scratchpad-driven `Current Task` region; the separate `resume.md`
  route was retired. Closed tasks stay reachable via compact ID-only links.
- Added content commands: `lliki tasks new`, `lliki notes`, `lliki explore`,
  `lliki append`; notes and decisions/lessons are front-matter Markdown.
- Documented the Obsidian vault format contract (wikilinks, YAML front
  matter, no Dataview/Templater dependency).
- Added lazy, cached PyPI update detection (`lliki version --check`,
  background notice, `LLIKI_NO_UPDATE_CHECK=1`); no repository data sent.
- Compacted the command surface: bare `lliki` shows a read-only common-command
  overview; bare `tasks`, `index`, and `integration` perform their default
  action; `doctor --json` carries legacy-location inspection; `hook` moved to
  `lliki integration hook` with a compatibility alias; removed `state`,
  `inspect`, `--runtime`, `--scratchpad`, and `--update-index`.
- Leaner prompt templates and agent contracts; removed embedded-specialist
  and resume-route wording.
- Optional semantic code search pilot documented via `cocoindex-code`
  (`ccc` skill), fully external to lliki core.

## 0.3.0 - 2026-08-01

- Refactored Lliki around a stable `wiki/index.md` knowledge map and default
  ignored `wiki/tasks/scratchpad.md` handover file.
- Added `lliki update` for deterministic existing-wiki migration.
- Removed new `.lliki/`, `state.json`, runtime log, and runtime scratchpad
  behavior from initialization and hooks.
- Deprecated runtime CLI options, `lliki state`, and index mutation from
  `lliki tasks refresh --update-index`.
- Expanded deterministic doctor checks and evolved `review-wiki` into the
  semantic wiki lint prompt.

## 0.2.1 - 2026-07-31

- Added a width-aware Lliki ASCII welcome banner to interactive setup.
- Added concise project-purpose, privacy, and author text.
- Kept non-interactive, JSON, hook, and CI output banner-free.
- Added `LLIKI_NO_BANNER=1` as an optional local override.

## 0.2.0 - 2026-07-31

- Rebuilt the bootstrap as an installable, model-neutral CLI.
- Moved all Markdown and prompts out of Python into editable package templates.
- Added simple default and progressive custom setup paths.
- Made runtime state and scratchpad optional.
- Added repository-local Claude, Hermes, and generic-agent integrations.
- Added managed-section patching instead of whole-file replacement.
- Added prompt token estimates, structural doctor checks, and task dashboard refresh.
- Added Homebrew and Debian packaging templates.
