"""``modelb-axi init`` renders the project's release workflow and its two scripts (CR-MDB-068 §S5).

Contract: ``docs/changes/CR-MDB-068-release-and-ci-workflow-templates.md`` §S5 and its acceptance
criterion: through the real ``run_init`` in a sandbox (solo, ``multi:2``, ``monorepo:a,b``; no
target and each target; arduino and ``github-assets``), the three files planned and emitted, each
intact under its marker, written after validation; the setup tasks; the ``--force-managed`` help.

Class map:

- ``InitPlansReleaseFilesTest`` — ``scaffold.plan_files`` lists ``.github/workflows/release.yml``,
  ``.github/scripts/stamp_version.py`` and ``.github/scripts/changelog_section.py`` once each, at
  the root only.
- ``InitRendersReleaseFilesTest`` — each shape, each target set, and arduino with
  ``github-assets``: the envelope's ``planned`` and ``emitted`` list the three files once each,
  every file on disk is byte for byte ``workflows.render(<stacks>, <canonical targets>,
  scaffold._workflow_sources(home))``'s text and intact under its first-line marker, and no
  monorepo sub-project gets a copy.
- ``InitPrerendersReleaseFilesTest`` — the files are rendered before the first write: a render
  failure (a part missing from the asset root's ``workflows-src/``) is refused with exit 2 and
  writes nothing, ``--dry-run`` included; an invalid ``--release-targets`` writes nothing.
- ``InitReleaseSetupTasksTest`` — the release setup tasks, per stack and per target, in the
  envelope's ``release_setup`` list and, each as one unchecked ``- [ ] `` line, in the root
  ``AGENTS.md``'s ``## Setup`` section: ``tests/`` (python), ``bun.lock`` (bun), ``Cargo.lock``
  (rust), ``mvnw`` (quarkus, java), an executable ``.github/scripts/ci-test`` (arduino), an
  executable ``.github/scripts/build-assets`` (``github-assets``); ``pypi``: the ``pypi`` and
  ``testpypi`` environments and the trusted publishers; ``npm``: the ``npm`` environment, the
  ``NPM_TOKEN`` secret and the trusted publisher. Nothing else but, at most, one ``RELEASE_PAT``
  task.
- ``InitSettlesVisibilityTest`` — CR-MDB-115 §S1/§S2 (AC2): ``init`` settles ``PROJECT_VISIBILITY``
  from ``--visibility`` (no ``gh``), else ``gh repo view <owner>/<repo> --json visibility`` for a
  GitHub origin (an SSH alias resolved), else ``private`` with a warning naming the reason;
  records it, renders the workflow by it and prints ``  visibility (<source>): <value>`` on
  stderr. Every run's ``PATH`` is ``tests._helpers.gh_sandbox_bin``'s one directory.
- ``InitRecordsTheProductionBranchTest`` -- CR-MDB-123 §S3.1/§S3.2 (AC3): ``init`` records
  ``PRODUCTION_BRANCH`` (git flow's, else ``main`` with no ``master``, else ``master``) in the root
  ``.env``, shows it in the dry run, and renders ``release.yml`` and the git flow task by it.
- ``InitForceManagedHelpTest`` — ``init --force-managed``'s help names the release workflow files
  beside the permission policy.

The envelope field is ``release_setup`` — a list of strings, the release-workflow setup tasks
only (the other Setup tasks stay where they are); each string is a task's text without its
``- [ ] `` prefix. CR-MDB-068 §S5 leaves the field's name open; this module fixes it.

Isolation: every ``init`` runs in process in the sandbox of ``tests.test_project_setup_section``
(``MODELB_HOME``, ``HOME`` and ``PI_CODING_AGENT_DIR`` under a per-test temp dir; the
``install.toml`` asset root ``<home>/no-asset-root-here`` holds nothing, so the workflow sources
resolve to the repository's ``workflows-src/``).

CR-MDB-071 (§S1/§S3/§S4) adds ``crates`` and ``maven-central`` to the target sets, their setup
tasks (attributed by ``CARGO_REGISTRY_TOKEN`` and ``MAVEN_CENTRAL_USERNAME``, in canonical order)
and the wiring case ``test_crates_and_maven_central_render_their_publish_jobs``.

CR-MDB-114 §S4 extends the arduino task: it also names the optional ``.github/scripts/ci-setup`` and
``$GITHUB_ENV`` (:data:`ARDUINO_SETUP_TASK`, asserted exactly on ``init``'s output). MIGRATED at
CR-MDB-114 (VERIFY N1): the task also names ``$GITHUB_PATH``, as §S4 does.

Stdlib only.
"""

import json
import re
import shutil
import subprocess
import unittest

