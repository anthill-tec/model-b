"""The two shipped release scripts, ``workflows-src/stamp_version.py`` and
``workflows-src/changelog_section.py`` (CR-MDB-068 §S3).

Contract: ``docs/changes/CR-MDB-068-release-and-ci-workflow-templates.md`` §S3, carrying
CR-MDB-067 §S1's ref and run-number grammar and its refusals.

Each script runs two ways, in a temp tree that is the working directory: loaded by path
(``importlib.util.spec_from_file_location`` as ``__main__`` with its argv) and as the CLI
(``python3 <script> ...``). The tree holds only the version sources a case names; the script itself
is read from ``workflows-src/``, so "nothing written" is every byte of the tree unchanged.

Class map:

- ``StampWithoutTargetsTest`` — ``stamp <ref> <run-number>`` checks the ref and the run number and
  prints ``X.Y.Z``, writing nothing; every CR-MDB-067 ref and run-number refusal.
- ``StampTargetsTest`` — ``stamp`` with ``pypi:.`` (static and hatch-dynamic), ``pypi:<sub>``,
  ``npm:.``, ``npm:<sub>`` and both: ``X.Y.Z.devN`` / ``X.Y.Z-dev.N`` written, only those values
  changed, ``X.Y.Z`` printed. CR-MDB-068 C5 RED (VERIFY F2/F3): CRLF sources and a
  ``__version__`` line with a trailing comment are stamped (and checked), each ``\r\n`` and the
  comment kept byte for byte.
- ``CheckTargetsTest`` — ``check <tag> <target>...`` passes, and fails naming each source whose
  version is not ``<tag>``, writing nothing.
- ``VersionSourceRefusalsTest`` — every §S3 refusal: exit 1, one stderr line naming the file,
  nothing written.
- ``ChangelogSectionScriptTest`` — today's behaviour on every CR-MDB-058 sample case.
- CR-MDB-071 §S1/§S2: ``CratesVersionSourceTest``, ``MavenVersionSourceTest``,
  ``CratesMavenStampTest``, ``CratesMavenCheckTest``, ``CratesMavenRefusalsTest``,
  ``ReadSubcommandTest`` and ``StampVersionTargetSurfacesTest`` — the ``crates`` and
  ``maven-central`` version sources under ``stamp``, ``check`` and the new ``read``.
- CR-MDB-084 §S5: ``ArduinoVersionSourceTest``, ``ArduinoStampTest``, ``ArduinoCheckTest``,
  ``ArduinoSourceRefusalsTest`` and ``ArduinoMalformedTargetTest`` — the ``arduino:<file>:<MACRO>``
  version source: its one ``#define <MACRO> "X..."`` line read (leading blanks, blanks after ``#``,
  a trailing comment, CRLF), checked, never stamped, and each refusal.
- ``WorkflowScriptsSourceTest`` — both: Python 3.12 syntax, stdlib imports, and docstrings saying
  the script is rendered into a project by ``modelb-axi`` and is not part of the ``modelb_axi``
  package.

Stdlib only.
"""

import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_pi_package import npm_semver

# ---- moved here 2026-12-19 from tests/test_release_rehearsal.py (deleted that day) ----

#: §S1 AC — refs of another form than ``release/X.Y.Z`` or ``hotfix/X.Y.Z``.
REFUSED_REFS = ("develop", "feature/x", "release/1.2", "release/v1.2.3", "release/01.2.3", "1.2.3")


#: §S1 AC — run numbers of another form than ``[1-9][0-9]*``.
REFUSED_RUNS = ("0", "-1", "x", "07")


# ---- moved here 2026-12-19 from tests/test_changelog_release_body.py (deleted that day) ----

PREAMBLE = (
    "# Changelog\n"
    "\n"
    "All notable changes to this project are documented in this file. The format is based on\n"
    "[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to\n"
    "[Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n"
    "\n"
)


#: Newest first; ``1.0.10`` above ``1.0.1``; compare links at the foot.
SAMPLE_WITH_LINKS = PREAMBLE + (
    "## [Unreleased]\n"
    "\n"
    "### Added\n"
    "\n"
    "- Work not yet released.\n"
    "\n"
    "## [1.0.10] - 2026-12-01\n"
    "\n"
    "### Fixed\n"
    "\n"
    "- The tenth patch.\n"
    "\n"
    "## [1.0.1] - 2026-11-01\n"
    "\n"
    "### Fixed\n"
    "\n"
    "- The first patch — its dash survives.\n"
    "\n"
    "## [1.0.0] - 2026-10-20\n"
    "\n"
    "### Upgrading\n"
    "\n"
    "Reinstall the package.\n"
    "\n"
    "### Added\n"
    "\n"
    "- The first release.\n"
    "\n"
    "## [1.0.0-rc1] - 2026-10-15\n"
    "\n"
    "### Added\n"
    "\n"
    "- The release candidate.\n"
    "\n"
    "[Unreleased]: https://example.invalid/compare/1.0.10...HEAD\n"
    "[1.0.10]: https://example.invalid/compare/1.0.1...1.0.10\n"
    "[1.0.1]: https://example.invalid/compare/1.0.0...1.0.1\n"
    "[1.0.0]: https://example.invalid/compare/1.0.0-rc1...1.0.0\n"
    "[1.0.0-rc1]: https://example.invalid/releases/tag/1.0.0-rc1\n"
)


#: ``1.0.0-rc1`` ABOVE ``1.0.0`` and ``1.0.1`` above ``1.0.10``, so a prefix match finds the wrong
#: section first; the last section runs to the end of the file (no compare links, trailing blanks).
SAMPLE_PREFIXES_FIRST = PREAMBLE + (
    "## [Unreleased]\n"
    "\n"
    "## [1.0.0-rc1] - 2026-10-15\n"
    "\n"
    "### Added\n"
    "\n"
    "- The release candidate.\n"
    "\n"
    "## [1.0.1] - 2026-11-01\n"
    "\n"
    "### Fixed\n"
    "\n"
    "- The first patch.\n"
    "\n"
    "## [1.0.10] - 2026-12-01\n"
    "\n"
    "### Fixed\n"
    "\n"
    "- The tenth patch.\n"
    "\n"
    "## [1.0.0] - 2026-10-20\n"
    "\n"
    "### Added\n"
    "\n"
    "- The final release, last in the file.\n"
    "\n"
    "\n"
)


#: An empty section, a ``###``-headings-only section, a good one, and an empty last section
#: before the compare links.
SAMPLE_EMPTY = PREAMBLE + (
    "## [Unreleased]\n"
    "\n"
    "## [1.3.0] - 2026-12-20\n"
    "\n"
    "\n"
    "## [1.2.0] - 2026-12-10\n"
    "\n"
    "### Added\n"
    "\n"
    "### Fixed\n"
    "   \n"
    "\n"
    "## [1.1.0] - 2026-12-01\n"
    "\n"
    "### Changed\n"
    "\n"
    "- A real entry.\n"
    "\n"
    "## [1.0.0] - 2026-10-20\n"
    "\n"
    "[Unreleased]: https://example.invalid/compare/1.3.0...HEAD\n"
    "[1.0.0]: https://example.invalid/releases/tag/1.0.0\n"
)


#: §S2's empty rule is "nothing but whitespace and ``###`` headings": a group heading is a line
#: matching ``^###(\s|$)`` — a bare ``###`` and a ``###`` followed by spaces only are headings, so a
#: body of them is empty; a ``#### Deep`` line is a level-4 heading, not a group heading, so it is
#: content and its section is printed.
SAMPLE_BARE_HEADINGS = PREAMBLE + (
    "## [Unreleased]\n"
    "\n"
    "## [2.2.0] - 2026-12-30\n"
    "\n"
    "###\n"
    "\n"
    "## [2.1.0] - 2026-12-25\n"
    "\n"
    "###   \n"
    "\n"
    "### Fixed\n"
    "\n"
    "## [2.0.1] - 2026-12-22\n"
    "\n"
    "### Added\n"
    "\n"
    "###\n"
    "\n"
    "## [2.0.0] - 2026-12-20\n"
    "\n"
    "### Added\n"
    "\n"
    "#### Deep\n"
    "\n"
    "[Unreleased]: https://example.invalid/compare/2.2.0...HEAD\n"
    "[2.0.0]: https://example.invalid/releases/tag/2.0.0\n"
)


#: (case, sample, tag, expected body) — the script prints the body and exits 0.
FOUND_CASES = (
    ("a middle section", SAMPLE_WITH_LINKS, "1.0.0",
     "### Upgrading\n\nReinstall the package.\n\n### Added\n\n- The first release."),
    ("1.0.1 beside 1.0.10 (1.0.10 above it)", SAMPLE_WITH_LINKS, "1.0.1",
     "### Fixed\n\n- The first patch — its dash survives."),
    ("1.0.10 beside 1.0.1", SAMPLE_WITH_LINKS, "1.0.10",
     "### Fixed\n\n- The tenth patch."),
    ("the last section before the compare links; a tag 1.0.0-rc1", SAMPLE_WITH_LINKS, "1.0.0-rc1",
     "### Added\n\n- The release candidate."),
    ("1.0.0 beside 1.0.0-rc1 (rc1 above it); the last section at end of file, no links",
     SAMPLE_PREFIXES_FIRST, "1.0.0",
     "### Added\n\n- The final release, last in the file."),
    ("a tag 1.0.0-rc1 with 1.0.0 below it", SAMPLE_PREFIXES_FIRST, "1.0.0-rc1",
     "### Added\n\n- The release candidate."),
    ("1.0.1 beside 1.0.10 (1.0.10 below it)", SAMPLE_PREFIXES_FIRST, "1.0.1",
     "### Fixed\n\n- The first patch."),
    ("a good section between empty ones", SAMPLE_EMPTY, "1.1.0",
     "### Changed\n\n- A real entry."),
    ("a #### line is content, not a ### group heading", SAMPLE_BARE_HEADINGS, "2.0.0",
     "### Added\n\n#### Deep"),
)


