"""LLIKI-072 / WP04: knowledge search, index --check and revision management."""
from __future__ import annotations

import json
import os
import runpy
import sys
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import frontmatter, knowledge, search
from lliki.core import revision as doc_revision

try:
    from wp03_support import IsolatedHome, git, run, snapshot
except ImportError:
    from tests.wp03_support import IsolatedHome, git, run, snapshot

ARCH = """---
title: "Architecture overview"
type: docs
tags: ["design", "firmware"]
# keep this comment
owner: Alice
updated: "2026-01-02"
---

# Architecture overview

The gateway uses mutual authentication with short-lived tokens.

## Memory

Memory budget is 64 KiB.
"""
PLAIN = "# Plain page\n\nNo front matter here. Talks about authentication too.\n\n---\n\nTrailing rule.\n"


class Base(IsolatedHome):
    use_git = True

    def put(self, relative: str, text: str, *, newline: str = "") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        path.write_bytes(data)
        return path

    def refresh(self):
        code, _, err = self.make("index")
        self.assertEqual(code, 0, err)

    def search(self, *args):
        code, out, err = self.make("search", *args, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)


class FrontMatterTests(unittest.TestCase):
    def test_update_preserves_everything_else(self):
        out = frontmatter.update(ARCH, {"revision_status": "stale", "revision_reason": '"x"'})
        self.assertIn("# keep this comment\nowner: Alice\n", out)
        self.assertTrue(out.endswith(ARCH.split("---\n", 2)[2]))
        self.assertEqual(frontmatter.parse(out)["revision_status"], "stale")
        self.assertEqual(frontmatter.parse(out)["tags"], ["design", "firmware"])

    def test_no_front_matter_and_horizontal_rule(self):
        out = frontmatter.update(PLAIN, {"revision_status": "stale"})
        self.assertEqual(out, "---\nrevision_status: stale\n---\n\n" + PLAIN)
        self.assertIsNone(frontmatter.locate("---\nunclosed\n"))

    def test_crlf_and_bom_preserved(self):
        text = "\ufeff" + ARCH.replace("\n", "\r\n")
        out = frontmatter.update(text, {"revision_status": "stale"})
        self.assertTrue(out.startswith("\ufeff---\r\n"))
        self.assertNotIn("\n", out.replace("\r\n", ""))
        self.assertEqual(frontmatter.parse(out)["revision_status"], "stale")

    def test_replace_multiline_value_and_remove(self):
        text = "---\nrevision_reason: |\n  one\n  two\nkeep: 1\n---\nbody\n"
        out = frontmatter.update(text, {"revision_reason": None})
        self.assertEqual(out, "---\nkeep: 1\n---\nbody\n")

    def test_unsupported_shapes_refused(self):
        with self.assertRaises(frontmatter.FrontMatterError):
            frontmatter.update("---\n{a: 1}\n---\nbody\n", {"x": "1"})
        with self.assertRaises(frontmatter.FrontMatterError):
            frontmatter.update("---\na: 1\na: 2\n---\nbody\n", {"x": "1"})

    def test_block_lists_and_quotes(self):
        data = frontmatter.parse('---\ntags:\n  - a\n  - "b c"\ntitle: \'It\'\'s\'\n---\n')
        self.assertEqual(data["tags"], ["a", "b c"])
        self.assertEqual(data["title"], "It's")
        quoted = frontmatter.quote('a "q" é')
        self.assertEqual(frontmatter.parse(f"---\nr: {quoted}\n---\n")["r"], 'a "q" é')