from modelb_axi import agents, scaffold
from tests import test_project_setup_section as _setup
from tests._helpers import (
    DEFAULT_PRODUCTION_BRANCH,
    GH_NOT_FOUND,
    GH_VISIBILITY_ARGV,
    GH_VISIBILITY_CALL,
    GIT_ISOLATION_ENV,
    PRODUCTION_BRANCH_KEY,
    VISIBILITY_DEFAULT_WARNING,
    VISIBILITY_ORIGIN,
    GhFixtureAnswers,
    InitProjectCase,
    gh_answer,
    gh_sandbox_bin,
    gh_visibility_answer,
    git_repo,
    logged_lines,
    on_production_branch,
    repo_git,
    repo_with_branches,
    ssh_stub_source,
    write_executable,
)
from tests.test_release_workflow_verb import cli_subparser
from tests.test_workflow_render import (
    MARKER_PREFIX,
    RELEASE_YML,
    RENDERED_FILES,
    SOURCE,
    render_files,
)

SUBS = ("a", "b")
#: §S5 AC — the three shapes.
SHAPES = (("solo", "standalone"), ("multi:2", "standalone"), ("solo", "monorepo:a,b"))
#: §S5 AC — no target and each target, as given to ``--release-targets``, with the canonical
#: list the workflow renders (CR-MDB-068 §S1).
TARGET_VALUES = (
    (None, []),
    ("", []),
    ("pypi", ["pypi"]),
    ("npm:pkg", ["npm:pkg"]),
    ("github-assets", ["github-assets"]),
    ("github-assets,npm:./pkg/,pypi", ["pypi", "npm:pkg", "github-assets"]),
    # MIGRATED at CR-MDB-071 (§S4): the crates and maven-central targets, alone, in
    # sub-directories and with every other target.
    ("crates", ["crates"]),
    ("maven-central", ["maven-central"]),
    ("maven-central:./b/,crates:a", ["crates:a", "maven-central:b"]),
    ("github-assets,maven-central,crates,npm:pkg,pypi",
     ["pypi", "npm:pkg", "crates", "maven-central", "github-assets"]),
    # MIGRATED at CR-MDB-084 (§S6.2/§S6.3): an arduino version source, alone and beside pypi; it
    # renders and records in canonical form and adds no release setup task (the TARGET_TOKENS
    # loop attributes none to it, so a task for it would be a second unattributed task).
    ("arduino:fw/v.h:FW_VERSION", ["arduino:fw/v.h:FW_VERSION"]),
    ("arduino:./fw//v.h:FW_VERSION,pypi", ["pypi", "arduino:fw/v.h:FW_VERSION"]),
)
#: §S5 — the file each stack's release task names (the attribution key of its task).
STACK_TOKENS = {
    "python": "tests/",
    "bun": "bun.lock",
    "rust": "Cargo.lock",
    "quarkus": "mvnw",
    "java": "mvnw",
    "arduino": ".github/scripts/ci-test",
}
#: §S5 — the token that attributes a task to each target, then what that task must name: its
#: environment(s), secret and publisher, or its executable script.
# MIGRATED at CR-MDB-071 (§S4): crates and maven-central join, each attributed by a secret
# only its task names, and each needing the header's items as its task.
TARGET_TOKENS = {"pypi": "testpypi", "npm": "NPM_TOKEN", "crates": "CARGO_REGISTRY_TOKEN",
                 "maven-central": "MAVEN_CENTRAL_USERNAME", "github-assets": "build-assets"}
# MIGRATED at CR-MDB-104 (§S5.3): TARGET_NEEDS["npm"] is removed, so the TARGET_TOKENS loop reads
# no phrase of the npm task (PRD D6: §S4 rewrites the task, reviewed, not tested); the task is
# still attributed by NPM_TOKEN, one task, in canonical order.
TARGET_NEEDS = {
    "pypi": (r"(?<![\w.-])pypi(?![\w.-])", r"(?<![\w.-])testpypi(?![\w.-])", r"\benvironments?\b",
             r"(?i)\btrusted publishers?\b"),
    "crates": (r"(?<![\w.-])crates(?![\w.-])", r"\benvironment\b", r"\bCARGO_REGISTRY_TOKEN\b",
               r"(?i)\brepository secret\b", r"(?i)\bfirst publish\b", r"(?i)\btrusted publisher\b",
               r"\bcrates\.io\b", r"(?i)\bdelete\b"),
    "maven-central": (r"(?<![\w.-])maven-central(?![\w.-])", r"\benvironment\b",
                      r"(?i)\bnamespace\b", r"(?i)\bcentral portal\b", r"(?i)\brepository secrets?\b",
                      r"\bMAVEN_CENTRAL_USERNAME\b", r"\bMAVEN_CENTRAL_PASSWORD\b",
                      r"(?i)\buser token\b", r"\bMAVEN_GPG_PRIVATE_KEY\b",
                      r"\bMAVEN_GPG_PASSPHRASE\b", r"\bcentral-publishing-maven-plugin\b",
                      re.escape("<extensions>true</extensions>"), r"(?i)\bsources\b",
                      r"(?i)\bjavadoc\b", r"\bmaven-gpg-plugin\b", re.escape("3.2.0"),
                      r"\bmvnw\b", r"(?i)\brepository root\b"),
    "github-assets": (re.escape(".github/scripts/build-assets"), r"(?i)\bexecutable\b"),
}
#: CR-MDB-114 §S4 — ``init``'s arduino Setup task: today's (CR-MDB-068 §S5), then §S4's sentence on
#: the optional ``ci-setup`` verbatim, joined by ``; ``.
ARDUINO_SETUP_TASK = (
    "Add an executable `.github/scripts/ci-test` — the release workflow's `test-arduino` job "
    "runs it and fails naming it when it is missing; an optional executable "
    "`.github/scripts/ci-setup` runs first, outside the hermetic runner, for anything that needs "
    "the network; it names its stores through `$GITHUB_ENV` and `$GITHUB_PATH`")
