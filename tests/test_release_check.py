"""``modelb-axi release-check`` reports a project's release readiness (CR-MDB-071 §S5).

Contract: ``docs/changes/CR-MDB-071-crates-maven-targets-and-readiness.md`` §S5 and its acceptance
criterion: in sandbox projects, with a stub ``gh`` on ``PATH`` (never the real ``gh``) and a stub
origin — every local item ready and missing (the stale render and a target with no test job
included); the three URL forms parsed, a non-GitHub remote and no remote ``unknown``; each GitHub
item ready and missing, and ``unknown`` for no ``gh``, ``gh`` exit 1, a 403 on the secrets list and
unparseable output; the policy semantics; the registry checklist; the envelope fields and counts;
exit codes 0, 1 and 2; nothing written; only the three subprocesses, ``gh`` with ``--method GET``.

Class map:

- ``ReleaseCheckVerbTest`` — the subcommand, ``_add_release_check_parser`` and ``main``'s dispatch
  to ``scaffold.run_release_check``.
- ``ReleaseCheckRefusalTest`` — exit 2 with an ``ok: false`` envelope and nothing written: no
  ``.env`` in the current directory, ``PROJECT_STACKS`` or ``RELEASE_TARGETS`` absent or invalid; an
  empty ``RELEASE_TARGETS`` (no target) is not refused.
- ``ReleaseCheckEnvelopeTest`` — a ready project: exit 0, the envelope's fields, each item's four
  fields, the areas, the states and the counts; a project missing something exits 1 with counts
  that still tally.
- ``ReleaseCheckRenderedFilesTest`` — each rendered file ready when it equals ``workflows.render``;
  a stale render and an absent file missing, naming ``modelb-axi release-workflow``; a
  hand-modified file ready with a note.
- ``ReleaseCheckVersionTest`` — each versioned target's version read by the shipped script from the
  target's ``dir``; missing with the script's own line otherwise.
- ``ReleaseCheckPrerequisiteTest`` — each stack's and target's prerequisite missing alone, an
  executable one present but not executable.
- ``ReleaseCheckNoTestJobTest`` — ``crates`` without the ``rust`` stack and ``maven-central`` without
  ``java`` or ``quarkus`` missing; with the stack, ready.
- ``ReleaseCheckChangelogTest`` — ``CHANGELOG.md`` absent missing; no ``[Unreleased]`` a note.
- ``ReleaseCheckOriginTest`` — the three URL forms with and without ``.git``; another host and no
  remote make every GitHub item ``unknown`` and run no ``gh``. An SSH host alias (CR-MDB-104 §S3)
  is resolved by ``ssh -G -- <host>``: GitHub is read when it resolves to ``github.com`` (any
  case), and otherwise every GitHub item is ``unknown`` naming the host — resolved elsewhere, a
  failing ``ssh``, no ``hostname`` line, no ``ssh``; a host starting with ``-`` never reaches
  ``ssh``, nor does ``github.com`` itself.
- ``ReleaseCheckGhTest`` — the argv (``api --method GET --paginate <path>``) and the three paths;
  no ``gh``, ``gh`` exit 1, a 403 on the secrets list and unparseable output each ``unknown``.
- ``ReleaseCheckEnvironmentPolicyTest`` — each environment present or absent; the policy semantics
  (null, ``protected_branches``, a tag policy) for a publish environment; ``testpypi`` admitting
  ``release/**`` and ``hotfix/**``.
- ``ReleaseCheckSecretsTest`` — each secret the rendered jobs name; ``NPM_TOKEN`` and
  ``CARGO_REGISTRY_TOKEN`` ``unknown`` when absent; organisation and environment secrets not read.
- ``ReleaseCheckRegistryTest`` — each target's publisher ``unknown``, its detail naming the fields.
- ``ReleaseCheckNpmStateTest`` (CR-MDB-104 §S4.3) — ``secret NPM_TOKEN`` and ``npm trusted
  publisher`` follow the npm state ``npm view <name> version`` reports (run once, in the package's
  directory, whatever the origin) and whether the secrets list can be read;
  ``CARGO_REGISTRY_TOKEN`` is unchanged.
- ``ReleaseCheckNpmRepositoryTest`` (CR-MDB-127 §S2) — the npm package's ``repository`` against
  the origin's GitHub repository URL: ``ready`` matching (a string or an object's ``url``, with
  and without ``git+`` and ``.git``), ``missing`` absent or different (naming the expected URL and
  npm provenance), ``unknown`` for an origin that is not a GitHub repository.
- ``ReleaseCheckReadOnlyTest`` — the sandbox byte for byte unchanged; only the admitted
  subprocesses (``ssh -G`` for an alias and ``npm view`` for the npm target: CR-MDB-104).
- ``ReleaseCheckCliEntryTest`` — ``python -m modelb_axi release-check`` in a sandbox project.

Isolation: every project is built by hand under a ``mkdtemp`` sandbox (``.env``, the files
``workflows.render`` returns, the version sources, the prerequisites, ``CHANGELOG.md``, a ``git
init`` with the origin under test). The verb runs in-process through ``cli.main`` from the project
directory, with ``os.environ`` replaced by a sandbox environment whose ``PATH`` is ONE sandbox
``bin`` directory holding a ``git`` and a ``python3`` that exec the real ones, and the ``gh`` stub
(or no ``gh``) — so the stub always wins and a real ``gh`` is never reachable, on any machine.
``subprocess.Popen`` is wrapped to record every argv the verb starts. The stub ``gh`` logs its
argv and answers from a fixture file keyed by the API path. A stub ``ssh`` (CR-MDB-104 §S5.1) is
absent unless a test installs it with :meth:`_CheckCase.install_ssh`; it logs its argv and
answers as ``ssh -G`` does. A stub ``npm`` (CR-MDB-104 §S4.3) is absent unless a test installs
it with :meth:`_CheckCase.set_npm`; it logs its argv and working directory and answers as ``npm
view`` does: not found (E404, in today's or an older npm's words), published, failing
(``ENOTFOUND``) or printing nothing. Area names are the spec's three headings: ``local``,
``github``, ``registry``.

Stdlib only.
"""

import contextlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from typing import NamedTuple
from unittest import mock

from modelb_axi import cli, scaffold, workflows
from tests import _helpers
from tests._helpers import (
    DEFAULT_PRODUCTION_BRANCH,
    PRODUCTION_BRANCH_KEY,
    SSH_FAILS,
    SSH_NO_HOSTNAME,
    decode_axi,
    exec_wrapper,
    gh_stub_source,
    on_production_branch,
    repo_git,
    ssh_stub_source,
    write_executable,
    write_file,
)
from tests.pi_capability_sandbox import AGENT_DIR_ENV, NM_HOME_ENV

# MIGRATED at CR-MDB-115 (§ Acceptance criteria): the gh sandbox's stubs and shims live in
# tests/_helpers.py now that a second module needs them; an answer of the stub is `gh_answer`.
answer = _helpers.gh_answer

REPO_ROOT = Path(__file__).resolve().parent.parent
VERB = "release-check"
#: §S5 — the four fields of every item, the three areas and the three states.
ITEM_FIELDS = ("area", "item", "state", "detail")
AREAS = ("local", "github", "registry")
STATES = ("ready", "missing", "unknown")
#: §S5 — the envelope's fields beside ``verb`` and ``ok``.
ENVELOPE_FIELDS = ("items", "ready", "missing", "unknown", "warnings")
#: The command a stale or absent rendered file's detail names.
RERENDER = "modelb-axi release-workflow"
RENDERED = (workflows.RELEASE_YML, workflows.STAMP_SCRIPT, workflows.SECTION_SCRIPT)
#: CR-MDB-115 §S1 — the registry key recording the project's visibility.
VISIBILITY_KEY = "PROJECT_VISIBILITY"

#: The repository every GitHub origin below names, and its API prefix.
REPOS = "repos/acme/widget"
#: §S5 — the three origin URL forms, each with and without ``.git``.
GITHUB_ORIGINS = (
    "https://github.com/acme/widget",
    "https://github.com/acme/widget.git",
    "git@github.com:acme/widget",
    "git@github.com:acme/widget.git",
    "ssh://git@github.com/acme/widget",
    "ssh://git@github.com/acme/widget.git",
)
#: §S5 — origins on another host: every GitHub item ``unknown``.
OTHER_HOST_ORIGINS = (
    "https://gitlab.com/acme/widget.git",
    "git@gitlab.com:acme/widget.git",
    "ssh://git@bitbucket.org/acme/widget.git",
)
#: CR-MDB-104 §S3 — an SSH host alias, and the SSH forms naming it: the scp-like form with and
#: without a user, and ``ssh://`` with a user and port, and without either (a trailing ``/``).
ALIAS = "github.com-work"
ALIAS_ORIGINS = (
    f"git@{ALIAS}:acme/widget.git",
    f"{ALIAS}:acme/widget",
    f"ssh://git@{ALIAS}:2222/acme/widget.git",
    f"ssh://{ALIAS}/acme/widget/",
)
#: CR-MDB-104 §S3.1 — a host starting with ``-`` is not parsed, so it never reaches ``ssh``.
DASH_HOST_ORIGINS = (
    "-oProxyCommand=x:acme/widget",
    "git@-oProxyCommand:acme/widget.git",
    "ssh://-oProxyCommand/acme/widget.git",
)
#: CR-MDB-104 §S4.3 — the stub ``npm``'s modes for ``npm view <name> version``: not found (the
#: package not yet published), published, a failure that is not E404, and exit 0 printing nothing.
NPM_NOT_FOUND, NPM_PUBLISHED, NPM_FAILS, NPM_EMPTY = "not-found", "published", "fails", "empty"
#: Not found as an older npm (6 and earlier) reports it, its stderr lines prefixed ``npm ERR!``.
NPM_NOT_FOUND_OLDER = "not-found-older"
#: The version the stub prints for a published package.
PUBLISHED_VERSION = "1.2.2"
#: npm 12's stderr for an unpublished package, exit 1 (CR-MDB-104, measured at gap analysis).
NPM_E404 = (
    "npm error code E404\n"
    "npm error 404 Not Found - GET https://registry.npmjs.org/widget - Not found\n"
    "npm error 404\n"
    "npm error 404  'widget@*' is not in this registry.\n"
    "npm error A complete log of this run can be found in: /home/u/.npm/_logs/debug-0.log\n")
#: An older npm's stderr for an unpublished package, exit 1.
NPM_E404_OLDER = (
    "npm ERR! code E404\n"
    "npm ERR! 404 Not Found - GET https://registry.npmjs.org/widget - Not found\n"
    "npm ERR! 404 \n"
    "npm ERR! 404  'widget@latest' is not in the npm registry.\n"
    "npm ERR! A complete log of this run can be found in:\n"
    "npm ERR!     /home/u/.npm/_logs/debug.log\n")
#: npm's stderr offline: a failure that is not E404, exit 1.
NPM_ENOTFOUND = (
    "npm error code ENOTFOUND\n"
    "npm error syscall getaddrinfo\n"
    "npm error errno ENOTFOUND\n"
    "npm error network request to https://registry.npmjs.org/widget failed, reason: "
    "getaddrinfo ENOTFOUND registry.npmjs.org\n")
#: Each mode's stdout, stderr and exit status.
NPM_ANSWERS = {
    NPM_NOT_FOUND: ("", NPM_E404, 1),
    NPM_NOT_FOUND_OLDER: ("", NPM_E404_OLDER, 1),
    NPM_PUBLISHED: (PUBLISHED_VERSION + "\n", "", 0),
    NPM_FAILS: ("", NPM_ENOTFOUND, 1),
    NPM_EMPTY: ("", "", 0),
}

VERSION = "1.2.3"
#: A version-tag pattern a tag policy carries (§S5: shown in the detail, not evaluated).
TAG_PATTERN = "[0-9]*.[0-9]*.[0-9]*"
#: Each target's version source, by name: its file under the target's dir and its text.
VERSION_SOURCES = {
    "pypi": ("pyproject.toml", f'[project]\nname = "widget"\nversion = "{VERSION}"\n'),
    # MIGRATED at CR-MDB-127 (§S2): the package names the origin's repository, so a ready npm
    # project stays ready once release-check compares the two (was: no repository field).
    "npm": ("package.json", (f'{{\n  "name": "widget",\n  "version": "{VERSION}",\n'
                              '  "repository": "https://github.com/acme/widget"\n}\n')),
    "crates": ("Cargo.toml", f'[package]\nname = "widget"\nversion = "{VERSION}"\n'),
    "maven-central": ("pom.xml", (
        "<project>\n  <modelVersion>4.0.0</modelVersion>\n  <groupId>io.acme</groupId>\n"
        f"  <artifactId>widget</artifactId>\n  <version>{VERSION}</version>\n</project>\n")),
}
#: §S5 — each stack's prerequisite and each target's, by project-relative path.
STACK_PREREQUISITES = {
    "python": "tests/__init__.py",
    "bun": "bun.lock",
    "rust": "Cargo.lock",
    "quarkus": "mvnw",
    "java": "mvnw",
    "arduino": ".github/scripts/ci-test",
}
TARGET_PREREQUISITES = {"github-assets": ".github/scripts/build-assets", "maven-central": "mvnw"}
#: The prerequisites that must be executable.
EXECUTABLES = ("mvnw", ".github/scripts/ci-test", ".github/scripts/build-assets")
#: Each target's GitHub environments (the rendered jobs').
TARGET_ENVIRONMENTS = {
    "pypi": ("pypi", "testpypi"),
    "npm": ("npm",),
    "crates": ("crates",),
    "maven-central": ("maven-central",),
    "github-assets": (),
}
ALL_ENVIRONMENTS = ("testpypi", "pypi", "npm", "crates", "maven-central")
#: §S5 — absent, these are ``unknown`` (a trusted publisher replaces them).
FIRST_PUBLISH_TOKENS = ("NPM_TOKEN", "CARGO_REGISTRY_TOKEN")
ALL_SECRETS = ("RELEASE_PAT", "NPM_TOKEN", "CARGO_REGISTRY_TOKEN", "MAVEN_CENTRAL_USERNAME",
               "MAVEN_CENTRAL_PASSWORD", "MAVEN_GPG_PRIVATE_KEY", "MAVEN_GPG_PASSPHRASE")