#: (case, sample, tag) — the script exits 1 naming the tag on stderr.
REFUSED_CASES = (
    ("a missing tag", SAMPLE_WITH_LINKS, "2.0.0"),
    ("a tag that is only a prefix of real labels", SAMPLE_WITH_LINKS, "1.0"),
    ("a tag that is a prefix of a prerelease label", SAMPLE_WITH_LINKS, "1.0.0-rc"),
    ("an empty section", SAMPLE_EMPTY, "1.3.0"),
    ("a section holding only ### headings", SAMPLE_EMPTY, "1.2.0"),
    ("an empty last section before the compare links", SAMPLE_EMPTY, "1.0.0"),
    ("a section holding only a bare ### line", SAMPLE_BARE_HEADINGS, "2.2.0"),
    ("a section holding a ### line with trailing spaces only and a ### heading",
     SAMPLE_BARE_HEADINGS, "2.1.0"),
    ("a section holding a ### heading then a bare ### line", SAMPLE_BARE_HEADINGS, "2.0.1"),
)


REPO_ROOT = Path(__file__).resolve().parent.parent
STAMP = REPO_ROOT / "workflows-src" / "stamp_version.py"
SECTION = REPO_ROOT / "workflows-src" / "changelog_section.py"


# ------------------------------------------------------------------ runners ----

def _exit_code(exc: SystemExit, err) -> int:
    """The interpreter's exit status for ``exc``: ``None`` is 0, an int is itself, anything else
    is printed to ``err`` and is 1."""
    if exc.code is None:
        return 0
    if isinstance(exc.code, int):
        return exc.code
    print(exc.code, file=err)
    return 1


def run_script_by_path(script: Path, argv: list[str], cwd: Path) -> tuple[int, str, str]:
    """Load ``script`` by path as ``__main__`` with ``sys.argv = [script, *argv]``, from ``cwd``.
    ``(exit code, stdout, stderr)``."""
    if not script.is_file():
        raise AssertionError(f"§S3: {script.relative_to(REPO_ROOT)} must exist")
    spec = importlib.util.spec_from_file_location("__main__", script)
    if spec is None or spec.loader is None:
        raise AssertionError(f"§S3: {script} cannot be loaded by path")
    module = importlib.util.module_from_spec(spec)
    out_bytes, err_bytes = io.BytesIO(), io.BytesIO()
    out = io.TextIOWrapper(out_bytes, encoding="utf-8", newline="")
    err = io.TextIOWrapper(err_bytes, encoding="utf-8", newline="")
    saved_argv, saved_cwd = sys.argv, os.getcwd()
    code = 0
    try:
        sys.argv = [str(script), *argv]
        os.chdir(cwd)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                spec.loader.exec_module(module)
            except SystemExit as exc:
                code = _exit_code(exc, err)
    finally:
        sys.argv = saved_argv
        os.chdir(saved_cwd)
    out.flush()
    err.flush()
    return code, out_bytes.getvalue().decode("utf-8"), err_bytes.getvalue().decode("utf-8")


def run_script_cli(script: Path, argv: list[str], cwd: Path) -> tuple[int, str, str]:
    """``python3 <script> <argv...>`` from ``cwd``. ``(exit code, stdout, stderr)``."""
    if not script.is_file():
        raise AssertionError(f"§S3: {script.relative_to(REPO_ROOT)} must exist")
    result = subprocess.run([sys.executable, str(script), *argv], cwd=cwd, capture_output=True,
                            text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
    return result.returncode, result.stdout, result.stderr


RUNNERS = (("loaded by path", run_script_by_path), ("the CLI", run_script_cli))


def snapshot(tree: Path) -> dict[str, bytes | None]:
    """Every path under ``tree``: a file's bytes, ``None`` for a directory."""
    return {path.relative_to(tree).as_posix(): (path.read_bytes() if path.is_file() else None)
            for path in sorted(tree.rglob("*"))}


# Model B's own version sources (moved here 2026-12-19 from tests/test_release_rehearsal.py).
MODEL_B_INIT_REL = "modelb_axi/__init__.py"
MODEL_B_PACKAGE_JSON_REL = "pi-package/package.json"
MODEL_B_PYPROJECT = REPO_ROOT / "pyproject.toml"
#: Model B's versioned targets, as its rehearsal renders them.
MODEL_B_VERSIONED = ("pypi:.", "npm:pi-package")
_INIT_VERSION = re.compile(r'^__version__ = "[^"]*"$', re.M)
_PACKAGE_VERSION = re.compile(r'^(\s*"version":\s*)"[^"]*"', re.M)


def model_b_version_files(version: str, npm_version: str) -> tuple[str, str]:
    """Copies of the real ``modelb_axi/__init__.py`` and ``pi-package/package.json`` with their
    versions set to ``version`` and ``npm_version``."""
    init, count = _INIT_VERSION.subn(f'__version__ = "{version}"',
                                     (REPO_ROOT / MODEL_B_INIT_REL).read_text(encoding="utf-8"))
    if count != 1:
        raise AssertionError(f"{MODEL_B_INIT_REL} must hold one __version__ line; found {count}")
    package, count = _PACKAGE_VERSION.subn(
        rf'\g<1>"{npm_version}"',
        (REPO_ROOT / MODEL_B_PACKAGE_JSON_REL).read_text(encoding="utf-8"), count=1)
    if count != 1:
        raise AssertionError(f"{MODEL_B_PACKAGE_JSON_REL} must hold a version")
    return init, package


def nested_version_first(package: str, nested: str) -> str:
    """``package`` with an ``engines`` object, whose ``"version": "<nested>"`` sits on its own
    line, inserted after the ``name`` line, so it precedes the top-level ``version`` line."""
    lines = package.splitlines(keepends=True)
    name = next((i for i, line in enumerate(lines) if line.startswith('  "name":')), None)
    top = next((i for i, line in enumerate(lines) if line.startswith('  "version":')), None)
    if name is None or top is None or name > top:
        raise AssertionError(f"{MODEL_B_PACKAGE_JSON_REL} must hold a name line before its version")
    block = ['  "engines": {\n', f'    "version": "{nested}"\n', '  },\n']
    sample = "".join(lines[:name + 1] + block + lines[name + 1:])
    first = re.search(r'^\s*"version":\s*"([^"]*)"', sample, re.M)
    if first is None or first.group(1) != nested:
        raise AssertionError("the nested version line must be the first version line")
    return sample


# ------------------------------------------------------------------ fixtures ----

def pyproject_static(version: str) -> str:
    """A hatchling ``pyproject.toml`` whose ``[project] version`` is ``version``; ``1.2.3`` also
    appears in a dependency pin and as another table's ``version`` above ``[project]``."""
    return ("[build-system]\n"
            'requires = ["hatchling"]\n'
            'build-backend = "hatchling.build"\n'
            "\n"
            "[tool.fixture]\n"
            'version = "1.2.3"\n'
            "\n"
            "[project]\n"
            'name = "fixture"\n'
            f'version = "{version}"\n'
            'dependencies = ["dep==1.2.3"]\n'
            "\n"
            "[tool.other]\n"
            'note = "version 1.2.3"\n')


HATCH_PATH = "src/fixture/__init__.py"


def pyproject_hatch(tail: str = f'[tool.hatch.version]\npath = "{HATCH_PATH}"\n') -> str:
    """A hatchling ``pyproject.toml`` with ``version`` in ``[project] dynamic`` and ``tail``."""
    return ("[build-system]\n"
            'requires = ["hatchling"]\n'
            'build-backend = "hatchling.build"\n'
            "\n"
            "[project]\n"
            'name = "fixture"\n'
            'dynamic = ["version"]\n'
            'dependencies = ["dep==1.2.3"]\n'
            "\n" + tail)


def init_py(version_line: str) -> str:
    return f'"""Fixture package."""\n\n{version_line}\n_PREVIOUS = "1.2.3"\n'


def package_json(version: str, indent: str = "  ") -> str:
    """A ``package.json`` whose top-level ``"version"`` is ``version`` at ``indent``; a nested
    ``"version"`` and a dependency on ``1.2.3`` precede and follow it."""
    return ("{\n"
            f'{indent}"name": "fixture",\n'
            f'{indent}"engines": {{\n'
            f'{indent}{indent}"version": "9.9.9"\n'
            f"{indent}}},\n"
            f'{indent}"version": "{version}",\n'
            f'{indent}"dependencies": {{\n'
            f'{indent}{indent}"x": "1.2.3"\n'
            f"{indent}}}\n"
            "}\n")


def crlf(text: str) -> str:
    """``text`` with every line ending CRLF (CR-MDB-068 C5 RED, VERIFY F2)."""
    return text.replace("\n", "\r\n")


#: CR-MDB-068 C5 RED (VERIFY F3) - a ``__version__`` line carrying a trailing comment.
COMMENTED_VERSION = '__version__ = "1.2.3"  # the release version, kept by the stamp'


def with_version(text: str, old_line: str, new_line: str) -> str:
    """``text`` with its one ``old_line`` replaced: the only bytes a stamp may change."""
    if text.count(old_line) != 1:
        raise AssertionError(f"fixture: {old_line!r} must occur once")
    return text.replace(old_line, new_line)


class _TreeCase(unittest.TestCase):
    """A temp tree per call, removed after the test."""

    def tree(self, files: dict[str, str]) -> Path:
        root = Path(tempfile.mkdtemp(prefix="r68-scripts-"))
        self.addCleanup(shutil.rmtree, root, True)
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
        return root

    def run_both(self, files: dict[str, str], argv: list[str], script: Path = STAMP):
        """``(label, tree, (code, out, err))`` for each runner, each in a fresh tree."""
        for label, runner in RUNNERS:
            tree = self.tree(files)
            yield label, tree, runner(script, argv, tree)

    def assert_prints(self, out: str, version: str):
        self.assertIn(out, (version, version + "\n"), f"§S3: prints {version}; got {out!r}")

    def assert_refused(self, files: dict[str, str], argv: list[str], *named: str):
        """Exit 1, exactly one stderr line naming each of ``named``, no stdout, nothing written."""
        for label, tree, (code, out, err) in self.run_both(files, argv):
            with self.subTest(runner=label, argv=argv):
                self.assertEqual(code, 1, f"§S3: a refusal exits 1; stderr={err!r}")
                lines = err.splitlines()
                self.assertEqual(len(lines), 1, f"§S3: one stderr line; got {err!r}")
                self.assertNotIn("Traceback", err)
                for name in named:
                    self.assertIn(name, lines[0], f"§S3: the line names {name!r}")
                self.assertEqual(out, "")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)),
                                 "§S3: a refusal writes nothing")