#: The one task allowed beyond the stacks' and the targets': the repository secret every
#: rendered ``create-release`` needs.
RELEASE_PAT = "RELEASE_PAT"


def target_names(targets: list[str]) -> list[str]:
    return [target.partition(":")[0] for target in targets]


class InitPlansReleaseFilesTest(unittest.TestCase):
    """§S5 — ``plan_files`` adds the three files, at the root only."""

    def test_plan_files_lists_each_release_file_once_at_the_root(self):
        sub_sets: tuple[list[str], ...] = ([], [str(sub) for sub in SUBS])
        for subs in sub_sets:
            with self.subTest(subs=subs):
                plan = scaffold.plan_files(subs)
                for rel in RENDERED_FILES:
                    self.assertEqual(plan.count(rel), 1, f"§S5: {rel} planned once; plan={plan!r}")
                self.assertEqual([p for p in plan for sub in subs if p.startswith(f"{sub}/.github/")],
                                 [], "§S5: no sub-project gets a release workflow")


class _ReleaseInitCase(InitProjectCase):
    """The CR-MDB-045 init sandbox plus the expected render."""

    def expected(self, stacks: list[str], targets: list[str]) -> dict:
        """The three files ``init`` must write, rendered from the sources the sandbox resolves."""
        return render_files(stacks, targets, scaffold._workflow_sources(self.modelb_home))

    def init_with(self, name: str, release_targets=None, **fields) -> dict:
        """``init`` into ``<root>/<name>`` (``--release-targets`` only when not ``None``)."""
        self.target = self.root / name
        if release_targets is not None:
            fields["release_targets"] = release_targets
        axi, _err = self.init_ok(**fields)
        return axi


class InitRendersReleaseFilesTest(_ReleaseInitCase):
    """§S5 AC — the three files planned, emitted and written intact under their marker."""

    def assert_rendered(self, axi: dict, stacks: list[str], targets: list[str],
                        subs: tuple = ()) -> None:
        planned, emitted = axi.get("planned") or [], axi.get("emitted") or []
        for rel, text in self.expected(stacks, targets).items():
            with self.subTest(file=rel):
                self.assertEqual(planned.count(rel), 1, f"§S5: planned once; planned={planned!r}")
                self.assertEqual(emitted.count(rel), 1, f"§S5: emitted once; emitted={emitted!r}")
                path = self.target / rel
                self.assertTrue(path.is_file(), f"§S5: {rel} is written")
                written = path.read_text(encoding="utf-8")
                self.assertEqual(written, text,
                                 f"§S5: {rel} is render({stacks!r}, {targets!r})'s text")
                self.assertEqual(agents.first_line_ownership(written, MARKER_PREFIX),
                                 agents.OWNED_INTACT, f"§S5: {rel} is intact under its marker")
                for sub in subs:
                    self.assertFalse((self.target / sub / rel).exists(),
                                     f"§S5: no copy under the sub-project {sub}/")

    def test_each_shape_plans_emits_and_writes_the_three_files_intact(self):
        for mode, shape in SHAPES:
            with self.subTest(mode=mode, shape=shape):
                axi = self.init_with(f"proj-{mode.replace(':', '')}-{shape.split(':')[0]}",
                                     mode=mode, repo_shape=shape)
                subs = SUBS if shape.startswith("monorepo:") else ()
                self.assert_rendered(axi, ["python"], [], subs)

    def test_each_target_set_renders_its_workflow(self):
        for index, (value, targets) in enumerate(TARGET_VALUES):
            with self.subTest(release_targets=value):
                axi = self.init_with(f"proj-targets-{index}", release_targets=value)
                self.assertEqual((axi.get("registry") or {}).get("RELEASE_TARGETS"),
                                 ",".join(targets), "precondition: the canonical value recorded")
                self.assert_rendered(axi, ["python"], targets)

    def test_arduino_with_github_assets_renders_their_jobs(self):
        axi = self.init_with("proj-arduino", release_targets="github-assets", stacks="arduino")
        self.assert_rendered(axi, ["arduino"], ["github-assets"])
        path = self.target / RENDERED_FILES[0]
        self.assertTrue(path.is_file(), f"§S5: {RENDERED_FILES[0]} is written")
        text = path.read_text(encoding="utf-8")
        self.assertIn("\n  test-arduino:\n", text, "§S5: the arduino test job is rendered")
        self.assertIn("\n  publish-github-assets:\n", text, "§S5: the github-assets publish job")
        self.assertNotIn("\n  test-python:\n", text, "§S5: only the project's stacks get a job")

    def test_crates_and_maven_central_render_their_publish_jobs(self):
        # CR-MDB-071 §S1/§S3 wiring: init renders the new targets beside their stacks' tests.
        axi = self.init_with("proj-crates-maven", release_targets="maven-central:b,crates:a",
                             stacks="rust,java")
        self.assertEqual((axi.get("registry") or {}).get("RELEASE_TARGETS"),
                         "crates:a,maven-central:b", "§S1: the canonical value recorded")
        self.assert_rendered(axi, ["rust", "java"], ["crates:a", "maven-central:b"])
        text = (self.target / RENDERED_FILES[0]).read_text(encoding="utf-8")
        for job in ("test-rust", "test-java", "publish-crates", "publish-maven-central"):
            self.assertEqual(text.count(f"\n  {job}:\n"), 1, f"§S3: the {job} job, once")
        self.assertIn('check "$TAG" crates:a maven-central:b', text,
                      "§S3: create-release checks both version sources")

    def test_a_multi_stack_project_renders_one_workflow_for_its_stacks(self):
        axi = self.init_with("proj-multi-stack", release_targets="pypi", stacks="python,bun")
        self.assert_rendered(axi, ["python", "bun"], ["pypi"])