#: A project carrying every stack the release workflow tests and all five targets.
FULL_STACKS = ("python", "bun", "rust", "java", "arduino")
FULL_TARGETS = ("pypi", "npm:pkg", "crates", "maven-central", "github-assets")

CHANGELOG = "# Changelog\n\n## [Unreleased]\n\n## [1.2.2] - 2026-01-01\n\n- Earlier.\n"
CHANGELOG_NO_UNRELEASED = "# Changelog\n\n## [1.2.2] - 2026-01-01\n\n- Earlier.\n"

#: A deployment-branch-policy shape (§S5's three) or an absent environment.
NULL, PROTECTED, ABSENT = "null", "protected", "absent"

def branch(name: str) -> dict:
    return {"id": 1, "name": name, "type": "branch"}

def tag(name: str) -> dict:
    return {"id": 2, "name": name, "type": "tag"}

#: The environments of a ready repository: ``testpypi`` admits the release and hotfix branches,
#: ``pypi`` admits the version tags through a tag policy, the others carry no policy.
READY_POLICIES = {
    "testpypi": [branch("release/**"), branch("hotfix/**")],
    "pypi": [tag(TAG_PATTERN)],
    "npm": NULL,
    "crates": NULL,
    "maven-central": NULL,
}

UNAUTHENTICATED = answer(stderr="To get started with GitHub CLI, please run:  gh auth login\n",
                         status=1)
FORBIDDEN = answer(stderr="gh: Resource not accessible by integration (HTTP 403)\n", status=1)
UNPARSEABLE = answer(stdout="<html><body>Service Unavailable</body></html>\n")

def github_answers(policies: dict | None = None, secrets=ALL_SECRETS) -> dict:
    """The stub's answers, keyed by API path: the environments list (each environment's
    ``deployment_branch_policy`` from ``policies``: ``NULL``, ``PROTECTED``, a list of custom
    policies, or ``ABSENT``), each environment's ``deployment-branch-policies`` and the secrets."""
    shapes = dict(READY_POLICIES)
    shapes.update(policies or {})
    environments, answers = [], {}
    for index, name in enumerate(ALL_ENVIRONMENTS, start=1):
        shape = shapes[name]
        if shape == ABSENT:
            continue
        if shape == NULL:
            policy, listed = None, []
        elif shape == PROTECTED:
            policy, listed = {"protected_branches": True, "custom_branch_policies": False}, []
        else:
            policy, listed = {"protected_branches": False, "custom_branch_policies": True}, shape
        environments.append({"id": index, "name": name, "deployment_branch_policy": policy,
                             "protection_rules": []})
        answers[f"{REPOS}/environments/{name}/deployment-branch-policies"] = answer(json.dumps(
            {"total_count": len(listed), "branch_policies": listed}))
    answers[f"{REPOS}/environments"] = answer(json.dumps(
        {"total_count": len(environments), "environments": environments}))
    answers[f"{REPOS}/actions/secrets"] = answer(json.dumps(
        {"total_count": len(secrets), "secrets": [
            {"name": s, "created_at": "2026-01-01T00:00:00Z",
             "updated_at": "2026-01-01T00:00:00Z"} for s in secrets]}))
    return answers

def npm_stub_source(log: Path, mode: str) -> str:
    """An ``npm`` that appends its argv and working directory (JSON) to ``log`` and answers as
    ``npm view`` does in ``mode`` (:data:`NPM_ANSWERS`)."""
    stdout, stderr, status = NPM_ANSWERS[mode]
    return "\n".join((
        f"#!{sys.executable}",
        "import json",
        "import os",
        "import sys",
        f"with open({str(log)!r}, 'a', encoding='utf-8') as handle:",
        "    handle.write(json.dumps({'argv': sys.argv[1:], 'cwd': os.getcwd()}) + '\\n')",
        f"sys.stdout.write({stdout!r})",
        f"sys.stderr.write({stderr!r})",
        f"sys.exit({status})",
        "",
    ))

def whole_word(needle: str, text: str) -> bool:
    """``needle`` in ``text`` as a whole name (``pypi`` is not found in ``testpypi``)."""
    return re.search(rf"(?<![\w./-]){re.escape(needle)}(?![\w/-])", text) is not None

def secrets_named(release_yml: str) -> list[str]:
    """Every repository secret a rendered ``release.yml`` names."""
    return sorted(set(re.findall(r"secrets\.([A-Z][A-Z0-9_]*)", release_yml)))

class Run(NamedTuple):
    rc: int
    axi: dict
    stderr: str
    #: Every argv the verb started, as strings.
    calls: list
    #: Every argv the ``gh`` stub received (without ``gh``).
    gh: list
    #: Every argv the ``ssh`` stub received (without ``ssh``); empty when it is absent.
    ssh: list
    #: CR-MDB-104 §S4.3 — every ``{"argv", "cwd"}`` the ``npm`` stub logged (argv without ``npm``);
    #: empty when it is absent.
    npm: list
    #: The ``stdin`` each started ``npm`` was given.
    npm_stdin: list

# ------------------------------------------------------------------ the sandbox ----

