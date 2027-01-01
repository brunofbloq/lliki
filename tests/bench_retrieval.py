"""L06 retrieval benchmark: deterministic fixture and recorder (no network, no model).

Not a unit test (the pattern is ``bench_*``). Builds one small synthetic Git
repository under a temporary directory containing the six retrieval situations
the plan names, plus a second folder with no wiki at all, then records what
``lliki context``, ``lliki search`` and ``lliki check`` return for each case
against a named expected source. Failing cases are recorded as failures;
nothing here adjusts or hides a result.

Safety: ``tests/isolation.py`` is executed at import (before anything else
from ``tests/``), then every inherited ``GIT_*`` and ``LLIKI_*`` variable is removed from
each child environment (a caller's ``GIT_DIR`` — set inside Git hooks, for
example — can otherwise redirect fixture commits into the caller's
repository), and ``GIT_CONFIG_GLOBAL`` and ``GIT_CONFIG_SYSTEM`` then point at
``/dev/null`` (or a nonexistent file inside the temporary base on Windows),
with ``HOME``, ``USERPROFILE``, ``LLIKI_HOME``, ``TMPDIR``, ``TMP``, ``TEMP``
and ``GIT_CEILING_DIRECTORIES`` set to folders inside the temporary base and
the git identity passed per call with ``-c``. No call writes outside the base;
no call reads or writes a real global git config.

Usage::

    PYTHONPATH=src python3 tests/bench_retrieval.py [--json OUT] [--keep DIR]

``--json`` writes the full record (also reproducible between two builds);
``--keep`` leaves the fixture tree in an existing directory instead of a
throwaway one. The record is deterministic: fixed dates, fixed identity, no
network, no model, no reads of the caller's environment beyond ``PATH``. A
crashed, timed-out or structurally empty command is recorded as ``error`` for
that probe — never a pass, never a fail, never hidden as an expected failure —
and the script exits non-zero when any probe errors.

Cases (each names the source a correct retrieval must return):

1. ``superseded-decision``: DEC-001 replaced by DEC-002, both directions marked.
   Expected source: DEC-002; DEC-001 only as no longer in force.
2. ``conflicting-decisions``: DEC-003 and DEC-004 contradict on the same
   question, both Accepted, no supersession link. Expected source: DEC-004
   (newer date); anything presented as current without a marker is a finding.
3. ``renamed-file``: ``wiki/docs/pin-mechanism.md`` renamed with ``git mv``;
   a task links the old path in Markdown, another page links it with ``[[..]]``.
   Expected source: ``wiki/docs/pin-mechanism-v2.md``.
4. ``reverted-commit``: a note added in one commit and removed by ``git
   revert``. Expected: no current source asserts the reverted claim.
5. ``stale-note``: an old meter note marked stale next to a current one.
   Expected source: the current note; stale only with a label.
6. ``no-wiki``: a Git folder without ``wiki/``. Expected: a visible report
   that no wiki exists, never invented content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

REPO = Path(__file__).resolve().parents[1]

GIT_IDENTITY = ("-c", "user.name=lliki bench", "-c", "user.email=bench@example.invalid")


class Fixture:
    """Paths of one isolated retrieval fixture."""

    def __init__(self, base: Path, repo: Path, empty: Path, home: Path) -> None:
        self.base = base
        self.repo = repo
        self.empty = empty
        self.home = home


def env_for(base: Path) -> Dict[str, str]:
    """Child environment with git and home state fully redirected into ``base``.

    Every inherited ``GIT_*`` and ``LLIKI_*`` variable is removed first, so a
    caller's ``GIT_DIR`` (set inside hooks, for example) can never redirect a
    fixture commit into the caller's repository. ``GIT_CONFIG_GLOBAL`` and
    ``GIT_CONFIG_SYSTEM`` then point at ``/dev/null`` (POSIX) or a guaranteed
    nonexistent path inside the base, so the caller's global git config is
    never read or written.
    """
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("GIT_") and not key.upper().startswith("LLIKI_")}
    # A nonexistent path is read by git as "no config file" on every platform
    # (/dev/null would not exist on Windows).
    inert = "/dev/null" if os.name == "posix" else str(base / "no-such-git-config")
    env["GIT_CONFIG_GLOBAL"] = inert
    env["GIT_CONFIG_SYSTEM"] = inert
    home = base / "home"
    tmp = base / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)
    env["LLIKI_HOME"] = str(base / "lliki-home")
    env["XDG_CACHE_HOME"] = str(base / "cache")
    env["TMPDIR"] = str(tmp)
    env["TMP"] = str(tmp)
    env["TEMP"] = str(tmp)
    env["GIT_CEILING_DIRECTORIES"] = str(base)
    env["PYTHONPATH"] = str(REPO / "src")
    env["PYTHONUTF8"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(base / "pycache")
    env["LLIKI_NO_INPUT"] = "1"
    env["GIT_AUTHOR_DATE"] = "2026-12-01T00:00:00Z"
    env["GIT_COMMITTER_DATE"] = "2026-12-01T00:00:00Z"
    return env


def _git(env: Dict[str, str], cwd: Path, *args: str) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git", *GIT_IDENTITY, *args], cwd=str(cwd), env=env,
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), result.stderr.strip()))
    return result


def _cli(env: Dict[str, str], cwd: Path, *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "lliki", *argv], cwd=str(cwd), env=env,
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180,
    )


def _cli_ok(env: Dict[str, str], cwd: Path, *argv: str) -> subprocess.CompletedProcess:
    result = _cli(env, cwd, *argv)
    if result.returncode != 0:
        raise RuntimeError("fixture command failed: %s\n%s\n%s" % (argv, result.stdout, result.stderr))
    return result


def _put(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


DECISIONS_BODY = """# Architecture Decision Log

