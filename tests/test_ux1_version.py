"""LLIKI-093 package 3: one version source for every interface (BF01)."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

import lliki
from lliki import _version
from lliki.branding import render_welcome
from lliki.cli import main

SRC = Path(lliki.__file__).resolve().parent
REPO = SRC.parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[.+-]\w+)*$")


def cli(*argv: str):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue().strip(), err.getvalue()


def fake_distribution(version: str, files):
    """A stand-in for importlib.metadata.Distribution."""
    return SimpleNamespace(
        version=version,
        files=[PurePosixPath(name) for name in files],
        locate_file=lambda entry: Path(SRC.parent) / str(entry),
    )


class EveryInterfaceReportsTheSameVersionTests(unittest.TestCase):
    def test_all_interfaces_agree(self):
        expected = lliki.__version__
        self.assertRegex(expected, SEMVER)
        self.assertEqual(_version.get_version(), expected)
        self.assertEqual(cli("version"), (0, f"lliki {expected}", ""))
        self.assertEqual(cli("--version"), (0, f"lliki {expected}", ""))
        self.assertIn(f"Version: {expected}", render_welcome(100).splitlines())
        code, out, _ = cli("version", "--contract", "--json")
        self.assertEqual(json.loads(out)["version"], expected)
        self.assertIn(f"lliki {expected}", cli("version", "--contract")[1])

    def test_version_json_is_a_stable_document_and_respects_output_flags(self):
        expected = lliki.__version__
        code, out, err = cli("version", "--json")
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data, {
            "schema_version": lliki.JSON_SCHEMA_VERSION,
            "version": expected,
            "extension_contract": lliki.EXTENSION_CONTRACT_VERSION,
        })
        self.assertEqual(cli("version", "--contract", "--json")[1], out)
        code, pretty, err = cli("version", "--json", "--pretty")
        self.assertEqual((code, err), (0, ""))
        self.assertGreater(len(pretty.splitlines()), 1)
        self.assertEqual(json.loads(pretty), data)
        self.assertEqual(cli("version", "--json", "--no-json"), (0, f"lliki {expected}", ""))

    def test_a_real_process_agrees_too(self):
        env = dict(os.environ, PYTHONPATH=str(SRC.parent), PYTHONUTF8="1", LLIKI_NO_BANNER="1")
        outputs = {
            argv[0]: subprocess.run([sys.executable, "-m", "lliki", *argv], capture_output=True, text=True, env=env).stdout.strip()
            for argv in (["version"], ["--version"])
        }
        self.assertEqual(outputs, {"version": f"lliki {lliki.__version__}", "--version": f"lliki {lliki.__version__}"})

    def test_banner_reads_the_package_attribute_not_a_copy(self):
        with mock.patch("lliki.branding.VERSION", "9.9.9"):
            self.assertIn("Version: 9.9.9", render_welcome(100))

    def test_no_hardcoded_version_remains_in_the_sources(self):
        init = (SRC / "__init__.py").read_text(encoding="utf-8")
        self.assertNotRegex(init, r"__version__\s*=\s*[\"']")
        for path in sorted(SRC.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r"""^\s*(?:__version__|VERSION)\s*=\s*["']\d+\.\d+""", text, re.MULTILINE):
                self.fail(f"hardcoded version in {path.relative_to(REPO)}: {match.group(0).strip()}")

    @unittest.skipUnless((REPO / "pyproject.toml").is_file() and SRC.parent.name == "src", "not a source checkout")
    def test_version_equals_pyproject_in_a_source_checkout(self):
        declared = _version.read_pyproject_version(REPO / "pyproject.toml")
        self.assertRegex(declared or "", SEMVER)
        self.assertEqual(lliki.__version__, declared)

    def test_pyproject_declares_the_version_exactly_once(self):
        path = REPO / "pyproject.toml"
        if not path.is_file():
            self.skipTest("not a source checkout")
        self.assertEqual(len(re.findall(r"(?m)^version\s*=", path.read_text(encoding="utf-8-sig"))), 1)