class SearchTests(Base):
    def setUp(self):
        super().setUp()
        self.put("wiki/docs/architecture.md", ARCH)
        self.put("wiki/docs/plain.md", PLAIN)
        self.put("wiki/notes/2026-01-01-auth-notes.md", "---\ntitle: Auth notes\ntags: [security]\n---\n\nAuthentication flow.\n")
        self.put("wiki/tasks/TASK-001-fix-login.md", "---\nid: TASK-001\ntitle: Fix login\nstatus: active\npriority: high\ntags: [\"security\"]\n---\n\n# Fix login\n\nAuthentication fails.\n")
        self.put("wiki/exploratory/spike.md", "---\ntitle: Spike\n---\n\nAuthentication spike.\n")
        self.refresh()

    def test_ranking_is_deterministic_and_weighted(self):
        first = self.search("authentication")
        second = self.search("authentication")
        self.assertEqual(first, second)
        paths = [hit["path"] for hit in first["results"]]
        self.assertEqual(paths, sorted(paths, key=lambda p: (-next(h["score"] for h in first["results"] if h["path"] == p), p)))
        # title/tag match outranks a single body mention
        title_hit = self.search("architecture")["results"][0]
        self.assertEqual(title_hit["path"], "wiki/docs/architecture.md")
        self.assertIn("title", title_hit["matched"])
        auth = {hit["path"]: hit for hit in self.search("auth")["results"]}
        self.assertGreater(auth["wiki/notes/2026-01-01-auth-notes.md"]["score"], auth["wiki/docs/plain.md"]["score"])

    def test_json_schema_and_snippet(self):
        data = self.search("memory budget")
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(set(data), {"schema_version", "query", "filters", "total", "returned", "truncated", "results", "warnings"})
        hit = data["results"][0]
        self.assertEqual(set(hit), {"path", "scope", "title", "type", "id", "status", "tags", "private", "score", "matched", "snippet", "revision", "warnings"})
        self.assertEqual(hit["path"], "wiki/docs/architecture.md")
        self.assertEqual(hit["snippet"]["text"], "Memory budget is 64 KiB.")
        self.assertEqual(hit["snippet"]["heading"], "Memory")
        self.assertEqual(hit["snippet"]["line"], 16)
        self.assertEqual(hit["revision"], {"status": "unspecified", "reason": "", "last_reviewed": "", "updated": "2026-01-02"})

    def test_filters(self):
        self.assertEqual({h["scope"] for h in self.search("authentication", "--scope", "tasks")["results"]}, {"tasks"})
        by_tag = [h["path"] for h in self.search("--tag", "firmware")["results"]]
        self.assertEqual(by_tag, ["wiki/docs/architecture.md"])
        both = [h["path"] for h in self.search("--tag", "security", "--tag", "Firmware")["results"]]
        self.assertEqual(both, [])
        status = [h["path"] for h in self.search("--status", "active")["results"]]
        self.assertEqual(status, ["wiki/tasks/TASK-001-fix-login.md"])
        self.assertEqual(self.search("authentication", "--scope", "notes,tasks")["filters"]["scope"], ["notes", "tasks"])
        self.assertEqual(self.search("authentication", "--scope", "note")["filters"]["scope"], ["notes"])

    def test_accent_and_case_insensitive_and_and_semantics(self):
        self.put("wiki/docs/pt.md", "# Autenticação\n\nVerificação de sessão.\n")
        self.assertEqual(self.search("AUTENTICACAO sessao")["results"][0]["path"], "wiki/docs/pt.md")
        self.assertEqual(self.search("authentication zzzznotthere")["total"], 0)

    def test_limit_and_truncation(self):
        data = self.search("authentication", "--limit", "2")
        self.assertEqual((data["returned"], data["truncated"]), (2, True))
        self.assertEqual(data["total"], 5)
        self.assertEqual(self.search("authentication", "--limit", "0")["returned"], 5)

    def test_usage_errors_exit_2(self):
        self.assertEqual(self.make("search")[0], 2)
        code, _, err = self.make("search", "x", "--scope", "bogus")
        self.assertEqual(code, 2)
        self.assertIn("Unknown scope", err)
        self.assertEqual(self.make("search", "x", "--revision-status", "weird")[0], 2)
        self.assertEqual(self.make("search", "???")[0], 2)

    def test_excluded_locations_and_private(self):
        self.put("wiki/raw/sessions/claude/s.md", "authentication secret raw\n")
        self.put("wiki/templates/notes/default.md", "authentication template\n")
        self.put("wiki/tasks/.backup/old.md.bak.1", "authentication backup\n")
        self.put("wiki/notes/old.md.bak.2026", "authentication bak\n")
        self.put("wiki/tasks/scratchpad.md", "authentication scratch\n")
        self.put("wiki/notes/2026-02-02-private.md", "---\ntitle: Private\nprivate: true\n---\n\nauthentication private body\n")
        paths = {h["path"] for h in self.search("authentication", "--limit", "0")["results"]}
        for hidden in ("raw", "templates", "backup", ".bak.", "scratchpad", "private"):
            self.assertFalse([p for p in paths if hidden in p], hidden)
        _, out, _ = self.make("search", "authentication", "--limit", "0")
        self.assertNotIn("2026-02-02-private", out)
        shown = self.search("authentication", "--include-private", "--limit", "0")
        private = [h for h in shown["results"] if h["private"]]
        self.assertEqual([h["path"] for h in private], ["wiki/notes/2026-02-02-private.md"])
        self.assertTrue(shown["filters"]["include_private"])

    def test_private_not_in_default_output_text_or_json(self):
        self.put("wiki/notes/2026-02-02-private.md", "---\ntitle: Zebrapriv\nprivate: true\n---\n\nzebrapriv body\n")
        self.assertEqual(self.search("zebrapriv")["total"], 0)
        _, out, _ = self.make("search", "zebrapriv")
        self.assertNotIn("2026-02-02-private", out)
        self.assertEqual(self.search("--tag", "x")["total"], 0)

    def test_index_scope_only_when_requested(self):
        self.assertFalse([h for h in self.search("authentication", "--limit", "0")["results"] if h["scope"] == "index"])
        self.assertTrue(self.search("tasks", "--scope", "index")["results"])

    def test_non_utf8_skipped_with_warning(self):
        (self.root / "wiki/docs/bad.md").write_bytes(b"\xff\xfe authentication")
        data = self.search("authentication")
        self.assertTrue(any("bad.md" in w and "UTF-8" in w for w in data["warnings"]))
        self.assertNotIn("wiki/docs/bad.md", [h["path"] for h in data["results"]])

    def test_search_is_read_only(self):
        before = snapshot(self.root)
        self.make("search", "authentication")
        self.search("--status", "active")
        self.assertEqual(snapshot(self.root), before)

    def test_decisions_and_lessons_scopes(self):
        data = self.search("decision", "--scope", "decisions")
        self.assertTrue(all(h["scope"] == "decisions" for h in data["results"]))

    @unittest.skipUnless(sys.platform == "win32", "Windows path handling")
    def test_windows_paths_are_posix_in_output(self):
        for hit in self.search("authentication", "--limit", "0")["results"]:
            self.assertNotIn("\\", hit["path"])


