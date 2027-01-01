"""The two public evidence files agree with each other and with their data, and hold nothing private."""
import json
import re
import runpy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))

BENCH = Path(__file__).resolve().parents[1] / "benchmarks"
CELL = r"(?:[^|])*"


class PublicEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((BENCH / "evidence.json").read_text(encoding="utf-8"))
        self.page = (BENCH / "EVIDENCE.md").read_text(encoding="utf-8")

    def test_both_files_are_what_the_script_writes(self):
        script = runpy.run_path(str(BENCH / "evidence.py"))
        for name, text in script["documents"]().items():
            self.assertEqual((BENCH / name).read_text(encoding="utf-8"), text, name + ": run evidence.py render")

    def test_the_page_and_the_json_say_the_same(self):
        pattern = r"^\| ([A-Z]+-\d+) \| (%s) \| (%s) \| (%s) \| (%s) \| (%s) \| \[data\]\(([^)]*)\)" % ((CELL,) * 5)
        rows = re.findall(pattern, self.page, re.M)
        self.assertFalse([m["id"] for m in self.data["metrics"] if "interval_of" in m])  # all of today are rates
        self.assertEqual(rows, [(m["id"], m["class"], m["sentence"], m["sample"], "%.0f to %.0f%%" % tuple(
            100 * v for v in m["interval"]) if m["interval"] else "-", "%s, %s" % (m["version"], ", ".join("`%s`" % c[:7] for c in m["commit"].split(", "))), m["data"]) for m in self.data["metrics"]])
        self.assertEqual([i for case in self.data["use_cases"] for i in case["metrics"]], [r[0] for r in rows])
        details = re.split(r"^### ", self.page.partition("\n## Details\n")[2], flags=re.M)[1:]
        self.assertEqual(len(details), len(self.data["metrics"]))
        for text, metric in zip(details, self.data["metrics"]):
            fields = dict(re.findall(r"^- \*\*(\w+):\*\* `?(.*?)`?$", text, re.M))
            self.assertEqual(json.loads(fields.pop("Value")), metric["value"], metric["id"])
            self.assertEqual(fields, {k.capitalize(): metric[k] for k in
                                      ("class", "sample", "limits", "source", "version", "commit", "date", "machine")})

    def test_the_comparison_shows_its_interval_as_the_sentence_does(self):
        """Made-up sessions go through the analysis and ``data/continuity.json`` onto the page."""
        here = str(Path(__file__).parent)
        sys.path.insert(0, here)
        try:
            from test_continuity_analysis import bench_analysis, made, results
        finally:
            sys.path.remove(here)
        documents = runpy.run_path(str(BENCH / "evidence.py"))["documents"]
        old = self.page.splitlines()
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp) / "data"
            shutil.copytree(str(BENCH / "data"), str(data))
            documents.__globals__["DATA"] = data
            for cost, signs, said in ((0.7, "--", "needed less effort"), (1.5, "++", "needed more effort"), (1.0, "-+", "No difference in effort was shown")):
                metrics = list(results(made(cost=lambda condition, cost=cost: cost if condition == "v150" else 1.0, noise=0.3))[0].values())
                origin = {"source": "data/continuity.json", "data": "data/continuity.json", "commit": "x", "date": "x", "machine": "x"}
                (data / "continuity.json").write_text(json.dumps({"metrics": [{**m, **origin} for m in metrics]}), encoding="utf-8")
                page = documents()["EVIDENCE.md"]
                cells = next(line for line in page.splitlines() if line.startswith("| VER-01 |")).split(" | ")
                self.assertRegex(cells[4], r"^\%s\d+%% to \%s\d+%%$" % tuple(signs))
                self.assertIn(said, cells[2])
                self.assertIn("95% interval " + cells[4] + ", 24 blocks)", cells[2])
                self.assertIn(bench_analysis.CHANGED, page)
                rows = {line for line in old if re.match(r"\| [A-Z]+-\d+ \|", line)}
                self.assertTrue(rows and rows <= set(page.splitlines()))  # the other rows are as before

    def test_every_metric_is_complete_and_its_data_is_here(self):
        for metric in self.data["metrics"]:
            for key in ("sentence", "sample", "limits", "source", "version", "commit", "date", "machine", "class"):
                self.assertTrue(metric[key], (metric["id"], key))
            for name in re.findall(r"data/[\w.-]+\.json", metric["source"]):
                self.assertTrue((BENCH / name).is_file(), name)

    def test_the_exact_figures_claim_no_more_than_was_measured(self):
        """The claims for the website are few, hold their limit, and the two sentences about agents stand on both pages."""
        figures = json.loads((BENCH / "data/exact.json").read_text(encoding="utf-8"))
        recorded = json.loads((BENCH / "continuity/scenarios/scenarios.json").read_text(encoding="utf-8"))["conditions"]
        self.assertEqual(figures["versions"]["1.3.0"], recorded["v130"])
        self.assertEqual(set(figures["versions"]), {"1.3.0", "1.4.0", "plain notes", "earlier development state, never released"})
        claims = [m for m in self.data["metrics"] if m["id"].startswith("EXA-")]
        self.assertTrue(0 < len(claims) <= 8)
        exact = (BENCH / "EXACT.md").read_text(encoding="utf-8")
        for claim in claims:
            self.assertEqual(claim["class"], "measured")
            self.assertIn("| %s | %s | %s |" % (claim["sentence"], claim["sample"], claim["claim_limit"]), self.page)
            self.assertIn("is not shown to make an agent faster or better", claim["limits"])
            self.assertIn(figures["versions"]["1.4.0"]["commit"], claim["commit"])
            self.assertNotRegex(claim["sentence"], r"(?i)\b(better|faster|saves?|proven|equal)\b")
        for page in (self.page, exact, json.dumps(self.data)):  # one meaning of 1.4.0, and nothing of the state that was never released
            self.assertNotRegex(page, r"1\.5\.0|45cb984|never released|\bv1[345]0\b")
        for page in (self.page, exact):
            self.assertIn("Fewer calls or shorter output is not shown to make an agent faster or better.", page)
            self.assertIn("A comparison with real agents was prepared and not run.", page)
            self.assertIn("1.4.0, commit `%s`" % figures["versions"]["1.4.0"]["commit"][:7], page)
        self.assertIn("**not run, decision of 2027-01-01.**", (BENCH / "continuity/PROTOCOL.md").read_text(encoding="utf-8"))

    def test_every_condition_reads_what_the_task_names_and_the_default_instructions_are_counted(self):
        figures = json.loads((BENCH / "data/exact.json").read_text(encoding="utf-8"))
        for situation, versions in figures["take_over"].items():
            for version, got in versions.items():
                listed = got["as_instructed"]["list"]
                folder = "docs" if "notes" in version else "wiki/docs"
                self.assertEqual([c["call"] for c in listed if c["call"] in ("read src/widget.py", "read %s/focus-note.md" % folder)],
                                 ["read %s/focus-note.md" % folder, "read src/widget.py"], (situation, version))
                first = [c for c in listed if re.search(r"HANDOVER|scratchpad|lliki context", c["call"])]
                self.assertEqual(bool(first), situation != "review-finished-task" and not (situation in ("linked-worktree", "clone-other-machine") and version in ("1.3.0", "earlier development state, never released")))
                size = figures["instruction_files"][version]
                self.assertEqual(got["as_instructed"]["bytes_with_agents_md"] - got["as_instructed"]["bytes"], size["AGENTS.md"])
                self.assertEqual(got["as_instructed"]["bytes_with_claude_md"] - got["as_instructed"]["bytes"], size.get("CLAUDE.md", size["AGENTS.md"]))
        nine = next(r for r in figures["scenarios"]["scenarios"] if r["id"] == 9)["facts"]["1.4.0"]
        self.assertEqual(nine["a skipped check"], "later step of the instructions")  # the view does not say which check

    def test_every_place_where_the_new_version_is_not_better_is_named(self):
        """Read from the printed main table, not from the code that writes the list."""
        for name in ("EVIDENCE.md", "EXACT.md"):
            page = (BENCH / name).read_text(encoding="utf-8")
            listed = {line[2:].partition(": ")[0]: line for line in page.partition("Where 1.4.0 is not better")[2].partition("\n#")[0].splitlines() if line.startswith("- ")}
            table, worse = {}, 0
            for line in page.splitlines():
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) == 13 and cells[2].isdigit():
                    table.setdefault(cells[0], {})[cells[1]] = [int(cells[i].split()[0].replace(",", "")) if cells[i] != "-" else None for i in (2, 3, 5, 6, 7, 9, 10, 11, 12)]
            self.assertEqual(len(table), 6)
            titles = ("Calls, as instructed", "Bytes, as instructed", "Bytes with AGENTS.md", "Bytes with CLAUDE.md", "Facts shown, as instructed",
                      "Calls, shortest way", "Bytes, shortest way", "Facts shown, shortest way", "Time of lliki's own commands")
            for situation, versions in table.items():
                for at, title in enumerate(titles):
                    for version, numbers in versions.items():
                        mine, theirs = versions["1.4.0"][at], numbers[at]
                        if version == "1.4.0" or theirs is None or (mine > theirs if title.startswith("Facts") else mine < theirs):
                            continue
                        worse += mine != theirs
                        part = next((p for p in listed[title].split("; ") if "than %s in" % version in p and "**worse**" in p), "") if mine != theirs else listed[title]
                        said = part if mine != theirs or "all six situations" not in part else situation
                        self.assertIn(situation, said, (name, title, version))
            self.assertGreater(worse, 10)

    def test_a_draft_is_not_publishable(self):
        self.assertEqual(self.data["publishable"], self.data["status"] == "final")
        self.assertEqual("not for publication" in self.page, not self.data["publishable"])

    def test_the_measured_source_is_recorded(self):
        """A release with another ``src`` must be measured again; ``evidence.py check --ref COMMIT`` compares this hash."""
        self.assertRegex(json.loads((BENCH / "data/exact.json").read_text(encoding="utf-8"))["versions"]["1.4.0"]["src"], r"^[0-9a-f]{40}$")

    def test_the_exact_interval(self):
        exact = runpy.run_path(str(BENCH / "evidence.py"))["exact"]
        self.assertEqual(exact(5, 5), [0.478, 1.0])
        self.assertEqual(exact(0, 5), [0.0, 0.522])
        self.assertEqual(exact(8, 10), [0.444, 0.975])

    def test_nothing_private(self):
        private = re.compile(r"/home/|/Users/|[A-Za-z]:\\\\Users|\.ao/|[\w.+-]+@[\w-]+\.\w|"
                             r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-|\bbench-(?:scenario|cp)-|session_?id", re.I)
        for path in [BENCH / "evidence.json", BENCH / "EVIDENCE.md", BENCH / "EXACT.md", *sorted((BENCH / "data").glob("*.json"))]:
            self.assertIsNone(private.search(path.read_text(encoding="utf-8")), path.name)


if __name__ == "__main__":
    unittest.main()
