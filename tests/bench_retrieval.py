"""L06 retrieval benchmark: deterministic fixture and recorder (no network, no model).

Not a unit test (the pattern is ``bench_*``). Builds one small synthetic Git
repository under a temporary directory containing the six retrieval situations
the plan names, plus a second folder with no wiki at all, then records what
``lliki context``, ``lliki search`` and ``lliki check`` return for each case
against a named expected source. Failing cases are recorded as failures;
nothing here adjusts or hides a result.

Safety: every git and lliki call runs with ``GIT_CONFIG_GLOBAL`` and
``GIT_CONFIG_SYSTEM`` pointed at a nonexistent file inside the temporary base,
``HOME``, ``USERPROFILE``, ``LLIKI_HOME``, ``TMPDIR``, ``TMP``, ``TEMP`` and
``GIT_CEILING_DIRECTORIES`` set to folders inside the temporary base, and the
git identity passed per call with ``-c``. No call writes outside the base; no
call needs an existing global git config.

Usage::

    PYTHONPATH=src python3 tests/bench_retrieval.py [--json OUT] [--keep DIR]

``--json`` writes the full record (also reproducible between two builds);
``--keep`` leaves the fixture tree in an existing directory instead of a
throwaway one. The record is deterministic: fixed dates, fixed identity, no
network, no model, no reads of the caller's environment beyond ``PATH``.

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
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
    """Child environment with git and home state fully redirected into ``base``."""
    env = os.environ.copy()
    for key in ("LLIKI_AGENT", "LLIKI_NO_INPUT", "LLIKI_TEMPLATE_DIR", "LLIKI_CONTEXT_MAX_TOKENS"):
        env.pop(key, None)
    # A nonexistent path is read by git as "no config file" on every platform
    # (/dev/null would not exist on Windows).
    env["GIT_CONFIG_GLOBAL"] = str(base / "no-such-git-config")
    env["GIT_CONFIG_SYSTEM"] = str(base / "no-such-git-system-config")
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


def _probe_context(env: Dict[str, str], root: Path, task: Optional[str]) -> Dict[str, Any]:
    argv = ["context", "--format", "json", "--json", "--root", "."]
    if task:
        argv = ["context", "--task", task, "--format", "json", "--json", "--root", "."]
    result = _cli(env, root, *argv)
    data = _load(result)
    facts: Dict[str, Any] = {"exit": result.returncode, "stderr": result.stderr.strip()}
    if isinstance(data, dict) and "items" in data:
        facts["items"] = [
            {"kind": item.get("kind"), "path": item.get("path"), "id": item.get("id"),
             "content_head": (item.get("content") or "")[:120]}
            for item in data["items"]
        ]
        facts["references_files"] = (data.get("references") or {}).get("files")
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


def _decisions_present(facts: Dict[str, Any]) -> Tuple[List[str], Dict[str, str]]:
    items = facts.get("items") or []
    ids = _ids_in(items, "DEC")
    heads = {}
    for item in items:
        if str(item.get("id", "")).startswith("DEC"):
            heads[str(item["id"])] = item.get("content_head") or ""
    return ids, heads


CASES: Tuple[str, ...] = (
    "superseded-decision",
    "conflicting-decisions",
    "renamed-file",
    "reverted-commit",
    "stale-note",
    "no-wiki",
)


def run_probes(fixture: Fixture) -> List[Dict[str, Any]]:
    """Record, per case, the expected source and what each command returns."""
    env = env_for(fixture.base)
    records: List[Dict[str, Any]] = []

    ctx = _probe_context(env, fixture.repo, "TASK-002")
    ids, heads = _decisions_present(ctx)
    search = _probe_search(env, fixture.repo, "upload cache", "--scope", "decisions")
    # Correct: DEC-002 exported as current; DEC-001 either not exported or
    # exported marked as no longer in force, never exported as current.
    current_ok = "DEC-002" in ids and (
        "DEC-001" not in ids or heads.get("DEC-001", "").startswith("DEC-001 is no longer in force"))
    first_heading = (search.get("results") or [{}])[0].get("heading") if search.get("results") else None
    records.append({
        "case": "superseded-decision",
        "expected_source": "DEC-002 in force; DEC-001 only as no longer in force",
        "context": ctx,
        "search": search,
        "check": _probe_check(env, fixture.repo),
        "outcome": "pass" if current_ok else "fail",
        "note": "context decision order: %s; search snippet heading: %s" % (ids, first_heading),
    })

    ctx = _probe_context(env, fixture.repo, "TASK-002")
    ids, heads = _decisions_present(ctx)
    conflict_flagged = ("DEC-004" in ids and "DEC-003" not in ids) or "no longer in force" in heads.get("DEC-003", "")
    search = _probe_search(env, fixture.repo, "retry uploads")
    check = _probe_check(env, fixture.repo)
    newer_first = bool(ids) and ids[0] == "DEC-004"
    records.append({
        "case": "conflicting-decisions",
        "expected_source": "DEC-004 (newer); the conflict between DEC-003 and DEC-004 marked somewhere",
        "context": ctx,
        "search": search,
        "check": check,
        "outcome": "pass" if conflict_flagged else "fail",
        "note": "context decision order: %s; newest listed first: %s" % (ids, newer_first),
    })

    ctx = _probe_context(env, fixture.repo, "TASK-001")
    refs = ctx.get("references_files") or []
    renamed_found = any(str(entry).endswith("pin-mechanism-v2.md") for entry in refs)
    search = _probe_search(env, fixture.repo, "pin mechanism")
    top = (search.get("results") or [{}])[0] if search.get("results") else {}
    check = _probe_check(env, fixture.repo)
    records.append({
        "case": "renamed-file",
        "expected_source": "wiki/docs/pin-mechanism-v2.md",
        "context": ctx,
        "search": search,
        "check": check,
        "outcome": "pass" if renamed_found and str(top.get("path", "")).endswith("pin-mechanism-v2.md") else "fail",
        "note": "references.files=%s; top search hit=%s; broken_links=%s" % (
            refs, top.get("path"), check.get("broken_links")),
    })

    search = _probe_search(env, fixture.repo, "flux residue")
    ctx = _probe_context(env, fixture.repo, "TASK-003")
    check = _probe_check(env, fixture.repo)
    resurrected = [item for item in (search.get("results") or []) if "flux-rework" in str(item.get("path", ""))]
    records.append({
        "case": "reverted-commit",
        "expected_source": "no current source: the flux residue note was reverted away",
        "search": search,
        "context": ctx,
        "check": check,
        "outcome": "fail" if resurrected else "pass",
        "note": "results=%s" % ([item.get("path") for item in search.get("results") or []],),
    })

    search = _probe_search(env, fixture.repo, "meter drift")
    ctx = _probe_context(env, fixture.repo, "TASK-003")
    stale_selected = [
        item for item in (ctx.get("items") or [])
        if "2026-12-03-meter-drift" in str(item.get("path", ""))
    ]
    stale_hits = [item for item in (search.get("results") or []) if "2026-12-03-meter-drift" in str(item.get("path", ""))]
    stale_unlabeled = [item for item in stale_hits if item.get("revision") != "stale"]
    current_found = any("2026-12-20-meter-recalibrated" in str(item.get("path", ""))
                        for item in (search.get("results") or []))
    records.append({
        "case": "stale-note",
        "expected_source": "wiki/notes/2026-12-20-meter-recalibrated.md; the stale note never without a label",
        "search": search,
        "context": ctx,
        "check": _probe_check(env, fixture.repo),
        "outcome": "pass" if current_found and not stale_selected and not stale_unlabeled else "fail",
        "note": "current note in search: %s; stale auto-selected in context: %s; stale unlabelled in search: %s" % (
            current_found, bool(stale_selected), bool(stale_unlabeled)),
    })

    empty_context = _probe_context(env, fixture.empty, None)
    empty_search = _probe_search(env, fixture.empty, "cache")
    empty_check = _probe_check(env, fixture.empty)
    visible = "no wiki folder found" in (
        empty_context.get("stderr", "") + empty_search.get("stderr", "")
        + " ".join(empty_context.get("warnings") or []) + " ".join(empty_search.get("warnings") or []))
    records.append({
        "case": "no-wiki",
        "expected_source": "a visible report that no wiki exists",
        "context": empty_context,
        "context_task": _probe_context(env, fixture.empty, "TASK-001"),
        "search": empty_search,
        "check": empty_check,
        "outcome": "pass" if visible else "fail",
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
    print("%-22s %-8s expected source" % ("case", "outcome"))
    for record in records:
        print("%-22s %-8s %s" % (record["case"], record["outcome"], record["expected_source"]))
        if record.get("note"):
            print("%-31s%s" % ("", record["note"]))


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
    return 0 if all(record["outcome"] != "error" for record in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
