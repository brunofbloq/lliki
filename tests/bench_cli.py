"""P2-15: representative CLI benchmark fixture and measurement script.

Not a unit test (not collected by discovery). Builds a deterministic seeded
repository in an isolated temporary directory and runs representative read-only
commands as subprocesses, reporting median wall time, UTF-8 stdout bytes and a
characters/4 token estimate for each command. Child processes get an isolated
``LLIKI_HOME``, ``TMPDIR`` and ``GIT_CEILING_DIRECTORIES``; the current source
tree (or a git ref extracted with ``git archive``) is put on ``PYTHONPATH``.

Usage::

    python tests/bench_cli.py [--repeat N] [--json OUT]
    python tests/bench_cli.py --baseline-ref REF [--current-ref REF] [--repeat N]

``--baseline-ref``/``--current-ref`` compare two commits with alternating paired
runs; output equality is checked across every timed pair and reported alongside
the timings. The ``LLIKI_AGENT=1`` profile effect is measured for commands
without ``--json``. Numbers are machine- and cache-dependent; the script makes
no absolute claim.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import runpy
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

REPO = Path(__file__).resolve().parents[1]

COMMANDS = (
    ("tasks list --brief", ("tasks", "list", "--brief")),
    ("tasks list --json", ("tasks", "list", "--json")),
    ("context --task TASK-001 --format json", ("context", "--task", "TASK-001", "--format", "json")),
    ("doctor --json", ("doctor", "--json")),
    ("index --check --json", ("index", "--check", "--json")),
    ("search budget --json", ("search", "budget", "--json")),
    ("learning sync --json", ("learning", "sync", "--json")),
    ("version", ("version",)),
    ("--help", ("--help",)),
)

PROFILE_COMMANDS = (
    ("tasks list --brief", ("tasks", "list", "--brief")),
    ("context --task TASK-001", ("context", "--task", "TASK-001")),
    ("search budget", ("search", "budget")),
)


class Fixture:
    """Paths of one isolated seeded fixture repository."""

    def __init__(self, base, repo, home, cache, shared, tmp):
        self.base = Path(base)
        self.repo = Path(repo)
        self.home = Path(home)
        self.cache = Path(cache)
        self.shared = Path(shared)
        self.tmp = Path(tmp)


def estimate_tokens(text):
    """chars / 4 estimate (Unicode characters, not bytes)."""
    return len(text) / 4.0


def path_variants(value):
    """Raw, forward-slash and JSON-escaped forms of a path string.

    JSON payloads escape Windows backslashes (``C:\\\\Users``), so replacing
    only the raw path leaves the escaped form in JSON output.
    """
    variants = set()
    for candidate in (value, value.replace("\\", "/")):
        if candidate:
            variants.add(candidate)
            variants.add(json.dumps(candidate)[1:-1])
    return variants


def normalize_output(text, fixture):
    """Replace the isolated fixture base path with a stable placeholder.

    Handles the raw path, its forward-slash form and their JSON-escaped forms.
    """
    variants = set()
    for value in (str(fixture.base), str(fixture.base.resolve())):
        variants |= path_variants(value)
    for value in sorted(variants, key=len, reverse=True):
        text = text.replace(value, "<BASE>")
    return text


def env_for(fixture, source, *, profile=False):
    env = os.environ.copy()
    for key in ("LLIKI_AGENT", "LLIKI_NO_INPUT", "LLIKI_TEMPLATE_DIR", "LLIKI_CONTEXT_MAX_TOKENS"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(source)
    env["PYTHONUTF8"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(fixture.base / "pycache")
    env["LLIKI_HOME"] = str(fixture.home)
    env["XDG_CACHE_HOME"] = str(fixture.cache)
    env["LLIKI_NO_UPDATE_CHECK"] = "1"
    env["LLIKI_NO_INPUT"] = "1"
    env["TMPDIR"] = str(fixture.tmp)
    env["TMP"] = str(fixture.tmp)
    env["TEMP"] = str(fixture.tmp)
    env["GIT_CEILING_DIRECTORIES"] = str(fixture.base)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["HOME"] = str(fixture.home)
    env["USERPROFILE"] = str(fixture.home)
    if profile:
        env["LLIKI_AGENT"] = "1"
    return env


def _git(args, cwd, env):
    result = subprocess.run(["git", *args], cwd=str(cwd), env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def _cli(argv, fixture, source, *, env_extra=None):
    env = env_for(fixture, source)
    if env_extra:
        env.update(env_extra)
    result = subprocess.run(
        [sys.executable, "-m", "lliki", *argv],
        cwd=str(fixture.repo),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"fixture command failed: {argv}\n{result.stdout}\n{result.stderr}")
    return result


def _remove_backups(repo):
    for path in sorted(repo.rglob(".backup"), key=lambda item: len(item.parts), reverse=True):
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()


def build_fixture(base, seed_source):
    """Create the deterministic seeded repository under ``base``."""
    base = Path(base)
    repo, home, cache, shared, tmp = (base / name for name in ("repo", "home", "cache", "shared", "tmp"))
    for path in (repo, home, cache, shared, tmp):
        path.mkdir(parents=True, exist_ok=True)
    fixture = Fixture(base, repo, home, cache, shared, tmp)
    env = env_for(fixture, seed_source)
    env["GIT_AUTHOR_DATE"] = "2026-01-01T00:00:00Z"
    env["GIT_COMMITTER_DATE"] = "2026-01-01T00:00:00Z"
    _git(["init", "-q"], repo, env)
    _git(["config", "user.email", "bench@example.invalid"], repo, env)
    _git(["config", "user.name", "lliki bench"], repo, env)
    _cli(["init", "--root", ".", "--default", "--yes"], fixture, seed_source)

    def put(relative, text):
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    task = """---
id: "TASK-00{number}"
type: task
title: "{title}"
status: planned
priority: normal
created: "2026-01-01"
updated: "2026-01-01"
tags: ["budget"]
---

