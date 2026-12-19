"""LLIKI-070 / F05: user configuration, template library and precedence."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from lliki.cli import main
from lliki.core import config as cfg
from lliki.core import doctemplates as dtpl
from lliki.core.bootstrap import initialize_repository
from lliki.core.models import SetupConfig


def run(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class IsolatedHome(unittest.TestCase):
    """Each test gets its own LLIKI_HOME and an initialized repository."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.home = base / "home"
        self.root = base / "repo"
        self.root.mkdir()
        patcher = mock.patch.dict(os.environ, {"LLIKI_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("LLIKI_TEMPLATE_DIR", None)
        initialize_repository(self.root, SetupConfig(), interactive=False, yes=True)


class ConfigLocationTests(unittest.TestCase):
    def test_lliki_home_overrides_everything(self):
        env = {"LLIKI_HOME": "/custom/lliki", "XDG_CONFIG_HOME": "/xdg", "APPDATA": "C:\\Roaming"}
        for platform in ("linux", "darwin", "win32"):
            self.assertEqual(cfg.user_dir(env, platform), Path("/custom/lliki"))

    def test_linux_honours_explicit_xdg_only(self):
        self.assertEqual(cfg.user_dir({"XDG_CONFIG_HOME": "/xdg"}, "linux"), Path("/xdg") / "lliki")
        self.assertEqual(cfg.user_dir({}, "linux"), Path.home() / ".config" / "lliki")
        # a relative XDG_CONFIG_HOME is invalid per the XDG spec and ignored
        self.assertEqual(cfg.user_dir({"XDG_CONFIG_HOME": "rel"}, "linux"), Path.home() / ".config" / "lliki")

    def test_macos_location(self):
        self.assertEqual(cfg.user_dir({}, "darwin"), Path.home() / "Library" / "Application Support" / "lliki")

    def test_windows_uses_appdata_and_keeps_backslash_paths(self):
        appdata = "C:\\Users\\Ana Silva\\AppData\\Roaming"
        self.assertEqual(cfg.user_dir({"APPDATA": appdata}, "win32"), Path(appdata) / "lliki")
        fallback = cfg.user_dir({"USERPROFILE": "C:\\Users\\Ana Silva"}, "win32")
        self.assertEqual(fallback, Path("C:\\Users\\Ana Silva") / "AppData" / "Roaming" / "lliki")


class ConfigTests(IsolatedHome):
    def test_missing_file_gives_defaults(self):
        config = cfg.load_config()
        self.assertEqual(config["tasks"], {"prefix": "TASK", "index_width": 3})
        self.assertTrue(config["documents"]["notes"]["private"])
        self.assertFalse(config["documents"]["notes"]["auto_index"])
        self.assertTrue(config["documents"]["tasks"]["auto_index"])

    def test_user_values_override_defaults_and_keep_siblings(self):
        self.home.mkdir(parents=True)
        (self.home / "config.json").write_text(
            json.dumps({"schema_version": 1, "documents": {"notes": {"private": False}}, "tasks": {"prefix": "BUG"}}),
            encoding="utf-8",
        )
        config = cfg.load_config()
        self.assertFalse(config["documents"]["notes"]["private"])
        self.assertEqual(config["documents"]["notes"]["filename_pattern"], "{date}-{slug}.md")
        self.assertEqual(config["tasks"], {"prefix": "BUG", "index_width": 3})

    def test_bom_is_tolerated(self):
        self.home.mkdir(parents=True)
        (self.home / "config.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"schema_version": 1}).encode())
        self.assertEqual(cfg.load_config()["tasks"]["prefix"], "TASK")

    def test_invalid_json_and_values_are_reported_not_ignored(self):
        self.home.mkdir(parents=True)
        path = self.home / "config.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(cfg.ConfigError):
            cfg.load_config()
        path.write_text(json.dumps({"schema_version": 1, "tasks": {"prefix": "9bad", "index_width": 0}}), encoding="utf-8")
        with self.assertRaises(cfg.ConfigError) as caught:
            cfg.load_config()
        self.assertIn("prefix", str(caught.exception))
        self.assertIn("index_width", str(caught.exception))
        code, out, _ = run("config", "validate")
        self.assertEqual(code, 2)
        self.assertIn("ERROR", out)

    def test_validate_catches_bad_patterns_types_and_future_schema(self):
        errors, warnings = cfg.validate_config({
            "schema_version": 2,
            "documents": {"notes": {"filename_pattern": "../{slug}.md", "private": "yes", "extra": 1}, "wat": {}},
            "mystery": 1,
        })
        text = "\n".join(errors)
        self.assertIn("schema_version", text)
        self.assertIn("filename_pattern", text)
        self.assertIn("private", text)
        self.assertEqual(len(warnings), 3)
        self.assertIn("unknown placeholder", cfg.check_filename_pattern("{nope}.md"))
        self.assertIsNone(cfg.check_filename_pattern("{id}-{slug}.md"))

    def test_cli_set_show_path_validate_roundtrip(self):
        code, out, _ = run("config", "path")
        self.assertEqual((code, out.strip()), (0, str(self.home / "config.json")))
        self.assertEqual(run("config", "set", "tasks.prefix", "FEAT")[0], 0)
        self.assertEqual(run("config", "set", "documents.notes.private", "false")[0], 0)
        self.assertEqual(run("config", "set", "tasks.index_width", "4")[0], 0)
        code, out, _ = run("config", "show")
        shown = json.loads(out)
        self.assertEqual(shown["tasks"], {"prefix": "FEAT", "index_width": 4})
        self.assertFalse(shown["documents"]["notes"]["private"])
        self.assertEqual(run("config", "validate")[0], 0)
        self.assertEqual(json.loads(run("config", "show", "--json")[1])["exists"], True)
        # invalid values and unknown keys are refused and leave the file untouched
        before = (self.home / "config.json").read_text(encoding="utf-8")
        self.assertEqual(run("config", "set", "tasks.prefix", "no way")[0], 2)
        self.assertEqual(run("config", "set", "tasks.bogus", "1")[0], 2)
        self.assertEqual(run("config", "set", "schema_version", "5")[0], 2)
        self.assertEqual((self.home / "config.json").read_text(encoding="utf-8"), before)

    def test_config_init_never_overwrites(self):
        self.assertEqual(run("config", "init")[0], 0)
        path = self.home / "config.json"
        path.write_text(json.dumps({"schema_version": 1, "tasks": {"prefix": "KEEP"}}), encoding="utf-8")
        code, out, _ = run("config", "init")
        self.assertIn("Already exists", out)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["tasks"]["prefix"], "KEEP")

    def test_config_and_templates_survive_update(self):
        run("config", "set", "tasks.prefix", "KEEP")
        dtpl.create_template(self.root, "note", "mine", "---\ntype: note\n---\n# {title}\n")
        code, _, _ = run("update", "--root", str(self.root))
        self.assertIn(code, (0, 2))
        self.assertEqual(cfg.load_config()["tasks"]["prefix"], "KEEP")
        self.assertTrue((self.home / "templates" / "notes" / "mine.md").exists())

    def test_cleanup_retention_comes_from_config_unless_overridden(self):
        from lliki import cli

        self.assertEqual(cli._retention_days(None), 7.0)
        run("config", "set", "backups.retention_days", "3")
        self.assertEqual(cli._retention_days(None), 3.0)
        self.assertEqual(cli._retention_days(1.5), 1.5)


class TemplateTests(IsolatedHome):
    def test_new_creates_scaffold_without_overwriting(self):
        code, out, _ = run("templates", "new", "note", "meeting2", "--root", str(self.root))
        self.assertEqual(code, 0)
        created = self.home / "templates" / "notes" / "meeting2.md"
        self.assertTrue(created.exists())
        self.assertIn("{title}", created.read_text(encoding="utf-8"))
        created.write_text("---\ntype: note\n---\nMINE {title}\n", encoding="utf-8")
        code, _, err = run("templates", "new", "note", "meeting2", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("Refusing to overwrite", err)
        self.assertIn("MINE", created.read_text(encoding="utf-8"))

    def test_new_from_file_and_import_and_repo_location(self):
        source = self.root / "bug.md"
        source.write_text("---\nid: \"{id}\"\ntype: task\ntitle: \"{title}\"\n---\n# Bug\n{body}\n", encoding="utf-8")
        self.assertEqual(run("templates", "import", "task", "bug2", str(source), "--root", str(self.root))[0], 0)
        self.assertTrue((self.home / "templates" / "tasks" / "bug2.md").exists())
        self.assertEqual(run("templates", "import", "task", "bug2", str(source), "--root", str(self.root))[0], 2)
        self.assertEqual(run("templates", "import", "task", "bug3", str(source), "--repo", "--root", str(self.root))[0], 0)
        self.assertTrue((self.root / "wiki/templates/tasks/bug3.md").exists())
        self.assertEqual(run("templates", "new", "note", "n1", "--file", str(source), "--root", str(self.root))[0], 0)

    def test_placeholder_and_type_validation_refuses_bad_templates(self):
        bad = self.root / "bad.md"
        bad.write_text("---\ntype: note\n---\n# {titel}\n", encoding="utf-8")
        code, _, err = run("templates", "import", "note", "bad", str(bad), "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("{titel}", err)
        self.assertFalse((self.home / "templates" / "notes" / "bad.md").exists())
        no_id = self.root / "noid.md"
        no_id.write_text("---\ntype: task\n---\n# x\n", encoding="utf-8")
        self.assertEqual(run("templates", "import", "task", "noid", str(no_id), "--root", str(self.root))[0], 2)
        self.assertEqual(run("templates", "new", "note", "Bad Name", "--root", str(self.root))[0], 2)
        self.assertEqual(run("templates", "new", "novel", "x", "--root", str(self.root))[0], 2)

    def test_validate_reports_broken_user_and_repo_templates(self):
        user = self.home / "templates" / "notes"
        user.mkdir(parents=True)
        (user / "oops.md").write_text("# {nope}\n", encoding="utf-8")
        repo = self.root / "wiki" / "templates" / "tasks"
        repo.mkdir(parents=True)
        (repo / "plain.md").write_text("no front matter {title}\n", encoding="utf-8")
        code, out, _ = run("templates", "validate", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("oops.md", out)
        self.assertIn("plain.md", out)

    def test_validate_flags_dangling_default_in_config(self):
        run("config", "set", "documents.notes.default_template", "ghost")
        code, out, _ = run("templates", "validate", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("ghost", out)

    def test_set_default_requires_existing_template_and_persists(self):
        self.assertEqual(run("templates", "set-default", "note", "ghost", "--root", str(self.root))[0], 2)
        self.assertEqual(run("templates", "set-default", "note", "meeting", "--root", str(self.root))[0], 0)
        self.assertEqual(cfg.load_config()["documents"]["notes"]["default_template"], "meeting")

    def test_list_and_path(self):
        run("templates", "new", "note", "mine", "--root", str(self.root))
        (self.root / "wiki/templates/notes").mkdir(parents=True)
        (self.root / "wiki/templates/notes/team.md").write_text("---\ntype: note\n---\n# {title}\n", encoding="utf-8")
        rows = json.loads(run("templates", "list", "note", "--json", "--root", str(self.root))[1])
        by_name = {r["name"]: r["level"] for r in rows}
        self.assertEqual(by_name, {"default": "built-in", "meeting": "built-in", "mine": "user", "team": "repository"})
        self.assertEqual(run("templates", "path", "note")[1].strip(), str(self.home / "templates" / "notes"))
        self.assertEqual(
            Path(run("templates", "path", "--repo", "--root", str(self.root))[1].strip()).resolve(),
            (self.root / "wiki" / "templates").resolve(),
        )

    def test_repository_templates_are_not_indexed_as_wiki_pages(self):
        (self.root / "wiki/templates/notes").mkdir(parents=True)
        (self.root / "wiki/templates/notes/team.md").write_text("---\ntype: note\n---\n# {title}\n", encoding="utf-8")
        run("index", "--root", str(self.root))
        self.assertFalse((self.root / "wiki/templates/templates-index.md").exists())
        self.assertFalse((self.root / "wiki/templates/notes/notes-index.md").exists())
        self.assertNotIn("templates", (self.root / "wiki/wiki-index.md").read_text(encoding="utf-8").split("lliki:generated:start")[1])

    def test_existing_template_pack_commands_still_work(self):
        self.assertEqual(run("templates", "validate")[0], 0)
        self.assertEqual(run("templates", "diff", "--root", str(self.root))[0], 0)


class ResolutionTests(IsolatedHome):
    """explicit > repository default > user default > pack > built-in."""

    def resolve(self, explicit=None):
        return dtpl.resolve(self.root, "note", explicit, cfg.load_config())

    def put(self, directory, name, marker):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{name}.md").write_text(f"---\ntype: note\n---\n{marker} {{title}}\n", encoding="utf-8")

    def test_built_in_is_the_last_level(self):
        res = self.resolve()
        self.assertEqual((res.name, res.level), ("default", "built-in"))

    def test_pack_overrides_built_in(self):
        pack = Path(self._tmp.name) / "pack"
        (pack / "content").mkdir(parents=True)
        (pack / "content" / "note.md").write_text("---\ntype: note\n---\nPACK {title}\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"LLIKI_TEMPLATE_DIR": str(pack)}):
            res = self.resolve()
        self.assertEqual(res.level, "pack")
        self.assertIn("PACK", res.text)

    def test_user_default_beats_pack_and_repository_default_beats_user_default(self):
        pack = Path(self._tmp.name) / "pack"
        (pack / "content").mkdir(parents=True)
        (pack / "content" / "note.md").write_text("PACK {title}\n", encoding="utf-8")
        self.put(self.home / "templates" / "notes", "mine", "USER")
        run("config", "set", "documents.notes.default_template", "mine")
        with mock.patch.dict(os.environ, {"LLIKI_TEMPLATE_DIR": str(pack)}):
            res = self.resolve()
            self.assertEqual((res.level, res.name), ("user-default", "mine"))
            self.assertIn("USER", res.text)
            self.put(self.root / "wiki/templates/notes", "default", "REPO")
            res = self.resolve()
            self.assertEqual(res.level, "repository-default")
            self.assertIn("REPO", res.text)
            self.put(self.root / "wiki/templates/notes", "other", "EXPLICIT")
            res = self.resolve("other")
            self.assertEqual(res.level, "explicit")
            self.assertIn("EXPLICIT", res.text)

    def test_explicit_name_prefers_repository_over_user_over_built_in(self):
        self.put(self.home / "templates" / "notes", "meeting", "USERMEET")
        self.assertIn("USERMEET", self.resolve("meeting").text)
        self.put(self.root / "wiki/templates/notes", "meeting", "REPOMEET")
        self.assertIn("REPOMEET", self.resolve("meeting").text)
        (self.root / "wiki/templates/notes/meeting.md").unlink()
        (self.home / "templates/notes/meeting.md").unlink()
        self.assertIn("## Attendees", self.resolve("meeting").text)

    def test_unknown_explicit_and_dangling_default_are_errors(self):
        with self.assertRaises(ValueError) as caught:
            self.resolve("ghost")
        self.assertIn("available", str(caught.exception))
        run("config", "set", "documents.notes.default_template", "ghost")
        with self.assertRaises(ValueError):
            self.resolve()

    def test_render_only_replaces_known_placeholders_once(self):
        text = dtpl.render('{title} {"a": 1} {unknown} {body}', {"title": "{body}", "body": "B"})
        self.assertEqual(text, '{body} {"a": 1} {unknown} B')


if __name__ == "__main__":
    unittest.main()
