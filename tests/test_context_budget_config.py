"""P1 item 8: configurable default context budget (config, env and CLI precedence)."""
from __future__ import annotations

import json
import os
import runpy
import unittest
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import config as cfg
from lliki.core import contextexport

try:
    from wp03_support import IsolatedHome, run
except ImportError:
    from tests.wp03_support import IsolatedHome, run

TASK = """---
id: TASK-001
type: task
title: "Budget test"
status: active
priority: normal
created: "2026-01-01"
updated: "2026-01-01"
tags: ["budget"]
---

# Goal

Read [[docs/big-doc]].
"""

BIG = "word " * 6000  # ~30k chars -> ~7500 estimated tokens, above the default 6000


def doc(title, body):
    return f'---\ntitle: "{title}"\ntype: docs\ntags: []\n---\n\n# {title}\n\n{body}\n'


class ContextBudgetConfigTests(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        wiki = self.root / "wiki"
        (wiki / "tasks" / "TASK-001-budget-test.md").write_text(TASK, encoding="utf-8")
        (wiki / "docs" / "big-doc.md").write_text(doc("Big doc", BIG), encoding="utf-8")

    def export(self, *extra):
        code, out, err = self.make("context", "--task", "TASK-001", "--format", "json", *extra)
        return code, out, err

    def export_data(self, *extra):
        code, out, err = self.export(*extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    # -------------------------------------------------------------- config
    def test_config_defaults_show_validate_and_set(self):
        self.assertEqual(cfg.defaults()["context"]["max_tokens"], 6000)
        self.assertEqual(cfg.DEFAULTS["context"]["max_tokens"], contextexport.DEFAULT_MAX_TOKENS)
        code, out, err = run("config", "show", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["config"]["context"], {"max_tokens": 6000})
        self.assertEqual(run("config", "validate")[0], 0)

        self.assertEqual(run("config", "set", "context.max_tokens", "0")[0], 0)
        self.assertEqual(cfg.load_config()["context"]["max_tokens"], 0)
        self.assertEqual(run("config", "set", "context.max_tokens", "2500")[0], 0)
        self.assertEqual(cfg.load_config()["context"]["max_tokens"], 2500)
        self.assertEqual(run("config", "validate")[0], 0)
        code, out, _ = run("config", "show", "--json")
        self.assertEqual(json.loads(out)["config"]["context"]["max_tokens"], 2500)
        # unknown context keys are refused by set and warned by validate
        self.assertEqual(run("config", "set", "context.bogus", "1")[0], 2)
        errors, warnings = cfg.validate_config({"context": {"max_tokens": 0, "extra": 1}})
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)

    def test_config_rejects_invalid_max_tokens_values(self):
        for bad in (-1, "6000", 1.5, True, False, None, "abc"):
            errors, _ = cfg.validate_config({"context": {"max_tokens": bad}})
            self.assertTrue(errors, bad)
            self.assertIn("context.max_tokens", errors[0])
        errors, _ = cfg.validate_config({"context": "nope"})
        self.assertTrue(errors)
        self.assertIn("context must be an object", errors[0])

        for text in ("-1", "abc", "1.5", "true"):
            code, _, err = run("config", "set", "context.max_tokens", text)
            self.assertEqual(code, 2, text)
            self.assertIn("context.max_tokens", err)
        self.assertFalse((self.home / "config.json").exists())

    def test_invalid_config_fails_export_but_not_routing_view(self):
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "config.json").write_text(
            json.dumps({"schema_version": 1, "context": {"max_tokens": -5}}), encoding="utf-8")
        code, out, err = self.export()
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("context.max_tokens", err)
        code, out, _ = run("config", "validate")
        self.assertEqual(code, 2)
        self.assertIn("context.max_tokens", out)
        code, out, err = self.make("context", "--json")
        self.assertEqual(code, 0, err)
        self.assertIn("mode", json.loads(out))

    # -------------------------------------------------------------- budget
    def test_export_default_budget_is_6000_when_unset(self):
        data = self.export_data()
        self.assertEqual(data["budget"]["max_tokens"], 6000)
        self.assertEqual(data["options"]["max_tokens"], 6000)
        self.assertTrue(data["budget"]["truncated"] or any(
            o["reason"] == "token-budget" for o in data["omitted"]))

    def test_config_value_sets_default_budget_and_zero_is_unlimited(self):
        self.assertEqual(run("config", "set", "context.max_tokens", "1200")[0], 0)
        data = self.export_data()
        self.assertEqual(data["budget"]["max_tokens"], 1200)
        self.assertLessEqual(data["budget"]["estimated_tokens"], 1200)

        self.assertEqual(run("config", "set", "context.max_tokens", "0")[0], 0)
        data = self.export_data()
        self.assertEqual(data["budget"]["max_tokens"], 0)
        self.assertFalse(data["budget"]["truncated"])
        self.assertFalse(any(o["reason"] == "token-budget" for o in data["omitted"]))
        big = [i for i in data["items"] if i["path"] == "wiki/docs/big-doc.md"]
        self.assertEqual(len(big), 1)
        self.assertFalse(big[0]["truncated"])
        self.assertIn("word word", big[0]["content"])
        code, out, err = self.make("context", "--task", "TASK-001")
        self.assertEqual(code, 0, err)
        self.assertIn("of unlimited estimated tokens", out)

    def test_env_override_and_cli_precedence(self):
        self.assertEqual(run("config", "set", "context.max_tokens", "1234")[0], 0)
        self.assertEqual(self.export_data()["budget"]["max_tokens"], 1234)

        with mock.patch.dict(os.environ, {"LLIKI_CONTEXT_MAX_TOKENS": "2500"}):
            self.assertEqual(self.export_data()["budget"]["max_tokens"], 2500)
            self.assertEqual(self.export_data("--max-tokens", "900")["budget"]["max_tokens"], 900)
            self.assertEqual(self.export_data("--max-tokens", "0")["budget"]["max_tokens"], 0)

        with mock.patch.dict(os.environ, {"LLIKI_CONTEXT_MAX_TOKENS": "0"}):
            data = self.export_data()
            self.assertEqual(data["budget"]["max_tokens"], 0)
            self.assertFalse(data["budget"]["truncated"])

        # an empty environment value behaves as unset
        with mock.patch.dict(os.environ, {"LLIKI_CONTEXT_MAX_TOKENS": ""}):
            self.assertEqual(self.export_data()["budget"]["max_tokens"], 1234)

    def test_invalid_env_values_error_clearly_but_cli_still_wins(self):
        for bad in ("-1", "abc", "1.5", "1_000", "+5", "6000x"):
            with mock.patch.dict(os.environ, {"LLIKI_CONTEXT_MAX_TOKENS": bad}):
                code, out, err = self.export()
                self.assertEqual(code, 2, bad)
                self.assertEqual(out, "")
                self.assertIn("LLIKI_CONTEXT_MAX_TOKENS", err)
                self.assertIn("non-negative integer", err)
                code, out, err = self.export("--max-tokens", "800")
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["budget"]["max_tokens"], 800)

    def test_resolve_max_tokens_unit_precedence(self):
        self.assertEqual(contextexport.resolve_max_tokens(321, {"LLIKI_CONTEXT_MAX_TOKENS": "2500"}), 321)
        self.assertEqual(contextexport.resolve_max_tokens(None, {"LLIKI_CONTEXT_MAX_TOKENS": "2500"}), 2500)
        self.assertEqual(contextexport.resolve_max_tokens(None, {"LLIKI_CONTEXT_MAX_TOKENS": "0"}), 0)
        self.assertEqual(contextexport.resolve_max_tokens(None, {}), 6000)
        with self.assertRaises(contextexport.ContextError) as caught:
            contextexport.resolve_max_tokens(None, {"LLIKI_CONTEXT_MAX_TOKENS": "-1"})
        self.assertIn("LLIKI_CONTEXT_MAX_TOKENS", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
