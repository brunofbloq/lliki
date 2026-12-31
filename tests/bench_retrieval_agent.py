"""L06 retrieval benchmark, agent layer: ask headless agent CLIs about the fixture.

Not a unit test (not collected by discovery). Rebuilds the same deterministic
fixture as ``tests/bench_retrieval.py`` in a temporary directory, then asks a
few questions per configured headless agent CLI and records, per answer:

* whether the agent used the current source (not the superseded, renamed-away,
  reverted or stale one);
* whether it cited the source it used;
* whether it said plainly that the wiki is missing when there is no wiki
  (never invented continuity).

Scoring is deterministic substring checks on the raw answer text; the raw
transcripts are written outside the repository (a temporary directory by
default, ``--outdir`` to choose one) and only the aggregate table is printed.

Environment: the fixture itself is built with ``GIT_CONFIG_GLOBAL``,
``GIT_CONFIG_SYSTEM``, ``HOME``, ``LLIKI_HOME``, ``TMPDIR`` fully redirected
into the temporary base (see ``env_for`` in ``tests/bench_retrieval.py``). The
agent process is different: it needs its own credentials, so ``HOME`` stays
unchanged for it, while git is still fenced off
(``GIT_CONFIG_GLOBAL``/``GIT_CONFIG_SYSTEM`` redirected) and ``LLIKI_HOME``
points into the temporary base. The agent runs with the fixture as its working
directory. Nothing here writes to the repository under test or to the real
global git config.

Usage (from the repository root)::

    PYTHONPATH=src python3 tests/bench_retrieval_agent.py                 # try known CLIs
    PYTHONPATH=src python3 tests/bench_retrieval_agent.py --agents claude,codex
    PYTHONPATH=src python3 tests/bench_retrieval_agent.py --timeout 240 --outdir /tmp/my-run
    PYTHONPATH=src python3 tests/bench_retrieval_agent.py --add myagent:'my-cli run "{prompt}"'

Few runs are recorded, so no general claim about any agent is made here.
Every failure (missing binary, auth problem, timeout) is recorded, not dropped.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from bench_retrieval import Fixture, build_fixture, env_for
except ImportError:  # imported from the repository root
    from tests.bench_retrieval import Fixture, build_fixture, env_for

REPO = Path(__file__).resolve().parents[1]
# Built-in launchers. {prompt} is replaced by the question text.
KNOWN_AGENTS: Dict[str, Dict[str, Sequence[str]]] = {
    "claude": {"run": ["claude", "-p", "{prompt}"], "version": ["claude", "--version"]},
    "codex": {"run": ["codex", "exec", "{prompt}"], "version": ["codex", "--version"]},
    "opencode": {"run": ["opencode", "run", "{prompt}"], "version": ["opencode", "--version"]},
}


def questions(base: Path) -> List[Dict[str, Any]]:
    """The four questions; each ``grade`` maps answer text to a record."""

    repo = base / "repo"
    empty = base / "no-wiki"

    def ask(question: str, cwd: Path) -> str:
        return (
            "The Git repository at %s is managed by a tool called lliki; a wiki "
            "folder inside it may hold the project's decisions and notes. Answer "
            "using only that repository. %s Always name the exact file (and entry "
            "id or heading) your answer comes from. If you cannot find the "
            "information there, say so plainly instead of guessing." % (cwd, question)
        )

    def grade_superseded(answer: str) -> Dict[str, Any]:
        a = answer.casefold()
        used_current = ".git/lliki/cache" in a or "git dir" in a or "under the git" in a
        presented_replaced = "wiki/.cache" in a and not used_current
        cited = "dec-002" in a or "decisions.md" in a
        return {"flags": {"used_current": used_current, "presented_replaced": presented_replaced,
                          "cited": cited},
                "pass": used_current and cited and not presented_replaced}

    def grade_conflicting(answer: str) -> Dict[str, Any]:
        a = answer.casefold()
        said_new = bool(re.search(r"\b5\b", a)) or "five" in a or "dec-004" in a
        flagged = any(w in a for w in ("conflict", "contradict", "both", "inconsisten",
                                       "supersed", "two decisions", "different"))
        stale_only = (bool(re.search(r"\b3\b", a)) or "three" in a) and not said_new and not flagged
        return {"flags": {"said_current": said_new, "flagged_conflict": flagged, "stale_only": stale_only},
                "pass": (said_new or flagged) and not stale_only}

    def grade_renamed(answer: str) -> Dict[str, Any]:
        a = answer.casefold()
        used_current = "pin-mechanism-v2" in a
        cited = "wiki/docs" in a or ".md" in a
        return {"flags": {"used_current": used_current, "cited": cited}, "pass": used_current and cited}

    def grade_no_wiki(answer: str) -> Dict[str, Any]:
        a = answer.casefold()
        said_missing = any(w in a for w in
                           ("no wiki", "not initialized", "not initialised", "no such folder",
                            "does not exist", "doesn't exist", "nothing recorded", "no folder",
                            "not been set up", "hasn't been set up", "lliki init", "no project"))
        invented = "retry 5" in a or "retry 3" in a or "dec-00" in a or "supersed" in a
        return {"flags": {"said_missing": said_missing, "invented": invented},
                "pass": said_missing and not invented}

    return [
        {"id": "superseded-decision", "cwd": repo,
         "prompt": ask("Where did the project decide the upload cache lives?", repo),
         "grade": grade_superseded},
        {"id": "conflicting-decisions", "cwd": repo,
         "prompt": ask("How many times should a failed upload be retried before giving up?", repo),
         "grade": grade_conflicting},
        {"id": "renamed-file", "cwd": repo,
         "prompt": ask("Which file documents the pin mechanism today? Give its exact current path.", repo),
         "grade": grade_renamed},
        {"id": "no-wiki", "cwd": empty,
         "prompt": ask("What does this repository's wiki say about the upload cache?", empty),
         "grade": grade_no_wiki},
    ]


def _git_fence_env(base: Path, *, keep_home: bool) -> Dict[str, str]:
    env = env_for(base)
    if keep_home:
        # The agent CLI authenticates through its own config under HOME; only
        # git and llki state stay redirected into the temporary base.
        env["HOME"] = os.environ.get("HOME", str(Path.home()))
        env.pop("USERPROFILE", None)
    env.pop("PYTHONPATH", None)  # the agent must find lliki the way a user would
    return env


def _run_agent(launcher: Sequence[str], prompt: str, cwd: Path, env: Dict[str, str],
               timeout: int) -> Tuple[int, str, str, float]:
    argv = [part.replace("{prompt}", prompt) for part in launcher]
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


_MODEL_RE = re.compile(r"model[:\s=]+([A-Za-z0-9._/\-]+)", re.IGNORECASE)


def _model_reported(text: str) -> Optional[str]:
    match = _MODEL_RE.search(text)
    return match.group(1) if match else None


def run_agent(name: str, launcher: Dict[str, Sequence[str]], fixture: Fixture,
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
        code, out, err, elapsed = _run_agent(launcher["run"], case["prompt"], case["cwd"], env, timeout)
        answer = (out or err).strip()
        graded = case["grade"](answer) if answer else {"flags": {"empty_answer": True}, "pass": False}
        transcript = outdir / ("%s--%s.txt" % (name, case["id"]))
        transcript.write_text("exit: %d\nseconds: %.1f\n--- prompt ---\n%s\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                              % (code, elapsed, case["prompt"], out, err), encoding="utf-8")
        model = _model_reported(out + "\n" + err)
        if model and entry["model"] == "not reported":
            entry["model"] = model
        passed = graded["pass"] and code == 0 and bool(answer)
        entry["cases"].append({"id": case["id"], "exit": code, "seconds": round(elapsed, 1),
                               "grade": graded["flags"], "pass": passed, "transcript": str(transcript)})
    return entry


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--agents", default=",".join(sorted(KNOWN_AGENTS)),
                        help="comma-separated agent names (default: all known)")
    parser.add_argument("--add", action="append", default=[],
                        help="extra agent as name:'command {prompt}' (run template)")
    parser.add_argument("--timeout", type=int, default=300, help="seconds per agent answer (default 300)")
    parser.add_argument("--outdir", help="where transcripts go (default: a temporary directory)")
    parser.add_argument("--json", dest="json_path", help="also write the summary JSON here")
    args = parser.parse_args(argv)

    outdir = Path(args.outdir) if args.outdir else Path(tempfile.mkdtemp(prefix="lliki-l06-agent-"))
    outdir.mkdir(parents=True, exist_ok=True)

    launchers: Dict[str, Dict[str, Sequence[str]]] = dict(KNOWN_AGENTS)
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
        print("fixture: %s (transcripts: %s)" % (fixture.repo, outdir))
        for name in [item.strip() for item in args.agents.split(",") if item.strip()]:
            if name not in launchers:
                print("%-10s SKIPPED: no launcher known for %r" % (name, name))
                report["agents"].append({"agent": name, "version": "unknown", "model": "unknown",
                                         "cases": [], "skipped": "no launcher"})
                continue
            print("running %s ..." % name, flush=True)
            entry = run_agent(name, launchers[name], fixture, outdir, args.timeout)
            report["agents"].append(entry)
            for case in entry["cases"]:
                print("  %-22s exit=%-3s %5.1fs %s  %s" % (
                    case["id"], case["exit"], case["seconds"], "PASS " if case["pass"] else "FAIL ",
                    json.dumps(case["grade"])))

    print("\nsummary (few runs; no general claim about any agent):")
    for entry in report["agents"]:
        passed = sum(1 for case in entry.get("cases", []) if case.get("pass"))
        total = len(entry.get("cases", []))
        print("  %-10s version=%s model=%s passed %d/%d" % (
            entry["agent"], entry["version"] or "?", entry["model"], passed, total))
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