# ------------------------------------------------------------------ stamp ----

class StampWithoutTargetsTest(_TreeCase):
    """§S3 — ``stamp <ref> <run-number>``: the ref and run number checked, ``X.Y.Z`` printed,
    nothing read or written."""

    def test_a_release_or_hotfix_ref_prints_its_version_and_writes_nothing(self):
        for ref, version in (("release/1.2.3", "1.2.3"), ("hotfix/10.0.11", "10.0.11")):
            for label, tree, (code, out, err) in self.run_both({}, ["stamp", ref, "7"]):
                with self.subTest(runner=label, ref=ref):
                    self.assertEqual(code, 0, f"stderr={err!r}")
                    self.assert_prints(out, version)
                    self.assertEqual(snapshot(tree), {}, "§S3: no target, nothing written")

    def test_every_other_ref_is_refused_naming_it(self):
        for ref in REFUSED_REFS:
            self.assert_refused({}, ["stamp", ref, "7"], ref)

    def test_every_other_run_number_is_refused_naming_it(self):
        for run in REFUSED_RUNS:
            self.assert_refused({}, ["stamp", "release/1.2.3", run], run)

    def test_a_bad_ref_is_refused_before_any_target_is_read(self):
        files = {"pyproject.toml": pyproject_static("1.2.3")}
        self.assert_refused(files, ["stamp", "feature/x", "7", "pypi:."], "feature/x")


class StampTargetsTest(_TreeCase):
    """§S3 — ``stamp`` with targets: every source equal to ``X.Y.Z``, then the dev versions
    written, only those values changed, and ``X.Y.Z`` printed."""

    def assert_stamps(self, files: dict[str, str], targets: list[str], expected: dict[str, str]):
        for label, tree, (code, out, err) in self.run_both(
                files, ["stamp", "release/1.2.3", "7", *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual(code, 0, f"stderr={err!r}")
                self.assert_prints(out, "1.2.3")
                self.assertEqual(snapshot(tree), snapshot(self.tree(expected)),
                                 "§S3: only the version values change, every other byte stays")

    def test_pypi_dot_with_a_static_project_version(self):
        text = pyproject_static("1.2.3")
        self.assert_stamps({"pyproject.toml": text}, ["pypi:."], {"pyproject.toml": with_version(
            text, 'name = "fixture"\nversion = "1.2.3"\n',
            'name = "fixture"\nversion = "1.2.3.dev7"\n')})

    def test_pypi_dot_with_a_hatch_dynamic_version(self):
        init = init_py('__version__ = "1.2.3"')
        files = {"pyproject.toml": pyproject_hatch(), HATCH_PATH: init}
        self.assert_stamps(files, ["pypi:."], {
            "pyproject.toml": pyproject_hatch(),
            HATCH_PATH: with_version(init, '__version__ = "1.2.3"', '__version__ = "1.2.3.dev7"')})

    def test_pypi_in_a_sub_directory(self):
        text = pyproject_static("1.2.3")
        init = init_py('__version__ = "1.2.3"')
        files = {"py/pyproject.toml": text, "py/" + HATCH_PATH: init,
                 "pyproject.toml": pyproject_static("0.0.1")}
        expected = dict(files, **{"py/pyproject.toml": with_version(
            text, 'version = "1.2.3"\ndependencies', 'version = "1.2.3.dev7"\ndependencies')})
        self.assert_stamps(files, ["pypi:py"], expected)

    def test_npm_dot_writes_the_npm_dev_form_into_the_top_level_version(self):
        text = package_json("1.2.3")
        self.assert_stamps({"package.json": text}, ["npm:."], {"package.json": with_version(
            text, '  "version": "1.2.3",', '  "version": "1.2.3-dev.7",')})

    def test_npm_in_a_sub_directory(self):
        text = package_json("1.2.3")
        files = {"pkg/package.json": text, "package.json": package_json("0.0.1")}
        expected = dict(files, **{"pkg/package.json": with_version(
            text, '  "version": "1.2.3",', '  "version": "1.2.3-dev.7",')})
        self.assert_stamps(files, ["npm:pkg"], expected)

    def test_model_bs_own_version_files_stamp_to_the_pep_440_and_npm_dev_forms(self):
        # Rows: Model B's own version sources (its pyproject.toml, whose hatch version path is
        # modelb_axi/__init__.py, and pi-package/package.json) on a release ref, a hotfix ref,
        # with the release appearing elsewhere in both files, and over run numbers 1, 7 and 123:
        # only the two version values change, to X.Y.Z.devN and its npm form, npm_semver of it.
        elsewhere = (lambda init: init + '\n_PREVIOUS = "1.2.3"  # not the version\n',
                     lambda package: package.replace(
                         '"keywords"', '"engines": {"version": "1.2.3"},\n  "keywords"', 1))
        rows = (("release/1.2.3", "1.2.3", "7", None), ("hotfix/1.2.4", "1.2.4", "7", None),
                ("release/1.2.3", "1.2.3", "7", elsewhere), ("release/1.2.3", "1.2.3", "1", None),
                ("release/1.2.3", "1.2.3", "123", None))
        for ref, release, run, change in rows:
            init, package = model_b_version_files(release, release)
            if change is not None:
                init, package = change[0](init), change[1](package)
                self.assertIn('"engines": {"version": "1.2.3"}', package)
            pep, npm = f"{release}.dev{run}", f"{release}-dev.{run}"
            self.assertEqual(npm, npm_semver(pep), "the npm form is npm_semver of the PEP 440 form")
            files = {"pyproject.toml": MODEL_B_PYPROJECT.read_text(encoding="utf-8"),
                     MODEL_B_INIT_REL: init, MODEL_B_PACKAGE_JSON_REL: package}
            expected = dict(files, **{
                MODEL_B_INIT_REL: with_version(init, f'__version__ = "{release}"',
                                               f'__version__ = "{pep}"'),
                MODEL_B_PACKAGE_JSON_REL: with_version(package, f'  "version": "{release}"',
                                                       f'  "version": "{npm}"')})
            for label, tree, (code, out, err) in self.run_both(
                    files, ["stamp", ref, run, *MODEL_B_VERSIONED]):
                with self.subTest(runner=label, ref=ref, run=run, elsewhere=change is not None):
                    self.assertEqual(code, 0, f"stderr={err!r}")
                    self.assert_prints(out, release)
                    self.assertEqual(snapshot(tree), snapshot(self.tree(expected)),
                                     "only the two version values change, every other byte stays")

    def test_a_nested_matching_version_does_not_satisfy_a_mismatched_top_level_one(self):
        # package.json's version is its top-level key; a nested key on its own line, placed
        # before it, is neither the one checked nor the one stamped.
        for found in ("1.2.2", "1.2.3-dev.0"):
            init, package = model_b_version_files("1.2.3", found)
            package = nested_version_first(package, "1.2.3")
            files = {"pyproject.toml": MODEL_B_PYPROJECT.read_text(encoding="utf-8"),
                     MODEL_B_INIT_REL: init, MODEL_B_PACKAGE_JSON_REL: package}
            self.assert_refused(files, ["stamp", "release/1.2.3", "7", *MODEL_B_VERSIONED],
                                MODEL_B_PACKAGE_JSON_REL, found, "1.2.3")

    def test_both_targets_together(self):
        py, npm = pyproject_static("1.2.3"), package_json("1.2.3")
        files = {"pyproject.toml": py, "pkg/package.json": npm}
        self.assert_stamps(files, ["pypi:.", "npm:pkg"], {
            "pyproject.toml": with_version(py, 'version = "1.2.3"\ndependencies',
                                           'version = "1.2.3.dev7"\ndependencies'),
            "pkg/package.json": with_version(npm, '  "version": "1.2.3",',
                                             '  "version": "1.2.3-dev.7",')})

    # CR-MDB-068 C5 RED (VERIFY F2/F3): CRLF sources and a commented __version__ line are
    # stamped, every other byte - each \r\n and the comment included - unchanged.

    def test_pypi_dot_with_a_crlf_static_project_version_keeps_every_crlf(self):
        text = crlf(pyproject_static("1.2.3"))
        self.assert_stamps({"pyproject.toml": text}, ["pypi:."], {"pyproject.toml": with_version(
            text, 'name = "fixture"\r\nversion = "1.2.3"\r\n',
            'name = "fixture"\r\nversion = "1.2.3.dev7"\r\n')})

    def test_pypi_dot_with_a_crlf_hatch_dynamic_version_keeps_every_crlf(self):
        init = crlf(init_py('__version__ = "1.2.3"'))
        files = {"pyproject.toml": crlf(pyproject_hatch()), HATCH_PATH: init}
        self.assert_stamps(files, ["pypi:."], dict(files, **{HATCH_PATH: with_version(
            init, '__version__ = "1.2.3"\r\n', '__version__ = "1.2.3.dev7"\r\n')}))

    def test_both_targets_with_crlf_sources(self):
        py, npm = crlf(pyproject_static("1.2.3")), crlf(package_json("1.2.3"))
        self.assert_stamps({"pyproject.toml": py, "pkg/package.json": npm}, ["pypi:.", "npm:pkg"], {
            "pyproject.toml": with_version(py, 'version = "1.2.3"\r\ndependencies',
                                           'version = "1.2.3.dev7"\r\ndependencies'),
            "pkg/package.json": with_version(npm, '  "version": "1.2.3",\r\n',
                                             '  "version": "1.2.3-dev.7",\r\n')})

    def test_a_commented_dunder_version_is_stamped_keeping_the_comment(self):
        init = init_py(COMMENTED_VERSION)
        files = {"pyproject.toml": pyproject_hatch(), HATCH_PATH: init}
        self.assert_stamps(files, ["pypi:."], dict(files, **{HATCH_PATH: with_version(
            init, COMMENTED_VERSION, COMMENTED_VERSION.replace('"1.2.3"', '"1.2.3.dev7"'))}))

    def test_a_commented_crlf_dunder_version_is_stamped_keeping_the_comment_and_crlf(self):
        init = crlf(init_py(COMMENTED_VERSION))
        files = {"pyproject.toml": crlf(pyproject_hatch()), HATCH_PATH: init}
        self.assert_stamps(files, ["pypi:."], dict(files, **{HATCH_PATH: with_version(
            init, COMMENTED_VERSION + "\r\n",
            COMMENTED_VERSION.replace('"1.2.3"', '"1.2.3.dev7"') + "\r\n")}))

    def test_a_later_targets_refusal_leaves_the_earlier_target_unwritten(self):
        files = {"pyproject.toml": pyproject_static("1.2.3"),
                 "pkg/package.json": package_json("1.2.2")}
        self.assert_refused(files, ["stamp", "release/1.2.3", "7", "pypi:.", "npm:pkg"],
                            "pkg/package.json", "1.2.2", "1.2.3")

    def test_a_version_other_than_the_refs_is_refused_naming_file_found_and_wanted(self):
        for files, named in (
                ({"pyproject.toml": pyproject_static("1.2.2")}, ("pyproject.toml", "1.2.2")),
                ({"pyproject.toml": pyproject_static("1.2.3.dev0")},
                 ("pyproject.toml", "1.2.3.dev0")),
                ({"pyproject.toml": pyproject_hatch(),
                  HATCH_PATH: init_py('__version__ = "1.2.4"')}, (HATCH_PATH, "1.2.4")),
                ({"package.json": package_json("1.2.3-dev.0")}, ("package.json", "1.2.3-dev.0"))):
            target = "npm:." if "package.json" in files else "pypi:."
            self.assert_refused(files, ["stamp", "release/1.2.3", "7", target], *named, "1.2.3")


class CheckTargetsTest(_TreeCase):
    """§S3 — ``check <tag> <target>...``: exit 0 when every source is ``<tag>``; else exit 1
    naming each source that is not; never writes."""

    FILES = {"pyproject.toml": pyproject_static("1.2.3"), "pkg/package.json": package_json("1.2.3")}

    def test_every_source_at_the_tag_passes_and_writes_nothing(self):
        for label, tree, (code, _out, err) in self.run_both(
                self.FILES, ["check", "1.2.3", "pypi:.", "npm:pkg"]):
            with self.subTest(runner=label):
                self.assertEqual(code, 0, f"stderr={err!r}")
                self.assertEqual(snapshot(tree), snapshot(self.tree(self.FILES)))

    def test_a_hatch_dynamic_source_at_the_tag_passes(self):
        files = {"pyproject.toml": pyproject_hatch(), HATCH_PATH: init_py('__version__ = "2.0.0"')}
        for label, _tree, (code, _out, err) in self.run_both(files, ["check", "2.0.0", "pypi:."]):
            with self.subTest(runner=label):
                self.assertEqual(code, 0, f"stderr={err!r}")

    def test_one_source_off_the_tag_fails_naming_it_and_not_the_other(self):
        files = dict(self.FILES, **{"pyproject.toml": pyproject_static("1.2.2")})
        for label, tree, (code, out, err) in self.run_both(
                files, ["check", "1.2.3", "pypi:.", "npm:pkg"]):
            with self.subTest(runner=label):
                self.assertEqual(code, 1, f"stdout={out!r} stderr={err!r}")
                self.assertIn("pyproject.toml", err)
                self.assertIn("1.2.2", err)
                self.assertNotIn("package.json", err, "§S3: names only the source that is off")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)))

    def test_every_source_off_the_tag_is_named(self):
        files = {"pyproject.toml": pyproject_static("1.2.2"),
                 "pkg/package.json": package_json("1.2.1")}
        for label, _tree, (code, _out, err) in self.run_both(
                files, ["check", "1.2.3", "pypi:.", "npm:pkg"]):
            with self.subTest(runner=label):
                self.assertEqual(code, 1, f"stderr={err!r}")
                for named in ("pyproject.toml", "1.2.2", "pkg/package.json", "1.2.1"):
                    self.assertIn(named, err)

    def test_a_missing_source_is_refused_by_check_too(self):
        self.assert_refused({}, ["check", "1.2.3", "npm:pkg"], "pkg/package.json")

    # CR-MDB-068 C5 RED (VERIFY F2/F3): check reads CRLF sources and a commented __version__.

    def assert_check_passes(self, files: dict[str, str], argv: list[str]):
        for label, tree, (code, _out, err) in self.run_both(files, argv):
            with self.subTest(runner=label, argv=argv):
                self.assertEqual(code, 0, f"stderr={err!r}")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)), "check writes nothing")

    def assert_check_names(self, files: dict[str, str], argv: list[str], *named: str):
        for label, tree, (code, out, err) in self.run_both(files, argv):
            with self.subTest(runner=label, argv=argv):
                self.assertEqual(code, 1, f"stdout={out!r} stderr={err!r}")
                for name in (*named, "is not the tag"):
                    self.assertIn(name, err)
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)))

    def test_crlf_sources_at_the_tag_pass_and_keep_their_bytes(self):
        self.assert_check_passes({"pyproject.toml": crlf(pyproject_static("1.2.3")),
                                  "pkg/package.json": crlf(package_json("1.2.3"))},
                                 ["check", "1.2.3", "pypi:.", "npm:pkg"])

    def test_a_crlf_hatch_source_at_the_tag_passes(self):
        self.assert_check_passes({"pyproject.toml": crlf(pyproject_hatch()),
                                  HATCH_PATH: crlf(init_py('__version__ = "2.0.0"'))},
                                 ["check", "2.0.0", "pypi:."])

    def test_a_crlf_source_off_the_tag_fails_naming_its_version(self):
        self.assert_check_names({"pyproject.toml": crlf(pyproject_static("1.2.2"))},
                                ["check", "1.2.3", "pypi:."], "pyproject.toml", "1.2.2")

    def test_a_commented_dunder_version_at_the_tag_passes_and_off_it_is_named(self):
        files = {"pyproject.toml": pyproject_hatch(), HATCH_PATH: init_py(COMMENTED_VERSION)}
        self.assert_check_passes(files, ["check", "1.2.3", "pypi:."])
        self.assert_check_names(files, ["check", "1.2.4", "pypi:."], HATCH_PATH, "1.2.3")


