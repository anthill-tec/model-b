"""The published artifacts: package metadata, one version, archive contents,
and the sdist -> wheel -> isolated install path PyPI users take.

Scope: §S1 (publishable metadata, one version) and §S2 (the built artifacts
install and work) of the PyPI-publishing change. Every assertion reads the
REAL artifacts: the test builds an sdist from the repository with
``uv build --sdist`` into a temp dir, then a wheel FROM THAT SDIST (the path
PyPI users take), and reads ``METADATA`` and archive listings from them.
Nothing is built into the repository and nothing is uploaded anywhere.

Orchestrator rulings (2026-09-24, cycle 106) these tests pin:

- R1 (classifiers, families only): exactly one ``License ::`` classifier and
  it is ``License :: OSI Approved :: MIT License``;
  ``Environment :: Console`` present. The full list is not pinned.
  MIGRATED at CR-MDB-064 C1 RED ("§S1", the published floor is 3.14; was:
  ``… :: 3.11`` present and none below 3.11): ``Programming Language ::
  Python :: 3``, ``… :: 3 :: Only`` and ``… :: 3.14`` present, and no
  ``Programming Language :: Python :: <version>`` below 3.14. The
  ``Requires-Python`` pin moves from ``>=3.11`` to ``>=3.14`` with it, and
  ``PyprojectPythonFloorTest`` reads the same two facts from
  ``pyproject.toml`` without a build.
- R2 (one version): the hatch mechanism is not pinned. ``[project]`` has no
  ``version`` key and lists ``version`` in ``dynamic``; the wheel's
  ``Version`` equals ``__version__`` in ``modelb_axi/__init__.py``; and a
  behavioural probe rewrites ``__version__`` to ``9.9.9`` in a temp copy of
  the build inputs and expects a ``9.9.9`` wheel.
- R3 (the guide names the PyPI project page) is prose in the guide's
  ``## Marked regions``, reviewed rather than tested.
- R4 (§S2): an acceptance pin that passes before the metadata change (the
  sdist already carries every asset root); proven the other way by a
  mutation done by hand at RED time (not a committed test) — an sdist
  built without ``hooks-src`` failed it. §S1 assertions are deliberately
  NOT folded into it.
- R5 (the PyPI links): MIGRATED at CR-MDB-058 C2 RED (§S3; was: no
  ``Project-URL`` and no ``Home-page`` while the repository is private). The
  wheel built from the sdist carries exactly two ``Project-URL`` lines, the
  PEP 753 well-known labels ``Changelog`` (the ``CHANGELOG.md`` on ``master``,
  which holds the released copy) and ``Release Notes`` (the GitHub releases
  page), and still no ``Home-page``. ``PyprojectUrlsTest`` reads the same
  table from ``pyproject.toml`` without a build.

CR-MDB-069 §S1: ``IsolatedWheelBuildGateTest`` reads the source of
``tests/test_tooling_detachment.py`` and ``tests/test_project_registry_schema.py``
and fails if either names a non-isolated build (``NON_ISOLATED_BUILD_MARKERS``),
if either does not import ``build_wheel`` from here by name or binds its own
(both found through the AST since CR-MDB-052 §S1 item 5), or if either
built-wheel check does not call ``build_wheel`` or calls ``skipTest``;
``IsolatedWheelBuildCheckerProofTest`` proves its checker on sample source
both ways.

Sandbox: every ``modelb-axi`` run passes ``--modelb-home`` and
``--target-root`` into a temp dir, with ``MODELB_HOME``, ``XDG_DATA_HOME``,
``HOME`` and ``PI_CODING_AGENT_DIR`` pointed at temp paths; the install uses
an isolated ``UV_TOOL_DIR``/``UV_TOOL_BIN_DIR``.

Stdlib only.
"""

import atexit
import email.parser
import email.policy
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

