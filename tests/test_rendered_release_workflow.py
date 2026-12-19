"""The rendered ``release.yml`` for every stack and target set (CR-MDB-068 §S4), its action pin
table (§S2), and its command lines executed under ``bash -e`` (CR-MDB-070's way).

Contract: ``docs/changes/CR-MDB-068-release-and-ci-workflow-templates.md`` §S4 (CR-MDB-070's
shape: one workflow, test jobs with no ``if:`` gating every publish, ``create-release`` on the
``master`` push, the guarded publishes on the release event).

The matrix (§S4 AC): each stack alone and all six together, crossed with the target sets none,
``pypi``, ``npm:pkg``, ``github-assets`` and ``pypi,npm:pkg,github-assets``; plus ``pypi:py`` for
a ``pypi`` sub-directory. Every structural class reads the rendered text with the stdlib readers
in ``tests/_helpers.py`` and this module (moved here from the deleted ``tests/test_release_rehearsal.py``) — they read every key this
module needs (job keys, ``needs:``, permissions, a step's ``uses``/``with``/``env``/``id``/``if``/
``working-directory``, ``defaults.run``), so none is extended.

Each class also runs, through a ``*ConformingSampleProofTest`` subclass, against a hand-written
workflow meeting §S4 for two combinations (:data:`SAMPLE_FULL`, :data:`SAMPLE_ALL_STACKS`):
proof that a renderer written to the spec can pass what the real render must. The two execution
classes that need the new ``stamp_version.py`` (``RehearseStampExecutionTest``,
``CreateReleaseCheckExecutionTest``) have no sample proof: the script does not exist yet.

CR-MDB-068 C5 RED (VERIFY F6/F7) adds the setup-wording classes: ``SetupWordingCheckerProofTest``
(:func:`tag_admission_faults` and :func:`setup_items` proved both ways on sample text) and
``RenderedHeaderSetupTest`` (the rendered header's setup items). CR-MDB-104 §S5.3 removes their
npm-order pins (``npm_token_faults``, ``NpmSetupTaskTest`` and the npm header item's order check),
prose pins on a text §S4 changes.

CR-MDB-071 (§S1-§S4) extends the matrix with the target sets ``crates``, ``maven-central``,
``crates:a,maven-central:b`` and all five (:data:`FULL_TARGETS`, which :data:`SAMPLE_FULL` now
meets): the crates and maven-central rehearsal steps (``RenderedRehearseTest._consume``), the
``publish-crates`` and ``publish-maven-central`` jobs, their setup items, the crates.io auth
action's pin (``CratesAuthActionPinTest``), the bundle check run under ``bash -e`` on sample zips
(``MavenBundleCheckExecutionTest``), and ``init``'s crates task (``CratesSetupTaskTest``). The
first-publish reader takes the token (:func:`first_publish_token_faults`).

CR-MDB-084 §S6.3 extends the matrix with the arduino target sets (:data:`ARDUINO_TARGET_SETS`):
an ``arduino:<file>:<MACRO>`` target is versioned (the check and stamp lines) and publishes nothing
(no setup item, rehearsal step or publish job; :func:`publishing`), and the header names "the
guarded publishes" only with a publishing target. ``RenderedArduinoTargetTest`` pins its lines
exactly; ``ArduinoTargetExecutionTest`` runs them under ``bash -e``.

CR-MDB-104 §S1.1/§S5.1 adds ``test-python``'s "Install the project" step: its rendered ``run`` lines
executed under ``bash -eo pipefail`` against five sample projects with a stub ``pip``
(``InstallTheProjectExecutionTest``), and the job's five steps, the install step fourth.

CR-MDB-114 (§S1, §S2, §S3 python, §S3.1, §S5) makes ``test-python`` hermetic: its nine steps, the
install and cache steps before the hermetic runner's install, sysctl, probe and runner steps, each
asserted on the render exactly (``RenderedTestJobsTest``), never run; the ``crucible-axi`` pin
from one constant (``HermeticPinTest``); the cache step run with a stub ``uv``
(``CacheTheBuildBackendExecutionTest``); and the header's hermetic paragraphs
(``RenderedHeaderTest``). The samples carry the same texts, from ``tests/_helpers.py``.

CR-MDB-114 §S4 (R3) makes ``test-arduino`` hermetic: the ``ci-test`` check first and outside the
runner, §S4's optional ``ci-setup`` step, setup-uv, then §S1's steps around ``ci-test``, asserted on
the render exactly (``RenderedTestJobsTest``); only the two project steps are run, by name
(``ArduinoTestJobExecutionTest``); arduino joins the pin (``HermeticPinTest``).

Stdlib only.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from modelb_axi import scaffold
from tests._helpers import (
    CACHE_BUILD_BACKEND_STEP,
    DEVELOP_HEADER,
    DEVELOP_HEADER_AFTER,
    DEVELOP_HEADER_BEFORE,
    HERMETIC_HEADER,
    HERMETIC_HEADER_AFTER,
    HERMETIC_HEADER_BEFORE,
    HERMETIC_INSTALL_STEP,
    INSTALL_PROJECT_STEP,
    PUSH_BRANCHES_LINES,
    PYTHON_HERMETIC_COMMAND,
    VISIBILITIES,
    cache_build_backend_step,
    hermetic_install_run,
    hermetic_steps,
    install_project_step,
    workflow_job,
    workflow_job_env,
    workflow_job_key,
    workflow_job_names,
    workflow_job_permissions,
    workflow_job_working_directory,
    workflow_key,
    workflow_permissions,
    workflow_push_triggers,
    workflow_run_step,
    workflow_steps,
    write_executable,
)
from tests.test_workflow_render import (
    MARKER_PREFIX,
    RELEASE_YML,
    SECTION,
    STAMP,
    render_files,
    workflows_module,
)
from tests.test_workflow_scripts import cargo_package, pom

# ---- moved here 2026-12-19 from tests/test_release_rehearsal.py (deleted that day) ----

_SHA = "11d5960a326750d5838078e36cf38b85af677262"


_PIN_LINE = re.compile(r"^\s*(?:-\s+)?uses:\s*(.*?)\s*$")


_PINNED = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}\s+# v\d+\.\d+\.\d+")


def action_pin_faults(text: str) -> list[str]:
    """§S2 — every ``uses:`` line of a workflow is pinned to a 40-hex commit SHA with its release
    version in a ``# vX.Y.Z`` comment. One fault per line that is not; ``[]`` when all are."""
    faults = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = _PIN_LINE.match(line)
        if match and not _PINNED.fullmatch(match.group(1)):
            faults.append(f"line {number}: {match.group(1)!r} is not pinned to a SHA with a "
                          "# vX.Y.Z comment")
    return faults


# MIGRATED at CR-MDB-070 C1 RED (§S1): no tag pattern; pushes to master, release/** and hotfix/**.
#: CR-MDB-115 §S3 — a private project's push branches (the render unchanged by CR-MDB-115).
PRIVATE_BRANCHES = ("master", "release/**", "hotfix/**")


# MIGRATED at CR-MDB-070 C1 RED (§S2): was the tag push; now the master push, or a dispatch on master.
CREATE_RELEASE_IF = ("github.ref == 'refs/heads/master' && (github.event_name == 'push' || "
                     "github.event_name == 'workflow_dispatch')")


# MIGRATED at CR-MDB-070 C1 RED (§S3): was any dispatch or any branch push; now a push or a dispatch
# on a release or hotfix ref only.
REHEARSE_IF = ("(startsWith(github.ref, 'refs/heads/release/') || startsWith(github.ref, "
               "'refs/heads/hotfix/')) && (github.event_name == 'push' || github.event_name == "
               "'workflow_dispatch')")


#: CR-MDB-070 §S4 — the registry publishes still run on the release event only.
PUBLISH_IF = "github.event_name == 'release'"


#: CR-MDB-070 §S2 — the version check's and the release step's ``if:`` and ``TAG``.
TAG_STEP_IF = "steps.tag.outputs.tag != ''"


TAG_FROM_STEP = "${{ steps.tag.outputs.tag }}"


#: CR-MDB-070 §S2 — the ``id: tag`` step's line when ``HEAD`` carries no ``X.Y.Z`` tag.
NO_TAG_NOTICE = "::notice::no version tag at HEAD — nothing to release"


NPM_DRY_RUN = "npm publish --dry-run --access public --tag dev"


#: The jobs as CR-MDB-067 left them, read with every ``uses:`` reduced to its action name.
#: MIGRATED at CR-MDB-070 C1 RED (§S2/§S4): no longer the file's text but the baseline the
#: reshaped jobs are measured against — ``create-release``'s release step keeps its command lines;
#: ``publish-pypi`` and ``publish-npm`` keep every step after the new checkout and guard, unchanged
#: apart from pins. ``create-release`` is without its ``if:`` line.
CREATE_RELEASE_TODAY: str = """\
  create-release:
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout
      - name: Tag matches the package version
        run: |
          python3 - <<'PY'
          import os, pathlib, re, sys
          text = pathlib.Path("modelb_axi/__init__.py").read_text()
          version = re.search(r'__version__\\s*=\\s*"([^"]+)"', text)[1]
          tag = os.environ["GITHUB_REF_NAME"]
          if version != tag:
              sys.exit(f"tag {tag} != __version__ {version}")
          PY
      - name: Create the GitHub Release
        env:
          GH_TOKEN: ${{ secrets.RELEASE_PAT }}
          TAG: ${{ github.ref_name }}
        run: |
          python3 .github/scripts/changelog_section.py CHANGELOG.md "$TAG" > "$RUNNER_TEMP/notes.md"
          if ! gh release view "$TAG" >/dev/null 2>&1; then
            gh release create "$TAG" --notes-file "$RUNNER_TEMP/notes.md" --verify-tag
          fi"""


def normalised_if(value: str | None) -> str:
    """An ``if:`` expression with its whitespace collapsed and none just inside a parenthesis, so a
    folded or re-wrapped expression compares equal to its one-line form."""
    flat = " ".join((value or "").split())
    return re.sub(r"\s+\)", ")", re.sub(r"\(\s+", "(", flat))


def job_keys(job: list[str]) -> list[str]:
    """The job's own keys, in order, read at the job's key indent only (CR-MDB-070 §S2/§S4)."""
    base = len(job[0]) - len(job[0].lstrip()) + 2
    keys = []
    for line in job[1:]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        match = re.match(r"(\s*)([\w-]+):", line)
        if match and len(match.group(1)) == base:
            keys.append(match.group(2))
    return keys


def job_needs(job: list[str]) -> list[str] | None:
    """The job's ``needs:`` as a list — ``needs: test``, ``needs: [test]`` and a block list all
    read as ``["test"]`` — ``None`` when the job declares none (CR-MDB-070 §S1)."""
    value = workflow_job_key(job, "needs")
    if value is None:
        return None
    if value.startswith("[") and value.endswith("]"):
        return [part.strip().strip("'\"") for part in value[1:-1].split(",") if part.strip()]
    if value:
        return [value]
    base = len(job[0]) - len(job[0].lstrip()) + 2
    start = next(i for i, line in enumerate(job)
                 if re.match(rf"\s{{{base}}}needs:\s*(?:#.*)?$", line))
    items = []
    for line in job[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= base:
            break
        if line.strip().startswith("- "):
            items.append(line.strip()[2:].split(" #", 1)[0].strip().strip("'\""))
    return items


#: CR-MDB-070 — a ``release.yml`` meeting every §S1–§S5 item (``@PIN`` stands for a pinned ref).
#: Every release-file class below also runs against it (the ``*ConformingSampleProofTest``
#: subclasses), proving that a workflow written to the spec passes what the real file must.
#: MIGRATED at CR-MDB-068 C2 RED (§S7): the shape CR-MDB-068 §S4 renders for Model B's stack and
#: targets (``python``; ``pypi``, ``npm:pi-package``), its marker line aside: the project-neutral
#: header, the ``test-python`` job without sandbox variables, ``needs: [test-python]``, the version
#: check and the stamp through ``stamp_version.py`` with the versioned targets, the CHANGELOG.md copy
#: from ``$GITHUB_WORKSPACE``.
#: MIGRATED at CR-MDB-104 (§S1.1): ``test-python`` gains "Install the project" before the suite.
CONFORMING_RELEASE = r"""# Release workflow: the project's test jobs gate every publish.
#
# The test jobs run in every run. They carry no `if:` and must never be
# scoped: `needs:` orders jobs only within one run, and a publish that
# needs a skipped job is itself skipped, silently.
#
# - A release or hotfix push runs the tests and the rehearsal.
# - A master push runs the tests and create-release, which releases the
#   version tag at HEAD.
# - A published release runs the tests and the guarded publishes.
# Every publish needs the tests.
#
# Recovery: when the master run finds no version tag at HEAD, dispatch
# the workflow on master.
#
# A red run: when the master run or the release run fails its tests,
# nothing publishes. Re-run the failed jobs; a real failure is fixed on
# a hotfix branch.
#
# One-time setup:
# - repository secret RELEASE_PAT: fine-grained, this repository only,
#   Contents read/write;
# - pypi: environments `pypi` and `testpypi`; the `testpypi` environment
#   admits the `release/**` and `hotfix/**` branches and carries no
#   required reviewers; pending trusted publishers on pypi.org and
#   test.pypi.org for this workflow;
# - npm: environment `npm`; the NPM_TOKEN secret for the first publish,
#   deleted once the npm trusted publisher exists.

name: release

on:
  push:
    branches: [master, "release/**", "hotfix/**"]
  release:
    types: [published]
  workflow_dispatch:

permissions:
  contents: read

jobs:
  test-python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@PIN # v4.4.0
        with:
          fetch-depth: 0
      - uses: actions/setup-python@PIN # v7.0.0
        with:
          python-version: "3.14"
      - uses: astral-sh/setup-uv@PIN # v6.8.0
      - name: Run the tests
        run: python -m unittest discover -s tests -t .

  create-release:
    needs: [test-python]
    if: >-
      github.ref == 'refs/heads/master' &&
      (github.event_name == 'push' || github.event_name == 'workflow_dispatch')
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@PIN # v4.4.0
        with:
          fetch-depth: 0
      - name: The version tag at HEAD
        id: tag
        run: |
          tags=$(git tag --points-at HEAD | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' || true)
          count=$(printf '%s' "$tags" | grep -c . || true)
          if [ "$count" -gt 1 ]; then
            echo "::error::more than one version tag at HEAD: $(echo $tags)"
            exit 1
          fi
          if [ -z "$tags" ]; then
            echo "::notice::no version tag at HEAD — nothing to release"
          fi
          echo "tag=$tags" >> "$GITHUB_OUTPUT"
      - name: The tag matches every version source
        if: steps.tag.outputs.tag != ''
        env:
          TAG: ${{ steps.tag.outputs.tag }}
        run: python3 .github/scripts/stamp_version.py check "$TAG" pypi:. npm:pi-package
      - name: Create the GitHub Release
        if: steps.tag.outputs.tag != ''
        env:
          GH_TOKEN: ${{ secrets.RELEASE_PAT }}
          TAG: ${{ steps.tag.outputs.tag }}
        run: |
          python3 .github/scripts/changelog_section.py CHANGELOG.md "$TAG" > "$RUNNER_TEMP/notes.md"
          if ! gh release view "$TAG" >/dev/null 2>&1; then
            gh release create "$TAG" --notes-file "$RUNNER_TEMP/notes.md" --verify-tag
          fi

  rehearse:
    needs: [test-python]
    if: >-
      (startsWith(github.ref, 'refs/heads/release/') ||
       startsWith(github.ref, 'refs/heads/hotfix/')) &&
      (github.event_name == 'push' || github.event_name == 'workflow_dispatch')
    runs-on: ubuntu-latest
    environment: testpypi
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@PIN # v4.4.0
      - name: Stamp the dev version and check the release notes
        run: |
          version=$(python3 .github/scripts/stamp_version.py stamp "$GITHUB_REF_NAME" "$GITHUB_RUN_NUMBER" pypi:. npm:pi-package)
          python3 .github/scripts/changelog_section.py CHANGELOG.md "$version" > /dev/null
      - uses: astral-sh/setup-uv@PIN # v6.8.0
      - run: uv build
      - uses: pypa/gh-action-pypi-publish@PIN # v1.14.2
        with:
          repository-url: https://test.pypi.org/legacy/
          skip-existing: true
      - uses: actions/setup-node@PIN # v4.4.0
        with:
          node-version: "22"
      - name: npm new enough for the dry-run publish
        run: npm install -g npm@latest
      - name: Ship the root CHANGELOG.md in the package
        working-directory: pi-package
        run: cp "$GITHUB_WORKSPACE/CHANGELOG.md" .
      - name: Dry-run the npm publish
        working-directory: pi-package
        run: npm publish --dry-run --access public --tag dev

  publish-pypi:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@PIN # v4.4.0
        with:
          fetch-depth: 0
      - name: Guard - a version tag on master's history
        run: |
          if ! [[ "$GITHUB_REF" =~ ^refs/tags/[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
            echo "::error::refusing to publish: $GITHUB_REF is not an X.Y.Z tag ref"
            exit 1
          fi
          git fetch --no-tags origin master
          if ! git merge-base --is-ancestor "$GITHUB_SHA" origin/master; then
            echo "::error::refusing to publish: $GITHUB_SHA is not on origin/master"
            exit 1
          fi
      - uses: astral-sh/setup-uv@PIN # v6.8.0
      - run: uv build
      - uses: pypa/gh-action-pypi-publish@PIN # v1.14.2

  publish-npm:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    environment: npm
    permissions:
      contents: read
      id-token: write
    defaults:
      run:
        working-directory: pi-package
    steps:
      - uses: actions/checkout@PIN # v4.4.0
        with:
          fetch-depth: 0
      - name: Guard - a version tag on master's history
        run: |
          if ! [[ "$GITHUB_REF" =~ ^refs/tags/[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
            echo "::error::refusing to publish: $GITHUB_REF is not an X.Y.Z tag ref"
            exit 1
          fi
          git fetch --no-tags origin master
          if ! git merge-base --is-ancestor "$GITHUB_SHA" origin/master; then
            echo "::error::refusing to publish: $GITHUB_SHA is not on origin/master"
            exit 1
          fi
      - uses: actions/setup-node@PIN # v4.4.0
        with:
          node-version: "22"
          registry-url: https://registry.npmjs.org
      - name: npm new enough for Trusted Publishing
        run: npm install -g npm@latest
      - name: Ship the root CHANGELOG.md in the package
        run: cp "$GITHUB_WORKSPACE/CHANGELOG.md" .
      - name: Publish
        env:
          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}
        run: npm publish --provenance --access public
""".replace("@PIN", "@" + _SHA).replace(
    # MIGRATED at CR-MDB-114 (§S1, §S3, §S3.1): the install step, the cache step and the hermetic
    # steps, the suite inside the runner (was: the install step, then the suite run bare).
    "      - name: Run the tests\n        run: python -m unittest discover -s tests -t .\n",
    install_project_step() + cache_build_backend_step()
    + hermetic_steps(PYTHON_HERMETIC_COMMAND)).replace(
    # MIGRATED at CR-MDB-114 (§S5): the header's hermetic paragraphs.
    HERMETIC_HEADER_BEFORE + HERMETIC_HEADER_AFTER,
    HERMETIC_HEADER_BEFORE + HERMETIC_HEADER + HERMETIC_HEADER_AFTER).replace(
    # MIGRATED at CR-MDB-115 (§S3): Model B's file is the public render — the develop paragraph,
    # and the public push branches (was the private line).
    DEVELOP_HEADER_BEFORE + DEVELOP_HEADER_AFTER,
    DEVELOP_HEADER_BEFORE + DEVELOP_HEADER + DEVELOP_HEADER_AFTER).replace(
    PUSH_BRANCHES_LINES["private"], PUSH_BRANCHES_LINES["public"])


CHANGELOG_PREAMBLE = (
    "# Changelog\n\n"
    "All notable changes to this project are documented in this file.\n\n"
    "## [Unreleased]\n\n"
)


CHANGELOG_GOOD = CHANGELOG_PREAMBLE + (
    "## [1.2.3] - 2026-10-14\n\n### Added\n\n- The rehearsed release — its notes body.\n\n"
    "## [1.2.2] - 2026-10-01\n\n### Fixed\n\n- An earlier fix.\n"
)


CHANGELOG_MISSING = CHANGELOG_PREAMBLE + (
    "## [1.2.2] - 2026-10-01\n\n### Fixed\n\n- An earlier fix.\n"
)


CHANGELOG_EMPTY = CHANGELOG_PREAMBLE + (
    "## [1.2.3] - 2026-10-14\n\n### Added\n\n"
    "## [1.2.2] - 2026-10-01\n\n### Fixed\n\n- An earlier fix.\n"
)


def bash_e(lines: list[str], cwd: Path, env: dict) -> subprocess.CompletedProcess:
    """A step's command lines run as GitHub runs a step with no ``shell:`` — ``bash -e``."""
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-e", "-c", "\n".join(lines) + "\n"],
        cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
        stdin=subprocess.DEVNULL,
    )