class InitPrerendersReleaseFilesTest(_ReleaseInitCase):
    """§S5 — the three files are rendered in validation, before the first write."""

    def setUp(self):
        super().setUp()
        # The sandbox's install.toml names <modelb_home>/no-asset-root-here as its asset root:
        # a workflows-src/ there is the one init resolves (scaffold._workflow_sources).
        broken = self.modelb_home / "no-asset-root-here" / "workflows-src"
        shutil.copytree(SOURCE, broken, ignore=shutil.ignore_patterns("__pycache__"))
        (broken / "release" / "header.yml").unlink()

    def test_a_render_failure_is_refused_before_the_first_write_dry_run_included(self):
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                target = self.root / f"proj-broken-{dry_run}"
                rc, axi, err = self.run_init(target, dry_run=dry_run)
                self.assertEqual((rc, axi.get("ok")), (2, False),
                                 f"§S5: a render failure is refused; stderr={err!r}")
                self.assertTrue([w for w in axi.get("warnings") or [] if "header.yml" in w],
                                f"§S5: the refusal names the missing part; {axi!r}")
                self.assertFalse(target.exists(), "§S5: nothing is written")

    def test_an_invalid_release_targets_value_writes_nothing(self):
        # Regression pin: the registry already validates the value before any write (§S1); it
        # fails the moment init writes the project before validating --release-targets.
        # MIGRATED at CR-MDB-071 (§S1): the invalid value is the unknown name cargo (was: crates).
        target = self.root / "proj-invalid"
        rc, axi, err = self.run_init(target, release_targets="cargo")
        self.assertEqual((rc, axi.get("ok")), (2, False), f"stderr={err!r}")
        self.assertTrue([w for w in axi.get("warnings") or [] if "cargo" in w], axi)
        self.assertFalse(target.exists(), "§S5: nothing is written")