class RevisionTests(Base):
    def setUp(self):
        super().setUp()
        self.arch = self.put("wiki/docs/architecture.md", ARCH)
        self.plain = self.put("wiki/docs/plain.md", PLAIN)
        self.refresh()

    def doc(self, *args):
        return self.make("doc", *args, "--json")

    def test_stale_with_reason_preserves_content_and_metadata(self):
        code, out, err = self.doc("stale", "wiki/docs/architecture.md", "--reason", "Architecture changed")
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertTrue(result["changed"])
        self.assertEqual(result["revision"]["status"], "stale")
        text = self.arch.read_bytes().decode("utf-8")
        self.assertIn('revision_status: stale\nrevision_reason: "Architecture changed"\n', text)
        self.assertIn("# keep this comment\nowner: Alice\nupdated: \"2026-01-02\"\n", text)  # updated untouched
        self.assertTrue(text.endswith(ARCH.split("---\n", 2)[2]))

    def test_no_front_matter_document(self):
        code, _, err = self.doc("revision-needed", "wiki/docs/plain.md", "--reason", "needs a look")
        self.assertEqual(code, 0, err)
        text = self.plain.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nrevision_status: revision-needed\nrevision_reason: \"needs a look\"\n---\n\n# Plain page"))
        self.assertTrue(text.endswith(PLAIN))

    def test_idempotent_no_write_no_backup(self):
        self.assertEqual(self.doc("stale", "wiki/docs/architecture.md", "--reason", "r")[0], 0)
        backups = lambda: sorted(p.name for p in (self.root / ".git" / "lliki").rglob("*") if p.is_file())
        first, snap = backups(), snapshot(self.root / "wiki")
        code, out, _ = self.doc("stale", "wiki/docs/architecture.md", "--reason", "r")
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(out)["changed"])
        self.assertEqual(snapshot(self.root / "wiki"), snap)
        self.assertEqual(backups(), first)
        code, text_out, _ = self.make("doc", "stale", "wiki/docs/architecture.md", "--reason", "r")
        self.assertIn("already stale", text_out)

    def test_reviewed_restores_current_and_clears_reason(self):
        self.doc("stale", "wiki/docs/architecture.md", "--reason", "old")
        code, out, err = self.doc("reviewed", "wiki/docs/architecture.md", "--date", "2026-03-04")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["revision"], {"status": "current", "reason": "", "last_reviewed": "2026-03-04", "updated": "2026-01-02"})
        self.assertNotIn("revision_reason", self.arch.read_text(encoding="utf-8"))
        self.assertFalse(json.loads(self.doc("reviewed", "wiki/docs/architecture.md", "--date", "2026-03-04")[1])["changed"])

    def test_usage_errors(self):
        # argparse rejects --reason for 'reviewed'; in --json mode main returns 2 with a structured error
        code, out, err = self.doc("reviewed", "wiki/docs/architecture.md", "--reason", "x")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(json.loads(err)["code"], "usage")
        with self.assertRaises(doc_revision.RevisionError):
            doc_revision.set_revision(self.root, "wiki/docs/architecture.md", "reviewed", reason="x")
        self.assertEqual(self.doc("reviewed", "wiki/docs/architecture.md", "--date", "2026-13-40")[0], 2)
        self.assertEqual(self.doc("stale", "wiki/docs/architecture.md", "--reason", "  ")[0], 2)
        self.assertEqual(self.doc("stale", "wiki/docs/architecture.md", "--reason", "x" * 501)[0], 2)

    def test_refuses_unmanageable_targets(self):
        self.put("wiki/raw/sessions/claude/s.md", "x\n")
        outside = Path(self._tmp.name) / "outside.md"
        outside.write_text("x", encoding="utf-8")
        before = snapshot(self.root / "wiki")
        for target in (
            "wiki/docs/missing.md",
            "wiki/docs/docs-index.md",
            "wiki/raw/sessions/claude/s.md",
            "wiki/templates/notes/default.md",
            "../outside.md",
            str(outside),
            "wiki/docs",
            "README.md",
        ):
            code, _, err = self.make("doc", "stale", target)
            self.assertEqual(code, 2, target)
            self.assertIn("ERROR", err)
        self.assertEqual(snapshot(self.root / "wiki"), before)

    def test_unsupported_front_matter_refused_unchanged(self):
        path = self.put("wiki/docs/weird.md", "---\n{a: 1}\n---\nbody\n")
        code, _, err = self.make("doc", "stale", "wiki/docs/weird.md")
        self.assertEqual(code, 2)
        self.assertIn("nothing was changed", err)
        self.assertEqual(path.read_bytes(), b"---\n{a: 1}\n---\nbody\n")

    def test_crlf_document_stays_crlf(self):
        path = self.put("wiki/docs/crlf.md", ARCH.replace("\n", "\r\n"))
        self.assertEqual(self.doc("stale", "wiki/docs/crlf.md")[0], 0)
        data = path.read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_path_forms(self):
        self.assertEqual(self.doc("stale", "wiki\\docs\\architecture.md")[0], 0)
        self.assertEqual(self.doc("stale", "docs/architecture.md")[0], 0)
        self.assertEqual(self.doc("stale", str(self.arch))[0], 0)

    def test_dry_run_writes_nothing(self):
        before = snapshot(self.root)
        code, out, _ = self.make("doc", "stale", "wiki/docs/architecture.md", "--dry-run", "--json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["dry_run"])
        self.assertEqual(snapshot(self.root), before)

    def test_dry_run_option_positions_preserve_filesystem(self):
        before = snapshot(self.root)
        for operation in ("stale", "revision-needed", "reviewed"):
            for position in ("parent", "subcommand"):
                with self.subTest(operation=operation, position=position):
                    if position == "parent":
                        args = ("doc", "--root", str(self.root), "--dry-run", operation, "wiki/docs/architecture.md")
                    else:
                        args = ("doc", operation, "wiki/docs/architecture.md", "--dry-run", "--root", str(self.root))
                    code, out, err = run(*args)
                    self.assertEqual(code, 0, err)
                    self.assertIn("Would mark", out)
                    self.assertEqual(snapshot(self.root), before)

    def test_json_option_positions_preserve_filesystem_on_dry_run(self):
        before = snapshot(self.root)
        for operation in ("stale", "revision-needed", "reviewed"):
            for position in ("parent", "subcommand"):
                with self.subTest(operation=operation, position=position):
                    if position == "parent":
                        args = ("doc", "--root", str(self.root), "--dry-run", "--json", operation, "wiki/docs/architecture.md")
                    else:
                        args = ("doc", operation, "wiki/docs/architecture.md", "--dry-run", "--json", "--root", str(self.root))
                    code, out, err = run(*args)
                    self.assertEqual(code, 0, err)
                    result = json.loads(out)
                    self.assertTrue(result["dry_run"], out)
                    self.assertTrue(result["changed"], out)
                    self.assertEqual(snapshot(self.root), before)

    def test_search_and_index_reflect_revision_state(self):
        self.doc("stale", "wiki/docs/architecture.md", "--reason", "Architecture changed")
        self.doc("revision-needed", "wiki/docs/plain.md")
        index = self.read("wiki/docs/docs-index.md")
        self.assertIn("— stale", index)
        self.assertIn("— revision needed", index)
        self.assertEqual(self.make("index", "--check")[0], 0)  # doc command refreshed the index
        stale = self.search("--revision-status", "stale")
        self.assertEqual([h["path"] for h in stale["results"]], ["wiki/docs/architecture.md"])
        self.assertEqual(stale["results"][0]["revision"]["reason"], "Architecture changed")
        self.assertTrue(stale["results"][0]["warnings"])
        _, text, _ = self.make("search", "architecture")
        self.assertIn("[STALE]", text)
        self.assertIn("Architecture changed", text)
        both = self.search("--revision-status", "stale,revision-needed")
        self.assertEqual(both["total"], 2)
        self.doc("reviewed", "wiki/docs/architecture.md")
        self.assertNotIn("— stale", self.read("wiki/docs/docs-index.md"))
        self.assertEqual(self.search("--revision-status", "current")["total"], 1)

    def test_unspecified_is_not_current(self):
        listed = [h["path"] for h in self.search("--revision-status", "unspecified", "--scope", "docs")["results"]]
        self.assertIn("wiki/docs/architecture.md", listed)
        self.assertIn("wiki/docs/plain.md", listed)
        self.assertEqual(self.search("--revision-status", "current")["total"], 0)

    def test_doctor_stale(self):
        self.doc("stale", "wiki/docs/architecture.md", "--reason", "gone")
        code, out, _ = self.make("doctor", "--json")
        plain = json.loads(out)
        self.assertNotIn("stale", plain)
        self.assertFalse([i for i in plain["issues"] if i["code"].startswith("document-")])
        code, out, _ = self.make("doctor", "--stale", "--json")
        report = json.loads(out)
        self.assertEqual(report["stale"]["count"], 1)
        self.assertEqual(report["stale"]["documents"][0]["path"], "wiki/docs/architecture.md")
        self.assertTrue([i for i in report["issues"] if i["code"] == "document-stale" and i["detail"] == "gone"])
        _, text, _ = self.make("doctor", "--stale")
        self.assertIn("document-stale", text)

    def test_doctor_stale_skips_private(self):
        self.put("wiki/notes/2026-02-02-p.md", "---\ntitle: P\nprivate: true\nrevision_status: stale\n---\nx\n")
        report = json.loads(self.make("doctor", "--stale", "--json")[1])
        self.assertEqual(report["stale"]["count"], 0)

    def test_invalid_revision_status_is_unspecified_with_warning(self):
        self.put("wiki/docs/bad.md", "---\ntitle: Bad\nrevision_status: banana\n---\nbody\n")
        hit = self.search("bad", "--scope", "docs")["results"][0]
        self.assertEqual(hit["revision"]["status"], "unspecified")
        self.assertTrue(hit["warnings"])
        report = json.loads(self.make("doctor", "--stale", "--json")[1])
        self.assertTrue([i for i in report["issues"] if i["code"] == "revision-status-invalid"])


class SelectionPolicyTests(unittest.TestCase):
    def test_policy(self):
        policy = knowledge.selection_policy
        self.assertEqual(policy("current"), {"eligible": True, "guaranteed": True, "warning": None})
        self.assertEqual(policy("unspecified")["guaranteed"], False)
        self.assertTrue(policy("unspecified")["eligible"])
        self.assertTrue(policy("revision-needed")["eligible"])
        self.assertTrue(policy("revision-needed")["warning"])
        self.assertFalse(policy("stale")["eligible"])
        self.assertTrue(policy("stale", explicit=True)["eligible"])
        self.assertTrue(policy("stale", explicit=True)["warning"])


class IndexCheckTests(Base):
    def test_clean_repository_ok(self):
        self.refresh()
        code, out, _ = self.make("index", "--check")
        self.assertEqual(code, 0)
        data = json.loads(self.make("index", "--check", "--json")[1])
        self.assertTrue(data["ok"])
        self.assertEqual(
            set(data),
            {"schema_version", "ok", "created", "refreshed", "unchanged", "stale", "broken_links", "skipped",
             "warnings", "hints"},
        )
        self.assertEqual(data["hints"], [])

    def test_stale_index_exit_1_and_tree_untouched(self):
        self.refresh()
        self.put("wiki/docs/new-page.md", "# New page\n")
        before = snapshot(self.root)
        code, out, _ = self.make("index", "--check")
        self.assertEqual(code, 1)
        self.assertIn("stale: wiki/docs/docs-index.md", out)
        data = json.loads(self.make("index", "--check", "--json")[1])
        self.assertFalse(data["ok"])
        self.assertIn("wiki/docs/docs-index.md", data["stale"])
        self.assertEqual(snapshot(self.root), before)  # byte-identical, no new files
        self.assertEqual(self.make("index")[0], 0)
        self.assertEqual(self.make("index", "--check")[0], 0)

    def test_missing_index_reported_not_created(self):
        self.refresh()
        (self.root / "wiki/docs/docs-index.md").unlink()
        before = snapshot(self.root)
        code, out, _ = self.make("index", "--check")
        self.assertEqual(code, 1)
        self.assertIn("missing: wiki/docs/docs-index.md", out)
        self.assertEqual(snapshot(self.root), before)

    def test_broken_link_detected_read_only(self):
        self.put("wiki/docs/linky.md", "# Linky\n\nSee [[docs/does-not-exist]] and `[[in/code]]`.\n")
        self.refresh()
        before = snapshot(self.root)
        code, out, _ = self.make("index", "--check")
        self.assertEqual(code, 1)
        self.assertIn("broken-link: wiki/docs/linky.md -> [[docs/does-not-exist]]", out)
        data = json.loads(self.make("index", "--check", "--json")[1])
        self.assertEqual(data["broken_links"], [{"source": "wiki/docs/linky.md", "target": "docs/does-not-exist"}])
        self.assertEqual(snapshot(self.root), before)

    def test_private_and_raw_links_ignored(self):
        self.put("wiki/notes/2026-02-02-p.md", "---\ntitle: P\nprivate: true\n---\n[[nowhere]]\n")
        self.put("wiki/raw/sessions/a.md", "[[nowhere-raw]]\n")
        self.refresh()
        self.assertEqual(self.make("index", "--check")[0], 0)

    def test_folder_scope_and_unknown_folder(self):
        self.put("wiki/docs/linky.md", "[[nope]]\n")
        self.refresh()
        self.assertEqual(self.make("index", "notes", "--check")[0], 0)
        self.assertEqual(self.make("index", "docs", "--check")[0], 1)
        self.assertEqual(self.make("index", "bogus", "--check")[0], 1)

    def test_check_does_not_touch_git_or_state(self):
        self.refresh()
        before = snapshot(self.root)
        for _ in range(2):
            self.make("index", "--check", "--json")
        self.assertEqual(snapshot(self.root), before)


class MigrationTests(Base):
    def test_documents_without_revision_metadata_stay_unmodified(self):
        self.put("wiki/docs/legacy.md", "---\ntitle: Legacy\ncreated: 2025-01-01\n---\n\n# Legacy\n\nauthentication\n")
        self.refresh()
        before = snapshot(self.root)
        data = self.search("authentication")
        self.assertEqual(data["results"][0]["revision"]["status"], "unspecified")
        self.assertEqual(self.make("index", "--check")[0], 0)
        self.assertEqual(self.make("doctor", "--stale")[0], 0)
        self.assertEqual(snapshot(self.root), before)


if __name__ == "__main__":
    unittest.main()
