---
id: "TASK-099"
type: task
title: "Lesson types, one known-issues list, stale-doc advisories and doctor path checks"
status: completed
priority: normal
created: "2026-12-25"
updated: "2026-12-25"
tags: ["knowledge", "doctor", "templates", "docs"]
completed: "2026-12-25"
---

# Goal

Keep the wiki's knowledge in one place and make the stale cases the benchmark
showed mechanically visible where that is possible:

- lessons carry an optional, filterable type;
- one lasting known-issues list holds open items that are not owned by a task;
- progress and status live only in task files and generated indexes;
- superseding a decision marks the replaced one;
- completing a task lists, as advisory only, the maintained docs that may now be
  stale;
- `lliki doctor` warns about referenced repository paths that do not exist.

# Context

- Benchmark evidence (external A/B benchmark, not copied here): the evidence for
  lesson types and known issues is weak (a small sample, and the recall gap was
  partly a scoring artefact), so this part stays small.
- Observed stale cases: "stage 1 of 6, no code yet" after completion; a replaced
  decision still Accepted; an unticked check already covered by a test; a doc
  naming `style.css` when the file is `reader.css`.
- Behaviour mismatches between a document and the code cannot be detected
  mechanically. The checks below cover structure only.
- Lessons and decisions are append-only; existing untyped lessons stay valid.
- Managed templates reach existing repositories through `lliki update`
  (`template-pack.json`, `template_pack_version`).

# Acceptance Criteria

- `lliki lessons new --type` accepts `pitfall`, `failed approach` or
  `confirmed behaviour` (hyphen, underscore and US spelling accepted); an
  untyped lesson is written as before; `lliki lessons list --type X` filters;
  JSON gains the entry's `type` (null when untyped). Invalid types are refused
  with nothing written.
- `wiki/tasks/known-issues.md` is a managed create-only template; it has no front
  matter, is not a task, and entries leave the list only when resolved.
- The wiki rules state the placement rules (progress/status, known issues,
  supersession, completion advisory) in the managed `wiki-rules` section and in
  the template.
- `lliki doctor` warns `decision-supersession-unmarked` when a decision says it
  supersedes another whose Status does not mention "superseded", and
  `doc-missing-path` when a maintained doc in `wiki/docs/` names a repository path
  that does not exist. Code fences, example lines, placeholders, globs, URLs,
  generated or local paths are not reported.
- `lliki task complete` adds advisory notes (never edits): maintained docs that
  name a file changed on the branch or in the working tree, and docs with
  unticked checkboxes.
- `lliki doctor --strict` and `lliki index --check` pass on this repository.
- Template pack version bumped; CHANGELOG under Unreleased; Python 3.9
  compatible; no new dependency.

# Implementation

- Lesson types: `src/lliki/core/records.py` (type normalization, filter, JSON),
  `src/lliki/cli.py` (`--type` on `lessons new` and `lessons list`).
- Known issues and rules: `src/lliki/templates/wiki/tasks/known-issues.md`,
  `src/lliki/templates/wiki/wiki-rules.md`, `src/lliki/templates/wiki/decisions.md`
  and `lessons_learned.md` comments, `template-pack.json`, the repository's own
  `wiki/` copies; `IGNORED_TASK_FILENAMES` lists `known-issues.md`.
- Doctor: `src/lliki/core/docrefs.py` (shared path, checkbox and supersession
  reads), `src/lliki/core/doctor.py` (two warnings and hints).
- Completion advisory: `src/lliki/core/gitinfo.py` (`changed_paths`),
  `src/lliki/core/lifecycle.py` (`advisories` in the result), `format_result`.
- Stale repository statements fixed in `wiki/docs/` (DESIGN, docs-index, SAFETY,
  IMPLEMENTATION_CHECKPOINTS, TRIAL_EVIDENCE) and six partially superseded
  decisions marked in `wiki/decisions.md`.
- Decision records: to be added with the implementation.

# Validation

- `tests/test_knowledge_hygiene.py` (18 tests: lesson types, known-issues template,
  doc-path checks, supersession checks, completion advisories): pass.
- Full suite `python3 -m unittest discover -s tests` with `TMPDIR` isolated and
  `GIT_CEILING_DIRECTORIES=/tmp` (and `LLIKI_NO_INPUT` unset): 1023 tests OK, 2 skipped.
  Two existing modules pinned the old JSON shape and the example init set; both were
  adjusted only where the change is intended (typed-only `type` key; the example
  repository ships `known-issues.md` and the refreshed `wiki-rules.md`).
- `compileall -q src`, `lliki templates validate`: OK.
- Python 3.9 (`/tmp/py39venv`): AST parse of the nine changed modules and import of the
  changed packages OK; the three touched test modules pass under 3.9.
- `lliki doctor --strict`: 0 errors, 0 warnings. `lliki index --check`: ok.
- Not run: Windows and macOS; any GitHub Actions run (pending the PR).

# Result

Done. Lesson types (optional, filterable, JSON `type` on typed lessons only),
one taskless `wiki/tasks/known-issues.md` (managed create-only, template pack 0.5.0),
doctor heuristics `doc-missing-path` and `decision-supersession-unmarked`, advisory
notes at `task complete` (never edits), wiki rule updates, six decision statuses marked,
and stale repository statements fixed. Known limits: behaviour-versus-code mismatches
are not mechanically detectable; `wiki/docs/IMPLEMENTATION_CHECKPOINTS.md` is still a
status log and should move to task files (follow-up); KI-001 open.
