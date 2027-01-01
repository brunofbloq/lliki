<!-- lliki:managed:start id=wiki-rules -->
# Wiki Rules

The wiki is derived project knowledge. Repository files, tests, generated
configuration, accepted specifications, and explicit task instructions are the
evidence layer. The root agent contract defines stable agent behavior; this
file defines how project knowledge moves through the wiki.

## Entry Points

- Take over work with `lliki context --no-json`; without the CLI resume from
  `wiki/tasks/scratchpad.md`. `wiki/tasks/tasks-index.md` routes the current task and
  lists all tasks by status.
- Start new work or switch workstreams from `wiki/wiki-index.md`.
- Use `wiki/tasks/tasks-index.md` for task navigation and overall status.
- Follow named folder indexes before scanning folders. Never recursively read
  `wiki/**/*.md` unless specifically necessary.

## Folder Index Contract

Every directory inside `wiki/` has one named index:

```text
wiki/wiki-index.md
wiki/<folder>/<folder-name>-index.md
```

- An index answers only "what exists here and where do I go next": links plus
  optional one-token metadata. Never duplicate child content into an index.
- Indexes are collection nodes: they link child folder indexes and documents.
  The tasks index catalogs open and closed task files; closed entries use
  ID-only links to keep navigation cheap. Its generated `## Current Task`
  region routes the single scratchpad-selected task, not history.
- Generated regions sit between
  `<!-- lliki:generated:start id=folder-index -->` markers; manual content
  outside them is preserved. `lliki status --fix` regenerates them
  deterministically without an LLM.
- A new folder such as `wiki/research/` gets `research-index.md` automatically
  on `lliki init`, `lliki update`, or `lliki status --fix`.

## Markdown and Obsidian Format

- Open `wiki/` as the vault root. Folder indexes and generated document links
  use ordinary `[[path/from/vault/root|optional label]]` wikilinks; backlinks
  remain available without plugins. The CLI does not depend on Obsidian.
- Lliki-created task, note, and exploratory documents start with YAML front
  matter delimited by `---` lines. `type` identifies the document where
  applicable; `title`, `created`, `updated`, and `tags` are metadata. Task
  documents also use `id`, `status`, and `priority`. Tags are a YAML list,
  including `[]` when empty. Keep manually authored content outside generated
  regions; no Dataview or Templater syntax is required.

## Navigation Model

New work:

```text
wiki/wiki-index.md -> relevant <folder>-index.md -> relevant document
```

Resumed work:

```text
lliki context --no-json -> active task -> linked knowledge
```

## Information Placement

Each piece of project knowledge should have one authoritative home.

- Current validated project behavior belongs in `wiki/docs/`.
- Unresolved analysis belongs in `wiki/exploratory/`.
- Work definition and overall task status belong in `wiki/tasks/`.
- Accepted rationale belongs in `wiki/decisions.md`.
- Confirmed reusable findings belong in `wiki/lessons_learned.md`.
- Temporary active execution and handover context belongs in
  `wiki/tasks/scratchpad.md`.
- Task files preserve stable intent and concise final outcomes; do not use them
  as execution logs.
- Progress, status and next-step wording live only in task files, the generated
  tasks index and the scratchpad. Maintained documents in `wiki/docs/` describe
  current behaviour and link to tasks; they never record a stage, a count or
  "not yet implemented".
- While testing, fix problems inside the task. Log other confirmed ones, never a
  security hole, in `wiki/tasks/known-issues.md` with steps to reproduce. Name
  them (`KI-nnn`), do not copy them; `lliki issues` adds and resolves them.

Reference existing knowledge with links instead of copying it into multiple
files.

## Ingest Workflow

Use when authoritative evidence enters the repository: requirements, code or
architecture changes, specifications, errata, completed investigations,
incidents, measurements, test reports, or accepted external constraints.

1. Identify the authoritative source and its scope.
2. Search the existing wiki before creating a new page.
3. Update the one maintained location for each affected fact.
4. Preserve useful source references and validation evidence.
5. Identify contradictions with existing docs, decisions, lessons, or tasks.
6. Update links and indexes only when navigation changed.
7. Do not copy source content wholesale into the wiki.
8. Mark unresolved conclusions as exploratory or `Needs validation`.

## Query Workflow

Use for normal engineering and coding requests.

1. Take over work with `lliki context --no-json`; without the CLI resume from
   `wiki/tasks/scratchpad.md` when local active work exists.
