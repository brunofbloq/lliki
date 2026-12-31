"""Phase 2 characterization tests for the shared front-matter compatibility layer.

Fixtures and expectations come from the Phase 0 read-only baseline
(``goldens/frontmatter-matrix.json``, 31 cases, baseline ``1abb241``). The only
intended Phase 2 change is UTF-8 BOM recognition: ``utf8-bom`` and ``bom-crlf``
now parse in all three legacy readers (tasks, indexing, doctor) like their
BOM-free twins. Every non-BOM case and the BOM-prefixed empty block keep the
exact legacy output or error (empty/unclosed front matter, duplicate-key
precedence, quotes, lists, inline comments, block scalars, invalid UTF-8,
closing delimiter without newline, leading blank line, front matter not first).
"""
from __future__ import annotations

import runpy
import tempfile
import unittest
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import doctor, frontmatter, indexing, tasks

KEYS = ("id", "title", "status", "priority", "updated", "private", "tags", "type")
BOM = b"\xef\xbb\xbf"


def enc(text: str, *, bom: bool = False, crlf: bool = False) -> bytes:
    if crlf:
        text = text.replace("\n", "\r\n")
    data = text.encode("utf-8")
    return (BOM + data) if bom else data


# Byte-for-byte copies of the Phase 0 fixture set (31 cases).
CASES = {
    "plain-unquoted": enc("---\nid: TASK-900\ntype: task\ntitle: Plain unquoted title\nstatus: planned\npriority: normal\nupdated: 2026-01-01\nprivate: false\ntags: [alpha, beta]\n---\n# Body\n"),
    "utf8-bom": enc("---\nid: TASK-900\ntitle: BOM title\nstatus: active\nprivate: false\ntags: [alpha, beta]\n---\n# Body\n", bom=True),
    "crlf": enc("---\nid: TASK-900\ntitle: CRLF title\nstatus: active\nprivate: false\ntags: [alpha, beta]\n---\n# Body\n", crlf=True),
    "bom-crlf": enc("---\nid: TASK-900\ntitle: BOM CRLF title\nstatus: active\nprivate: false\ntags: [alpha, beta]\n---\n# Body\n", bom=True, crlf=True),
    "double-quoted": enc('---\nid: "TASK-901"\ntitle: "Quoted double"\nstatus: "active"\npriority: "high"\nprivate: "true"\ntags: ["alpha", "beta"]\n---\n# Body\n'),
    "single-quoted": enc("---\nid: 'TASK-902'\ntitle: 'Single quoted'\nstatus: 'planned'\npriority: 'low'\nprivate: 'yes'\ntags: ['alpha']\n---\n# Body\n"),
    "escaped-double-quote": enc('---\ntitle: "He said \\"hi\\""\nstatus: planned\n---\n# Body\n'),
    "single-doubled-quote": enc("---\ntitle: 'It''s fine'\nstatus: planned\n---\n# Body\n"),
    "flow-list": enc('---\nid: TASK-903\ntitle: Flow list\ntags: ["a,b", "beta gamma", delta]\nstatus: planned\n---\n# Body\n'),
    "block-list": enc('---\nid: TASK-904\ntitle: Block list\ntags:\n  - alpha\n  - "beta gamma"\nstatus: planned\n---\n# Body\n'),
    "inline-comments": enc('---\nstatus: active # trailing comment\ntitle: "Quoted # not comment"\ntags: [alpha] # list comment\nprivate: true # yes\n---\n# Body\n'),
    "unquoted-inline-comment": enc("---\ntitle: Unquoted title # comment\nstatus: planned # note\n---\n# Body\n"),
    "empty-frontmatter": enc("---\n---\n# Body\n"),
    "empty-frontmatter-crlf": enc("---\n---\n# Body\n", crlf=True),
    "unclosed-frontmatter": enc("---\nid: TASK-905\ntitle: Broken\nstatus: active\n# Body without close\n"),
    "no-frontmatter": enc("# Just body\n\nNo front matter here.\n"),
    "closing-no-newline": enc("---\ntitle: No trailing newline\nstatus: planned\n---"),
    "leading-blank-line": enc("\n---\ntitle: Leading blank\nstatus: planned\n---\n# Body\n"),
    "empty-values": enc("---\nid:\ntitle:\nstatus:\nprivate:\ntags: []\n---\n# Body\n"),
    "flow-quoted-commas": enc('---\ntitle: Quoted commas\ntags: ["a,b", "c d", e]\n---\n# Body\n'),
    "colon-in-value": enc("---\ntitle: Hello: world\nstatus: planned\n---\n# Body\n"),
    "spaced-delimiter": enc("---   \ntitle: Spaced delimiter\nstatus: planned\n---   \n# Body\n"),
    "comment-line-in-fm": enc("---\n# comment line\ntitle: With comment line\nstatus: planned\n---\n# Body\n"),
    "private-yes": enc("---\ntitle: Private yes\nprivate: yes\nstatus: planned\n---\n# Body\n"),
    "private-TRUE-upper": enc("---\ntitle: Private upper\nprivate: TRUE\nstatus: planned\n---\n# Body\n"),
    "duplicate-key": enc("---\ntitle: First title\ntitle: Second title\nstatus: planned\n---\n# Body\n"),
    "block-scalar": enc("---\ntitle: |\n  line one\n  line two\nstatus: planned\n---\n# Body\n"),
    "bom-empty-frontmatter": (BOM + b"---\n---\n# Body\n"),
    "frontmatter-not-at-start": enc("Intro text\n---\ntitle: Later block\nstatus: planned\n---\n# Body\n"),
    "invalid-utf8": b"---\ntitle: Bad \xff\nstatus: planned\n---\n# Body\n",
    "empty-file": b"",
}

