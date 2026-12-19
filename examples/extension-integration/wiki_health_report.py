#!/usr/bin/env python3
"""Example lliki integration: a wiki health report built only on EXTENSIONS.md.

Standalone: Python 3.9+, standard library only. It is NOT part of the lliki
package and lliki never runs it. It talks to lliki exclusively through the
documented, stable surfaces (CLI, ``--json`` documents, exit codes):

    python wiki_health_report.py [--root DIR] [--write-note] [--mark-stale PATH --reason TEXT]

Set ``LLIKI_CMD`` to choose the executable (default ``lliki``; for example
``LLIKI_CMD="python -m lliki"``).

Exit codes of this script: 0 healthy, 1 findings, 3 lliki unavailable or the
extension contract is not supported. Failure isolation: every lliki call is
guarded; a failed or unsupported call disables that one report section.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys

SUPPORTED_CONTRACT_MAJOR = 0
MIN_CONTRACT_MINOR = 9
SUPPORTED_SCHEMA = 1
TIMEOUT_SECONDS = 60


class Unavailable(Exception):
    """A lliki surface could not be used; the section is skipped."""


def lliki(root, *args, stdin=None, accept=(0,)):
    """Run one lliki command and return (exit_code, stdout). Never raises."""
    command = shlex.split(os.environ.get("LLIKI_CMD", "lliki")) + list(args)  # root = working directory
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        done = subprocess.run(
            command, input=stdin, capture_output=True, text=True, encoding="utf-8",
            timeout=TIMEOUT_SECONDS, env=env, cwd=root, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Unavailable("cannot run lliki: %s" % exc)
    if done.returncode not in accept:
        raise Unavailable("lliki %s exited %s: %s" % (args[0], done.returncode, done.stderr.strip()[:200]))
    return done.returncode, done.stdout


def document(root, *args, accept=(0,)):
    """Run a --json command; return its parsed document if schema_version matches."""
    _, out = lliki(root, *args, "--json", accept=accept)
    try:
        data = json.loads(out)
    except ValueError:
        raise Unavailable("lliki %s printed no JSON document" % args[0])
    if not isinstance(data, dict) or data.get("schema_version") != SUPPORTED_SCHEMA:
        raise Unavailable("lliki %s: unsupported schema_version %r" % (args[0], data.get("schema_version")))
    return data


def check_contract(root):
    data = document(root, "version", "--contract")
    try:
        major, minor = (int(part) for part in str(data["extension_contract"]).split(".")[:2])
    except (KeyError, ValueError):
        raise Unavailable("unreadable extension contract version")
    if major != SUPPORTED_CONTRACT_MAJOR or minor < MIN_CONTRACT_MINOR:
        raise Unavailable("unsupported extension contract %s" % data["extension_contract"])
    return data["extension_contract"]


def collect(root):
    """Return (sections, findings, problems); one failed section never stops the rest."""
    sections, findings, problems = [], 0, []

    def section(title, build):
        nonlocal findings
        try:
            lines, count = build()
        except Unavailable as exc:
            problems.append("%s: unavailable (%s)" % (title, exc))
            return
        findings += count
        sections.append("## %s\n\n%s\n" % (title, "\n".join(lines) or "- none"))

    def doctor():
        data = document(root, "doctor", "--stale", accept=(0, 2))
        lines = ["- %s: %s %s" % (i["severity"], i["code"], i.get("path", "")) for i in data["issues"]]
        lines.append("- errors: %d, warnings: %d" % (data["summary"]["errors"], data["summary"]["warnings"]))
        return lines, data["summary"]["errors"] + len(data.get("stale", {}).get("documents", []))

    def index():
        data = document(root, "index", "--check", accept=(0, 1))
        lines = ["- stale or missing index: %s" % path for path in data["stale"]]
        lines += ["- broken link: %s -> %s" % (b["source"], b["target"]) for b in data["broken_links"]]
        return lines, len(data["stale"]) + len(data["broken_links"])

    def tasks():
        data = document(root, "task", "list")
        open_tasks = [t for t in data["tasks"] if t["status"] in ("active", "standby", "blocked")]
        lines = ["- %s [%s] %s" % (t["id"], t["status"], t["title"]) for t in open_tasks]
        return lines, sum(1 for t in open_tasks if t["status"] == "blocked")

    def stale_docs():
        data = document(root, "search", "--revision-status", "stale", "--revision-status", "revision-needed")
        lines = ["- %s (%s)" % (r["path"], r["revision"]["status"]) for r in data["results"]]
        return lines, 0

    section("Doctor", doctor)
    section("Indexes and links", index)
    section("Open tasks", tasks)
    section("Documents needing review", stale_docs)
    return sections, findings, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--write-note", action="store_true", help="store the report as a private note via `lliki note -n`")
    parser.add_argument("--mark-stale", metavar="PATH", help="flag a wiki document through `lliki doc stale`")
    parser.add_argument("--reason", default="flagged by wiki_health_report", help="reason for --mark-stale")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)

    try:
        contract = check_contract(root)
    except Unavailable as exc:
        print("wiki_health_report: lliki integration unavailable: %s" % exc, file=sys.stderr)
        return 3

    if args.mark_stale:
        try:  # a documented, atomic, content-preserving write
            result = document(root, "doc", "stale", args.mark_stale, "--reason", args.reason)
            print("marked stale: %s (changed=%s)" % (result["path"], result["changed"]))
        except Unavailable as exc:
            print("wiki_health_report: could not mark stale: %s" % exc, file=sys.stderr)

    sections, findings, problems = collect(root)
    report = "# Wiki health report\n\nExtension contract: %s\n\n%s\n" % (contract, "\n".join(sections))
    if problems:
        report += "## Unavailable\n\n" + "\n".join("- " + p for p in problems) + "\n"
    print(report)

    if args.write_note:
        try:  # private by default, created by lliki, never edited by hand
            lliki(root, "note", "-n", "--stdin", "--title", "Wiki health report", "--private", stdin=report)
        except Unavailable as exc:
            print("wiki_health_report: report not stored: %s" % exc, file=sys.stderr)
    return 1 if findings or problems else 0


if __name__ == "__main__":
    sys.exit(main())
