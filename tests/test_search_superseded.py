"""KI-007 (TASK-128): search marks replaced decision entries.

A hit in ``wiki/decisions.md`` that quotes an entry whose Status is
``Superseded by DEC-nnn`` must say so and name the replacement, in text and in
``--json`` (added fields only), and the snippet must prefer a matching entry
that is in force when one exists. Partial supersession, a missing replacement
and a damaged Status line must not produce a wrong label. These tests fail on
``42df3af`` (the snippet anchored on the replaced entry, unmarked) and pass
with the fix.
"""
from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

try:
    from wp03_support import IsolatedHome
except ImportError:
    from tests.wp03_support import IsolatedHome


def decision(number: int, title: str, status: str, body: str) -> str:
    ident = f"DEC-{number:03d}"
    return (
        f"\n## {ident}: {title}\n\n"
        f"- **Date:** 2026-12-01\n"
        f"- **Status:** {status}\n"
        f"- **Context:** {body}\n"
        f"- **Decision:** {body}\n"
        f"- **Consequences:** none.\n"
        f"- **Evidence:** n/a\n"
        f"- **Related tasks:** none\n"
    )


LOG = (
    decision(1, "Keep the upload cache in memory", "Superseded by DEC-002",
             "The upload cache lives in RAM only.")
    + decision(2, "Store uploads on disk", "Accepted", "The upload cache lives on disk under .git/lliki.")
    + decision(3, "Trim the cache weekly", "Accepted; partly superseded by DEC-002",
               "Weekly trimming keeps the cache small.")
    + decision(4, "Rotate the ledger nightly", "Superseded", "Nightly rotation of the ledger.")
    + decision(5, "Cap the spill file", "Superseded by DEC-999", "The spill file caps the overflow.")
)