class _CheckCase(unittest.TestCase):
    """A sandbox: a home, a ``MODELB_HOME``, a ``bin`` holding ``git``, ``python3`` and the ``gh``
    stub, and projects built by :meth:`make_project`."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mdb-release-check-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = self.root / "home"
        self.modelb_home = self.root / "modelb-home"
        self.xdg = self.root / "xdg"
        self.agent_dir = self.root / "pi-agent"
        # CR-MDB-095 §S1.6: no-mistakes' home, empty (no-mistakes absent) unless a test writes
        # its config.yaml — never the real ~/.no-mistakes.
        self.nm_home = self.root / "nm-home"
        self.stub = self.root / "stub"
        self.bin = self.stub / "bin"
        for directory in (self.home, self.modelb_home, self.xdg, self.agent_dir, self.nm_home,
                          self.bin):
            directory.mkdir(parents=True)
        real_git = shutil.which("git")
        self.assertIsNotNone(real_git, "git runs the origin fixture")
        write_executable(self.bin, "git", exec_wrapper(str(real_git)))
        write_executable(self.bin, "python3", exec_wrapper(sys.executable))
        self.gh_log = self.stub / "gh.log"
        self.gh_fixture = self.stub / "gh.json"
        self.ssh_log = self.stub / "ssh.log"
        self.npm_log = self.stub / "npm.log"
        #: CR-MDB-104 §S4.3: when set, starting ``npm`` raises the timeout ``subprocess.run``
        #: raises, so a timed-out ``npm view`` is proved without a real wait.
        self.npm_times_out = False
        self.set_github(github_answers())
        self.project = self.root / "proj"
        self.serial = 0

    # -------------------------------------------------------------- fixtures ----

    def env(self) -> dict:
        env = {"PATH": str(self.bin), "HOME": str(self.home),
               "MODELB_HOME": str(self.modelb_home), "XDG_DATA_HOME": str(self.xdg),
               AGENT_DIR_ENV: str(self.agent_dir), NM_HOME_ENV: str(self.nm_home),
               "GIT_CONFIG_NOSYSTEM": "1"}
        for name in ("HOME", "MODELB_HOME", "XDG_DATA_HOME", AGENT_DIR_ENV, NM_HOME_ENV):
            self.assertTrue(env[name].startswith(str(self.root)), f"sandbox guard: {name}")
        return env

    def set_github(self, answers: dict) -> None:
        self.gh_fixture.write_text(json.dumps(answers), encoding="utf-8")

    def install_ssh(self, answer_with: str) -> None:
        """Put the stub ``ssh`` in the sandbox ``bin``, answering ``hostname <answer_with>``, or
        :data:`SSH_FAILS` / :data:`SSH_NO_HOSTNAME` (CR-MDB-104 §S5.1). Absent by default."""
        write_executable(self.bin, "ssh", ssh_stub_source(self.ssh_log, answer_with))

    def set_npm(self, mode: str | None) -> None:
        """Put the stub ``npm`` in the sandbox ``bin`` answering in ``mode``, or take it away
        (``None``) (CR-MDB-104 §S5.1). Absent by default."""
        if mode is None:
            (self.bin / "npm").unlink(missing_ok=True)
        else:
            write_executable(self.bin, "npm", npm_stub_source(self.npm_log, mode))

    def set_origin_raw(self, url: str) -> None:
        """Record ``url`` as the project's origin by writing ``.git/config`` directly, for a URL
        ``git remote add`` would read as an option."""
        config = self.project / ".git" / "config"
        with config.open("a", encoding="utf-8") as handle:
            handle.write(f'[remote "origin"]\n\turl = {url}\n')

    def git(self, *args: str, cwd: Path) -> None:
        subprocess.run([str(self.bin / "git"), *args], cwd=str(cwd), env=self.env(),
                       check=True, capture_output=True, text=True, timeout=60,
                       stdin=subprocess.DEVNULL)

    def make_project(self, stacks=("python",), targets=("pypi",), *,
                     origin: str | None = GITHUB_ORIGINS[1], changelog: str | None = CHANGELOG,
                     rendered_for=None, visibility: str | None = None,
                     rendered_visibility: str | None = None) -> Path:
        """A fresh project at :attr:`project`: ``.env`` recording ``stacks`` and ``targets``, the
        files ``workflows.render`` returns for them (or for ``rendered_for``'s targets), each
        versioned target's source reading :data:`VERSION`, each prerequisite, ``CHANGELOG.md`` and
        a git repository with ``origin`` (``None``: no remote). Every item ready.

        MIGRATED at CR-MDB-115 (§S2, §S3): ``visibility`` is recorded as ``PROJECT_VISIBILITY``
        (``None``: the key absent, as before); the files are rendered with ``rendered_visibility``,
        else the recorded value, else ``private`` (was ``render(stacks, targets, sources)``)."""
        self.serial += 1
        self.project = root = self.root / f"proj-{self.serial}"
        root.mkdir()
        # MIGRATED at CR-MDB-123 (VERIFY S1): the line a current init records, so the render
        # is by the recorded branch and nothing is derived (was: no PRODUCTION_BRANCH line).
        (root / ".env").write_text(
            "PROJECT_NAME=Widget\n"
            f"PROJECT_STACKS={','.join(stacks)}\n"
            f"RELEASE_TARGETS={','.join(targets)}\n"
            + ("" if visibility is None else f"{VISIBILITY_KEY}={visibility}\n")
            + f"{PRODUCTION_BRANCH_KEY}={DEFAULT_PRODUCTION_BRANCH}\n",
            encoding="utf-8")
        texts = workflows.render(list(stacks),
                                 list(targets if rendered_for is None else rendered_for),
                                 scaffold._workflow_sources(self.modelb_home),
                                 visibility=rendered_visibility or visibility or "private")
        for rel, text in texts.items():
            self.write(rel, text)
        for target in targets:
            name, directory = workflows.parse_target(target)
            if name in VERSION_SOURCES:
                filename, text = VERSION_SOURCES[name]
                self.write(str(PurePosixPath(directory) / filename), text)
            if name in TARGET_PREREQUISITES:
                self.write(TARGET_PREREQUISITES[name], "#!/bin/sh\nexit 0\n")
        for stack in stacks:
            self.write(STACK_PREREQUISITES[stack], "#!/bin/sh\nexit 0\n")
        for rel in EXECUTABLES:
            if (root / rel).is_file():
                (root / rel).chmod(0o755)
        if changelog is not None:
            self.write("CHANGELOG.md", changelog)
        self.git("init", "-q", ".", cwd=root)
        if origin is not None:
            self.git("remote", "add", "origin", origin, cwd=root)
        return root

    def write(self, rel: str, text: str) -> Path:
        return write_file(self.project, rel, text)

    def set_env_key(self, key: str, value: str | None) -> None:
        env_path = self.project / ".env"
        lines = [ln for ln in env_path.read_text(encoding="utf-8").splitlines(keepends=True)
                 if not ln.startswith(key + "=")]
        if value is not None:
            lines.append(f"{key}={value}\n")
        env_path.write_text("".join(lines), encoding="utf-8")

    def tree_state(self) -> dict:
        """Every path under the sandbox (the stub's own directory aside): a file's bytes and mode,
        a directory's mode."""
        state = {}
        for path in sorted(self.root.rglob("*")):
            rel = path.relative_to(self.root)
            if rel.parts[0] == "stub":
                continue
            mode = stat.S_IMODE(path.lstat().st_mode)
            state[rel.as_posix()] = (mode, path.read_bytes() if path.is_file() else None)
        return state

    # -------------------------------------------------------------- the run ----

    def check(self, *, cwd: Path | None = None, gh: bool = True) -> Run:
        """``modelb-axi --modelb-home <home> release-check`` through ``cli.main`` from ``cwd``
        (default: the project), ``os.environ`` the sandbox's, every started argv recorded."""
        stub = self.bin / "gh"
        if gh:
            write_executable(self.bin, "gh", gh_stub_source(self.gh_log, self.gh_fixture))
        else:
            stub.unlink(missing_ok=True)
        self.gh_log.unlink(missing_ok=True)
        self.ssh_log.unlink(missing_ok=True)
        self.npm_log.unlink(missing_ok=True)
        calls: list = []
        npm_stdin: list = []
        npm_times_out = self.npm_times_out
        real_popen = subprocess.Popen

        class _Recording(real_popen):
            def __init__(self, args, *rest, **kwargs):
                argv = ([str(a) for a in args] if isinstance(args, (list, tuple))
                        else [str(args)])
                calls.append(argv)
                if Path(argv[0]).name == "npm":
                    npm_stdin.append(kwargs.get("stdin"))
                    if npm_times_out:
                        raise subprocess.TimeoutExpired(argv, 60)
                super().__init__(args, *rest, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, self.env(), clear=True))
            stack.enter_context(mock.patch.object(subprocess, "Popen", _Recording))
            stack.enter_context(contextlib.chdir(cwd or self.project))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            try:
                rc = cli.main(["--modelb-home", str(self.modelb_home), VERB])
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
        gh_calls = ([json.loads(line) for line in
                     self.gh_log.read_text(encoding="utf-8").splitlines()]
                    if self.gh_log.is_file() else [])
        ssh_calls = ([json.loads(line) for line in
                      self.ssh_log.read_text(encoding="utf-8").splitlines()]
                     if self.ssh_log.is_file() else [])
        npm_calls = ([json.loads(line) for line in
                      self.npm_log.read_text(encoding="utf-8").splitlines()]
                     if self.npm_log.is_file() else [])
        return Run(rc, decode_axi(out.getvalue()), err.getvalue(), calls, gh_calls, ssh_calls,
                   npm_calls, npm_stdin)

    # -------------------------------------------------------------- readers ----

    @staticmethod
    def items(run: Run) -> list:
        return list(run.axi.get("items") or [])

    def area(self, run: Run, area: str) -> list:
        return [i for i in self.items(run) if i.get("area") == area]

    def named(self, run: Run, area: str, needle: str) -> list:
        """The items of ``area`` whose ``item`` names ``needle`` as a whole name."""
        return [i for i in self.area(run, area) if whole_word(needle, str(i.get("item", "")))]

    def in_state(self, run: Run, state: str) -> list:
        return [i for i in self.items(run) if i.get("state") == state]

    def repository_items(self, run: Run) -> list:
        """The items, in any area, whose ``item`` names ``repository`` as a whole word: the npm
        package's repository URL item (CR-MDB-127 §S2). No other item's name carries it."""
        return [i for i in self.items(run)
                if re.search(r"\brepository\b", str(i.get("item", "")), re.IGNORECASE)]

    @staticmethod
    def text(item: dict) -> str:
        return f"{item.get('item', '')} {item.get('detail', '')}"

    def assert_ran(self, run: Run, rc: int) -> None:
        self.assertEqual((run.rc, run.axi.get("verb")), (rc, VERB),
                         f"§S5: release-check exits {rc}; stderr={run.stderr!r}; axi={run.axi!r}")

    def assert_ready(self, run: Run) -> None:
        self.assert_ran(run, 0)
        self.assertEqual((run.axi.get("ok"), run.axi.get("missing")), (True, 0),
                         f"§S5: nothing missing; missing={self.in_state(run, 'missing')!r}")

    def assert_only_missing(self, run: Run, *needles: str) -> dict:
        """Exit 1 with exactly one missing item, which names every one of ``needles``."""
        self.assert_ran(run, 1)
        missing = self.in_state(run, "missing")
        self.assertEqual(len(missing), 1, f"§S5: exactly one item missing; got {missing!r}")
        for needle in needles:
            self.assertIn(needle, self.text(missing[0]),
                          f"§S5: the missing item names {needle!r}; got {missing[0]!r}")
        self.assertEqual(run.axi.get("missing"), 1, "§S5: the missing count")
        return missing[0]

    def assert_refused(self, run: Run, *named: str) -> None:
        self.assertEqual((run.rc, run.axi.get("verb"), run.axi.get("ok")), (2, VERB, False),
                         f"§S5: a refusal exits 2 with an ok:false envelope; "
                         f"stderr={run.stderr!r}; axi={run.axi!r}")
        warnings = run.axi.get("warnings") or []
        for needle in named:
            self.assertTrue([w for w in warnings if needle in w],
                            f"§S5: the refusal names {needle!r}; warnings={warnings!r}")

# ------------------------------------------------------------------ the verb ----

class ReleaseCheckVerbTest(unittest.TestCase):
    """§S5 — ``_add_release_check_parser``, ``main``'s dispatch, ``scaffold.run_release_check``."""

    def test_release_check_is_a_subcommand_beside_release_workflow(self):
        parser = cli._build_parser()
        sub = next(a for a in parser._actions if isinstance(a, cli.argparse._SubParsersAction))
        self.assertIn(VERB, sub.choices, f"§S5: the subcommands are {sorted(sub.choices)}")
        self.assertIn("release-workflow", sub.choices)

    def test_cli_declares_the_parser_and_main_dispatches_to_run_release_check(self):
        source = (REPO_ROOT / "modelb_axi" / "cli.py").read_text(encoding="utf-8")
        self.assertRegex(source, r"(?m)^def _add_release_check_parser\(",
                         "§S5: the verb's parser is `_add_release_check_parser` in cli.py")
        main = source[source.index("\ndef main("):]
        self.assertIn("run_release_check(", main, "§S5: main dispatches the verb")
        self.assertTrue(callable(getattr(scaffold, "run_release_check", None)),
                        "§S5: the verb is run by scaffold.run_release_check")

# ------------------------------------------------------------------ refusals ----

class ReleaseCheckRefusalTest(_CheckCase):
    """§S5 — where it runs and what it reads: exit 2, ``ok: false``, nothing written."""

    def test_a_directory_without_env_is_refused_naming_where_to_run_it(self):
        self.make_project()
        sub = self.project / "docs"
        sub.mkdir()
        before = self.tree_state()
        run = self.check(cwd=sub)
        self.assert_refused(run, ".env", "release-check")
        self.assertEqual(run.gh, [], "§S5: a refusal asks GitHub nothing")
        self.assertEqual(self.tree_state(), before, "§S5: it never writes")

    def test_an_absent_or_invalid_project_stacks_is_refused(self):
        for value, needle in ((None, "PROJECT_STACKS"), ("cobol", "cobol")):
            with self.subTest(value=value):
                self.make_project()
                self.set_env_key("PROJECT_STACKS", value)
                before = self.tree_state()
                run = self.check()
                self.assert_refused(run, needle)
                self.assertEqual(self.tree_state(), before, "§S5: it never writes")

    def test_an_absent_or_invalid_release_targets_is_refused(self):
        for value, needles in ((None, ("RELEASE_TARGETS",)),
                               ("cargo", ("RELEASE_TARGETS", "cargo")),
                               ("pypi,pypi", ("RELEASE_TARGETS", "pypi"))):
            with self.subTest(value=value):
                self.make_project()
                self.set_env_key("RELEASE_TARGETS", value)
                before = self.tree_state()
                run = self.check()
                self.assert_refused(run, *needles)
                self.assertEqual(self.tree_state(), before, "§S5: it never writes")

    def test_an_empty_release_targets_is_no_target_and_not_refused(self):
        self.make_project(targets=())
        run = self.check()
        self.assert_ready(run)
        self.assertEqual(self.area(run, "registry"), [],
                         "§S5: no target, no registry publisher to check")
        self.assertEqual([i.get("state") for i in self.named(run, "github", "RELEASE_PAT")],
                         ["ready"], "§S5: RELEASE_PAT is checked with no target")

# ------------------------------------------------------------------ the envelope ----

class ReleaseCheckEnvelopeTest(_CheckCase):
    """§S5 — one envelope: ``items`` (``area``, ``item``, ``state``, ``detail``) and the counts."""

    def assert_tally(self, run: Run) -> None:
        items = self.items(run)
        for item in items:
            self.assertEqual(sorted(item), sorted(ITEM_FIELDS),
                             f"§S5: each item carries exactly {ITEM_FIELDS}; got {item!r}")
            self.assertIn(item["area"], AREAS, item)
            self.assertIn(item["state"], STATES, item)
        for state in STATES:
            self.assertEqual(run.axi.get(state), len(self.in_state(run, state)),
                             f"§S5: the {state!r} count is the number of {state} items")
        self.assertEqual(sum(run.axi.get(s, 0) for s in STATES), len(items))

    def test_a_ready_project_exits_0_with_every_field_and_counts_that_tally(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        run = self.check()
        self.assert_ready(run)
        self.assertEqual(sorted(f for f in ENVELOPE_FIELDS if f in run.axi),
                         sorted(ENVELOPE_FIELDS), f"§S5: the envelope's fields; got {run.axi!r}")
        self.assert_tally(run)
        self.assertEqual(sorted({i["area"] for i in self.items(run)}), sorted(AREAS),
                         "§S5: local, GitHub and registry items")
        registry = self.area(run, "registry")
        self.assertEqual(run.axi.get("unknown"), len(registry),
                         "§S5: in a ready project only the registry checklist is unknown")
        self.assertEqual(run.axi.get("ready"), len(self.items(run)) - len(registry))
        self.assertEqual(run.axi.get("warnings"), [])

    def test_a_project_missing_an_item_exits_1_with_counts_that_tally(self):
        self.make_project(FULL_STACKS, FULL_TARGETS, changelog=None)
        run = self.check()
        self.assert_only_missing(run, "CHANGELOG.md")
        self.assert_tally(run)


# ------------------------------------------------- the no-mistakes output tool (CR-MDB-095) ----

#: CR-MDB-095 §S1.6 — the row whose verdict release-check reports as a ``local`` item.
NO_MISTAKES_ROW = "no-mistakes-output"
GLOBAL_POLICY_REL = Path("extensions") / "pi-permission-system" / "config.json"


class ReleaseCheckNoMistakesOutputTest(_CheckCase):
    """CR-MDB-095 §S1.6 (AC7, §S4.8): where no-mistakes runs with agent ``pi``,
    release-check reports one ``local`` item for the ``no-mistakes-output`` verdict —
    ``ready`` for ``detected``, ``missing`` for ``absent`` (exit 1), ``unknown`` for
    ``unknown`` — with counts that tally (:meth:`assert_tally`); where no-mistakes is absent
    or runs with another agent, no such item. The verdict's two sources agree in every case —
    the sandboxed ``NM_HOME`` and global policy under ``PI_CODING_AGENT_DIR`` the probe reads,
    and the verdict ``install.toml`` records — so the spec's report holds whichever the verb
    reads. The global policy is byte-identical afterwards."""

    assert_tally = ReleaseCheckEnvelopeTest.assert_tally

    def _arrange(self, agent: str | None, policy: dict | None, recorded: str | None) -> bytes | None:
        """no-mistakes' config naming ``agent`` (``None``: no config), the global policy's
        ``permission`` block (``None``: no file) and ``install.toml``'s recorded verdict
        (``None``: none). Returns the global policy's bytes."""
        config = self.nm_home / "config.yaml"
        config.unlink(missing_ok=True)
        if agent is not None:
            config.write_text(f"log_level: info\nagent: {agent}\n", encoding="utf-8")
        policy_path = self.agent_dir / GLOBAL_POLICY_REL
        policy_path.unlink(missing_ok=True)
        before = None
        if policy is not None:
            policy_path.parent.mkdir(parents=True, exist_ok=True)
            policy_path.write_text(
                "// the user's own policy\n" + json.dumps({"permission": policy}, indent=2) + "\n",
                encoding="utf-8")
            before = policy_path.read_bytes()
        capabilities = "" if recorded is None else (
            f'\n[capabilities]\n"{NO_MISTAKES_ROW}" = "{recorded}"\n')
        (self.modelb_home / "install.toml").write_text(
            '[install]\nversion = "0.1.0"\nharnesses = ["pi"]\n' + capabilities,
            encoding="utf-8")
        return before

    def _nm_items(self, run: Run) -> list:
        return [i for i in self.items(run)
                if NO_MISTAKES_ROW in str(i.get("item", ""))
                or "no_mistakes_output" in str(i.get("item", ""))]

    def _assert_policy_unchanged(self, before: bytes | None) -> None:
        policy_path = self.agent_dir / GLOBAL_POLICY_REL
        if before is None:
            self.assertFalse(policy_path.exists(), "never creates the global policy")
        else:
            self.assertEqual(policy_path.read_bytes(), before, "§S1.6: byte-identical")

    def test_the_local_item_follows_the_verdict(self):
        allow = {"*": "ask", "no_mistakes_output": "allow"}
        cases = (
            ("detected", allow, "detected", "ready", 0),
            ("absent", {"*": "ask"}, "absent", "missing", 1),
            ("unknown", None, "unknown", "unknown", 0),
        )
        for label, policy, recorded, state, rc in cases:
            with self.subTest(case=label):
                self.make_project()
                before = self._arrange("pi", policy, recorded)
                run = self.check()
                self.assert_ran(run, rc)
                items = self._nm_items(run)
                self.assertEqual([(i.get("area"), i.get("state")) for i in items],
                                 [("local", state)],
                                 f"§S1.6: one local item, {state}; items={self.items(run)!r}")
                self.assert_tally(run)
                if state == "missing":
                    self.assertEqual(run.axi.get("missing"), 1, "the only missing item")
                self._assert_policy_unchanged(before)

    def test_no_item_when_no_mistakes_is_absent_or_runs_with_another_agent(self):
        for label, agent in (("no-mistakes-absent", None), ("agent-codex", "codex")):
            with self.subTest(case=label):
                self.make_project()
                before = self._arrange(agent, {"*": "ask"}, None)
                run = self.check()
                self.assert_ready(run)
                self.assertEqual(self._nm_items(run), [], "§S1.6: skipped entirely")
                self.assert_tally(run)
                self._assert_policy_unchanged(before)
        # Bites: the same project, no-mistakes now running with agent `pi`, gains the item.
        self._arrange("pi", {"*": "ask"}, "absent")
        self.assertEqual(len(self._nm_items(self.check())), 1,
                         "§S1.6: the item appears once no-mistakes runs with agent pi")

# ------------------------------------------------------------------ the local items ----

class ReleaseCheckRenderedFilesTest(_CheckCase):
    """§S5 — each rendered file against ``workflows.render`` for the current ``.env``."""

    def test_each_rendered_file_equal_to_the_render_is_ready(self):
        self.make_project()
        run = self.check()
        self.assert_ready(run)
        for rel in RENDERED:
            with self.subTest(file=rel):
                found = [i for i in self.area(run, "local") if rel in i.get("item", "")]
                self.assertEqual([i["state"] for i in found], ["ready"],
                                 f"§S5: one ready item for {rel}; got {found!r}")

    def test_a_stale_render_is_missing_and_names_release_workflow(self):
        self.make_project(targets=("pypi", "github-assets"), rendered_for=("pypi",))
        run = self.check()
        item = self.assert_only_missing(run, workflows.RELEASE_YML)
        self.assertIn(RERENDER, item["detail"], "§S5: run `modelb-axi release-workflow`")
        self.assertEqual(item["area"], "local")

    def test_an_absent_rendered_file_is_missing_and_names_release_workflow(self):
        self.make_project()
        (self.project / workflows.SECTION_SCRIPT).unlink()
        run = self.check()
        item = self.assert_only_missing(run, workflows.SECTION_SCRIPT)
        self.assertIn(RERENDER, item["detail"], "§S5: run `modelb-axi release-workflow`")

    def test_a_hand_modified_file_is_ready_with_a_note(self):
        self.make_project()
        path = self.project / workflows.RELEASE_YML
        path.write_text(path.read_text(encoding="utf-8") + "# a local tweak\n", encoding="utf-8")
        self.assertEqual(workflows.ownership_state(path.read_text(encoding="utf-8")),
                         "hand_modified", "fixture: the marker is kept, the digest is not")
        run = self.check()
        self.assert_ready(run)
        found = [i for i in self.area(run, "local") if workflows.RELEASE_YML in i.get("item", "")]
        self.assertEqual([i["state"] for i in found], ["ready"], f"§S5: got {found!r}")
        self.assertIn("hand", found[0]["detail"].lower(),
                      f"§S5: the note says it is hand-modified; got {found[0]!r}")


class ReleaseCheckVisibilityTest(_CheckCase):
    """CR-MDB-115 §S2/AC4 — ``release-check`` renders with the recorded ``PROJECT_VISIBILITY``, or
    ``private`` when none is recorded, and never runs ``gh`` for it: the stub would answer
    ``PUBLIC`` to ``gh repo view``, so a check that asked would compare against the wrong render."""

    def setUp(self):
        super().setUp()
        answers = github_answers()
        answers["visibility"] = answer(json.dumps({"visibility": "PUBLIC"}) + "\n")
        answers[".visibility"] = answer("PUBLIC\n")
        self.set_github(answers)

    def assert_no_gh_for_visibility(self, run: Run) -> None:
        self.assertEqual([argv for argv in run.gh if argv[:4] != ["api", "--method", "GET",
                                                                  "--paginate"]], [],
                         "CR-MDB-115 §S2: gh runs only for the GitHub items")
        self.assertEqual([argv for argv in run.calls
                          if any("visibility" in part for part in argv)], [],
                         "CR-MDB-115 §S2: nothing is started to settle the visibility")

    def release_items(self, run: Run) -> list:
        return [i for i in self.area(run, "local") if workflows.RELEASE_YML in i.get("item", "")]

    def test_a_recorded_public_with_the_public_render_is_ready(self):
        self.make_project(visibility="public")
        run = self.check()
        self.assert_ready(run)
        self.assertEqual([i["state"] for i in self.release_items(run)], ["ready"])
        self.assert_no_gh_for_visibility(run)

    def test_a_recorded_public_with_the_private_render_is_stale(self):
        self.make_project(visibility="public", rendered_visibility="private")
        run = self.check()
        item = self.assert_only_missing(run, workflows.RELEASE_YML)
        self.assertIn(RERENDER, item["detail"], "§S5: run `modelb-axi release-workflow`")
        self.assert_no_gh_for_visibility(run)

    def test_a_recorded_private_with_the_public_render_is_stale(self):
        self.make_project(visibility="private", rendered_visibility="public")
        run = self.check()
        item = self.assert_only_missing(run, workflows.RELEASE_YML)
        self.assertIn(RERENDER, item["detail"])
        self.assert_no_gh_for_visibility(run)

    def test_no_recorded_value_compares_with_the_private_render(self):
        self.make_project(rendered_visibility="private")
        run = self.check()
        self.assert_ready(run)
        self.assertEqual([i["state"] for i in self.release_items(run)], ["ready"])
        self.assert_no_gh_for_visibility(run)

    def test_no_recorded_value_finds_a_public_render_stale_whatever_github_says(self):
        self.make_project(rendered_visibility="public")
        run = self.check()
        item = self.assert_only_missing(run, workflows.RELEASE_YML)
        self.assertIn(RERENDER, item["detail"])
        self.assert_no_gh_for_visibility(run)

    def test_it_writes_nothing_for_the_visibility(self):
        self.make_project(rendered_visibility="public")
        before = self.tree_state()
        self.check()
        self.assertEqual(self.tree_state(), before, "§S5: release-check never records a value")


class ReleaseCheckProductionBranchTest(_CheckCase):
    """CR-MDB-123 §S3.3 (AC3) -- ``release-check`` reports the recorded ``PRODUCTION_BRANCH``
    (an envelope ``production_branch`` field, or an item naming the production branch: the spec
    fixes the value reported, not its field) and compares ``release.yml`` with the render for
    it."""

    def recorded(self, branch: str, rendered: str | None = None) -> None:
        """A ready project recording ``branch``, its ``release.yml`` rendered for ``rendered``
        (default: ``branch``)."""
        self.make_project(visibility="private")
        self.set_env_key(PRODUCTION_BRANCH_KEY, branch)
        path = self.project / workflows.RELEASE_YML
        path.write_text(on_production_branch(path.read_text(encoding="utf-8"), rendered or branch),
                        encoding="utf-8")

    def reports(self, run: Run) -> list[str]:
        """Every place the envelope reports the production branch."""
        found = ([str(run.axi["production_branch"])] if "production_branch" in run.axi else [])
        return found + [self.text(i) for i in self.items(run)
                        if re.search(r"(?i)production[ _]branch", self.text(i))]

    def assert_reports(self, run: Run, branch: str, other: str) -> None:
        reports = self.reports(run)
        self.assertTrue(reports, f"§S3.3: release-check reports the value; axi={run.axi!r}")
        for report in reports:
            with self.subTest(report=report):
                self.assertTrue(whole_word(branch, report), f"§S3.3: it reports {branch}")
                self.assertFalse(whole_word(other, report), f"§S3.3: and not {other}")

    def test_a_recorded_main_with_the_main_render_is_ready_and_reported(self):
        self.recorded("main")
        run = self.check()
        self.assert_ready(run)
        self.assert_reports(run, "main", DEFAULT_PRODUCTION_BRANCH)

    def test_a_recorded_master_is_reported(self):
        self.recorded(DEFAULT_PRODUCTION_BRANCH)
        run = self.check()
        self.assert_ready(run)
        self.assert_reports(run, DEFAULT_PRODUCTION_BRANCH, "main")

    def test_a_recorded_main_with_the_master_render_is_stale(self):
        self.recorded("main", rendered=DEFAULT_PRODUCTION_BRANCH)
        run = self.check()
        item = self.assert_only_missing(run, workflows.RELEASE_YML)
        self.assertIn(RERENDER, item["detail"], "§S5: run `modelb-axi release-workflow`")

    def test_it_writes_nothing_for_the_production_branch(self):
        self.recorded("main")
        before = self.tree_state()
        self.check()
        self.assertEqual(self.tree_state(), before, "§S3.3: release-check only reports")

    def test_with_no_line_a_main_repository_is_derived_warned_of_and_nothing_written(self):
        # CR-MDB-123 FIX 451 (VERIFY S1): no recorded line -- the branch is derived from the
        # repository by the rule init and migrate share, never written; a warning says so.
        self.recorded("main")
        self.set_env_key(PRODUCTION_BRANCH_KEY, None)
        repo_git(self.project, "symbolic-ref", "HEAD", "refs/heads/main")
        repo_git(self.project, "-c", "user.name=F", "-c", "user.email=f@example.invalid",
                 "commit", "-q", "--allow-empty", "-m", "fixture")
        before = self.tree_state()
        run = self.check()
        self.assert_ready(run)
        self.assert_reports(run, "main", DEFAULT_PRODUCTION_BRANCH)
        warnings = [str(w) for w in run.axi.get("warnings") or []]
        self.assertEqual(len(warnings), 1, f"one warning; axi={run.axi!r}")
        for part in (f"records no {PRODUCTION_BRANCH_KEY}", "derived 'main'",
                     "modelb-axi migrate"):
            self.assertIn(part, warnings[0])
        self.assertEqual(self.tree_state(), before, "§S3.3: the derived value is written nowhere")


class ReleaseCheckVersionTest(_CheckCase):
    """§S5 — each versioned target's version, read by ``stamp_version.py read``."""

    def script_line(self, target: str) -> str:
        """The refusal line the project's own ``stamp_version.py read <target>`` prints."""
        result = subprocess.run(
            [sys.executable, workflows.STAMP_SCRIPT, "read", target], cwd=str(self.project),
            capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 1, f"fixture: the script refuses; {result!r}")
        return result.stderr.strip()

    def test_each_versioned_target_read_from_its_dir_is_ready(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        run = self.check()
        self.assert_ready(run)
        local = self.area(run, "local")
        for name in ("pypi", "npm", "crates", "maven-central"):
            with self.subTest(target=name):
                found = [i for i in local if whole_word(name, i.get("item", ""))]
                self.assertTrue(found, f"§S5: a local item for {name}'s version; got {local!r}")
                self.assertEqual({i["state"] for i in found}, {"ready"}, found)

    def test_an_unreadable_version_is_missing_with_the_scripts_line(self):
        cases = (
            ("pypi", "pyproject.toml", '[project]\nname = "widget"\n'),
            ("npm:pkg", "pkg/package.json", None),
            ("crates", "Cargo.toml", '[workspace]\nmembers = []\n'),
            ("maven-central", "pom.xml",
             "<project>\n  <parent>\n    <version>1.0.0</version>\n  </parent>\n</project>\n"),
        )
        stacks = {"pypi": ("python",), "npm:pkg": ("bun",), "crates": ("rust",),
                  "maven-central": ("java",)}
        for target, rel, broken in cases:
            with self.subTest(target=target):
                self.make_project(stacks[target], (target,))
                if broken is None:
                    (self.project / rel).unlink()
                else:
                    self.write(rel, broken)
                name, directory = workflows.parse_target(target)
                line = self.script_line(f"{name}:{directory}")
                run = self.check()
                if broken is None:
                    # MIGRATED at CR-MDB-127 (§S2): with package.json absent its repository
                    # field is absent too, so the npm repository item is missing beside the
                    # version (was: assert_only_missing — the version item alone).
                    self.assert_ran(run, 1)
                    missing = self.in_state(run, "missing")
                    self.assertEqual(run.axi.get("missing"), 2,
                                     f"§S5: the version and the repository; got {missing!r}")
                    repository = self.repository_items(run)
                    self.assertEqual([i["state"] for i in repository], ["missing"],
                                     f"CR-MDB-127 §S2: got {repository!r}")
                    item = next((i for i in missing if i not in repository), {})
                else:
                    item = self.assert_only_missing(run)
                self.assertIn(line, item["detail"], f"§S5: the script's line; got {item!r}")
                self.assertEqual(item["area"], "local")

    # CR-MDB-084 §S6.4: an arduino version source, reported like every versioned target through
    # the project's rendered stamp_version.py read.
    ARDUINO_TARGET = "arduino:fw/v.h:FW_VERSION"
    ARDUINO_HEADER = f'#pragma once\n#define FW_VERSION "{VERSION}" // the firmware version\n'

    def test_an_arduino_version_source_is_ready_with_its_version(self):
        self.make_project(("arduino",), (self.ARDUINO_TARGET,))
        self.write("fw/v.h", self.ARDUINO_HEADER)
        run = self.check()
        self.assert_ready(run)
        found = [i for i in self.area(run, "local")
                 if i.get("item") == f"version {self.ARDUINO_TARGET}"]
        self.assertEqual(len(found), 1, f"§S6.4: one version item; got {self.items(run)!r}")
        self.assertEqual(found[0]["state"], "ready", found)
        self.assertEqual(found[0]["detail"].split()[0], VERSION, found)

    def test_an_arduino_version_beside_pypi_is_ready(self):
        self.make_project(("python", "arduino"), ("pypi", self.ARDUINO_TARGET))
        self.write("fw/v.h", self.ARDUINO_HEADER)
        run = self.check()
        self.assert_ready(run)
        items = {i.get("item"): i for i in self.area(run, "local")}
        for target in ("pypi:.", self.ARDUINO_TARGET):
            with self.subTest(target=target):
                item = items.get(f"version {target}", {})
                self.assertEqual((item.get("state"), item.get("detail", "").split()[:1]),
                                 ("ready", [VERSION]), item)

    def test_a_missing_arduino_header_is_missing_with_the_scripts_line(self):
        self.make_project(("arduino",), (self.ARDUINO_TARGET,))
        line = self.script_line(self.ARDUINO_TARGET)
        self.assertIn("fw/v.h", line, "fixture: the script names the header")
        item = self.assert_only_missing(self.check(), f"version {self.ARDUINO_TARGET}")
        self.assertEqual((item["area"], item["detail"]), ("local", line))

class ReleaseCheckPrerequisiteTest(_CheckCase):
    """§S5 — each stack's and target's prerequisite."""

    def test_each_stack_prerequisite_absent_is_missing(self):
        for stack, rel in STACK_PREREQUISITES.items():
            with self.subTest(stack=stack):
                self.make_project((stack,), ())
                target = self.project / rel
                if stack == "python":
                    shutil.rmtree(target.parent)
                else:
                    target.unlink()
                self.assert_only_missing(self.check(), PurePosixPath(rel).name
                                         if stack != "python" else "tests")

    def test_the_build_assets_script_absent_is_missing(self):
        self.make_project(("python",), ("github-assets",))
        (self.project / TARGET_PREREQUISITES["github-assets"]).unlink()
        self.assert_only_missing(self.check(), "build-assets")

    def test_an_executable_prerequisite_present_but_not_executable_is_missing(self):
        for stacks, targets, rel in ((("arduino",), (), ".github/scripts/ci-test"),
                                     (("python",), ("github-assets",),
                                      ".github/scripts/build-assets")):
            with self.subTest(file=rel):
                self.make_project(stacks, targets)
                (self.project / rel).chmod(0o644)
                self.assert_only_missing(self.check(), PurePosixPath(rel).name)

    def test_every_prerequisite_present_is_ready(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        self.assert_ready(self.check())

    def test_an_arduino_project_without_ci_setup_is_ready_and_no_item_names_it(self):
        # CR-MDB-114 §S4: ci-setup is optional, so it is no prerequisite; release-check is
        # unchanged and never reports it.
        self.make_project(("arduino",), ())
        self.assertFalse((self.project / ".github" / "scripts" / "ci-setup").exists(),
                         "fixture: no ci-setup")
        run = self.check()
        self.assert_ready(run)
        self.assertEqual([item for item in self.items(run) if "ci-setup" in self.text(item)], [])

class ReleaseCheckNoTestJobTest(_CheckCase):
    """§S5 — a target no test job builds is missing."""

    def test_crates_without_the_rust_stack_is_missing(self):
        self.make_project(("python",), ("crates",))
        item = self.assert_only_missing(self.check(), "crates", "rust")
        self.assertEqual(item["area"], "local")

    def test_maven_central_without_java_or_quarkus_is_missing(self):
        self.make_project(("python",), ("maven-central",))
        item = self.assert_only_missing(self.check(), "maven-central")
        self.assertTrue("java" in item["detail"] or "quarkus" in item["detail"],
                        f"§S5: the detail names the stacks that build it; got {item!r}")

    def test_each_target_beside_a_stack_that_builds_it_is_ready(self):
        for stacks, targets in ((("rust",), ("crates",)), (("quarkus",), ("maven-central",)),
                                (("java",), ("maven-central",))):
            with self.subTest(stacks=stacks):
                self.make_project(stacks, targets)
                self.assert_ready(self.check())

class ReleaseCheckChangelogTest(_CheckCase):
    """§S5 — ``CHANGELOG.md``: missing when absent; no ``[Unreleased]`` is a note."""

    def test_an_absent_changelog_is_missing(self):
        self.make_project(changelog=None)
        item = self.assert_only_missing(self.check(), "CHANGELOG.md")
        self.assertEqual(item["area"], "local")

    def test_a_changelog_without_unreleased_is_ready_with_a_note(self):
        self.make_project(changelog=CHANGELOG_NO_UNRELEASED)
        run = self.check()
        self.assert_ready(run)
        found = [i for i in self.area(run, "local") if "CHANGELOG.md" in i.get("item", "")]
        self.assertEqual([i["state"] for i in found], ["ready"], f"§S5: got {found!r}")
        self.assertIn("Unreleased", found[0]["detail"], "§S5: the note names [Unreleased]")

    def test_a_changelog_with_unreleased_is_ready(self):
        self.make_project()
        run = self.check()
        self.assert_ready(run)
        found = [i for i in self.area(run, "local") if "CHANGELOG.md" in i.get("item", "")]
        self.assertEqual([i["state"] for i in found], ["ready"], f"§S5: got {found!r}")

# ------------------------------------------------------------------ the GitHub items ----

class ReleaseCheckOriginTest(_CheckCase):
    """§S5 — the repository from ``git remote get-url origin``."""

    def test_each_github_url_form_names_the_repository(self):
        for origin in GITHUB_ORIGINS:
            with self.subTest(origin=origin):
                self.make_project(origin=origin)
                run = self.check()
                self.assert_ready(run)
                paths = [argv[-1] for argv in run.gh]
                self.assertIn(f"{REPOS}/environments", paths, f"§S5: got {run.gh!r}")
                self.assertIn(f"{REPOS}/actions/secrets", paths, f"§S5: got {run.gh!r}")
                self.assertEqual([p for p in paths if not p.startswith(REPOS + "/")], [],
                                 "§S5: every path names acme/widget, without `.git`")
                self.assertEqual([i for i in self.area(run, "github")
                                  if i["state"] == "unknown"], [],
                                 "§S5: a parsed origin with gh answering leaves none unknown")

    def assert_every_github_item_unknown(self, run: Run) -> None:
        self.assert_ready(run)
        github = self.area(run, "github")
        self.assertTrue(self.named(run, "github", "RELEASE_PAT"),
                        f"§S5: the GitHub items are still listed; got {github!r}")
        self.assertTrue(self.named(run, "github", "pypi"), f"§S5: got {github!r}")
        self.assertEqual({i["state"] for i in github}, {"unknown"},
                         f"§S5: every GitHub item unknown; got {github!r}")
        self.assertEqual(run.gh, [], "§S5: with no repository, gh is not run")

    def test_another_host_makes_every_github_item_unknown(self):
        for origin in OTHER_HOST_ORIGINS:
            with self.subTest(origin=origin):
                self.make_project(origin=origin)
                self.assert_every_github_item_unknown(self.check())

    def test_no_remote_makes_every_github_item_unknown(self):
        self.make_project(origin=None)
        self.assert_every_github_item_unknown(self.check())

    # ---------------------------------------------- CR-MDB-104 §S3: an SSH host alias ----

    def assert_github_read(self, run: Run) -> None:
        """GitHub read for ``acme/widget``, exactly as for a plain GitHub origin (§S3.4)."""
        self.assert_ready(run)
        paths = [argv[-1] for argv in run.gh]
        self.assertIn(f"{REPOS}/environments", paths, f"§S3: got {run.gh!r}")
        self.assertIn(f"{REPOS}/actions/secrets", paths, f"§S3: got {run.gh!r}")
        self.assertEqual([p for p in paths if not p.startswith(REPOS + "/")], [],
                         "§S3: every path names (acme, widget), without `.git` or the port")
        self.assertEqual([i for i in self.area(run, "github") if i["state"] != "ready"], [],
                         "§S3: a resolved alias with gh answering leaves every GitHub item ready")

    def assert_unknown_naming(self, run: Run, *needles: str) -> None:
        """Every GitHub item ``unknown``, gh never run, each detail naming every needle (§S3.3)."""
        self.assert_every_github_item_unknown(run)
        for item in self.area(run, "github"):
            for needle in needles:
                self.assertIn(needle, item["detail"],
                              f"§S3.3: the reason names {needle!r}; got {item!r}")

    def test_an_alias_resolving_to_github_com_reads_github_for_the_repository(self):
        cases = ([(origin, "github.com") for origin in ALIAS_ORIGINS]
                 + [(ALIAS_ORIGINS[0], "GitHub.com"), (ALIAS_ORIGINS[1], "GITHUB.COM")])
        for origin, hostname in cases:
            with self.subTest(origin=origin, hostname=hostname):
                self.install_ssh(hostname)
                self.make_project(origin=origin)
                run = self.check()
                self.assertEqual(run.ssh, [["-G", "--", ALIAS]],
                                 "§S3.2: `ssh -G -- <host>`, once")
                self.assert_github_read(run)

    def test_an_alias_resolving_elsewhere_names_the_host_and_what_it_resolved_to(self):
        self.install_ssh("gitlab.com")
        self.make_project(origin=ALIAS_ORIGINS[0])
        run = self.check()
        self.assertEqual(run.ssh, [["-G", "--", ALIAS]], "§S3.2: `ssh -G -- <host>`, once")
        self.assert_unknown_naming(run, ALIAS, "gitlab.com")

    def test_a_well_known_ssh_host_still_goes_through_ssh_g(self):
        self.install_ssh("gitlab.com")
        self.make_project(origin="git@gitlab.com:acme/widget.git")
        run = self.check()
        self.assertEqual(run.ssh, [["-G", "--", "gitlab.com"]],
                         "§S3.2: no host list; every SSH host but github.com goes through ssh -G")
        self.assert_unknown_naming(run, "gitlab.com")

    def test_an_ssh_that_fails_or_prints_no_hostname_names_the_host(self):
        for answer_with in (SSH_FAILS, SSH_NO_HOSTNAME):
            with self.subTest(ssh=answer_with):
                self.install_ssh(answer_with)
                self.make_project(origin=ALIAS_ORIGINS[0])
                run = self.check()
                self.assertEqual(run.ssh, [["-G", "--", ALIAS]],
                                 "§S3.2: `ssh -G -- <host>`, once")
                self.assert_unknown_naming(run, ALIAS)

    def test_no_ssh_on_path_names_the_host_and_that_ssh_is_absent(self):
        self.make_project(origin=ALIAS_ORIGINS[0])
        self.assertFalse((self.bin / "ssh").exists(), "sandbox: ssh is absent by default")
        self.assert_unknown_naming(self.check(), ALIAS, "ssh is not on PATH")

    def test_a_host_starting_with_a_dash_never_reaches_ssh(self):
        for origin in DASH_HOST_ORIGINS:
            with self.subTest(origin=origin):
                # Were it run, this ssh would resolve the host to github.com and GitHub be read.
                self.install_ssh("github.com")
                self.make_project(origin=None)
                self.set_origin_raw(origin)
                run = self.check()
                self.assertEqual(run.ssh, [], "§S3.1: a host starting with `-` is not parsed")
                self.assertEqual([c for c in run.calls if Path(c[0]).name == "ssh"], [],
                                 "§S3.1: ssh is never started")
                self.assert_every_github_item_unknown(run)

    def test_github_com_itself_and_an_https_origin_never_run_ssh(self):
        for origin in (*GITHUB_ORIGINS, "https://gitlab.com/acme/widget.git"):
            with self.subTest(origin=origin):
                # Were it run and honoured, this ssh would take GitHub away.
                self.install_ssh("gitlab.com")
                self.make_project(origin=origin)
                run = self.check()
                self.assertEqual(run.ssh, [], "§S3.1-2: github.com and https never reach ssh")
                if "github.com" in origin:
                    self.assert_github_read(run)
                else:
                    self.assert_every_github_item_unknown(run)

class ReleaseCheckGhTest(_CheckCase):
    """§S5 — ``gh api --method GET --paginate <path>``; each failure ``unknown`` with its error."""

    def test_gh_is_run_as_api_get_paginate_on_the_three_paths_only(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        run = self.check()
        self.assert_ready(run)
        allowed = {f"{REPOS}/environments", f"{REPOS}/actions/secrets",
                   *(f"{REPOS}/environments/{e}/deployment-branch-policies"
                     for e in ALL_ENVIRONMENTS)}
        for argv in run.gh:
            self.assertEqual(argv[:4], ["api", "--method", "GET", "--paginate"],
                             f"§S5: the argv is `gh api --method GET --paginate <path>`; {argv!r}")
            self.assertEqual(len(argv), 5, f"§S5: one path and nothing else; {argv!r}")
            self.assertIn(argv[4], allowed, "§S5: the three endpoints only")
        paths = [argv[-1] for argv in run.gh]
        self.assertEqual(paths.count(f"{REPOS}/environments"), 1, paths)
        self.assertEqual(paths.count(f"{REPOS}/actions/secrets"), 1, paths)
        self.assertEqual(len(paths), len(set(paths)), f"§S5: each path asked once; {paths!r}")

    def env_and_secret_items(self, run: Run) -> tuple[list, list]:
        environments = [i for e in ("pypi", "testpypi") for i in self.named(run, "github", e)]
        return environments, self.named(run, "github", "RELEASE_PAT")

    def test_no_gh_makes_every_item_it_covers_unknown(self):
        self.make_project()
        run = self.check(gh=False)
        self.assert_ready(run)
        environments, secrets = self.env_and_secret_items(run)
        self.assertTrue(environments and secrets, f"§S5: got {self.items(run)!r}")
        for item in environments + secrets:
            self.assertEqual(item["state"], "unknown", f"§S5: no gh; got {item!r}")
            self.assertIn("gh", item["detail"], f"§S5: the detail says why; got {item!r}")

    def test_gh_exit_1_makes_every_item_it_covers_unknown_with_the_error(self):
        self.make_project()
        self.set_github({"*": UNAUTHENTICATED})
        run = self.check()
        self.assert_ready(run)
        environments, secrets = self.env_and_secret_items(run)
        self.assertTrue(environments and secrets, f"§S5: got {self.items(run)!r}")
        for item in environments + secrets:
            self.assertEqual(item["state"], "unknown", f"§S5: gh exit 1; got {item!r}")
            self.assertIn("gh auth login", item["detail"], f"§S5: the error; got {item!r}")

    def test_a_403_on_the_secrets_list_makes_only_the_secret_items_unknown(self):
        self.make_project()
        answers = github_answers()
        answers[f"{REPOS}/actions/secrets"] = FORBIDDEN
        self.set_github(answers)
        run = self.check()
        self.assert_ready(run)
        environments, secrets = self.env_and_secret_items(run)
        self.assertTrue(secrets, f"§S5: got {self.items(run)!r}")
        for item in secrets:
            self.assertEqual(item["state"], "unknown", f"§S5: a 403; got {item!r}")
            self.assertIn("HTTP 403", item["detail"], f"§S5: the error; got {item!r}")
        self.assertEqual({i["state"] for i in environments}, {"ready"},
                         f"§S5: the environments are still read; got {environments!r}")

    def test_unparseable_output_makes_the_items_it_covers_unknown(self):
        self.make_project()
        answers = github_answers()
        answers[f"{REPOS}/environments"] = UNPARSEABLE
        self.set_github(answers)
        run = self.check()
        self.assert_ready(run)
        environments, secrets = self.env_and_secret_items(run)
        self.assertTrue(environments, f"§S5: got {self.items(run)!r}")
        for item in environments:
            self.assertEqual(item["state"], "unknown", f"§S5: unparseable; got {item!r}")
            self.assertTrue(item["detail"].strip(), f"§S5: the error; got {item!r}")
        self.assertEqual({i["state"] for i in secrets}, {"ready"},
                         f"§S5: the secrets are still read; got {secrets!r}")

def two_pages(reply: dict, key: str, at: int, second: dict | None = None) -> dict:
    """VERIFY F2: ``reply`` (a one-page answer listing ``key``) as ``gh api --paginate`` prints
    two pages, two JSON documents one after the other: the entries before ``at``, then the rest
    (or ``second``, a document of another shape)."""
    page = json.loads(reply["stdout"])
    first = dict(page, **{key: page[key][:at]})
    last = second if second is not None else dict(page, **{key: page[key][at:]})
    return answer(json.dumps(first) + "\n" + json.dumps(last))

#: VERIFY F2 — a second page of another shape.
OTHER_SHAPE = {"x": 1}

class ReleaseCheckPaginatedTest(_CheckCase):
    """§S5 (VERIFY F2) — ``gh api --paginate`` prints one JSON document per page: every page
    is read; a page of another shape makes the items it covers ``unknown``, saying unparseable."""

    def run_paged(self, path: str, key: str, second: dict | None = None) -> Run:
        self.make_project(FULL_STACKS, FULL_TARGETS)
        answers = github_answers()
        answers[path] = two_pages(answers[path], key, 2, second)
        self.set_github(answers)
        return self.check()

    def by_name(self, run: Run, names) -> dict:
        """Each of ``names``' one GitHub item."""
        found = {name: self.named(run, "github", name) for name in names}
        for name, items in found.items():
            self.assertEqual(len(items), 1, f"§S5: one item for {name}; got {self.items(run)!r}")
        return {name: items[0] for name, items in found.items()}

    def assert_states(self, items: dict, state: str, detail: str | None = None) -> None:
        for name, item in items.items():
            self.assertEqual(item["state"], state, f"{name}: got {item!r}")
            if detail is not None:
                self.assertIn(detail, item["detail"], f"{name}: got {item!r}")

    def test_secrets_split_across_two_pages_are_every_one_ready(self):
        run = self.run_paged(f"{REPOS}/actions/secrets", "secrets")
        self.assert_ready(run)
        self.assert_states(self.by_name(run, ALL_SECRETS), "ready")

    def test_a_second_secrets_page_of_another_shape_makes_the_secrets_unknown(self):
        run = self.run_paged(f"{REPOS}/actions/secrets", "secrets", OTHER_SHAPE)
        self.assert_ready(run)
        self.assert_states(self.by_name(run, ALL_SECRETS), "unknown", "unparseable")
        self.assert_states(self.by_name(run, ALL_ENVIRONMENTS), "ready")

    def test_environments_split_across_two_pages_are_every_one_ready(self):
        run = self.run_paged(f"{REPOS}/environments", "environments")
        self.assert_ready(run)
        self.assert_states(self.by_name(run, ALL_ENVIRONMENTS), "ready")

    def test_a_second_environments_page_of_another_shape_makes_the_environments_unknown(self):
        run = self.run_paged(f"{REPOS}/environments", "environments", OTHER_SHAPE)
        self.assert_ready(run)
        self.assert_states(self.by_name(run, ALL_ENVIRONMENTS), "unknown", "unparseable")
        self.assert_states(self.by_name(run, ALL_SECRETS), "ready")

class ReleaseCheckEnvironmentPolicyTest(_CheckCase):
    """§S5 — each target's environment and its deployment-branch policy."""

    def run_with(self, policies: dict, stacks=("python",), targets=("pypi",)) -> Run:
        self.make_project(stacks, targets)
        self.set_github(github_answers(policies))
        return self.check()

    def assert_environment(self, run: Run, name: str, state: str) -> list:
        found = self.named(run, "github", name)
        self.assertTrue(found, f"§S5: an item for the {name} environment; got {self.items(run)!r}")
        states = {i["state"] for i in found}
        if state == "ready":
            self.assert_ready(run)
            self.assertEqual(states, {"ready"}, f"§S5: {name} ready; got {found!r}")
        else:
            self.assert_ran(run, 1)
            self.assertIn("missing", states, f"§S5: {name} missing; got {found!r}")
            others = [i for i in self.in_state(run, "missing") if i not in found]
            self.assertEqual(others, [], "§S5: nothing else is missing")
        return found

    def test_each_targets_environment_absent_is_missing(self):
        for stacks, target, environment in (
                (("python",), "pypi", "pypi"), (("python",), "pypi", "testpypi"),
                (("bun",), "npm", "npm"), (("rust",), "crates", "crates"),
                (("java",), "maven-central", "maven-central")):
            with self.subTest(environment=environment):
                run = self.run_with({environment: ABSENT}, stacks, (target,))
                self.assert_environment(run, environment, "missing")

    def test_a_publish_environment_with_a_null_policy_is_ready(self):
        self.assert_environment(self.run_with({"pypi": NULL}), "pypi", "ready")

    def test_a_publish_environment_limited_to_protected_branches_is_missing(self):
        self.assert_environment(self.run_with({"pypi": PROTECTED}), "pypi", "missing")

    def test_a_publish_environment_with_a_tag_policy_is_ready_with_its_patterns(self):
        found = self.assert_environment(
            self.run_with({"pypi": [tag(TAG_PATTERN), tag("v*")]}), "pypi", "ready")
        details = " ".join(i["detail"] for i in found)
        for pattern in (TAG_PATTERN, "v*"):
            self.assertIn(pattern, details, f"§S5: the patterns in the detail; got {found!r}")

    def test_a_publish_environment_with_branch_policies_only_is_missing(self):
        run = self.run_with({"pypi": [branch("main")]})
        self.assert_environment(run, "pypi", "missing")

    def test_each_publish_environment_reads_the_policy_semantics(self):
        for stacks, target in ((("bun",), "npm"), (("rust",), "crates"),
                               (("java",), "maven-central")):
            with self.subTest(target=target):
                self.assert_environment(self.run_with({target: PROTECTED}, stacks, (target,)),
                                        target, "missing")
                self.assert_environment(self.run_with({target: [tag(TAG_PATTERN)]}, stacks,
                                                      (target,)), target, "ready")

    def test_testpypi_admitting_release_and_hotfix_branches_is_ready(self):
        for shape in (NULL, [branch("release/**"), branch("hotfix/**")]):
            with self.subTest(shape=shape):
                self.assert_environment(self.run_with({"testpypi": shape}), "testpypi", "ready")

    def test_testpypi_not_admitting_both_branch_patterns_is_missing(self):
        for shape in (PROTECTED, [branch("release/**")], [branch("hotfix/**")],
                      [tag(TAG_PATTERN)]):
            with self.subTest(shape=shape):
                self.assert_environment(self.run_with({"testpypi": shape}), "testpypi",
                                        "missing")

class ReleaseCheckSecretsTest(_CheckCase):
    """§S5 — each repository secret the rendered jobs name."""

    def test_each_secret_the_rendered_jobs_name_absent_is_missing_or_unknown(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        release_yml = (self.project / workflows.RELEASE_YML).read_text(encoding="utf-8")
        named = secrets_named(release_yml)
        self.assertEqual(named, sorted(ALL_SECRETS), "fixture: the secrets the jobs name")
        for secret in named:
            with self.subTest(secret=secret):
                self.set_github(github_answers(secrets=[s for s in ALL_SECRETS if s != secret]))
                run = self.check()
                found = self.named(run, "github", secret)
                self.assertTrue(found, f"§S5: an item for {secret}; got {self.items(run)!r}")
                if secret in FIRST_PUBLISH_TOKENS:
                    self.assert_ready(run)
                    self.assertEqual({i["state"] for i in found}, {"unknown"},
                                     f"§S5: {secret} absent is unknown; got {found!r}")
                else:
                    self.assertEqual([i["state"] for i in found], ["missing"],
                                     f"§S5: {secret} absent is missing; got {found!r}")
                    self.assert_only_missing(run, secret)

    def test_each_secret_present_is_ready(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        run = self.check()
        self.assert_ready(run)
        for secret in ALL_SECRETS:
            with self.subTest(secret=secret):
                found = self.named(run, "github", secret)
                self.assertEqual([i["state"] for i in found], ["ready"], f"§S5: got {found!r}")

    def test_release_pat_is_checked_for_every_target_set(self):
        self.make_project(("python",), ("github-assets",))
        self.set_github(github_answers(secrets=["NPM_TOKEN"]))
        self.assert_only_missing(self.check(), "RELEASE_PAT")

    def test_a_secret_no_rendered_job_names_is_not_listed(self):
        self.make_project()
        run = self.check()
        self.assert_ready(run)
        for secret in ("NPM_TOKEN", "CARGO_REGISTRY_TOKEN", "MAVEN_CENTRAL_USERNAME"):
            self.assertEqual(self.named(run, "github", secret), [],
                             f"§S5: a pypi-only workflow names no {secret}")

    def test_the_detail_says_organisation_and_environment_secrets_are_not_read(self):
        self.make_project()
        run = self.check()
        details = " ".join(i["detail"] for i in self.area(run, "github"))
        self.assertRegex(details, r"(?i)organi[sz]ation",
                         "§S5: the detail says organisation secrets are not read")
        self.assertRegex(details, r"(?i)environment secret",
                         "§S5: the detail says environment secrets are not read")
        self.assertEqual([a for a in run.gh if "orgs/" in a[-1] or a[-1].endswith("/secrets")
                          and a[-1] != f"{REPOS}/actions/secrets"], [],
                         "§S5: no organisation or environment secret is read")

class ReleaseCheckRegistryTest(_CheckCase):
    """§S5 — each target's publisher is ``unknown``, its detail naming the fields to check."""

    def test_each_targets_publisher_is_unknown_naming_the_fields(self):
        self.make_project(FULL_STACKS, FULL_TARGETS)
        run = self.check()
        self.assert_ready(run)
        registry = self.area(run, "registry")
        self.assertTrue(registry, "§S5: a registry checklist")
        self.assertEqual({i["state"] for i in registry}, {"unknown"},
                         f"§S5: every registry item unknown; got {registry!r}")
        expected = {"pypi": ("release.yml", "testpypi"), "npm": ("release.yml",),
                    "crates": ("release.yml",), "maven-central": ("namespace",)}
        keyword = {"pypi": "pypi", "npm": "npm", "crates": "crates", "maven-central": "central"}
        for target, fields in expected.items():
            with self.subTest(target=target):
                found = [i for i in registry if keyword[target] in self.text(i).lower()]
                self.assertTrue(found, f"§S5: {target}'s publisher listed; got {registry!r}")
                text = " ".join(self.text(i) for i in found).lower()
                for field in fields:
                    self.assertIn(field, text, f"§S5: {target}'s detail names {field!r}")
        self.assertEqual([i for i in registry if "github-assets" in self.text(i)], [],
                         "§S5: github-assets has no registry publisher")

    def test_no_registry_target_lists_no_publisher(self):
        self.make_project(("python",), ("github-assets",))
        run = self.check()
        self.assert_ready(run)
        self.assertEqual(self.area(run, "registry"), [], "§S5: github-assets has no registry")

# ------------------------------------------------- CR-MDB-104 §S4.3: the npm state ----

#: What the trusted publisher's detail names in every npm state (§S4.3): the two-day window
#: before the release's publish, the direct-publish tick ("publish directly with `npm publish`")
#: and the two-factor end state.
PUBLISHER_EVERY_STATE = ("two days", "npm publish", "two-factor")
#: What it adds for a package not yet published: npm takes a trusted publisher only for a
#: published package.
PUBLISHER_NOT_YET_PUBLISHED = "published package"
#: The npm state named in an unreadable secrets list's ``NPM_TOKEN`` detail.
NOT_YET_PUBLISHED = "not yet published"
#: A sentinel mode of :meth:`ReleaseCheckNpmStateTest.npm_project`: ``npm`` times out.
NPM_TIMES_OUT = "times-out"
#: Each cannot-tell cause (§S4.3) as ``(label, npm mode, package.json change, what the detail
#: names)``: the npm call failing (its error), printing nothing (the call), absent, timing out;
#: ``package.json`` without a ``name``, missing, or naming a package that starts with ``-``, a
#: name npm would read as an option (npm then never runs).
CANNOT_TELL = (
    ("failing", NPM_FAILS, None, ("ENOTFOUND",)),
    ("empty", NPM_EMPTY, None, ("npm view",)),
    ("absent", None, None, ("not on PATH",)),
    ("timeout", NPM_TIMES_OUT, None, ("timed out",)),
    ("no name", NPM_PUBLISHED, "no-name", ("package.json",)),
    ("no package.json", NPM_PUBLISHED, "missing", ("package.json",)),
    ("dash name", NPM_PUBLISHED, "dash-name", ("package.json", "not passed to npm")),
)


class ReleaseCheckNpmStateTest(_CheckCase):
    """CR-MDB-104 §S4.3 — ``secret NPM_TOKEN`` and ``npm trusted publisher`` follow the npm state
    ``npm view <name> version`` reports through the stub ``npm`` (not yet published, published,
    cannot tell) and whether the secrets list can be read."""

    TOKEN_ITEM = "secret NPM_TOKEN"
    PUBLISHER_ITEM = "npm trusted publisher"

    def npm_project(self, npm: str | None, *, token: bool, target: str = "npm:pkg",
                origin: str | None = GITHUB_ORIGINS[1], package: str | None = None) -> None:
        """A python project releasing ``target`` (its ``package.json`` naming ``widget``), the
        stub ``npm`` in mode ``npm`` (``None``: absent; :data:`NPM_TIMES_OUT`: a published stub
        whose start times out) and the secrets list holding ``NPM_TOKEN`` when ``token``.
        ``package``: ``"no-name"`` drops the name, ``"missing"`` the file, ``"dash-name"`` names
        the package ``-x``."""
        self.make_project(targets=(target,), origin=origin)
        self.npm_times_out = npm == NPM_TIMES_OUT
        self.set_npm(NPM_PUBLISHED if npm == NPM_TIMES_OUT else npm)
        self.set_github(github_answers(
            secrets=("RELEASE_PAT", "NPM_TOKEN") if token else ("RELEASE_PAT",)))
        directory = workflows.parse_target(target)[1]
        manifest = self.project / directory / "package.json"
        # MIGRATED at CR-MDB-127 (§S2): each rewritten manifest keeps the matching repository,
        # so only the cause under test changes (was: no repository field).
        repository = '  "repository": "https://github.com/acme/widget"\n'
        if package == "no-name":
            manifest.write_text(f'{{\n  "version": "{VERSION}",\n{repository}}}\n',
                                encoding="utf-8")
        elif package == "missing":
            manifest.unlink()
        elif package == "dash-name":
            manifest.write_text(
                f'{{\n  "name": "-x",\n  "version": "{VERSION}",\n{repository}}}\n',
                encoding="utf-8")

    def one(self, run: Run, area: str, name: str) -> dict:
        found = [i for i in self.area(run, area) if i.get("item") == name]
        self.assertEqual(len(found), 1,
                         f"§S4.3: exactly one {name!r} item; got {self.items(run)!r}")
        return found[0]

    def token(self, run: Run) -> dict:
        return self.one(run, "github", self.TOKEN_ITEM)

    def publisher(self, run: Run) -> dict:
        return self.one(run, "registry", self.PUBLISHER_ITEM)

    def assert_item(self, item: dict, state: str, *needles: str) -> None:
        self.assertEqual(item["state"], state, f"§S4.3: {item['item']} is {state}; got {item!r}")
        for needle in needles:
            self.assertIn(needle, item["detail"],
                          f"§S4.3: the detail names {needle!r}; got {item!r}")

    # ------------------------------------------------- the secrets list readable ----

    def test_not_yet_published_the_token_is_ready_and_without_it_missing_exit_1(self):
        for target in ("npm:pkg", "npm"):
            with self.subTest(target=target, token=True):
                self.npm_project(NPM_NOT_FOUND, token=True, target=target)
                run = self.check()
                self.assert_ready(run)
                self.assert_item(self.token(run), "ready")
            with self.subTest(target=target, token=False):
                self.npm_project(NPM_NOT_FOUND, token=False, target=target)
                run = self.check()
                missing = self.assert_only_missing(run, "NPM_TOKEN")
                self.assertEqual(missing, self.token(run), "§S4.3: the token is what is missing")
                self.assert_item(missing, "missing", "first publish")

    def test_an_older_npms_err_e404_is_not_yet_published_too(self):
        """Older npm prefixes its stderr ``npm ERR!``; its ``code E404`` reads as not yet
        published, the token ready with it and missing without it."""
        self.npm_project(NPM_NOT_FOUND_OLDER, token=True)
        run = self.check()
        self.assert_ready(run)
        self.assert_item(self.token(run), "ready")
        self.assert_item(self.publisher(run), "unknown", PUBLISHER_NOT_YET_PUBLISHED)
        self.npm_project(NPM_NOT_FOUND_OLDER, token=False)
        missing = self.assert_only_missing(self.check(), "NPM_TOKEN")
        self.assert_item(missing, "missing", "first publish")

    def test_published_without_the_token_is_ready_and_with_it_ready_with_a_revoke_note(self):
        self.npm_project(NPM_PUBLISHED, token=False)
        run = self.check()
        self.assert_ready(run)
        absent = self.token(run)
        self.assert_item(absent, "ready", "trusted publisher")
        self.assertNotIn("revoke", absent["detail"], "§S4.3: no token to revoke")
        self.npm_project(NPM_PUBLISHED, token=True)
        run = self.check()
        self.assert_ready(run)
        self.assert_item(self.token(run), "ready", "revoke", "delete")

    def test_when_the_npm_state_cannot_be_told_the_token_item_is_todays_naming_why(self):
        for label, npm, package, why in CANNOT_TELL:
            with self.subTest(cause=label, token=True):
                self.npm_project(npm, token=True, package=package)
                run = self.check()
                self.assert_item(self.token(run), "ready")
                if package != "missing":
                    self.assert_ready(run)
            with self.subTest(cause=label, token=False):
                self.npm_project(npm, token=False, package=package)
                run = self.check()
                self.assert_item(self.token(run), "unknown", "first publish", *why)
                if package != "missing":
                    self.assert_ready(run)
                if package is not None:
                    self.assertEqual(run.npm, [], "§S4.3: with no name, npm is not run")

    # ----------------------------------------------- the secrets list unreadable ----

    def test_an_unreadable_secrets_list_leaves_the_token_unknown_with_the_npm_state(self):
        states = ((NPM_NOT_FOUND, (NOT_YET_PUBLISHED,)), (NPM_PUBLISHED, ("published",)),
                  (NPM_FAILS, ("ENOTFOUND",)))
        ways = (("no gh", None, ("gh",)), ("gh failing", UNAUTHENTICATED, ("gh auth login",)),
                ("no repository", "other-host", ()))
        for way, gh_answer, reason in ways:
            for npm, state in states:
                with self.subTest(way=way, npm=npm):
                    self.npm_project(npm, token=False, origin=(
                        OTHER_HOST_ORIGINS[0] if gh_answer == "other-host" else GITHUB_ORIGINS[1]))
                    if isinstance(gh_answer, dict):
                        self.set_github({"*": gh_answer})
                    run = self.check(gh=way != "no gh")
                    self.assert_ready(run)
                    item = self.token(run)
                    self.assert_item(item, "unknown", *reason, *state)
                    if npm == NPM_PUBLISHED:
                        self.assertNotIn(NOT_YET_PUBLISHED, item["detail"],
                                         "§S4.3: the npm state is published")
                    self.assertEqual(len(run.npm), 1, "§S4.3: npm view runs regardless")

    # ------------------------------------------------------ the trusted publisher ----

    def test_the_trusted_publisher_is_unknown_in_every_state_naming_window_tick_and_two_factor(
            self):
        for npm in (NPM_NOT_FOUND, NPM_PUBLISHED, NPM_FAILS, NPM_EMPTY, None):
            for readable in (True, False):
                with self.subTest(npm=npm, readable=readable):
                    self.npm_project(npm, token=True)
                    if not readable:
                        self.set_github({"*": UNAUTHENTICATED})
                    run = self.check()
                    self.assert_item(self.publisher(run), "unknown", "release.yml",
                                     *PUBLISHER_EVERY_STATE)

    def test_a_not_yet_published_package_takes_a_trusted_publisher_only_once_published(self):
        self.npm_project(NPM_NOT_FOUND, token=True)
        self.assert_item(self.publisher(self.check()), "unknown", PUBLISHER_NOT_YET_PUBLISHED)
        self.npm_project(NPM_PUBLISHED, token=False)
        published = self.publisher(self.check())
        self.assertNotIn(PUBLISHER_NOT_YET_PUBLISHED, published["detail"],
                         f"§S4.3: the addition is for a package not yet published; {published!r}")

    def test_when_the_npm_state_cannot_be_told_the_trusted_publisher_names_why(self):
        for label, npm, package, why in CANNOT_TELL:
            with self.subTest(cause=label):
                self.npm_project(npm, token=True, package=package)
                self.assert_item(self.publisher(self.check()), "unknown",
                                 *PUBLISHER_EVERY_STATE, *why)

    # ----------------------------------------------------------------- the call ----

    def test_npm_view_runs_once_in_the_packages_directory_whatever_the_origin(self):
        for target, name in (("npm:pkg", "widget"), ("npm", "@acme/widget")):
            for origin in (GITHUB_ORIGINS[1], OTHER_HOST_ORIGINS[0], None):
                with self.subTest(target=target, origin=origin):
                    self.npm_project(NPM_PUBLISHED, token=True, target=target, origin=origin)
                    directory = self.project / workflows.parse_target(target)[1]
                    (directory / "package.json").write_text(json.dumps(
                        {"name": name, "version": VERSION}), encoding="utf-8")
                    run = self.check()
                    self.assertEqual([e["argv"] for e in run.npm], [["view", name, "version"]],
                                     "§S4.3: `npm view <name> version`, once")
                    self.assertEqual(Path(run.npm[0]["cwd"]).resolve(), directory.resolve(),
                                     "§S4.3: run in the package's directory")
                    self.assertEqual(run.npm_stdin, [subprocess.DEVNULL],
                                     "§S4.3: started once, stdin closed")
        with self.subTest(target="pypi"):
            self.make_project()
            self.set_npm(NPM_PUBLISHED)
            run = self.check()
            self.assert_ready(run)
            self.assertEqual(run.npm, [], "§S4.3: no npm target, no npm call")

    def test_cargo_registry_token_does_not_follow_the_npm_state(self):
        for npm in (NPM_NOT_FOUND, NPM_PUBLISHED):
            with self.subTest(npm=npm):
                self.make_project(FULL_STACKS, FULL_TARGETS)
                self.set_npm(npm)
                self.set_github(github_answers(
                    secrets=[s for s in ALL_SECRETS if s != "CARGO_REGISTRY_TOKEN"]))
                run = self.check()
                self.assert_ready(run)
                self.assert_item(self.one(run, "github", "secret CARGO_REGISTRY_TOKEN"),
                                 "unknown", "first publish")

# ------------------------------------------- CR-MDB-127 §S2: the npm repository URL ----

#: The repository URL the default origin (``acme/widget`` on GitHub) names.
EXPECTED_REPOSITORY_URL = "https://github.com/acme/widget"
#: §S2 — each way ``package.json`` may name it: with and without ``git+``, with and without ``.git``.
MATCHING_REPOSITORY_URLS = (
    "https://github.com/acme/widget",
    "https://github.com/acme/widget.git",
    "git+https://github.com/acme/widget",
    "git+https://github.com/acme/widget.git",
)
#: §S2 — a repository URL that is not the origin's: another repository, another owner, and the
#: empty URL 1.0.0's publish was refused for.
OTHER_REPOSITORY_URLS = (
    "https://github.com/acme/gadget",
    "git+https://github.com/someone/widget.git",
    "",
)
#: A ``package.json`` without a ``repository`` key.
NO_REPOSITORY = object()


class ReleaseCheckNpmRepositoryTest(_CheckCase):
    """CR-MDB-127 §S2 — for an ``npm:<dir>`` target, ``<dir>/package.json``'s ``repository`` (a
    string or an object's ``url``, a ``git+`` prefix and a ``.git`` suffix ignored) compared with
    the origin's GitHub repository URL: npm provenance refuses a publish whose ``repository.url``
    does not match the repository that built it."""

    def manifest_project(self, repository, *, target: str = "npm:pkg",
                               origin: str | None = GITHUB_ORIGINS[1]) -> None:
        """A python project releasing ``target``, its ``package.json`` naming ``widget`` and
        carrying ``repository`` (:data:`NO_REPOSITORY`: no such key)."""
        self.make_project(targets=(target,), origin=origin)
        manifest: dict = {"name": "widget", "version": VERSION}
        if repository is not NO_REPOSITORY:
            manifest["repository"] = repository
        directory = workflows.parse_target(target)[1]
        self.write(str(PurePosixPath(directory) / "package.json"),
                   json.dumps(manifest, indent=2) + "\n")

    def repository_item(self, run: Run) -> dict:
        found = self.repository_items(run)
        self.assertEqual(len(found), 1,
                         f"CR-MDB-127 §S2: exactly one npm repository item; "
                         f"got {self.items(run)!r}")
        return found[0]

    def assert_missing_naming_url_and_provenance(self, run: Run) -> None:
        """Exit 1, the repository item the one missing item, its detail naming the expected URL
        and npm provenance as the reason."""
        missing = self.assert_only_missing(run, EXPECTED_REPOSITORY_URL)
        self.assertEqual(missing, self.repository_item(run),
                         "CR-MDB-127 §S2: the repository item is what is missing")
        self.assertIn("provenance", missing["detail"].lower(),
                      f"CR-MDB-127 §S2: the reason is npm provenance; got {missing!r}")
        self.assertIn("npm", missing["detail"].lower(), missing)

    # ------------------------------------------------------------------ ready ----

    def test_a_matching_repository_is_ready_as_a_string_or_an_objects_url(self):
        for url in MATCHING_REPOSITORY_URLS:
            for form, repository in (("string", url), ("object", {"type": "git", "url": url})):
                with self.subTest(url=url, form=form):
                    self.manifest_project(repository)
                    run = self.check()
                    self.assert_ready(run)
                    item = self.repository_item(run)
                    self.assertEqual(item["state"], "ready", f"CR-MDB-127 §S2: got {item!r}")

    def test_every_github_origin_form_matches_the_https_repository_url(self):
        for origin in GITHUB_ORIGINS:
            with self.subTest(origin=origin):
                self.manifest_project(EXPECTED_REPOSITORY_URL, origin=origin)
                run = self.check()
                self.assert_ready(run)
                self.assertEqual(self.repository_item(run)["state"], "ready",
                                 "CR-MDB-127 §S2: the origin's repository, whatever its form")

    def test_the_package_json_is_read_from_the_targets_directory(self):
        with self.subTest(target="npm"):
            self.manifest_project(EXPECTED_REPOSITORY_URL, target="npm")
            run = self.check()
            self.assert_ready(run)
            self.assertEqual(self.repository_item(run)["state"], "ready")
        with self.subTest(target="npm:pkg", root_manifest="matching"):
            # A matching package.json outside the target's directory does not count.
            self.manifest_project(NO_REPOSITORY)
            self.write("package.json", json.dumps(
                {"name": "root", "repository": EXPECTED_REPOSITORY_URL}) + "\n")
            self.assert_missing_naming_url_and_provenance(self.check())
        with self.subTest(target="pypi"):
            self.make_project()
            self.assertEqual(self.repository_items(self.check()), [],
                             "CR-MDB-127 §S2: no npm target, no repository item")

    # ---------------------------------------------------------------- missing ----

    def test_an_absent_repository_is_missing_naming_the_expected_url_and_provenance(self):
        for label, repository in (("no repository key", NO_REPOSITORY),
                                  ("an object without a url", {"type": "git"})):
            for target in ("npm:pkg", "npm"):
                with self.subTest(case=label, target=target):
                    self.manifest_project(repository, target=target)
                    self.assert_missing_naming_url_and_provenance(self.check())

    def test_a_different_repository_is_missing_naming_the_expected_url_and_provenance(self):
        for url in OTHER_REPOSITORY_URLS:
            for form, repository in (("string", url), ("object", {"type": "git", "url": url})):
                with self.subTest(url=url, form=form):
                    self.manifest_project(repository)
                    self.assert_missing_naming_url_and_provenance(self.check())

    # ---------------------------------------------------------------- unknown ----

    def test_an_origin_that_is_not_a_github_repository_is_unknown_naming_what_to_check(self):
        for origin in (*OTHER_HOST_ORIGINS, None):
            with self.subTest(origin=origin):
                self.manifest_project(EXPECTED_REPOSITORY_URL, origin=origin)
                run = self.check()
                self.assert_ready(run)
                item = self.repository_item(run)
                self.assertEqual(item["state"], "unknown", f"CR-MDB-127 §S2: got {item!r}")
                for needle in ("package.json", "repository"):
                    self.assertIn(needle, item["detail"],
                                  f"CR-MDB-127 §S2: what to check by hand names {needle!r}; "
                                  f"got {item!r}")

# ------------------------------------------------------------------ read-only ----

class ReleaseCheckReadOnlyTest(_CheckCase):
    """§S5 — it never writes; its only subprocesses are the three."""

    def test_a_ready_project_and_a_failing_one_are_left_byte_for_byte(self):
        for broken in (False, True):
            with self.subTest(broken=broken):
                self.make_project(FULL_STACKS, FULL_TARGETS,
                                  changelog=None if broken else CHANGELOG,
                                  rendered_for=("pypi",) if broken else None)
                if broken:
                    (self.project / ".github/scripts/build-assets").chmod(0o644)
                    self.write("pkg/package.json", "{}\n")
                before = self.tree_state()
                run = self.check()
                self.assert_ran(run, 1 if broken else 0)
                self.assertEqual(self.tree_state(), before, "§S5: it never writes")

    def test_only_git_remote_gh_api_get_and_the_stamp_script_read_are_run(self):
        # CR-MDB-104 §S5.1: an origin on an SSH host alias admits `ssh -G -- <host>`, once; a
        # plain GitHub origin runs no ssh. The npm target admits `npm view <name> version`, once.
        for origin, ssh_expected in ((GITHUB_ORIGINS[1], []),
                                     (ALIAS_ORIGINS[0], [["-G", "--", ALIAS]])):
            with self.subTest(origin=origin):
                self.install_ssh("github.com")
                self.set_npm(NPM_PUBLISHED)
                self.make_project(FULL_STACKS, FULL_TARGETS, origin=origin)
                run = self.check()
                self.assert_ready(run)
                script = (self.project / workflows.STAMP_SCRIPT).resolve()
                git, gh, ssh, npm, python, other = [], [], [], [], [], []
                for argv in run.calls:
                    program = Path(argv[0]).name
                    if program == "git":
                        git.append(argv)
                    elif program == "gh":
                        gh.append(argv)
                    elif program == "ssh":
                        ssh.append(argv)
                    elif program == "npm":
                        npm.append(argv)
                    elif (program.startswith("python") and len(argv) > 2
                          and (self.project / argv[1]).resolve() == script
                          and argv[2] == "read"):
                        python.append(argv)
                    else:
                        other.append(argv)
                self.assertEqual(other, [], "§S5: no other subprocess")
                self.assertEqual([a[1:] for a in git], [["remote", "get-url", "origin"]],
                                 "§S5: `git remote get-url origin`, once")
                self.assertEqual([a[1:] for a in ssh], ssh_expected,
                                 "CR-MDB-104 §S3.2: `ssh -G -- <host>` once for an alias only")
                self.assertEqual(len(ssh), len(run.ssh), "every ssh run reached the stub")
                self.assertEqual([a[1:] for a in npm], [["view", "widget", "version"]],
                                 "CR-MDB-104 §S4.3: `npm view <name> version` once")
                self.assertEqual(len(npm), len(run.npm), "every npm run reached the stub")
                self.assertTrue(gh, "§S5: gh is run")
                for argv in gh:
                    self.assertEqual(argv[1:4], ["api", "--method", "GET"],
                                     f"§S5: GET only; {argv!r}")
                self.assertEqual(len(gh), len(run.gh), "every gh run reached the stub")
                self.assertTrue(python, "§S5: the stamp script reads the versions")
                read = {workflows.parse_target(t) for argv in python for t in argv[3:]}
                self.assertEqual(read, {("pypi", "."), ("npm", "pkg"), ("crates", "."),
                                        ("maven-central", ".")},
                                 "§S5: every versioned target, from its dir")

# ------------------------------------------------------------------ the real entry ----

class ReleaseCheckCliEntryTest(_CheckCase):
    """§S5 — ``python -m modelb_axi release-check`` in a sandbox project."""

    def test_the_module_entry_runs_the_check_from_the_project(self):
        self.make_project(("python", "bun"), ("pypi", "npm:pkg"))
        write_executable(self.bin, "gh", gh_stub_source(self.gh_log, self.gh_fixture))
        env = self.env()
        env["PYTHONPATH"] = str(REPO_ROOT)
        before = self.tree_state()
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--modelb-home", str(self.modelb_home), VERB],
            cwd=str(self.project), env=env, capture_output=True, text=True, timeout=120,
            stdin=subprocess.DEVNULL)
        axi = decode_axi(result.stdout)
        self.assertEqual((result.returncode, axi.get("verb"), axi.get("ok"), axi.get("missing")),
                         (0, VERB, True, 0), f"§S5: stderr={result.stderr!r}; axi={axi!r}")
        logged = [json.loads(line)[-1] for line in
                  self.gh_log.read_text(encoding="utf-8").splitlines()]
        self.assertIn(f"{REPOS}/environments", logged, "§S5: the stub gh answered")
        self.assertEqual({i["state"] for i in axi.get("items", []) if i["area"] == "github"},
                         {"ready"}, "§S5: the GitHub items read through the stub")
        self.assertEqual(self.tree_state(), before, "§S5: it never writes")


if __name__ == "__main__":
    unittest.main()
