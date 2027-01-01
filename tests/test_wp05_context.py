"""LLIKI-073 / WP05 F10: portable context export (also closes the LLIKI-072 revision-state criterion)."""
from __future__ import annotations

import json
import runpy
import unittest
from unittest import mock
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import contextexport

try:
    from wp03_support import IsolatedHome, run
except ImportError:
    from tests.wp03_support import IsolatedHome, run

TASK = """---
id: TASK-001
type: task
title: "Gateway authentication hardening"
status: active
priority: normal
created: "2026-01-01"
updated: "2026-01-01"
tags: ["security"]
---

# Goal

Harden gateway authentication. See [[docs/auth-design]], [[docs/old-auth]],
[[docs/review-auth]] and [[docs/plain-auth]]; also [[docs/secret-plan]] and
`src/app.py`. Applies DEC-002.

# Acceptance Criteria

- Tokens expire.
"""


def doc(title, body, *, revision=None, private=False, tags=""):
    lines = ["---", f'title: "{title}"', "type: docs", f"tags: [{tags}]"]
    if revision:
        lines.append(f"revision_status: {revision}")
    if private:
        lines.append("private: true")
    lines += ["---", "", f"# {title}", "", body, ""]
    return "\n".join(lines)


class ContextBase(IsolatedHome):
    use_git = True

    def setUp(self):
        super().setUp()
        w = self.root / "wiki"
        (w / "tasks" / "TASK-001-gateway-authentication-hardening.md").write_text(TASK, encoding="utf-8")
        (w / "docs" / "auth-design.md").write_text(doc("Auth design", "CURRENT-MARKER current authentication design.", revision="current"), encoding="utf-8")
        (w / "docs" / "old-auth.md").write_text(doc("Old auth", "STALE-MARKER outdated authentication.", revision="stale"), encoding="utf-8")
        (w / "docs" / "review-auth.md").write_text(doc("Review auth", "REVIEW-MARKER authentication to verify.", revision="revision-needed"), encoding="utf-8")
        (w / "docs" / "plain-auth.md").write_text(doc("Plain auth", "PLAIN-MARKER authentication without revision data."), encoding="utf-8")
        (w / "docs" / "secret-plan.md").write_text(doc("Secret plan", "SECRET-MARKER authentication internals.", private=True), encoding="utf-8")
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src" / "app.py").write_text("print('x')\n", encoding="utf-8")
        with (w / "decisions.md").open("a", encoding="utf-8") as handle:
            handle.write("\n## DEC-002: Short-lived tokens\n\n- **Decision:** DECISION-MARKER tokens expire quickly.\n")

    def export(self, *extra, fmt="json"):
        code, out, err = self.make("context", "--format", fmt, "--task", "TASK-001", "--max-tokens", "0", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out) if fmt == "json" else out

    @staticmethod
    def paths(data):
        return {item["path"] for item in data["items"]}

    @staticmethod
    def metadata_text(data):
        """Everything except the task's own text (which the author wrote)."""
        clean = json.loads(json.dumps(data))
        for item in clean["items"]:
            if item["kind"] == "task":
                item["content"] = ""
        return json.dumps(clean)