class VersionSourceRefusalsTest(_TreeCase):
    """§S3 — each refusal: exit 1, one stderr line naming the file, nothing written."""

    ARGV = ["stamp", "release/1.2.3", "7"]

    def test_a_missing_file_is_refused_naming_it(self):
        self.assert_refused({}, [*self.ARGV, "pypi:sub"], "sub/pyproject.toml")
        self.assert_refused({}, [*self.ARGV, "npm:pkg"], "pkg/package.json")
        self.assert_refused({}, [*self.ARGV, "npm:."], "package.json")
        self.assert_refused({"pyproject.toml": pyproject_hatch()}, [*self.ARGV, "pypi:."],
                            HATCH_PATH)

    def test_an_unreadable_file_is_refused_naming_it(self):
        files = {"pyproject.toml/placeholder": "a directory where the file should be\n"}
        self.assert_refused(files, [*self.ARGV, "pypi:."], "pyproject.toml")

    def test_another_dynamic_backend_is_refused_naming_the_pyproject(self):
        text = ("[build-system]\n"
                'requires = ["setuptools"]\n'
                'build-backend = "setuptools.build_meta"\n'
                "\n"
                "[project]\n"
                'name = "fixture"\n'
                'dynamic = ["version"]\n'
                "\n"
                "[tool.setuptools.dynamic]\n"
                'version = {attr = "fixture.__version__"}\n')
        self.assert_refused({"pyproject.toml": text}, [*self.ARGV, "pypi:."], "pyproject.toml")

    def test_a_hatch_version_without_a_path_is_refused_naming_the_pyproject(self):
        text = pyproject_hatch('[tool.hatch.version]\nsource = "vcs"\n')
        self.assert_refused({"pyproject.toml": text}, [*self.ARGV, "pypi:."], "pyproject.toml")

    def test_a_project_with_no_version_at_all_is_refused_naming_the_pyproject(self):
        text = '[project]\nname = "fixture"\n'
        self.assert_refused({"pyproject.toml": text}, [*self.ARGV, "pypi:."], "pyproject.toml")

    def test_an_absent_or_single_quoted_dunder_version_is_refused_naming_its_file(self):
        for line in ("VERSION = \"1.2.3\"", "__version__ = '1.2.3'"):
            files = {"pyproject.toml": pyproject_hatch(), HATCH_PATH: init_py(line)}
            self.assert_refused(files, [*self.ARGV, "pypi:."], HATCH_PATH)

    def test_a_single_quoted_dunder_version_with_a_comment_is_still_refused(self):
        # CR-MDB-068 C5 RED (VERIFY F3): a trailing comment does not admit a single-quoted value.
        files = {"pyproject.toml": pyproject_hatch(),
                 HATCH_PATH: init_py("__version__ = '1.2.3'  # a comment")}
        self.assert_refused(files, [*self.ARGV, "pypi:."], HATCH_PATH)

    def test_a_package_json_without_a_two_space_top_level_version_is_refused_naming_it(self):
        for text in (package_json("1.2.3", indent="    "), package_json("1.2.3", indent="\t"),
                     '{\n  "name": "fixture"\n}\n'):
            self.assert_refused({"pkg/package.json": text}, [*self.ARGV, "npm:pkg"],
                                "pkg/package.json")

    def test_a_nested_matching_version_never_satisfies_the_top_level_one(self):
        text = package_json("1.2.2").replace('"9.9.9"', '"1.2.3"')
        self.assert_refused({"package.json": text}, [*self.ARGV, "npm:."], "package.json", "1.2.2")