from tests._helpers import FAKE_SANDESH_SCRIPT as _FAKE_SANDESH
from tests._helpers import FAKE_UV_SCRIPT as _FAKE_UV
from tests._helpers import decode_axi, strip_line_comments, write_interpreter_fixture
from tests.pi_capability_sandbox import (
    AGENT_DIR_ENV,
    make_home,
    make_provisioned_agent_dir,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = REPO_ROOT / "pyproject.toml"
LICENSE = REPO_ROOT / "LICENSE"
GUIDE = REPO_ROOT / "docs" / "install-guide.md"
MODULE_INIT = REPO_ROOT / "modelb_axi" / "__init__.py"

#: §S1 — the three directories no artifact may carry.
EXCLUDED_ROOTS = ("tests", "archive", "audits")


REQUIRES_PYTHON = ">=3.14"
#: CR-MDB-058 §S3 — ``[project.urls]``, and the two ``Project-URL`` lines the wheel carries.
PROJECT_URLS = {
    "Changelog": "https://github.com/anthill-tec/model-b/blob/master/CHANGELOG.md",
    "Release Notes": "https://github.com/anthill-tec/model-b/releases",
}
PROJECT_URL_LINES = [f"{label}, {url}" for label, url in PROJECT_URLS.items()]


#: Directory names never copied into the version-probe build tree.
_COPY_IGNORE = shutil.ignore_patterns(
    ".git", ".venv", "__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache",
    "test-reports", ".benchmarks", ".lean-ctx", ".lavish", ".coverage",
    "dist", "build", "node_modules",
)

_INIT_FLAGS = (
    "--name", "X", "--token", "xproj", "--acronym", "XP",
    "--mode", "solo", "--repo-shape", "standalone",
    "--stacks", "python", "--owner", "tester",
)
TDD_ROLES = ("red", "green", "verify", "fix")
POLICY_REL = Path(".pi") / "extensions" / "pi-permission-system" / "config.json"


# ---------------------------------------------------------------------------
# Pure checkers (proven both ways in PackageMetadataCheckerProofTest)
# ---------------------------------------------------------------------------


def package_version() -> str:
    match = re.search(r'__version__\s*=\s*"([^"]+)"', MODULE_INIT.read_text(encoding="utf-8"))
    if not match:
        raise AssertionError(f"could not find __version__ in {MODULE_INIT}")
    return match.group(1)


def parse_metadata(text: str):
    return email.parser.Parser(policy=email.policy.compat32).parsestr(text)


# ---------------------------------------------------------------------------
# Building (into temp dirs only)
# ---------------------------------------------------------------------------

def _uv() -> str:
    uv = shutil.which("uv")
    if uv is None:
        raise AssertionError("`uv` not found on PATH -- cannot build the artifacts "
                             "(guarded, not skipped)")
    return uv


#: The one uv cache every ``uv build`` of this test run shares (:func:`_shared_uv_cache`).
_UV_CACHE: Path | None = None


def _shared_uv_cache() -> Path:
    """The run's uv cache: a temp dir created under the system temp directory by the first
    build that needs it, then reused, so the build backend is fetched once per run rather than
    once per build. :func:`_remove_shared_uv_cache` removes it when the run ends."""
    global _UV_CACHE
    if _UV_CACHE is None or not _UV_CACHE.is_dir():
        _UV_CACHE = Path(tempfile.mkdtemp(prefix="modelb-uv-cache-"))
    return _UV_CACHE


def _remove_shared_uv_cache() -> None:
    """Remove the run's uv cache, if a build made one (registered to run at exit)."""
    global _UV_CACHE
    if _UV_CACHE is not None:
        shutil.rmtree(_UV_CACHE, ignore_errors=True)
        _UV_CACHE = None


atexit.register(_remove_shared_uv_cache)


def _run_uv_build(args: list[str], out_dir: Path) -> Path:
    """``uv build`` into ``out_dir``. CR-MDB-052 §S1 item 4: with no ``UV_CACHE_DIR`` set,
    uv's cache is the run's shared temp cache (:func:`_shared_uv_cache`), so the build writes
    nothing under ``HOME`` or ``XDG_CACHE_HOME``. A ``UV_CACHE_DIR`` the caller set is kept: the
    release workflow's offline run (``UV_OFFLINE=1``) builds from the cache it warmed first."""
    cache = os.environ.get("UV_CACHE_DIR") or str(_shared_uv_cache())
    result = subprocess.run(
        [_uv(), "build", *args, "--out-dir", str(out_dir)],
        capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL,
        env={**os.environ, "UV_CACHE_DIR": cache},
    )
    if result.returncode != 0:
        raise AssertionError(
            f"`uv build {' '.join(args)}` must succeed; exit={result.returncode}\n"
            f"stderr={result.stderr[-3000:]}"
        )
    return out_dir


def build_sdist(source: Path, out_dir: Path) -> Path:
    _run_uv_build([str(source), "--sdist"], out_dir)
    found = sorted(out_dir.glob("*.tar.gz"))
    if len(found) != 1:
        raise AssertionError(f"expected exactly one sdist in {out_dir}; got {found}")
    return found[0]


def build_wheel(source: Path, out_dir: Path) -> Path:
    """``source`` is an sdist archive or a source tree."""
    _run_uv_build([str(source), "--wheel"], out_dir)
    found = sorted(out_dir.glob("*.whl"))
    if len(found) != 1:
        raise AssertionError(f"expected exactly one wheel in {out_dir}; got {found}")
    return found[0]


_BUILD_ROOT: Path | None = None
_ARTIFACTS: tuple[Path, Path] | None = None


def artifacts() -> tuple[Path, Path]:
    """``(sdist, wheel-built-from-that-sdist)``, built once per module run."""
    global _BUILD_ROOT, _ARTIFACTS
    if _ARTIFACTS is None:
        _BUILD_ROOT = Path(tempfile.mkdtemp(prefix="modelb-publish-build-"))
        sdist = build_sdist(REPO_ROOT, _BUILD_ROOT / "sdist")
        wheel = build_wheel(sdist, _BUILD_ROOT / "wheel")
        _ARTIFACTS = (sdist, wheel)
    return _ARTIFACTS


def tearDownModule():
    global _ARTIFACTS, _BUILD_ROOT
    if _BUILD_ROOT is not None:
        shutil.rmtree(_BUILD_ROOT, ignore_errors=True)
    # CR-MDB-058 C2 (orchestrator-approved): drop the cache too, so a later module's artifacts() rebuilds instead of reading the deleted build.
    _ARTIFACTS = None
    _BUILD_ROOT = None


def sdist_members(sdist: Path) -> dict[str, tarfile.TarInfo]:
    """sdist members keyed by path relative to the ``<name>-<version>/`` root."""
    with tarfile.open(sdist) as tar:
        out = {}
        for info in tar.getmembers():
            _root, _sep, rel = info.name.partition("/")
            if rel and info.isfile():
                out[rel] = info
        return out


def sdist_read(sdist: Path, rel: str) -> bytes:
    with tarfile.open(sdist) as tar:
        for info in tar.getmembers():
            if info.name.partition("/")[2] == rel:
                handle = tar.extractfile(info)
                if handle is None:
                    raise AssertionError(f"{rel} in {sdist.name} is not a regular file")
                return handle.read()
    raise AssertionError(f"{rel} not in {sdist.name}")


def wheel_names(wheel: Path) -> list[str]:
    with zipfile.ZipFile(wheel) as zf:
        return [n for n in zf.namelist() if not n.endswith("/")]


def wheel_dist_info(wheel: Path) -> str:
    dirs = {n.split("/", 1)[0] for n in wheel_names(wheel) if n.split("/", 1)[0].endswith(".dist-info")}
    if len(dirs) != 1:
        raise AssertionError(f"expected one .dist-info dir in {wheel.name}; got {sorted(dirs)}")
    return dirs.pop()


def wheel_read(wheel: Path, name: str) -> bytes:
    with zipfile.ZipFile(wheel) as zf:
        return zf.read(name)


def wheel_metadata(wheel: Path):
    text = wheel_read(wheel, f"{wheel_dist_info(wheel)}/METADATA").decode("utf-8")
    return parse_metadata(text)


def _pyproject() -> dict:
    with open(PYPROJECT, "rb") as fh:
        return tomllib.load(fh)


# ---------------------------------------------------------------------------
# §S1 — LICENSE
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# §S1 — wheel METADATA
# ---------------------------------------------------------------------------

class WheelMetadataTest(unittest.TestCase):
    """§S1 AC2 — read from ``METADATA`` of a wheel built (from the sdist) in
    the test."""

    @classmethod
    def setUpClass(cls):
        cls.sdist, cls.wheel = artifacts()
        cls.meta = wheel_metadata(cls.wheel)

    def test_license_expression_is_mit_and_the_license_file_ships_in_the_wheel(self):
        self.assertEqual(self.meta.get_all("License-Expression"), ["MIT"],
                         "§S1: METADATA must carry exactly `License-Expression: MIT`")
        self.assertEqual(self.meta.get_all("License-File"), ["LICENSE"],
                         "§S1: METADATA must name exactly one License-File, LICENSE")
        shipped = f"{wheel_dist_info(self.wheel)}/licenses/LICENSE"
        self.assertIn(shipped, wheel_names(self.wheel),
                      "§S1: the wheel must carry the license file under .dist-info/licenses/")
        self.assertTrue(LICENSE.is_file(), "§S1: LICENSE must exist at the repository root")
        self.assertEqual(wheel_read(self.wheel, shipped), LICENSE.read_bytes(),
                         "§S1: the wheel's license file must be the repository LICENSE")

    def test_requires_python_is_3_14_and_only_the_changelog_and_release_notes_urls_are_published(self):
        # MIGRATED at CR-MDB-064 C1 RED (§S1; was `>=3.11`). MIGRATED at
        # CR-MDB-058 C2 RED (§S3): renamed from
        # test_requires_python_is_3_14_and_no_project_url_is_published; its URL
        # half moves from "no Project-URL while private" to §S3's two lines.
        self.assertEqual(self.meta.get_all("Requires-Python"), [REQUIRES_PYTHON],
                         "§S1: the built wheel must publish `Requires-Python: >=3.14`")
        project_urls = self.meta.get_all("Project-URL") or []
        self.assertCountEqual(project_urls, PROJECT_URL_LINES,
                              f"CR-MDB-058 §S3: the wheel carries exactly {PROJECT_URL_LINES}; "
                              f"got {project_urls!r}")
        self.assertEqual(self.meta.get_all("Home-page"), None,
                         "CR-MDB-058 §S3: Home-page stays absent")

    def test_description_body_is_the_install_guide_as_markdown(self):
        self.assertEqual(
            (self.meta.get("Description-Content-Type") or "").split(";")[0].strip(),
            "text/markdown",
            "§S1: the readme is markdown (docs/install-guide.md)",
        )
        body = str(self.meta.get_payload() or "")
        guide = GUIDE.read_text(encoding="utf-8")
        self.assertTrue(body.strip(), "§S1: METADATA must carry a description body")
        self.assertEqual(body.rstrip("\n"), guide.rstrip("\n"),
                         "§S1: the description body must be docs/install-guide.md, unchanged")


# ---------------------------------------------------------------------------
# §S1 — one version
# ---------------------------------------------------------------------------

class SingleVersionSourceTest(unittest.TestCase):
    """§S1 AC3 + ruling R2 — ``__version__`` is the only version source."""

    def test_built_wheel_version_equals_package_dunder_version(self):
        # Pin — equal at RED only because both literals agree today; the
        # probe below is what proves the build READS __version__.
        _sdist, wheel = artifacts()
        expected = package_version()
        self.assertEqual(wheel_metadata(wheel).get("Version"), expected)
        self.assertTrue(wheel.name.startswith(f"modelb_axi-{expected}-"),
                        f"wheel filename must carry {expected}; got {wheel.name}")

    def test_changing_dunder_version_alone_changes_the_built_version(self):
        root = Path(tempfile.mkdtemp(prefix="modelb-publish-version-probe-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        tree = root / "src"
        shutil.copytree(REPO_ROOT, tree, ignore=_COPY_IGNORE, symlinks=True)
        init = tree / "modelb_axi" / "__init__.py"
        text = init.read_text(encoding="utf-8")
        probed, count = re.subn(r'__version__\s*=\s*"[^"]+"', '__version__ = "9.9.9"', text)
        self.assertEqual(count, 1, "precondition: exactly one __version__ assignment")
        init.write_text(probed, encoding="utf-8")
        wheel = build_wheel(tree, root / "out")
        self.assertEqual(
            wheel_metadata(wheel).get("Version"), "9.9.9",
            "§S1: with __version__ = \"9.9.9\" and nothing else changed, the build "
            f"must produce 9.9.9; got {wheel.name}",
        )
        self.assertTrue(wheel.name.startswith("modelb_axi-9.9.9-"), wheel.name)


# ---------------------------------------------------------------------------
# §S1 — archive contents
# ---------------------------------------------------------------------------

class ArtifactContentsTest(unittest.TestCase):
    """§S1 AC4 — what the sdist and the wheel carry."""

    @classmethod
    def setUpClass(cls):
        cls.sdist, cls.wheel = artifacts()

    def test_sdist_carries_license_and_install_guide(self):
        members = sdist_members(self.sdist)
        missing = [rel for rel in ("LICENSE", "docs/install-guide.md") if rel not in members]
        self.assertEqual(missing, [], f"§S1: the sdist must contain {missing}")
        self.assertEqual(sdist_read(self.sdist, "docs/install-guide.md"), GUIDE.read_bytes())
        self.assertEqual(sdist_read(self.sdist, "LICENSE"), LICENSE.read_bytes())

    def test_no_artifact_carries_tests_archive_or_audits(self):
        # Pin — true at RED; guards the sdist include list GREEN widens.
        offenders = [f"sdist:{rel}" for rel in sdist_members(self.sdist)
                     if rel.split("/", 1)[0] in EXCLUDED_ROOTS]
        for name in wheel_names(self.wheel):
            parts = name.split("/")
            if parts[0] in EXCLUDED_ROOTS or (
                    parts[:2] == ["modelb_axi", "_assets"] and len(parts) > 2
                    and parts[2] in EXCLUDED_ROOTS):
                offenders.append(f"wheel:{name}")
        self.assertEqual(offenders, [], "§S1: no artifact may carry tests/, archive/ or audits/")

    def test_wheel_carries_every_tracked_file_of_every_force_include_root(self):
        # Pin — true at RED; guards the sdist -> wheel path losing an asset.
        force_include = (_pyproject().get("tool", {}).get("hatch", {}).get("build", {})
                         .get("targets", {}).get("wheel", {}).get("force-include", {}))
        # MIGRATED at CR-MDB-068 C1 RED (§S2): four roots -> five; workflows-src joins them.
        self.assertEqual(
            sorted(force_include),
            ["generator", "hooks-src", "scripts", "skills-src", "workflows-src"],
            "precondition: the five force-include asset roots (CR-MDB-031 §S4 dropped "
            "contracts; CR-MDB-068 §S2 added workflows-src)",
        )
        names = set(wheel_names(self.wheel))
        for src, dest in force_include.items():
            tracked = subprocess.run(
                ["git", "ls-files", "--", src], cwd=REPO_ROOT,
                capture_output=True, text=True, check=True,
            ).stdout.split()
            with self.subTest(root=src):
                self.assertTrue(tracked, f"precondition: {src} has tracked files")
                missing = [f for f in tracked if f"{dest}{f[len(src):]}" not in names]
                self.assertEqual(missing, [], f"§S1: the wheel must carry every file of {src}")


# ---------------------------------------------------------------------------
# §S2 — sdist -> wheel -> isolated install -> installer + init
# ---------------------------------------------------------------------------


def exercise_sdist(test: unittest.TestCase, sdist: Path) -> None:
    """§S2: build a wheel FROM ``sdist``, install it into an isolated tool
    dir, run the installed installer and ``init`` into sandboxes. Raises
    the test's failure on the first broken step."""
    root = Path(tempfile.mkdtemp(prefix="modelb-publish-s2-")).resolve()
    test.addCleanup(shutil.rmtree, root, ignore_errors=True)
    wheel = build_wheel(sdist, root / "wheel")

    tool_dir, tool_bin = root / "uv-tool", root / "uv-bin"
    install_env = dict(os.environ)
    install_env["UV_TOOL_DIR"] = str(tool_dir)
    install_env["UV_TOOL_BIN_DIR"] = str(tool_bin)
    install = subprocess.run(
        [_uv(), "tool", "install", str(wheel), "--force"],
        capture_output=True, text=True, timeout=300, env=install_env,
        stdin=subprocess.DEVNULL,
    )
    test.assertEqual(install.returncode, 0,
                     f"§S2: the wheel must install into the isolated tool dir; "
                     f"stderr={install.stderr[-2000:]}")
    binary = tool_bin / "modelb-axi"
    test.assertTrue(binary.exists(), f"§S2: {binary} must exist after the install")

    home = make_home(root / "home", crucible_manifest=False)
    agent_dir = make_provisioned_agent_dir(root / "agent")
    modelb_home, target_root, fake_bin = root / "modelb-home", root / "target", root / "fakebin"
    for d in (modelb_home, target_root, fake_bin, root / "xdg"):
        d.mkdir(parents=True)
    # MIGRATED at CR-MDB-064 C2 RED (§S7): the shared installer fixture — a `python3` at
    # the 3.14 floor (the interpreter is required, CR-MDB-064 §S2) and a `uv` answering
    # `uv python find --system '>=3.14'`, otherwise this module's fake.
    write_interpreter_fixture(fake_bin, uv_body=_FAKE_UV)
    (fake_bin / "sandesh").write_text(_FAKE_SANDESH, encoding="utf-8")
    (fake_bin / "sandesh").chmod(0o755)

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)  # the repo copy must never shadow the install
    env.update({
        "HOME": str(home), AGENT_DIR_ENV: str(agent_dir),
        "MODELB_HOME": str(modelb_home), "XDG_DATA_HOME": str(root / "xdg"),
        "PATH": str(fake_bin),
    })
    installed = subprocess.run(
        [str(binary), "--yes", "--harnesses", "pi", "--stacks", "python",
         "--modelb-home", str(modelb_home), "--target-root", str(target_root)],
        capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=env,
    )
    axi = decode_axi(installed.stdout)
    test.assertEqual(axi.get("outcome"), "installed",
                     f"§S2: the installed binary's installer run must reach `installed`; "
                     f"exit={installed.returncode} stdout={installed.stdout!r} "
                     f"stderr={installed.stderr[-2000:]!r}")
    test.assertEqual(installed.returncode, 0)
    with open(modelb_home / "install.toml", "rb") as fh:
        asset_root = Path(str(tomllib.load(fh).get("install", {}).get("asset_root", "")))
    test.assertEqual(asset_root.parts[-2:], ("modelb_axi", "_assets"),
                     f"§S2: assets must come from the installed package; got {asset_root}")
    test.assertTrue(str(asset_root).startswith(str(tool_dir.resolve())),
                    f"§S2: asset root must live under the isolated UV_TOOL_DIR; got {asset_root}")

    project = root / "work" / "proj"
    project.mkdir(parents=True)
    init_env = dict(env, PATH=os.pathsep.join([str(fake_bin), "/usr/bin", "/bin"]))
    init = subprocess.run(
        [str(binary), "--yes", "init", *_INIT_FLAGS, "--target", str(project),
         "--modelb-home", str(modelb_home), "--no-commit"],
        capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=init_env,
    )
    test.assertEqual(init.returncode, 0,
                     f"§S2: the installed binary's init must succeed; stdout={init.stdout!r} "
                     f"stderr={init.stderr[-2000:]!r}")
    agents = project / ".pi" / "agents"
    # MIGRATED at CR-MDB-103 (§S4.3): scoped to the phase agents (*-agent.md), and the
    # general-purpose definition checked present beside them.
    rendered = sorted(p.name for p in agents.glob("*-agent.md")) if agents.is_dir() else []
    test.assertTrue((agents / "general-purpose.md").is_file(),
                    "§S2.2: init places the general-purpose definition")
    test.assertEqual(rendered, sorted(f"python-{r}-agent.md" for r in TDD_ROLES),
                     "§S2: init must render exactly the four Pi agents for the python stack")
    for role in TDD_ROLES:
        text = (agents / f"python-{role}-agent.md").read_text(encoding="utf-8")
        test.assertIn(f"\nname: python-{role}-agent\n", text,
                      f"§S2: python-{role}-agent.md must carry its name in the frontmatter")
    policy = project / POLICY_REL
    test.assertTrue(policy.is_file(), f"§S2: init must render the project policy {POLICY_REL}")
    data = json.loads(strip_line_comments(policy.read_text(encoding="utf-8")))
    test.assertEqual(data.get("permission", {}).get("*"), "ask",
                     "§S2: the rendered policy must fall back to `ask`")


class BuiltArtifactsInstallAndWorkTest(unittest.TestCase):
    """§S2 AC1 — ruling R4: an acceptance pin (passes at RED)."""

    def test_wheel_built_from_sdist_installs_isolated_and_runs_installer_and_init(self):
        sdist, _wheel = artifacts()
        exercise_sdist(self, sdist)


# ---------------------------------------------------------------------------
# Checker proofs — the pure checkers pass a conforming input and catch faults
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# CR-MDB-069 §S1: every built-wheel check builds through build_wheel, isolated
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    unittest.main()