2. Otherwise start from `wiki/wiki-index.md`.
3. Read only relevant wiki pages.
4. Verify implementation-sensitive claims against current source code, tests,
   configuration, Git state, or authoritative specifications.
5. Perform the requested work.
6. Record current handover details only in the scratchpad.
7. Promote only validated durable conclusions.
8. Do not update the wiki merely because files were read or commands were run.

## Task Workflow

Task files are stable work specifications plus final outcomes. Keep goal,
background, required behavior, constraints, and acceptance criteria stable
during execution. Do not check off acceptance criteria step by step during
implementation; record temporary progress, current checkpoint, blockers, and
next action in `wiki/tasks/scratchpad.md`.

At completion, update the task status and add only a concise result and
validation summary. Link to `wiki/decisions.md` and `wiki/lessons_learned.md`
when durable rationale or reusable findings were promoted there. Do not create
`wiki/tasks/archive/`. Start a next task only after the current task satisfies
its acceptance criteria, passes required validation, has no unresolved blocker,
and records its final result.

## Scratchpad Workflow

`wiki/tasks/scratchpad.md` is local, ignored, non-authoritative handover
context for one active task and one writing agent per worktree. Keep only the
task reference, current state, one concrete next action, and blocker (or
`None`). Raw session capture, when available, is additional provenance rather
than a substitute for this checkpoint. Parallel tasks use separate worktrees.
Do not store transcripts, copied task specifications, or chronological progress
logs here. Replace stale state. A successful `lliki task complete` clears it; without the CLI reset
it after completing.
Update the scratchpad after each meaningful step (a decision, a changed file, a validation run,
a blocker, a change of plan), so a stop at any point leaves a current task reference, state and next action.
Replace the previous state; do not append a log of steps.

## Finish a task

Read this section alone at the end of a task: it needs no other part of this file.

1. Record every check with `lliki task verify run <id> --shared -- <command>`: the test
   command itself, no pipe and no `|| true`, no secrets. `lliki task verify status <id>`
   says whether a result still holds before you repeat it; valid means the check can be
   skipped, never that someone reviewed the work.
2. A failed or outdated check, a blocker or a missing record is never left out to save
   tokens: a line says so.
3. Promote only what changed: an accepted decision, a confirmed lesson, durable truth in
   `wiki/docs/`, and a concise result in the task with `lliki task append TASK-... --heading Result --file result.md`.
   Refresh the index (`lliki status --fix`), then commit the work and these documents
   with a clear message.
4. Complete the task: `lliki task complete <id> --no-json --not-verified "what was not checked"`.
   It writes the evidence (commits, file hashes, checks) and clears the scratchpad when it
   succeeds (a failure keeps it), so do not write that by hand.
   Read its notes; a note is not a decision, and nothing is rewritten for you. Commit the
   record. Then `lliki task verify status <id>` names any listed file that changed since;
   if one did, run `lliki task evidence capture <id>` and commit again.
5. Validate: `lliki status --strict --json`; in a clone run it on the commit.
6. Review in a new session; without a second agent, give the user the block
   "For the reviewer, to copy:" that step 4 printed. `lliki task summary <id>` shows the
   work again, and `lliki task summary <id> --since COMMIT` shows what changed since the
   last review.

Work that stops before it is finished: `lliki task standby <id>` saves the handover and
clears the scratchpad; do not use it in place of completing a task.

## Lint Workflow

Deterministic structural lint is owned by `lliki doctor`. It checks local files
without an LLM, network service, credential, vector store, or embedding system.

Structural checks include repository paths named by `wiki/docs/` that do not
exist (`doc-missing-path`), relative Markdown links or images in a shared wiki
document whose target does not exist (`doc-missing-link`), and superseded
decisions whose Status is not marked (`decision-supersession-unmarked`). All are
heuristics over text: fenced code, examples, placeholders and generated or local
paths are not reported. Mismatches between a document and the code are not
detectable mechanically.

`doc-missing-link` reads an ordinary inline link or image resolved from its own
document's folder, after removing an anchor and query and decoding `%20`. Web and
mail links, pure anchors, placeholders, code, HTML comments and lines that
present an example are silent; code means fenced code, inline code, and every
line indented by four spaces or a tab (also a fence inside a list step), so a
link in a deeply indented list line is missed. Reference-style links and a
destination with parentheses are not read, a destination with a filename but no
folder and no dot is treated as a placeholder, an anchor is not checked, and a
link that leaves the repository is not followed. Names are compared by exact
case and Unicode form (NFC and NFD are the same) on every system. A missing
target that Git ignores is silent, as is one in `wiki/raw` or under
`wiki/notes/`. A private note keeps its name in a message about itself and is
hidden in a message about another file. A link target is reported only as
`doc-missing-link`, never as `doc-missing-path` too.

