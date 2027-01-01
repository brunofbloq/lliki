# Context Export, Task Lifecycle and Task Evidence

Contract for `lliki context` (export), `lliki task ...` and
`lliki task evidence ...` (LLIKI-073, roadmap features F10, F12 and F15).
Decisions: [[decisions|DEC-029 to DEC-032]]. WP07 and external tooling build on
the exit codes and JSON shapes below; every JSON document carries
`schema_version` (currently 1). `task` is an alias of `tasks`; every existing
`tasks` form (`tasks`, `tasks new`, `tasks counter`, `tasks -n`) is unchanged.

## Continue the work: plain `lliki context`

Without an export option, `lliki context` answers "what do I need to continue?"
in one call (DEC-076). The agent contracts take over work with `lliki context
--no-json` as the first and only call, then read the task and the files the view
names (TASK-138). With `LLIKI_AGENT=1`, plain `lliki context` prints the larger
JSON, so `--no-json` names the text view. It writes nothing and runs no recorded check. It shows:

- the goal and the open acceptance criteria: list items without a ticked box. Once the author
  [linked](VERIFY.md#link-a-check-to-an-acceptance-criterion) a check to a criterion, each has the
  state of its linked check in front, such as `[check failed]` or `[no check]`, and the first line
  counts all criteria, ticked ones too;
- the next action and the blocker from the local scratchpad, marked private. When a code block that
  was never closed hides them, for example half of a pasted output, the line says so with the line
  number and still shows the text that stands in the block. A hidden goal or hidden criteria are
  named in the same way, without their text;
- the commits since the last checkpoint and the files they changed, and the names of
  uncommitted files. Files in `wiki/notes/` and `wiki/raw/` and Markdown files
  with the private mark are counted, not named, also when they are deleted;
- each failed or outdated check, and how many are valid. "valid" means that the
  check needs no rerun, not that anybody reviewed the work;
- the command that failed last and did not pass since, with exit code and time,
  without its output (below);
- the decisions the task names, with status and title, and the task file and
  linked pages with their estimated tokens.

The state belongs to the task that the scratchpad names. Without one, the view
uses the task that is active in exactly one other worktree of the clone and
prints the commands that take it over, or else the only task whose file says
`active`, as in a fresh clone. It says which case it is and changes nothing.
With several candidates it says so and lists them. When the scratchpad cannot be
read, names several tasks or names a file that is not a task directly in
`wiki/tasks/`, a warning says why, and no task is presented as the active one. A
shared check line of the task file counts when this machine has no record of that
command in that folder. Of a private task only the id, its notes and counts are shown.
Commit subjects and check commands are shown as they were written, so a private
name that somebody writes there is visible. In commands, recognizable secrets are masked and
a home folder is `~`.

"Not written" is not "none". A next action that is still the text of `task start`,
and a blocker below it, are "not written"; a blocker `None` next to a written next
action is "none". A note "may be older than the code" when a commit or an
edit came later. That is a hint from file times. The note keeps the time of its last edit
through `standby`, `resume` and a take-over, and every later commit since the start of the
task counts, also one before the last save or one that may be other work. An
edit counts after two seconds; task and record files do not count. A deletion has no time:
it counts as "at an unknown time" when its folder changed after the note.

**Last checkpoint** (DEC-082): the commit of the last handover save of the task
(`standby`, `block`, `complete`, `cancel`), else the commit where `task start` ran. When
that commit is not in this history or is gone, the view says so and uses what is new
compared with it. Without a start commit, as for a task that started before the first
commit, it counts from the first commit that has the task file, that commit included. When
no commit has the file, the view says that the start is unknown and counts from the point
where the branch left main or master. On main or master itself, on a branch without own
commits, or without a main or master branch, it shows the last commits instead. Commits that a merge, a
fast forward or a rebase brought in, and commits that are on main, are counted and not
listed. The reflog of the branch tells which these are; without one, as in a fresh
clone, the view says that Git cannot tell. On a detached HEAD only what was committed since
the last checkout is known to be own work; during a rebase, what it has picked. Of a merge
only its own edits count. In a shallow clone the oldest commit is not taken for the one that
created the task file, and its files are not listed: the view says that the history is cut and
how to get the rest. Commits before the last save are counted as "earlier". The view
looks at 2000 commits; with more, each count says "at least".

**Last failed command** (DEC-082): from the captures of all worktrees of the clone and
the recorded checks of this task. One command in one folder is one entry and its latest
result decides; in the same second the capture wins. It passed when a run of the same command
began in a later second and passed, in the same worktree or for the same task, through `lliki capture` or
`task verify run`. A failure of another task in another worktree is only counted.
Failed checks are listed above it, and the other captures are counted with
`lliki capture list`. Without any local record the view says that none are here, and
when one cannot be read it says that a failure may be missing.

A list
that is cut says how many entries are missing and which command shows them;
`[cut]` marks shortened text, and one line names the command for each kind of it that
shows it in full. Every command
between backticks runs as printed in the folder where the view was printed, so it
carries `--root` when it reads another worktree, with the path from that folder when
it is shorter than the whole path. Missing Git, commits, wiki or
records are named, and the exit code stays 0. A line is left out only when no
recorded command still fails or the task names no decision.

`--json` keeps the routing keys and adds `work` when there is such a task. It
says only whether a next action and a blocker are written, never their text;
`private_notes_command` names the call that shows them. `work.worktree` is only the
folder name of the other worktree; the text view prints its path, which the
take-over needs. `warnings` is a list and exists only when there is something to
say, for example an unreadable scratchpad or two active tasks. `note_may_be_older`,
`commits.checkpoint` (`save`, `start`, `branch`, `file` or `unknown`), `commits.earlier`,
`commits.other`, `commits.unsure`, `commits.minimum`, `commits.files` and `failures`
hold what the text says in words.

## Context export (F10)

```text
lliki context                                   # what is needed to continue (above)
lliki context --task TASK-042 [--format markdown|json] [--max-tokens N]
lliki context --task TASK-042 --include wiki/docs/old.md --include-stale
lliki context --task TASK-042 --evidence-content --include-private
lliki context --task TASK-042 --include-instructions --include-decision-text --include-history
lliki context --task TASK-042 --session /path/to/private/raw-session.jsonl
lliki context --task TASK-042 --session /path/to/private/raw-session.jsonl -b <pointer>
lliki context --format markdown > context.md    # active task from the scratchpad
```

The export mode starts when `--task`, `--format`, `--max-tokens`, `--include`,
`--include-stale`, `--include-private`, `--include-instructions`,
`--include-decision-text`, `--include-history`, `--session`, `-b` or
`--evidence-content` is given. Output
goes to stdout (Markdown by default; `--format json`, or `--json` in export
mode). Without `--task` the scratchpad's active task is used; without either
the export holds repository-level context and a warning. No timestamps, `\n`
line ends and sorted ordering: the same repository snapshot and options always
give identical output, whatever agent or platform runs it.

Selection, in priority order (details: DEC-029, DEC-057):

1. the task document;
2. documents named with `--include` (repository path, `/` or `\`, or relative
   to `wiki/`), and the raw session selected with `--session` (one `session`
   item, labeled by basename only; see below);
3. documents the task links to (`[[wikilinks]]`, Markdown links, backticked
   paths) and decision, known-issue and lesson ids it mentions (`DEC-012`,
   `KI-001`, `LL-003`); linked repository files outside `wiki/` are listed as
   references only. Entries come first: current decisions, known issues,
   lessons, replaced decisions, then whole documents;
4. evidence references (shared; private only with `--include-private`);
5. `AGENTS.md` and `CLAUDE.md`;
6. up to four lexically ranked decision/lesson entries and four `docs`
   documents (task title and tag terms; weights title 10, tags 6, path 5,
   headings 4, body 1 up to 5; two distinct matching terms or one tag needed).

A link to `wiki/decisions.md` or `wiki/lessons_learned.md` never exports the
whole log, only the entries the task names by id; the log is listed under
`omitted` with reason `record-log`, and `--include` still exports it. A decision
whose Status starts with `Superseded` is not ranked, and when the task names it
the export holds one line with that Status (`"compact": true` in JSON) instead
of the replaced text. An issue id that is not in the known-issues list is a
warning.

Short export (DEC-079, TASK-140). Three kinds of text are named but not copied,
and each names a command that prints it in full, in the folder where the export
was made:

- `AGENTS.md` and `CLAUDE.md` are listed as `instructions` items with their
  paths; the text is not copied. `--include-instructions` includes it.
- A current decision entry is the short form the take-over view also uses: its
  id, Status, date (when the entry has one) and title on one line
  (`DEC-012 [Accepted] 2026-01-02 Title`; the view keeps `DEC-012 [Accepted] Title`
  without the date, so its output and numbers are unchanged), then the `Decision`
  field on one line, cut at 200 characters and marked `[cut]`, then
  `Full text: lliki decisions show DEC-012`. `--include-decision-text` includes
  the whole entry. A replaced decision keeps its one-line "no longer in force"
  mark with the command, with or without the option.
- A history-only section of the task is skipped and named in one line at the top
  of the task item (`[skipped history section: ... Full text: lliki context
  --task ID --include-history --max-tokens 0]`). The rule keeps only headings that
  name something finished: ignoring case and punctuation, after an optional ordinal
  (`first`, `second`, `third`, ... `final`, `last`, or a number) a heading that
  starts with `repair round`, `review round`, `review follow-up`, `review` and a
  number, `correction after`, `recheck after`, `rebase onto` or `rebased onto`, or
  a heading that starts with `history` or `earlier`. Its subsections belong to
  it, but the skipped part ends at the next heading of the same or a lower level
  and at any task section heading whatever its level (Goal, Context, Scope,
  Acceptance Criteria, Implementation, Validation, Result, Constraints, Allowed
  Paths, Dependencies, Blocker, Recorded checks, Completion Evidence, Evidence),
  compared by the start of the heading as whole words: `Result (second run)` and
  `Blocker: missing key` end the skip, while `Results of others` and `Blockers
  removed in 2024` do not. Headings nested in a skipped part are named on the
  same line after `inside:` (the first three, then `and N more`); a part with an
  open checkbox (`- [ ]`) stays. `Next correction`,
  `Rebase strategy` and headings like them are in doubt and stay in the export; so
  do goal, acceptance criteria, criteria, blocker, validation and result. Headings
  in fenced code or HTML comments do not count, and a task with no such heading is
  exported whole. `--include-history` keeps the sections. A skipped section is
  named in the task item's `skipped_sections` too.

A task's own text (including anything its author wrote there) is exported as
written. A history-only heading and the commands above are the only text added
by this shortening.

Revision state (`knowledge.selection_policy`): `current` and `unspecified`
documents are eligible; `revision-needed` is included with a warning; `stale`
is excluded from automatic selection and reported under `omitted` (reason
`stale`), but included with a warning when named with `--include` or when
`--include-stale` is given. Documents are deduplicated by path (decision,
issue and lesson entries by path and id); `selection` lists every reason.

Privacy: documents with `private: true`, `wiki/raw/` and private tasks are
excluded by default and reported only as a count (`"reason": "private"`,
`"path": null`), never by name; `--include-private` is for local use and the
result must not be shared. A private task needs `--include-private`.
Selecting `--session` is its own consent for that single file and does not
require `--include-private`; it never includes private wiki documents or
evidence, which still need `--include-private`. The local scratchpad and, where
one exists, the task's saved handover snapshot are local content too: they only
appear in the JSON `resume` object with `--include-private`.

Selected raw session: `--session FILE` includes one existing regular local
UTF-8 file verbatim, up to 64 MiB, as a single `session` item. `FILE` is a
direct local path (absolute or relative to the working directory): parent
traversal (`..`), leading `//`, colons (other than a leading drive letter on
Windows), symlinks, junctions and non-regular files are refused, except that
ordinary OS alias ancestors on the path to your home or temporary directory,
and well-known OS alias roots (for example macOS `/var` -> `/private/var`,
`/tmp` -> `/private/tmp` and `/etc` -> `/private/etc`), are resolved; every
other link, including a sibling alias, one inside the repository, or the
selected file itself, is refused. Directories, missing or unreadable files,
empty or whitespace-only files, non-UTF-8 files, binary control characters and
files over 64 MiB are also refused. A regular file inside the repository (for
example an imported session under `wiki/raw/sessions/`) is allowed. The file is
not parsed as an agent-specific session schema; text is not normalized (BOM,
whitespace and line endings are preserved).

`-b POINTER` is valid only with `--session` and selects the starting line;
content from that line to EOF is included verbatim. Resolution precedence:
first, treat `POINTER` as a literal case-sensitive prompt id, UUID or
distinctive text and search lines for a line containing it. One matching line
selects that line; several matching lines fail with an ambiguity error listing
the 1-based candidate line numbers (the first 50 plus the total when there are
more). Only when no line contains `POINTER` and
`POINTER` is a valid 1-based line number within the file is that line used as
the fallback. Otherwise the command fails with a clear error. Whole-file
selection (no `-b`) is equivalent to starting at line 1.

The item has `kind` `"session"`, `path` and `title` equal to the source
basename only (never a directory or absolute path), `selection` `["session"]`,
`visibility` `"private"`, `start_line` (1 without `-b`, else the selected
line), empty `id` and `revision`, and verbatim `content`. Session exports skip
the interactive update check, write no launch cache and make no network
request. The export writes nothing to the wiki or shared learning. Source
directories are never echoed.

Budget: `--max-tokens` is an **estimate**, `ceil(characters / 4)` over Unicode
characters (`0` = unlimited). The effective budget resolves as `--max-tokens`,
then `LLIKI_CONTEXT_MAX_TOKENS`, then `context.max_tokens` in the user config,
then the built-in 6000. It is stable and needs no
dependency; it does not match any model's tokenizer. Items are added in
priority order; the first oversized item is cut and marked truncated; items
that do not fit are listed under `omitted` with reason `token-budget`.
Evidence file text is included only with `--evidence-content` (UTF-8 text up
to 64 KiB; others are reported with reason `not-text`). When `--session` is
given, the session and every non-ranked item are mandatory and 400 estimated
tokens are reserved for export overhead: no item is truncated or summarized,
optional ranked entries are included only while they fit (others are reported
under `omitted` with reason `token-budget`), and if the mandatory items plus
the reserve exceed the budget the command exits `2` with no export and reports
the estimated requirement. `--max-tokens 0` disables the budget.

Exit codes: `0` success, `2` error (unknown or ambiguous task, private task
without `--include-private`, invalid `--session` path or input, `-b` without
`--session`, ambiguous or missing pointer, mandatory session context over
budget, negative budget).

JSON (`--format json`):

```json
{
  "schema_version": 1,
  "task": {"id": "", "title": "", "status": "active", "path": "wiki/tasks/x.md", "selected_by": "explicit|scratchpad"},
  "options": {"max_tokens": 6000, "include": [], "include_stale": false, "include_private": false,
              "evidence_content": false, "include_instructions": false, "include_decision_text": false,
              "include_history": false},
  "budget": {"max_tokens": 6000, "estimated_tokens": 0, "approximation": "ceil(characters / 4); ...", "truncated": false},
  "items": [{"kind": "task|document|decision|issue|lesson|instructions|evidence|session", "path": "", "title": "", "id": "",
             "selection": ["task|explicit|linked|ranked|instructions|evidence-content|session"], "score": 0,
             "revision": {"status": "unspecified", "reason": "", "last_reviewed": "", "updated": ""},
             "warnings": [], "truncated": false, "tokens": 0, "content": ""}],
  "references": {"files": [], "evidence": [{"path": "", "type": "general", "description": "", "visibility": "shared",
                                            "available": true, "is_directory": false}]},
  "omitted": [{"path": "", "kind": "", "id": "", "title": "", "reason": "stale|record-log|token-budget|not-found|not-text|private", "detail": ""}],
  "warnings": []
}
```

`task` is `null` without a task; the `task` item also has `status`. A
`session` item also has `visibility: "private"` and `start_line`, uses only the
basename in `path`, and has an empty `revision` object and `id`.

Additive item keys of the short export (TASK-140, only where relevant):

- a `task` item whose history sections were skipped has `skipped_sections`: the
  list of skipped heading names; absent when nothing was skipped;
- an `instructions` item has `text_included` (`false` by default) and, when the
  text is not included, `full_text_command`;
- a short `decision` item has `short: true`, `decision_status`, `decision_date`,
  `decision_sentence` and `full_text_command`; a replaced one keeps `compact`
  and gains `full_text_command`;
- `options` always carries the three new boolean flags.

Two optional top-level objects are added only when relevant; without them the
key set is exactly the one above. Order stays deterministic (the keys appear
right after `task` and `options`):

- `resume` (only with `--include-private` and only for the selected task):
  `{"source": "scratchpad|handover", ...}`. `source` is `scratchpad` when the
  scratchpad's active task is the selected task, with `path`
  (`wiki/tasks/scratchpad.md`) and `active_task` (the task path); otherwise it
  is `handover` when a saved local handover snapshot exists for the task, with
  `saved_status` and `reason` when recorded. `summary` is the non-empty,
  non-placeholder `## Current State` section and `next_action` the
  non-empty, non-placeholder `## Next Action` section of that source; each key
  is absent when its section is missing or `None.`/`- None.`. The key is absent
  when the scratchpad is inactive, names another task, no handover exists, or
  `--include-private` is not given; an unreadable handover file is ignored. No
  local state path or date is included.
- `session` (only with `--session`): `{"basename", "start_line", "pointer",
  "whole_file"}`. `basename` is the session file name only (never a directory);
  `start_line` is the first exported line; `pointer` echoes the `-b` value or is
  `null` without `-b`; `whole_file` is `true` when the export starts at line 1
  (no `-b`, or `-b` resolving to line 1). Existing `session` item fields are
  unchanged.

The Markdown export is unchanged: `resume` and `session` are JSON-only.

```json
"resume": {"source": "scratchpad", "path": "wiki/tasks/scratchpad.md", "active_task": "wiki/tasks/TASK-042.md",
           "summary": "...", "next_action": "..."},
"session": {"basename": "session.jsonl", "start_line": 2, "pointer": "PROMPT-2", "whole_file": false}
```

## Task lifecycle (F12)

```text
lliki task list [--status STATUS] [--json]
lliki task show TASK [--json]
lliki task start TASK [--reason TEXT] [--standby-current]
lliki task standby [TASK] [--reason TEXT]
lliki task block TASK [--reason TEXT]
lliki task resume TASK [--standby-current]
lliki task complete [TASK] [--result TEXT | --result-file FILE]
                           [--validation TEXT | --validation-file FILE]
                           [--not-verified TEXT] [--base REF]
lliki task reopen TASK [--standby-current]
lliki task cancel TASK [--reason TEXT]
```

All commands take `--root`, `--json` and (except `list`/`show`) `--dry-run`.
`TASK` is an id (case-insensitive), file stem or repository path; duplicate ids
are reported as ambiguous. Only `standby` and `complete` may omit it, and only
when the scratchpad names exactly one task.

Statuses: `planned`, `active`, `standby`, `blocked`, `completed`, `cancelled`;
the aliases `todo`, `backlog`, `in-progress`, `in_progress`, `done` and
`canceled` stay readable and are never rewritten by a no-op.

| command | allowed from | result |
|---------|--------------|--------|
| `start` | planned | active |
| `resume` | standby, blocked | active |
| `standby` | active, blocked | standby |
| `block` | planned, active, standby | blocked |
| `complete` | active, standby, blocked | completed |
| `cancel` | planned, active, standby, blocked | cancelled |
| `reopen` | completed, cancelled | active, planned |

A repeat of an equivalent transition is a successful no-op (`reopen` of an
open task too); a new `--reason` on a repeated `standby`/`block` only updates
the reason. Any other combination is refused and nothing changes. An unknown
`status` value is refused until it is corrected.

Scratchpad and handover (DEC-030, DEC-031): the scratchpad names at most one
task (`- **File:**` line under `## Task`). `start`, `resume` and `reopen`
(to active) claim it and restore the task's saved handover when one exists;
when another task owns the scratchpad they are refused unless
`--standby-current` first suspends that task. `standby`, `block`, `complete`
and `cancel` of the scratchpad's task save the scratchpad text as a local,
task-scoped snapshot and then clear the designation (after `standby`/`block` a
short recovery pointer stays in `## Current State`). Unsaved scratchpad content
that belongs to no task is saved as an `orphan-*` snapshot before it is
replaced, and the command names that file, without the absolute path
(`handover.orphan` in `--json`; `handover.kept` and `handover.others` are still
absolute there, as in 1.4.0). When only the `- **File:**` line is missing,
the `- **ID:**` line still tells whose text it is, so it is saved as usual. Without both,
`standby` and `block` of an active task refuse and change nothing. Snapshots live in `<git-common-dir>/lliki/handover/<task>.json`, or
`.lliki-state/handover/` outside Git; they are never tracked. When a Git repository is there and Git
does not answer, commands that save or restore a handover stop with exit 2 and change nothing.

A saved handover is never overwritten by different text (DEC-067). When a save
meets one, the newer text stays in `<task>.json`, which
`resume` restores, and the other is written to `kept-<task>-<hash>.json` in the same
folder. The command names that file, and so does a later `resume`. The same text is
kept once, and the number of kept files has no limit: delete them by hand when you no
longer need them. An unreadable snapshot stops the command before anything is written.

A text is always newer than the text it was made from, whatever the file times say.
Each saved text has a stamp: an edit gets the file time, but at least one more than the
stamp of its source, and a text that nobody edited keeps the stamp of its source. The
highest stamp is restored. So a touched, copied or checked out old text stays old, and a
text typed back to an earlier version is new. A scratchpad that holds only the text of
`start`, `resume` or `reopen` is older than any other. When neither text was made from
the other, the edit time decides and a warning says so; with equal times the content
decides, not the order of the saves.

To know the source, `resume` and a takeover write a note, `lliki/handover/base-<task>.json`
in the Git directory of the worktree itself (`<git-common-dir>/worktrees/<name>/` for a
linked one): a content hash, the stamp and up to 100 ancestors, without scratchpad text.
It survives `git worktree move`, is removed when the scratchpad is cleared, and goes away
with the worktree, so a new worktree never inherits it. Without the note (deleted, or work
begun with 1.3.0) a text that equals a known ancestor of the other is older. Otherwise
the order is unknown: both texts are kept, the edit time decides and a warning says so.

Open items that no single task owns are listed once in
`wiki/tasks/known-issues.md` (entries `KI-nnn`, no front matter, not a task). An
entry is deleted only when it is resolved, and the fix is recorded in the task or
decision that resolved it; handovers and tasks name the entry instead of copying
it, and the context export of a task that names `KI-nnn` holds that entry only.
`lliki doctor` warns `duplicate-record-id` when two entries share an id, and
`known-issue-missing` when an unfinished, non-private task names an id that is not
listed. Agents on parallel branches can pick the same id: let one agent write the
list, or renumber after the merge.

Linked worktrees (TASK-098): each worktree has its own scratchpad, which is
never a link and never shared. To move a task to another worktree of the same
clone, run `lliki task standby` in the source worktree, then `lliki task start`
(or `resume`) in the target: the snapshot is found through the common directory,
so the saved `## Current State` and next action come back. A task that is still
active in another worktree has unsaved scratchpad content that is not copied.
`task show` lists such worktrees in `active_in_other_worktrees` (the text output
adds a line), and an activation that happens while another worktree holds the
task says so in `warnings`. Only the path is reported; the other scratchpad is
read but never followed through a link and never changed. Across clones or
machines only committed files travel (the committed task `status` and the wiki),
never snapshots.

Explicit takeover (TASK-100, DEC-055): `lliki task resume TASK --from-worktree PATH`
copies the unsaved scratchpad of another linked worktree that names TASK as its
active task into this worktree. It is never automatic and only for a task that is
on standby or blocked here. The copied text carries a banner: taken over from that
path, unsaved, possibly outdated and not verified. The source's uncommitted files
are listed by name (the command output and the JSON `takeover` object) and are not
copied. Private wiki files are only counted (`uncommitted_private`, absent when there are none). The saved handover is not restored; the next save keeps it in its own file.
Any unsaved scratchpad content here is preserved as a local snapshot first. The source
is never changed and still says the task is active, so run `lliki task standby` there
to hand it over fully. This is safe before or after a standby here: `resume` restores
the text edited last, and the other one is kept.

A PATH that is not a linked worktree of this repository, this worktree itself, a
source scratchpad that is not a regular file or sits behind a symlink (also a linked
`wiki/` or `wiki/tasks`), and one that does not name the task are refused (exit `1`,
nothing changed). A path that another repository has taken over since is not a linked
worktree. Outside `resume` the flag is a usage error.
<!-- backed-by: src/lliki/core/lifecycle.py, tests/test_worktree_handover.py; reviewed: e20ceb3 -->

Task front matter: `status`, `updated`, optional `status_reason` (standby,
blocked, cancelled with a reason), `completed` (date) and `base_commit` (written by `start`). Body, other keys,
comments and line endings are preserved; the write is atomic with a recovery
backup. The tasks index gets a `Standby` group only while a standby task
exists. `complete` never checks acceptance
criteria and writes no validation text. It writes the completion evidence (below)
and warns when the task's Validation section is empty, or describes a validation
without a recorded check.

`complete` also returns `advisories` (and prints `NOTE:` lines): advice only,
nothing is edited. It lists each maintained document in `wiki/docs/` that names a
file this task changed (the files of the completion evidence; "may have changed" when Git
cannot tell which commits are other work; the task records and the decision and lesson logs are not
counted) and each document with unticked checkboxes. Review them by hand.

`complete` can also record the task's concise summary in the same command.
`--result`/`--result-file` writes the `Result` section and
`--validation`/`--validation-file` writes `Validation`; each text option is
mutually exclusive with its file option, and only `complete` accepts them.
A section is found at any heading level (1-6, case-insensitive) outside fenced
code and the front matter. An empty section (whitespace or HTML comments only)
is filled under its existing heading; a missing section is appended at the end
as `## Result` / `## Validation`. Content already identical to the supplied
summary is an idempotent no-op. A section that already has different content is
never overwritten: the command is refused (`summary-conflict`, exit 1) with
nothing changed, so the summary can be edited or appended by hand. Missing,
directory, empty, non-UTF-8 or oversized files and duplicate target headings
exit 2 with nothing changed. `--dry-run` reports the same summary actions
without writing. The supplied text is recorded, not verified:
`validation_checked` stays `false` and the non-verification warning remains.
Supplying `--validation`/`--validation-file` removes the "no recorded
validation" warning for that completion.

Before any effect, a transition preflights every file it will write: the task
file, the scratchpad and its handover snapshot when the scratchpad is written,
the tasks index when the call changes something, and the task that a
`--standby-current` switch suspends. A symlink or other non-regular file at one
of them refuses the whole command with `unsafe-target` (exit 1, nothing changed,
`--dry-run` included). lliki never writes through a link; the message says how
to replace the link with a regular file. Do not share one scratchpad between
worktrees through a link: hand over with `standby` and `resume` (DEC-031,
DEC-050).

Exit codes: `0` success (also an idempotent repeat), `1` transition refused
(nothing changed), `2` usage or environment error.

`task list --json`: `{"schema_version", "filter", "count", "tasks": [{"id", "title", "status", "status_raw", "priority", "path", "private", "updated", "reason", "active"}]}`.
`task show --json`: the same fields plus `allowed` (commands), `handover_available` and
`evidence` (`shared`, `private`, `missing` counts). A transition returns:

```json
{"schema_version": 1, "ok": true, "command": "standby",
 "task": {"id": "", "title": "", "path": ""}, "from": "active", "to": "standby",
 "changed": true, "idempotent": false, "reason": null,
 "scratchpad": {"action": "unchanged|claimed|restored|cleared", "active_task": null},
 "handover": {"saved": false, "restored": false, "orphan_saved": false, "location": null,
              "kept": null, "others": [], "orphan": null},
 "switched": {"standby": "TASK-001"}, "index": "refreshed", "dry_run": false,
 "warnings": [], "advisories": [], "validation_checked": false}
```

(`switched` only with `--standby-current`. `handover.kept` is the file that this call
wrote the other text to, `handover.others` lists such files when a handover is
restored.) With a summary option, `complete`
adds `"summary": {"result": {"action": "updated|appended|unchanged|conflict", "section": "Result"}}`
(and/or `"validation"` for the Validation field) only for the supplied field(s);
without summary options the `summary` key is absent. A refusal prints the same
shape with `"ok": false`, `error` (`transition-not-allowed`,
`another-task-active`, `unknown-status`, `summary-conflict`, `unsafe-target`) and
`error_message` to stdout in `--json` mode.

## Task evidence (F15)

```text
lliki task evidence add TASK PATH [--type TYPE] [--description TEXT] [--shared] [--dry-run]
lliki task evidence list TASK [--check] [--json]
lliki task evidence remove TASK PATH [--dry-run]
```

Types: `validation`, `implementation`, `research`, `session`, `investigation`,
`general` (default). `PATH` must be an existing file or directory inside the
repository (`/` or `\`, relative or absolute); it is stored as a
repository-relative `/` path. Symlinks, paths outside the repository and
`.git` are refused. Descriptions are one line, at most 300 characters.

- **Private** (default): stored only in local metadata
  (`<git-common-dir>/lliki/evidence/<task>.json`), keyed by task id, never in a
  tracked file, omitted from default exports.
- **Shared** (`--shared`): a Markdown link relative to the task file in the
  managed section below; a private task cannot have shared references, and a
  private wiki document cannot be one. A
  warning is printed when the file is not tracked by Git.

```markdown
<!-- lliki:managed:start id=task-evidence -->
## Evidence

- [wiki/raw/tests/results.log](../raw/tests/results.log) — validation: Integration test results
<!-- lliki:managed:end id=task-evidence -->
```

A path is unique per task: repeating `add` succeeds without change (the first
type and description are kept); the same path in the other visibility is
refused. `remove` drops the reference only; the file is never created,
modified, parsed or deleted, and a reference to a file that is already gone can
still be removed. `list` marks missing files; `list --check` exits `1` when a
referenced file is missing and `lliki doctor` warns `task-evidence-missing`
for missing shared references. **Availability is not validation**: evidence
contents are never evaluated and linking a file does not make a task validated.

Exit codes: `0` success (also an idempotent repeat), `1` refused (other
visibility, not linked) or `list --check` found missing files, `2` error.

`list --json`: `{"schema_version", "ok", "command", "task": {"id", "path"}, "references": [{"path", "type", "description", "visibility", "available", "is_directory"}], "counts": {"total", "shared", "private", "missing"}, "note", "warnings"}`.
`add`/`remove --json`: `ok`, `command`, `task`, `reference`, `changed`, `dry_run`,
`duplicate` (add), `removed` and `visibility` (remove), `warnings`, `file_modified`
(always `false`), `note`.

## Completion evidence (DEC-062)

`lliki task complete` writes this block into the task file, inside a Git
repository. Do not edit it by hand.

```markdown
<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `f1064ae917d9` to `3b1c0de84a55`, with uncommitted changes
- Files changed: 2, fingerprint `5a0c93f0d1e2`
  - `src/app.py` @ `9c1e5b70a4d3`
  - `tests/test_app.py` @ `4ad0f6c2b817`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows
<!-- lliki:managed:end id=task-completion -->
```

- **Commits** start before the first commit of the task since the `base_commit` that
  `task start` saved. Without one the work is counted from the first commit with the task
  file (the block says so). When the work began before `task start`, pass `--base REF`.
- **Files** are the files that the task changed, by the rule of
  [CHANGE_SUMMARY.md](CHANGE_SUMMARY.md), or with `--base` every file that differs, with its Git file
  hash, or `deleted`. Files under `wiki/tasks/`, `wiki/decisions.md` and
  `wiki/lessons_learned.md` are left out. At most 30 are listed; the fingerprint
  covers all of them. Files of work that a merge or a rebase brought in are left out.
  The block says when Git cannot tell. Commits of another task on the same
  branch are included; the block says so when that task certainly started in this range.
  Commits without a task, and other uncommitted changes, are included. The file
  hashes stay valid after a squash or rebase, when the commits no longer exist.
- **Checks** counts the [recorded checks](VERIFY.md). The command and test count of a
  check are shown under "Recorded checks" only when it ran with `--shared`.
- **Not verified** is the author's statement (`--not-verified`), `not stated` without it.
  Before the first commit or outside Git, completion succeeds and warns that
  no evidence was written, including the supplied text. An explicit `--base`
  requires a Git commit and fails before changing the task.

`lliki task evidence capture TASK [--base REF] [--commit REF] [--not-verified TEXT]
[--dry-run]` writes the block again; with `--commit` it covers exactly that commit
range. `lliki task verify status` names the listed files that changed since. `doctor`
does not: finished work may move on. A context export shows one line instead of the
file list. The block shows what was worked on and what ran, not that the work is
right, and anyone who can edit the task file can edit it.

## Verification status

Tests: `tests/test_wp04_sessions.py`, `tests/test_wp05_context.py`,
`tests/test_context_resume.py`, `tests/test_wp05_lifecycle.py`,
`tests/test_wp05_evidence.py`, `tests/test_completion_evidence.py`. Real Python 3.9, Linux and macOS runs are left
to the CI matrix.
