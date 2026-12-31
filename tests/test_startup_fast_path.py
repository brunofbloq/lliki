"""P2-13: lazy imports and the startup fast path.

Two contracts are guarded here: importing ``lliki``/``lliki.cli`` does not pull
in the modules that dominate startup (version metadata, the HTTP client and
command-only helpers), and JSON/agent/non-TTY invocations never run the
interactive update check or write its cache.
"""
from __future__ import annotations

import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.cli import main

try:
    from wp03_support import IsolatedHome
except ImportError:  # pragma: no cover - imported from the repository root
    from tests.wp03_support import IsolatedHome

SRC = Path(__file__).resolve().parents[1] / "src"


class LazyImportTests(unittest.TestCase):
    def run_python(self, code: str):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        env.pop("LLIKI_NO_INPUT", None)
        return subprocess.run(
            [sys.executable, "-S", "-c", code], env=env, text=True, capture_output=True, check=False
        )

    def test_package_version_is_resolved_on_first_access(self):
        result = self.run_python(
            "import sys, lliki; "
            "assert '__version__' not in vars(lliki), 'version resolved eagerly'; "
            "assert 'importlib.metadata' not in sys.modules, 'metadata imported eagerly'; "
            "value = lliki.__version__; "
            "assert value, 'empty version'; "
            "assert vars(lliki)['__version__'] == value, 'version not cached'"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cli_import_skips_heavy_and_command_only_modules(self):
        result = self.run_python(
            "import sys, lliki.cli\n"
            "assert 'urllib.request' not in sys.modules, 'urllib.request imported eagerly'\n"
            "for name in ('lliki.core.contextexport', 'lliki.core.creation', "
            "'lliki.core.doctemplates', 'lliki.core.exploratory', 'lliki.core.notes', "
            "'lliki.core.learning'):\n"
            "    assert name not in sys.modules, name + ' imported eagerly'\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class UpdateSideEffectGuardTests(IsolatedHome):
    """The interactive update check may only run for a human terminal."""

    def run_tty(self, argv, *, env=None, tty=True):
        out = mock.MagicMock()
        out.isatty.return_value = tty
        patch_env = {"LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": ""}
        patch_env.update(env or {})
        with mock.patch.dict(os.environ, patch_env, clear=False), \
                mock.patch("lliki.cli.update_notice", return_value=None) as notice, \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            code = main(list(argv))
        return code, notice

    def test_json_command_on_a_tty_skips_the_update_check(self):
        code, notice = self.run_tty(["task", "list", "--json", "--root", str(self.root)], env={"LLIKI_NO_INPUT": ""})
        self.assertEqual(code, 0)
        notice.assert_not_called()

    def test_agent_command_on_a_tty_skips_the_update_check(self):
        code, notice = self.run_tty(["task", "list", "--root", str(self.root)], env={"LLIKI_NO_INPUT": "1"})
        self.assertEqual(code, 0)
        notice.assert_not_called()

    def test_non_interactive_flag_skips_the_update_check(self):
        argv = ["note", "-n", "# Non-interactive note", "--non-interactive", "--root", str(self.root)]
        code, notice = self.run_tty(argv)
        self.assertEqual(code, 0)
        notice.assert_not_called()

    def test_non_tty_command_skips_the_update_check(self):
        code, notice = self.run_tty(["task", "list", "--root", str(self.root)], tty=False)
        self.assertEqual(code, 0)
        notice.assert_not_called()

    def test_human_interactive_command_still_checks_for_updates(self):
        code, notice = self.run_tty(["task", "list", "--root", str(self.root)])
        self.assertEqual(code, 0)
        notice.assert_called_once()

    def test_guarded_commands_never_write_the_update_cache(self):
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.dict(os.environ, {"LLIKI_NO_INPUT": "", "LLIKI_NO_UPDATE_CHECK": ""}, clear=False):
            cache = Path(temp) / "update-check.json"
            out = mock.MagicMock()
            out.isatty.return_value = True
            for argv, env in (
                (["task", "list", "--json", "--root", str(self.root)], {"LLIKI_NO_INPUT": ""}),
                (["task", "list", "--root", str(self.root)], {"LLIKI_NO_INPUT": "1"}),
            ):
                with mock.patch.dict(os.environ, env, clear=False), \
                        mock.patch("lliki.core.updatecheck.cache_path", return_value=cache), \
                        mock.patch("sys.stdout", out):
                    self.assertEqual(main(list(argv)), 0)
            self.assertFalse(cache.exists())


if __name__ == "__main__":
    unittest.main()
