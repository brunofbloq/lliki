---
id: "TASK-146"
type: task
title: "Replace personal names in example paths"
status: completed
priority: normal
created: "2026-12-31"
updated: "2026-12-31"
tags: []
base_commit: "1e886e1feb94"
completed: "2026-12-31"
---

# Goal

The examples in documents and tests hold no real user name and no folder name that points to an organisation.

# Context

- `tests/test_wp06_session_import.py` (`test_observed_windows_names`) and `wiki/docs/SESSION_IMPORT.md` use example paths with a real user name. The name has a space, and the test needs one: `encode_claude_project` must turn it into `-`.
- `wiki/docs/CONFIGURATION.md` has two `/home/<first name>/` examples.
- One path in the test also holds a folder name that points to an organisation.
- `tests/test_wp03_config_templates.py` already uses an invented name with a space. `tests/test_wp06_learning.py` and `tests/test_benchmark_guard.py` use neutral names.
- The account name of the repository owner in URLs, package metadata, author fields and copyright notices is intended and stays.

Do not write the real name or the organisation in this task, a commit message or the changelog.

# Scope

- Replace the names in these three files by neutral ones, with a space in the Windows paths.
- Replace the folder name that points to an organisation by a neutral one as well, in the path and in the expected value.
- Search all tracked files for more, including Windows paths, encoded project names such as `C--Users-...`, `/home/` and `/Users/`.

Out of scope: rewriting the Git history, a permanent scanner, and a new dependency.

# Acceptance Criteria

- `git grep -nIE "/home/|/Users/|Users[^A-Za-z]+[A-Z]"` finds only neutral names; the result lists the search commands and the kinds of matches that stay.
- The Windows test still has a user name with a space, a hidden folder and a dot in a folder name, and its expected values differ from before only by the replaced names.
- `encode_claude_project` is unchanged.
- No example path in the three files holds a folder name that points to an organisation. The result says that this was checked, without the name.
- The difference of this task has no added line with the real name or the organisation.

# Validation

`tests/test_wp06_session_import.py`, and `lliki check --strict` in a clean clone.

# Constraints

- Python 3.9 or later, no new dependency, linear text patterns, and the same result on Windows.
- A failed or outdated check, a blocker or a missing record is never left out to save tokens: a line says so.
- "valid" is never presented as "reviewed". JSON may gain keys; none is removed or changes its meaning.

# Allowed Paths

- `wiki/docs/SESSION_IMPORT.md`, `wiki/docs/CONFIGURATION.md`, `tests/test_wp06_session_import.py`, `CHANGELOG.md`

# Dependencies

- None.

<!-- lliki:managed:start id=task-checks -->
# Recorded checks

- `python3 -m unittest discover -s tests -p test_wp06_session_import.py`: passed, 30 tests at `50b26aca2add` (2026-12-31)
- `python3 -m lliki templates validate`: passed at `50b26aca2add` (2026-12-31)
<!-- lliki:managed:end id=task-checks -->

## Result

- Example paths in the test and the two documents use neutral names. The Windows test keeps a user name with a space, a hidden folder and a dot in a folder name; its expected values differ only by the replaced names. `encode_claude_project` is unchanged.
- The folder name that pointed to an organisation was replaced in the path and in the expected value. Checked: no example path in the three files holds such a name.
- Searches over all tracked files: `git grep -nIE "/home/|/Users/|Users[^A-Za-z]+[A-Z]"`; `git grep -nIiE "[A-Z]--Users|-home-|-Users-|Users(\\\\)+|Documents and Settings"`; `git grep -nIE "[A-Z]:(\\\\|/)"`; and one search, ignoring case, for the replaced names themselves.
- Matches that stay: invented or generic user names in tests and documents (`Ana Silva`, `dev`, `user`, `me`, `bench`), the temporary home prefix of the tests, system paths such as `C:\Windows`, and the search patterns in this task.
- Outside example paths, the names remain only in ownership and author data (URLs, package metadata, the Debian changelog, copyright) and in the release task `RELEASE-001`, which describes the change of owner. These were not changed. The old names also stay in the Git history, which is out of scope.
- Full suite on Python 3.14, split by module: 72 modules passed. `tests/test_wp06_session_import.py` also passed on 3.9.

<!-- lliki:managed:start id=task-completion -->
# Completion Evidence

- Commits: `1e886e1feb94` to `50b26aca2add`
- Files changed: 4, fingerprint `a752f001bb74`
  - `CHANGELOG.md` @ `67ac74f4fc09`
  - `tests/test_wp06_session_import.py` @ `0d9f93f7d558`
  - `wiki/docs/CONFIGURATION.md` @ `f79ec8f7288e`
  - `wiki/docs/SESSION_IMPORT.md` @ `6e3171e044f3`
- Checks: 2 valid (see Recorded checks)
- Not verified: Windows, macOS and hosted CI; the full suite ran on Python 3.14 only.
<!-- lliki:managed:end id=task-completion -->
