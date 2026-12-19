"""Gates for the Model B Pi package, ``pi-package/`` (CR-MDB-029 \u00a7S1).

What is gated:

- ``pi-package/package.json``: the \u00a7S1 fields (name, version, keywords,
  license, ``pi`` manifest, peer dependency), no ``dependencies`` key;
- ``pi-package/`` carries no ``skills/`` directory and names no ``.claude``
  or ``.omp`` path in any file;
- ``pi-package/README.md`` is the install guide's marked regions as
  ``generator/build.py`` renders them, and ``build.py --check`` fails on a
  one-byte drift in a region of the guide (a drift in the README itself is a
  row of ``tests/test_agent_generator.py``'s drift test);
- CR-MDB-058 §S4: the package ships ``CHANGELOG.md``, copied at publish time —
  ``files`` is exactly ``["extensions", "CHANGELOG.md"]``, ``release.yml``'s
  ``publish-npm`` job copies the root ``CHANGELOG.md`` into ``pi-package/``
  before ``npm publish`` (read as text, the copy line executed in a temp
  workspace), ``.gitignore`` lists ``pi-package/CHANGELOG.md``, and git tracks
  no ``pi-package/CHANGELOG.md``.

Orchestrator rulings (2026-09-24, on the cycle-111 RED design):

- D1 \u2014 README rendering: the lines strictly between each begin/end
  marker pair, in guide order, each region's leading and trailing blank lines
  trimmed, regions joined by exactly one blank line, the file ending in a
  single newline. No marker lines, no title, no banner. :func:`render_readme`
  below is this test's own oracle; the README is compared to it byte for byte.
  MIGRATED at CR-MDB-126 (§S2; was: no title, no banner): the README opens with
  a fixed header — ``# @anthill-tec/modelb-pi``, a blank line, one line saying
  it is Model B's Pi package providing worktree isolation for sub-agent
  dispatch, a blank line — and the rest of it (:func:`split_readme_header`) is
  compared to :func:`render_readme` byte for byte.
- D2 \u2014 the marked-region convention has one parser,
  ``tests.test_install_guide.parse_marked_regions``, reused here.
- D3 \u2014 the README is a target of every ``build.py`` invocation (like
  the codec copy): ``build`` writes it, ``--check`` prints
  ``pi-package/README.md`` when it drifts, ``--list`` prints its path.
- D4 \u2014 drift gates mutate the live file one byte and restore it in a
  ``finally`` (the ``tests/test_agent_generator.py`` pattern); a byte changed
  OUTSIDE every region leaves ``--check`` clean.
- D5 \u2014 ``peerDependencies`` is exactly
  ``{"@earendil-works/pi-coding-agent": "*"}``; other top-level keys
  (``description``, ...) are not gated; the path gate is the regex
  :data:`HARNESS_HOME_PATH`. MIGRATED at CR-MDB-058 C2 RED (§S4; was: ``files``
  not gated): ``files`` is now gated, exactly ``["extensions", "CHANGELOG.md"]``.
- Q1 \u2014 this cycle pins only the agreement between ``pi.extensions`` and
  the files under ``pi-package/extensions/`` (a missing or empty directory
  counts as an empty list); the exact ``["extensions/worktree.ts"]``
  pin (CR-MDB-047 \u00a7S4: ``sandesh-watcher.ts`` removed) belongs to the
  extension's own cycle.
- Q2 \u2014 ``version`` is the npm-semver form of ``modelb_axi.__version__``
  (a PEP 440 ``0.1.0.dev0`` is not valid npm semver): ``X.Y.Z`` unchanged;
  ``X.Y.Z.devN`` \u2192 ``X.Y.Z-dev.N``; ``X.Y.ZaN``/``bN``/``rcN`` \u2192
  ``X.Y.Z-alpha.N``/``-beta.N``/``-rc.N``. :func:`npm_semver` is this test's
  oracle, table-tested below; where the product keeps the mapping is not
  pinned.

Retired by CR-MDB-047 (§S4: ``sandesh-watcher.ts`` is removed; listed here per
"Removed", amended at 5dd8a36 for VERIFY F2): the module
``tests/test_pi_sandesh_watcher.py`` — its base case ``SandeshWatcherTestCase``
and every test it ran — and its loader, ``tests/fixtures/pi_watcher_harness.mjs``.
Sandesh's own extension, sandesh-pi, now supervises the wake, so none has a
successor here. The 25 retired tests, by id:

  - ``tests.test_pi_sandesh_watcher.SandeshWatcherRegistrationTest.test_factory_registers_the_sandesh_watcher_tool_and_the_watcher_command``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherRegistrationTest.test_tool_schema_declares_start_status_stop_and_address_project``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_start_spawns_sandesh_notify_with_exactly_to_and_project``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_start_spawns_the_child_with_pythonunbuffered_so_the_banner_is_not_held``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_start_reports_ready_naming_the_address_only_after_the_banner``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_start_does_not_hang_when_the_child_exits_without_a_banner``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_start_while_one_runs_reports_it_and_spawns_nothing``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_stop_tool_terminates_the_child``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_watcher_stop_command_terminates_the_child``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_status_tool_names_the_running_address``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherStartTest.test_watcher_status_command_names_the_running_address``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_0_wakes_once_naming_the_ids_and_quoted_fetch_and_relaunches_at_once``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_0_again_with_the_same_ids_does_not_wake_and_retries_every_30s``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_status_during_a_retry_does_not_name_the_dead_childs_pid``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_0_without_ids_wakes_again_after_a_relaunch_reports_no_mail``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_0_with_the_same_ids_wakes_again_after_a_relaunch_reports_no_mail``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_0_with_new_ids_wakes_again``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_2_relaunches_once_silently``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_three_exit_2_within_a_minute_surface_and_stop_relaunching``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_2_spread_over_more_than_a_minute_keeps_relaunching_silently``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_1_surfaces_usage_or_configuration_error_without_relaunch``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_3_surfaces_tombstoned_project_without_relaunch``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_4_surfaces_eviction_without_relaunch``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_exit_5_surfaces_already_live_dedup_without_relaunch``
  - ``tests.test_pi_sandesh_watcher.SandeshWatcherExitTest.test_signal_exit_surfaces_the_signal_without_relaunch``

Stdlib only.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._helpers import workflow_job, workflow_job_working_directory, workflow_steps
from tests.test_install_guide import parse_marked_regions

REPO_ROOT = Path(__file__).resolve().parent.parent
PI_PACKAGE = REPO_ROOT / "pi-package"
PACKAGE_JSON = PI_PACKAGE / "package.json"
PI_README = PI_PACKAGE / "README.md"
EXTENSIONS_DIR = PI_PACKAGE / "extensions"
GUIDE = REPO_ROOT / "docs" / "install-guide.md"
BUILD_PY = REPO_ROOT / "generator" / "build.py"
PI_README_REL = "pi-package/README.md"

PACKAGE_NAME = "@anthill-tec/modelb-pi"
PEER_DEPENDENCIES = {"@earendil-works/pi-coding-agent": "*"}


#: The semver 2.0.0 grammar (semver.org, the suggested regular expression).
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

_PEP440_RE = re.compile(r"^(\d+\.\d+\.\d+)(?:\.dev(\d+)|(a|b|rc)(\d+))?$")
_PRE_LABELS = {"a": "alpha", "b": "beta", "rc": "rc"}


def npm_semver(version: str) -> str:
    """The npm-semver form of a PEP 440 version (orchestrator ruling Q2)."""
    match = _PEP440_RE.match(version)
    if not match:
        raise ValueError(f"no npm-semver mapping for version {version!r}")
    release, dev, pre, pre_n = match.groups()
    if dev is not None:
        return f"{release}-dev.{int(dev)}"
    if pre is not None:
        return f"{release}-{_PRE_LABELS[pre]}.{int(pre_n)}"
    return release


def render_readme(guide_text: str) -> str:
    """The Pi package README for ``guide_text`` (orchestrator ruling D1)."""
    regions, faults = parse_marked_regions(guide_text)
    if faults or not regions:
        raise AssertionError(f"the guide's marked regions are malformed: {faults or 'none'}")
    lines = guide_text.splitlines()
    blocks = []
    for _name, begin, end in regions:
        body = lines[begin + 1:end]
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()
        blocks.append("\n".join(body))
    return "\n\n".join(blocks) + "\n"


def _manifest() -> dict:
    if not PACKAGE_JSON.is_file():
        raise AssertionError(f"{PACKAGE_JSON.relative_to(REPO_ROOT)} does not exist")
    data = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise AssertionError(f"package.json must be a JSON object, got {type(data).__name__}")
    return data


def _run_build(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(BUILD_PY), *args],
        capture_output=True, text=True, timeout=60,
    )


def _flip_byte(data: bytes, at: int) -> bytes:
    """``data`` with the ASCII letter at ``at`` swapped for another letter."""
    old = data[at:at + 1]
    new = b"b" if old != b"b" else b"c"
    return data[:at] + new + data[at + 1:]


def _first_letter(data: bytes) -> int:
    """Byte offset of the first ASCII letter in ``data``."""
    match = re.search(rb"[A-Za-z]", data)
    if match is None:
        raise AssertionError("no letter to drift")
    return match.start()


def _first_letter_between(data: bytes, start_line: int, end_line: int) -> int:
    """Byte offset of the first ASCII letter on a line strictly between two
    0-based line indices (the marker lines of one region)."""
    offset = 0
    for i, line in enumerate(data.splitlines(keepends=True)):
        if start_line < i < end_line:
            match = re.search(rb"[A-Za-z]", line)
            if match:
                return offset + match.start()
        offset += len(line)
    raise AssertionError("no letter inside the region")


class PiPackageManifestTest(unittest.TestCase):
    """\u00a7S1 AC1 \u2014 ``pi-package/package.json`` carries the \u00a7S1 fields."""

    def test_name_is_the_anthill_tec_scoped_package(self):
        self.assertEqual(_manifest().get("name"), PACKAGE_NAME)

    def test_version_is_the_npm_semver_form_of_the_package_dunder_version(self):
        from modelb_axi import __version__
        expected = npm_semver(__version__)
        version = _manifest().get("version")
        self.assertIsInstance(version, str, f"package.json version must be a string, got {version!r}")
        assert isinstance(version, str)
        self.assertEqual(
            version, expected,
            f"package.json version must be the npm-semver form of modelb_axi.__version__ "
            f"{__version__!r} (ruling Q2), i.e. {expected!r}; got {version!r}",
        )
        self.assertRegex(version, SEMVER_RE, "package.json version must be valid semver 2.0.0")

    def test_keywords_are_exactly_pi_package(self):
        self.assertEqual(_manifest().get("keywords"), ["pi-package"])

    def test_repository_is_model_bs_github_repository_as_a_git_object(self):
        """CR-MDB-127 §S1 AC1 — npm provenance matches ``repository.url`` against the repository
        that built the package, and refuses the publish (E422) when it does not."""
        self.assertEqual(
            _manifest().get("repository"),
            {"type": "git", "url": "https://github.com/anthill-tec/model-b"},
            "CR-MDB-127 §S1: package.json names its repository for npm provenance",
        )

    def test_peer_dependencies_are_exactly_the_pi_coding_agent_at_any_version(self):
        self.assertEqual(_manifest().get("peerDependencies"), PEER_DEPENDENCIES)

    def test_manifest_declares_no_dependencies_key(self):
        manifest = _manifest()
        self.assertNotIn(
            "dependencies", manifest,
            f"package.json must carry no 'dependencies' key, got {manifest.get('dependencies')!r}",
        )

    def test_pi_manifest_extensions_agree_with_the_extensions_directory(self):
        pi = _manifest().get("pi")
        self.assertIsInstance(pi, dict, f"package.json 'pi' must be an object, got {pi!r}")
        assert isinstance(pi, dict)
        self.assertEqual(sorted(pi), ["extensions"], "the 'pi' manifest carries only 'extensions'")
        listed = pi["extensions"]
        self.assertIsInstance(listed, list, f"pi.extensions must be a list, got {listed!r}")
        self.assertEqual(len(listed), len(set(listed)), f"pi.extensions lists a file twice: {listed}")
        bad = [e for e in listed if not (isinstance(e, str) and e.startswith("extensions/"))]
        self.assertEqual(bad, [], "every pi.extensions entry must be 'extensions/<file>'")
        on_disk = sorted(
            p.relative_to(PI_PACKAGE).as_posix() for p in EXTENSIONS_DIR.rglob("*") if p.is_file()
        ) if EXTENSIONS_DIR.is_dir() else []
        self.assertEqual(
            sorted(listed), on_disk,
            "pi.extensions must list exactly the files under pi-package/extensions/",
        )


class PiPackageReadmeTest(unittest.TestCase):
    """\u00a7S1 AC2 \u2014 ``pi-package/README.md`` is the guide's marked regions as
    ``build.py`` renders them; ``--check`` fails on a one-byte drift in
    either."""

    def _assert_check_names_readme_after(self, target: Path, at_of) -> None:
        original = target.read_bytes()
        try:
            target.write_bytes(_flip_byte(original, at_of(original)))
            self.assertEqual(
                len(target.read_bytes()), len(original), "precondition: a one-byte drift"
            )
            result = _run_build("--check")
        finally:
            target.write_bytes(original)
        self.assertEqual(target.read_bytes(), original, f"{target} must be restored")
        self.assertEqual(
            result.returncode, 1,
            f"build.py --check must exit 1 after a one-byte drift in {target.relative_to(REPO_ROOT)}, "
            f"got rc={result.returncode}\nstdout:\n{result.stdout[:2000]}",
        )
        drifted = result.stdout.split("drifted", 1)[-1].splitlines()
        self.assertIn(
            PI_README_REL, [ln.strip() for ln in drifted],
            f"--check must list {PI_README_REL} as drifted, got:\n{result.stdout[:2000]}",
        )

    def test_check_fails_naming_readme_on_a_one_byte_guide_region_drift(self):
        regions, faults = parse_marked_regions(GUIDE.read_text(encoding="utf-8"))
        self.assertEqual(faults, [])
        _name, begin, end = regions[0]
        self._assert_check_names_readme_after(
            GUIDE, lambda data: _first_letter_between(data, begin, end))

    def test_check_stays_clean_on_a_one_byte_guide_drift_outside_every_region(self):
        # Regression pin (ruling D4): the README carries only the regions, so
        # the guide's title (line 1, outside every region) is not rendered.
        self.assertTrue(PI_README.is_file(), f"{PI_README_REL} must exist")
        original = GUIDE.read_bytes()
        regions, _faults = parse_marked_regions(original.decode("utf-8"))
        self.assertLess(0, regions[0][1], "precondition: line 1 sits outside every region")
        at = _first_letter(original.splitlines(keepends=True)[0])
        mutated = _flip_byte(original, at)
        self.assertEqual(
            render_readme(mutated.decode("utf-8")), render_readme(original.decode("utf-8")),
            "precondition: a correct renderer ignores the title",
        )
        try:
            GUIDE.write_bytes(mutated)
            result = _run_build("--check")
        finally:
            GUIDE.write_bytes(original)
        self.assertEqual(GUIDE.read_bytes(), original, f"{GUIDE} must be restored")
        self.assertEqual(
            result.returncode, 0,
            f"a byte outside every region must not drift the README, got:\n{result.stdout[:2000]}",
        )


# ------------------------------------------------------------------ CR-MDB-058 §S4 ----

RELEASE_YML = REPO_ROOT / ".github" / "workflows" / "release.yml"
#: §S4 — ``package.json`` ``files``; npm adds ``package.json`` and ``README.md`` on its own.
PACKAGE_FILES = ["extensions", "CHANGELOG.md"]
#: The root ``CHANGELOG.md`` a copy line is run against; its em dash must survive the copy.
_SAMPLE_ROOT_CHANGELOG = (
    "# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- The root copy — its dash survives.\n"
)
_NPM_PUBLISH = re.compile(r"npm publish\b")


def _copy_line_faults(line: str, working_directory: str) -> list[str]:
    """Run ``line`` in the ``shell: bash`` form (``bash --noprofile --norc -eo pipefail``),
    stricter than the default ``bash -e`` of a step without ``shell:``, from
    ``working_directory`` under a temp workspace holding a root ``CHANGELOG.md`` and an empty ``pi-package/``. The faults when
    it does not leave ``pi-package/CHANGELOG.md`` byte-identical to the root file, with the root
    file still in place."""
    work = Path(tempfile.mkdtemp(prefix="publish-npm-copy-"))
    try:
        workspace = work / "workspace"
        (workspace / "pi-package").mkdir(parents=True)
        (work / "home").mkdir()
        root_changelog = workspace / "CHANGELOG.md"
        root_changelog.write_text(_SAMPLE_ROOT_CHANGELOG, encoding="utf-8")
        expected = root_changelog.read_bytes()
        cwd = workspace / working_directory.replace("${{ github.workspace }}", ".")
        if not cwd.is_dir():
            return [f"publish-npm: the copy runs from {working_directory!r}, "
                    "which is not a directory of the workspace"]
        env = dict(os.environ, GITHUB_WORKSPACE=str(workspace), HOME=str(work / "home"))
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", line],
            cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30,
            stdin=subprocess.DEVNULL,
        )
        faults = []
        if result.returncode != 0:
            faults.append(f"publish-npm: the copy line {line!r} failed (exit {result.returncode})")
        copied = workspace / "pi-package" / "CHANGELOG.md"
        if not copied.is_file():
            faults.append(f"publish-npm: {line!r} leaves no pi-package/CHANGELOG.md")
        elif copied.read_bytes() != expected:
            faults.append("publish-npm: pi-package/CHANGELOG.md is not the root CHANGELOG.md "
                          "byte for byte")
        if not root_changelog.is_file() or root_changelog.read_bytes() != expected:
            faults.append("publish-npm: the root CHANGELOG.md must be copied, not moved or changed")
        return faults
    finally:
        shutil.rmtree(work, ignore_errors=True)


def npm_changelog_copy_faults(workflow_text: str) -> list[str]:
    """CR-MDB-058 §S4 — ``publish-npm`` copies the root ``CHANGELOG.md`` into ``pi-package/``
    before ``npm publish``. Exactly one command line of the job names ``CHANGELOG.md``; it runs
    before the one ``npm publish`` line (an earlier step, or earlier in the same ``run``
    block); and, executed from its working directory (the step's, else the job's default, else
    the workspace), it leaves a byte-identical copy. ``[]`` when all of that holds."""
    job = workflow_job(workflow_text, "publish-npm")
    default = workflow_job_working_directory(job) or "."
    lines = [
        (s, n, step, raw.strip())
        for s, step in enumerate(workflow_steps(job))
        for n, raw in enumerate(step["run"])
        if raw.strip() and not raw.strip().startswith("#")
    ]
    publishes = [(s, n) for s, n, _step, line in lines if _NPM_PUBLISH.match(line)]
    if len(publishes) != 1:
        return [f"publish-npm: expected one `npm publish` line; found {len(publishes)}"]
    copies = [(s, n, step, line) for s, n, step, line in lines if "CHANGELOG.md" in line]
    if len(copies) != 1:
        return ["publish-npm: expected one line copying CHANGELOG.md into pi-package/; "
                f"found {[line for *_rest, line in copies]}"]
    s, n, step, line = copies[0]
    faults = []
    if (s, n) >= publishes[0]:
        faults.append("publish-npm: the CHANGELOG.md copy must run before `npm publish`")
    faults += _copy_line_faults(line, step["working-directory"] or default)
    return faults


class PiPackageChangelogTest(unittest.TestCase):
    """CR-MDB-058 §S4 — the npm package ships ``CHANGELOG.md``, copied at publish time and
    never committed under ``pi-package/``."""

    def test_files_are_exactly_extensions_and_the_changelog(self):
        files = _manifest().get("files")
        self.assertEqual(files, PACKAGE_FILES,
                         f"§S4: package.json files must be exactly {PACKAGE_FILES}; got {files!r}")

    def test_publish_npm_copies_the_root_changelog_into_the_package_before_npm_publish(self):
        self.assertEqual(npm_changelog_copy_faults(RELEASE_YML.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