def _git_env(home: Path) -> dict:
    """A git environment that reads no user or system configuration and commits as a fixed
    identity; no ``GIT_*`` variable of the calling process leaks in."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(HOME=str(home), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
               GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
               GIT_TERMINAL_PROMPT="0")
    return env


def _git(cwd: Path, env: dict, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True,
                            encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise AssertionError(f"fixture: git {' '.join(args)} failed: {result.stderr}")
    return result.stdout.strip()


def _workdir(test: unittest.TestCase, prefix: str) -> tuple[Path, dict]:
    work = Path(tempfile.mkdtemp(prefix=prefix))
    test.addCleanup(shutil.rmtree, work, True)
    (work / "home").mkdir()
    return work, _git_env(work / "home")


def run_tag_step(test: unittest.TestCase, lines: list[str], head_tags: tuple,
                 earlier_tags: tuple = ("1.2.2",)) -> tuple[subprocess.CompletedProcess, str]:
    """Run ``lines`` under ``bash -e`` in a temp repository on ``master``: an earlier commit
    carrying ``earlier_tags``, ``HEAD`` carrying ``head_tags`` (annotated, as git flow tags), and
    ``GITHUB_OUTPUT`` at a temp file. ``(the run, the output file's text)``."""
    work, env = _workdir(test, "create-release-tag-")
    repo = work / "repo"
    _git(work, env, "init", "-q", "-b", "master", str(repo))
    _git(repo, env, "commit", "-q", "--allow-empty", "-m", "earlier")
    for tag in earlier_tags:
        _git(repo, env, "tag", "-a", tag, "-m", tag)
    _git(repo, env, "commit", "-q", "--allow-empty", "-m", "head")
    for tag in head_tags:
        _git(repo, env, "tag", "-a", tag, "-m", tag)
    output = work / "github-output"
    output.write_text("", encoding="utf-8")
    result = bash_e(lines, repo, dict(env, GITHUB_OUTPUT=str(output), GITHUB_REF_NAME="master",
                                      GITHUB_REF="refs/heads/master"))
    return result, output.read_text(encoding="utf-8")


def guard_fixture(test: unittest.TestCase) -> dict:
    """A bare ``origin`` whose ``master`` holds the commit tagged ``1.2.3`` and one commit after
    it, and a clone of it (with an empty ``pi-package/``) holding one more commit, ``side``, on no
    branch of ``origin``: ``{"clone", "env", "tagged", "side"}``."""
    work, env = _workdir(test, "publish-guard-")
    origin, seed, clone = work / "origin.git", work / "seed", work / "clone"
    _git(work, env, "init", "-q", "--bare", "-b", "master", str(origin))
    _git(work, env, "init", "-q", "-b", "master", str(seed))
    _git(seed, env, "commit", "-q", "--allow-empty", "-m", "the release")
    _git(seed, env, "tag", "-a", "1.2.3", "-m", "1.2.3")
    tagged = _git(seed, env, "rev-parse", "HEAD")
    _git(seed, env, "commit", "-q", "--allow-empty", "-m", "master moves on")
    _git(seed, env, "push", "-q", str(origin), "master")
    _git(work, env, "clone", "-q", str(origin), str(clone))
    tree = _git(clone, env, "rev-parse", f"{tagged}^{{tree}}")
    side = _git(clone, env, "commit-tree", tree, "-p", tagged, "-m", "side")
    (clone / "pi-package").mkdir()
    return {"clone": clone, "env": env, "tagged": tagged, "side": side}


def run_guard(fixture: dict, lines: list[str], where: str, ref: str, sha: str
              ) -> subprocess.CompletedProcess:
    """Run a guard's ``lines`` under ``bash -e`` from ``where`` in the fixture's clone, with
    ``GITHUB_REF`` and ``GITHUB_SHA`` set."""
    clone = fixture["clone"]
    return bash_e(lines, clone / where, dict(fixture["env"], GITHUB_REF=ref, GITHUB_SHA=sha,
                                             GITHUB_WORKSPACE=str(clone)))


REPO_ROOT = Path(__file__).resolve().parent.parent

ALL_STACKS = ("python", "bun", "rust", "quarkus", "java", "arduino")
STACK_SETS = tuple((stack,) for stack in ALL_STACKS) + (ALL_STACKS,)
# MIGRATED at CR-MDB-071 (§S3): all five targets (was: ("pypi", "npm:pkg", "github-assets")),
# and the target sets gain crates, maven-central and both in sub-directories (was: none, pypi,
# npm:pkg, github-assets and the full set).
FULL_TARGETS = ("pypi", "npm:pkg", "crates", "maven-central", "github-assets")
#: CR-MDB-071 §S3 AC — crates and maven-central each in a sub-directory.
CRATES_MAVEN_DIRS = ("crates:a", "maven-central:b")
#: CR-MDB-084 §S6 — an arduino version source, in canonical form.
ARDUINO_TARGET = "arduino:fw/v.h:FW_VERSION"
#: CR-MDB-084 §S6.3 AC — arduino alone, beside github-assets and beside pypi (canonical order).
ARDUINO_TARGET_SETS = ((ARDUINO_TARGET,), (ARDUINO_TARGET, "github-assets"),
                       ("pypi", ARDUINO_TARGET))
# MIGRATED at CR-MDB-084 (§S6.3): the arduino target sets join (was: the sets up to FULL_TARGETS).
TARGET_SETS = ((), ("pypi",), ("npm:pkg",), ("crates",), ("maven-central",), CRATES_MAVEN_DIRS,
               ("github-assets",), FULL_TARGETS, *ARDUINO_TARGET_SETS)
#: §S4 AC's matrix, plus a ``pypi`` sub-directory.
MATRIX = tuple(itertools.product(STACK_SETS, TARGET_SETS)) + ((("python",), ("pypi:py",)),)

#: The combination every single-combination class renders.
FULL = (("python",), FULL_TARGETS)
ALL_STACKS_NO_TARGET = (ALL_STACKS, ())

#: CR-MDB-071 §S3 — the crates.io auth action and its measured pin (a lightweight tag).
CRATES_AUTH = "rust-lang/crates-io-auth-action"
_USES = re.compile(r"^\s*(?:-\s+)?uses:\s*([\w.-]+/[\w./-]+)@([0-9a-f]{40})\s+#\s+(v\d+\.\d+\.\d+)\s*$")

#: §S4 — the step lines pinned exactly.
# MIGRATED at CR-MDB-114 (§S3): PYTHON_TEST, the suite run bare, is retired; python's command runs
# inside the hermetic runner (tests._helpers.PYTHON_HERMETIC_COMMAND).
# MIGRATED at CR-MDB-114 (§S3): BUN_TEST, RUST_TEST and MAVEN_TEST, each job's commands run bare
# (was: ["bun install --frozen-lockfile", "bun test"], ["cargo test --workspace --locked"] and
# ["./mvnw -B verify"]), are retired: each part's network step runs first and its test command
# runs inside the hermetic runner.
#: CR-MDB-114 §S3 — bun's network step (the existing one, its name kept) and test command.
BUN_INSTALL_STEP = "Install the locked dependencies"
BUN_INSTALL_RUN = ("bun install --frozen-lockfile",)
# MIGRATED at CR-MDB-123 (§S4): bun's tests run under the client's 30-second timeout (was
# "bun test").
BUN_HERMETIC_COMMAND = "bun test --timeout 30000"
#: CR-MDB-114 §S3 — rust's network step and test command.
RUST_FETCH_STEP = "Fetch the locked dependencies"
RUST_FETCH_RUN = ("cargo fetch --locked",)
RUST_HERMETIC_COMMAND = "cargo test --workspace --locked --offline"
#: CR-MDB-114 §S3 (R5) — maven's network step (one full online ``verify``) and test command; the
#: wrapper's distribution and the local repository under ``$RUNNER_TEMP`` in both.
MAVEN_ONLINE_STEP = "Build and test once online"
MAVEN_ONLINE_RUN = ('MAVEN_USER_HOME="$RUNNER_TEMP/m2-user" ./mvnw -B '
                    '-Dmaven.repo.local="$RUNNER_TEMP/m2" verify',)
MAVEN_HERMETIC_COMMAND = ('env MAVEN_USER_HOME="$RUNNER_TEMP/m2-user" ./mvnw -B -o '
                          '-Dmaven.repo.local="$RUNNER_TEMP/m2" verify')
#: CR-MDB-114 §S1 — the stacks whose test job runs through the hermetic runner.
# MIGRATED at CR-MDB-114 (§S4): arduino joins, so every stack's test job is hermetic (was:
# ("python", "bun", "rust", "quarkus", "java")).
HERMETIC_STACKS = ALL_STACKS
CI_TEST = ".github/scripts/ci-test"
#: CR-MDB-114 §S4 — arduino's check of ``ci-test``, outside the runner and first: today's check,
#: its messages unchanged, with the run moved into the runner (the step's name: this module's).
CI_TEST_CHECK_STEP = "Check the project's CI test script"
CI_TEST_CHECK_RUN = (
    "if ! test -x .github/scripts/ci-test; then",
    '  echo "::error::.github/scripts/ci-test is missing or not executable"',
    "  exit 1",
    "fi",
)
#: CR-MDB-114 §S4 (R3) — arduino's optional ``ci-setup``, run outside the runner, verbatim.
CI_SETUP = ".github/scripts/ci-setup"
CI_SETUP_STEP = "Run the project's CI setup script, if any"
CI_SETUP_RUN = (
    "if test -e .github/scripts/ci-setup; then",
    "  if ! test -x .github/scripts/ci-setup; then",
    '    echo "::error::.github/scripts/ci-setup is not executable"',
    "    exit 1",
    "  fi",
    "  .github/scripts/ci-setup",
    "fi",
)
#: CR-MDB-114 §S3 — arduino's test command inside the runner.
ARDUINO_HERMETIC_COMMAND = CI_TEST
BUILD_ASSETS = ".github/scripts/build-assets"
NOTES_CHECK = 'python3 .github/scripts/changelog_section.py CHANGELOG.md "$version" > /dev/null'
NPM_INSTALL = "npm install -g npm@latest"
NPM_PUBLISH = "npm publish --provenance --access public"
UPLOAD = 'gh release upload "$TAG" dist-assets/* --clobber'
TESTPYPI = {"repository-url": "https://test.pypi.org/legacy/", "skip-existing": "true"}

#: CR-MDB-071 §S3 — the crates and maven-central steps pinned exactly.
CARGO_DRY_RUN = "cargo publish --dry-run --allow-dirty"
CARGO_PUBLISH = "cargo publish"
#: publish-crates: the job env naming the first-publish token, the auth step's if, the publish env.
CARGO_JOB_ENV = {"CARGO_FIRST_TOKEN": "${{ secrets.CARGO_REGISTRY_TOKEN }}"}
CARGO_AUTH_IF = "env.CARGO_FIRST_TOKEN == ''"
CARGO_PUBLISH_ENV = {
    "CARGO_REGISTRY_TOKEN": "${{ steps.auth.outputs.token || secrets.CARGO_REGISTRY_TOKEN }}"}
#: actions/setup-java's inputs: the rehearsal's (temurin 21 and the GPG key), the publish's (those
#: and the Central server credentials, by env-var name).
JAVA_GPG = {"distribution": "temurin", "java-version": "21",
            "gpg-private-key": "${{ secrets.MAVEN_GPG_PRIVATE_KEY }}",
            "gpg-passphrase-env-var": "MAVEN_GPG_PASSPHRASE"}
JAVA_CENTRAL = {**JAVA_GPG, "server-id": "central",
                "server-username-env-var": "MAVEN_CENTRAL_USERNAME",
                "server-password-env-var": "MAVEN_CENTRAL_PASSWORD"}
MAVEN_REHEARSE_ENV = {"MAVEN_GPG_PASSPHRASE": "${{ secrets.MAVEN_GPG_PASSPHRASE }}"}
#: The four MAVEN_* names, each from the repository secret of the same name.
MAVEN_SECRETS = ("MAVEN_CENTRAL_USERNAME", "MAVEN_CENTRAL_PASSWORD", "MAVEN_GPG_PRIVATE_KEY",
                 "MAVEN_GPG_PASSPHRASE")
MAVEN_PUBLISH_ENV = {name: f"${{{{ secrets.{name} }}}}" for name in MAVEN_SECRETS}


def maven_deploy(directory: str, flags: str) -> str:
    """The Maven deploy line, run from the repository root against ``<dir>/pom.xml``."""
    return f"./mvnw -B -ntp -f {directory}/pom.xml deploy -DskipTests {flags}"


MAVEN_REHEARSE_FLAGS = "-DskipUpload=true"
MAVEN_PUBLISH_FLAGS = "-DautoPublish=true -DwaitUntil=PUBLISHED"


# ------------------------------------------------------------------ the model ----

def parse_target(target: str) -> tuple[str, str]:
    """``(name, dir)`` of a canonical target; ``dir`` is ``.`` when none is given.

    MIGRATED at CR-MDB-084 (§S6.2): an ``arduino:<file>:<MACRO>`` target reads as
    ``("arduino", "<file>:<MACRO>")`` — the split is at the first ``:`` only, so the macro stays
    with its file, as ``workflows.parse_target`` returns it."""
    name, _sep, directory = target.partition(":")
    return name, directory or "."


#: The targets carrying a version source (CR-MDB-071 §S1 adds crates and maven-central).
# MIGRATED at CR-MDB-084 (§S6.3): arduino is versioned too (was: the four publishing targets).
VERSIONED_NAMES = ("pypi", "npm", "crates", "maven-central", "arduino")
#: CR-MDB-084 §S6.3 — the versioned targets that publish nothing: no setup item, no rehearsal
#: step, no publish job.
NON_PUBLISHING_NAMES = ("arduino",)


def publishing(targets) -> list[str]:
    """The names of ``targets`` that render a setup item and a publish job (CR-MDB-084 §S6.3)."""
    return [name for name, _directory in map(parse_target, targets)
            if name not in NON_PUBLISHING_NAMES]


def versioned(targets) -> list[str]:
    """The ``<name>:<dir>`` arguments the renderer writes for ``stamp_version.py``."""
    # MIGRATED at CR-MDB-071 (§S1/§S3): crates and maven-central carry a version source too
    # (was: pypi and npm only).
    return [f"{name}:{directory}" for name, directory in map(parse_target, targets)
            if name in VERSIONED_NAMES]


def stamp_line(targets) -> str:
    args = "".join(f" {arg}" for arg in versioned(targets))
    return ('version=$(python3 .github/scripts/stamp_version.py stamp "$GITHUB_REF_NAME" '
            f'"$GITHUB_RUN_NUMBER"{args})')


def check_line(targets) -> str:
    return 'python3 .github/scripts/stamp_version.py check "$TAG" ' + " ".join(versioned(targets))


def expected_jobs(stacks, targets) -> list[str]:
    # MIGRATED at CR-MDB-084 (§S6.3): a publish job per publishing target only (was: one per
    # target).
    return sorted([f"test-{stack}" for stack in stacks] + ["create-release", "rehearse"]
                  + [f"publish-{name}" for name in publishing(targets)])


def action(step: dict) -> str | None:
    return step["uses"].split("@", 1)[0] if step["uses"] else None


#: A secret a workflow reads, and an environment a job runs in.
_SECRET_READ = re.compile(r"\$\{\{\s*secrets\.([A-Z][A-Z0-9_]*)\s*\}\}")
_ENVIRONMENT_USED = re.compile(r"^\s+environment:\s*([\w-]+)\s*$", re.M)


def header_text(text: str) -> str:
    """The leading comment block after the marker line: one lower-cased line, whitespace
    collapsed, backticks dropped."""
    words = []
    for number, line in enumerate(text.splitlines()):
        if number == 0 and line.startswith(MARKER_PREFIX):
            continue
        if line.strip() and not line.startswith("#"):
            break
        words.append(line.lstrip("#").strip())
    return " ".join(" ".join(words).replace("`", "").split()).lower()


def run_lines(steps: list[dict]) -> list[str]:
    """The command lines of ``steps``, in order, comments and blanks dropped."""
    return [line.strip() for step in steps for line in step["run"]
            if line.strip() and not line.strip().startswith("#")]


def target_dirs(test: unittest.TestCase, combos, name: str):
    """``(stacks, targets, dir)`` for each combination carrying target ``name``; at least one."""
    found = [(stacks, targets, parse_target(target)[1]) for stacks, targets in combos
             for target in targets if parse_target(target)[0] == name]
    test.assertTrue(found, f"no combination renders a {name} target")
    return found


# ------------------------------------------------------------------ the sources ----

_CO = "actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0"
_SP = "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97 # v7.0.0"
_UV = "astral-sh/setup-uv@d0cc045d04ccac9d8b7881df0226f9e82c39688e # v6.8.0"
_PP = "pypa/gh-action-pypi-publish@dc37677b2e1c63e2034f94d8a5b11f265b73ba33 # v1.14.2"
_SN = "actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 # v4.4.0"
_SB = "oven-sh/setup-bun@" + "b" * 40 + " # v2.0.2"
_SJ = "actions/setup-java@" + "c" * 40 + " # v5.0.0"
#: CR-MDB-071 §S3 — an invented pin for the crates.io auth action (the sample's table only).
_CA = "rust-lang/crates-io-auth-action@" + "a" * 40 + " # v1.0.0"


def _pin(uses: str) -> tuple[str, tuple[str, str]]:
    match = _USES.match(f"uses: {uses}")
    if match is None:
        raise AssertionError(f"fixture pin {uses!r}")
    return match.group(1), (match.group(2), match.group(3))


#: The sample proofs' pin table: Model B's pins today, and invented ones for the two new actions.
SAMPLE_PINS = dict(map(_pin, (_CO, _SP, _UV, _PP, _SN, _SB, _SJ, _CA)))

_GUARD = """\
      - name: Guard - a version tag on master's history
        run: |
          if ! [[ "$GITHUB_REF" =~ ^refs/tags/[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then
            echo "::error::refusing to publish: $GITHUB_REF is not an X.Y.Z tag ref"
            exit 1
          fi
          git fetch --no-tags origin master
          if ! git merge-base --is-ancestor "$GITHUB_SHA" origin/master; then
            echo "::error::refusing to publish: $GITHUB_SHA is not on origin/master"
            exit 1
          fi
"""

_HEADER = """\
# generated by modelb-axi (Model B release workflow); sha256 0000
# Release workflow: the project's test jobs gate every publish.
#
# The test jobs run in every run. They carry no `if:` and must never be
# scoped: `needs:` orders jobs only within one run, and a publish that
# needs a skipped job is itself skipped, silently.
#
# - A release or hotfix push runs the tests and the rehearsal.
# - A master push runs the tests and create-release, which releases the
#   version tag at HEAD.
# - A published release runs the tests{publishes}.
# Every publish needs the tests.
#
# Recovery: when the master run finds no version tag at HEAD, dispatch
# the workflow on master.
#
# A red run: when the master run or the release run fails its tests,
# nothing publishes. Re-run the failed jobs; a real failure is fixed on
# a hotfix branch.
#
# One-time setup:
# - repository secret RELEASE_PAT: fine-grained, this repository only,
#   Contents read/write;
{setup}
name: release

on:
  push:
    branches: [master, "release/**", "hotfix/**"]
  release:
    types: [published]
  workflow_dispatch:

permissions:
  contents: read

jobs:
"""

_SETUP_FULL = """\
# - pypi: environments `pypi` and `testpypi`; the `testpypi` environment
#   admits the `release/**` and `hotfix/**` branches and carries no
#   required reviewers; pending trusted publishers on pypi.org and
#   test.pypi.org for this workflow;
# - npm: environment `npm`; the NPM_TOKEN secret for the first publish,
#   deleted once the npm trusted publisher exists;
# - crates: environment `crates`, which admits the version tags; the
#   repository secret CARGO_REGISTRY_TOKEN for the first publish, then
#   add the crates.io trusted publisher (this repository, release.yml,
#   environment `crates`) and delete the token;
# - maven-central: environment `maven-central`, which admits the version
#   tags; the namespace verified on the Central Portal; the repository
#   secrets MAVEN_CENTRAL_USERNAME and MAVEN_CENTRAL_PASSWORD (a Portal
#   user token), MAVEN_GPG_PRIVATE_KEY and MAVEN_GPG_PASSPHRASE; the POM
#   carrying central-publishing-maven-plugin with
#   <extensions>true</extensions>, the sources and javadoc jars, and
#   maven-gpg-plugin 3.2.0 or newer; one mvnw at the repository root;
# - github-assets: an executable .github/scripts/build-assets.
"""

#: CR-MDB-071 §S3 — a conforming bundle check (``unzip -Z1`` lists the bundle): every
#: ``.jar``/``.pom`` has its ``.asc``; a ``-sources.jar`` and a ``-javadoc.jar`` are there; each
#: failure is an ``::error::`` line naming the bundle and what is missing.
# MIGRATED at CR-MDB-071 (§S3, VERIFY F3): the entries are read line by line (was: a `for` over
# an unquoted `$(...)`, which word-splits and glob-expands each name), and a missing
# `-sources.jar` or `-javadoc.jar` is an `::error::` line (was: a silent `grep -q`).
_BUNDLE_CHECK = """\
      - name: The Central bundle holds the signatures, sources and javadoc
        run: |
          bundle={dir}/target/central-publishing/central-bundle.zip
          files=$(unzip -Z1 "$bundle")
          while IFS= read -r f; do
            case "$f" in
              *.jar|*.pom)
                if ! printf '%s\\n' "$files" | grep -qxF -- "$f.asc"; then
                  echo "::error::$bundle: $f has no .asc signature"
                  exit 1
                fi
                ;;
            esac
          done <<< "$files"
          if ! printf '%s\\n' "$files" | grep -q -- '-sources\\.jar$'; then
            echo "::error::$bundle: no -sources.jar"
            exit 1
          fi
          if ! printf '%s\\n' "$files" | grep -q -- '-javadoc\\.jar$'; then
            echo "::error::$bundle: no -javadoc.jar"
            exit 1
          fi
"""

_CREATE_RELEASE = """\
  create-release:
    needs: [{needs}]
    if: >-
      github.ref == 'refs/heads/master' &&
      (github.event_name == 'push' || github.event_name == 'workflow_dispatch')
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: {co}
        with:
          fetch-depth: 0
      - name: The version tag at HEAD
        id: tag
        run: |
          tags=$(git tag --points-at HEAD | grep -E '^[0-9]+\\.[0-9]+\\.[0-9]+$' || true)
          count=$(printf '%s' "$tags" | grep -c . || true)
          if [ "$count" -gt 1 ]; then
            echo "::error::more than one version tag at HEAD: $(echo $tags)"
            exit 1
          fi
          if [ -z "$tags" ]; then
            echo "::notice::no version tag at HEAD — nothing to release"
          fi
          echo "tag=$tags" >> "$GITHUB_OUTPUT"
{check}      - name: Create the GitHub Release
        if: steps.tag.outputs.tag != ''
        env:
          GH_TOKEN: ${{{{ secrets.RELEASE_PAT }}}}
          TAG: ${{{{ steps.tag.outputs.tag }}}}
        run: |
          python3 .github/scripts/changelog_section.py CHANGELOG.md "$TAG" > "$RUNNER_TEMP/notes.md"
          if ! gh release view "$TAG" >/dev/null 2>&1; then
            gh release create "$TAG" --notes-file "$RUNNER_TEMP/notes.md" --verify-tag
          fi

"""

_REHEARSE_HEAD = """\
  rehearse:
    needs: [{needs}]
    if: >-
      (startsWith(github.ref, 'refs/heads/release/') ||
       startsWith(github.ref, 'refs/heads/hotfix/')) &&
      (github.event_name == 'push' || github.event_name == 'workflow_dispatch')
    runs-on: ubuntu-latest
{permissions}    steps:
      - uses: {co}
      - name: Stamp the dev version and check the release notes
        run: |
          {stamp}
          python3 .github/scripts/changelog_section.py CHANGELOG.md "$version" > /dev/null
"""

#: CR-MDB-071 §S3 — the sample's crates and maven-central rehearsal steps (both at the root).
_REHEARSE_CRATES_MAVEN = f"""\
      - name: Dry-run the crate publish
        run: cargo publish --dry-run --allow-dirty
      - uses: {_SJ}
        with:
          distribution: temurin
          java-version: "21"
          gpg-private-key: ${{{{ secrets.MAVEN_GPG_PRIVATE_KEY }}}}
          gpg-passphrase-env-var: MAVEN_GPG_PASSPHRASE
      - name: Bundle and sign for Maven Central, uploading nothing
        env:
          MAVEN_GPG_PASSPHRASE: ${{{{ secrets.MAVEN_GPG_PASSPHRASE }}}}
        run: ./mvnw -B -ntp -f ./pom.xml deploy -DskipTests -DskipUpload=true
""" + _BUNDLE_CHECK.format(dir=".")

#: CR-MDB-071 §S3 — the sample's publish-crates and publish-maven-central jobs.
_PUBLISH_CRATES_MAVEN = f"""\
  publish-crates:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    environment: crates
    permissions:
      contents: read
      id-token: write
    env:
      CARGO_FIRST_TOKEN: ${{{{ secrets.CARGO_REGISTRY_TOKEN }}}}
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_GUARD}      - uses: {_CA}
        id: auth
        if: env.CARGO_FIRST_TOKEN == ''
      - name: Publish
        env:
          CARGO_REGISTRY_TOKEN: ${{{{ steps.auth.outputs.token || secrets.CARGO_REGISTRY_TOKEN }}}}
        run: cargo publish

  publish-maven-central:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    environment: maven-central
    permissions:
      contents: read
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_GUARD}      - uses: {_SJ}
        with:
          distribution: temurin
          java-version: "21"
          server-id: central
          server-username-env-var: MAVEN_CENTRAL_USERNAME
          server-password-env-var: MAVEN_CENTRAL_PASSWORD
          gpg-private-key: ${{{{ secrets.MAVEN_GPG_PRIVATE_KEY }}}}
          gpg-passphrase-env-var: MAVEN_GPG_PASSPHRASE
      - name: Publish
        env:
          MAVEN_CENTRAL_USERNAME: ${{{{ secrets.MAVEN_CENTRAL_USERNAME }}}}
          MAVEN_CENTRAL_PASSWORD: ${{{{ secrets.MAVEN_CENTRAL_PASSWORD }}}}
          MAVEN_GPG_PRIVATE_KEY: ${{{{ secrets.MAVEN_GPG_PRIVATE_KEY }}}}
          MAVEN_GPG_PASSPHRASE: ${{{{ secrets.MAVEN_GPG_PASSPHRASE }}}}
        run: ./mvnw -B -ntp -f ./pom.xml deploy -DskipTests -DautoPublish=true -DwaitUntil=PUBLISHED
"""

#: CR-MDB-104 §S1.1 — the samples' ``test-python`` install step, before the suite.
# MIGRATED at CR-MDB-104 (§S1.1): both samples' test-python jobs gain it.
_INSTALL = install_project_step()
#: CR-MDB-114 §S3.1, §S1.2–§S1.5 — the samples' ``test-python`` cache step and hermetic steps,
#: after the install step, the suite inside the runner.
# MIGRATED at CR-MDB-114 (§S1, §S3): both samples' test-python jobs run the suite through the
# hermetic runner (was: the suite run bare, last).
_HERMETIC_PYTHON = cache_build_backend_step() + hermetic_steps(PYTHON_HERMETIC_COMMAND)

_SAMPLE_FULL_JOBS = f"""\
  test-python:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
      - uses: {_SP}
        with:
          python-version: "3.14"
      - uses: {_UV}
{_INSTALL}{_HERMETIC_PYTHON}
""" + _CREATE_RELEASE.format(needs="test-python", co=_CO, check="""\
      - name: The tag matches every version source
        if: steps.tag.outputs.tag != ''
        env:
          TAG: ${{ steps.tag.outputs.tag }}
        run: python3 .github/scripts/stamp_version.py check "$TAG" pypi:. npm:pkg crates:. maven-central:.
""") + _REHEARSE_HEAD.format(
    needs="test-python", co=_CO, stamp=stamp_line(FULL_TARGETS),
    permissions="    environment: testpypi\n    permissions:\n      contents: read\n"
                "      id-token: write\n") + f"""\
      - uses: {_UV}
      - run: uv build
      - uses: {_PP}
        with:
          repository-url: https://test.pypi.org/legacy/
          skip-existing: true
      - uses: {_SN}
        with:
          node-version: "22"
      - name: npm new enough for the dry-run publish
        run: npm install -g npm@latest
      - name: Ship the root CHANGELOG.md in the package
        working-directory: pkg
        run: cp "$GITHUB_WORKSPACE/CHANGELOG.md" .
      - name: Dry-run the npm publish
        working-directory: pkg
        run: npm publish --dry-run --access public --tag dev
{_REHEARSE_CRATES_MAVEN}      - name: Build the release assets
        run: |
          test -x .github/scripts/build-assets
          .github/scripts/build-assets
      - name: The release assets are not empty
        run: |
          if [ -z "$(ls -A dist-assets 2>/dev/null)" ]; then
            echo "::error::dist-assets/ is empty"
            exit 1
          fi

  publish-pypi:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_GUARD}      - uses: {_UV}
      - run: uv build
      - uses: {_PP}

  publish-npm:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    environment: npm
    permissions:
      contents: read
      id-token: write
    defaults:
      run:
        working-directory: pkg
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_GUARD}      - uses: {_SN}
        with:
          node-version: "22"
          registry-url: https://registry.npmjs.org
      - name: npm new enough for Trusted Publishing
        run: npm install -g npm@latest
      - name: Ship the root CHANGELOG.md in the package
        run: cp "$GITHUB_WORKSPACE/CHANGELOG.md" .
      - name: Publish
        env:
          NODE_AUTH_TOKEN: ${{{{ secrets.NPM_TOKEN }}}}
        run: npm publish --provenance --access public

{_PUBLISH_CRATES_MAVEN}
  publish-github-assets:
    needs: [test-python]
    if: github.event_name == 'release'
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_GUARD}      - name: Build the release assets
        run: |
          test -x .github/scripts/build-assets
          .github/scripts/build-assets
      - name: Upload the release assets
        env:
          GH_TOKEN: ${{{{ github.token }}}}
          TAG: ${{{{ github.ref_name }}}}
        run: gh release upload "$TAG" dist-assets/* --clobber
"""

#: CR-MDB-114 §S3, §S1 — the all-stacks sample's bun, rust and maven jobs after their setup: the
#: part's network step, setup-uv, then the hermetic steps around the part's test command.
# MIGRATED at CR-MDB-114 (§S3): the bun, rust, quarkus and java jobs run their tests through the
# hermetic runner (was: `bun install --frozen-lockfile` and `bun test`, `cargo test --workspace
# --locked` and `./mvnw -B verify`, each a bare unnamed run step).
_HERMETIC_BUN = (workflow_run_step(BUN_INSTALL_STEP, BUN_INSTALL_RUN) + f"      - uses: {_UV}\n"
                 + hermetic_steps(BUN_HERMETIC_COMMAND))
_HERMETIC_RUST = (workflow_run_step(RUST_FETCH_STEP, RUST_FETCH_RUN) + f"      - uses: {_UV}\n"
                  + hermetic_steps(RUST_HERMETIC_COMMAND))
_HERMETIC_MAVEN = (workflow_run_step(MAVEN_ONLINE_STEP, MAVEN_ONLINE_RUN)
                   + f"      - uses: {_UV}\n" + hermetic_steps(MAVEN_HERMETIC_COMMAND))
#: CR-MDB-114 §S4 — the all-stacks sample's arduino job after its checkout: the ``ci-test`` check,
#: the optional ``ci-setup``, setup-uv, then the hermetic steps around ``ci-test``.
# MIGRATED at CR-MDB-114 (§S4): the arduino job splits its one step (was: "Run the project's CI
# test script", the check and the bare ``.github/scripts/ci-test`` run in one step).
_HERMETIC_ARDUINO = (workflow_run_step(CI_TEST_CHECK_STEP, CI_TEST_CHECK_RUN)
                     + workflow_run_step(CI_SETUP_STEP, CI_SETUP_RUN)
                     + f"      - uses: {_UV}\n" + hermetic_steps(ARDUINO_HERMETIC_COMMAND))

_SAMPLE_ALL_STACKS_JOBS = f"""\
  test-python:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
      - uses: {_SP}
        with:
          python-version: "3.14"
      - uses: {_UV}
{_INSTALL}{_HERMETIC_PYTHON}
  test-bun:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
      - uses: {_SB}
{_HERMETIC_BUN}
  test-rust:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_HERMETIC_RUST}
  test-quarkus:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
      - uses: {_SJ}
        with:
          distribution: temurin
          java-version: "21"
{_HERMETIC_MAVEN}
  test-java:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
      - uses: {_SJ}
        with:
          distribution: temurin
          java-version: "21"
{_HERMETIC_MAVEN}

  test-arduino:
    runs-on: ubuntu-latest
    steps:
      - uses: {_CO}
        with:
          fetch-depth: 0
{_HERMETIC_ARDUINO}
""" + _CREATE_RELEASE.format(
    needs=", ".join(f"test-{stack}" for stack in ALL_STACKS), co=_CO, check="") + \
    _REHEARSE_HEAD.format(needs=", ".join(f"test-{stack}" for stack in ALL_STACKS), co=_CO,
                          stamp=stamp_line(()), permissions="    permissions:\n"
                                                            "      contents: read\n")

# MIGRATED at CR-MDB-114 (§S5): the samples' header carries the hermetic paragraphs, between the
# red-run paragraph and the one-time setup.
_HEADER = _HEADER.replace(HERMETIC_HEADER_BEFORE + HERMETIC_HEADER_AFTER,
                          HERMETIC_HEADER_BEFORE + HERMETIC_HEADER + HERMETIC_HEADER_AFTER)
# MIGRATED at CR-MDB-115 (§S3): the samples' header carries the develop paragraph, the same in every
# render, between the publish line and the recovery paragraph; the samples stay private renders.
_HEADER = _HEADER.replace(DEVELOP_HEADER_BEFORE + DEVELOP_HEADER_AFTER,
                          DEVELOP_HEADER_BEFORE + DEVELOP_HEADER + DEVELOP_HEADER_AFTER)

#: A ``release.yml`` meeting §S4 for :data:`FULL`.
SAMPLE_FULL = _HEADER.format(
    publishes=" and the guarded publishes", setup=_SETUP_FULL) + _SAMPLE_FULL_JOBS
#: A ``release.yml`` meeting §S4 for :data:`ALL_STACKS_NO_TARGET`.
SAMPLE_ALL_STACKS = _HEADER.format(publishes="", setup="") + _SAMPLE_ALL_STACKS_JOBS
SAMPLES = {FULL: SAMPLE_FULL, ALL_STACKS_NO_TARGET: SAMPLE_ALL_STACKS}


class _RenderSource:
    """Where a class reads the rendered workflow: ``workflows.render`` over :data:`MATRIX`, unless
    a proof subclass sets ``SAMPLES`` (then ``COMBOS`` is their keys and the pin table is
    :data:`SAMPLE_PINS`)."""

    SAMPLES: dict | None = None

    @classmethod
    def combos(cls):
        return tuple(cls.SAMPLES) if cls.SAMPLES is not None else MATRIX

    @classmethod
    def release_text(cls, stacks, targets) -> str:
        if cls.SAMPLES is not None:
            return cls.SAMPLES[(tuple(stacks), tuple(targets))]
        return render_files(list(stacks), list(targets))[RELEASE_YML]

    @classmethod
    def pins(cls) -> dict:
        return SAMPLE_PINS if cls.SAMPLES is not None else workflows_module().ACTION_PINS

    @classmethod
    def section_script(cls) -> str:
        """The ``changelog_section.py`` an execution writes into its temp repository."""
        if cls.SAMPLES is not None:
            return (REPO_ROOT / ".github" / "scripts" / "changelog_section.py").read_text(
                encoding="utf-8")
        return render_files(list(FULL[0]), list(FULL[1]))[SECTION]

    def job(self, stacks, targets, name: str) -> list[str]:
        return workflow_job(self.release_text(stacks, targets), name)

    def each(self, predicate=lambda _stacks, _targets: True):
        """``(stacks, targets, text)`` for each combination matching ``predicate``; at least one."""
        chosen = [(stacks, targets) for stacks, targets in self.combos()
                  if predicate(stacks, targets)]
        if not chosen:
            raise AssertionError("no combination matches; the check would be vacuous")
        for stacks, targets in chosen:
            yield stacks, targets, self.release_text(stacks, targets)


# ------------------------------------------------------------------ the workflow ----

class RenderedWorkflowShapeTest(_RenderSource, unittest.TestCase):
    """§S4 — name, triggers, permissions, the job set, runners, no ``shell:``, and ``needs:``."""

    def test_name_triggers_and_workflow_permissions(self):
        for stacks, targets, text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                self.assertEqual(workflow_key(text, "name"), "release")
                triggers = workflow_push_triggers(text)
                # MIGRATED at CR-MDB-115 (§S3): the matrix renders private, whose branches are
                # PRIVATE_BRANCHES (was RELEASE_BRANCHES, now Model B's own, public, set).
                self.assertEqual(sorted(triggers["branches"]), sorted(PRIVATE_BRANCHES))
                self.assertEqual(triggers["tags"], [])
                self.assertEqual(triggers["release"], ["published"])
                self.assertTrue(triggers["workflow_dispatch"])
                self.assertFalse(triggers["pull_request"])
                self.assertEqual(workflow_permissions(text), {"contents": "read"})

    def test_the_jobs_are_a_test_job_per_stack_create_release_rehearse_and_a_publish_per_target(self):
        for stacks, targets, text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                self.assertEqual(sorted(workflow_job_names(text)), expected_jobs(stacks, targets))

    def test_every_job_runs_on_ubuntu_latest_and_no_step_sets_a_shell(self):
        for stacks, targets, text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                for name in workflow_job_names(text):
                    self.assertEqual(workflow_job_key(workflow_job(text, name), "runs-on"),
                                     "ubuntu-latest", name)
                self.assertEqual([ln for ln in text.splitlines()
                                  if re.match(r"\s*(?:-\s+)?shell:", ln)], [])

    def test_every_other_job_needs_every_test_job(self):
        for stacks, targets, text in self.each():
            tests = sorted(f"test-{stack}" for stack in stacks)
            for name in workflow_job_names(text):
                if name.startswith("test-"):
                    continue
                with self.subTest(stacks=stacks, targets=targets, job=name):
                    self.assertEqual(sorted(job_needs(workflow_job(text, name)) or []), tests)


class RenderedTestJobsTest(_RenderSource, unittest.TestCase):
    """§S4 — ``test-<stack>``: no ``if:``, no ``needs:``, a full-history checkout first, then the
    stack's row of the table."""

    def _jobs(self, stack: str):
        for stacks, targets, text in self.each(lambda stacks, _targets: stack in stacks):
            yield stacks, targets, workflow_job(text, f"test-{stack}")

    def test_no_test_job_has_if_or_needs_and_each_checks_out_full_history_first(self):
        for stack in ALL_STACKS:
            for stacks, targets, job in self._jobs(stack):
                with self.subTest(stack=stack, stacks=stacks, targets=targets):
                    self.assertEqual([k for k in job_keys(job) if k in ("if", "needs")], [])
                    first = workflow_steps(job)[0]
                    self.assertEqual((action(first), first["with"]),
                                     ("actions/checkout", {"fetch-depth": "0"}))

    def test_the_python_job_is_the_specified_text_exactly(self):
        # CR-MDB-114 AC1/AC3: the whole job, byte for byte: §S3.1's cache step verbatim and §S1's
        # steps as the spec's YAML gives them, after the existing four.
        pins = self.pins()

        def uses(name: str) -> str:
            sha, version = pins[name]
            return f"{name}@{sha} # {version}"

        expected = ("  test-python:\n    runs-on: ubuntu-latest\n    steps:\n"
                    f"      - uses: {uses('actions/checkout')}\n"
                    "        with:\n          fetch-depth: 0\n"
                    f"      - uses: {uses('actions/setup-python')}\n"
                    '        with:\n          python-version: "3.14"\n'
                    f"      - uses: {uses('astral-sh/setup-uv')}\n"
                    + install_project_step() + cache_build_backend_step()
                    + hermetic_steps(PYTHON_HERMETIC_COMMAND, "0.5.0"))
        for stacks, targets, job in self._jobs("python"):
            with self.subTest(stacks=stacks, targets=targets):
                self.assertEqual("\n".join(job).rstrip() + "\n", expected)

    def _uses(self, name: str) -> str:
        sha, version = self.pins()[name]
        return f"{name}@{sha} # {version}"

    def _assert_job_text(self, stack: str, setup: str, network: tuple[str, tuple[str, ...]],
                         command: str):
        expected = (f"  test-{stack}:\n    runs-on: ubuntu-latest\n    steps:\n"
                    f"      - uses: {self._uses('actions/checkout')}\n"
                    "        with:\n          fetch-depth: 0\n"
                    + setup + workflow_run_step(*network)
                    + f"      - uses: {self._uses('astral-sh/setup-uv')}\n"
                    + hermetic_steps(command, "0.5.0"))
        for stacks, targets, job in self._jobs(stack):
            with self.subTest(stack=stack, stacks=stacks, targets=targets):
                self.assertEqual("\n".join(job).rstrip() + "\n", expected)

    def test_the_bun_job_is_the_specified_text_exactly(self):
        # CR-MDB-114 AC1/AC3: checkout, setup-bun, the frozen install, setup-uv, then §S1's steps
        # as the spec's YAML gives them, around `bun test`.
        self._assert_job_text("bun", f"      - uses: {self._uses('oven-sh/setup-bun')}\n",
                              (BUN_INSTALL_STEP, BUN_INSTALL_RUN), BUN_HERMETIC_COMMAND)

    def test_the_rust_job_is_the_specified_text_exactly(self):
        # CR-MDB-114 AC1/AC3: checkout, the locked fetch, setup-uv, then §S1's steps around the
        # offline `cargo test`.
        self._assert_job_text("rust", "", (RUST_FETCH_STEP, RUST_FETCH_RUN),
                              RUST_HERMETIC_COMMAND)

    def test_the_quarkus_and_java_jobs_are_the_specified_text_exactly(self):
        # CR-MDB-114 AC1/AC3 (R5): checkout, setup-java, the online verify, setup-uv, then §S1's
        # steps around the offline verify; one part, the job id test-<stack>.
        java = (f"      - uses: {self._uses('actions/setup-java')}\n"
                "        with:\n          distribution: temurin\n          java-version: \"21\"\n")
        for stack in ("quarkus", "java"):
            self._assert_job_text(stack, java, (MAVEN_ONLINE_STEP, MAVEN_ONLINE_RUN),
                                  MAVEN_HERMETIC_COMMAND)

    def test_the_arduino_job_is_the_specified_text_exactly(self):
        # CR-MDB-114 AC1 (§S4): checkout, the ci-test check, §S4's ci-setup step verbatim,
        # setup-uv, then §S1's steps as the spec's YAML gives them, around ci-test.
        self._assert_job_text("arduino", workflow_run_step(CI_TEST_CHECK_STEP, CI_TEST_CHECK_RUN),
                              (CI_SETUP_STEP, CI_SETUP_RUN), ARDUINO_HERMETIC_COMMAND)


class RenderedCreateReleaseTest(_RenderSource, unittest.TestCase):
    """§S4 — ``create-release``, always: CR-MDB-070's ``if:``, ``contents: write``, checkout, the
    ``id: tag`` step, the check step exactly with a versioned target, the release step."""

    def test_its_if_keys_and_permission(self):
        for stacks, targets, _text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "create-release")
                self.assertEqual(normalised_if(workflow_job_key(job, "if")), CREATE_RELEASE_IF)
                self.assertEqual(sorted(job_keys(job)),
                                 sorted(["needs", "if", "runs-on", "permissions", "steps"]))
                self.assertEqual(workflow_job_permissions(job), {"contents": "write"})

    def test_checkout_then_the_tag_step_of_cr_mdb_070(self):
        reference = next(step for step in workflow_steps(workflow_job(CONFORMING_RELEASE,
                                                                      "create-release"))
                         if step["id"] == "tag")
        for stacks, targets, _text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                steps = workflow_steps(self.job(stacks, targets, "create-release"))
                self.assertEqual((action(steps[0]), steps[0]["with"]),
                                 ("actions/checkout", {"fetch-depth": "0"}))
                self.assertEqual((steps[1]["id"], steps[1]["if"], steps[1]["uses"]),
                                 ("tag", None, None))
                self.assertEqual(steps[1]["run"], reference["run"])

    def test_the_check_step_is_there_exactly_with_a_versioned_target(self):
        for stacks, targets, _text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                steps = workflow_steps(self.job(stacks, targets, "create-release"))
                if not versioned(targets):
                    self.assertEqual(len(steps), 3, [s["run"] or s["uses"] for s in steps])
                    continue
                self.assertEqual(len(steps), 4, [s["run"] or s["uses"] for s in steps])
                check = steps[2]
                self.assertEqual((check["uses"], check["if"], check["env"], run_lines([check])),
                                 (None, TAG_STEP_IF, {"TAG": TAG_FROM_STEP}, [check_line(targets)]))

    def test_the_release_step_is_cr_mdb_070s_last(self):
        reference = workflow_steps(CREATE_RELEASE_TODAY.splitlines())[2]
        for stacks, targets, _text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                release = workflow_steps(self.job(stacks, targets, "create-release"))[-1]
                self.assertEqual((release["uses"], release["if"], release["run"]),
                                 (None, TAG_STEP_IF, reference["run"]))
                self.assertEqual(release["env"], {"GH_TOKEN": "${{ secrets.RELEASE_PAT }}",
                                                  "TAG": TAG_FROM_STEP})