# ------------------------------------------------------------------ changelog_section ----

class ChangelogSectionScriptTest(_TreeCase):
    """§S3 — ``changelog_section.py``: today's behaviour (CR-MDB-058 §S2's sample cases)."""

    def test_prints_the_tags_section_body_on_every_found_case(self):
        for case, sample, tag, expected in FOUND_CASES:
            for label, _tree, (code, out, err) in self.run_both(
                    {"CHANGELOG.md": sample}, ["CHANGELOG.md", tag], SECTION):
                with self.subTest(case=case, runner=label):
                    self.assertEqual(code, 0, f"stderr={err!r}")
                    self.assertIn(out, (expected, expected + "\n"))

    def test_exits_1_naming_the_tag_on_every_refused_case(self):
        for case, sample, tag in REFUSED_CASES:
            for label, _tree, (code, out, err) in self.run_both(
                    {"CHANGELOG.md": sample}, ["CHANGELOG.md", tag], SECTION):
                with self.subTest(case=case, runner=label):
                    self.assertEqual(code, 1, f"stdout={out!r} stderr={err!r}")
                    self.assertIn(tag, err)

    def test_a_missing_changelog_exits_1_naming_the_path_and_the_tag(self):
        for label, _tree, (code, out, err) in self.run_both({}, ["absent/CHANGELOG.md", "1.0.0"],
                                                            SECTION):
            with self.subTest(runner=label):
                self.assertEqual((code, out), (1, ""), f"stderr={err!r}")
                self.assertNotIn("Traceback", err)
                self.assertIn("absent/CHANGELOG.md", err)
                self.assertIn("1.0.0", err)


# ------------------------------------------------------------------ the sources ----


# ================================================================== CR-MDB-071 ====
# The ``crates`` and ``maven-central`` version sources and the ``read`` subcommand (CR-MDB-071
# §S2), plus the script's version-source forms (§S1). AC: ``stamp``, ``check`` and ``read`` in temp
# trees; ``crates`` with a package version, ``crates:.`` as both workspace and package,
# ``version = { workspace = true }``, a sub-directory, CRLF, ``Cargo.lock`` absent;
# ``maven-central`` with an own version beside a ``<parent>`` version; refused: no ``[package]``,
# a workspace version without ``[workspace.package] version``, a ``<parent>``-only pom,
# ``${revision}``; ``stamp`` leaves both unchanged and refuses a version other than ``X.Y.Z``;
# ``read`` prints each version or exits 1; one stderr line per refusal; nothing written. No tree
# holds a ``Cargo.lock``.

#: §S1/§S2 — the targets with a version source, as ``stamp_version.py`` takes them.
# MIGRATED at CR-MDB-084 (§S5.2): the arduino form joins (was: the four pypi, npm, crates and
# maven-central forms).
VERSION_SOURCE_FORMS = ("pypi:<dir>", "npm:<dir>", "crates:<dir>", "maven-central:<dir>",
                        "arduino:<file>:<MACRO>")

# ------------------------------------------------------------------ fixtures ----


def cargo_package(version_line: str = 'version = "1.2.3"', name: str = "fixture") -> str:
    """A crate's ``Cargo.toml``: ``[package]`` carrying ``version_line``; a dependency pinned to
    ``1.2.3`` and a dependency table with its own ``version`` follow it."""
    return ("[package]\n"
            f'name = "{name}"\n'
            f"{version_line}\n"
            'edition = "2021"\n'
            "\n"
            "[dependencies]\n"
            'serde = { version = "1.2.3" }\n'
            "\n"
            "[dependencies.extra]\n"
            'version = "9.9.9"\n')


def cargo_workspace(version: str | None = "1.2.3", package_line: str | None = None) -> str:
    """A workspace root ``Cargo.toml``: ``[workspace]``, then ``[workspace.package]`` with
    ``version`` (none when ``None``), a workspace dependency pinned to ``9.9.9``; with
    ``package_line``, also a root ``[package]`` carrying it (the root is both)."""
    text = ("[workspace]\n"
            'members = ["crates/core"]\n'
            "\n"
            "[workspace.package]\n"
            + (f'version = "{version}"\n' if version is not None else "")
            + 'edition = "2021"\n'
            "\n"
            "[workspace.dependencies]\n"
            'serde = { version = "9.9.9" }\n')
    if package_line is not None:
        text += f'\n[package]\nname = "fixture"\n{package_line}\n'
    return text


def pom(own_version: str | None = "1.2.3", parent: bool = True) -> str:
    """A ``pom.xml``: the XML declaration (``version="1.0"``), a ``<parent>`` at ``9.9.9`` (when
    ``parent``), the project's own ``<version>`` (none when ``None``), a dependency at ``1.2.2``."""
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<project xmlns="http://maven.apache.org/POM/4.0.0">\n'
            "  <modelVersion>4.0.0</modelVersion>\n")
    if parent:
        text += ("  <parent>\n"
                 "    <groupId>org.example</groupId>\n"
                 "    <artifactId>parent</artifactId>\n"
                 "    <version>9.9.9</version>\n"
                 "  </parent>\n")
    text += "  <groupId>org.example</groupId>\n  <artifactId>fixture</artifactId>\n"
    if own_version is not None:
        text += f"  <version>{own_version}</version>\n"
    text += ("  <dependencies>\n"
             "    <dependency>\n"
             "      <groupId>org.example</groupId>\n"
             "      <artifactId>dep</artifactId>\n"
             "      <version>1.2.2</version>\n"
             "    </dependency>\n"
             "  </dependencies>\n"
             "</project>\n")
    return text


POM_NAMESPACE = "http://maven.apache.org/POM/4.0.0"


def pom_rooted(open_tag: str, close_tag: str | None = None) -> str:
    """VERIFY F5: :func:`pom` at ``1.2.3`` with its root element ``<open_tag>`` ...
    ``</close_tag>`` (``close_tag`` defaults to ``open_tag``) in place of the namespaced
    ``<project>``."""
    return (pom("1.2.3")
            .replace(f'<project xmlns="{POM_NAMESPACE}">\n', f"<{open_tag}>\n")
            .replace("</project>\n", f"</{close_tag or open_tag}>\n"))


def pom_with_internal_dtd() -> str:
    """VERIFY F1: :func:`pom` whose own ``<version>`` is the entity ``&v;``, defined as ``1.2.3``
    in an internal DTD after the XML declaration."""
    declaration, rest = pom("&v;").split("\n", 1)
    return f'{declaration}\n<!DOCTYPE project [\n  <!ENTITY v "1.2.3">\n]>\n{rest}'


#: A crate under ``crates/core`` whose version is the workspace's, in the inline-table form.
CORE_INLINE = cargo_package("version = { workspace = true }", name="core")
#: The same in the dotted-key form.
CORE_DOTTED = cargo_package("version.workspace = true", name="core")
#: A ``[package] version`` line carrying a trailing comment.
COMMENTED_PACKAGE_VERSION = 'version = "1.2.3"  # the crate version, kept by every subcommand'


class _SourceCase(_TreeCase):
    """``read`` and ``check`` expectations over both runners."""

    def assert_reads(self, files: dict[str, str], targets: list[str], versions: list[str]):
        """``read`` prints exactly ``target<TAB>version`` per target, in order; exit 0; no stderr;
        nothing written."""
        expected = "".join(f"{target}\t{version}\n" for target, version in zip(targets, versions, strict=True))
        for label, tree, (code, out, err) in self.run_both(files, ["read", *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual((code, err), (0, ""), f"§S2: read exits 0; stderr={err!r}")
                self.assertEqual(out, expected, "§S2: read prints target<TAB>version per target")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)),
                                 "§S2: read writes nothing")

    def assert_checks(self, files: dict[str, str], tag: str, targets: list[str]):
        """``check <tag>`` passes and writes nothing."""
        for label, tree, (code, _out, err) in self.run_both(files, ["check", tag, *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual(code, 0, f"§S2: check passes at the tag; stderr={err!r}")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)))

    def assert_check_names(self, files: dict[str, str], tag: str, targets: list[str],
                           *named: str, unnamed: tuple[str, ...] = ()):
        for label, tree, (code, out, err) in self.run_both(files, ["check", tag, *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual(code, 1, f"stdout={out!r} stderr={err!r}")
                self.assertNotIn("Traceback", err)
                for name in (*named, "is not the tag"):
                    self.assertIn(name, err)
                for name in unnamed:
                    self.assertNotIn(name, err, "§S2: names only the sources off the tag")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)))


# ------------------------------------------------------------------ crates ----