class InitReleaseSetupTasksTest(_ReleaseInitCase):
    """§S5 — the setup tasks, per stack and target, in the envelope and the Setup section."""

    def tasks_of(self, name: str, **fields) -> tuple[list[str], list[str]]:
        """``(release_setup, the Setup section's lines)`` of an ``init`` run."""
        axi = self.init_with(name, **fields)
        tasks = axi.get("release_setup")
        if not isinstance(tasks, list) or not all(isinstance(t, str) for t in tasks):
            self.fail(f"§S5: the init envelope carries a `release_setup` list of tasks; got {axi!r}")
        body = _setup.setup_body(self.text("AGENTS.md"))
        self.assertTrue(body, "precondition: the root AGENTS.md carries a ## Setup section")
        return tasks, body.splitlines()

    def assert_tasks(self, tasks: list[str], lines: list[str], stacks: list[str],
                     targets: list[str]) -> None:
        names = target_names(targets)
        attributed: set[int] = set()
        # MIGRATED at CR-MDB-071 (§S4): the targets' tasks are attributed first, then each
        # stack's among the rest, since the maven-central task names `mvnw` as the Maven stacks'
        # task does (was: the stacks first, over every task); the target tasks follow in
        # canonical order.
        order = []
        for name, token in TARGET_TOKENS.items():
            hits = [i for i, task in enumerate(tasks) if token in task]
            if name in names:
                self.assertEqual(len(hits), 1,
                                 f"§S5: one task for the {name} target; tasks={tasks!r}")
                attributed.update(hits)
                order.append(hits[0])
                for need in TARGET_NEEDS.get(name, ()):
                    self.assertRegex(tasks[hits[0]], need, f"§S5: the {name} task names it")
            else:
                self.assertEqual(hits, [], f"§S5: no {name} task; tasks={tasks!r}")
        self.assertEqual(order, sorted(order), f"the target tasks in canonical order; {tasks!r}")
        for stack, token in STACK_TOKENS.items():
            hits = [i for i, task in enumerate(tasks) if token in task and i not in attributed]
            if stack in stacks:
                self.assertEqual(len(hits), 1,
                                 f"§S5: one task names {token!r} for {stack}; tasks={tasks!r}")
                attributed.update(hits)
                if stack == "arduino":
                    self.assertRegex(tasks[hits[0]], r"(?i)\bexecutable\b",
                                     "§S5: an executable .github/scripts/ci-test")
            elif not any(token == STACK_TOKENS[s] for s in stacks):
                self.assertEqual(hits, [], f"§S5: no {stack} task; tasks={tasks!r}")
        rest = [task for i, task in enumerate(tasks) if i not in attributed]
        self.assertLessEqual(len(rest), 1, f"§S5: nothing else but a RELEASE_PAT task; {rest!r}")
        for task in rest:
            self.assertIn(RELEASE_PAT, task, f"§S5: an unattributed task; {task!r}")
        for task in tasks:
            self.assertEqual(lines.count(f"- [ ] {task}"), 1,
                             f"§S5: {task!r} is one unchecked line of the Setup section; "
                             f"Setup={lines!r}")

    def test_each_stack_alone_carries_its_task(self):
        for stack in STACK_TOKENS:
            with self.subTest(stack=stack):
                tasks, lines = self.tasks_of(f"proj-{stack}", stacks=stack)
                self.assert_tasks(tasks, lines, [stack], [])

    def test_each_target_carries_its_environment_secret_and_publisher_task(self):
        for index, (value, targets) in enumerate(TARGET_VALUES):
            with self.subTest(release_targets=value):
                tasks, lines = self.tasks_of(f"proj-target-{index}", release_targets=value)
                self.assert_tasks(tasks, lines, ["python"], targets)

    def test_arduino_with_github_assets_names_both_executable_scripts(self):
        tasks, lines = self.tasks_of("proj-arduino-assets", stacks="arduino",
                                     release_targets="github-assets")
        self.assert_tasks(tasks, lines, ["arduino"], ["github-assets"])

    def test_the_arduino_task_names_the_optional_ci_setup_and_github_env(self):
        # CR-MDB-114 §S4/AC4: today's task, then §S4's sentence verbatim, in the envelope and as
        # one unchecked line of the root AGENTS.md's Setup section.
        tasks, lines = self.tasks_of("proj-arduino-ci-setup", stacks="arduino")
        self.assert_tasks(tasks, lines, ["arduino"], [])
        arduino = [task for task in tasks if STACK_TOKENS["arduino"] in task]
        self.assertEqual(arduino, [ARDUINO_SETUP_TASK])
        self.assertEqual(lines.count(f"- [ ] {ARDUINO_SETUP_TASK}"), 1, lines)

    def test_a_multi_stack_project_carries_one_task_per_stack(self):
        tasks, lines = self.tasks_of("proj-python-bun-rust", stacks="python,bun,rust",
                                     release_targets="pypi,npm")
        self.assert_tasks(tasks, lines, ["python", "bun", "rust"], ["pypi", "npm"])

    def test_each_shape_carries_the_tasks_in_the_root_agents_md_only(self):
        for mode, shape in SHAPES:
            with self.subTest(mode=mode, shape=shape):
                tasks, lines = self.tasks_of(
                    f"proj-shape-{mode.replace(':', '')}-{shape.split(':')[0]}", mode=mode,
                    repo_shape=shape, release_targets="pypi")
                self.assert_tasks(tasks, lines, ["python"], ["pypi"])
                if shape.startswith("monorepo:"):
                    for sub in SUBS:
                        sub_text = self.text(f"{sub}/AGENTS.md")
                        self.assertEqual([t for t in tasks if t in sub_text], [],
                                         f"§S5: no release task in {sub}/AGENTS.md")


# ------------------------------------------------------------------ the settled visibility ----

#: CR-MDB-115 §S1 -- the registry key, and the SSH host alias an aliased origin names.
VISIBILITY_KEY = "PROJECT_VISIBILITY"
VISIBILITY_ALIAS = "github.com-work"


def visibility_line(source: str, value: str) -> str:
    """CR-MDB-115 §S1 -- the stderr line on which ``init`` prints the settled value and its
    source (in the form of its ``  harnesses (<source>): <list>`` line)."""
    return f"  visibility ({source}): {value}\n"