class SearchSupersededTests(IsolatedHome):
    """``lliki search`` and ``lliki decisions search`` on a replaced entry."""

    def setUp(self):
        super().setUp()
        path = self.root / "wiki" / "decisions.md"
        path.write_text(path.read_text(encoding="utf-8") + LOG, encoding="utf-8")

    def search_json(self, query: str, scope: str = "decisions"):
        code, out, err = self.make("search", query, "--scope", scope, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_snippet_prefers_the_entry_in_force(self):
        # "upload cache" matches both DEC-001 (replaced) and DEC-002 (in force):
        # the quote must anchor inside DEC-002, and nothing may be marked.
        data = self.search_json("upload cache")
        hit = data["results"][0]
        self.assertEqual(hit["path"], "wiki/decisions.md")
        self.assertEqual(hit["snippet"]["heading"], "DEC-002: Store uploads on disk")
        self.assertNotIn("entry_status", hit["snippet"])
        self.assertEqual([w for w in hit["warnings"] if "force" in w], [])
        code, text, err = self.make("search", "upload cache", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertNotIn("SUPERSEDED", text)

    def test_quote_from_a_replaced_entry_is_marked_everywhere(self):
        # "RAM" occurs only inside the replaced DEC-001: the quote stays there,
        # but text and JSON must say it is replaced and name DEC-002.
        data = self.search_json("RAM only")
        hit = data["results"][0]
        self.assertEqual(hit["snippet"]["entry"], "DEC-001")
        self.assertEqual(hit["snippet"]["entry_status"], "Superseded by DEC-002")
        self.assertEqual(hit["snippet"]["superseded_by"], "DEC-002")
        # existing keys are untouched (added fields only)
        self.assertTrue({"line", "text", "heading"} <= set(hit["snippet"]))
        warning = next(w for w in hit["warnings"] if "no longer in force" in w)
        self.assertIn("DEC-001", warning)
        self.assertIn("DEC-002", warning)
        code, text, err = self.make("search", "RAM only", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertIn("SUPERSEDED: DEC-001 is no longer in force (replaced by DEC-002)", text)

    def test_partly_superseded_entry_stays_in_force(self):
        # DEC-003's Status starts with "Accepted", so it is not replaced: no
        # marker, and its line may anchor the snippet.
        data = self.search_json("trimming")
        hit = data["results"][0]
        self.assertEqual(hit["snippet"]["heading"], "DEC-003: Trim the cache weekly")
        self.assertNotIn("entry_status", hit["snippet"])
        self.assertEqual(hit["warnings"], [])
        code, text, err = self.make("search", "trimming", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertNotIn("SUPERSEDED", text)

    def test_damaged_status_is_marked_without_inventing_a_replacement(self):
        # DEC-004: Status "Superseded" names no id. It must not be labelled in
        # force, and no replacement may be invented.
        data = self.search_json("ledger")
        hit = data["results"][0]
        self.assertEqual(hit["snippet"]["entry"], "DEC-004")
        self.assertEqual(hit["snippet"]["superseded_by"], "")
        code, text, err = self.make("search", "ledger", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        line = next(l for l in text.splitlines() if "SUPERSEDED: DEC-004" in l)
        self.assertIn("no replacement named", line)
        self.assertNotIn("replaced by DEC-", line)

    def test_missing_replacement_is_named_as_recorded(self):
        # DEC-005 names DEC-999, which does not exist: the marker repeats the
        # recorded id without claiming it is in force.
        data = self.search_json("spill")
        hit = data["results"][0]
        self.assertEqual(hit["snippet"]["superseded_by"], "DEC-999")
        code, text, err = self.make("search", "spill", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertIn("SUPERSEDED: DEC-005 is no longer in force (replaced by DEC-999)", text)

    def test_partly_words_are_whole_words(self):
        # Review B2: "in particular" is not "in part"; a parenthetical "partly"
        # stays ambiguous and counts as in force (reviewer: leave it).
        from lliki.core import search as knowledge_search

        self.assertTrue(knowledge_search.is_replaced_status(
            "Superseded by DEC-003, in particular the cache rule"))
        self.assertFalse(knowledge_search.is_replaced_status("Superseded by DEC-003 (partly kept)"))
        self.assertFalse(knowledge_search.is_replaced_status("Superseded in part by DEC-003"))
        self.assertTrue(knowledge_search.is_replaced_status("_Superseded_ by DEC-003"))
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003 (see LL-003)"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003, which also replaced DEC-001"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003, DEC-004 and DEC-005"), ["DEC-003", "DEC-004", "DEC-005"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003; see also DEC-004"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by [[DEC-003]] and DEC-004"), ["DEC-003", "DEC-004"])

    def test_says_superseded_covers_the_replaced_and_partial_marks(self):
        from lliki.core import search as knowledge_search

        for status in ("Superseded by DEC-003", "**Superseded** by DEC-003",
                       "_Superseded_ by DEC-003", "Superseded_by DEC-002", "SupersededBy",
                       "Accepted; partly superseded by DEC-002",
                       "Superseded in part by DEC-003", "Superseded partly by DEC-003",
                       "Superseded by DEC-003 (partly kept)"):
            with self.subTest(status=status):
                self.assertTrue(knowledge_search.says_superseded(status))
        for status in ("Accepted", "Rejected", "Proposed"):
            with self.subTest(status=status):
                self.assertFalse(knowledge_search.says_superseded(status))
        # Every Status that search shows as replaced is marked for the doctor too.
        for status in ("Superseded by DEC-003", "**Superseded** by DEC-003",
                       "_Superseded_ by DEC-003", "Superseded_by DEC-002", "SupersededBy"):
            self.assertTrue(knowledge_search.is_replaced_status(status))
            self.assertTrue(knowledge_search.says_superseded(status))

    def test_replacement_list_ends_at_a_break(self):
        # Review B3: after "by" only ids joined by a comma, "and", "&" or "/"
        # count; the first other word or sign ends the list.
        from lliki.core import search as knowledge_search

        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003 which replaced DEC-001"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003. See DEC-009"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003 - see DEC-009"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by [DEC-003](#dec-003), [DEC-004](#dec-004)"), ["DEC-003", "DEC-004"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by DEC-003, DEC-004 and DEC-005"), ["DEC-003", "DEC-004", "DEC-005"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by [[tasks/decisions#DEC-003|the third]], DEC-004"), ["DEC-003", "DEC-004"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by: DEC-003"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by : DEC-003"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "**Superseded by:** DEC-003"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements(
            "Superseded by the team; now DEC-003"), [])

    def test_unclosed_link_target_is_read_in_linear_time(self):
        # Exponential before the fix: 24 repetitions took seconds, 5,000 never end.
        # In a process of its own, so that a regression fails instead of hanging the suite.
        code = ("from lliki.core.search import named_replacements as names\n"
                "for pair in ('\\\\(', '\\\\a', '\\\\\\\\'):\n"
                "    assert names('Superseded by [DEC-003](' + pair * 5000) == []\n"
                "assert names(r'Superseded by [DEC-003](a\\(b.md), DEC-004') == ['DEC-003', 'DEC-004']\n")
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_double_underscore_and_backtick_emphasis(self):
        # Review B3-2: __Superseded__ counts like ** and _; backticks too.
        from lliki.core import search as knowledge_search

        for form in ("__Superseded__", "`Superseded`", "**Superseded**", "_Superseded_"):
            self.assertTrue(knowledge_search.is_replaced_status(f"{form} by DEC-003"), form)
            self.assertEqual(
                knowledge_search.named_replacements(f"{form} by DEC-003"), ["DEC-003"], form)
        # underscores joining letters stay (a snake_case word is not emphasis):
        self.assertFalse(knowledge_search.is_replaced_status("decided_replaced by DEC-003"))

    def test_emphasis_status_is_marked(self):
        path = self.root / "wiki" / "decisions.md"
        path.write_text(
            "# Architecture Decision Log\n"
            + decision(1, "Rotate the ledger", "_Superseded_ by DEC-003", "Nightly rotation of the ledger.")
            + decision(3, "Keep the ledger", "Accepted", "The ledger stays put."),
            encoding="utf-8",
        )
        data = self.search_json("nightly")
        self.assertEqual(data["results"][0]["snippet"]["entry"], "DEC-001")
        code, text, err = self.make("search", "nightly", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertIn("SUPERSEDED: DEC-001", text)

    def test_scoring_and_result_shape_are_unchanged(self):
        # Only the snippet moved: scores, result keys and schema are the ones
        # the base commit produced for the same document.
        data = self.search_json("upload cache")
        hit = data["results"][0]
        self.assertEqual(hit["score"], 21)
        self.assertEqual([entry["path"] for entry in data["results"]], ["wiki/decisions.md"])
        self.assertEqual(
            sorted(hit),
            ["id", "matched", "path", "private", "revision", "scope", "score", "snippet",
             "status", "tags", "title", "type", "warnings"],
        )
        self.assertEqual(data["schema_version"], 1)

    def test_decisions_search_marks_the_replaced_hit(self):
        code, out, err = self.make("decisions", "search", "RAM", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        hit = next(r for r in data["results"] if r["id"] == "DEC-001")
        self.assertEqual(hit["status"], "Superseded by DEC-002")
        self.assertEqual(hit["superseded_by"], "DEC-002")
        code, text, err = self.make("decisions", "search", "RAM")
        self.assertEqual(code, 0, err)
        self.assertIn("DEC-001  score", text)
        self.assertIn("[superseded by DEC-002]", text)

    def test_lessons_and_docs_files_are_not_marked(self):
        # The entry scan runs only on the record logs; a docs page that
        # mentions a replacement keeps its old snippet shape.
        path = self.root / "wiki" / "docs"
        path.mkdir(parents=True, exist_ok=True)
        (path / "notes-page.md").write_text(
            "---\ntitle: \"Cache notes\"\n---\n\n# Cache notes\n\n"
            "## DEC-001: quoted\n\nThe upload cache in RAM is described in DEC-001, "
            "Superseded by DEC-002 here too.\n",
            encoding="utf-8",
        )
        data = self.search_json("RAM cache", scope="docs")
        hit = data["results"][0]
        self.assertEqual(hit["path"], "wiki/docs/notes-page.md")
        self.assertNotIn("entry_status", hit["snippet"])
        self.assertNotIn("superseded_by", hit["snippet"])
        self.assertEqual(hit["warnings"], [])


    def test_weaker_in_force_match_cannot_hide_the_replaced_entry(self):
        # Every word of the query is in the replaced entry; an unrelated
        # in-force entry holds one of them. The replaced entry must be quoted
        # with its marker, not hidden behind the one-word line (review B 1).
        path = self.root / "wiki" / "decisions.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(
            text.replace("Nightly rotation of the ledger.", "Zebra postgres database rotation nightly.")
            + decision(6, "Cache the dashboard", "Accepted", "Only the postgres schema is cached."),
            encoding="utf-8",
        )
        data = self.search_json("zebra postgres database")
        hit = data["results"][0]
        self.assertEqual(hit["snippet"]["entry"], "DEC-004")
        self.assertEqual(hit["snippet"]["superseded_by"], "")  # damaged Status names none
        code, text, err = self.make("search", "zebra postgres database", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertIn("SUPERSEDED: DEC-004", text)

    def test_status_rules_one_helper(self):
        # Review B 2 table, through the single helper shared by search,
        # decisions search and the context export.
        from lliki.core import search as knowledge_search

        self.assertTrue(knowledge_search.is_replaced_status("Superseded by DEC-003"))
        self.assertTrue(knowledge_search.is_replaced_status("**Superseded** by DEC-003"))
        self.assertFalse(knowledge_search.is_replaced_status("Superseded in part by DEC-003"))
        self.assertFalse(knowledge_search.is_replaced_status("Superseded partly by DEC-003"))
        self.assertFalse(knowledge_search.is_replaced_status("Superseded partially by DEC-003"))
        self.assertFalse(knowledge_search.is_replaced_status("Accepted; partly superseded by DEC-002"))
        self.assertEqual(knowledge_search.named_replacements("Superseded (see LL-003) by DEC-003"), ["DEC-003"])
        self.assertEqual(knowledge_search.named_replacements("Superseded; it replaced DEC-001, now DEC-003"), [])
        self.assertEqual(knowledge_search.named_replacements("Superseded by DEC-003 and DEC-004"), ["DEC-003", "DEC-004"])
        self.assertEqual(knowledge_search.named_replacements("Superseded by DEC-12", "DEC-012"), [])
        self.assertEqual(knowledge_search.named_replacements("Superseded by"), [])
        self.assertEqual(knowledge_search.named_replacements("**Superseded** by dec-3"), ["DEC-003"])

    def test_chain_marks_a_replacement_that_is_itself_replaced(self):
        path = self.root / "wiki" / "decisions.md"
        path.write_text(
            "# Architecture Decision Log\n"
            + decision(1, "Zebra cache in memory", "Superseded by DEC-002", "The zebra cache lives in RAM only.")
            + decision(2, "Zebra uploads on disk", "Superseded by DEC-003", "Zebra uploads move to disk.")
            + decision(3, "Zebra object store", "Accepted", "Zebras graze in the object store."),
            encoding="utf-8",
        )
        data = self.search_json("zebra RAM")
        hit = data["results"][0]
        # DEC-001 matches two words (replaced tier); the only in-force match is
        # one word, so DEC-001 is quoted and its replacement DEC-002 is itself
        # replaced - the chain must be said.
        self.assertEqual(hit["snippet"]["entry"], "DEC-001")
        self.assertEqual(hit["snippet"]["superseded_by"], "DEC-002")
        self.assertTrue(hit["snippet"]["superseded_target_replaced"])
        code, text, err = self.make("search", "zebra RAM", "--scope", "decisions")
        self.assertEqual(code, 0, err)
        self.assertIn("replaced by DEC-002, itself replaced", text)

    def test_decisions_search_names_several_replacements(self):
        path = self.root / "wiki" / "decisions.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(
            text.replace("Superseded by DEC-999", "Superseded by DEC-002 and DEC-003"),
            encoding="utf-8",
        )
        code, out, err = self.make("decisions", "search", "spill", "--json")
        self.assertEqual(code, 0, err)
        hit = next(r for r in json.loads(out)["results"] if r["id"] == "DEC-005")
        self.assertEqual(hit["superseded_by"], "DEC-002, DEC-003")
        code, text, err = self.make("decisions", "search", "spill")
        self.assertEqual(code, 0, err)
        self.assertIn("[superseded by DEC-002, DEC-003]", text)


if __name__ == "__main__":
    unittest.main()