class CratesVersionSourceTest(_SourceCase):
    """§S2 — ``crates:<dir>``: ``<dir>/Cargo.toml``'s ``[package] version``, or the root
    ``Cargo.toml``'s ``[workspace.package] version`` when the package takes the workspace's."""

    def test_a_package_version_is_read_and_checked(self):
        files = {"Cargo.toml": cargo_package('version = "1.2.3"')}
        self.assert_reads(files, ["crates:."], ["1.2.3"])
        self.assert_checks(files, "1.2.3", ["crates:."])

    def test_a_package_version_with_a_trailing_comment_is_read(self):
        files = {"Cargo.toml": cargo_package(COMMENTED_PACKAGE_VERSION)}
        self.assert_reads(files, ["crates:."], ["1.2.3"])
        self.assert_checks(files, "1.2.3", ["crates:."])

    def test_the_root_as_both_workspace_and_package_reads_the_workspace_version(self):
        for line in ("version.workspace = true", "version = { workspace = true }"):
            with self.subTest(form=line):
                files = {"Cargo.toml": cargo_workspace("2.0.1", package_line=line)}
                self.assert_reads(files, ["crates:."], ["2.0.1"])
                self.assert_checks(files, "2.0.1", ["crates:."])
        # Row (was test_a_member_taking_the_workspace_version_dotted_reads_the_root)
        with self.subTest(row='a member taking it dotted'):
            files = {"Cargo.toml": cargo_workspace("3.4.5"), "crates/core/Cargo.toml": CORE_DOTTED}
            self.assert_reads(files, ["crates:crates/core"], ["3.4.5"])

    def test_a_member_taking_the_workspace_version_inline_reads_the_root(self):
        files = {"Cargo.toml": cargo_workspace("3.4.5"), "crates/core/Cargo.toml": CORE_INLINE}
        self.assert_reads(files, ["crates:crates/core"], ["3.4.5"])
        self.assert_checks(files, "3.4.5", ["crates:crates/core"])

    def test_a_sub_directory_with_its_own_version_reads_it_not_the_roots(self):
        files = {"Cargo.toml": cargo_workspace("0.0.1"),
                 "crates/core/Cargo.toml": cargo_package('version = "1.2.3"', name="core")}
        self.assert_reads(files, ["crates:crates/core"], ["1.2.3"])
        self.assert_check_names(files, "0.0.1", ["crates:crates/core"], "crates/core/Cargo.toml",
                                "1.2.3")

    def test_crlf_cargo_files_are_read_and_checked(self):
        package = {"Cargo.toml": crlf(cargo_package(COMMENTED_PACKAGE_VERSION))}
        self.assert_reads(package, ["crates:."], ["1.2.3"])
        self.assert_checks(package, "1.2.3", ["crates:."])
        workspace = {"Cargo.toml": crlf(cargo_workspace("3.4.5")),
                     "crates/core/Cargo.toml": crlf(CORE_INLINE)}
        self.assert_reads(workspace, ["crates:crates/core"], ["3.4.5"])

    def test_no_cargo_lock_is_needed_by_any_subcommand(self):
        files = {"Cargo.toml": cargo_package('version = "1.2.3"')}
        self.assertNotIn("Cargo.lock", files)
        self.assert_reads(files, ["crates:."], ["1.2.3"])
        self.assert_checks(files, "1.2.3", ["crates:."])
        for label, tree, (code, out, err) in self.run_both(
                files, ["stamp", "release/1.2.3", "7", "crates:."]):
            with self.subTest(runner=label):
                self.assertEqual(code, 0, f"stderr={err!r}")
                self.assert_prints(out, "1.2.3")
                self.assertFalse((tree / "Cargo.lock").exists(), "no Cargo.lock is created")


# ------------------------------------------------------------------ maven-central ----

class MavenVersionSourceTest(_SourceCase):
    """§S2 — ``maven-central:<dir>``: ``<dir>/pom.xml``'s own ``<version>``, the child of
    ``<project>``, never the ``<parent>``'s."""

    def test_the_own_version_beside_a_parent_version_is_read_and_checked(self):
        files = {"pom.xml": pom("1.2.3")}
        self.assert_reads(files, ["maven-central:."], ["1.2.3"])
        self.assert_checks(files, "1.2.3", ["maven-central:."])
        self.assert_check_names(files, "9.9.9", ["maven-central:."], "pom.xml", "1.2.3")

    def test_a_pom_without_a_parent_is_read(self):
        self.assert_reads({"pom.xml": pom("4.5.6", parent=False)}, ["maven-central:."], ["4.5.6"])

    def test_a_sub_directory_pom_is_read_not_the_roots(self):
        files = {"pom.xml": pom("0.0.1"), "lib/pom.xml": pom("1.2.3")}
        self.assert_reads(files, ["maven-central:lib"], ["1.2.3"])
        self.assert_check_names(files, "0.0.1", ["maven-central:lib"], "lib/pom.xml", "1.2.3")

    def test_a_pom_whose_root_is_a_plain_project_is_read(self):
        # VERIFY F5: the root check admits `project` without a namespace, as well as `{...}project`.
        files = {"pom.xml": pom_rooted("project")}
        self.assert_reads(files, ["maven-central:."], ["1.2.3"])
        self.assert_checks(files, "1.2.3", ["maven-central:."])

    def test_a_crlf_pom_is_read_and_checked(self):
        files = {"pom.xml": crlf(pom("1.2.3"))}
        self.assert_reads(files, ["maven-central:."], ["1.2.3"])
        self.assert_checks(files, "1.2.3", ["maven-central:."])


# ------------------------------------------------------------------ stamp ----

class CratesMavenStampTest(_TreeCase):
    """§S2 — neither is stamped: ``stamp`` leaves both unchanged, prints ``X.Y.Z``, and refuses a
    version other than the ref's ``X.Y.Z``."""

    def assert_stamps(self, files: dict[str, str], targets: list[str], expected: dict[str, str]):
        for label, tree, (code, out, err) in self.run_both(
                files, ["stamp", "release/1.2.3", "7", *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual(code, 0, f"stderr={err!r}")
                self.assert_prints(out, "1.2.3")
                self.assertEqual(snapshot(tree), snapshot(self.tree(expected)))

    def test_crates_and_maven_sources_at_the_refs_version_are_left_byte_for_byte(self):
        files = {"Cargo.toml": cargo_workspace("1.2.3"), "crates/core/Cargo.toml": CORE_INLINE,
                 "lib/pom.xml": pom("1.2.3")}
        self.assert_stamps(files, ["crates:crates/core", "maven-central:lib"], files)

    def test_crlf_sources_are_left_byte_for_byte(self):
        files = {"Cargo.toml": crlf(cargo_package(COMMENTED_PACKAGE_VERSION)),
                 "pom.xml": crlf(pom("1.2.3"))}
        self.assert_stamps(files, ["crates:.", "maven-central:."], files)

    def test_a_pypi_target_beside_them_is_still_stamped(self):
        py = pyproject_static("1.2.3")
        files = {"pyproject.toml": py, "rs/Cargo.toml": cargo_package('version = "1.2.3"'),
                 "java/pom.xml": pom("1.2.3")}
        expected = dict(files, **{"pyproject.toml": with_version(
            py, 'version = "1.2.3"\ndependencies', 'version = "1.2.3.dev7"\ndependencies')})
        self.assert_stamps(files, ["pypi:.", "crates:rs", "maven-central:java"], expected)

    def test_a_crates_version_other_than_the_refs_is_refused_writing_nothing(self):
        for version in ("1.2.2", "1.2.3-dev.7", "1.2.4"):
            with self.subTest(version=version):
                files = {"pyproject.toml": pyproject_static("1.2.3"),
                         "Cargo.toml": cargo_package(f'version = "{version}"')}
                self.assert_refused(files, ["stamp", "release/1.2.3", "7", "pypi:.", "crates:."],
                                    "Cargo.toml", version, "1.2.3")

    def test_a_maven_version_other_than_the_refs_is_refused_writing_nothing(self):
        for version in ("1.2.3-SNAPSHOT", "1.2.3-dev.7", "1.2.2"):
            with self.subTest(version=version):
                files = {"pkg/package.json": package_json("1.2.3"), "pom.xml": pom(version)}
                self.assert_refused(
                    files, ["stamp", "hotfix/1.2.3", "7", "npm:pkg", "maven-central:."],
                    "pom.xml", version, "1.2.3")

    def test_a_workspace_version_other_than_the_refs_is_refused_naming_the_root(self):
        files = {"Cargo.toml": cargo_workspace("1.2.2"), "crates/core/Cargo.toml": CORE_DOTTED}
        self.assert_refused(files, ["stamp", "release/1.2.3", "7", "crates:crates/core"],
                            "Cargo.toml", "1.2.2", "1.2.3")


# ------------------------------------------------------------------ check ----

class CratesMavenCheckTest(_SourceCase):
    """§S2 — ``check`` compares both to the tag."""

    FILES = {"Cargo.toml": cargo_package('version = "1.2.3"'), "lib/pom.xml": pom("1.2.3"),
             "pyproject.toml": pyproject_static("1.2.3")}

    def test_every_source_at_the_tag_passes(self):
        self.assert_checks(self.FILES, "1.2.3", ["pypi:.", "crates:.", "maven-central:lib"])

    def test_a_crates_source_off_the_tag_is_named_alone(self):
        files = dict(self.FILES, **{"Cargo.toml": cargo_package('version = "1.2.2"')})
        self.assert_check_names(files, "1.2.3", ["pypi:.", "crates:.", "maven-central:lib"],
                                "Cargo.toml", "1.2.2", unnamed=("pom.xml", "pyproject.toml"))

    def test_both_sources_off_the_tag_are_named(self):
        files = dict(self.FILES, **{"Cargo.toml": cargo_package('version = "1.2.2"'),
                                    "lib/pom.xml": pom("1.2.1")})
        self.assert_check_names(files, "1.2.3", ["crates:.", "maven-central:lib"],
                                "Cargo.toml", "1.2.2", "lib/pom.xml", "1.2.1")


# ------------------------------------------------------------------ refusals ----

#: §S2 — each refusal: ``(case, files, target, the file its line names)``.
REFUSALS = (
    ("no [package] table", {"Cargo.toml": cargo_workspace("1.2.3")}, "crates:.", "Cargo.toml"),
    ("no [package] version line",
     {"Cargo.toml": cargo_package('rust-version = "1.80"')}, "crates:.", "Cargo.toml"),
    ("a workspace version with no [workspace.package] version",
     {"Cargo.toml": cargo_workspace(None), "crates/core/Cargo.toml": CORE_INLINE},
     "crates:crates/core", "Cargo.toml"),
    ("the root as both, with no [workspace.package] version",
     {"Cargo.toml": cargo_workspace(None, package_line="version.workspace = true")},
     "crates:.", "Cargo.toml"),
    ("a missing Cargo.toml", {}, "crates:rs", "rs/Cargo.toml"),
    ("a <parent>-only pom", {"pom.xml": pom(None)}, "maven-central:.", "pom.xml"),
    ("a property reference", {"lib/pom.xml": pom("${revision}")}, "maven-central:lib",
     "lib/pom.xml"),
    ("a missing pom.xml", {}, "maven-central:lib", "lib/pom.xml"),
    # VERIFY F1: a DOCTYPE or ENTITY declaration is refused (the internal DTD defines the version).
    ("an internal DTD", {"pom.xml": pom_with_internal_dtd()}, "maven-central:.", "pom.xml"),
    # VERIFY F5: the root element is `project`, plain or `{...}project`; anything else is refused.
    ("a root other than <project>", {"pom.xml": pom_rooted("settings")}, "maven-central:.",
     "pom.xml"),
    ("a namespaced root other than <project>",
     {"lib/pom.xml": pom_rooted(f'settings xmlns="{POM_NAMESPACE}"', "settings")},
     "maven-central:lib", "lib/pom.xml"),
    ("a namespaced root ending in project",
     {"pom.xml": pom_rooted(f'parentproject xmlns="{POM_NAMESPACE}"', "parentproject")},
     "maven-central:.", "pom.xml"),
)


class CratesMavenRefusalsTest(_TreeCase):
    """§S2 — every refusal under each subcommand: exit 1, one stderr line naming the file, no
    stdout, nothing written."""

    def test_each_refusal_under_stamp_check_and_read(self):
        for case, files, target, named in REFUSALS:
            for argv in (["stamp", "release/1.2.3", "7", target], ["check", "1.2.3", target],
                         ["read", target]):
                with self.subTest(case=case, subcommand=argv[0]):
                    self.assert_refused(files, argv, named)

    def test_a_property_reference_is_refused_even_when_the_parent_carries_the_tag(self):
        # ${revision} is never resolved from elsewhere in the pom, the parent's 9.9.9 included.
        self.assert_refused({"pom.xml": pom("${revision}")}, ["check", "9.9.9", "maven-central:."],
                            "pom.xml")

    def test_a_parent_only_pom_is_refused_even_when_the_parents_version_is_the_tag(self):
        self.assert_refused({"pom.xml": pom(None)}, ["check", "9.9.9", "maven-central:."],
                            "pom.xml")


# ------------------------------------------------------------------ read ----

class ReadSubcommandTest(_SourceCase):
    """§S2 — ``read <target>...``: the one reader of version sources."""

    def test_read_prints_every_version_source_in_argv_order(self):
        files = {"pyproject.toml": pyproject_hatch(), HATCH_PATH: init_py('__version__ = "1.0.0"'),
                 "pkg/package.json": package_json("2.0.0"),
                 "Cargo.toml": cargo_workspace("3.0.0"), "crates/core/Cargo.toml": CORE_INLINE,
                 "lib/pom.xml": pom("4.0.0")}
        targets = ["pypi:.", "npm:pkg", "crates:crates/core", "maven-central:lib"]
        self.assert_reads(files, targets, ["1.0.0", "2.0.0", "3.0.0", "4.0.0"])
        self.assert_reads(files, list(reversed(targets)), ["4.0.0", "3.0.0", "2.0.0", "1.0.0"])

    def test_read_prints_a_dev_version_as_it_is_without_refusing(self):
        # read compares nothing: it reports what the source holds.
        files = {"pyproject.toml": pyproject_static("1.2.3.dev4"),
                 "Cargo.toml": cargo_package('version = "0.9.0"')}
        self.assert_reads(files, ["pypi:.", "crates:."], ["1.2.3.dev4", "0.9.0"])

    def test_read_exits_1_with_one_line_per_refusal(self):
        files = {"Cargo.toml": cargo_workspace("1.2.3"), "lib/pom.xml": pom(None),
                 "pkg/package.json": package_json("1.2.3")}
        for label, tree, (code, _out, err) in self.run_both(
                files, ["read", "crates:.", "npm:pkg", "maven-central:lib"]):
            with self.subTest(runner=label):
                self.assertEqual(code, 1, f"§S2: read exits 1 on a refusal; stderr={err!r}")
                self.assertNotIn("Traceback", err)
                lines = err.splitlines()
                self.assertEqual(len(lines), 2, f"§S2: one stderr line per refusal; got {err!r}")
                self.assertIn("Cargo.toml", lines[0], f"the crates refusal first; {lines!r}")
                self.assertIn("lib/pom.xml", lines[1], f"the Maven refusal second; {lines!r}")
                self.assertNotIn("package.json", err, "the readable source is no refusal")
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)))

    def test_a_readable_source_is_never_refused_by_read(self):
        files = {"pom.xml": pom("1.2.3")}
        for label, _tree, (code, out, err) in self.run_both(files, ["read", "maven-central:."]):
            with self.subTest(runner=label):
                self.assertEqual((code, out, err), (0, "maven-central:.\t1.2.3\n", ""))