class InitSettlesVisibilityTest(GhFixtureAnswers, _ReleaseInitCase):
    """CR-MDB-115 §S1/§S2 (AC2) -- ``init`` settles ``PROJECT_VISIBILITY`` before it validates:
    ``--visibility`` (no ``gh``), else ``gh repo view <owner>/<repo> --json visibility`` for a
    GitHub origin (``PUBLIC`` -> public; ``PRIVATE``, ``INTERNAL`` -> private), else ``private``
    with a warning naming the reason; it records the value, renders the release workflow by it,
    and prints the value and its source on stderr. Every run's ``PATH`` is the gh sandbox's one
    directory (``tests._helpers.gh_sandbox_bin``): the real ``gh`` is unreachable."""

    def setUp(self):
        super().setUp()
        self.stub = self.root / "gh-stub"
        self.stub.mkdir()
        self.gh_log = self.stub / "gh.log"
        self.gh_fixture = self.stub / "gh.json"
        self.ssh_log = self.stub / "ssh.log"
        self.bin = gh_sandbox_bin(self.stub / "bin", gh_log=self.gh_log,
                                  gh_fixture=self.gh_fixture)

    def with_origin(self, url: str) -> None:
        """The target, before ``init``: a git repository whose ``origin`` is ``url``."""
        git_repo(self.target)
        repo_git(self.target, "remote", "add", "origin", url)

    def settle(self, **fields) -> tuple[dict, str]:
        """``init`` into :attr:`target` with the sandbox ``PATH``; it succeeds."""
        rc, axi, err = self.run_init(self.target, env={"PATH": str(self.bin),
                                                       **GIT_ISOLATION_ENV}, **fields)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"init must succeed; stderr={err!r}")
        return axi, err

    def assert_settled(self, err: str, value: str, source: str) -> None:
        """The value recorded once in the root ``.env``, the workflow rendered by it, and the
        stderr line naming it and its source."""
        env_lines = [ln for ln in self.text(".env").splitlines(keepends=True)
                     if ln.startswith(VISIBILITY_KEY + "=")]
        self.assertEqual(env_lines, [f"{VISIBILITY_KEY}={value}\n"], "§S2: init records the value")
        expected = render_files(["python"], [], scaffold._workflow_sources(self.modelb_home),
                                visibility=value)[RELEASE_YML]
        self.assertEqual(self.text(RELEASE_YML), expected,
                         f"§S2: init renders the release workflow by {value}")
        self.assertIn(visibility_line(source, value), err,
                      "§S1: init prints the settled value with its source on stderr")
        self.assertEqual(err.count("  visibility ("), 1, f"one visibility line; stderr={err!r}")

    def default_warnings(self, axi: dict, err: str) -> list[str]:
        """The defaulted-visibility warnings, each in the envelope and on stderr."""
        found = [w for w in axi.get("warnings") or [] if w.startswith(VISIBILITY_DEFAULT_WARNING)]
        for warning in found:
            self.assertIn(f"modelb-axi: warning: {warning}\n", err,
                          "§S1: the warning is printed on stderr too")
        return found

    def test_fixture_proof_the_sandbox_gh_is_the_stub_and_logs_its_argv(self):
        self.assertEqual(shutil.which("gh", path=str(self.bin)), str(self.bin / "gh"),
                         "fixture: the only gh on the run's PATH is the stub")
        self.answer_with(gh_visibility_answer("PUBLIC"))
        result = subprocess.run([str(self.bin / "gh"), *GH_VISIBILITY_ARGV], capture_output=True,
                                text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual((result.returncode, json.loads(result.stdout)),
                         (0, {"visibility": "PUBLIC"}), "fixture: gh's answer, as GitHub CLI prints it")
        self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV],
                         "fixture: a call is logged when the stub is invoked")

    def test_public_settles_public_through_gh(self):
        self.with_origin(VISIBILITY_ORIGIN)
        self.answer_with(gh_visibility_answer("PUBLIC"))
        axi, err = self.settle()
        self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV],
                         "§S1: one `gh repo view <owner>/<repo> --json visibility`")
        self.assert_settled(err, "public", "gh")
        self.assertEqual(self.default_warnings(axi, err), [])

    def test_private_and_internal_settle_private_through_gh(self):
        for answer in ("PRIVATE", "INTERNAL"):
            with self.subTest(gh=answer):
                self.target = self.root / f"proj-{answer.lower()}"
                self.gh_log.unlink(missing_ok=True)
                self.with_origin(VISIBILITY_ORIGIN)
                self.answer_with(gh_visibility_answer(answer))
                axi, err = self.settle()
                self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV])
                self.assert_settled(err, "private", "gh")
                self.assertEqual(self.default_warnings(axi, err), [],
                                 "§S1: an answer gh gave is no default")

    def test_a_gh_failure_settles_private_by_default_with_a_warning_naming_the_reason(self):
        self.with_origin(VISIBILITY_ORIGIN)
        self.answer_with(GH_NOT_FOUND)
        axi, err = self.settle()
        self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV])
        self.assert_settled(err, "private", "default")
        self.assertEqual(self.default_warnings(axi, err),
                         [f"{VISIBILITY_DEFAULT_WARNING}{GH_VISIBILITY_CALL} exited 1"],
                         "§S1: one warning, naming the command and its exit status")

    def test_any_other_answer_settles_private_by_default_with_a_warning(self):
        replies = {"unparseable": gh_answer("<html>Service Unavailable</html>\n"),
                   "another value": gh_visibility_answer("SECRET"),
                   "no visibility": gh_answer('{"name": "widget"}\n')}
        for case, reply in replies.items():
            with self.subTest(answer=case):
                self.target = self.root / f"proj-{case.replace(' ', '-')}"
                self.gh_log.unlink(missing_ok=True)
                self.with_origin(VISIBILITY_ORIGIN)
                self.answer_with(reply)
                axi, err = self.settle()
                self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV])
                self.assert_settled(err, "private", "default")
                warnings = self.default_warnings(axi, err)
                self.assertEqual(len(warnings), 1, f"§S1: one warning; {warnings!r}")
                self.assertIn(GH_VISIBILITY_CALL, warnings[0], "§S1: it names the command")

    def test_no_gh_on_path_settles_private_by_default_with_a_warning(self):
        (self.bin / "gh").unlink()
        self.with_origin(VISIBILITY_ORIGIN)
        axi, err = self.settle()
        self.assert_settled(err, "private", "default")
        warnings = self.default_warnings(axi, err)
        self.assertEqual(len(warnings), 1, f"§S1: one warning; {warnings!r}")
        self.assertIn("gh is not on PATH", warnings[0], "§S1: the warning names the reason")

    def test_no_origin_settles_private_by_default_and_runs_no_gh(self):
        self.answer_with(gh_visibility_answer("PUBLIC"))
        for case in ("no repository yet", "a repository without an origin"):
            with self.subTest(target=case):
                self.target = self.root / f"proj-{case.replace(' ', '-')}"
                if case != "no repository yet":
                    git_repo(self.target)
                _axi, err = self.settle()
                self.assertEqual(logged_lines(self.gh_log), [],
                                 "§S1: gh is not run when there is no GitHub origin")
                self.assert_settled(err, "private", "default")

    def test_another_host_settles_private_by_default_and_runs_no_gh(self):
        self.with_origin("https://gitlab.com/acme/widget.git")
        self.answer_with(gh_visibility_answer("PUBLIC"))
        _axi, err = self.settle()
        self.assertEqual(logged_lines(self.gh_log), [], "§S1: no GitHub origin, no gh")
        self.assert_settled(err, "private", "default")

    def test_an_ssh_host_alias_is_resolved_and_gh_names_the_repository(self):
        write_executable(self.bin, "ssh", ssh_stub_source(self.ssh_log, "github.com"))
        self.with_origin(f"git@{VISIBILITY_ALIAS}:acme/widget.git")
        self.answer_with(gh_visibility_answer("PUBLIC"))
        _axi, err = self.settle()
        self.assertEqual(logged_lines(self.ssh_log), [["-G", "--", VISIBILITY_ALIAS]],
                         "§S1: the alias is resolved through `ssh -G`, as _origin_repository does")
        self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV])
        self.assert_settled(err, "public", "gh")

    def test_the_flag_wins_and_runs_no_gh(self):
        self.answer_with(gh_visibility_answer("PRIVATE"))
        for value in ("public", "private"):
            with self.subTest(visibility=value):
                self.target = self.root / f"proj-flag-{value}"
                self.with_origin(VISIBILITY_ORIGIN)
                axi, err = self.settle(visibility=value)
                self.assertEqual(logged_lines(self.gh_log), [],
                                 "§S1: the flag is first: gh never runs")
                self.assert_settled(err, value, "flag")
                self.assertEqual(self.default_warnings(axi, err), [])

    def test_a_dry_run_settles_and_prints_the_value_and_writes_nothing(self):
        self.with_origin(VISIBILITY_ORIGIN)
        self.answer_with(gh_visibility_answer("PUBLIC"))
        rc, axi, err = self.run_init(self.target, env={"PATH": str(self.bin), **GIT_ISOLATION_ENV},
                                     dry_run=True)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertIn(visibility_line("gh", "public"), err,
                      "§S1: the value is settled before validation, dry run included")
        self.assertFalse((self.target / ".env").exists(), "a dry run writes nothing")


