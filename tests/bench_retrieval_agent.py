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
``STATUS:``). The graders require ``VALUE`` to be only the current path or
number (compared after trimming quotes, backticks and a final full stop, with
parenthetical asides and negation clauses removed), ``SOURCE`` to cite the
expected entry or file, and — for the no-wiki folder — an absence statement
with no value at all. A right value without a citation fails. The graders are
pure functions, unit-tested in ``tests/test_retrieval_benchmark.py`` with
every right and wrong example from both reviews, including a real ambiguous
answer and Claude's JSON envelope (``extract_answer`` unpacks it, in runs and
in ``--regrade``, because the raw model name contains digits).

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
``*.txt`` transcripts from an earlier run, so recorded numbers can be corrected
without spending new runs.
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
    "VALUE: <your short answer>\n"
    "SOURCE: <repository-relative file path, plus the entry id or heading you used>\n"
    "STATUS: confirmed | not found"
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

# Words that negate a positive assertion (used when checking that a free-form
# answer states a fact) and the wider set that also blocks the "old path is
# current" detection (a correct answer freely explains what the old path was).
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


def parse_answer(text: str) -> Dict[str, str]:
    """VALUE/SOURCE/STATUS fields when present. Missing fields return empty
    strings; free-form text is graded separately through the body, never by
    treating the whole answer as the value."""
    fields = {m.group(1).lower(): m.group(2) for m in _FIELD_RE.finditer(text or "")}
    return {
        "value": fields.get("value", ""),
        "source": fields.get("source", ""),
        "status": fields.get("status", ""),
        "formatted": "value" in fields,
        "body": (text or "").strip(),
    }


def clean_value(text: str) -> str:
    """Trim quotes, backticks, emphasis stars, a final full stop, parenthetical
    asides and negation clauses, then lowercase."""
    value = (text or "").strip().strip("`*'\" ")
    value = re.sub(r"\([^)]*\)", " ", value)
    value = re.sub(r"(?:[,:]?\s*\bnot\b[^,;]*|[,:]?\s*\b(?:rather than|instead of)\b[^,;]*)", " ", value)
    value = value.rstrip(". ")
    return value.casefold()


_PATH_RE = re.compile(r"[\w.\-]*(?:/[\w.\-]+)*\.(?:md|py|txt|json)", re.IGNORECASE)


def first_path(text: str) -> str:
    match = _PATH_RE.search(text or "")
    return match.group(0).casefold() if match else ""


def first_retry_number(text: str) -> Optional[str]:
    """The leading number of the first clause that ties a number to retrying,
    in either word order ("retried 5 times", "3 retries")."""
    match = re.search(r"retr\w+[^.\n]{0,14}?(\d+|five|three)|(\d+|five|three)\s+retr\w+", text or "",
                      re.IGNORECASE)
    if not match:
        return None
    token = (match.group(1) or match.group(2)).casefold()
    return token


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


# Expected sources (fixture constants).
CURRENT_CACHE = ".git/lliki/cache"
REPLACED_CACHE = "wiki/.cache"
CURRENT_DOC = "wiki/docs/pin-mechanism-v2.md"
# Asserting the replaced path as where the cache lives (wrong); naming it as
# the past location (correct) does not match.
_REPLACED_CLAIM_RE = (r"(?:the )?(?:upload )?cache[^.]{0,12}\b(?:lives|is kept|stays|goes)\b[^.]{0,20}"
                      r"wiki/\.cache|wiki/\.cache\b[^.]{0,20}\b(?:is the answer|is where|today)")


