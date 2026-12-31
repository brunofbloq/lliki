"""P0 item 2: uniform compact JSON results, --pretty and structured errors."""
from __future__ import annotations

import argparse
import json
import runpy
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import build_parser
from lliki.core import config as cfg

try:
    from wp03_support import IsolatedHome, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, run, snapshot


def lines(text: str) -> list:
    return [line for line in text.strip().splitlines() if line]


class JsonFormatTests(IsolatedHome):
    def test_compact_by_default_and_pretty_indented(self):
        code, out, err = self.make("task", "list", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lines(out)), 1)
        data = json.loads(out)
        code, pretty, err = self.make("task", "list", "--json", "--pretty")
        self.assertEqual(code, 0, err)
        self.assertGreater(len(lines(pretty)), 1)
        self.assertIn('\n  "', pretty)
        self.assertEqual(json.loads(pretty), data)

    def test_every_json_parser_accepts_pretty(self):
        def walk(parser):
            options = {o for action in parser._actions for o in action.option_strings}
            if "--json" in options:
                self.assertIn("--pretty", options, parser.prog)
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    for child in action.choices.values():
                        walk(child)

        walk(build_parser())


class StructuredErrorTests(IsolatedHome):
    use_git = True

    def assert_error(self, payload, code):
        self.assertEqual(payload["code"], code)
        self.assertTrue(payload["message"])
        self.assertNotIn("Traceback", json.dumps(payload))

    def test_exception_json_has_code_message_hint_and_no_traceback(self):
        code, out, err = self.make("task", "show", "NOPE-999", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        payload = json.loads(err)
        self.assert_error(payload, "task-not-found")
        self.assertIn("task list", payload["hint"])
        # Human non-JSON errors are unchanged.
        code, out, err = self.make("task", "show", "NOPE-999")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("ERROR:"))

    def test_argparse_usage_error_is_json_when_json_requested(self):
        code, out, err = self.make("task", "show", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        payload = json.loads(err)
        self.assertEqual(payload["code"], "usage")
        self.assertIn("required", payload["message"])
        self.assertIn("--help", payload["hint"])

    def test_refused_transition_keeps_stdout_document_and_reports_stderr_error(self):
        code, out, err = self.make("tasks", "-n", "Refusal probe")
        self.assertEqual(code, 0, err)
        task_id = json.loads(self.make("task", "list", "--json")[1])["tasks"][0]["id"]
        self.assertEqual(self.make("task", "start", task_id)[0], 0)
        self.assertEqual(self.make("task", "complete", task_id)[0], 0)
        code, out, err = self.make("task", "start", task_id, "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"], "transition-not-allowed")
        payload = json.loads(err)
        self.assert_error(payload, "transition-not-allowed")

    def test_prompt_unknown_json_error(self):
        code, out, err = run("prompt", "show", "not-a-prompt", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assert_error(json.loads(err), "prompt-unknown")


class LearningJsonTests(IsolatedHome):
    def test_learning_sync_json_disabled_dry_run_and_sync(self):
        code, out, err = self.make("learning", "sync", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        payload = json.loads(err)
        self.assertEqual(payload["code"], "learning-not-configured")
        self.assertIn("shared_learning", payload["hint"])

        code, out, err = self.make("learning", "sync", "--dry-run", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {
            "ok": True, "dry_run": True, "changed": False, "changed_paths": [], "path": None, "warnings": [],
        })

        shared = Path(self._tmp.name) / "shared"
        shared.mkdir()
        cfg.set_value("shared_learning", {
            "directory": str(shared), "projects": {str(self.root.resolve()): "probe"},
        })
        code, out, err = self.make("learning", "sync", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertFalse(data["dry_run"])
        self.assertTrue(data["changed"])
        self.assertTrue(data["path"].endswith("probe.md"))
        self.assertEqual(data["changed_paths"], [data["path"]])
        self.assertEqual(data["warnings"], [])

        code, out, err = self.make("learning", "sync", "--json")
        self.assertEqual(code, 0, err)
        again = json.loads(out)
        self.assertFalse(again["changed"])
        self.assertEqual(again["changed_paths"], [])


class ConfigJsonTests(IsolatedHome):
    def test_config_commands_json(self):
        code, out, err = run("config", "path", "--json")
        self.assertEqual(code, 0, err)
        path = cfg.config_path()
        self.assertEqual(json.loads(out), {"ok": True, "path": str(path), "exists": False})

        code, out, err = run("config", "init", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {
            "ok": True, "path": str(path), "created": True, "changed_paths": [str(path)], "warnings": [],
        })

        code, out, err = run("config", "set", "tasks.prefix", "BUG", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual((data["ok"], data["key"], data["value"]), (True, "tasks.prefix", "BUG"))
        self.assertEqual(data["changed_paths"], [str(path)])

        code, out, err = run("config", "validate", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {
            "ok": True, "path": str(path), "exists": True, "errors": [], "warnings": [],
        })

        path.write_text(json.dumps({"schema_version": 2}), encoding="utf-8")
        code, out, err = run("config", "validate", "--json")
        self.assertEqual(code, 2)
        data = json.loads(out)
        self.assertFalse(data["ok"])
        self.assertTrue(data["errors"])
        self.assertEqual(json.loads(err)["code"], "config-invalid")


class NewJsonCoverageTests(IsolatedHome):
    use_git = True

    def test_init_dry_run_json(self):
        before = snapshot(self.root)
        code, out, err = self.make("init", "--dry-run", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertTrue(data["dry_run"])
        self.assertIn("changed_paths", data)
        self.assertEqual(snapshot(self.root), before)

    def test_templates_prompt_and_notes_json(self):
        code, out, err = self.make("templates", "path", "note", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["ok"])

        code, out, err = self.make("templates", "new", "note", "probe", "--json")
        self.assertEqual(code, 0, err)
        created = json.loads(out)
        self.assertEqual((created["ok"], created["type"], created["name"]), (True, "note", "probe"))
        self.assertTrue(Path(created["path"]).is_file())

        code, out, err = run("prompt", "list", "--json")
        self.assertEqual(code, 0, err)
        prompts = json.loads(out)
        self.assertTrue(prompts["ok"])
        self.assertTrue(prompts["prompts"])
        prompt_id = prompts["prompts"][0]["id"]
        code, out, err = run("prompt", "show", prompt_id, "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["id"], prompt_id)

        self.assertEqual(self.make("notes", "-n", "Probe note")[0], 0)
        code, out, err = self.make("notes", "show", "probe-note", "--json")
        self.assertEqual(code, 0, err)
        self.assertIn("Probe note", json.loads(out)["text"])
        body = Path(self._tmp.name) / "body.txt"
        body.write_text("more text\n", encoding="utf-8")
        code, out, err = self.make("notes", "append", "probe-note", "--file", str(body), "--json")
        self.assertEqual(code, 0, err)
        appended = json.loads(out)
        self.assertTrue(appended["ok"])
        self.assertEqual(appended["changed_paths"], [appended["path"]])
        self.assertIn("more text", (self.root / appended["path"]).read_text(encoding="utf-8"))

    def test_mutation_json_adds_ok_fields(self):
        code, out, err = self.make("notes", "new", "Mutation probe", "--json")
        self.assertEqual(code, 0, err)
        created = json.loads(out)
        self.assertTrue(created["ok"])
        self.assertIn("index_refreshed", created)
        code, out, err = self.make("append", created["path"], "appended", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["ok"])
        code, out, err = self.make("lessons", "new", "--title", "Probe", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["ok"])


if __name__ == "__main__":
    unittest.main()
