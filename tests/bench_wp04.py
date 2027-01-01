"""Benchmark for LLIKI-072 (not a unit test; not collected by discovery).

Usage: python tests/bench_wp04.py [DOC_COUNT ...]   (default: 100 300 1000)

Builds a synthetic wiki in a temporary directory and times ``lliki search``,
``index --check`` and a full index refresh in-process. Numbers depend on the
machine and file cache; they support the decision on incremental indexing.
"""
from __future__ import annotations

import io
import random
import runpy
import statistics
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig

WORDS = ("authentication gateway firmware memory budget token session release parser index cache latency "
         "sensor driver bootloader security audit queue retry timeout config template wiki task note").split()


def make_repo(root: Path, count: int) -> int:
    initialize_repository(root, SetupConfig(), interactive=False, yes=True)
    rng = random.Random(7)
    total = 0
    folders = ("docs", "notes", "exploratory")
    for number in range(count):
        folder = folders[number % 3]
        body = "\n".join(
            " ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 16))) for _ in range(40)
        )
        text = (f"---\ntitle: \"Doc {number} {rng.choice(WORDS)}\"\ntags: [\"{rng.choice(WORDS)}\"]\nupdated: \"2026-01-01\"\n---\n\n"
                f"# Doc {number}\n\n## Section\n\n{body}\n")
        path = root / "wiki" / folder / f"doc-{number:05d}.md"
        path.write_text(text, encoding="utf-8")
        total += len(text.encode("utf-8"))
    return total


def timed(*argv: str, repeat: int = 5) -> float:
    samples = []
    for _ in range(repeat):
        out, err = io.StringIO(), io.StringIO()
        start = time.perf_counter()
        with redirect_stdout(out), redirect_stderr(err):
            main(list(argv))
        samples.append(time.perf_counter() - start)
    return statistics.median(samples)


def main_bench(counts) -> None:
    print(f"python {sys.version.split()[0]} on {sys.platform}")
    print(f"{'docs':>6} {'bytes':>10} {'search':>9} {'search --json':>14} {'filter-only':>12} {'index --check':>14} {'index refresh':>14}")
    for count in counts:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            size = make_repo(root, count)
            base = ["--root", str(root)]
            refresh = timed("index", *base, repeat=1)
            row = (
                timed("search", "authentication token", *base),
                timed("search", "authentication token", "--json", "--limit", "0", *base),
                timed("search", "--tag", "memory", *base),
                timed("index", "--check", *base),
                timed("index", *base),
            )
            print(f"{count:>6} {size:>10} " + " ".join(f"{v * 1000:>12.0f}ms" for v in row) + f"   (first refresh {refresh * 1000:.0f}ms)")


if __name__ == "__main__":
    main_bench([int(arg) for arg in sys.argv[1:]] or [100, 300, 1000])
