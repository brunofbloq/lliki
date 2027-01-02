---
id: "TASK-145"
type: task
title: "Report relative Markdown links whose target does not exist"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "0754fff61140"
completed: "2026-12-31"
---

# Goal

`lliki doctor` and `lliki check` report an ordinary relative Markdown link that leads nowhere.

# Context

Tried at `8c7993e` with a document in `wiki/docs/`:

- Silent: `[the guide](missing-guide.md)` and `[two](../docs/gone.md)`.
- Reported: `[three](wiki/docs/gone3.md)` and dead repository paths in code, as `doc-missing-path`; a dead `[[link]]`, as a broken wiki link.

The cause is in `core/docrefs.py`: `_candidate` drops every path that begins with `..`, and `path_references` keeps a path only when its first part is a known top folder. `doc-missing-path` covers `wiki/docs/` only; the check of `[[links]]` covers all shared wiki documents.

# Scope

- Relative links in the shared wiki documents that the `[[link]]` check reads, resolved from the folder of their own document.
- Remove the anchor, decode `%20`, and read targets in `<...>`.
- Fix the real dead links that the check finds in this repository.

Out of scope: checking that an anchor exists, web links, and following a link that leaves the repository.

# Acceptance Criteria

- Both silent examples are reported by `doctor` and `check`. A link to an existing file or folder is not, also with an anchor, `%20`, `<...>` or a title.
- Silent: web and mail links, a pure anchor, placeholders, code, and HTML comments.
- A link that leaves the repository is not followed, and no file outside is touched.
- Each dead link gives one finding; none is reported here and as `doc-missing-path`.
- A private document is not named, neither as source nor as target.
- Names that differ only in case give the same result on every system, or the documentation states the limit.
- The result gives the number of findings in this repository before the fixes, how many were real, and how each false one was handled. Afterwards `lliki check --strict` passes in a clean clone.
- The changelog says that `--strict` can now report links that were silent before.

# Validation

`tests/test_knowledge_hygiene.py`, `tests/test_index_consistency.py`, `tests/test_private_routes.py`, new tests, and a slow-input test for the pattern.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `src/lliki/core/docrefs.py`, `src/lliki/core/doctor.py`, `src/lliki/core/links.py`, `tests/`, `wiki/`, `CHANGELOG.md`

# Dependencies

- [[tasks/TASK-144-recognise-supersession-sentences-and-credit-the-right]] changes the same files.

## Result

`doc-missing-link` (warning, `lliki doctor` and `lliki check`) reports an ordinary inline Markdown link or image in a shared wiki document whose target does not exist. The target is resolved from the document's own folder by `core/docrefs.relative_links`, which reuses the existing reading rules (`_outside_code`, `_outside_fences`, `_LINK`, `_EXAMPLE`, `_PLACEHOLDER`, `_KNOWN_EXTENSIONS`): anchors are removed, `%20` is decoded, `<...>` destinations and titles are read, and a plain destination stops at a parenthesis so a hostile line stays linear. Web and mail links, pure anchors, placeholders, fenced and inline code, HTML comments and lines that present an example or history are silent; reference-style links and destinations with parentheses are not read, an anchor is not checked, and a link that leaves the repository is not followed. `core/doctor.py` compares every component by exact case in NFC through a cached folder listing and never follows a link component, so case-insensitive filesystems and NFC/NFD spellings give the same result; a link target is no longer reported as `doc-missing-path`, which now covers only inline code spans in `wiki/docs/`. Private documents are skipped as source, and a private note keeps its name in a message about itself but its name is hidden, in any case or Unicode form, in a message about another file.

In this repository before the false-positive rules, the naive check found 5 links and all 5 were false: `wiki/notes/lliki_agent_memory_architecture.md` named `other-page.md`, `wiki/tasks/TASK-112-baseline-of-the-first-use-experience.md` named `../../a.py`, and `wiki/tasks/TASK-145-report-relative-markdown-links-whose-target-does-not-exist.md` named `missing-guide.md`, `../docs/gone.md` and `wiki/docs/gone3.md`; each was inside an inline code span. Stripping inline code spans with the existing `_outside_code` rule removed all 5. With the final rules the repository, `wiki/docs/examples`, `src/lliki/templates` and a repository fresh from `lliki init` give 0 findings; 0 were real dead links, so no document needed a fix.

Linear time: one 64 KB line of `[`, `](`, spaces, backticks or `<!--` with a link stays under 0.01 s (64 KB of `](` repeated 0.006 s). With 1,000 tasks, `lliki check --json` median: before 0.680 s, after 0.684 s in-process (subprocess wall 0.803 s to 0.813 s).

Review correction (`19b527c`): lines indented by four spaces or a tab are not checked, so an indented code block and a fence inside a list step are silent (a link in a deeply indented list line is missed, as documented). A missing target that Git ignores is silent, asked in one `git check-ignore` call for all missing targets, with `<target>/any` asked too so an ignored folder counts and with no call when nothing is missing; targets in `wiki/raw` and under `wiki/notes/` are silent too, and without Git nothing changes. A path inside a submodule is left out of that question, and a failed question is split so the answers for the other paths are not lost. Any relative target with a filename and a dot is checked (`.pdf`, `.jpg` ...), a query is cut off before looking, and a filename with no folder and no dot is treated as a placeholder. Names compare in NFC, so NFC and NFD spellings count as the same. Folder listings are cached once per run. A private note keeps its name in a message about itself and is hidden, also in another case or Unicode form, in a message about another file. Speed with 1,000 tasks: 0 links 0.691 s before and 0.703 s after (1.02 times); 10 links each (10,000 links) 0.714 s before and 0.859 s after (1.20 times), median in-process. The wider extension rule adds no finding on this repository, the examples or the templates.

Validation after the rebase onto `feat/improve-token-handover-loop` (`0754fff`): 75 test modules in separate processes on Python 3.14.10, 1555 tests, 4 skipped, no failure; 206 tests in the affected modules on Python 3.14.10 and 3.9.25, no failure; `lliki templates validate` passes; `lliki check --strict` in a clean clone: 0 errors and 0 warnings.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m lliki templates validate`: passed at `78a56475bc09` (2026-12-31)
- `env -u LLIKI_NO_INPUT PYTHONPATH=src python3 -m unittest tests.test_knowledge_hygiene tests.test_index_consistency tests.test_private_routes tests.test_private_scope tests.test_combined_check tests.test_traversal_pruning tests.test_onboarding_examples tests.test_validation_hints tests.test_regular_files`: passed, 206 tests at `78a56475bc09` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `0754fff61140` to `78a56475bc09`
- Files changed: 7, fingerprint `29d07a598e16`
  - `CHANGELOG.md` @ `b0028e3ab2c4`
  - `src/lliki/core/docrefs.py` @ `ce71a231f0a1`
  - `src/lliki/core/doctor.py` @ `c704223e1d0b`
  - `src/lliki/templates/wiki/wiki-rules.md` @ `aa9fd066f0c1`
  - `tests/test_knowledge_hygiene.py` @ `f345112f9c85`
  - `wiki/docs/examples/minimal-repo/wiki/wiki-rules.md` @ `aa9fd066f0c1`
  - `wiki/wiki-rules.md` @ `aa9fd066f0c1`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI: nothing is pushed.
<!-- lliki:managed:end id=task-completion -->