# ------------------------------------------------------------------ §S1 surfaces ----

class StampVersionTargetSurfacesTest(_TreeCase):
    """§S1 — the script's refusal of a target with no version source, and its docstring, name the
    version-source targets ``pypi``, ``npm``, ``crates`` and ``maven-central``."""

    def test_a_target_without_a_version_source_is_refused_naming_every_form(self):
        for target in ("github-assets", "cargo:.", "maven:lib"):
            for argv in (["stamp", "release/1.2.3", "7", target], ["check", "1.2.3", target],
                         ["read", target]):
                with self.subTest(target=target, subcommand=argv[0]):
                    self.assert_refused({}, argv, target, *VERSION_SOURCE_FORMS)


# ================================================================== CR-MDB-084 ====
# The ``arduino:<file>:<MACRO>`` version source (CR-MDB-084 §S5): the one line of ``<file>``
# matching ``#define <MACRO> "X..."`` (optional leading blanks, optional blanks after ``#``, one or
# more blanks between the parts, any run of trailing ``/* ... */`` comments optionally ending in one
# ``//`` comment, LF or CRLF, a leading UTF-8 byte-order mark ignored); read, checked, never stamped; each refusal one stderr line naming the file, exit 1, nothing
# written; a malformed target refused by the existing ``target ... is not <forms>`` line.

#: §S5 — a firmware header, relative to the repository root, and the target naming its macro.
ARDUINO_HEADER = "fw/src/Version.h"
ARDUINO_TARGET = f"arduino:{ARDUINO_HEADER}:FW_VERSION"
#: §S5.1 — the plain define line of version 1.2.3.
FW_DEFINE = '#define FW_VERSION "1.2.3"'


def version_header(define_line: str = FW_DEFINE) -> str:
    """A firmware header holding ``define_line`` among decoys no ``FW_VERSION`` source may match:
    the include guard ``FW_VERSION_H``, the longer macro ``FW_VERSION_MAJOR`` and two other quoted
    versions."""
    return ("#ifndef FW_VERSION_H\n"
            "#define FW_VERSION_H\n"
            "\n"
            "#define FW_VERSION_MAJOR 1\n"
            '#define FW_NAME "fan-controller 9.9.9"\n'
            f"{define_line}\n"
            '#define BOARD_VERSION "9.9.9"\n'
            "\n"
            "#endif\n")


#: §S5.1 — every accepted shape of the one define line, each of version 1.2.3.
ACCEPTED_DEFINES = (
    FW_DEFINE,
    '   #define FW_VERSION "1.2.3"',
    '\t #define FW_VERSION "1.2.3"',
    '#  define FW_VERSION "1.2.3"',
    '# \tdefine\tFW_VERSION \t "1.2.3"',
    '#define FW_VERSION "1.2.3" // the release version',
    '#define FW_VERSION "1.2.3"  /* the release version */',
    '  #  define  FW_VERSION  "1.2.3"  // leading blanks, blanks after #, a trailing comment',
)


class ArduinoVersionSourceTest(_SourceCase):
    """§S5.1/§S5.4 — ``read`` prints the target as given, a tab and the quoted text of the one
    ``#define <MACRO> "X..."`` line; ``check`` passes at the tag; nothing written."""

    def test_each_accepted_define_line_is_read_and_checked(self):
        for line in ACCEPTED_DEFINES:
            with self.subTest(line=line):
                files = {ARDUINO_HEADER: version_header(line)}
                self.assert_reads(files, [ARDUINO_TARGET], ["1.2.3"])
                self.assert_checks(files, "1.2.3", [ARDUINO_TARGET])

    def test_a_crlf_header_is_read_and_checked(self):
        for line in (FW_DEFINE, '#define FW_VERSION "1.2.3" // the release version',
                     '  # define FW_VERSION "1.2.3" /* the release version */'):
            with self.subTest(line=line):
                files = {ARDUINO_HEADER: crlf(version_header(line))}
                self.assert_reads(files, [ARDUINO_TARGET], ["1.2.3"])
                self.assert_checks(files, "1.2.3", [ARDUINO_TARGET])

    def test_a_header_at_the_repository_root_is_read(self):
        self.assert_reads({"Version.h": version_header()}, ["arduino:Version.h:FW_VERSION"],
                          ["1.2.3"])

    def test_the_macro_after_the_last_colon_selects_the_line(self):
        self.assert_reads({ARDUINO_HEADER: version_header()},
                          [f"arduino:{ARDUINO_HEADER}:BOARD_VERSION", ARDUINO_TARGET],
                          ["9.9.9", "1.2.3"])

    def test_read_prints_the_quoted_text_as_it_is_beside_another_source(self):
        files = {ARDUINO_HEADER: version_header('#define FW_VERSION "2.0.0-beta.1"'),
                 "pyproject.toml": pyproject_static("1.2.3")}
        self.assert_reads(files, ["pypi:.", ARDUINO_TARGET], ["1.2.3", "2.0.0-beta.1"])