class RenderedRehearseTest(_RenderSource, unittest.TestCase):
    """§S4 — ``rehearse``, always: the release/hotfix ``if:``; ``testpypi`` and ``id-token``
    exactly with ``pypi``; checkout, the stamp-and-notes step, then each target's steps in
    canonical order."""

    def test_its_if_keys_environment_and_permissions(self):
        for stacks, targets, _text in self.each():
            pypi = any(parse_target(t)[0] == "pypi" for t in targets)
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "rehearse")
                self.assertEqual(normalised_if(workflow_job_key(job, "if")), REHEARSE_IF)
                self.assertEqual(workflow_job_key(job, "environment"),
                                 "testpypi" if pypi else None)
                self.assertEqual(workflow_job_permissions(job),
                                 {"contents": "read", "id-token": "write"} if pypi
                                 else {"contents": "read"})
                self.assertEqual(sorted(job_keys(job)), sorted(
                    ["needs", "if", "runs-on", "permissions", "steps"]
                    + (["environment"] if pypi else [])))
                self.assertIsNone(workflow_job_working_directory(job))

    def test_checkout_then_the_stamp_and_notes_step(self):
        for stacks, targets, _text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                steps = workflow_steps(self.job(stacks, targets, "rehearse"))
                self.assertEqual(action(steps[0]), "actions/checkout")
                self.assertIsNone(steps[1]["uses"])
                self.assertEqual(run_lines([steps[1]]), [stamp_line(targets), NOTES_CHECK])

    def test_each_targets_steps_follow_in_canonical_order_and_nothing_else(self):
        for stacks, targets, _text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                steps = workflow_steps(self.job(stacks, targets, "rehearse"))
                self.assertEqual(self._consume(steps, targets), len(steps),
                                 "§S4: nothing follows the last target's steps")

    def _consume(self, steps: list[dict], targets) -> int:
        """Assert each target's steps from ``steps[2]`` on; the index after the last."""
        at = 2
        for target in targets:
            name, directory = parse_target(target)
            where = None if directory == "." else directory
            if name == "pypi":
                setup, build, upload = steps[at:at + 3]
                self.assertEqual(action(setup), "astral-sh/setup-uv", target)
                self.assertEqual((build["uses"], build["run"], build["working-directory"]),
                                 (None, ["uv build"], where), target)
                packages = {} if where is None else {"packages-dir": f"{directory}/dist"}
                self.assertEqual((action(upload), upload["with"]),
                                 ("pypa/gh-action-pypi-publish", {**TESTPYPI, **packages}))
                at += 3
            elif name == "npm":
                self.assertEqual((action(steps[at]), steps[at]["with"]),
                                 ("actions/setup-node", {"node-version": "22"}))
                self.assertEqual(run_lines([steps[at + 1]]), [NPM_INSTALL])
                at += 2 + (where is not None)
                if where is not None:
                    self.assertIsNone(steps[at - 1]["uses"], "§S4: the CHANGELOG.md copy")
                dry = steps[at]
                self.assertEqual((dry["uses"], run_lines([dry]), dry["working-directory"]),
                                 (None, [NPM_DRY_RUN], where), target)
                at += 1
            # MIGRATED at CR-MDB-071 (§S3): crates and maven-central steps (the last branch was
            # every other name; now github-assets alone, and an unknown name fails).
            elif name == "crates":
                dry = steps[at]
                self.assertEqual((dry["uses"], run_lines([dry]), dry["working-directory"],
                                  dry["env"]), (None, [CARGO_DRY_RUN], where, {}),
                                 f"CR-MDB-071 §S3: the crate's dry-run publish in {directory}")
                at += 1
            elif name == "maven-central":
                setup, deploy, check = steps[at:at + 3]
                self.assertEqual((action(setup), setup["with"]), ("actions/setup-java", JAVA_GPG),
                                 "CR-MDB-071 §S3: temurin 21 with the GPG key")
                self.assertEqual((deploy["uses"], run_lines([deploy]), deploy["working-directory"],
                                  deploy["env"]),
                                 (None, [maven_deploy(directory, MAVEN_REHEARSE_FLAGS)], None,
                                  MAVEN_REHEARSE_ENV),
                                 "CR-MDB-071 §S3: deploy from the root, uploading nothing")
                self.assertEqual((check["uses"], check["working-directory"]), (None, None),
                                 "CR-MDB-071 §S3: the bundle check runs from the root")
                self.assertTrue(run_lines([check]), "CR-MDB-071 §S3: the bundle check runs")
                at += 3
            # MIGRATED at CR-MDB-084 (§S6.3): arduino renders no rehearsal step (it is only
            # checked, by the stamp line).
            elif name == "arduino":
                continue
            elif name == "github-assets":
                rest = steps[at:]
                self.assertTrue(rest and all(step["uses"] is None for step in rest), rest)
                lines = run_lines(rest)
                check = [i for i, line in enumerate(lines) if f"test -x {BUILD_ASSETS}" in line]
                self.assertEqual(len(check), 1, lines)
                self.assertIn(BUILD_ASSETS, lines[check[0] + 1:])
                self.assertTrue(any("dist-assets" in line for line in
                                    lines[lines.index(BUILD_ASSETS):]), lines)
                at = len(steps)
            else:
                self.fail(f"no rehearsal model for the target {target!r}")
        return at