# Expected capture from each legacy reader: {"ok": True, "value": ...} or
# {"ok": False, "error_type": ...}. Non-BOM rows match the Phase 0 golden
# verbatim; only the utf8-bom and bom-crlf rows differ (now recognized).
EXPECTED = {
    'plain-unquoted': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-900', 'title': 'Plain unquoted title', 'status': 'planned', 'priority': 'normal', 'updated': '2026-01-01', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-900', 'type': 'task', 'title': 'Plain unquoted title', 'status': 'planned', 'priority': 'normal', 'updated': '2026-01-01', 'private': 'false', 'tags': '[alpha, beta]'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'Plain unquoted title', 'status': 'planned', 'priority': 'normal', 'updated': '2026-01-01', 'private': 'false', 'tags': '[alpha, beta]', 'type': 'task'}},
    },
    'utf8-bom': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-900', 'title': 'BOM title', 'status': 'active', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'BOM title', 'status': 'active', 'private': 'false', 'tags': '[alpha, beta]'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'BOM title', 'status': 'active', 'priority': None, 'updated': None, 'private': 'false', 'tags': '[alpha, beta]', 'type': None}},
    },
    'crlf': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-900', 'title': 'CRLF title', 'status': 'active', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'CRLF title', 'status': 'active', 'private': 'false', 'tags': '[alpha, beta]'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'CRLF title', 'status': 'active', 'priority': None, 'updated': None, 'private': 'false', 'tags': '[alpha, beta]', 'type': None}},
    },
    'bom-crlf': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-900', 'title': 'BOM CRLF title', 'status': 'active', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'BOM CRLF title', 'status': 'active', 'private': 'false', 'tags': '[alpha, beta]'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-900', 'title': 'BOM CRLF title', 'status': 'active', 'priority': None, 'updated': None, 'private': 'false', 'tags': '[alpha, beta]', 'type': None}},
    },
    'double-quoted': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-901', 'title': 'Quoted double', 'status': 'active', 'priority': 'high', 'updated': '', 'private': True}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-901', 'title': 'Quoted double', 'status': 'active', 'priority': 'high', 'private': 'true', 'tags': '["alpha", "beta"]'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-901', 'title': 'Quoted double', 'status': 'active', 'priority': 'high', 'updated': None, 'private': 'true', 'tags': '["alpha", "beta"]', 'type': None}},
    },
    'single-quoted': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-902', 'title': 'Single quoted', 'status': 'planned', 'priority': 'low', 'updated': '', 'private': True}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-902', 'title': 'Single quoted', 'status': 'planned', 'priority': 'low', 'private': 'yes', 'tags': "['alpha']"}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-902', 'title': 'Single quoted', 'status': 'planned', 'priority': 'low', 'updated': None, 'private': 'yes', 'tags': "['alpha']", 'type': None}},
    },
    'escaped-double-quote': {
        'tasks': {'ok': True, 'value': {'task_id': 'escaped-double-quote', 'title': 'He said \\"hi\\', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'He said \\"hi\\', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'He said \\"hi\\', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'single-doubled-quote': {
        'tasks': {'ok': True, 'value': {'task_id': 'single-doubled-quote', 'title': "It''s fine", 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': "It''s fine", 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': "It''s fine", 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'flow-list': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-903', 'title': 'Flow list', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-903', 'title': 'Flow list', 'tags': '["a,b", "beta gamma", delta]', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-903', 'title': 'Flow list', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': '["a,b", "beta gamma", delta]', 'type': None}},
    },
    'block-list': {
        'tasks': {'ok': True, 'value': {'task_id': 'TASK-904', 'title': 'Block list', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': 'TASK-904', 'title': 'Block list', 'tags': '', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': 'TASK-904', 'title': 'Block list', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': '', 'type': None}},
    },
    'inline-comments': {
        'tasks': {'ok': True, 'value': {'task_id': 'inline-comments', 'title': 'Quoted # not comment', 'status': 'active # trailing comment', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'status': 'active # trailing comment', 'title': 'Quoted # not comment', 'tags': '[alpha] # list comment', 'private': 'true # yes'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Quoted # not comment', 'status': 'active # trailing comment', 'priority': None, 'updated': None, 'private': 'true # yes', 'tags': '[alpha] # list comment', 'type': None}},
    },
    'unquoted-inline-comment': {
        'tasks': {'ok': True, 'value': {'task_id': 'unquoted-inline-comment', 'title': 'Unquoted title # comment', 'status': 'planned # note', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'Unquoted title # comment', 'status': 'planned # note'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Unquoted title # comment', 'status': 'planned # note', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'empty-frontmatter': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'empty-frontmatter-crlf': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'unclosed-frontmatter': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'no-frontmatter': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'closing-no-newline': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'leading-blank-line': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'empty-values': {
        'tasks': {'ok': True, 'value': {'task_id': '', 'title': '', 'status': '', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'id': '', 'title': '', 'status': '', 'private': '', 'tags': '[]'}},
        'indexing': {'ok': True, 'value': {'id': '', 'title': '', 'status': '', 'priority': None, 'updated': None, 'private': '', 'tags': '[]', 'type': None}},
    },
    'flow-quoted-commas': {
        'tasks': {'ok': True, 'value': {'task_id': 'flow-quoted-commas', 'title': 'Quoted commas', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'Quoted commas', 'tags': '["a,b", "c d", e]'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Quoted commas', 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': '["a,b", "c d", e]', 'type': None}},
    },
    'colon-in-value': {
        'tasks': {'ok': True, 'value': {'task_id': 'colon-in-value', 'title': 'Hello: world', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'Hello: world', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Hello: world', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'spaced-delimiter': {
        'tasks': {'ok': True, 'value': {'task_id': 'spaced-delimiter', 'title': 'Spaced delimiter', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'Spaced delimiter', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Spaced delimiter', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'comment-line-in-fm': {
        'tasks': {'ok': True, 'value': {'task_id': 'comment-line-in-fm', 'title': 'With comment line', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'With comment line', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'With comment line', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'private-yes': {
        'tasks': {'ok': True, 'value': {'task_id': 'private-yes', 'title': 'Private yes', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': True}},
        'doctor': {'ok': True, 'value': {'title': 'Private yes', 'private': 'yes', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Private yes', 'status': 'planned', 'priority': None, 'updated': None, 'private': 'yes', 'tags': None, 'type': None}},
    },
    'private-TRUE-upper': {
        'tasks': {'ok': True, 'value': {'task_id': 'private-TRUE-upper', 'title': 'Private upper', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': True}},
        'doctor': {'ok': True, 'value': {'title': 'Private upper', 'private': 'TRUE', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'Private upper', 'status': 'planned', 'priority': None, 'updated': None, 'private': 'TRUE', 'tags': None, 'type': None}},
    },
    'duplicate-key': {
        'tasks': {'ok': True, 'value': {'task_id': 'duplicate-key', 'title': 'Second title', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': 'Second title', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': 'First title', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'block-scalar': {
        'tasks': {'ok': True, 'value': {'task_id': 'block-scalar', 'title': '|', 'status': 'planned', 'priority': 'normal', 'updated': '', 'private': False}},
        'doctor': {'ok': True, 'value': {'title': '|', 'status': 'planned'}},
        'indexing': {'ok': True, 'value': {'id': None, 'title': '|', 'status': 'planned', 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'bom-empty-frontmatter': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'frontmatter-not-at-start': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'invalid-utf8': {
        'tasks': {'ok': False, 'error_type': 'UnicodeDecodeError'},
        'doctor': {'ok': False, 'error_type': 'UnicodeDecodeError'},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
    'empty-file': {
        'tasks': {'ok': True, 'value': None},
        'doctor': {'ok': True, 'value': None},
        'indexing': {'ok': True, 'value': {'id': None, 'title': None, 'status': None, 'priority': None, 'updated': None, 'private': None, 'tags': None, 'type': None}},
    },
}


def _capture(fn):
    try:
        return {"ok": True, "value": fn()}
    except Exception as exc:
        return {"ok": False, "error_type": type(exc).__name__}


def _task_value(path: Path):
    record = tasks.parse_frontmatter(path)
    if record is None:
        return None
    return {
        "task_id": record.task_id,
        "title": record.title,
        "status": record.status,
        "priority": record.priority,
        "updated": record.updated,
        "private": record.private,
    }


def _readers(path: Path):
    return {
        "tasks": _capture(lambda: _task_value(path)),
        "doctor": _capture(lambda: doctor._frontmatter_data(path)),
        "indexing": _capture(lambda: {
            key: indexing.frontmatter_value(indexing._read_text(path), key)
            for key in KEYS
        }),
    }


class FrontmatterCompatibilityMatrixTests(unittest.TestCase):
    def test_all_31_phase0_cases_match_characterization_matrix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, data in CASES.items():
                path = root / f"{name}.md"
                path.write_bytes(data)
                with self.subTest(case=name):
                    self.assertEqual(_readers(path), EXPECTED[name])

    def test_bom_and_bom_crlf_now_parse_in_all_three_readers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, title in (("utf8-bom", "BOM title"), ("bom-crlf", "BOM CRLF title")):
                path = root / f"{name}.md"
                path.write_bytes(CASES[name])
                with self.subTest(case=name):
                    self.assertEqual(tasks.parse_frontmatter(path).title, title)
                    self.assertEqual(doctor._frontmatter_data(path)["title"], title)
                    self.assertEqual(
                        indexing.frontmatter_value(indexing._read_text(path), "title"), title
                    )

    def test_bom_empty_frontmatter_keeps_the_legacy_empty_block_result(self):
        # Stripping the BOM only makes the block visible to the legacy regex;
        # the legacy empty-front-matter result (None) is preserved.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("empty-frontmatter", "empty-frontmatter-crlf", "bom-empty-frontmatter"):
                path = root / f"{name}.md"
                path.write_bytes(CASES[name])
                with self.subTest(case=name):
                    self.assertIsNone(tasks.parse_frontmatter(path))
                    self.assertIsNone(doctor._frontmatter_data(path))
                    self.assertIsNone(
                        indexing.frontmatter_value(indexing._read_text(path), "title")
                    )

    def test_invalid_utf8_still_raises_in_tasks_and_doctor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid-utf8.md"
            path.write_bytes(CASES["invalid-utf8"])
            with self.assertRaises(UnicodeDecodeError):
                tasks.parse_frontmatter(path)
            with self.assertRaises(UnicodeDecodeError):
                doctor._frontmatter_data(path)
            self.assertIsNone(indexing.frontmatter_value(indexing._read_text(path), "title"))


class LegacyBlockHelperTests(unittest.TestCase):
    def test_returns_block_text_only(self):
        self.assertEqual(frontmatter.legacy_block("---\ntitle: x\n---\nbody\n"), "title: x")

    def test_strips_one_leading_bom_only(self):
        self.assertEqual(frontmatter.legacy_block("\ufeff---\ntitle: x\n---\n"), "title: x")
        # A second BOM is content, not another BOM; matches frontmatter.locate().
        self.assertIsNone(frontmatter.legacy_block("\ufeff\ufeff---\ntitle: x\n---\n"))

    def test_recognizes_legacy_crlf_block(self):
        block = frontmatter.legacy_block("---\r\ntitle: x\r\n---\r\n")
        self.assertEqual(block.splitlines(), ["title: x"])
        self.assertEqual(
            frontmatter.legacy_block("\ufeff---\r\ntitle: x\r\n---\r\n").splitlines(),
            ["title: x"],
        )

    def test_preserves_legacy_rejections(self):
        for text in (
            "",
            "---\n---\n",
            "---\nunclosed\n",
            "\n---\ntitle: x\n---\n",
            "body\n---\ntitle: x\n---\n",
        ):
            with self.subTest(text=text):
                self.assertIsNone(frontmatter.legacy_block(text))


if __name__ == "__main__":
    unittest.main()