class ArduinoCheckTest(_SourceCase):
    """§S5.2 — ``check <tag>`` refuses an arduino source off the tag with the one line every source
    gives, naming the header, and writes nothing."""

    def assert_check_output(self, files: dict[str, str], targets: list[str], expected_err: str):
        for label, tree, (code, out, err) in self.run_both(files, ["check", "1.2.4", *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual((code, out, err), (1, "", expected_err))
                self.assertEqual(snapshot(tree), snapshot(self.tree(files)),
                                 "§S5.2: check writes nothing")

    def test_a_header_off_the_tag_fails_with_its_one_line(self):
        self.assert_check_output({ARDUINO_HEADER: version_header()}, [ARDUINO_TARGET],
                                 f"{ARDUINO_HEADER}: version 1.2.3 is not the tag 1.2.4\n")

    def test_a_crlf_header_off_the_tag_names_its_version_without_a_carriage_return(self):
        self.assert_check_output({ARDUINO_HEADER: crlf(version_header())}, [ARDUINO_TARGET],
                                 f"{ARDUINO_HEADER}: version 1.2.3 is not the tag 1.2.4\n")

    def test_only_the_source_off_the_tag_is_named(self):
        files = {ARDUINO_HEADER: version_header(), "pyproject.toml": pyproject_static("1.2.4")}
        self.assert_check_output(files, ["pypi:.", ARDUINO_TARGET],
                                 f"{ARDUINO_HEADER}: version 1.2.3 is not the tag 1.2.4\n")


class ArduinoStampTest(_TreeCase):
    """§S5.3 — never stamped: ``stamp`` checks the header against the ref, prints ``X.Y.Z`` and
    leaves it byte for byte; a pypi source beside it is still stamped."""

    def assert_stamps(self, files: dict[str, str], targets: list[str], expected: dict[str, str]):
        for label, tree, (code, out, err) in self.run_both(
                files, ["stamp", "release/1.2.3", "7", *targets]):
            with self.subTest(runner=label, targets=targets):
                self.assertEqual((code, out, err), (0, "1.2.3\n", ""))
                self.assertEqual(snapshot(tree), snapshot(self.tree(expected)))

    def test_a_header_at_the_refs_version_is_left_byte_for_byte(self):
        for text in (version_header(), crlf(version_header(ACCEPTED_DEFINES[-1]))):
            with self.subTest(text=text[:40]):
                files = {ARDUINO_HEADER: text}
                self.assert_stamps(files, [ARDUINO_TARGET], files)

    def test_a_pypi_target_beside_it_is_still_stamped(self):
        py = pyproject_static("1.2.3")
        files = {"pyproject.toml": py, ARDUINO_HEADER: version_header()}
        expected = dict(files, **{"pyproject.toml": with_version(
            py, 'version = "1.2.3"\ndependencies', 'version = "1.2.3.dev7"\ndependencies')})
        self.assert_stamps(files, ["pypi:.", ARDUINO_TARGET], expected)

    def test_a_header_version_other_than_the_refs_is_refused_writing_nothing(self):
        for version in ("1.2.2", "1.2.3-dev.7", "1.2.4"):
            with self.subTest(version=version):
                files = {"pyproject.toml": pyproject_static("1.2.3"),
                         ARDUINO_HEADER: version_header(f'#define FW_VERSION "{version}"')}
                self.assert_refused(files, ["stamp", "release/1.2.3", "7", "pypi:.",
                                            ARDUINO_TARGET], ARDUINO_HEADER, version, "1.2.3")


class ArduinoSourceRefusalsTest(_TreeCase):
    """§S5.2 — each refusal of a well-formed arduino target, under ``stamp``, ``check`` and
    ``read``: exit 1, one stderr line naming the file, nothing written (a pypi source beside it
    unstamped)."""

    ARGVS = (["stamp", "release/1.2.3", "7", "pypi:.", ARDUINO_TARGET],
             ["check", "1.2.3", ARDUINO_TARGET], ["read", ARDUINO_TARGET])

    def assert_source_refused(self, files: dict[str, str]):
        """Each subcommand refused with one line naming the header — a refusal of its source, not
        the malformed-target line (``target ... is not <forms>``), which names it too."""
        for argv in self.ARGVS:
            with self.subTest(subcommand=argv[0]):
                self.assert_refused(files, argv, ARDUINO_HEADER)
                for label, _tree, (_code, _out, err) in self.run_both(files, argv):
                    with self.subTest(runner=label):
                        self.assertFalse(err.startswith("target "),
                                         f"§S5.2: a well-formed target's source refusal; {err!r}")

    def assert_refused_everywhere(self, header: str | None):
        files = {"pyproject.toml": pyproject_static("1.2.3")}
        if header is not None:
            files[ARDUINO_HEADER] = header
        self.assert_source_refused(files)

    def test_a_missing_header_is_refused_naming_it(self):
        self.assert_refused_everywhere(None)

    def test_an_unreadable_header_is_refused_naming_it(self):
        self.assert_source_refused({
            "pyproject.toml": pyproject_static("1.2.3"),
            f"{ARDUINO_HEADER}/placeholder": "a directory where the header should be\n"})

    def test_a_header_with_no_such_line_is_refused_naming_it(self):
        for text in (version_header(""),
                     version_header('// #define FW_VERSION "1.2.3"'),
                     version_header('#define FW_VERSION_STRING "1.2.3"'),
                     version_header('#undef FW_VERSION')):
            with self.subTest(text=text):
                self.assert_refused_everywhere(text)

    def test_a_header_with_two_such_lines_is_refused_naming_it(self):
        for second in (FW_DEFINE, '  #  define FW_VERSION "1.2.4" // the other branch'):
            with self.subTest(second=second):
                self.assert_refused_everywhere(version_header(f"{FW_DEFINE}\n{second}"))

    def test_a_macro_defined_without_a_double_quoted_string_is_refused_naming_it(self):
        for line in ("#define FW_VERSION 123", "#define FW_VERSION FW_BASE_VERSION",
                     "#define FW_VERSION '1.2.3'", "#define FW_VERSION 1.2.3"):
            with self.subTest(line=line):
                self.assert_refused_everywhere(version_header(line))


#: §S5.1 (VERIFY F3) — define lines whose trailing comments are a run of ``/* ... */`` comments,
#: optionally ending in one ``//`` comment, each of version 1.2.3.
COMMENT_RUN_DEFINES = (
    '#define FW_VERSION "1.2.3" /* a */ // b',
    '#define FW_VERSION "1.2.3" /* a */ /* b */',
    '#define FW_VERSION "1.2.3"/* a *//* b */  /* c */\t// d',
)
#: §S5.1 — values that are not a double-quoted string, behind a run of trailing comments or
#: followed by text that is no comment.
NOT_A_STRING_DEFINES = (
    "#define FW_VERSION 123 /* a */ // b",
    "#define FW_VERSION FW_BASE_VERSION /* a */ /* b */",
    '#define FW_VERSION "1.2.3" /* a */ junk',
)
#: §S5.1 (VERIFY F4) — the UTF-8 byte-order mark a header may lead with.
BYTE_ORDER_MARK = "\ufeff"


class ArduinoCommentRunAndByteOrderMarkTest(_SourceCase):
    """§S5.1 (VERIFY F3, F4) — a run of trailing ``/* ... */`` comments, optionally ending in one
    ``//`` comment, is read; a leading byte-order mark is ignored and never written back; a value
    that is not a double-quoted string is still refused with its one line."""

    def test_a_run_of_trailing_comments_is_read_and_checked(self):
        for line in COMMENT_RUN_DEFINES:
            for text in (version_header(line), crlf(version_header(line))):
                with self.subTest(text=text):
                    files = {ARDUINO_HEADER: text}
                    self.assert_reads(files, [ARDUINO_TARGET], ["1.2.3"])
                    self.assert_checks(files, "1.2.3", [ARDUINO_TARGET])

    def test_a_header_leading_with_a_byte_order_mark_is_read_and_checked(self):
        for text in (BYTE_ORDER_MARK + FW_DEFINE + "\n",
                     BYTE_ORDER_MARK + version_header(),
                     crlf(BYTE_ORDER_MARK + FW_DEFINE + " /* a */ // b\n")):
            with self.subTest(text=text):
                files = {ARDUINO_HEADER: text}
                self.assert_reads(files, [ARDUINO_TARGET], ["1.2.3"])
                self.assert_checks(files, "1.2.3", [ARDUINO_TARGET])

    def test_stamp_leaves_a_byte_order_mark_header_byte_for_byte(self):
        files = {ARDUINO_HEADER: BYTE_ORDER_MARK + FW_DEFINE + "\n"}
        for label, tree, (code, out, err) in self.run_both(
                files, ["stamp", "release/1.2.3", "7", ARDUINO_TARGET]):
            with self.subTest(runner=label):
                self.assertEqual((code, out, err), (0, "1.2.3\n", ""))
                self.assertEqual((tree / ARDUINO_HEADER).read_bytes(),
                                 b"\xef\xbb\xbf" + FW_DEFINE.encode() + b"\n")

    def test_a_value_that_is_not_a_double_quoted_string_is_still_refused_exactly(self):
        expected = f"{ARDUINO_HEADER}: #define FW_VERSION is not a double-quoted string\n"
        for line in NOT_A_STRING_DEFINES:
            for text in (version_header(line), BYTE_ORDER_MARK + line + "\n"):
                files = {ARDUINO_HEADER: text}
                for label, tree, (code, out, err) in self.run_both(
                        files, ["check", "1.2.3", ARDUINO_TARGET]):
                    with self.subTest(text=text, runner=label):
                        self.assertEqual((code, out, err), (1, "", expected))
                        self.assertEqual(snapshot(tree), snapshot(self.tree(files)))


class ArduinoMalformedTargetTest(_TreeCase):
    """§S5.2 — a malformed arduino target (no macro, an empty file, a macro that is not a C
    identifier) is refused by the existing ``target ... is not <forms>`` line, its forms naming
    ``arduino:<file>:<MACRO>``; the macro is what follows the last ``:``."""

    MALFORMED = ("arduino", f"arduino:{ARDUINO_HEADER}", "arduino::FW_VERSION",
                 f"arduino:{ARDUINO_HEADER}:", f"arduino:{ARDUINO_HEADER}:1FW",
                 f"arduino:{ARDUINO_HEADER}:FW-VERSION", f"arduino:{ARDUINO_HEADER}:FW.VERSION")

    def test_each_malformed_target_is_refused_naming_it_and_every_form(self):
        files = {ARDUINO_HEADER: version_header()}
        for target in self.MALFORMED:
            for argv in (["stamp", "release/1.2.3", "7", target], ["check", "1.2.3", target],
                         ["read", target]):
                with self.subTest(target=target, subcommand=argv[0]):
                    self.assert_refused(files, argv, f"target {target!r} is not ",
                                        *VERSION_SOURCE_FORMS)


if __name__ == "__main__":
    unittest.main()