class RenderedPublishJobsTest(_RenderSource, unittest.TestCase):
    """§S4 — one publish job per target, on the release event: id, permissions, environment, a
    full-history checkout, CR-MDB-070's guard, then the target's steps."""

    GUARD = workflow_steps(workflow_job(CONFORMING_RELEASE, "publish-pypi"))[1]["run"]

    def _head(self, job: list[str], keys: list[str], permissions: dict, environment):
        self.assertEqual(normalised_if(workflow_job_key(job, "if")), PUBLISH_IF)
        self.assertEqual(sorted(job_keys(job)), sorted(keys))
        self.assertEqual(workflow_job_permissions(job), permissions)
        self.assertEqual(workflow_job_key(job, "environment"), environment)
        steps = workflow_steps(job)
        self.assertEqual((action(steps[0]), steps[0]["with"]),
                         ("actions/checkout", {"fetch-depth": "0"}))
        self.assertEqual((steps[1]["uses"], steps[1]["run"]), (None, self.GUARD),
                         "§S4: CR-MDB-070's ref guard second")
        return steps[2:]

    def test_publish_pypi(self):
        for stacks, targets, directory in target_dirs(self, self.combos(), "pypi"):
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "publish-pypi")
                rest = self._head(job, ["needs", "if", "runs-on", "environment", "permissions",
                                        "steps"], {"contents": "read", "id-token": "write"}, "pypi")
                where = None if directory == "." else directory
                self.assertEqual([(action(s), s["run"], s["working-directory"], s["with"])
                                  for s in rest],
                                 [("astral-sh/setup-uv", [], None, {}),
                                  (None, ["uv build"], where, {}),
                                  ("pypa/gh-action-pypi-publish", [], None,
                                   {} if where is None else {"packages-dir": f"{where}/dist"})])

    def test_publish_npm(self):
        for stacks, targets, directory in target_dirs(self, self.combos(), "npm"):
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "publish-npm")
                where = None if directory == "." else directory
                keys = ["needs", "if", "runs-on", "environment", "permissions", "steps"]
                rest = self._head(job, keys + (["defaults"] if where else []),
                                  {"contents": "read", "id-token": "write"}, "npm")
                self.assertEqual(workflow_job_working_directory(job), where)
                self.assertEqual((action(rest[0]), rest[0]["with"]),
                                 ("actions/setup-node", {"node-version": "22",
                                                         "registry-url": "https://registry.npmjs.org"}))
                self.assertEqual(run_lines([rest[1]]), [NPM_INSTALL])
                self.assertEqual(len(rest), 4 if where else 3, [s["run"] for s in rest])
                publish = rest[-1]
                self.assertEqual((publish["uses"], run_lines([publish]), publish["env"]),
                                 (None, [NPM_PUBLISH],
                                  {"NODE_AUTH_TOKEN": "${{ secrets.NPM_TOKEN }}"}))
                self.assertEqual({s["working-directory"] for s in rest}, {None},
                                 "§S4: the job's defaults.run carry the directory")

    def test_publish_crates(self):
        # CR-MDB-071 §S3: environment crates, OIDC, the first-publish token in the job env, the auth
        # step only without it, then `cargo publish` in the crate's directory.
        for stacks, targets, directory in target_dirs(self, self.combos(), "crates"):
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "publish-crates")
                where = None if directory == "." else directory
                defaults = workflow_job_working_directory(job)
                keys = ["needs", "if", "runs-on", "environment", "permissions", "env", "steps"]
                rest = self._head(job, keys + (["defaults"] if defaults is not None else []),
                                  {"contents": "read", "id-token": "write"}, "crates")
                self.assertEqual(workflow_job_env(job), CARGO_JOB_ENV)
                self.assertEqual(len(rest), 2, [s["run"] or s["uses"] for s in rest])
                auth, publish = rest
                self.assertEqual((action(auth), auth["id"], auth["if"], auth["with"], auth["run"]),
                                 (CRATES_AUTH, "auth", CARGO_AUTH_IF, {}, []))
                self.assertEqual((publish["uses"], run_lines([publish]), publish["env"]),
                                 (None, [CARGO_PUBLISH], CARGO_PUBLISH_ENV))
                self.assertEqual(publish["working-directory"] or defaults, where,
                                 "§S3: cargo publish runs in the crate's directory")

    def test_publish_maven_central(self):
        # CR-MDB-071 §S3: environment maven-central, contents read only; setup-java with the
        # Central server credentials and the GPG inputs; deploy from the root with the four MAVEN_*.
        for stacks, targets, directory in target_dirs(self, self.combos(), "maven-central"):
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "publish-maven-central")
                rest = self._head(job, ["needs", "if", "runs-on", "environment", "permissions",
                                        "steps"], {"contents": "read"}, "maven-central")
                self.assertIsNone(workflow_job_working_directory(job))
                self.assertEqual(len(rest), 2, [s["run"] or s["uses"] for s in rest])
                setup, deploy = rest
                self.assertEqual((action(setup), setup["with"]), ("actions/setup-java", JAVA_CENTRAL))
                self.assertEqual((deploy["uses"], run_lines([deploy]), deploy["working-directory"],
                                  deploy["env"]),
                                 (None, [maven_deploy(directory, MAVEN_PUBLISH_FLAGS)], None,
                                  MAVEN_PUBLISH_ENV))

    def test_publish_github_assets(self):
        for stacks, targets, _directory in target_dirs(self, self.combos(), "github-assets"):
            with self.subTest(stacks=stacks, targets=targets):
                job = self.job(stacks, targets, "publish-github-assets")
                rest = self._head(job, ["needs", "if", "runs-on", "permissions", "steps"],
                                  {"contents": "write"}, None)
                self.assertTrue(all(step["uses"] is None for step in rest), rest)
                upload = rest[-1]
                self.assertEqual((run_lines([upload]), upload["env"]),
                                 ([UPLOAD], {"GH_TOKEN": "${{ github.token }}",
                                             "TAG": "${{ github.ref_name }}"}))
                lines = run_lines(rest[:-1])
                check = [i for i, line in enumerate(lines) if f"test -x {BUILD_ASSETS}" in line]
                self.assertEqual(len(check), 1, lines)
                self.assertIn(BUILD_ASSETS, lines[check[0] + 1:])


