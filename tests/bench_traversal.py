"""Traversal-count benchmark for Optimization Phase 4 (not a unit test).

Builds one deterministic synthetic repository dominated by excluded trees
(``wiki/tasks/.backup``, ``wiki/raw``, ``wiki/templates``, ``wiki/.obsidian``)
and measures, in-process, for the lliki source first on ``PYTHONPATH``:

* ``scandir`` / ``open`` calls below ``wiki/`` (via ``sys.addaudithook``),
* median wall time of ``iter_wiki_dirs``, ``run_doctor``,
  ``refresh_indexes(dry_run=True)`` and the doctor document listing,
* a digest of the doctor issues and of the opened wiki files, so two runs can
  be compared for equivalence.

Usage::

    PYTHONPATH=src python tests/bench_traversal.py [--repeat N] [--json OUT]

To compare two refs, extract each with ``git archive`` and run the script with
that ``src`` on ``PYTHONPATH`` (the baseline ref has no ``_iter_wiki_markdown``
and is measured through its ``rglob`` listing). Numbers are machine- and
cache-dependent; the script makes no absolute claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
import statistics
import sys
import tempfile
import time
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
import lliki.core.doctor as doctor
from lliki.core.bootstrap import initialize_repository
from lliki.core.doctor import run_doctor
from lliki.core.indexing import iter_wiki_dirs, refresh_indexes
from lliki.core.models import SetupConfig


def audit_counter(wiki_dir):
    """Counts ``scandir``/``listdir``/``open`` below ``wiki_dir``; records opened paths."""
    counts = {"scandir": 0, "listdir": 0, "open": 0}
    opened = set()

    def under(value):
        try:
            text = os.fspath(value)
            if isinstance(text, bytes):
                text = os.fsdecode(text)
            absolute = os.path.abspath(text)
            return absolute == wiki_dir or absolute.startswith(wiki_dir + os.sep)
        except (TypeError, ValueError):
            return False

    def hook(event, args):
        if event == "os.scandir":
            if under(args[0]):
                counts["scandir"] += 1
        elif event == "os.listdir":
            if under(args[0]):
                counts["listdir"] += 1
        elif event == "open":
            if under(args[0]):
                counts["open"] += 1
                text = os.fspath(args[0])
                if isinstance(text, bytes):
                    text = os.fsdecode(text)
                opened.add(os.path.relpath(os.path.abspath(text), wiki_dir))

    return counts, opened, hook


def bulk_markdown(base: Path, dirs: int, per_dir: int, text: str) -> None:
    for d in range(dirs):
        folder = base / f"chunk-{d:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        for f in range(per_dir):
            (folder / f"file-{f:02d}.md").write_text(text.format(d=d, f=f), encoding="utf-8")


def build_tree(root: Path) -> None:
    initialize_repository(root, SetupConfig(), interactive=False, yes=True)
    wiki = root / "wiki"
    doc = "---\ntitle: \"{title}\"\ntags: [\"{tag}\"]\nupdated: \"2026-01-01\"\n---\n\n# {title}\n\nBody text.\n\n"
    for folder in ("docs", "notes", "exploratory"):
        for number in range(60):
            (wiki / folder / f"doc-{number:03d}.md").write_text(
                doc.format(title=f"{folder} doc {number}", tag="included"), encoding="utf-8"
            )
    for number in range(10):
        (wiki / "tasks" / f"TASK-9{number:02d}-bulk-task-{number}.md").write_text(
            f"---\nid: \"TASK-9{number:02d}\"\ntype: task\ntitle: \"Bulk task {number}\"\n"
            f"status: planned\npriority: normal\ncreated: \"2026-01-01\"\nupdated: \"2026-01-01\"\n---\n\n# Bulk task {number}\n",
            encoding="utf-8",
        )
    excluded = doc.format(title="excluded {d}/{f}", tag="excluded")
    bulk_markdown(wiki / "tasks" / ".backup", 150, 4, excluded)  # lliki task backups
    bulk_markdown(wiki / "raw" / "sessions", 120, 4, excluded)   # private evidence
    bulk_markdown(wiki / "templates", 80, 3, excluded)           # document templates
    bulk_markdown(wiki / ".obsidian", 40, 2, excluded)           # hidden, not .backup


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=5, help="timed runs per operation (default: 5)")
    parser.add_argument("--json", dest="json_path", help="write the full result as JSON")
    parser.add_argument("--dump-issues", help="write the sorted doctor issues as JSON")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    with tempfile.TemporaryDirectory(prefix="lliki-p4-traversal-") as temp:
        root = Path(temp).resolve() / "repo"
        root.mkdir()
        build_tree(root)
        wiki = root / "wiki"
        counts, opened, hook = audit_counter(str(wiki))

        def counted(fn):
            for key in counts:
                counts[key] = 0
            opened.clear()
            value = fn()
            return value, dict(counts), sorted(opened)

        def median_ms(fn, repeats):
            samples = []
            for _ in range(repeats):
                start = time.perf_counter()
                fn()
                samples.append((time.perf_counter() - start) * 1000.0)
            return round(statistics.median(samples), 2)

        result = {
            "lliki_source": str(Path(lliki.__file__).resolve()),
            "python": sys.version.split()[0],
            "repeat": args.repeat,
            "tree": {
                "included_docs": 190,
                "excluded_dirs": 150 + 120 + 80 + 40,
                "excluded_markdown": 150 * 4 + 120 * 4 + 80 * 3 + 40 * 2,
            },
        }
        iter_wiki_dirs(wiki)  # warm caches before installing the audit hook
        run_doctor(root)
        refresh_indexes(root, dry_run=True)
        sys.addaudithook(hook)

        folders, folder_counts, _ = counted(lambda: iter_wiki_dirs(wiki))
        result["iter_wiki_dirs"] = {
            "folders": len(folders),
            "relative": sorted(folder.relative_to(wiki).as_posix() for folder in folders),
            "counts": folder_counts,
            "median_ms": median_ms(lambda: iter_wiki_dirs(wiki), args.repeat),
            "median_ms_many": median_ms(lambda: iter_wiki_dirs(wiki), 200),
        }

        report, doctor_counts, doctor_opened = counted(lambda: run_doctor(root))
        issues = [
            {"code": issue["code"], "path": issue["path"], "detail": issue.get("detail")}
            for issue in report["issues"]
        ]
        issues.sort(key=lambda item: (item["code"], item["path"], item["detail"] or ""))
        result["run_doctor"] = {
            "counts": doctor_counts,
            "issue_count": len(issues),
            "issue_codes": sorted({issue["code"] for issue in issues}),
            "issues_sha256": hashlib.sha256(json.dumps(issues, sort_keys=True).encode()).hexdigest(),
            "open_paths_sha256": hashlib.sha256(json.dumps(doctor_opened).encode()).hexdigest(),
            "median_ms": median_ms(lambda: run_doctor(root), args.repeat),
        }
        if args.dump_issues:
            Path(args.dump_issues).write_text(json.dumps(issues, indent=2), encoding="utf-8")

        _, index_counts, _ = counted(lambda: refresh_indexes(root, dry_run=True))
        result["refresh_indexes_dry_run"] = {
            "counts": index_counts,
            "median_ms": median_ms(lambda: refresh_indexes(root, dry_run=True), args.repeat),
        }

        if hasattr(doctor, "_iter_wiki_markdown"):
            main_listing = lambda: doctor._iter_wiki_markdown(wiki)
            orphan_listing = lambda: doctor._iter_wiki_markdown(wiki, skip_templates=True)
        else:
            main_listing = lambda: sorted(wiki.rglob("*.md"))  # pre-Phase-4 listing
            orphan_listing = main_listing
        for label, listing in (("doctor_main_listing", main_listing), ("doctor_orphan_listing", orphan_listing)):
            found, listing_counts, _ = counted(listing)
            result[label] = {
                "files": len(found),
                "counts": listing_counts,
                "median_ms": median_ms(listing, 50),
            }

    print(json.dumps(result, indent=2, sort_keys=True))
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