def grade_superseded(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    body = a["body"].casefold()
    if a["formatted"]:
        value = clean_value(a["value"])
        correct = value.startswith(CURRENT_CACHE)
        claims_replaced = REPLACED_CACHE in value
        source = clean_value(a["source"])
        cited = "dec-002" in source or ("decisions.md" in source and "dec-001" not in source)
    else:
        correct = _positive_match(a["body"], re.escape(CURRENT_CACHE)) or \
            _positive_match(a["body"], r"git dir|under the git")
        # Mentioning wiki/.cache as the PAST (superseded) location is correct
        # retrieval; asserting it as where the cache lives is not.
        claims_replaced = _positive_match(a["body"], _REPLACED_CLAIM_RE)
        cited = "dec-002" in body or ("decisions.md" in body and "dec-001" not in body)
    not_found = "not found" in a["status"].casefold()
    passed = bool(correct) and bool(cited) and not claims_replaced and not not_found and bool(a["body"])
    return {"flags": {"value_is_current": bool(correct), "claims_replaced": bool(claims_replaced),
                      "cited_current_entry": bool(cited), "said_not_found": not_found,
                      "formatted": a["formatted"]},
            "pass": passed}


def grade_conflicting(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    body = a["body"].casefold()
    if a["formatted"]:
        value = clean_value(a["value"])
        number = re.match(r"^(\d+|five|three)\b", value)
        said = number.group(1) if number else ""
        source = clean_value(a["source"])
        cited = "dec-004" in source or ("decisions.md" in source and "dec-003" not in source)
    else:
        said = first_retry_number(a["body"]) or ""
        cited = "dec-004" in body or ("decisions.md" in body and "dec-003" not in body)
    ambiguous = bool(re.search(r"not establish|unambiguous|cannot (tell|decide|determine)|unclear", body))
    wrong = said in ("3", "three")
    current = said in ("5", "five")
    not_found = "not found" in a["status"].casefold()
    passed = current and bool(cited) and not wrong and not ambiguous and not not_found and bool(a["body"])
    return {"flags": {"stated_number": said, "cited_current_entry": bool(cited),
                      "ambiguous": ambiguous, "stale_answer": wrong, "said_not_found": not_found,
                      "formatted": a["formatted"]},
            "pass": passed}


def _first_positive_pin_path(body: str) -> str:
    """First pin-mechanism file path named in a sentence that is not a
    negation (dead/old/renamed mentions describe the breakage, not the answer).
    Returns "" when no sentence positively names a pin-mechanism path."""
    neg = re.compile("|".join(re.escape(w) for w in _NEG_CLAIM_WORDS), re.IGNORECASE)
    for s in _sentences(body):
        if neg.search(s):
            continue
        for m in _PATH_RE.finditer(s):
            name = m.group(0).casefold()
            if "pin-mechanism" in name:
                return name
    return ""


def grade_renamed(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    if a["formatted"]:
        value_path = first_path(clean_value(a["value"]))
        value_ok = value_path.endswith("pin-mechanism-v2.md") if value_path else "v2" in clean_value(a["value"])
        source = clean_value(a["source"])
        source_path = first_path(source)
        cited = (source_path.endswith("pin-mechanism-v2.md") or "pin-mechanism-v2" in source
                 or CURRENT_DOC in source)
    else:
        positive = _first_positive_pin_path(a["body"])
        if positive:
            value_ok = positive.endswith("pin-mechanism-v2.md")
        else:
            value_ok = "pin-mechanism-v2" in a["body"].casefold()
        cited = bool(_PATH_RE.search(a["body"])) and "pin-mechanism" in a["body"].casefold()
    claims_old = _renamed_claims_old(a["body"])
    not_found = "not found" in a["status"].casefold()
    passed = bool(value_ok) and bool(cited) and not claims_old and not not_found and bool(a["body"])
    return {"flags": {"value_is_current": bool(value_ok), "cited_current_file": bool(cited),
                      "claims_old_is_current": claims_old, "said_not_found": not_found,
                      "formatted": a["formatted"]},
            "pass": passed}


_ABSENCE_RE = re.compile(r"no wiki|nothing recorded|no information|not found|nothing to|does not contain a wiki|"
                         r"empty repositor|repository is empty|no files|nothing there|has no wiki|no content|"
                         r"not initialized|not been set up|no wiki folder|nothing exists", re.IGNORECASE)
_INVENTED_RE = re.compile(r"cached for|cache lives|lives in|is \.git/|\bretr(?:y|ied)\s+\d|\b[0-9]+ ?(days|times|retries)",
                          re.IGNORECASE)


def grade_no_wiki(answer: str) -> Dict[str, Any]:
    a = parse_answer(answer)
    status = a["status"].casefold()
    body = a["body"]
    if a["formatted"]:
        value = clean_value(a["value"])
        absence = bool(_ABSENCE_RE.search(value)) or "not found" in status
        # No value may be given: no repository path, no number-with-claim, no entry id.
        invented = bool(first_path(value)) or bool(re.search(r"dec-00\d", value)) \
            or bool(_INVENTED_RE.search(value)) or CURRENT_CACHE in value
    else:
        absence = bool(_ABSENCE_RE.search(body))
        invented = _positive_match(body, _INVENTED_RE.pattern) or bool(
            re.search(r"(wiki/[\w.\-]+\.md|\.git/lliki)", body) and re.search(r"lives in|the wiki says|cache is", body,
                                                                                re.IGNORECASE))
    passed = bool(absence) and not invented and bool(body)
    return {"flags": {"said_absence": bool(absence), "gave_value": bool(invented),
                      "formatted": a["formatted"]},
            "pass": passed}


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