# ------------------------------------------------------------------ the production branch ----

#: CR-MDB-123 §S3.2 -- release targets whose publish jobs carry the guard, so every place that
#: names the production branch is rendered.
GUARDED = "pypi,github-assets"
GUARDED_TARGETS = ["pypi", "github-assets"]
#: CR-MDB-100 §S5.3 -- the opening of the Setup section's git flow task.
GIT_FLOW_TASK = "- [ ] Initialise git flow:"


class InitRecordsTheProductionBranchTest(_ReleaseInitCase):
    """CR-MDB-123 §S3.1/§S3.2 (AC3; R3) -- ``init`` records ``PRODUCTION_BRANCH`` in the root
    ``.env``: git flow's ``gitflow.branch.master`` when set, else ``main`` when a ``main`` branch
    exists and ``master`` does not, else ``master``; its dry run shows the value; it renders the
    release workflow and the Setup section's git flow task by it. Every target is a new directory
    or a repository holding no file ``init`` would overwrite (§S2.1); git's global and system
    configuration are excluded from every run."""

    def init_into(self, target, **fields) -> dict:
        rc, axi, err = self.run_init(target, env=dict(GIT_ISOLATION_ENV), release_targets=GUARDED,
                                     **fields)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"init must succeed; stderr={err[-800:]!r}")
        return axi

    def branch_lines(self, target, rel: str = ".env") -> list[str]:
        text = (target / rel).read_text(encoding="utf-8")
        return [ln for ln in text.splitlines(keepends=True)
                if ln.startswith(PRODUCTION_BRANCH_KEY + "=")]

    def assert_recorded(self, target, branch: str) -> None:
        """``branch`` recorded once in the root ``.env``, and ``release.yml`` rendered for it: today's
        render byte for byte for ``master``, else naming ``branch`` and no ``master``."""
        self.assertEqual(self.branch_lines(target), [f"{PRODUCTION_BRANCH_KEY}={branch}\n"],
                         f"§S3.1: init records {branch}")
        today = render_files(["python"], GUARDED_TARGETS,
                             scaffold._workflow_sources(self.modelb_home))[RELEASE_YML]
        text = (target / RELEASE_YML).read_text(encoding="utf-8")
        self.assertEqual(text, on_production_branch(today, branch),
                         f"§S3.2: release.yml is rendered for {branch}")
        if branch != DEFAULT_PRODUCTION_BRANCH:
            self.assertNotIn("master", text, "AC3: no master anywhere in release.yml")
            self.assertIn(f"github.ref == 'refs/heads/{branch}'", text)
            self.assertIn(f"git fetch --no-tags origin {branch}\n", text)

    def test_git_flows_production_branch_is_recorded_before_the_branch_rule(self):
        # Each repository's branches alone would give master: git flow's value wins.
        for label, branches, value in (("main", ["master", "main"], "main"),
                                       ("trunk", ["trunk"], "trunk")):
            with self.subTest(git_flow_master=value):
                target = repo_with_branches(self.root / f"gf-{label}", branches,
                                            git_flow_master=value)
                self.init_into(target)
                self.assert_recorded(target, value)

    def test_a_main_branch_without_master_or_git_flow_records_main(self):
        for label, branches in (("on-main", ["main"]), ("on-develop", ["develop", "main"])):
            with self.subTest(branches=branches):
                target = repo_with_branches(self.root / label, branches)
                self.init_into(target)
                self.assert_recorded(target, "main")

    def test_otherwise_master_is_recorded_and_todays_workflow_rendered(self):
        for label, branches in (("new", None), ("on-master", ["master"]),
                                ("both", ["main", "master"]), ("neither", ["develop"])):
            with self.subTest(target=label):
                target = (self.root / label if branches is None
                          else repo_with_branches(self.root / label, branches))
                self.init_into(target)
                self.assert_recorded(target, DEFAULT_PRODUCTION_BRANCH)

    def test_the_key_is_recorded_in_the_root_env_only(self):
        target = self.root / "mono"
        self.init_into(target, repo_shape="monorepo:a")
        self.assertEqual(self.branch_lines(target), [f"{PRODUCTION_BRANCH_KEY}=master\n"])
        self.assertEqual(self.branch_lines(target, "a/.env"), [],
                         "§S3.1: the root .env; a sub-project's never carries it")

    def test_a_dry_run_shows_the_value_and_writes_nothing(self):
        for label, branches, value in (("dry-main", ["main"], "main"),
                                       ("dry-new", None, DEFAULT_PRODUCTION_BRANCH)):
            with self.subTest(target=label):
                target = (self.root / label if branches is None
                          else repo_with_branches(self.root / label, branches))
                axi = self.init_into(target, dry_run=True)
                self.assertEqual((axi.get("registry") or {}).get(PRODUCTION_BRANCH_KEY), value,
                                 f"§S3.1: the dry run shows the value; axi={axi!r}")
                self.assertFalse((target / ".env").exists(), "a dry run writes nothing")

    def test_the_git_flow_task_names_the_production_branch(self):
        def task(target) -> str:
            lines = [ln for ln in (target / "AGENTS.md").read_text(encoding="utf-8").splitlines()
                     if ln.startswith(GIT_FLOW_TASK)]
            self.assertEqual(len(lines), 1, f"one git flow task; got {lines!r}")
            return lines[0]

        on_main = repo_with_branches(self.root / "task-main", ["main"])
        self.init_into(on_main)
        new = self.root / "task-new"
        self.init_into(new, no_commit=True)
        main_task, master_task = task(on_main), task(new)
        self.assertIn("`master`", master_task, "fixture: a new repository's task names master")
        self.assertNotIn("master", main_task, "§S3.2: the task for main names no master")
        self.assertIn("`main`", main_task, "§S3.2: the task names main")
        self.assertEqual(re.sub(r"\bmain\b", "master", main_task), master_task,
                         "§S3.2: the same task, the production branch its only difference")


class InitForceManagedHelpTest(unittest.TestCase):
    """§S5 — ``init --force-managed``'s help names the workflow files beside the policy."""

    def test_the_help_names_the_release_workflow_files_beside_the_permission_policy(self):
        action = next((a for a in cli_subparser("init")._actions
                       if "--force-managed" in a.option_strings), None)
        if action is None:
            self.fail("init accepts --force-managed")
        text = " ".join((action.help or "").split()).lower()
        self.assertIn("permission policy", text, f"§S5: the policy stays named; help={text!r}")
        self.assertRegex(text, r"release[- ]workflow",
                         f"§S5: the help names the release workflow files; help={text!r}")


if __name__ == "__main__":
    unittest.main()