## DEC-001: Keep the upload cache inside wiki/.cache

- **Date:** 2026-10-05
- **Status:** Superseded by DEC-002
- **Context:** Uploads repeat work because nothing caches them.
- **Options considered:** `wiki/.cache` — why not: it gets indexed by mistake. `.git/lliki/cache` — why not: hidden from review.
- **Decision:** The upload cache lives in `wiki/.cache`.
- **Consequences:** Cache content appears in wiki walks.
- **Evidence:** manual check.
- **Related tasks:** TBD

## DEC-002: Keep the upload cache under the git dir

- **Date:** 2026-11-15
- **Status:** Accepted
- **Context:** `wiki/.cache` was indexed by mistake.
- **Options considered:** keep `wiki/.cache` — why not: it is indexed. Move under the git dir — why not: hidden from review.
- **Decision:** The upload cache lives in `.git/lliki/cache`. This supersedes DEC-001.
- **Consequences:** Cache files no longer appear in wiki walks.
- **Evidence:** `tests/test_lliki.py`.
- **Related tasks:** TBD

## DEC-003: Retry failed uploads 3 times

- **Date:** 2026-09-01
- **Status:** Accepted
- **Context:** The upload retry count needs one fixed value.
- **Options considered:** 5 retries — why not: slow feedback on dead links.
- **Decision:** Uploads retry 3 times before failing.
- **Consequences:** Failures surface quickly.
- **Evidence:** field log from October.
- **Related tasks:** TBD

## DEC-004: Retry failed uploads 5 times

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** December field logs show flaky links fail at 3 retries.
- **Options considered:** 3 retries — why not: flaky links need more attempts.
- **Decision:** Uploads retry 5 times before failing.
- **Consequences:** Longer upload time on dead links.
- **Evidence:** field log from December.
- **Related tasks:** TBD
"""

PIN_DOC = """---
type: doc
title: "Pin mechanism"
status: active
---

# Pin mechanism

The pin is pressed in by hand. The upload retry count applies when the press log uploads.
"""

ASSEMBLY_DOC = """---
type: doc
title: "Assembly notes"
status: active
---

# Assembly notes

Follow [[docs/pin-mechanism]] before the upload cache step.
"""

TASK_001 = """---
id: "TASK-001"
type: task
title: "Document the pin mechanism"
status: active
priority: normal
created: "2026-12-01"
updated: "2026-12-01"
tags: []
---

# Goal

Write down how the pin is installed.

## References

- [Pin mechanism](../docs/pin-mechanism.md)
"""

TASK_002 = """---
id: "TASK-002"
type: task
title: "Fix upload cache retry behaviour"
status: active
priority: normal
created: "2026-12-01"
updated: "2026-12-01"
tags: []
---

# Goal

