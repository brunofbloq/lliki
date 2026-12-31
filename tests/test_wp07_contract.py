"""LLIKI-074 / WP07 F06: lock the documented extension contract (EXTENSIONS.md).

Each stable command listed in EXTENSIONS.md section 6.2 is asserted here for its
documented top-level keys, ``schema_version`` and exit codes, so the document
and the code cannot drift apart. The standalone example integration is executed
too (lliki itself never runs it).
"""
from __future__ import annotations

import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
from lliki import EXTENSION_CONTRACT_VERSION, JSON_SCHEMA_VERSION

try:
    from wp03_support import IsolatedHome, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, run, snapshot

REPO = Path(lliki.__file__).resolve().parents[2]
SPEC = REPO / "EXTENSIONS.md"
EXAMPLE = REPO / "wiki" / "docs" / "examples" / "extension-integration" / "wiki_health_report.py"
SRC = Path(lliki.__file__).resolve().parents[1]


def keys_of(data):
    return set(data)


def j(out):
    return json.loads(out)


class SpecDocumentTests(unittest.TestCase):
    def setUp(self):
        self.text = SPEC.read_text(encoding="utf-8")

    def test_contract_version_in_spec_matches_code(self):
        self.assertIn("**Contract version: %s**" % EXTENSION_CONTRACT_VERSION, self.text)
        self.assertRegex(EXTENSION_CONTRACT_VERSION, r"^\d+\.\d+$")
        self.assertIsInstance(JSON_SCHEMA_VERSION, int)

    def test_contract_1_2_is_shown_everywhere(self):
        """DEC-076: 1.2 everywhere, not 1.1 (DEC-074)."""
        self.assertEqual(EXTENSION_CONTRACT_VERSION, "1.2")
        self.assertIn("extension contract 1.2 (lliki", self.text)
        for path in (SPEC, REPO / "wiki" / "docs" / "INTEGRATIONS.md"):
            text = path.read_text(encoding="utf-8")
            self.assertIn('"extension_contract": "1.2"', text, path.name)
            self.assertNotIn('"extension_contract": "1.1"', text, path.name)

    def test_relative_links_resolve(self):
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", self.text):
            if "://" in target:
                continue
            self.assertTrue((SPEC.parent / target).exists(), "broken link in EXTENSIONS.md: %s" % target)

    def test_every_documented_command_exists_in_the_cli(self):
        from lliki.cli import build_parser

        parser = build_parser()
        names = set()
        for action in parser._actions:
            if hasattr(action, "choices") and isinstance(action.choices, dict):
                names |= set(action.choices)
        for command in ("version", "search", "index", "doctor", "status", "check", "context", "task", "tasks", "doc", "sessions",
                        "config", "note", "exploratory", "append", "update", "integration"):
            self.assertIn(command, names)
            self.assertIn("lliki %s" % command if command not in ("tasks", "task") else "lliki task", self.text)

    def test_readme_and_changelog_point_to_spec(self):
        self.assertIn("EXTENSIONS.md", (REPO / "README.md").read_text(encoding="utf-8"))
        self.assertIn("EXTENSIONS.md", (REPO / "CHANGELOG.md").read_text(encoding="utf-8"))

    def test_cocoindex_is_optional_and_external(self):
        lowered = self.text.lower()
        self.assertIn("optional external", lowered)
        self.assertIn("no dependency on", lowered)
        # Core never references it.
        for path in (SRC / "lliki").rglob("*.py"):
            self.assertNotIn("cocoindex", path.read_text(encoding="utf-8").lower(), str(path))


class VersionContractTests(unittest.TestCase):
    def test_version_contract_json_and_text(self):
        code, out, err = run("version", "--contract", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assertEqual(keys_of(data), {"schema_version", "version", "extension_contract"})
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)
        self.assertEqual(data["extension_contract"], EXTENSION_CONTRACT_VERSION)
        self.assertEqual(data["version"], lliki.__version__)
        code, out, _ = run("version", "--contract")
        self.assertEqual(code, 0)
        self.assertIn("extension contract %s" % EXTENSION_CONTRACT_VERSION, out)

    def test_plain_version_unchanged(self):
        code, out, _ = run("version")
        self.assertEqual((code, out.strip()), (0, "lliki %s" % lliki.__version__))

    def test_config_show_json_is_versioned_and_keeps_old_keys(self):
        # config show takes no --root; use an isolated home like the other tests
        with tempfile.TemporaryDirectory() as home:
            old = os.environ.get("LLIKI_HOME")
            os.environ["LLIKI_HOME"] = home
            try:
                code, out, err = run("config", "show", "--json")
                plain_code, plain_out, _ = run("config", "show")
            finally:
                if old is None:
                    os.environ.pop("LLIKI_HOME", None)
                else:
                    os.environ["LLIKI_HOME"] = old
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assertTrue({"schema_version", "path", "exists", "config"} <= keys_of(data))
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)
        self.assertEqual(data["config"]["schema_version"], 1)
        self.assertTrue({"documents", "tasks", "sessions", "backups"} <= keys_of(data["config"]))
        # Without --json the effective config is printed as before (no wrapper).
        self.assertEqual(plain_code, 0)
        self.assertEqual(j(plain_out), data["config"])


class CliContractTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        code, _, err = self.make("tasks", "-n", "Contract probe task")
        self.assertEqual(code, 0, err)
        self.task_id = self.task_ids()[0]
        (self.root / "wiki" / "docs" / "extension-notes.md").write_text(
            "---\ntitle: \"Extension notes\"\ntype: docs\ntags: [integration]\n---\n\n# Extension notes\n\nIntegration surface.\n",
            encoding="utf-8",
        )
        code, _, err = self.make("index")
        self.assertEqual(code, 0, err)

    def task_ids(self):
        code, out, err = self.make("task", "list", "--json")
        self.assertEqual(code, 0, err)
        return [t["id"] for t in j(out)["tasks"]]

    def assert_versioned(self, data):
        self.assertEqual(data["schema_version"], JSON_SCHEMA_VERSION)

    # ----------------------------------------------------------- search
    def test_search_json_keys_and_exit_codes(self):
        code, out, err = self.make("search", "integration", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue(
            {"schema_version", "query", "filters", "total", "returned", "truncated", "results", "warnings"} <= keys_of(data)
        )
        self.assertTrue({"scope", "tag", "status", "revision_status", "include_private"} <= keys_of(data["filters"]))
        self.assertGreaterEqual(data["total"], 1)
        result = data["results"][0]
        self.assertTrue(
            {"path", "scope", "title", "type", "id", "status", "tags", "private", "score", "matched", "snippet",
             "revision", "warnings"} <= keys_of(result)
        )
        self.assertTrue({"status", "reason", "last_reviewed", "updated"} <= keys_of(result["revision"]))
        code, out, _ = self.make("search", "zzqqxx-no-match", "--json")
        self.assertEqual(code, 0)  # no matches is still success
        self.assertEqual(j(out)["results"], [])
        code, out, err = self.make("search", "--json")
        self.assertEqual(code, 2)  # usage error: no JSON on stdout, structured error JSON on stderr
        self.assertEqual(out, "")
        error = j(err)
        self.assertEqual(set(error), {"code", "message", "hint"})
        self.assertEqual(error["code"], "invalid-input")
        self.assertIn("Give a query", error["message"])

    # ------------------------------------------------------ index --check
    def test_index_check_json_and_exit_codes(self):
        code, out, err = self.make("index", "--check", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue(
            {"schema_version", "ok", "created", "refreshed", "unchanged", "stale", "broken_links", "skipped",
             "warnings"} <= keys_of(data)
        )
        self.assertTrue(data["ok"])
        (self.root / "wiki" / "docs" / "late-addition.md").write_text("# Late\n", encoding="utf-8")
        before = snapshot(self.root / "wiki")
        code, out, _ = self.make("index", "--check", "--json")
        self.assertEqual(code, 1)  # stale index: definite negative, exit 1
        data = j(out)
        self.assertFalse(data["ok"])
        self.assertIn("wiki/docs/docs-index.md", data["stale"])
        self.assertEqual(snapshot(self.root / "wiki"), before, "index --check must be read-only")

    # ------------------------------------------------------------ status
    def test_status_json_keys_and_exit_codes(self):
        code, out, err = self.make("status", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue({"schema_version", "root", "ok", "doctor", "index", "short_status"} <= keys_of(data))
        self.assertIsInstance(data["short_status"], list)
        self.assertTrue(all(isinstance(line, str) for line in data["short_status"]))
        self.assertTrue({"ok", "issues", "summary"} <= keys_of(data["doctor"]))
        self.assertTrue({"ok", "created", "refreshed", "unchanged", "stale", "broken_links", "skipped",
                         "warnings", "hints"} <= keys_of(data["index"]))
        self.assertTrue(data["ok"])
        self.assertEqual(self.make("check", "--json"), (code, out, err))  # the older name is the same command
        (self.root / "wiki" / "docs" / "late-status.md").write_text("# Late\n", encoding="utf-8")
        code, out, _ = self.make("status", "--json")
        self.assertEqual(code, 1)  # index only: a definite negative
        self.assertIn("wiki/docs/docs-index.md", j(out)["index"]["stale"])

    # ------------------------------------------------------------ doctor
    def test_doctor_json_and_exit_codes(self):
        code, out, err = self.make("doctor", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue({"schema_version", "root", "ok", "issues", "summary", "inspection"} <= keys_of(data))
        self.assertTrue(data["ok"])
        self.assertEqual(keys_of(data["summary"]), {"errors", "warnings"})
        for issue in data["issues"]:
            self.assertTrue({"severity", "code", "path"} <= keys_of(issue))
            self.assertIn(issue["severity"], ("error", "warning"))
        self.assertTrue({"locations", "signals"} <= keys_of(data["inspection"]))
        self.assertGreater(data["summary"]["warnings"], 0)  # fresh init: needs-context
        code, out, _ = self.make("doctor", "--json", "--strict")
        self.assertEqual(code, 2)  # warnings fail under --strict, JSON is still printed
        strict = j(out)
        self.assertFalse(strict["ok"])
        self.assertTrue(strict["strict"])
        code, out, _ = self.make("doc", "stale", "wiki/docs/extension-notes.md", "--reason", "contract test", "--json")
        self.assertEqual(code, 0)
        code, out, _ = self.make("doctor", "--stale", "--json")
        stale = j(out)["stale"]
        self.assertEqual(keys_of(stale), {"count", "documents"})
        self.assertEqual(stale["count"], 1)

    # ----------------------------------------------------------- context
    def test_context_routing_and_export_json(self):
        code, out, err = self.make("context", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assertNotIn("schema_version", data)  # the routing view stays unversioned (DEC-076)
        self.assertTrue(
            {"mode", "entry", "scratchpad", "active_task", "decisions", "lessons", "collections",
             "tasks", "docs", "exploratory", "notes"} <= keys_of(data)
        )
        code, out, err = self.make("context", "--task", self.task_id, "--format", "json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue(
            {"schema_version", "task", "options", "budget", "items", "references", "omitted", "warnings"} <= keys_of(data)
        )
        self.assertTrue({"id", "title", "status", "path", "selected_by"} <= keys_of(data["task"]))
        self.assertTrue({"max_tokens", "estimated_tokens", "approximation", "truncated"} <= keys_of(data["budget"]))
        item = data["items"][0]
        self.assertEqual(item["kind"], "task")
        self.assertTrue(
            {"kind", "path", "title", "id", "selection", "score", "revision", "warnings", "truncated", "tokens",
             "content"} <= keys_of(item)
        )
        again = self.make("context", "--task", self.task_id, "--format", "json")[1]
        self.assertEqual(again, out, "context export must be deterministic")
        code, out, err = self.make("context", "--task", "NOPE-999", "--format", "json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    # ------------------------------------------------------------- tasks
    def test_task_list_show_and_transition_json(self):
        code, out, err = self.make("task", "list", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue({"schema_version", "filter", "count", "tasks"} <= keys_of(data))
        task = data["tasks"][0]
        self.assertTrue(
            {"id", "title", "status", "status_raw", "priority", "path", "private", "updated", "reason",
             "active"} <= keys_of(task)
        )
        code, out, err = self.make("task", "show", self.task_id, "--json")
        self.assertEqual(code, 0, err)
        shown = j(out)
        self.assert_versioned(shown)
        self.assertTrue(keys_of(task) <= keys_of(shown))
        self.assertTrue({"allowed", "handover_available", "evidence"} <= keys_of(shown))
        self.assertEqual(keys_of(shown["evidence"]), {"shared", "private", "missing"})
        self.assertEqual(self.make("task", "show", "NOPE-999", "--json")[0], 2)

        code, out, err = self.make("task", "start", self.task_id, "--json")
        self.assertEqual(code, 0, err)
        move = j(out)
        self.assert_versioned(move)
        self.assertTrue(
            {"schema_version", "ok", "command", "task", "from", "to", "changed", "idempotent", "reason", "scratchpad",
             "handover", "index", "dry_run", "warnings", "validation_checked"} <= keys_of(move)
        )
        self.assertEqual((move["ok"], move["from"], move["to"]), (True, "planned", "active"))
        code, out, _ = self.make("task", "start", self.task_id, "--json")
        self.assertEqual(code, 0)  # equivalent repeat is an idempotent success
        self.assertTrue(j(out)["idempotent"])
        code, out, _ = self.make("task", "complete", self.task_id, "--json")
        self.assertEqual(code, 0)
        code, out, _ = self.make("task", "start", self.task_id, "--json")
        self.assertEqual(code, 1)  # refused: start needs a planned task; nothing changes
        refusal = j(out)
        self.assertFalse(refusal["ok"])
        self.assertEqual(refusal["error"], "transition-not-allowed")
        self.assertIn("error_message", refusal)

    def test_task_evidence_exit_codes(self):
        (self.root / "wiki" / "raw").mkdir(exist_ok=True)
        evidence = self.root / "wiki" / "raw" / "result.log"
        evidence.write_text("ok\n", encoding="utf-8")
        code, out, err = self.make("task", "evidence", "add", self.task_id, "wiki/raw/result.log", "--json")
        self.assertEqual(code, 0, err)
        code, out, err = self.make("task", "evidence", "list", self.task_id, "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue({"ok", "command", "task", "references", "counts", "warnings"} <= keys_of(data))
        self.assertEqual(keys_of(data["counts"]), {"total", "shared", "private", "missing"})
        evidence.unlink()
        code, _, _ = self.make("task", "evidence", "list", self.task_id, "--check", "--json")
        self.assertEqual(code, 1)  # a referenced file is missing

    # ----------------------------------------------------------- sessions
    def test_sessions_import_dry_run_json(self):
        source = self.root / "session.jsonl"
        source.write_text('{"x": 1}\n', encoding="utf-8")
        before = snapshot(self.root)
        code, out, err = self.make("sessions", "import", "--source", str(source), "--dry-run", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue(
            {"schema_version", "agent", "destination", "dry_run", "exclude", "summary", "files", "skipped",
             "warnings"} <= keys_of(data)
        )
        self.assertTrue(data["dry_run"])
        self.assertEqual(data["summary"]["would-copy"], 1)
        self.assertEqual(snapshot(self.root), before, "dry run must create nothing")
        # Real import, then a conflicting destination file: exit 1, never overwritten.
        self.assertEqual(self.make("sessions", "import", "--source", str(source), "--json")[0], 0)
        destination = self.root / "wiki" / "raw" / "sessions" / "manual" / "session.jsonl"
        destination.write_text("changed\n", encoding="utf-8")
        code, out, _ = self.make("sessions", "import", "--source", str(source), "--json")
        self.assertEqual(code, 1)
        self.assertEqual(j(out)["summary"]["conflict"], 1)
        self.assertEqual(destination.read_text(encoding="utf-8"), "changed\n")
        self.assertEqual(self.make("sessions", "import", "--json")[0], 2)

    # ------------------------------------------------------- read-only
    def test_read_only_commands_do_not_modify_the_repository(self):
        before = snapshot(self.root / "wiki"), (self.root / "AGENTS.md").read_bytes()
        for argv in (
            ("search", "task", "--json"),
            ("index", "--check", "--json"),
            ("doctor", "--json"),
            ("context", "--json"),
            ("context", "--task", self.task_id, "--format", "json"),
            ("task", "list", "--json"),
            ("task", "show", self.task_id, "--json"),
            ("task", "evidence", "list", self.task_id, "--json"),
        ):
            self.make(*argv)
        after = snapshot(self.root / "wiki"), (self.root / "AGENTS.md").read_bytes()
        self.assertEqual(before, after)

    # -------------------------------------------------- safe write paths
    def test_documented_write_interfaces_preserve_content(self):
        doc = self.root / "wiki" / "docs" / "extension-notes.md"
        original = doc.read_text(encoding="utf-8")
        code, out, err = self.make("doc", "stale", "wiki/docs/extension-notes.md", "--reason", "why", "--json")
        self.assertEqual(code, 0, err)
        data = j(out)
        self.assert_versioned(data)
        self.assertTrue(
            {"schema_version", "path", "state", "changed", "dry_run", "had_front_matter", "previous", "revision",
             "index"} <= keys_of(data)
        )
        marked = doc.read_text(encoding="utf-8")
        self.assertIn("revision_status: stale", marked)
        self.assertIn("# Extension notes\n\nIntegration surface.\n", marked)
        code, out, _ = self.make("doc", "stale", "wiki/docs/extension-notes.md", "--reason", "why", "--json")
        self.assertEqual((code, j(out)["changed"]), (0, False))  # idempotent
        self.assertNotEqual(original, marked)
        entry = "## DEC-900: Contract probe\n\n- **Decision:** probe.\n"
        before = (self.root / "wiki" / "decisions.md").read_text(encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "lliki", "append", "decision", "--root", str(self.root)],
            input=entry, capture_output=True, text=True, encoding="utf-8",
            env=dict(os.environ, PYTHONPATH=str(SRC), PYTHONUTF8="1"),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = (self.root / "wiki" / "decisions.md").read_text(encoding="utf-8")
        self.assertTrue(after.startswith(before.rstrip()))
        self.assertIn("## DEC-900: Contract probe", after)


class ExampleIntegrationTests(IsolatedHome):
    """The standalone example only uses documented surfaces and isolates failures."""

    use_git = True

    def launch(self, *extra, lliki_cmd=None, cwd=None):
        cmd = lliki_cmd or '"%s" -m lliki' % Path(sys.executable).as_posix()
        env = dict(os.environ, PYTHONPATH=str(SRC), PYTHONUTF8="1", LLIKI_CMD=cmd, LLIKI_HOME=str(self.home))
        return subprocess.run(
            [sys.executable, "-I", str(EXAMPLE), "--root", str(self.root), *extra],
            capture_output=True, text=True, encoding="utf-8", env=env, cwd=cwd, timeout=180,
        )

    def test_example_does_not_import_lliki(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s*(import|from)\s+lliki\b")
        self.assertNotIn(".git/lliki", text)

    def test_healthy_repository_exits_zero(self):
        proc = self.launch()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("# Wiki health report", proc.stdout)
        self.assertIn("Extension contract: %s" % EXTENSION_CONTRACT_VERSION, proc.stdout)
        self.assertNotIn("Unavailable", proc.stdout)

    def test_write_paths_use_lliki_commands_and_report_findings(self):
        code, _, err = self.make("tasks", "-n", "Example task")
        self.assertEqual(code, 0, err)
        before_docs = (self.root / "wiki" / "docs" / "project-overview.md").read_text(encoding="utf-8")
        proc = self.launch("--write-note", "--mark-stale", "wiki/docs/project-overview.md", "--reason", "example")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)  # a stale document is a finding
        self.assertIn("marked stale: wiki/docs/project-overview.md", proc.stdout)
        self.assertIn("wiki/docs/project-overview.md (stale)", proc.stdout)
        after_docs = (self.root / "wiki" / "docs" / "project-overview.md").read_text(encoding="utf-8")
        self.assertIn("revision_status: stale", after_docs)
        self.assertIn(before_docs.strip().splitlines()[-1], after_docs)
        notes = [p for p in (self.root / "wiki" / "notes").glob("*health-report*.md")]
        self.assertEqual(len(notes), 1)
        self.assertIn("private: true", notes[0].read_text(encoding="utf-8"))

    def test_missing_lliki_is_isolated(self):
        proc = self.launch(lliki_cmd="definitely-not-a-lliki-command")
        self.assertEqual(proc.returncode, 3)
        self.assertIn("unavailable", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_unsupported_contract_and_broken_json_are_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "fake_lliki.py"
            fake.write_text(
                "import json, sys\n"
                "args = sys.argv[1:]\n"
                "if args[:1] == ['version']:\n"
                "    print(json.dumps({'schema_version': 1, 'extension_contract': sys_contract}))\n"
                "else:\n"
                "    print('not json')\n",
                encoding="utf-8",
            )
            # A newer MAJOR and the unpublished 0.9 release candidate are both refused.
            for contract in ("2.0", "0.9"):
                other = Path(tmp) / ("contract-%s.py" % contract)
                other.write_text(fake.read_text(encoding="utf-8").replace("sys_contract", "'%s'" % contract), encoding="utf-8")
                proc = self.launch(lliki_cmd='"%s" "%s"' % (Path(sys.executable).as_posix(), other.as_posix()))
                self.assertEqual(proc.returncode, 3, contract)
                self.assertIn("unsupported extension contract %s" % contract, proc.stderr)
            # Supported contract, but every other command misbehaves: report, never crash.
            ok = Path(tmp) / "ok.py"
            ok.write_text(fake.read_text(encoding="utf-8").replace("sys_contract", "'1.0'"), encoding="utf-8")
            proc = self.launch(lliki_cmd='"%s" "%s"' % (Path(sys.executable).as_posix(), ok.as_posix()))
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("## Unavailable", proc.stdout)
            self.assertIn("printed no JSON document", proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