A statement can name the file that backs it: place `<!-- backed-by: path[, path]; reviewed: COMMIT -->`
after the statement. `lliki doctor` warns (`doc-backing-missing`, `doc-backing-changed`) when a named file is
missing, or changed after COMMIT (committed or uncommitted), and reports an unknown COMMIT as information. The
marker records that a person checked the statement against the file at COMMIT; it does not verify the statement.
Update the marker when the statement is checked again.

Semantic lint is owned by the `review-wiki` prompt. It checks meaning,
freshness, contradictions, evidence, and information placement. Semantic lint
must make focused evidence-supported corrections and must not rewrite the whole
wiki.

## Promotion Workflow

Use at task completion or when a conclusion becomes durable.

1. Verify acceptance criteria and validation evidence.
2. Update the task's overall status, concise final result, and validation
   summary.
3. Promote accepted rationale to `wiki/decisions.md` only when a real decision
   was made.
4. Promote reusable confirmed findings to `wiki/lessons_learned.md`.
5. Update `wiki/docs/` only when current validated project behavior changed.
6. Resolve or clearly mark affected exploratory material.
7. Refresh the generated tasks index when task metadata changed.
8. Do not copy scratchpad history or long evidence dumps into the completed
   task. Run checks through `lliki task verify run <id> --shared -- <command>`, the test
   command itself without a pipe or `|| true`; `lliki task complete <id>`
   then writes the commits, changed files with hashes and check results and clears
   `wiki/tasks/scratchpad.md` when it succeeds. State what was not checked with
   `--not-verified`.
9. `lliki task complete <id>` prints advisory notes for maintained docs that name a
   file the task changed or still have unticked checkboxes. Review them by hand;
   nothing is rewritten automatically.
10. Without the CLI, reset `wiki/tasks/scratchpad.md` to its inactive template after the
    completion; with it, completion already cleared the scratchpad.

Superseding a decision: the new entry says `supersedes DEC-nnn` and the replaced
entry's Status becomes `Superseded by DEC-nnn` (or `Accepted; partly superseded
by DEC-nnn` for a narrow change). Lessons may carry a `Type` (pitfall, failed
approach, confirmed behaviour); untyped lessons remain valid.

Each rejected option in a decision's `Options considered` carries its reason (`Option — why not: reason`); the
chosen option belongs in `Decision`. `decisions new --options` refuses an option without a reason, or one whose
reason contains `; `. Entries
written before this rule keep their text, and doctor reports the gap only as advisory information.

## Provenance

For implementation-sensitive or high-impact claims, preserve enough evidence to
recheck the claim. Use lightweight references such as:

```markdown
## Evidence

- Source: `src/...`
- Tests: `tests/...`
- Requirement: `TASK-123` or external specification
- Validated against commit: `abc1234`
- Last reviewed: 2026-08-01
```

Do not require every page to contain every field. Prefer links and exact paths
over copied source text.

## Staleness

- A wiki statement is not authoritative merely because it is newer.
- Verify implementation-sensitive claims against source, tests, configuration,
  or specifications.
- When a page is suspected stale, mark the affected statement or section rather
  than invalidating unrelated content.
- Use `Needs validation` when evidence is incomplete.
- Update `Last reviewed` only after a real evidence-backed review.
- Never create timestamp-only edits.
- Scratchpad snapshots are hints for staleness detection, not authority.

## Contradictions

Use this authority order and do not silently discard material contradictions:

1. Applicable safety, security, and legal constraints.
2. Explicit instructions for the current task.
3. Reproducible measurements and approved hardware evidence.
4. Exact-part authoritative specifications, schematics, and errata.
5. Source code, generated configuration, build configuration, and linker data.
6. Accepted decisions and maintained documentation.
7. Active tasks and confirmed lessons.
8. Exploratory material.
9. Local scratchpad handover.
10. Generic model or skill knowledge.

When claims conflict, identify the conflicting claims and evidence, prefer the
higher-authority evidence when resolvable, correct the maintained page instead
of creating a parallel conflicting page, mark replaced decisions as superseded,
and preserve unresolved conflicts with the evidence required to resolve them.
<!-- lliki:managed:end id=wiki-rules -->