class RenderedHeaderTest(_RenderSource, unittest.TestCase):
    """§S4 — the header: project-neutral; the never-scope warning, the map, both recoveries; the
    one-time setup for the rendered targets only."""

    def test_the_setup_names_each_secret_and_environment_the_render_reads(self):
        # The one-time setup is what a person does before the first run: it names every secret
        # and every environment the rendered jobs read, the TestPyPI environment exactly when
        # pypi is rendered, and no secret only an unrendered target's job reads.
        template_secrets = {
            name for path in sorted((REPO_ROOT / "workflows-src" / "release").glob("*.yml"))
            for name in _SECRET_READ.findall(path.read_text(encoding="utf-8"))
        }
        self.assertIn("RELEASE_PAT", template_secrets, "precondition: the parts read secrets")
        for stacks, targets, text in self.each():
            names = {parse_target(t)[0] for t in targets}
            with self.subTest(stacks=stacks, targets=targets):
                header = header_text(text)
                self.assertIn("one-time setup", header)
                setup = header.split("one-time setup", 1)[1]
                read = set(_SECRET_READ.findall(text))
                self.assertIn("RELEASE_PAT", read, "create-release reads RELEASE_PAT")
                for secret in sorted(read):
                    self.assertIn(secret.lower(), setup, f"the setup names the secret {secret}")
                for environment in sorted(set(_ENVIRONMENT_USED.findall(text))):
                    self.assertIn(environment, setup,
                                  f"the setup names the environment {environment}")
                if "pypi" in names:
                    self.assertIn("testpypi", setup, "pypi's rehearsal publishes to TestPyPI")
                else:
                    self.assertNotIn("testpypi", header, "only the rendered targets")
                for secret in sorted(template_secrets - read):
                    self.assertNotIn(secret.lower(), header,
                                     f"{secret} is read only by a target not rendered")


class HermeticPinTest(unittest.TestCase):
    """CR-MDB-114 §S2/AC2 — every rendered "Install Crucible's hermetic runner" step names
    ``crucible-axi==0.5.0``, from one constant in ``modelb_axi/workflows.py``
    (``CRUCIBLE_AXI_VERSION``): changing it changes every rendered install step. Render-only."""

    # MIGRATED at CR-MDB-114 (§S3): every combination with a hermetic stack (was PYTHON_COMBOS, the
    # combinations with python), and each hermetic stack's test job installs the runner once.
    HERMETIC_COMBOS = tuple((stacks, targets) for stacks, targets in MATRIX
                            if set(stacks) & set(HERMETIC_STACKS))

    def _install_steps(self, text: str) -> list[dict]:
        return [step for name in workflow_job_names(text)
                for step in workflow_steps(workflow_job(text, name))
                if step["name"] == HERMETIC_INSTALL_STEP]

    def _assert_every_install_step_names(self, version: str) -> None:
        for stacks, targets in self.HERMETIC_COMBOS:
            text = render_files(list(stacks), list(targets))[RELEASE_YML]
            for stack in (s for s in stacks if s in HERMETIC_STACKS):
                with self.subTest(stacks=stacks, targets=targets, stack=stack, version=version):
                    own = [s for s in workflow_steps(workflow_job(text, f"test-{stack}"))
                           if s["name"] == HERMETIC_INSTALL_STEP]
                    self.assertEqual([step["run"] for step in own],
                                     [list(hermetic_install_run(version))],
                                     f"§S1.2: test-{stack} installs the runner once, pinned")
            with self.subTest(stacks=stacks, targets=targets, version=version):
                self.assertEqual([step["run"] for step in self._install_steps(text)],
                                 [list(hermetic_install_run(version))]
                                 * len(self._install_steps(text)))
                pinned = [line for line in text.splitlines() if "crucible-axi==" in line]
                self.assertEqual({line.split("crucible-axi==", 1)[1].split('"', 1)[0]
                                  for line in pinned}, {version},
                                 "no line names another crucible-axi version")

    def test_changing_the_constant_changes_every_rendered_install_step(self):
        module = workflows_module()
        with mock.patch.object(module, "CRUCIBLE_AXI_VERSION", "9.8.7"):
            self._assert_every_install_step_names("9.8.7")
        self._assert_every_install_step_names("0.5.0")


class HermeticCommandLookupTest(unittest.TestCase):
    """CR-MDB-114 §S1/AC1 — a stack with a test job but no hermetic test command is refused,
    naming the stack, rather than rendered as a test job that runs no tests."""

    def test_a_stack_with_a_test_job_but_no_command_is_refused_naming_it(self):
        module = workflows_module()
        for stack in HERMETIC_STACKS:
            with self.subTest(stack=stack), mock.patch.dict(module._HERMETIC_COMMANDS):
                del module._HERMETIC_COMMANDS[stack]
                with self.assertRaises(ValueError) as caught:
                    render_files([stack], ["github-assets"])
                self.assertIn(f"stack {stack!r} has a release-workflow test job but no "
                              "hermetic test command", str(caught.exception))


