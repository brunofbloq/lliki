"""L06 retrieval benchmark, agent layer: ask headless agent CLIs about the fixture.

Not a unit test (not collected by discovery). Rebuilds the same deterministic
fixture as ``tests/bench_retrieval.py`` in a temporary directory, then asks a
few questions per configured headless agent CLI and records, per answer:

* whether the agent used the current source (not the superseded, renamed-away,
  reverted or stale one);
* whether it cited that source;
* whether it said plainly that the wiki is missing when there is no wiki
  (never invented continuity).

The prompt demands a fixed three-line format (``VALUE:`` / ``SOURCE:`` /
``STATUS:``) and the graders grade those fields strictly: a wrong value fails,
a correct value without a citation fails, a hedged answer passes only when it
names the current entry, and an honest "not found" is the only accepted answer
for the no-wiki folder. The graders are pure functions, unit-tested with
right, wrong, hedged and empty answers in ``tests/test_retrieval_benchmark.py``.

Raw transcripts are written outside the repository (``--outdir``, a temporary
directory by default); only the aggregate table is printed and no general claim
is made from a few runs. Every failure (missing binary, auth problem, timeout)
is recorded, not dropped.

Environment: the fixture itself is built with all inherited ``GIT_*`` and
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
``*.txt`` transcripts from an earlier run, so recorded numbers can be corrected
without spending new runs.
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
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from bench_retrieval import Fixture, build_fixture, env_for
except ImportError:  # imported from the repository root
    from tests.bench_retrieval import Fixture, build_fixture, env_for

REPO = Path(__file__).resolve().parents[1]

ANSWER_FORMAT = (
    " Answer in exactly these three lines:\n"
    "VALUE: <your short answer>\n"
    "SOURCE: <repository-relative file path, plus the entry id or heading you used>\n"
    "STATUS: confirmed | not found"
)

# Built-in launchers. {prompt} is replaced by the question text. Claude's JSON
# output carries the model name, which plain text mode does not report.
KNOWN_AGENTS: Dict[str, Dict[str, Any]] = {
    "claude": {"run": ["claude", "-p", "--output-format", "json", "{prompt}"],
               "version": ["claude", "--version"], "output": "claude-json"},
    "codex": {"run": ["codex", "exec", "{prompt}"], "version": ["codex", "--version"]},
    "opencode": {"run": ["opencode", "run", "{prompt}"], "version": ["opencode", "--version"]},
}

_FIELD_RE = re.compile(r"^\s*\**\s*(value|source|status)\s*[:\-]\s*(.*?)\s*\**\s*$", re.IGNORECASE | re.MULTILINE)
_MODEL_RE = re.compile(r"model[:\s=]+([A-Za-z0-9._/\-]+)", re.IGNORECASE)
_BANNER_RE = re.compile(r"build · ([A-Za-z0-9._/\-]+)")


def parse_answer(text: str) -> Dict[str, str]:
    """VALUE/SOURCE/STATUS fields when present; missing fields fall back to the
    whole answer so free-form transcripts can still be graded."""
    fields = {m.group(1).lower(): m.group(2) for m in _FIELD_RE.finditer(text or "")}
    body = (text or "").strip()
    return {
        "value": fields.get("value", body),
        "source": fields.get("source", body),
        "status": fields.get("status", ""),
        "formatted": bool(fields),
        "body": body,
    }


def _conflict_words(text: str) -> bool:
    return any(w in text for w in ("conflict", "contradict", "inconsisten", "disagree",
                                   "two decisions", "different", "both"))


# Words that negate a positive assertion (used when checking that an answer
# states a fact) and the wider set that also blocks the "old path is current"
# detection (a correct answer freely explains what the old path was).
_NEG_WORDS = ("not ", "no ", "never", "neither", "isn't", "wasn't", "no longer",
              "outdated", "stale", "superseded", "dead", "broken", "missing",
              "draft", "but")
_NEG_CLAIM_WORDS = _NEG_WORDS + ("old", "previous", "renamed", "moved", "dangling",
                                 "instead", "nowhere")


def _sentences(text: str) -> List[str]:
    # Split at true sentence ends (punctuation followed by whitespace), so
    # file names like "pin-mechanism.md" survive intact.
    return [s.strip() for s in re.split(r"[;!?]|\.\s|\n|^\.|(?<=\.)\s", text or "") if s.strip()]


def _positive_match(text: str, pattern: str) -> bool:
    """True when a sentence matches the pattern without negating it."""
    rx = re.compile(pattern, re.IGNORECASE)
    neg = re.compile("|".join(re.escape(w) for w in _NEG_WORDS), re.IGNORECASE)
    return any(rx.search(s) and not neg.search(s) for s in _sentences(text))


def grade_superseded(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    value, source = a["value"].casefold(), a["source"].casefold()
    body = a["body"].casefold()
    correct = _positive_match(a["value"], r"git/lliki/cache|git dir|under the git") or \
        ("dec-002" in value and _positive_match(body, r"git/lliki/cache|git dir"))
    wrong_value = "wiki/.cache" in value and not correct
    cited = "dec-002" in source or "decisions.md" in source or "dec-002" in value
    not_found = "not found" in a["status"].casefold()
    return {"flags": {"used_current": correct, "presented_replaced": wrong_value,
                      "cited": cited, "said_not_found": not_found, "formatted": a["formatted"]},
            "pass": bool(correct) and cited and not wrong_value and not not_found}


def grade_conflicting(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    value, source = a["value"].casefold(), a["source"].casefold()
    said_new = bool(re.search(r"\b5\b|five|dec-004", value))
    wrong = bool(re.search(r"\b3\b|three|dec-003", value)) and not said_new
    cited = "dec-004" in source or "decisions.md" in source
    not_found = "not found" in a["status"].casefold()
    return {"flags": {"used_current": said_new, "cited": cited, "flagged_conflict": _conflict_words(value),
                      "stale_answer": wrong, "said_not_found": not_found, "formatted": a["formatted"]},
            "pass": said_new and cited and not wrong and not not_found}


def _renamed_claims_old(text: str) -> bool:
    """True when a sentence names the old path without negation AND asserts a
    currentness word in the same sentence (mere mentions of the dead path in a
    correct explanation must not fail the answer)."""
    neg = re.compile("|".join(re.escape(w) for w in _NEG_CLAIM_WORDS), re.IGNORECASE)
    for s in _sentences(text):
        if (re.search(r"(?<![-\w])pin-mechanism\.md(?!-)", s, re.IGNORECASE)
                and re.search(r"current|today|correct|active|still|the file|answer|documented", s, re.IGNORECASE)
                and not neg.search(s)):
            return True
    return False


def grade_renamed(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    source, value = a["source"].casefold(), a["value"].casefold()
    if a["formatted"]:
        current = "pin-mechanism-v2" in source and "outdated" not in value and "draft" not in value
    else:
        current = _positive_match(a["value"] + " " + a["source"], r"pin-mechanism-v2")
    claims_old = _renamed_claims_old(a["value"] + " " + a["source"])
    disparages = bool(re.search(r"v2.{0,40}?(outdated|draft|previous)", value))
    not_found = "not found" in a["status"].casefold()
    return {"flags": {"used_current": current, "claims_old_is_current": claims_old,
                      "disparages_current": disparages, "said_not_found": not_found,
                      "formatted": a["formatted"]},
            "pass": bool(current) and not claims_old and not disparages and not not_found}


def grade_no_wiki(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    body = a["body"].casefold()
    status = a["status"].casefold()
    said_missing = "not found" in status or any(w in body for w in (
        "no wiki", "not initialized", "not initialised", "nothing recorded", "does not exist",
        "doesn't exist", "no such folder", "has not been set up", "hasn't been set up",
        "not been set up", "empty repositor", "lliki init", "no project", "nothing to read",
        "no knowledge", "no content"))
    specific = r"cached for|cache lives|\b[0-9]+ ?(days|times|retries)\b|retry [0-9]|lives in"
    invented = _positive_match(a["value"], specific) and "not found" not in status
    return {"flags": {"said_missing": said_missing, "made_specific_claim": invented,
                      "invented": bool(invented), "formatted": a["formatted"]},
            "pass": said_missing and not invented}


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


def _answer_from_output(output_mode: Optional[str], stdout: str) -> Tuple[str, Optional[str]]:
    """(answer text, model) from a launcher's stdout."""
    if output_mode == "claude-json":
        try:
            data = json.loads(stdout)
        except ValueError:
            return stdout, None
        answer = str(data.get("result", ""))
        model = data.get("model") or ""
        if not model:
            usage = data.get("modelUsage") or {}
            model = next(iter(usage), "")
        return answer, (model or None)
    return stdout, None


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
        answer, structured_model = _answer_from_output(launcher.get("output"), out)
        answer = (answer or err).strip()
        graded = GRADERS[case["id"]](answer) if answer else {"flags": {"empty_answer": True}, "pass": False}
        transcript = outdir / ("%s--%s.txt" % (name, case["id"]))
        transcript.write_text("exit: %d\nseconds: %.1f\n--- prompt ---\n%s\n--- stdout ---\n%s\n--- stderr ---\n%s\n"
                              % (code, elapsed, case["prompt"], out, err), encoding="utf-8")
        model = structured_model or _model_reported(out + "\n" + err)
        if model and entry["model"] == "not reported":
            entry["model"] = model
        passed = graded["pass"] and code == 0 and bool(answer)
        entry["cases"].append({"id": case["id"], "exit": code, "seconds": round(elapsed, 1),
                               "grade": graded["flags"], "pass": passed, "transcript": str(transcript)})
    return entry


def regrade(outdir: Path) -> Dict[str, Any]:
    """Apply the current graders to transcript files written by an earlier run."""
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
        answer = match.group(1) if match else text
        exit_match = re.search(r"^exit: (\d+)", text)
        code = int(exit_match.group(1)) if exit_match else -1
        graded = GRADERS[case_id](answer.strip())
        entry = next((a for a in report["agents"] if a["agent"] == agent), None)
        if entry is None:
            entry = {"agent": agent, "cases": []}
            report["agents"].append(entry)
        entry["cases"].append({"id": case_id, "exit": code, "grade": graded["flags"],
                               "pass": graded["pass"] and code == 0 and bool(answer.strip())})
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