class ContextSelectionTests(ContextBase):
    def test_deterministic_and_agent_independent(self):
        first = self.make("context", "--task", "TASK-001", "--format", "json")
        second = self.make("context", "--task", "task-001", "--format", "json")
        self.assertEqual(first[0], 0)
        self.assertEqual(first[1], second[1])
        md1 = self.make("context", "--task", "TASK-001")[1]
        md2 = self.make("context", "--task", "TASK-001")[1]
        self.assertEqual(md1, md2)
        self.assertNotIn("20", md1.split("\n")[0])  # no timestamps in the output

    def test_json_shape_is_stable(self):
        data = self.export()
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(set(data), {"schema_version", "task", "options", "budget", "items", "references", "omitted", "warnings"})
        self.assertEqual(data["task"]["id"], "TASK-001")
        self.assertEqual(data["task"]["selected_by"], "explicit")
        item = data["items"][0]
        self.assertEqual(item["kind"], "task")
        self.assertEqual(set(item), {"kind", "path", "title", "id", "selection", "score", "revision", "warnings",
                                     "truncated", "tokens", "content", "status"})
        self.assertEqual(set(data["budget"]), {"max_tokens", "estimated_tokens", "approximation", "truncated"})

    def test_revision_state_policy(self):
        data = self.export()
        by_path = {item["path"]: item for item in data["items"]}
        self.assertIn("wiki/docs/auth-design.md", by_path)  # current: eligible, no warning
        self.assertEqual(by_path["wiki/docs/auth-design.md"]["warnings"], [])
        self.assertIn("wiki/docs/plain-auth.md", by_path)  # unspecified: eligible
        self.assertEqual(by_path["wiki/docs/plain-auth.md"]["revision"]["status"], "unspecified")
        review = by_path["wiki/docs/review-auth.md"]  # revision-needed: included with warning
        self.assertTrue(review["warnings"])
        self.assertIn("revision needed", review["warnings"][0])
        self.assertNotIn("wiki/docs/old-auth.md", by_path)  # stale: excluded automatically
        stale = [o for o in data["omitted"] if o["path"] == "wiki/docs/old-auth.md"]
        self.assertEqual(stale[0]["reason"], "stale")
        text = self.export(fmt="markdown")
        self.assertNotIn("STALE-MARKER", text)
        self.assertIn("REVIEW-MARKER", text)
        self.assertIn("WARNING: revision needed", text)

    def test_explicit_stale_request_included_with_warning(self):
        for extra in (("--include", "wiki/docs/old-auth.md"), ("--include", "wiki\\docs\\old-auth.md"),
                      ("--include", "docs/old-auth.md"), ("--include-stale",)):
            data = self.export(*extra)
            by_path = {item["path"]: item for item in data["items"]}
            self.assertIn("wiki/docs/old-auth.md", by_path, extra)
            self.assertIn("stale knowledge", by_path["wiki/docs/old-auth.md"]["warnings"][0])
            self.assertEqual(by_path["wiki/docs/old-auth.md"]["revision"]["status"], "stale")
            self.assertFalse([o for o in data["omitted"] if o["path"] == "wiki/docs/old-auth.md"])

    def test_dedupe_merges_selection_reasons(self):
        data = self.export("--include", "docs/auth-design.md")
        matches = [i for i in data["items"] if i["path"] == "wiki/docs/auth-design.md"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(set(matches[0]["selection"]), {"explicit", "linked"})
        self.assertEqual(len({(i["path"], i["id"]) for i in data["items"]}), len(data["items"]))

    def test_linked_decision_and_referenced_files(self):
        data = self.export()
        entries = [i for i in data["items"] if i["kind"] == "decision"]
        self.assertTrue(any(i["id"] == "DEC-002" and i["selection"] == ["linked"] for i in entries))
        self.assertIn("DECISION-MARKER", [i for i in entries if i["id"] == "DEC-002"][0]["content"])
        self.assertIn("src/app.py", data["references"]["files"])

    def test_provenance_paths_everywhere(self):
        for item in self.export()["items"]:
            self.assertTrue(item["path"])
        self.assertIn("Source: `wiki/docs/auth-design.md`", self.export(fmt="markdown"))

    def test_private_content_excluded_by_default(self):
        data = self.export()
        out = self.metadata_text(data)
        self.assertNotIn("SECRET-MARKER", out)
        self.assertNotIn("secret-plan", out)
        self.assertNotIn("Secret plan", out)
        markdown = self.export(fmt="markdown")
        self.assertNotIn("SECRET-MARKER", markdown)
        self.assertNotIn("Secret plan", markdown)
        private = [o for o in data["omitted"] if o["reason"] == "private"]
        self.assertEqual(private[0]["count"], 1)
        self.assertIsNone(private[0]["path"])
        # an explicit request for a private document is only counted too
        data = self.export("--include", "wiki/docs/secret-plan.md")
        self.assertNotIn("secret-plan", self.metadata_text(data))
        self.assertEqual([o for o in data["omitted"] if o["reason"] == "private"][0]["count"], 2)
        data = self.export("--include-private")
        self.assertIn("SECRET-MARKER", json.dumps(data))

    def test_private_task_needs_explicit_opt_in(self):
        path = self.root / "wiki" / "tasks" / "TASK-009-private-thing.md"
        path.write_text('---\nid: TASK-009\ntype: task\ntitle: "Private thing"\nstatus: planned\nprivate: true\n---\n\n# Goal\n', encoding="utf-8")
        code, out, err = self.make("context", "--task", "TASK-009")
        self.assertEqual(code, 2)
        self.assertIn("private task", err)
        self.assertNotIn("Private thing", out)
        code, out, _ = self.make("context", "--task", "TASK-009", "--include-private")
        self.assertEqual(code, 0)

    def test_unknown_task_and_bad_budget_are_errors(self):
        self.assertEqual(self.make("context", "--task", "TASK-404")[0], 2)
        self.assertEqual(self.make("context", "--task", "TASK-001", "--max-tokens", "-1")[0], 2)

    def test_no_task_gives_repository_level_context_with_warning(self):
        code, out, _ = self.make("context", "--format", "json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIsNone(data["task"])
        self.assertTrue(any("no task selected" in w for w in data["warnings"]))

    def test_routing_view_is_unchanged(self):
        code, out, _ = self.make("context", "--json")
        data = json.loads(out)
        self.assertEqual(data["mode"], "new-work")
        self.assertIn("collections", data)
        self.assertNotIn("schema_version", data)
        code, out, _ = self.make("context")
        self.assertIn("mode: new-work", out)

    def test_wiki_documents_are_not_modified(self):
        before = {p: p.read_bytes() for p in (self.root / "wiki").rglob("*") if p.is_file()}
        self.export()
        self.export("--include-private", fmt="markdown")
        after = {p: p.read_bytes() for p in (self.root / "wiki").rglob("*") if p.is_file()}
        self.assertEqual(before, after)


class ContextSinglePassDiscoveryTests(ContextBase):
    """Phase 1: one discovery pass feeds both selection and the private count."""

    def setUp(self):
        super().setUp()
        w = self.root / "wiki"
        # Private documents the task never links to (one stale): they stay invisible.
        (w / "docs" / "hush-ops.md").write_text(
            doc("Hush ops", "HUSH-MARKER private operations.", private=True), encoding="utf-8")
        (w / "docs" / "secret-stale.md").write_text(
            doc("Secret stale", "SECRET-STALE-MARKER private and stale.", private=True, revision="stale"),
            encoding="utf-8")
        # A broken public document keeps its discovery warning in both modes.
        (w / "docs" / "broken.md").write_bytes(b"\xff\xfe not utf-8")

    def test_discover_runs_once_with_and_without_include_private(self):
        real = contextexport.discover
        for extra in ((), ("--include-private",)):
            calls = []

            def counting(root, *args, **kwargs):
                calls.append(kwargs.get("include_private"))
                return real(root, *args, **kwargs)

            with mock.patch.object(contextexport, "discover", counting):
                self.export(*extra)
            # A single pass with include_private=True; the private split is local.
            self.assertEqual(calls, [True], extra)

    def test_private_marker_and_path_never_leak_without_include_private(self):
        data = self.export()
        text = self.metadata_text(data)
        for hidden in ("secret-plan", "Secret plan", "hush-ops", "Hush ops", "secret-stale", "Secret stale"):
            self.assertNotIn(hidden, text)
        for marker in ("SECRET-MARKER", "HUSH-MARKER", "SECRET-STALE-MARKER"):
            self.assertNotIn(marker, text)
        private = [o for o in data["omitted"] if o["reason"] == "private"]
        self.assertEqual(len(private), 1)
        self.assertIsNone(private[0]["path"])
        self.assertEqual(private[0]["count"], 1)
        # A stale private document is never reported as stale, only left hidden.
        self.assertFalse([o for o in data["omitted"] if o["path"] and "secret-stale" in o["path"]])
        # An explicit request for a hidden document is only counted, never named.
        named = self.export("--include", "wiki/docs/hush-ops.md")
        self.assertNotIn("hush-ops", self.metadata_text(named))
        self.assertEqual([o for o in named["omitted"] if o["reason"] == "private"][0]["count"], 2)
        # The task text itself names secret-plan; the export must not add anything.
        markdown = self.export(fmt="markdown")
        for leaked in ("SECRET-MARKER", "HUSH-MARKER", "SECRET-STALE-MARKER", "Hush ops",
                       "hush-ops", "Secret stale", "secret-stale", "Secret plan"):
            self.assertNotIn(leaked, markdown)
        self.assertIn("1 private item(s)", markdown)

    def test_include_private_leaves_nothing_hidden(self):
        plain = self.export()
        full = self.export("--include-private")
        # Hidden accounting disappears: nothing is counted as excluded.
        self.assertFalse([o for o in full["omitted"] if o["reason"] == "private"])
        self.assertTrue([o for o in plain["omitted"] if o["reason"] == "private"])
        markdown = self.export("--include-private", fmt="markdown")
        self.assertNotIn("private item(s)", markdown)
        # Private documents stay selectable: linked, and through --include.
        self.assertIn("wiki/docs/secret-plan.md", self.paths(full))
        self.assertIn("SECRET-MARKER", json.dumps(full))
        asked = self.export("--include", "wiki/docs/hush-ops.md", "--include-private")
        self.assertIn("wiki/docs/hush-ops.md", self.paths(asked))
        self.assertIn("HUSH-MARKER", json.dumps(asked))
        # The opt-in only adds private content; public selection is unchanged.
        self.assertLessEqual(self.paths(plain), self.paths(full))
        # No private path shows up in the omitted list of the opt-in export.
        for entry in full["omitted"]:
            self.assertNotIn("secret-plan", str(entry.get("path") or ""))
            self.assertNotIn("hush-ops", str(entry.get("path") or ""))

    def test_discovery_warnings_are_preserved_in_both_modes(self):
        plain = self.export()
        full = self.export("--include-private")
        expected = "skipped wiki/docs/broken.md: not valid UTF-8"
        self.assertIn(expected, plain["warnings"])
        self.assertEqual(plain["warnings"], full["warnings"])
        # Private task opt-in still loads the private task document.
        path = self.root / "wiki" / "tasks" / "TASK-009-private-step.md"
        path.write_text('---\nid: TASK-009\ntype: task\ntitle: "Private step"\nstatus: planned\n'
                        'private: true\n---\n\n# Goal\n\nPRIVATE-TASK-MARKER\n', encoding="utf-8")
        code, out, err = self.make("context", "--task", "TASK-009", "--format", "json", "--max-tokens", "0")
        self.assertEqual(code, 2)
        self.assertIn("private task", err)
        code, out, err = self.make("context", "--task", "TASK-009", "--format", "json", "--max-tokens", "0",
                                   "--include-private")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["task"]["id"], "TASK-009")
        self.assertFalse([o for o in data["omitted"] if o["reason"] == "private"])
        self.assertIn("PRIVATE-TASK-MARKER", json.dumps(data))


class ContextBudgetTests(ContextBase):
    def test_estimate_is_documented_and_stable(self):
        self.assertEqual(contextexport.estimate_tokens(""), 0)
        self.assertEqual(contextexport.estimate_tokens("abcd"), 1)
        self.assertEqual(contextexport.estimate_tokens("abcde"), 2)
        self.assertEqual(contextexport.estimate_tokens("é" * 8), 2)  # characters, not bytes
        self.assertIn("characters / 4", contextexport.TOKEN_APPROXIMATION)

    def test_budget_truncation_and_omission_are_reported(self):
        (self.root / "wiki" / "docs" / "auth-design.md").write_text(
            doc("Auth design", "word " * 4000, revision="current"), encoding="utf-8")
        code, out, _ = self.make("context", "--task", "TASK-001", "--max-tokens", "1200", "--format", "json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertLessEqual(data["budget"]["estimated_tokens"], 1200)
        self.assertTrue(data["budget"]["truncated"] or any(o["reason"] == "token-budget" for o in data["omitted"]))
        truncated = [i for i in data["items"] if i["truncated"]]
        self.assertTrue(truncated)
        self.assertIn("truncated by the token budget", truncated[0]["content"])
        reasons = {o["reason"] for o in data["omitted"]}
        self.assertIn("token-budget", reasons)
        md = self.make("context", "--task", "TASK-001", "--max-tokens", "1200")[1]
        self.assertIn("TRUNCATED to fit the token budget", md)
        self.assertIn("## Omitted", md)

    def test_budget_is_deterministic(self):
        a = self.make("context", "--task", "TASK-001", "--max-tokens", "900")
        b = self.make("context", "--task", "TASK-001", "--max-tokens", "900")
        self.assertEqual(a, b)

    def test_unlimited_budget_has_nothing_omitted_for_budget(self):
        data = self.export()
        self.assertFalse(any(o["reason"] == "token-budget" for o in data["omitted"]))
        self.assertFalse(data["budget"]["truncated"])


if __name__ == "__main__":
    unittest.main()