class RenderedArduinoTargetTest(unittest.TestCase):
    """CR-MDB-084 §S6.3 — an ``arduino:<file>:<MACRO>`` target is versioned and publishes
    nothing: it is in ``create-release``'s check line and the rehearsal's stamp line exactly in
    canonical form, and nowhere else — no setup item, no rehearsal step, no publish job."""

    #: (targets given, the check line's and the stamp line's target arguments).
    CASES = (
        ([ARDUINO_TARGET], " arduino:fw/v.h:FW_VERSION"),
        ([ARDUINO_TARGET, "github-assets"], " arduino:fw/v.h:FW_VERSION"),
        (["github-assets", ARDUINO_TARGET], " arduino:fw/v.h:FW_VERSION"),
        (["pypi", ARDUINO_TARGET], " pypi:. arduino:fw/v.h:FW_VERSION"),
        ([ARDUINO_TARGET, "pypi"], " pypi:. arduino:fw/v.h:FW_VERSION"),
        (["arduino:./fw//v.h:FW_VERSION"], " arduino:fw/v.h:FW_VERSION"),
    )

    def release_text(self, targets) -> str:
        return render_files(["python"], list(targets))[RELEASE_YML]

    def test_the_check_and_stamp_lines_carry_it_in_canonical_form(self):
        for targets, args in self.CASES:
            with self.subTest(targets=targets):
                text = self.release_text(targets)
                check = workflow_steps(workflow_job(text, "create-release"))[2]
                self.assertEqual(run_lines([check]), [
                    'python3 .github/scripts/stamp_version.py check "$TAG"' + args])
                stamp = workflow_steps(workflow_job(text, "rehearse"))[1]
                self.assertEqual(run_lines([stamp]), [
                    'version=$(python3 .github/scripts/stamp_version.py stamp "$GITHUB_REF_NAME" '
                    f'"$GITHUB_RUN_NUMBER"{args})', NOTES_CHECK])

    def test_the_file_appears_on_the_check_and_stamp_lines_only(self):
        for targets, _args in self.CASES:
            with self.subTest(targets=targets):
                lines = [line.strip() for line in self.release_text(targets).splitlines()
                         if "fw/v.h" in line or "FW_VERSION" in line]
                self.assertEqual(len(lines), 2, lines)
                self.assertTrue(lines[0].startswith("run: python3 .github/scripts/stamp_version.py "
                                                    "check "), lines)
                self.assertTrue(lines[1].startswith("version=$(python3 .github/scripts/"
                                                    "stamp_version.py stamp "), lines)

    def test_no_setup_item_rehearsal_step_or_publish_job_is_rendered_for_it(self):
        for targets, _args in self.CASES:
            with self.subTest(targets=targets):
                text = self.release_text(targets)
                others = [name for name in publishing(targets)]
                self.assertEqual(list(setup_items(text)),
                                 ["repository secret RELEASE_PAT", *others])
                self.assertEqual(sorted(workflow_job_names(text)), sorted(
                    ["test-python", "create-release", "rehearse",
                     *(f"publish-{name}" for name in others)]))
                if not others:
                    self.assertEqual(len(workflow_steps(workflow_job(text, "rehearse"))), 2,
                                     "§S6.3: checkout and the stamp-and-notes step only")

    def test_a_second_arduino_target_is_refused_as_a_duplicate(self):
        with self.assertRaises(ValueError) as caught:
            self.release_text([ARDUINO_TARGET, "arduino:fw/w.h:OTHER"])
        self.assertIn("arduino twice", str(caught.exception))


class ActionPinTableTest(_RenderSource, unittest.TestCase):
    """§S2 — one pin table maps every action to a 40-hex SHA and a ``vX.Y.Z``; every rendered
    ``uses:`` is its entry, and no entry is unused."""

    def test_every_uses_line_is_pinned_from_the_table(self):
        pins = self.pins()
        for stacks, targets, text in self.each():
            with self.subTest(stacks=stacks, targets=targets):
                self.assertEqual(action_pin_faults(text), [])
                for line in text.splitlines():
                    match = _USES.match(line)
                    if match is None:
                        self.assertNotRegex(line, r"^\s*(?:-\s+)?uses:")
                        continue
                    self.assertEqual(pins.get(match.group(1)), (match.group(2), match.group(3)),
                                     line)


# ------------------------------------------------------------------ executions ----

def _bin_with_gh(work: Path) -> tuple[Path, Path]:
    """A ``bin/gh`` shim logging each call's argv to ``gh.log``; ``gh release view`` exits 1."""
    log = work / "gh.log"
    write_executable(work / "bin", "gh", (
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{log}"\n'
        'if [ "$1 $2" = "release view" ]; then exit 1; fi\n'
        "exit 0\n"))
    return work / "bin", log


class _ExecutionCase(_RenderSource, unittest.TestCase):
    """A temp repository tree and a clean environment for running steps."""

    def repo(self, files: dict[str, str]) -> Path:
        work = Path(tempfile.mkdtemp(prefix="r68-exec-"))
        self.addCleanup(shutil.rmtree, work, True)
        for sub in ("repo", "home", "runner-temp", "bin"):
            (work / sub).mkdir()
        repo = work / "repo"
        for rel, text in files.items():
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return repo

    def env(self, repo: Path, **extra: str) -> dict:
        work = repo.parent
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT")}
        env.update(HOME=str(work / "home"), GITHUB_WORKSPACE=str(repo),
                   RUNNER_TEMP=str(work / "runner-temp"),
                   PATH=f"{work / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}")
        env.update(extra)
        return env

    def run_steps(self, job: list[str], steps: list[dict], repo: Path, env: dict
                  ) -> subprocess.CompletedProcess:
        """Each run step from its working directory under ``bash -e``, as a job runs them;
        stops at the first failure and returns that run, else the last."""
        self.assertTrue(steps)
        results = []
        for step in steps:
            self.assertIsNone(step["uses"], step)
            where = step["working-directory"] or workflow_job_working_directory(job) or "."
            results.append(bash_e(step["run"], repo / where, env))
            if results[-1].returncode != 0:
                break
        return results[-1]

    def scripts(self) -> dict[str, str]:
        return {SECTION: self.section_script()}


def _executable(repo: Path, rel: str, body: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    write_executable((repo / rel).parent, Path(rel).name, body)


class CreateReleaseExecutionTest(_ExecutionCase):
    """§S4 — ``create-release``'s tag step and release step run under ``bash -e``."""

    def _steps(self) -> list[dict]:
        return workflow_steps(self.job(*FULL, "create-release"))

    def test_the_tag_step_outputs_the_one_version_tag_at_head(self):
        tag = next(step for step in self._steps() if step["id"] == "tag")
        result, output = run_tag_step(self, tag["run"], ("1.2.3",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.strip(), "tag=1.2.3")
        # Rows (the tag set at HEAD): a non-version tag beside the version tag is ignored; only
        # non-version tags exit 0 with an empty output and the notice; two version tags exit 1
        # with an ::error:: line naming both.
        with self.subTest(head=("v1.2.3", "1.2.3", "1.2.3-rc.1")):
            result, output = run_tag_step(self, tag["run"], ("v1.2.3", "1.2.3", "1.2.3-rc.1"))
            self.assertEqual(result.returncode, 0, f"stdout={result.stdout!r} stderr={result.stderr!r}")
            self.assertEqual(output.strip(), "tag=1.2.3")
        only_others = ("v1.2.3", "1.2.3-rc.1", "release-1.2.3", "1.2", "1.2.3.4")
        with self.subTest(head=only_others):
            result, output = run_tag_step(self, tag["run"], only_others)
            self.assertEqual(result.returncode, 0, f"stdout={result.stdout!r} stderr={result.stderr!r}")
            self.assertEqual(output.strip(), "tag=")
            self.assertIn(NO_TAG_NOTICE, [ln.strip() for ln in
                                          (result.stdout + result.stderr).splitlines()])
        with self.subTest(head=("1.2.3", "1.2.4")):
            result, _output = run_tag_step(self, tag["run"], ("1.2.3", "1.2.4"))
            self.assertEqual(result.returncode, 1, f"stdout={result.stdout!r} stderr={result.stderr!r}")
            lines = [ln.strip() for ln in (result.stdout + result.stderr).splitlines()]
            errors = [line for line in lines if line.startswith("::error::")]
            self.assertTrue(any("1.2.3" in line and "1.2.4" in line for line in errors),
                            f"an ::error:: line names every version tag; got {errors!r}")
            self.assertNotIn(NO_TAG_NOTICE, lines)

    def test_the_tag_step_with_no_tag_exits_0_with_the_notice(self):
        tag = next(step for step in self._steps() if step["id"] == "tag")
        result, output = run_tag_step(self, tag["run"], ())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.strip(), "tag=")
        self.assertIn(NO_TAG_NOTICE, result.stdout + result.stderr)

    def test_the_release_step_creates_the_release_with_the_tags_notes(self):
        job = workflow_job(self.release_text(*FULL), "create-release")
        repo = self.repo({**self.scripts(), "CHANGELOG.md": CHANGELOG_GOOD})
        _bin, log = _bin_with_gh(repo.parent)
        result = self.run_steps(job, [self._steps()[-1]], repo, self.env(repo, TAG="1.2.3"))
        self.assertEqual(result.returncode, 0, result.stderr)
        notes = repo.parent / "runner-temp" / "notes.md"
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(), [
            "release view 1.2.3", f"release create 1.2.3 --notes-file {notes} --verify-tag"])
        self.assertIn("The rehearsed release — its notes body.", notes.read_text(encoding="utf-8"))
        # Row: a tag with no CHANGELOG section fails the step, naming the tag.
        with self.subTest(tag="9.9.9"):
            repo = self.repo({**self.scripts(), "CHANGELOG.md": CHANGELOG_GOOD})
            _bin, _log = _bin_with_gh(repo.parent)
            result = self.run_steps(job, [self._steps()[-1]], repo, self.env(repo, TAG="9.9.9"))
            self.assertNotEqual(result.returncode, 0, "a missing section fails the step")
            self.assertIn("9.9.9", result.stderr)