class GetVersionResolutionTests(unittest.TestCase):
    def test_an_installed_distribution_that_provides_this_package_wins(self):
        dist = fake_distribution("1.2.3", ["lliki/__init__.py", "lliki/cli.py"])
        with mock.patch.object(_version, "_distribution", return_value=dist), \
                mock.patch.object(_version, "_source_checkout_version", return_value="7.7.7"):
            self.assertEqual(_version.get_version(), "1.2.3")

    def test_stale_metadata_of_an_editable_or_foreign_install_loses_to_the_source_tree(self):
        editable = fake_distribution("0.4.0", ["__editable__.lliki.pth"])  # lists no lliki/__init__.py
        elsewhere = SimpleNamespace(
            version="0.4.0",
            files=[PurePosixPath("lliki/__init__.py")],
            locate_file=lambda entry: Path("C:/somewhere/else") / str(entry),
        )
        for dist in (editable, elsewhere):
            with mock.patch.object(_version, "_distribution", return_value=dist), \
                    mock.patch.object(_version, "_source_checkout_version", return_value="1.0.0"):
                self.assertEqual(_version.get_version(), "1.0.0")

    def test_missing_metadata_falls_back_to_pyproject_then_unknown(self):
        with mock.patch.object(_version, "_distribution", return_value=None):
            with mock.patch.object(_version, "_source_checkout_version", return_value="1.0.0"):
                self.assertEqual(_version.get_version(), "1.0.0")
            with mock.patch.object(_version, "_source_checkout_version", return_value=None):
                self.assertEqual(_version.get_version(), _version.UNKNOWN_VERSION)

    def test_a_foreign_distribution_is_the_last_resort_before_unknown(self):
        dist = fake_distribution("0.4.0", ["__editable__.lliki.pth"])
        with mock.patch.object(_version, "_distribution", return_value=dist), \
                mock.patch.object(_version, "_source_checkout_version", return_value=None):
            self.assertEqual(_version.get_version(), "0.4.0")

    def test_broken_metadata_never_crashes(self):
        class Broken:
            files = None

            def locate_file(self, entry):
                raise OSError("boom")

            @property
            def version(self):
                raise RuntimeError("bad metadata")

        with mock.patch.object(_version, "_distribution", return_value=Broken()), \
                mock.patch.object(_version, "_source_checkout_version", return_value=None):
            self.assertEqual(_version.get_version(), _version.UNKNOWN_VERSION)

    def test_distribution_lookup_failure_is_swallowed(self):
        with mock.patch("importlib.metadata.distribution", side_effect=RuntimeError("no metadata")):
            self.assertIsNone(_version._distribution())

    def test_the_stale_editable_install_of_the_machine_does_not_leak_in(self):
        # Whatever lliki distribution this interpreter has installed (an old
        # editable one is common during development), this checkout reports its own version.
        if not (SRC.parent.name == "src" and (REPO / "pyproject.toml").is_file()):
            self.skipTest("not a source checkout")
        self.assertEqual(lliki.__version__, _version.read_pyproject_version(REPO / "pyproject.toml"))


class ReadPyprojectVersionTests(unittest.TestCase):
    def read(self, text: str, *, bom: bool = False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pyproject.toml"
            path.write_bytes((("\ufeff" if bom else "") + text).encode("utf-8"))
            return _version.read_pyproject_version(path)

    def test_reads_the_project_table_version(self):
        self.assertEqual(self.read('[project]\nname = "lliki"\nversion = "1.0.0"\n'), "1.0.0")
        self.assertEqual(self.read("[project]\nname = 'lliki'\nversion='1.0.0rc1'\n"), "1.0.0rc1")

    def test_tolerates_a_utf8_bom(self):
        self.assertEqual(self.read('[project]\nname = "lliki"\nversion = "1.0.0"\n', bom=True), "1.0.0")

    def test_ignores_other_tables_and_other_projects(self):
        self.assertIsNone(self.read('[tool.x]\nversion = "5.0.0"\n[project]\nname = "lliki"\n'))
        self.assertIsNone(self.read('[project]\nname = "someone-else"\nversion = "5.0.0"\n'))
        self.assertEqual(self.read('[tool.x]\nversion = "5.0.0"\n[project]\nname = "lliki"\nversion = "1.0.0"\n'), "1.0.0")

    def test_missing_or_unreadable_files_return_none(self):
        self.assertIsNone(_version.read_pyproject_version(Path(tempfile.gettempdir()) / "definitely-missing" / "pyproject.toml"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pyproject.toml"
            path.write_bytes(b"\xff\xfe\x00bad")
            self.assertIsNone(_version.read_pyproject_version(path))


if __name__ == "__main__":
    unittest.main()