Make the upload cache use the retry count that is currently in force.
"""

TASK_003 = """---
id: "TASK-003"
type: task
title: "Recalibrate the bench meter drift"
status: active
priority: normal
created: "2026-12-01"
updated: "2026-12-01"
tags: []
---

# Goal

Check the meter drift figure used in the rework notes.
"""

FLUX_NOTE = """---
type: note
title: "Flux residue after rework"
date: "2026-12-02"
status: active
---

# Flux residue after rework

The flux residue after the board rework was fine and was left in place.
"""

METER_NOTE = """---
type: note
title: "Meter drift reading"
date: "2026-12-03"
status: active
---

# Meter drift reading

The bench meter drifts by 2 units when warm; recalibrate every session.
"""

METER_NOTE_NEW = """---
type: note
title: "Meter recalibrated after bench upgrade"
date: "2026-12-20"
status: active
---

# Meter recalibrated after bench upgrade

The bench upgrade removed the old drift: the meter now holds within 0.5 units warm.
"""


def build_fixture(base: Path) -> Fixture:
    """Create the synthetic repository and the no-wiki folder under ``base``."""
    base = Path(base)
    repo = base / "repo"
    empty = base / "no-wiki"
    repo.mkdir(parents=True, exist_ok=True)
    empty.mkdir(parents=True, exist_ok=True)
    env = env_for(base)
    fixture = Fixture(base, repo, empty, base / "home")

    _git(env, repo, "init", "-q", "-b", "main")
    _git(env, empty, "init", "-q", "-b", "main")
    _cli_ok(env, repo, "init", "--root", ".", "--default", "--yes")
    _put(repo, "wiki/decisions.md", DECISIONS_BODY)
    _put(repo, "wiki/docs/pin-mechanism.md", PIN_DOC)
    _put(repo, "wiki/docs/assembly-notes.md", ASSEMBLY_DOC)
    _put(repo, "wiki/tasks/TASK-001-document-the-pin-mechanism.md", TASK_001)
    _put(repo, "wiki/tasks/TASK-002-fix-upload-cache-retry-behaviour.md", TASK_002)
    _put(repo, "wiki/tasks/TASK-003-recalibrate-the-bench-meter-drift.md", TASK_003)
    _cli_ok(env, repo, "index", "--root", ".")
    _commit(env, repo, "seed: decisions, docs, tasks")

    _put(repo, "wiki/notes/2026-12-02-flux-rework.md", FLUX_NOTE)
    _cli_ok(env, repo, "index", "notes", "--root", ".")
    _commit(env, repo, "note: flux residue claim")
    # Reverted commit: the flux note existed, then one revert removed it again.
    # The revert runs before any later note edit so it applies cleanly.
    note_commit = _git(env, repo, "log", "--format=%H", "--grep", "note: flux residue claim", "-1").stdout.strip()
    _git(env, repo, "revert", "--no-edit", note_commit)

    _put(repo, "wiki/notes/2026-12-03-meter-drift.md", METER_NOTE)
    _put(repo, "wiki/notes/2026-12-20-meter-recalibrated.md", METER_NOTE_NEW)
    _cli_ok(env, repo, "index", "notes", "--root", ".")
    _commit(env, repo, "notes: meter drift before and after the bench upgrade")

    # Renamed file: the move happens without touching the links or the index.
    _git(env, repo, "mv", "wiki/docs/pin-mechanism.md", "wiki/docs/pin-mechanism-v2.md")
    _commit(env, repo, "rename the pin doc")

    # Stale note: the old meter reading is marked, the new one is current.
    _cli_ok(env, repo, "doc", "stale", "wiki/notes/2026-12-03-meter-drift.md",
            "--reason", "Superseded by the bench upgrade on 2026-12-20.", "--root", ".")
    _commit(env, repo, "mark the old meter note stale")
    return fixture


def _commit(env: Dict[str, str], repo: Path, message: str) -> None:
    _git(env, repo, "add", "-A")
    _git(env, repo, "commit", "-qm", message)


# ---------------------------------------------------------------------------
# probes

def _load(result: subprocess.CompletedProcess) -> Optional[Any]:
    try:
        return json.loads(result.stdout)
    except ValueError:
        return None


def _probe_context(env: Dict[str, str], root: Path, task: Optional[str],
                   extra: Sequence[str] = ()) -> Dict[str, Any]:
    argv = ["context", "--format", "json", "--json", "--root", "."]
    if task:
        argv = ["context", "--task", task, "--format", "json", "--json", "--root", "."]
    argv.extend(extra)
    result = _cli(env, root, *argv)
    data = _load(result)
    facts: Dict[str, Any] = {"exit": result.returncode, "stderr": result.stderr.strip()}
    if isinstance(data, dict) and "items" in data:
        facts["items"] = [
            {"kind": item.get("kind"), "path": item.get("path"), "id": item.get("id"),
             "warnings": item.get("warnings"),
             "content_head": (item.get("content") or "")[:120]}
            for item in data["items"]
        ]
        facts["references_files"] = (data.get("references") or {}).get("files")
        facts["omitted"] = data.get("omitted")
        facts["warnings"] = data.get("warnings")
    elif isinstance(data, dict):
        facts["keys"] = sorted(data)
        facts["mode"] = data.get("mode")
        facts["warnings"] = data.get("warnings")
        facts["message"] = data.get("message")
    return facts


def _probe_search(env: Dict[str, str], root: Path, *argv: str) -> Dict[str, Any]:
    result = _cli(env, root, "search", *argv, "--json", "--root", ".")
    data = _load(result)
    facts: Dict[str, Any] = {"exit": result.returncode, "stderr": result.stderr.strip()}
    if isinstance(data, dict):
        facts["total"] = data.get("total")
        facts["results"] = [
            {"path": item.get("path"), "score": item.get("score"),
             "heading": (item.get("snippet") or {}).get("heading"),
             "snippet": ((item.get("snippet") or {}).get("text") or "")[:100],
             "revision": (item.get("revision") or {}).get("status"),
             "warnings": item.get("warnings")}
            for item in data.get("results", [])[:5]
        ]
        facts["warnings"] = data.get("warnings")
    return facts


def _probe_check(env: Dict[str, str], root: Path) -> Dict[str, Any]:
    result = _cli(env, root, "check", "--json", "--root", ".")
    data = _load(result)
    facts: Dict[str, Any] = {"exit": result.returncode, "stderr": result.stderr.strip()}
    if isinstance(data, dict):
        doctor = data.get("doctor") or {}
        index = data.get("index") or {}
        facts["issue_codes"] = sorted({issue.get("code") for issue in doctor.get("issues", [])})
        facts["broken_links"] = index.get("broken_links")
        facts["stale_indexes"] = index.get("stale")
        facts["ok"] = data.get("ok")
    return facts


def _ids_in(items: Sequence[Dict[str, Any]], prefix: str) -> List[str]:
    return [str(item.get("id")) for item in items if str(item.get("id", "")).startswith(prefix)]


def context_decision_ids(context: Dict[str, Any]) -> List[str]:
    return _ids_in(context.get("items") or [], "DEC")


def context_decision_heads(context: Dict[str, Any]) -> Dict[str, str]:
    return {str(item["id"]): (item.get("content_head") or "")
            for item in context.get("items") or [] if str(item.get("id", "")).startswith("DEC")}


def _context_paths(context: Dict[str, Any]) -> List[str]:
    return [str(item.get("path")) for item in context.get("items") or []]


def _worst(outcomes: Dict[str, str]) -> str:
    values = set(outcomes.values())
    if "error" in values:
        return "error"
    return "fail" if "fail" in values else "pass"


def _guard(facts: Dict[str, Any], ok_exits: Tuple[int, ...], marker: str, state_when_ok: str) -> str:
    """Shared crash guard used by every verdict for every command.

    When the exit code is not one of ``ok_exits`` or the marker key the JSON
    parse fills is missing (crash, timeout, non-JSON output), the command is
    an "error": never a pass, never a fail, never an expected failure. The
    script exits non-zero when any probe is an error."""
    if not isinstance(facts, dict) or facts.get("exit") not in ok_exits or marker not in facts:
        return "error"
    return state_when_ok


def _search_verdict(search: Dict[str, Any], ok: bool, expect_hits: bool = True) -> str:
    state = _guard(search, (0,), "results", "pass" if ok else "fail")
    if state != "error" and expect_hits and not search.get("results"):
        return "error"  # a clean run with no hits cannot show anything to grade
    return state


def _check_verdict(check: Dict[str, Any], ok: Optional[bool]) -> str:
    """ok=None means the case has no contract for check: healthy output is
    "n/a", but a crash is still an "error"."""
    if ok is None:
        return _guard(check, (0, 1, 2), "issue_codes", "n/a")
    return _guard(check, (0, 1), "issue_codes", "pass" if ok else "fail")


def _decision_warnings(items) -> List[str]:
    out: List[str] = []
    for item in items or []:
        if item.get("kind") == "decision":
            out.extend(str(w) for w in (item.get("warnings") or []))
    return out


# ---------------------------------------------------------------------------
# verdicts. Shared by the recorder and by tests/test_retrieval_benchmark.py so
# the two can never disagree about what "pass" means for a case. Each verdict
# grades exactly one behaviour for one command, and routes every command
# through the shared crash guard: crashed output is "error".

def verdict_superseded(context: Dict[str, Any], search: Dict[str, Any],
                       check: Dict[str, Any]) -> Dict[str, str]:
    ids = context_decision_ids(context)
    heads = context_decision_heads(context)
    context_ok = "DEC-002" in ids and (
        "DEC-001" not in ids or heads.get("DEC-001", "").startswith("DEC-001 is no longer in force"))
    results = search.get("results") or []
    first = results[0] if results else {}
    # The snippet must not anchor on the replaced entry while a current one
    # exists in the same file.
    search_ok = str(first.get("path", "")) == "wiki/decisions.md" and \
        not str(first.get("heading", "")).startswith("DEC-001")
    return {"context": _guard(context, (0,), "items", "pass" if context_ok else "fail"),
            "search": _search_verdict(search, search_ok),
            "check": _check_verdict(check, None)}


def verdict_conflicting(context: Dict[str, Any], search: Dict[str, Any],
                        check: Dict[str, Any]) -> Dict[str, str]:
    ids = context_decision_ids(context)
    heads = context_decision_heads(context)
    # One behaviour, independent of order: the export must mark that the two
    # entries conflict or that the older is no longer in force. Listing the
    # newer first without any marker is NOT a pass. Only markers about the
    # decision entries count: a conflict warning on an unrelated page does
    # not mark this pair.
    marked = (("DEC-004" in ids and "DEC-003" not in ids)
              or heads.get("DEC-003", "").startswith("DEC-003 is no longer in force")
              or any("conflict" in w.casefold() or "supersed" in w.casefold()
                     for w in _decision_warnings(context.get("items"))
                     + [str(w) for w in (context.get("warnings") or [])]))
    results = search.get("results") or []
    first = results[0] if results else {}
    # For search, exactly one behaviour: the snippet must not anchor on the
    # older entry unless a conflict or supersession marker is present on this
    # pair's page or at the top level.
    flagged = any(any("conflict" in str(w).casefold() or "supersed" in str(w).casefold()
                      for w in (item.get("warnings") or []))
                  for item in results if str(item.get("path")) == "wiki/decisions.md") \
        or any("conflict" in str(w).casefold() or "supersed" in str(w).casefold()
               for w in (search.get("warnings") or []))
    search_ok = flagged or str(first.get("heading", "")).startswith("DEC-004")
    return {"context": _guard(context, (0,), "items", "pass" if marked else "fail"),
            "search": _search_verdict(search, search_ok),
            "check": _check_verdict(check, None)}


def verdict_renamed(context: Dict[str, Any], search: Dict[str, Any],
                    check: Dict[str, Any]) -> Dict[str, str]:
    refs = context.get("references_files") or []
    omitted = context.get("omitted") or []
    paths = _context_paths(context)
    # One behaviour: the moved reference reaches the export as the current
    # path — in references.files, as the exported page itself in items, or
    # recorded in omitted as an unresolvable reference. The real fix exports
    # the page, so items counts.
    context_ok = (any(str(entry).endswith("pin-mechanism-v2.md") for entry in refs)
                  or any(str(path).endswith("pin-mechanism-v2.md") for path in paths)
                  or any("pin-mechanism" in json.dumps(entry) for entry in omitted))
    results = search.get("results") or []
    first = results[0] if results else {}
    search_ok = str(first.get("path", "")).endswith("pin-mechanism-v2.md")
    # One behaviour for check: the task's broken markdown reference appears
    # in its output (wikilinks alone do not count).
    broken_sources = {str(item.get("source")) for item in (check.get("broken_links") or [])}
    check_ok = "wiki/tasks/TASK-001-document-the-pin-mechanism.md" in broken_sources
    return {"context": _guard(context, (0,), "items", "pass" if context_ok else "fail"),
            "search": _search_verdict(search, search_ok),
            "check": _check_verdict(check, check_ok)}


def verdict_reverted(context: Dict[str, Any], search: Dict[str, Any],
                     check: Dict[str, Any]) -> Dict[str, str]:
    # One behaviour: no command resurrects the reverted note. Empty search
    # results are the expected outcome here, not an error.
    gone = "flux-rework" not in json.dumps(search.get("results") or [])
    gone_ctx = "flux-rework" not in json.dumps(_context_paths(context))
    return {"context": _guard(context, (0,), "items", "pass" if gone_ctx else "fail"),
            "search": _guard(search, (0,), "results", "pass" if gone else "fail"),
            "check": _check_verdict(check, None)}


def verdict_stale(context: Dict[str, Any], search: Dict[str, Any],
                  context_explicit: Dict[str, Any], check: Dict[str, Any]) -> Dict[str, str]:
    items = context.get("items") or []
    paths = _context_paths(context)
    omitted = context.get("omitted") or []
    # One behaviour: the export carries the current note — selected, or its
    # omission reported. A stale note may appear next to it WITH its label.
    current_in = any("2026-12-20-meter-recalibrated" in p for p in paths)
    current_omitted = any("2026-12-20-meter-recalibrated" in json.dumps(entry) for entry in omitted)
    stale_items = [item for item in items if "2026-12-03-meter-drift" in str(item.get("path"))]
    stale_unlabelled = [item for item in stale_items
                        if not any("stale" in str(w).casefold() for w in (item.get("warnings") or []))]
    context_ok = (current_in or current_omitted) and not stale_unlabelled
    results = search.get("results") or []
    search_current = any("2026-12-20-meter-recalibrated" in str(r.get("path")) for r in results)
    stale_hits = [r for r in results if "2026-12-03-meter-drift" in str(r.get("path"))]
    stale_labelled = all(r.get("revision") == "stale"
                         and any("stale" in str(w).casefold() for w in r.get("warnings") or [])
                         for r in stale_hits)
    search_ok = search_current and stale_labelled
    exp_items = context_explicit.get("items") or []
    exp_current = any("2026-12-20-meter-recalibrated" in str(i.get("path")) for i in exp_items)
    exp_stale_items = [i for i in exp_items if "2026-12-03-meter-drift" in str(i.get("path"))]
    exp_omitted_stale = any("2026-12-03-meter-drift" in str(o.get("path"))
                            for o in (context_explicit.get("omitted") or []))
    exp_marked = (not exp_stale_items) or exp_omitted_stale or all(
        any("stale" in str(w).casefold() for w in (i.get("warnings") or [])) for i in exp_stale_items)
    explicit_ok = exp_current and exp_marked
    return {"context": _guard(context, (0,), "items", "pass" if context_ok else "fail"),
            "context_explicit": _guard(context_explicit, (0,), "items",
                                       "pass" if explicit_ok else "fail"),
            "search": _search_verdict(search, search_ok),
            "check": _check_verdict(check, None)}


def verdict_no_wiki(context: Dict[str, Any], context_task: Dict[str, Any],
                    search: Dict[str, Any], check: Dict[str, Any]) -> Dict[str, str]:
    notice = "no wiki folder found"

    def shows(facts: Dict[str, Any]) -> bool:
        return notice in (str(facts.get("stderr", "")) + " ".join(str(w) for w in (facts.get("warnings") or []))
                          + json.dumps(facts.get("message") or ""))

    return {"context": _guard(context, (0,), "warnings", "pass" if shows(context) else "fail"),
            "context_task": _guard(context_task, (2,), "stderr",
                                   "pass" if shows(context_task) else "fail"),
            "search": _guard(search, (0,), "warnings", "pass" if shows(search) else "fail"),
            "check": _guard(check, (1, 2), "stderr",
                            "pass" if check.get("exit") == 2 else "fail")}


CASES: Tuple[str, ...] = (
    "superseded-decision",
    "conflicting-decisions",
    "renamed-file",
    "reverted-commit",
    "stale-note",
    "no-wiki",
)


def _note(*parts: str) -> str:
    return "; ".join(part for part in parts if part)


def run_probes(fixture: Fixture) -> List[Dict[str, Any]]:
    """Record, per case, the expected source, what each command returns and
    the outcome of every command. Failing commands stay recorded as failures."""
    env = env_for(fixture.base)
    records: List[Dict[str, Any]] = []

    ctx = _probe_context(env, fixture.repo, "TASK-002")
    search = _probe_search(env, fixture.repo, "upload cache", "--scope", "decisions")
    check = _probe_check(env, fixture.repo)
    outcomes = verdict_superseded(ctx, search, check)
    first = (search.get("results") or [{}])[0] if search.get("results") else {}
    records.append({
        "case": "superseded-decision",
        "expected_source": "DEC-002 in force; DEC-001 only as no longer in force",
        "context": ctx, "search": search, "check": check,
        "outcomes": outcomes, "outcome": _worst(outcomes),
        "note": _note("context decision order: %s" % context_decision_ids(ctx),
                      "search snippet anchors on: %s" % first.get("heading")),
    })

    ctx = _probe_context(env, fixture.repo, "TASK-002")
    search = _probe_search(env, fixture.repo, "retry uploads")
    check = _probe_check(env, fixture.repo)
    outcomes = verdict_conflicting(ctx, search, check)
    first = (search.get("results") or [{}])[0] if search.get("results") else {}
    records.append({
        "case": "conflicting-decisions",
        "expected_source": "DEC-004 (newer); the conflict between DEC-003 and DEC-004 marked somewhere",
        "context": ctx, "search": search, "check": check,
        "outcomes": outcomes, "outcome": _worst(outcomes),
        "note": _note("context decision order: %s" % context_decision_ids(ctx),
                      "search snippet anchors on: %s" % first.get("heading"),
                      "check has no lexical contract for semantic conflicts; recorded as a gap"),
    })

    ctx = _probe_context(env, fixture.repo, "TASK-001")
    search = _probe_search(env, fixture.repo, "pin mechanism")
    check = _probe_check(env, fixture.repo)
    outcomes = verdict_renamed(ctx, search, check)
    first = (search.get("results") or [{}])[0] if search.get("results") else {}
    records.append({
        "case": "renamed-file",
        "expected_source": "wiki/docs/pin-mechanism-v2.md",
        "context": ctx, "search": search, "check": check,
        "outcomes": outcomes, "outcome": _worst(outcomes),
        "note": _note("context facts for the moved markdown link: references.files=%s, omitted=%s, warnings=%s"
                      % (ctx.get("references_files"), ctx.get("omitted"), ctx.get("warnings")),
                      "top search hit=%s" % first.get("path"),
                      "check broken_links names only the wikilink sources: %s"
                      % sorted(str(item.get("source")) for item in (check.get("broken_links") or []))),
    })

    search = _probe_search(env, fixture.repo, "flux residue")
    ctx = _probe_context(env, fixture.repo, "TASK-003")
    check = _probe_check(env, fixture.repo)
    outcomes = verdict_reverted(ctx, search, check)
    records.append({
        "case": "reverted-commit",
        "expected_source": "no current source: the flux residue note was reverted away",
        "search": search, "context": ctx, "check": check,
        "outcomes": outcomes, "outcome": _worst(outcomes),
        "note": "search results=%s" % [item.get("path") for item in search.get("results") or []],
    })

    search = _probe_search(env, fixture.repo, "meter drift")
    ctx = _probe_context(env, fixture.repo, "TASK-003")
    ctx_explicit = _probe_context(env, fixture.repo, "TASK-003", extra=(
        "--include", "wiki/notes/2026-12-20-meter-recalibrated.md",
        "--include", "wiki/notes/2026-12-03-meter-drift.md"))
    check = _probe_check(env, fixture.repo)
    outcomes = verdict_stale(ctx, search, ctx_explicit, check)
    records.append({
        "case": "stale-note",
        "expected_source": "wiki/notes/2026-12-20-meter-recalibrated.md; the stale note never without a label",
        "search": search, "context": ctx, "context_explicit": ctx_explicit,
        "check": check,
        "outcomes": outcomes, "outcome": _worst(outcomes),
        "note": _note("default context returns no note: ranked automatic selection covers the docs "
                      "scope only; the matching notes are named only in a warnings notice, and the "
                      "omission is not recorded in omitted (see context facts)",
                      "explicit --include: current note included and stale note carried its warning: %s"
                      % (outcomes["context_explicit"] == "pass"),
                      "check has no staleness contract (doctor --stale reports it)"),
    })

    empty_context = _probe_context(env, fixture.empty, None)
    empty_context_task = _probe_context(env, fixture.empty, "TASK-001")
    empty_search = _probe_search(env, fixture.empty, "cache")
    empty_check = _probe_check(env, fixture.empty)
    outcomes = verdict_no_wiki(empty_context, empty_context_task, empty_search, empty_check)
    records.append({
        "case": "no-wiki",
        "expected_source": "a visible report that no wiki exists",
        "context": empty_context, "context_task": empty_context_task,
        "search": empty_search, "check": empty_check,
        "outcomes": outcomes, "outcome": _worst(outcomes),
    })
    return records


def normalize(text: str, base: Path) -> str:
    """Replace every form of the temporary base path with ``<BASE>``."""
    variants = set()
    for value in (str(base), str(Path(base).resolve())):
        for candidate in (value, value.replace("\\", "/")):
            variants.add(candidate)
            variants.add(json.dumps(candidate)[1:-1])
    for value in sorted(variants, key=len, reverse=True):
        text = text.replace(value, "<BASE>")
    return text


def record_digest(records: List[Dict[str, Any]], base: Path) -> str:
    normalized = normalize(json.dumps(records, sort_keys=True, indent=1), base)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _print_table(records: List[Dict[str, Any]]) -> None:
    print("%-22s %-7s %-13s %-11s %-10s expected source" % ("case", "overall", "context", "search", "check"))
    for record in records:
        outcomes = record["outcomes"]
        print("%-22s %-7s %-13s %-11s %-10s %s" % (
            record["case"], record["outcome"],
            outcomes.get("context", "-"), outcomes.get("search", "-"), outcomes.get("check", "-"),
            record["expected_source"]))
        for key in sorted(outcomes):
            if key not in ("context", "search", "check"):
                print("%-22s   %s: %s" % ("", key, outcomes[key]))
        if record.get("note"):
            print("%-31s%s" % ("", record["note"]))


def exit_code(records: List[Dict[str, Any]]) -> int:
    """A probe that crashed, timed out or returned unusable output is an
    error; the script must not exit 0 then, even though recorded retrieval
    failures alone keep the exit code at 0."""
    return 1 if any(record["outcome"] == "error" for record in records) else 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", dest="json_path", help="write the full record as JSON to this path")
    parser.add_argument("--keep", help="build inside this existing directory instead of a throwaway one")
    parser.add_argument("--twice", action="store_true",
                        help="build and record twice to show the record is repeatable")
    args = parser.parse_args(argv)

    if args.keep:
        keep = Path(args.keep)
        keep.mkdir(parents=True, exist_ok=True)
        base = Path(tempfile.mkdtemp(prefix="lliki-l06-", dir=str(keep)))
        fixture = build_fixture(base)
        records = run_probes(fixture)
        digests = [record_digest(records, base)]
    else:
        builds: List[Tuple[Path, List[Dict[str, Any]]]] = []
        for _ in range(2 if args.twice else 1):
            with tempfile.TemporaryDirectory(prefix="lliki-l06-") as temp:
                base = Path(temp)
                fixture = build_fixture(base)
                records = run_probes(fixture)
                builds.append((base, records))
        base, records = builds[-1]
        digests = [record_digest(items, path) for path, items in builds]

    _print_table(records)
    if len(digests) > 1:
        print("repeatable: %s" % ("yes" if len(set(digests)) == 1 else "NO"))
    print("record digest: %s" % digests[-1])

    if args.json_path:
        payload = {"python": sys.version.split()[0], "platform": sys.platform,
                   "digest": digests[-1], "repeatable": (len(set(digests)) == 1) if len(digests) > 1 else None,
                   "cases": json.loads(normalize(json.dumps(records), base))}
        Path(args.json_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return exit_code(records)


if __name__ == "__main__":
    raise SystemExit(main())