class RehearseTargetStepsExecutionTest(_ExecutionCase):
    """§S4 — ``rehearse``'s npm copy step and ``github-assets`` steps under ``bash -e``."""

    def _job_and_steps(self) -> tuple[list[str], list[dict]]:
        job = self.job(*FULL, "rehearse")
        return job, workflow_steps(job)

    def test_the_npm_copy_step_puts_the_root_changelog_into_the_package_dir(self):
        job, steps = self._job_and_steps()
        dry = next(i for i, step in enumerate(steps) if NPM_DRY_RUN in step["run"])
        repo = self.repo({"CHANGELOG.md": CHANGELOG_GOOD, "pkg/package.json": "{}\n"})
        result = self.run_steps(job, [steps[dry - 1]], repo, self.env(repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((repo / "pkg" / "CHANGELOG.md").read_text(encoding="utf-8"),
                         CHANGELOG_GOOD)

    def _assets(self, build: str | None) -> subprocess.CompletedProcess:
        # MIGRATED at CR-MDB-071 (§S3): the github-assets steps start at the build step (was: every
        # step after the npm dry run, which the crates and maven-central steps now follow).
        job, steps = self._job_and_steps()
        start = next(i for i, step in enumerate(steps)
                     if any(f"test -x {BUILD_ASSETS}" in line for line in step["run"]))
        repo = self.repo({})
        if build is not None:
            _executable(repo, BUILD_ASSETS, build)
        return self.run_steps(job, steps[start:], repo, self.env(repo))

    def test_built_assets_pass(self):
        result = self._assets("#!/bin/sh\nmkdir -p dist-assets\necho fw > dist-assets/fw.bin\n")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_no_build_script_fails(self):
        self.assertNotEqual(self._assets(None).returncode, 0)

    def test_a_build_leaving_dist_assets_empty_fails(self):
        self.assertNotEqual(self._assets("#!/bin/sh\nmkdir -p dist-assets\n").returncode, 0)

    def test_a_failing_build_fails(self):
        self.assertNotEqual(self._assets("#!/bin/sh\nexit 3\n").returncode, 0)


#: CR-MDB-071 §S3 — the Central bundle the maven-central rehearsal builds, under ``<dir>``.
CENTRAL_BUNDLE = "target/central-publishing/central-bundle.zip"
_COORDINATES = "org/example/fixture/1.2.3/fixture-1.2.3"
SOURCES_JAR = f"{_COORDINATES}-sources.jar"
JAVADOC_JAR = f"{_COORDINATES}-javadoc.jar"
#: The bundle's artifacts: each ships with its ``.asc`` and its checksums (not artifacts).
BUNDLE_ARTIFACTS = (f"{_COORDINATES}.pom", f"{_COORDINATES}.jar", SOURCES_JAR, JAVADOC_JAR)


def bundle_entries(drop: tuple[str, ...] = (), without: str | None = None) -> list[str]:
    """A bundle's entry names: each artifact with its ``.asc``, ``.md5`` and ``.sha1``; minus the
    names in ``drop`` and every entry of the artifact ``without``."""
    return [artifact + suffix for artifact in BUNDLE_ARTIFACTS if artifact != without
            for suffix in ("", ".asc", ".md5", ".sha1") if artifact + suffix not in drop]


#: CR-MDB-071 §S3 (VERIFY F3) — artifacts whose names a shell would split or expand: one holding a
#: space, one holding a glob character. :data:`GLOB_DECOY` is a file in the working directory that
#: the glob name matches, so a loop that glob-expands names checks the decoy instead.
SPACED_ARTIFACT = f"{_COORDINATES} extra.jar"
GLOB_ARTIFACT = f"{_COORDINATES}-*.jar"
GLOB_DECOY = f"{_COORDINATES}-shaded.jar"
ODD_ARTIFACTS = (SPACED_ARTIFACT, GLOB_ARTIFACT)


def error_lines(result: subprocess.CompletedProcess) -> list[str]:
    """The ``::error::`` workflow-command lines a step printed."""
    return [line for line in (result.stdout + result.stderr).splitlines()
            if line.startswith("::error::")]


def write_central_bundle(path: Path, entries: list[str]) -> None:
    """A zip at ``path`` holding ``entries`` (each a line of fixture text)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as bundle:
        for name in entries:
            bundle.writestr(name, f"fixture {name}\n")


class MavenBundleCheckExecutionTest(_ExecutionCase):
    """CR-MDB-071 §S3 — the maven-central rehearsal's bundle check, run under ``bash -e`` from
    the repository root on sample ``<dir>/target/central-publishing/central-bundle.zip`` files:
    complete passes; an artifact without its ``.asc``, no ``-sources.jar``, no ``-javadoc.jar`` or
    no bundle fails. One case per ``maven-central`` dir the combinations render."""

    def _checks(self):
        """``(dir, rehearse job, bundle-check step)`` per rendered maven-central dir: the check is
        the step after the deploy that uploads nothing."""
        cases: dict[str, tuple] = {}
        for stacks, targets, directory in target_dirs(self, self.combos(), "maven-central"):
            cases.setdefault(directory, (stacks, targets))
        for directory, (stacks, targets) in cases.items():
            job = self.job(stacks, targets, "rehearse")
            steps = workflow_steps(job)
            deploy = next(i for i, step in enumerate(steps)
                          if any(MAVEN_REHEARSE_FLAGS in line for line in step["run"]))
            yield directory, job, steps[deploy + 1]

    def _run(self, directory: str, job, check, entries,
             files: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        repo = self.repo(files or {})
        if entries is not None:
            write_central_bundle(repo / directory / CENTRAL_BUNDLE, entries)
        return self.run_steps(job, [check], repo, self.env(repo))

    def assert_error(self, result: subprocess.CompletedProcess, directory: str, *named: str):
        """VERIFY F3: the step fails with exactly one ``::error::`` line, naming the bundle and
        each of ``named``."""
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        errors = error_lines(result)
        self.assertEqual(len(errors), 1, f"one ::error:: line; got {output!r}")
        for name in (f"{directory}/{CENTRAL_BUNDLE}", *named):
            self.assertIn(name, errors[0], f"the ::error:: line names {name!r}")

    @staticmethod
    def odd_entries(odd: str, signed: bool) -> list[str]:
        """A complete bundle plus the artifact ``odd``, with its ``.asc`` when ``signed``."""
        return bundle_entries() + [odd] + ([odd + ".asc"] if signed else [])

    def test_a_complete_bundle_passes(self):
        for directory, job, check in self._checks():
            with self.subTest(dir=directory):
                result = self._run(directory, job, check, bundle_entries())
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(error_lines(result), [])

    # MIGRATED at CR-MDB-071 (§S3, VERIFY F3): the failure is its ::error:: line naming the bundle
    # and the unsigned artifact (was: any non-zero exit, which a missing tool also gives).
    def test_an_artifact_without_its_signature_fails(self):
        for directory, job, check in self._checks():
            for artifact in BUNDLE_ARTIFACTS:
                with self.subTest(dir=directory, unsigned=artifact):
                    result = self._run(directory, job, check,
                                       bundle_entries(drop=(artifact + ".asc",)))
                    self.assert_error(result, directory, artifact, ".asc")

    # MIGRATED at CR-MDB-071 (§S3, VERIFY F3): the failure is its ::error:: line naming the bundle
    # and the missing jar (was: any non-zero exit, from a silent `grep -q`).
    def test_a_bundle_without_sources_or_javadoc_fails(self):
        for directory, job, check in self._checks():
            for jar, kind in ((SOURCES_JAR, "-sources.jar"), (JAVADOC_JAR, "-javadoc.jar")):
                with self.subTest(dir=directory, missing=jar):
                    result = self._run(directory, job, check, bundle_entries(without=jar))
                    self.assert_error(result, directory, kind)

    # MIGRATED at CR-MDB-071 (§S3, VERIFY F3): the failure names the bundle (was: any non-zero
    # exit, which a missing `unzip` also gives).
    def test_no_bundle_fails(self):
        for directory, job, check in self._checks():
            with self.subTest(dir=directory):
                result = self._run(directory, job, check, None)
                output = result.stdout + result.stderr
                self.assertNotEqual(result.returncode, 0, output)
                self.assertIn(f"{directory}/{CENTRAL_BUNDLE}", output)

    def test_names_holding_a_space_or_a_glob_character_are_checked_whole(self):
        # VERIFY F3: each entry name is one artifact — never word-split, never glob-expanded
        # (the decoy on disk is what a glob-expanding loop would check instead).
        for directory, job, check in self._checks():
            for odd in ODD_ARTIFACTS:
                with self.subTest(dir=directory, signed=odd):
                    result = self._run(directory, job, check, self.odd_entries(odd, True),
                                       {GLOB_DECOY: "decoy\n"})
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(error_lines(result), [])

    def test_an_unsigned_name_holding_a_space_or_a_glob_character_fails_naming_it(self):
        for directory, job, check in self._checks():
            for odd in ODD_ARTIFACTS:
                with self.subTest(dir=directory, unsigned=odd):
                    result = self._run(directory, job, check, self.odd_entries(odd, False),
                                       {GLOB_DECOY: "decoy\n"})
                    self.assert_error(result, directory, odd, ".asc")


class PublishExecutionTest(_ExecutionCase):
    """§S4 — each publish job's guard, ``publish-npm``'s copy, and ``publish-github-assets``'s
    build and upload, under ``bash -e``."""

    # MIGRATED at CR-MDB-071 (§S3): publish-crates and publish-maven-central carry the guard
    # second too (was: the pypi, npm and github-assets jobs).
    PUBLISH_JOBS = ("publish-pypi", "publish-npm", "publish-crates", "publish-maven-central",
                    "publish-github-assets")

    def test_each_guard_passes_a_tag_on_master_and_refuses_the_rest(self):
        fixture = guard_fixture(self)
        (fixture["clone"] / "pkg").mkdir()
        for name in self.PUBLISH_JOBS:
            job = self.job(*FULL, name)
            guard = workflow_steps(job)[1]
            where = guard["working-directory"] or workflow_job_working_directory(job) or "."
            for ref, sha, code in (("refs/tags/1.2.3", fixture["tagged"], 0),
                                   ("refs/tags/v1.2.3", fixture["tagged"], 1),
                                   ("refs/tags/1.2.4", fixture["side"], 1)):
                with self.subTest(job=name, ref=ref):
                    result = run_guard(fixture, guard["run"], where, ref, sha)
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)

    def test_publish_npm_copies_the_root_changelog_into_its_directory(self):
        job = self.job(*FULL, "publish-npm")
        steps = workflow_steps(job)
        repo = self.repo({"CHANGELOG.md": CHANGELOG_GOOD, "pkg/package.json": "{}\n"})
        result = self.run_steps(job, [steps[-2]], repo, self.env(repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((repo / "pkg" / "CHANGELOG.md").read_text(encoding="utf-8"),
                         CHANGELOG_GOOD)

    def test_publish_github_assets_builds_then_uploads_with_clobber(self):
        job = self.job(*FULL, "publish-github-assets")
        repo = self.repo({})
        _executable(repo, BUILD_ASSETS, "#!/bin/sh\nmkdir -p dist-assets\necho fw > dist-assets/fw.bin\n")
        _bin, log = _bin_with_gh(repo.parent)
        result = self.run_steps(job, workflow_steps(job)[2:], repo, self.env(repo, TAG="1.2.3"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(),
                         ["release upload 1.2.3 dist-assets/fw.bin --clobber"])

    def test_publish_github_assets_without_a_build_script_uploads_nothing(self):
        job = self.job(*FULL, "publish-github-assets")
        repo = self.repo({})
        _bin, log = _bin_with_gh(repo.parent)
        result = self.run_steps(job, workflow_steps(job)[2:], repo, self.env(repo, TAG="1.2.3"))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(log.exists(), "§S4: no upload without a build")


class ArduinoTestJobExecutionTest(_ExecutionCase):
    """§S4 — ``test-arduino``: a missing or non-executable ``ci-test`` fails naming it.

    CR-MDB-114 §S4/AC4: only the job's two project steps are run, each found by its name — the
    ``ci-test`` check and the optional ``ci-setup`` — never the install, sysctl, probe or runner
    steps (asserted on the render only, AC1). The check fails naming ``ci-test`` when it is
    missing or not executable and runs nothing; ``ci-setup`` runs when it exists, fails naming
    it when it is not executable, and is skipped when absent."""

    #: A ``ci-test`` / ``ci-setup`` that says it ran (the check must never run ``ci-test``).
    CI_TEST_RAN = "#!/bin/sh\necho ci-test ran r114\n"
    CI_SETUP_RAN = "#!/bin/sh\necho ci-setup ran r114\n"

    def _project_steps(self, job: list[str], *names: str) -> list[dict]:
        """The job's steps named ``names``, in that order, each present exactly once."""
        steps = workflow_steps(job)
        found = []
        for name in names:
            hits = [step for step in steps if step["name"] == name]
            self.assertEqual(len(hits), 1, f"§S4: test-arduino has one {name!r} step; its steps: "
                             f"{[s['name'] or s['uses'] for s in steps]}")
            found.append(hits[0])
        return found

    # MIGRATED at CR-MDB-114 (§S4): runs only the named project steps (was: every step after the
    # checkout, workflow_steps(job)[1:], which now holds the install, sysctl, probe and runner
    # steps), and places ci-setup too.
    def _run(self, names: tuple[str, ...], ci_test: str | None = None, ci_test_mode: int = 0o755,
             ci_setup: str | None = None, ci_setup_mode: int = 0o755
             ) -> subprocess.CompletedProcess:
        job = self.job(*ALL_STACKS_NO_TARGET, "test-arduino")
        steps = self._project_steps(job, *names)
        repo = self.repo({})
        for rel, body, mode in ((CI_TEST, ci_test, ci_test_mode),
                                (CI_SETUP, ci_setup, ci_setup_mode)):
            if body is not None:
                _executable(repo, rel, body)
                (repo / rel).chmod(mode)
        return self.run_steps(job, steps, repo, self.env(repo))

    # MIGRATED at CR-MDB-114 (§S4): runs the check step alone, by name (was: every step after the
    # checkout), asserts today's message exactly and that nothing ran.
    def test_an_absent_or_non_executable_ci_test_fails_naming_it(self):
        for body, mode in ((None, 0), (self.CI_TEST_RAN, 0o644)):
            with self.subTest(present=body is not None):
                result = self._run((CI_TEST_CHECK_STEP,), ci_test=body, ci_test_mode=mode)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(result.stdout,
                                 "::error::.github/scripts/ci-test is missing or not executable\n")
                self.assertNotIn("ci-test ran r114", result.stdout + result.stderr)

    # MIGRATED at CR-MDB-114 (§S4): test_an_executable_ci_test_runs_and_its_status_is_the_jobs is
    # retired — ci-test runs inside the hermetic runner, whose run is asserted on the render only
    # (AC1, RenderedTestJobsTest), never executed here.

    def test_the_ci_test_check_passes_on_an_executable_ci_test_and_runs_nothing(self):
        # §S4: the check stays outside the runner; the run moves inside it (§S1.5).
        result = self._run((CI_TEST_CHECK_STEP,), ci_test=self.CI_TEST_RAN)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_an_executable_ci_setup_runs_and_its_status_is_the_steps(self):
        result = self._run((CI_SETUP_STEP,), ci_setup=self.CI_SETUP_RAN)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "ci-setup ran r114\n", "§S4: its output is visible")
        failing = self._run((CI_SETUP_STEP,), ci_setup="#!/bin/sh\nexit 3\n")
        self.assertEqual(failing.returncode, 3, failing.stdout + failing.stderr)

    def test_a_non_executable_ci_setup_fails_naming_it_and_runs_nothing(self):
        result = self._run((CI_SETUP_STEP,), ci_setup=self.CI_SETUP_RAN, ci_setup_mode=0o644)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "::error::.github/scripts/ci-setup is not executable\n")
        self.assertNotIn("ci-setup ran r114", result.stdout + result.stderr)

    def test_an_absent_ci_setup_is_skipped(self):
        result = self._run((CI_SETUP_STEP,))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_missing_ci_test_fails_the_job_before_ci_setup_runs(self):
        # §S4: the check runs first, so a missing ci-test fails before any network work.
        result = self._run((CI_TEST_CHECK_STEP, CI_SETUP_STEP), ci_setup=self.CI_SETUP_RAN)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(CI_TEST, result.stdout)
        self.assertNotIn("ci-setup ran r114", result.stdout + result.stderr)
        job = self.job(*ALL_STACKS_NO_TARGET, "test-arduino")
        names = [step["name"] for step in workflow_steps(job)]
        self.assertLess(names.index(CI_TEST_CHECK_STEP), names.index(CI_SETUP_STEP),
                        "§S4: the check precedes ci-setup in the job")


#: CR-MDB-104 §S5.1 — a stub ``pip`` package: ``python -m pip`` logs its arguments, one JSON list a
#: line, to ``$PIP_STUB_LOG``, and installs nothing.
_PIP_STUB_MAIN = ("import json, os, sys\n"
                  "with open(os.environ['PIP_STUB_LOG'], 'a', encoding='utf-8') as log:\n"
                  "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n")
#: CR-MDB-104 §S1.1 — the sample projects' ``pyproject.toml`` texts.
_PROJECT = '[project]\nname = "fixture"\nversion = "0.1.0"\n'
PYPROJECT_DEV_EXTRA = (_PROJECT + '\n[project.optional-dependencies]\n'
                       'dev = ["ruff"]\ndocs = ["sphinx"]\n')
PYPROJECT_NO_DEV_EXTRA = _PROJECT + '\n[project.optional-dependencies]\ndocs = ["sphinx"]\n'
PYPROJECT_TOOL_ONLY = '[tool.ruff]\nline-length = 100\n\n[tool.coverage.run]\nsource = ["x"]\n'
PYPROJECT_UNPARSABLE = '[project\nname = "fixture\n'