# {title}

Details about budget, context and search for TASK-001.
"""
    for number, slug, title in (
        (1, "one", "Budget task one"),
        (2, "two", "Budget task two"),
        (3, "three", "Budget task three"),
    ):
        put(
            f"wiki/tasks/TASK-00{number}-budget-task-{slug}.md",
            task.format(number=number, title=title),
        )
    put("wiki/notes/note-one.md", """---
type: note
title: "Note one"
created: "2026-01-01"
updated: "2026-01-01"
tags: ["budget"]
private: false
---

# Note one

Some note text about budget and latency.
""")
    put("wiki/docs/design-doc.md", """---
type: docs
title: "Design doc"
created: "2026-01-01"
updated: "2026-01-01"
tags: ["budget"]
---

# Design doc

See [[notes/note-one]] and discuss budget and token estimation.
""")
    put("wiki/exploratory/idea-one.md", """---
type: exploratory
title: "Idea one"
created: "2026-01-01"
updated: "2026-01-01"
tags: ["budget"]
---

# Idea one

Exploration about caching.
""")
    _cli(["decisions", "new", "--title", "Use chars over 4", "--date", "2026-01-01", "--status", "Accepted",
          "--context", "Estimate output tokens without a tokenizer.", "--decision", "Estimate chars / 4.",
          "--json"], fixture, seed_source)
    _cli(["lessons", "new", "--title", "Measure before optimize", "--date", "2026-01-01", "--share-learning",
          "--observed", "Timings vary between runs.", "--root-cause", "No baseline.", "--resolution",
          "Add a benchmark fixture.", "--prevention", "Repeat runs and report median.", "--json"],
         fixture, seed_source)
    _cli(["config", "set", "shared_learning.directory", str(shared), "--json"], fixture, seed_source)
    _cli(["config", "set", "shared_learning.projects", json.dumps({str(repo.resolve()): "bench"}), "--json"],
         fixture, seed_source)
    _cli(["index", "--root", "."], fixture, seed_source)
    _remove_backups(repo)
    _git(["add", "-A"], repo, env)
    _git(["commit", "-qm", "seed fixture"], repo, env)
    _cli(["learning", "sync", "--json", "--root", "."], fixture, seed_source)
    return fixture


def run_once(fixture, source, argv, *, profile=False):
    env = env_for(fixture, source, profile=profile)
    start = time.perf_counter()
    result = subprocess.run(
        [sys.executable, "-m", "lliki", *argv],
        cwd=str(fixture.repo),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=120,
    )
    elapsed = (time.perf_counter() - start) * 1000.0
    stdout = result.stdout.decode("utf-8")
    stderr = result.stderr.decode("utf-8")
    return {
        "ms": elapsed,
        "returncode": result.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "bytes": len(result.stdout),
        "chars": len(stdout),
        "est_tokens": estimate_tokens(stdout),
        "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
    }


def _stable(samples):
    """True when every sample has the same exit code, stdout and stderr."""
    return (
        len({sample["returncode"] for sample in samples}) == 1
        and len({sample["stdout_sha256"] for sample in samples}) == 1
        and len({sample["stderr"] for sample in samples}) == 1
    )


def _paired_outputs_identical(baseline_samples, current_samples):
    """True when every paired baseline/current run produced identical output."""
    if len(baseline_samples) != len(current_samples):
        return False
    return all(
        base["stdout"] == cur["stdout"]
        and base["stderr"] == cur["stderr"]
        and base["returncode"] == cur["returncode"]
        for base, cur in zip(baseline_samples, current_samples)
    )


def measure(fixture, source, commands, repeat, *, profile=False):
    out = {}
    for label, argv in commands:
        run_once(fixture, source, argv, profile=profile)  # warmup
        samples = []
        outputs = []
        for _ in range(repeat):
            sample = run_once(fixture, source, argv, profile=profile)
            samples.append(sample["ms"])
            outputs.append(sample)
        last = outputs[-1]
        out[label] = {
            "argv": list(argv),
            "median_ms": round(statistics.median(samples), 2),
            "min_ms": round(min(samples), 2),
            "max_ms": round(max(samples), 2),
            "samples_ms": [round(value, 2) for value in samples],
            "returncode": last["returncode"],
            "bytes": last["bytes"],
            "chars": last["chars"],
            "est_tokens": round(last["est_tokens"], 1),
            "stdout_sha256": last["stdout_sha256"],
            "stable_repeat": _stable(outputs),
        }
    return out


def measure_pair(baseline_source, current_source, fixture, commands, repeat):
    pairs = {}
    for label, argv in commands:
        run_once(fixture, baseline_source, argv)
        run_once(fixture, current_source, argv)
        base_times, cur_times = [], []
        base_outputs, cur_outputs = [], []
        for index in range(repeat):
            order = ((baseline_source, base_times, base_outputs), (current_source, cur_times, cur_outputs))
            if index % 2:
                order = tuple(reversed(order))
            for source, bucket, outputs in order:
                sample = run_once(fixture, source, argv)
                bucket.append(sample["ms"])
                outputs.append(sample)
        base_last, cur_last = base_outputs[-1], cur_outputs[-1]
        base_stable = _stable(base_outputs)
        cur_stable = _stable(cur_outputs)
        pairs[label] = {
            "argv": list(argv),
            "baseline_ms": round(statistics.median(base_times), 2),
            "current_ms": round(statistics.median(cur_times), 2),
            "delta_ms": round(statistics.median(cur_times) - statistics.median(base_times), 2),
            "baseline_samples_ms": [round(value, 2) for value in base_times],
            "current_samples_ms": [round(value, 2) for value in cur_times],
            "baseline_bytes": base_last["bytes"],
            "current_bytes": cur_last["bytes"],
            "delta_bytes": cur_last["bytes"] - base_last["bytes"],
            "est_tokens": round(cur_last["est_tokens"], 1),
            "baseline_rc": base_last["returncode"],
            "current_rc": cur_last["returncode"],
            "baseline_stable": base_stable,
            "current_stable": cur_stable,
            "output_identical": base_stable
            and cur_stable
            and _paired_outputs_identical(base_outputs, cur_outputs),
        }
    return pairs


def extract_ref(ref, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", "--format=tar", ref],
        capture_output=True,
        check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(path=str(dest))
    return dest / "src"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-ref", help="git ref to measure as the baseline (extracted with git archive)")
    parser.add_argument("--current-ref", default="", help="git ref to measure as current (default: working tree)")
    parser.add_argument("--repeat", type=int, default=11, help="timed runs per command (default: 11)")
    parser.add_argument("--json", dest="json_path", help="write the full result as JSON")
    parser.add_argument("--profile", action="store_true", default=True)
    parser.add_argument("--no-profile", dest="profile", action="store_false")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    seed_source = REPO / "src"
    result = {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "repeat": args.repeat,
        "baseline_ref": args.baseline_ref,
        "current_ref": args.current_ref or "working-tree",
    }
    with tempfile.TemporaryDirectory(prefix="lliki-p2-15-") as temp:
        base = Path(temp)
        fixture = build_fixture(base, seed_source)
        sources = {"current": seed_source}
        if args.current_ref:
            sources["current"] = extract_ref(args.current_ref, base / "extract-current")
        if args.baseline_ref:
            sources["baseline"] = extract_ref(args.baseline_ref, base / "extract-baseline")

        if "baseline" in sources:
            result["comparison"] = measure_pair(
                sources["baseline"], sources["current"], fixture, COMMANDS, args.repeat
            )
            print(f"{'command':42s} {'before ms':>9s} {'after ms':>9s} {'delta ms':>9s} "
                  f"{'bytes':>10s} {'tok~':>8s} same")
            for label, row in result["comparison"].items():
                print(f"{label:42s} {row['baseline_ms']:9.1f} {row['current_ms']:9.1f} "
                      f"{row['delta_ms']:+9.1f} {row['current_bytes']:10d} {row['est_tokens']:8.1f} "
                      f"{'yes' if row['output_identical'] else 'NO'}")
        else:
            result["commands"] = measure(fixture, sources["current"], COMMANDS, args.repeat)
            print(f"{'command':42s} {'median ms':>10s} {'min ms':>8s} {'bytes':>10s} "
                  f"{'tok~':>8s} rc stable")
            for label, row in result["commands"].items():
                print(f"{label:42s} {row['median_ms']:10.1f} {row['min_ms']:8.1f} "
                      f"{row['bytes']:10d} {row['est_tokens']:8.1f} {row['returncode']} "
                      f"{'yes' if row['stable_repeat'] else 'NO'}")

        if args.profile:
            off = measure(fixture, sources["current"], PROFILE_COMMANDS, args.repeat, profile=False)
            on = measure(fixture, sources["current"], PROFILE_COMMANDS, args.repeat, profile=True)
            result["profile"] = {
                label: {
                    "off_ms": off[label]["median_ms"], "on_ms": on[label]["median_ms"],
                    "delta_ms": round(on[label]["median_ms"] - off[label]["median_ms"], 2),
                    "off_bytes": off[label]["bytes"], "on_bytes": on[label]["bytes"],
                    "delta_bytes": on[label]["bytes"] - off[label]["bytes"],
                    "off_tokens": off[label]["est_tokens"], "on_tokens": on[label]["est_tokens"],
                    "off_rc": off[label]["returncode"], "on_rc": on[label]["returncode"],
                }
                for label in off
            }
            print("\nLLIKI_AGENT=1 profile effect (current):")
            print(f"{'command':32s} {'off bytes':>10s} {'on bytes':>9s} {'delta':>8s} "
                  f"{'off ms':>8s} {'on ms':>8s}")
            for label, row in result["profile"].items():
                print(f"{label:32s} {row['off_bytes']:10d} {row['on_bytes']:9d} "
                      f"{row['delta_bytes']:+8d} {row['off_ms']:8.1f} {row['on_ms']:8.1f}")

    if args.json_path:
        Path(args.json_path).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
