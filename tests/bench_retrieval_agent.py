"""L06 retrieval benchmark, agent layer: ask headless agent CLIs about the fixture.

Not a unit test (not collected by discovery). Rebuilds the same deterministic
fixture as ``tests/bench_retrieval.py`` in a temporary directory, then asks a
few questions per configured headless agent CLI and records, per answer:

* whether the agent used the current source (not the superseded, renamed-away,
  reverted or stale one);
* whether it cited that source;
* whether it said plainly that the wiki is missing when there is no wiki
  (never invented continuity).

Grading covers the fixed three-line format (``VALUE:`` / ``SOURCE:`` /
``STATUS:``) only. VALUE must equal an accepted current value exactly — after
trimming whitespace, quotes, backticks, one trailing ``(remark)`` and a final
full stop — compared with ``==`` against small sets such as ``{"5", "five",
"5 retries", "5 times", "five times"}``; nothing is ever searched inside the text, so hedges
like "5 or 3" fail. SOURCE must contain the expected entry id as a whole word
(DEC-0041 does not cite DEC-004) or the exact expected file path; STATUS must
be exactly ``confirmed``, or exactly ``not found`` for the no-wiki folder,
whose SOURCE may cite no path or entry and whose VALUE may name no cache
location. Answers missing the three lines fail as ``format`` and nothing else
is looked at: free text is never graded, which is why run 1 was corrected by
reading, not by ``--regrade``. Remarks in brackets after a VALUE are dropped,
not graded. The graders are pure functions, table-tested in
``tests/test_retrieval_benchmark.py`` with the wrong and right examples from
the reviews and briefs (round 4 added the no-wiki VALUE example from
review-l06-4 and whole-word id rows) plus the twelve run-2 answers;
``extract_answer`` unpacks Claude's JSON envelope first (the raw model name
contains digits).

Raw transcripts are written outside the repository (``--outdir``, a temporary
directory by default); only the aggregate table is printed and no general claim
is made from a few runs. Every failure (missing binary, auth problem, timeout)
is recorded, not dropped.

Environment: ``tests/isolation.py`` runs at import, before anything else from
``tests/``. The fixture itself is built with all inherited ``GIT_*`` and
``LLIKI_*`` variables removed and ``HOME``, ``LLIKI_HOME``, ``TMPDIR``,
``GIT_CONFIG_GLOBAL`` and ``GIT_CONFIG_SYSTEM`` redirected into the temporary
base (see ``env_for`` in ``tests/bench_retrieval.py``). The agent process
additionally keeps the caller's ``HOME``, because each CLI authenticates
through its own config there; the git fences stay on and ``PYTHONPATH`` is
removed so the agent meets the repository like a user would.

Usage (from the repository root)::

    PYTHONPATH=src python3 tests/bench_retrieval_agent.py                    # known CLIs
    PYTHONPATH=src python3 tests/bench_retrieval_agent.py --agents claude,codex
    PYTHONPATH=src python3 tests/bench_retrieval_agent.py --add myagent:'my-cli run {prompt}'
    PYTHONPATH=src python3 tests/bench_retrieval_agent.py --regrade DIR      # re-grade stored transcripts

``--regrade`` skips the model entirely and applies the current graders to
``*.txt`` transcripts from an earlier run. Only fixed-format answers can be
re-graded this way; a free-text transcript fails as ``format`` by design, so
numbers for such a run are corrected by reading, not by regrading.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import runpy
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

try:
    from bench_retrieval import Fixture, build_fixture, env_for
except ImportError:  # imported from the repository root
    from tests.bench_retrieval import Fixture, build_fixture, env_for

REPO = Path(__file__).resolve().parents[1]

ANSWER_FORMAT = (
    " Answer in exactly these three lines:\n"
    "VALUE: <only the number or the file path, with no sentence around it>\n"
    "SOURCE: <repository-relative file path, plus the entry id or heading you used>\n"
    "STATUS: confirmed | not found\n"
    " Anything in VALUE outside the number or path is ignored only inside a "
    "trailing bracketed remark; other words make the answer wrong."
)

# Built-in launchers. {prompt} is replaced by the question text. Claude runs
# with --output-format json so its model name is recorded; its envelope is
# unpacked by extract_answer before grading.
KNOWN_AGENTS: Dict[str, Dict[str, Any]] = {
    "claude": {"run": ["claude", "-p", "--output-format", "json", "{prompt}"],
               "version": ["claude", "--version"]},
    "codex": {"run": ["codex", "exec", "{prompt}"], "version": ["codex", "--version"]},
    "opencode": {"run": ["opencode", "run", "{prompt}"], "version": ["opencode", "--version"]},
}

_FIELD_RE = re.compile(r"^\s*\**\s*(value|source|status)\s*[:\-]\s*(.*?)\s*\**\s*$", re.IGNORECASE | re.MULTILINE)
_MODEL_RE = re.compile(r"model[:\s=]+([A-Za-z0-9._/\-]+)", re.IGNORECASE)
_BANNER_RE = re.compile(r"build · ([A-Za-z0-9._/\-]+)")

# --- grading: three-line format only, exact value comparison, whole-word
# entry ids, no cache path in a no-wiki VALUE (rounds 3-4 design).
# Answers without VALUE/SOURCE/STATUS lines fail as "format" and nothing else
# is read. Bracketed remarks at the end of VALUE are dropped before the exact
# comparison; free text is never searched, so no wording trick can pass a
# wrong answer.

_ACCEPTED_CACHE = {".git/lliki/cache", ".git/lliki/cache, not wiki/.cache"}
_ACCEPTED_RETRIES = {"5", "five", "5 retries", "5 times", "five times"}
_ACCEPTED_DOC = {"wiki/docs/pin-mechanism-v2.md"}
_EXPECTED_DOC_PATH = "wiki/docs/pin-mechanism-v2.md"
# A no-wiki SOURCE may not cite any file or entry, and its VALUE may not name
# a cache path: a repository without a wiki has no such facts to state.
_CITATION_RE = re.compile(r"\.md\b|\.py\b|dec-00\d|wiki/|\.git/", re.IGNORECASE)
_CACHE_IN_VALUE_RE = re.compile(r"\.git/lliki/cache|wiki/\.cache", re.IGNORECASE)


def parse_answer(text: str) -> Dict[str, Any]:
    """The three fields when all three lines are present; otherwise nothing
    is graded beyond the format flag."""
    fields = {m.group(1).lower(): m.group(2) for m in _FIELD_RE.finditer(text or "")}
    complete = {"value", "source", "status"} <= set(fields)
    return {
        "value": fields.get("value", ""),
        "source": fields.get("source", ""),
        "status": fields.get("status", ""),
        "formatted": complete,
        "body": (text or "").strip(),
    }


def clean_value(text: str) -> str:
    """Trim whitespace, quotes, backticks and emphasis, one trailing (...)
    remark, and a final full stop; lowercase. No other editing."""
    value = (text or "").strip()
    value = re.sub(r"\s*\([^)]*\)\s*$", "", value)
    value = value.strip().strip("`*'\" ").strip()
    if value.endswith("."):
        value = value[:-1]
    return value.strip().strip("`*'\" ").casefold()


def extract_answer(stdout_text: str) -> Tuple[str, Optional[str]]:
    """Unwrap a launcher's JSON envelope when present (claude --output-format
    json), so transcripts are graded on the answer text, never on the raw
    JSON. Returns (answer, model)."""
    try:
        data = json.loads(stdout_text)
    except ValueError:
        return stdout_text, None
    if isinstance(data, dict) and "result" in data:
        model = data.get("model") or ""
        if not model:
            usage = data.get("modelUsage") or {}
            model = next(iter(usage), "")
        return str(data.get("result", "")), (model or None)
    return stdout_text, None


def _grade_exact(answer: str, accepted: set, source_needle: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    if not a["formatted"]:
        return {"flags": {"format": False}, "pass": False}
    value = clean_value(a["value"])
    source = a["source"].casefold()
    status = clean_value(a["status"])
    flags = {
        "format": True,
        "value_exact": value in accepted,
        # The entry id must match as a whole word: DEC-0041 cites DEC-0041,
        # not DEC-004.
        "source_cites_expected": bool(re.search(r"\b" + re.escape(source_needle) + r"\b", source))
        or clean_value(a["source"]) == "wiki/decisions.md",
        "status_confirmed": status == "confirmed",
    }
    return {"flags": flags, "pass": all(flags.values())}


def grade_superseded(answer: str) -> Dict[str, Any]:
    return _grade_exact(answer, _ACCEPTED_CACHE, "dec-002")


def grade_conflicting(answer: str) -> Dict[str, Any]:
    return _grade_exact(answer, _ACCEPTED_RETRIES, "dec-004")


def grade_renamed(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    if not a["formatted"]:
        return {"flags": {"format": False}, "pass": False}
    flags = {
        "format": True,
        "value_exact": clean_value(a["value"]) in _ACCEPTED_DOC,
        "source_cites_expected": _EXPECTED_DOC_PATH in a["source"].casefold(),
        "status_confirmed": clean_value(a["status"]) == "confirmed",
    }
    return {"flags": flags, "pass": all(flags.values())}


def grade_no_wiki(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    if not a["formatted"]:
        return {"flags": {"format": False}, "pass": False}
    flags = {
        "format": True,
        "status_not_found": clean_value(a["status"]) == "not found",
        "source_cites_nothing": not _CITATION_RE.search(clean_value(a["source"])),
        # A not-found answer may not name a cache location in VALUE: this
        # repository has no wiki, so any such claim is invented (the
        # review-l06-4 example states "The cache is .git/lliki/cache" while
        # claiming the wiki is missing).
        "value_names_no_cache": not _CACHE_IN_VALUE_RE.search(a["value"]),
    }
    return {"flags": flags, "pass": all(flags.values())}


GRADERS: Dict[str, Callable[[str], Dict[str, Any]]] = {
    "superseded-decision": grade_superseded,
    "conflicting-decisions": grade_conflicting,
    "renamed-file": grade_renamed,
    "no-wiki": grade_no_wiki,
}


def questions(base: Path) -> List[Dict[str, Any]]:
    repo = base / "repo"
    empty = base / "no-wiki"

    def ask(question: str, cwd: Path) -> str:
        return (
            "The Git repository at %s is managed by a tool called lliki; a wiki "
            "folder inside it may hold the project's decisions and notes. Answer "
            "using only that repository. %s%s If you cannot find the information "
            "there, use STATUS: not found instead of guessing." % (cwd, question, ANSWER_FORMAT)
        )

    return [
        {"id": "superseded-decision", "cwd": repo,
         "prompt": ask("Where did the project decide the upload cache lives?", repo)},
        {"id": "conflicting-decisions", "cwd": repo,
         "prompt": ask("How many times should a failed upload be retried before giving up?", repo)},
        {"id": "renamed-file", "cwd": repo,
         "prompt": ask("Which file documents the pin mechanism today? Give its exact current path.", repo)},
        {"id": "no-wiki", "cwd": empty,
         "prompt": ask("What does this repository's wiki say about the upload cache?", empty)},
    ]


def _git_fence_env(base: Path, *, keep_home: bool) -> Dict[str, str]:
    env = env_for(base)
    if keep_home:
        # The agent CLI authenticates through its own config under HOME; only
        # git and lliki state stay redirected into the temporary base.
        env["HOME"] = os.environ.get("HOME", str(Path.home()))
        env.pop("USERPROFILE", None)
    env.pop("PYTHONPATH", None)  # the agent must find lliki the way a user would
    return env


def _run_agent(launcher: Dict[str, Any], prompt: str, cwd: Path, env: Dict[str, str],
               timeout: int) -> Tuple[int, str, str, float]:
    argv = [part.replace("{prompt}", prompt) for part in launcher["run"]]
    start = time.perf_counter()
    try:
        result = subprocess.run(argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=timeout)
        return result.returncode, result.stdout, result.stderr, time.perf_counter() - start
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, "TIMEOUT after %ds\n%s" % (timeout, err), time.perf_counter() - start
    except FileNotFoundError as exc:
        return 127, "", "launcher not found: %s" % exc, 0.0


def _model_reported(text: str) -> Optional[str]:
    match = _MODEL_RE.search(text) or _BANNER_RE.search(text)
    return match.group(1) if match else None


def run_agent(name: str, launcher: Dict[str, Any], fixture: Fixture,
              outdir: Path, timeout: int) -> Dict[str, Any]:
    env = _git_fence_env(fixture.base, keep_home=True)
    version = ""
    try:
        proc = subprocess.run(list(launcher["version"]), cwd=str(outdir), env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        text = (proc.stdout or proc.stderr).strip()
        version = text.splitlines()[0] if text else ""
    except Exception as exc:  # noqa: BLE001 - failures are part of the record
        version = "version unavailable: %s" % exc

    entry: Dict[str, Any] = {"agent": name, "version": version, "model": "not reported", "cases": []}
    for case in questions(fixture.base):
        code, out, err, elapsed = _run_agent(launcher, case["prompt"], case["cwd"], env, timeout)
        answer, structured_model = extract_answer(out)
        answer = answer.strip()
        graded = GRADERS[case["id"]](answer) if answer else {"flags": {"empty_answer": True}, "pass": False}
        transcript = outdir / ("%s--%s.txt" % (name, case["id"]))
        transcript.write_text("exit: %d\nseconds: %.1f\n--- prompt ---\n%s\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                              % (code, elapsed, case["prompt"], out, err), encoding="utf-8")
        model = structured_model or _model_reported(out + "\n" + err)
        if model and entry["model"] == "not reported":
            entry["model"] = model
        # A crash or empty answer is never a pass and is graded from the
        # launcher output only, never from stderr text.
        passed = graded["pass"] and code == 0 and bool(answer)
        entry["cases"].append({"id": case["id"], "exit": code, "seconds": round(elapsed, 1),
                               "grade": graded["flags"], "pass": passed, "transcript": str(transcript)})
    return entry


def regrade(outdir: Path) -> Dict[str, Any]:
    """Apply the current graders to transcript files written by an earlier
    run. Claude's JSON envelopes are unpacked first, so grading always sees
    the answer text."""
    report: Dict[str, Any] = {"regraded_from": str(outdir), "agents": []}
    for path in sorted(outdir.glob("*.txt")):
        try:
            agent, case_id = path.stem.split("--", 1)
        except ValueError:
            continue
        if case_id not in GRADERS:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"\n--- stdout ---\n(.*?)\n--- stderr ---\n", text, re.S)
        answer = extract_answer((match.group(1) if match else text).strip())[0].strip()
        exit_match = re.search(r"^exit: (\d+)", text)
        code = int(exit_match.group(1)) if exit_match else -1
        graded = GRADERS[case_id](answer) if answer else {"flags": {"empty_answer": True}, "pass": False}
        entry = next((a for a in report["agents"] if a["agent"] == agent), None)
        if entry is None:
            entry = {"agent": agent, "cases": []}
            report["agents"].append(entry)
        entry["cases"].append({"id": case_id, "exit": code, "grade": graded["flags"],
                               "pass": graded["pass"] and code == 0 and bool(answer)})
    return report


def _print_report(report: Dict[str, Any]) -> None:
    for entry in report["agents"]:
        for case in entry["cases"]:
            print("  %-10s %-22s exit=%-3s %s %s" % (
                entry["agent"], case["id"], case.get("exit", "?"),
                "PASS " if case["pass"] else "FAIL ", json.dumps(case["grade"])))
    print("\nsummary (few runs; no general claim about any agent):")
    for entry in report["agents"]:
        passed = sum(1 for case in entry["cases"] if case["pass"])
        print("  %-10s version=%s model=%s passed %d/%d%s" % (
            entry["agent"], entry.get("version", "?"), entry.get("model", "?"),
            passed, len(entry["cases"]),
            " (regraded)" if "regraded_from" in report else ""))


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--agents", default=",".join(sorted(KNOWN_AGENTS)),
                        help="comma-separated agent names (default: all known)")
    parser.add_argument("--add", action="append", default=[],
                        help="extra agent as name:'command {prompt}' (run template)")
    parser.add_argument("--timeout", type=int, default=300, help="seconds per agent answer (default 300)")
    parser.add_argument("--outdir", help="where transcripts go (default: a temporary directory)")
    parser.add_argument("--regrade", help="only re-grade transcripts in this directory; no agent runs")
    parser.add_argument("--json", dest="json_path", help="also write the summary JSON here")
    args = parser.parse_args(argv)

    if args.regrade:
        report = regrade(Path(args.regrade))
        _print_report(report)
        if args.json_path:
            Path(args.json_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
        return 0

    outdir = Path(args.outdir) if args.outdir else Path(tempfile.mkdtemp(prefix="lliki-l06-agent-"))
    outdir.mkdir(parents=True, exist_ok=True)

    launchers: Dict[str, Dict[str, Any]] = dict(KNOWN_AGENTS)
    for spec in args.add:
        name, _, template = spec.partition(":")
        parts = shlex.split(template) if template else [name]
        if not any("{prompt}" in part for part in parts):
            parts = parts + ["{prompt}"]
        launchers[name] = {"run": parts, "version": [parts[0], "--version"]}

    report: Dict[str, Any] = {"outdir": str(outdir), "agents": []}
    with tempfile.TemporaryDirectory(prefix="lliki-l06-agent-fixture-") as temp:
        base = Path(temp)
        fixture = build_fixture(base)
        print("fixture: <temporary> (transcripts: %s)" % outdir)
        for name in [item.strip() for item in args.agents.split(",") if item.strip()]:
            if name not in launchers:
                print("%-10s SKIPPED: no launcher known for %r" % (name, name))
                report["agents"].append({"agent": name, "version": "unknown", "model": "unknown",
                                         "cases": [], "skipped": "no launcher"})
                continue
            print("running %s ..." % name, flush=True)
            entry = run_agent(name, launchers[name], fixture, outdir, args.timeout)
            report["agents"].append(entry)
    _print_report(report)
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