class InstallTheProjectExecutionTest(_ExecutionCase):
    """CR-MDB-104 §S1.1/§S5.1 — ``test-python``'s "Install the project" step, its ``run`` lines
    from the render run under ``bash -eo pipefail`` (GitHub's default ``run`` shell) in a sample
    project, the real interpreter as ``python``, a stub ``pip`` first on ``PYTHONPATH``: a ``dev``
    extra installs ``-e .[dev]``, a ``[project]`` without one ``-e .``, a tool-settings-only
    ``pyproject.toml`` or none installs nothing and succeeds, and one that does not parse fails
    before any pip call. Starts processes; nothing is installed and nothing reaches the network."""

    def _combos(self):
        """The single-combination renders: ``test-python`` does not vary with the targets."""
        return self.each(lambda stacks, targets: (stacks, targets) in (FULL, ALL_STACKS_NO_TARGET))

    def _install_lines(self, stacks, targets) -> list[str]:
        job = self.job(stacks, targets, "test-python")
        steps = workflow_steps(job)
        found = [step for step in steps if step["name"] == INSTALL_PROJECT_STEP]
        self.assertEqual(len(found), 1, f"§S1.1: test-python has one {INSTALL_PROJECT_STEP!r} "
                         f"step; its steps: {[s['name'] or s['uses'] or s['run'] for s in steps]}")
        step = found[0]
        self.assertEqual((step["uses"], step["working-directory"],
                          workflow_job_working_directory(job)), (None, None, None),
                         "§S1.1: a run step at the repository root")
        return step["run"]

    def _run(self, lines: list[str], pyproject: str | None) -> tuple:
        """``lines`` run in a sample project holding ``pyproject`` (none when ``None``):
        ``(the run, the pip calls logged, each an argument list)``."""
        repo = self.repo({} if pyproject is None else {"pyproject.toml": pyproject})
        work = repo.parent
        (work / "bin" / "python").symlink_to(sys.executable)
        stub = work / "stub" / "pip"
        stub.mkdir(parents=True)
        (stub / "__init__.py").write_text("", encoding="utf-8")
        (stub / "__main__.py").write_text(_PIP_STUB_MAIN, encoding="utf-8")
        log = work / "pip-calls.log"
        env = self.env(repo, PYTHONPATH=str(stub.parent), PIP_STUB_LOG=str(log))
        result = subprocess.run(
            [shutil.which("bash") or "/bin/bash", "--noprofile", "--norc", "-eo", "pipefail",
             "-c", "\n".join(lines) + "\n"],
            cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
            stdin=subprocess.DEVNULL)
        calls = ([json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
                 if log.exists() else [])
        return result, calls

    def _assert_installs(self, pyproject: str | None, calls: list, *, ok: bool = True):
        for stacks, targets, _text in self._combos():
            with self.subTest(stacks=stacks, targets=targets):
                result, logged = self._run(self._install_lines(stacks, targets), pyproject)
                if ok:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(logged, calls)

    def test_a_dev_extra_installs_the_project_editable_with_it(self):
        self._assert_installs(PYPROJECT_DEV_EXTRA, [["install", "-e", ".[dev]"]])

    def test_a_project_with_no_dev_extra_installs_it_editable_alone(self):
        for pyproject in (PYPROJECT_NO_DEV_EXTRA, _PROJECT):
            with self.subTest(pyproject=pyproject):
                self._assert_installs(pyproject, [["install", "-e", "."]])

    def test_a_pyproject_with_no_project_table_installs_nothing_and_succeeds(self):
        self._assert_installs(PYPROJECT_TOOL_ONLY, [])

    def test_no_pyproject_installs_nothing_and_succeeds(self):
        self._assert_installs(None, [])

    def test_a_pyproject_that_does_not_parse_fails_the_step_before_any_pip_call(self):
        self._assert_installs(PYPROJECT_UNPARSABLE, [], ok=False)


#: CR-MDB-114 §S3.1 — a sample project declaring its build backend.
PYPROJECT_BUILD_SYSTEM = ('[build-system]\nrequires = ["hatchling"]\n'
                          'build-backend = "hatchling.build"\n\n' + _PROJECT)
#: A stub ``uv``: logs ``<UV_CACHE_DIR>|<argv>`` a line to ``$UV_STUB_LOG``, exits
#: ``$UV_STUB_EXIT`` (0 by default); builds nothing, reaches no network.
_UV_STUB = ('#!/bin/sh\nprintf "%s|%s\\n" "$UV_CACHE_DIR" "$*" >> "$UV_STUB_LOG"\n'
            'exit "${UV_STUB_EXIT:-0}"\n')


class CacheTheBuildBackendExecutionTest(_ExecutionCase):
    """CR-MDB-114 §S3.1/AC3 — ``test-python``'s "Cache the build backend" step, its ``run`` lines
    from the render run under ``bash -eo pipefail`` in a sample project, the real interpreter as
    ``python``, a stub ``uv`` first on ``PATH``: a ``[build-system]`` builds once into
    ``$RUNNER_TEMP/warm-build`` with uv's cache at ``$RUNNER_TEMP/uv-cache``; without one nothing
    runs and the step succeeds. Starts processes; nothing is built and nothing reaches the
    network."""

    def _combos(self):
        """The single-combination renders: ``test-python`` does not vary with the targets."""
        return self.each(lambda stacks, targets: (stacks, targets) in (FULL, ALL_STACKS_NO_TARGET))

    def _cache_lines(self, stacks, targets) -> list[str]:
        steps = workflow_steps(self.job(stacks, targets, "test-python"))
        found = [step for step in steps if step["name"] == CACHE_BUILD_BACKEND_STEP]
        self.assertEqual(len(found), 1, f"§S3.1: test-python has one {CACHE_BUILD_BACKEND_STEP!r} "
                         f"step; its steps: {[s['name'] or s['uses'] for s in steps]}")
        self.assertEqual((found[0]["uses"], found[0]["working-directory"]), (None, None))
        return found[0]["run"]

    def _run(self, lines: list[str], pyproject: str | None, uv_exit: int = 0) -> tuple:
        """``lines`` run in a sample project holding ``pyproject`` (none when ``None``):
        ``(the run, the uv calls logged, the runner temp dir)``."""
        repo = self.repo({} if pyproject is None else {"pyproject.toml": pyproject})
        work = repo.parent
        (work / "bin" / "python").symlink_to(sys.executable)
        write_executable(work / "bin", "uv", _UV_STUB)
        log = work / "uv-calls.log"
        env = self.env(repo, UV_STUB_LOG=str(log), UV_STUB_EXIT=str(uv_exit))
        env.pop("UV_CACHE_DIR", None)
        result = subprocess.run(
            [shutil.which("bash") or "/bin/bash", "--noprofile", "--norc", "-eo", "pipefail",
             "-c", "\n".join(lines) + "\n"],
            cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
            stdin=subprocess.DEVNULL)
        calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        return result, calls, work / "runner-temp"

    def test_a_build_system_builds_once_into_the_runner_temp_with_uvs_cache_there(self):
        for stacks, targets, _text in self._combos():
            with self.subTest(stacks=stacks, targets=targets):
                result, calls, temp = self._run(self._cache_lines(stacks, targets),
                                                PYPROJECT_BUILD_SYSTEM)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(calls, [f"{temp}/uv-cache|build --out-dir {temp}/warm-build"])

    def test_no_build_system_runs_nothing_and_succeeds(self):
        for pyproject in (_PROJECT, PYPROJECT_TOOL_ONLY, None):
            for stacks, targets, _text in self._combos():
                with self.subTest(pyproject=pyproject, stacks=stacks, targets=targets):
                    result, calls, _temp = self._run(self._cache_lines(stacks, targets),
                                                     pyproject)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(calls, [])

    def test_a_failing_build_fails_the_step(self):
        for stacks, targets, _text in self._combos():
            with self.subTest(stacks=stacks, targets=targets):
                result, calls, temp = self._run(self._cache_lines(stacks, targets),
                                                PYPROJECT_BUILD_SYSTEM, uv_exit=3)
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                self.assertEqual(calls, [f"{temp}/uv-cache|build --out-dir {temp}/warm-build"])


# ------------------------------------------------------------------ the new script, executed ----

def _version_sources(version: str) -> dict[str, str]:
    # MIGRATED at CR-MDB-071 (§S3): FULL renders crates:. and maven-central:. too, so the
    # tree carries a root Cargo.toml and pom.xml at the version (was: pyproject.toml and
    # pkg/package.json only).
    return {"pyproject.toml": ('[project]\nname = "fixture"\n'
                               f'version = "{version}"\n'),
            "pkg/package.json": ('{\n  "name": "fixture",\n'
                                 f'  "version": "{version}"\n' + "}\n"),
            "Cargo.toml": cargo_package(f'version = "{version}"'),
            "pom.xml": pom(version)}


class RehearseStampExecutionTest(_ExecutionCase):
    """§S4 — the stamp-and-notes step under ``bash -e`` with the rendered scripts: stamped and
    checked; a bad ref fails at the stamp, writing nothing; a missing section fails naming
    ``CHANGELOG.md``."""

    def scripts(self) -> dict[str, str]:
        files = render_files(list(FULL[0]), list(FULL[1]))
        return {STAMP: files[STAMP], SECTION: files[SECTION]}

    def _run(self, targets, ref: str, changelog: str, sources: dict[str, str]):
        job = self.job(("python",), targets, "rehearse")
        repo = self.repo({**self.scripts(), "CHANGELOG.md": changelog, **sources})
        env = self.env(repo, GITHUB_REF_NAME=ref, GITHUB_RUN_NUMBER="7")
        return self.run_steps(job, [workflow_steps(job)[1]], repo, env), repo

    def test_a_release_ref_stamps_every_versioned_target(self):
        result, repo = self._run(FULL_TARGETS, "release/1.2.3", CHANGELOG_GOOD,
                                 _version_sources("1.2.3"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('version = "1.2.3.dev7"', (repo / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn('"version": "1.2.3-dev.7"',
                      (repo / "pkg/package.json").read_text(encoding="utf-8"))
        # CR-MDB-071 §S2/§S3: crates and maven-central are passed to the stamp and left unchanged.
        self.assertEqual((repo / "Cargo.toml").read_text(encoding="utf-8"),
                         _version_sources("1.2.3")["Cargo.toml"])
        self.assertEqual((repo / "pom.xml").read_text(encoding="utf-8"),
                         _version_sources("1.2.3")["pom.xml"])

    def test_a_crates_or_maven_version_off_the_ref_fails_the_stamp_writing_nothing(self):
        # CR-MDB-071 §S2: the stamp refuses a crates or Maven version other than the ref's X.Y.Z.
        for source, off in (("Cargo.toml", cargo_package('version = "1.2.2"')),
                            ("pom.xml", pom("1.2.3-SNAPSHOT"))):
            with self.subTest(source=source):
                sources = dict(_version_sources("1.2.3"), **{source: off})
                result, repo = self._run(FULL_TARGETS, "release/1.2.3", CHANGELOG_GOOD, sources)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(source, result.stderr)
                self.assertEqual((repo / "pyproject.toml").read_text(encoding="utf-8"),
                                 sources["pyproject.toml"], "nothing is stamped")

    def test_no_target_needs_no_version_source(self):
        result, _repo = self._run((), "hotfix/1.2.3", CHANGELOG_GOOD, {})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_bad_ref_fails_at_the_stamp_writing_nothing(self):
        result, repo = self._run(FULL_TARGETS, "feature/x", CHANGELOG_GOOD,
                                 _version_sources("1.2.3"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("feature/x", result.stderr)
        self.assertNotIn("no section for tag", result.stderr)
        self.assertEqual((repo / "pyproject.toml").read_text(encoding="utf-8"),
                         _version_sources("1.2.3")["pyproject.toml"])

    def test_a_missing_section_fails_naming_the_changelog(self):
        result, _repo = self._run(FULL_TARGETS, "release/1.2.3", CHANGELOG_MISSING,
                                  _version_sources("1.2.3"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CHANGELOG.md", result.stderr)
        # Row: an empty section fails the step the same way.
        with self.subTest(changelog="an empty section"):
            result, _repo = self._run(FULL_TARGETS, "release/1.2.3", CHANGELOG_EMPTY,
                                      _version_sources("1.2.3"))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("CHANGELOG.md", result.stderr)


class CreateReleaseCheckExecutionTest(_ExecutionCase):
    """§S4 — ``create-release``'s check step under ``bash -e`` with the rendered script: a tag
    every source carries passes; a source off the tag fails naming it."""

    def _run(self, tag: str, version: str) -> subprocess.CompletedProcess:
        files = render_files(list(FULL[0]), list(FULL[1]))
        job = self.job(*FULL, "create-release")
        repo = self.repo({STAMP: files[STAMP], **_version_sources(version)})
        return self.run_steps(job, [workflow_steps(job)[2]], repo, self.env(repo, TAG=tag))

    def test_a_tag_every_source_carries_passes(self):
        result = self._run("1.2.3", "1.2.3")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_source_off_the_tag_fails_naming_it(self):
        result = self._run("1.2.4", "1.2.3")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pyproject.toml", result.stderr)


class ArduinoTargetExecutionTest(_ExecutionCase):
    """CR-MDB-084 §S6.3 — an arduino target's check and stamp lines run under ``bash -e`` with the
    rendered ``stamp_version.py``: the header at the tag passes and is never written; off the tag
    or the ref it fails naming the header, a pypi source beside it unstamped."""

    TARGETS = ("pypi", ARDUINO_TARGET)
    HEADER = '#pragma once\n#define FW_VERSION "{version}" // the firmware version\n'

    def _sources(self, header_version: str) -> dict[str, str]:
        return {"pyproject.toml": _version_sources("1.2.3")["pyproject.toml"],
                "fw/v.h": self.HEADER.format(version=header_version)}

    def _repo(self, header_version: str, **extra: str) -> Path:
        files = render_files(["python"], list(self.TARGETS))
        return self.repo({STAMP: files[STAMP], SECTION: files[SECTION], **extra,
                          **self._sources(header_version)})

    def _check(self, tag: str, header_version: str) -> subprocess.CompletedProcess:
        job = self.job(("python",), self.TARGETS, "create-release")
        repo = self._repo(header_version)
        return self.run_steps(job, [workflow_steps(job)[2]], repo, self.env(repo, TAG=tag))

    def _stamp(self, header_version: str) -> tuple[subprocess.CompletedProcess, Path]:
        job = self.job(("python",), self.TARGETS, "rehearse")
        repo = self._repo(header_version, **{"CHANGELOG.md": CHANGELOG_GOOD})
        env = self.env(repo, GITHUB_REF_NAME="release/1.2.3", GITHUB_RUN_NUMBER="7")
        return self.run_steps(job, [workflow_steps(job)[1]], repo, env), repo

    def test_the_check_passes_with_the_header_at_the_tag(self):
        result = self._check("1.2.3", "1.2.3")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_check_fails_naming_the_header_off_the_tag(self):
        result = self._check("1.2.3", "1.2.2")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fw/v.h: version 1.2.2 is not the tag 1.2.3", result.stderr)
        self.assertNotIn("pyproject.toml", result.stderr)

    def test_the_stamp_stamps_pypi_and_leaves_the_header_byte_for_byte(self):
        result, repo = self._stamp("1.2.3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('version = "1.2.3.dev7"', (repo / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual((repo / "fw/v.h").read_text(encoding="utf-8"),
                         self.HEADER.format(version="1.2.3"))

    def test_the_stamp_fails_naming_the_header_off_the_ref_writing_nothing(self):
        result, repo = self._stamp("1.2.2")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fw/v.h", result.stderr)
        self.assertEqual((repo / "pyproject.toml").read_text(encoding="utf-8"),
                         self._sources("1.2.2")["pyproject.toml"], "nothing is stamped")


# ------------------------------------------------------------------ visibility ----

#: CR-MDB-115 §S3 — each visibility's push branches, in their rendered order.
VISIBILITY_BRANCHES = {"private": list(PRIVATE_BRANCHES),
                       "public": ["develop", *PRIVATE_BRANCHES]}
#: The ``if:`` of every job that is not a test job, by name; each ``publish-*`` job's is
#: :data:`PUBLISH_IF`.
OTHER_JOB_IFS = {"create-release": CREATE_RELEASE_IF, "rehearse": REHEARSE_IF}


class RenderedVisibilityTest(unittest.TestCase):
    """CR-MDB-115 §S3/AC5 — the render by visibility over :data:`MATRIX` and both visibilities,
    unless a proof subclass sets ``SAMPLES``, keyed ``(stacks, targets, visibility)``: the push
    branches exactly, the develop paragraph exactly and in place, no test job gaining an ``if:`` or a
    ``needs``, and every other job keeping its ``if:``."""

    SAMPLES: dict | None = None

    @classmethod
    def combos(cls):
        if cls.SAMPLES is not None:
            return tuple(cls.SAMPLES)
        return tuple((stacks, targets, visibility) for stacks, targets in MATRIX
                     for visibility in VISIBILITIES)

    def each(self):
        """``(stacks, targets, visibility, text)`` for every combination; both visibilities."""
        combos = self.combos()
        self.assertEqual(sorted({combo[2] for combo in combos}), sorted(VISIBILITIES),
                         "both visibilities are read; the check would be one-sided")
        for stacks, targets, visibility in combos:
            if self.SAMPLES is not None:
                text = self.SAMPLES[(stacks, targets, visibility)]
            else:
                text = render_files(list(stacks), list(targets),
                                    visibility=visibility)[RELEASE_YML]
            yield stacks, targets, visibility, text

    def test_the_push_branches_are_the_visibilitys_exactly_in_flow_form(self):
        for stacks, targets, visibility, text in self.each():
            with self.subTest(stacks=stacks, targets=targets, visibility=visibility):
                self.assertEqual(text.count(PUSH_BRANCHES_LINES[visibility]), 1,
                                 f"§S3: the {visibility} push-branches line, once")
                self.assertEqual(workflow_push_triggers(text)["branches"],
                                 VISIBILITY_BRANCHES[visibility])

    def test_every_other_job_keeps_its_if(self):
        for stacks, targets, visibility, text in self.each():
            others = [name for name in workflow_job_names(text) if not name.startswith("test-")]
            with self.subTest(stacks=stacks, targets=targets, visibility=visibility):
                self.assertEqual(sorted(others), [name for name in expected_jobs(stacks, targets)
                                                  if not name.startswith("test-")])
                for name in others:
                    want = OTHER_JOB_IFS.get(name)
                    if want is None:
                        self.assertTrue(name.startswith("publish-"), name)
                        want = PUBLISH_IF
                    self.assertEqual(normalised_if(workflow_job_key(workflow_job(text, name),
                                                                    "if")), want, name)


def _public(sample: str) -> str:
    """A private sample made public: its push-branches line swapped, nothing else."""
    if sample.count(PUSH_BRANCHES_LINES["private"]) != 1:
        raise AssertionError("fixture: the sample carries the private push-branches line once")
    return sample.replace(PUSH_BRANCHES_LINES["private"], PUSH_BRANCHES_LINES["public"])


#: CR-MDB-115 §S3 — the two samples in each visibility, as a renderer written to the spec renders.
VISIBILITY_SAMPLES = {
    (*key, visibility): (sample if visibility == "private" else _public(sample))
    for key, sample in SAMPLES.items() for visibility in VISIBILITIES}


class RenderedVisibilityConformingSampleProofTest(RenderedVisibilityTest):
    SAMPLES = VISIBILITY_SAMPLES


# ------------------------------------------------------------------ sample proofs ----

class RenderedWorkflowShapeConformingSampleProofTest(RenderedWorkflowShapeTest):
    SAMPLES = SAMPLES


class RenderedTestJobsConformingSampleProofTest(RenderedTestJobsTest):
    SAMPLES = SAMPLES


class RenderedCreateReleaseConformingSampleProofTest(RenderedCreateReleaseTest):
    SAMPLES = SAMPLES


class RenderedRehearseConformingSampleProofTest(RenderedRehearseTest):
    SAMPLES = SAMPLES


class RenderedPublishJobsConformingSampleProofTest(RenderedPublishJobsTest):
    SAMPLES = SAMPLES


class RenderedHeaderConformingSampleProofTest(RenderedHeaderTest):
    SAMPLES = SAMPLES


class ActionPinTableConformingSampleProofTest(ActionPinTableTest):
    SAMPLES = SAMPLES


class CreateReleaseExecutionConformingSampleProofTest(CreateReleaseExecutionTest):
    SAMPLES = SAMPLES


class RehearseTargetStepsExecutionConformingSampleProofTest(RehearseTargetStepsExecutionTest):
    SAMPLES = SAMPLES


class PublishExecutionConformingSampleProofTest(PublishExecutionTest):
    SAMPLES = SAMPLES


class MavenBundleCheckExecutionConformingSampleProofTest(MavenBundleCheckExecutionTest):
    SAMPLES = SAMPLES


class ArduinoTestJobExecutionConformingSampleProofTest(ArduinoTestJobExecutionTest):
    SAMPLES = SAMPLES


class InstallTheProjectExecutionConformingSampleProofTest(InstallTheProjectExecutionTest):
    SAMPLES = SAMPLES

class CacheTheBuildBackendExecutionConformingSampleProofTest(CacheTheBuildBackendExecutionTest):
    SAMPLES = SAMPLES


# ------------------------------------------------------------------ the setup wording ----
# CR-MDB-068 C5 RED (VERIFY F6/F7): NPM_TOKEN is a repository secret, given in order (the
# token for the first publish, then the trusted publisher added and the token deleted) by
# init's npm setup task and the rendered header's npm setup item; the header's pypi and npm
# setup items say their environment admits the version tags, because the release event's
# ref is the tag. (The git-workflow skill's targets table is prose, reviewed rather than tested.)


# MIGRATED at CR-MDB-104 (§S5.3): npm_token_faults (first_publish_token_faults for NPM_TOKEN) is
# removed: §S4.1's npm order (the token, then revoked and deleted, then the trusted publisher)
# fails its order check, and the npm texts are reviewed, not tested (PRD D6).


def setup_items(text: str) -> dict[str, str]:
    """The rendered header's one-time setup items, keyed by the text before each item's first
    ``:`` (``pypi``, ``npm``, ...): every ``# - `` line after ``# One-time setup:`` with its
    ``#   `` continuation lines, up to the first line that is not a comment. Raw text, joined."""
    items: dict[str, list[str]] = {}
    current: list[str] | None = None
    in_setup = False
    for line in text.splitlines():
        if not line.startswith("#"):
            if in_setup:
                break
            continue
        body = line[1:].strip()
        if not in_setup:
            in_setup = body.lower().startswith("one-time setup")
            continue
        if body.startswith("- "):
            current = items.setdefault(body[2:].split(":", 1)[0].strip(), [])
            current.append(body[2:])
        elif current is not None and body:
            current.append(body)
    return {key: " ".join(lines) for key, lines in items.items()}

    # MIGRATED at CR-MDB-104 (§S5.3): test_npm_token_faults_bite_on_todays_wording and
    # test_npm_token_faults_bite_once_per_defect, npm_token_faults's proofs, are removed with it.


# MIGRATED at CR-MDB-104 (§S5.3): NpmSetupTaskTest (init's npm task read by npm_token_faults) is
# removed: the task gives §S4.1's order, reviewed, not tested (PRD D6).


class ArduinoSetupTaskTest(unittest.TestCase):
    """CR-MDB-084 §S6.3 - ``init`` writes no release setup task for an arduino target:
    ``release_setup_tasks`` skips it, beside any stack and any other target."""

    def test_an_arduino_target_adds_no_release_setup_task(self):
        for stacks, others in ((["arduino"], []), (["python"], ["pypi", "github-assets"]),
                               (["arduino", "rust"], ["crates"])):
            with self.subTest(stacks=stacks, others=others):
                with_arduino = [*others[:1], ARDUINO_TARGET, *others[1:]]
                self.assertEqual(scaffold.release_setup_tasks(stacks, with_arduino),
                                 scaffold.release_setup_tasks(stacks, others))

    # MIGRATED at CR-MDB-104 (§S5.3): test_the_npm_setup_item_calls_npm_token_a_repository_secret_
    # in_order is removed: the header's npm item gives §S4.1's order, which the shared detector's
    # order check would refuse (PRD D6).


if __name__ == "__main__":
    unittest.main()
