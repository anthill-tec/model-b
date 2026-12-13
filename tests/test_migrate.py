"""``modelb-axi migrate`` brings a governed project up to the installed Model B.

Contract: ``docs/changes/CR-MDB-082-migrate-updates-a-governed-project.md`` — §S1 (the verb, its
refusals, its envelope, offline and no commit) and §S4 (the renders it shares with ``agents`` and
``release-workflow``); AC1 and AC4; §S3 (the hook wiring, marked and re-rendered), AC3; and §S5,
§S6 (the version key and the registry repairs), AC5 and AC6; and §S2 (``--dry-run``), AC2. The
§S7 texts are reviewed, not tested (PRD D6).

Class map:

- ``MigrateParserTest`` — the subparser: ``--target``, and the global ``--yes``,
  ``--force-managed`` and ``--modelb-home`` accepted after ``migrate`` as well as before it; no
  ``--stacks`` (§S1.1, §S4.1).
- ``MigrateProjectRootTest`` — the project is the current directory, and ``--target`` overrides
  it; the global flags take effect from either side of the subcommand (§S1.1).
- ``MigrateRendersWhatAgentsRendersTest`` — the files ``migrate`` writes are the files ``agents``
  and ``release-workflow`` write, byte for byte: after a run the two verbs find nothing to write;
  the envelope's ``stacks``, ``harnesses``, ``harness_source``, ``force_managed``, ``dry_run``,
  file report, ``no_definitions``, trust fields, ``gitignore`` and ``tracked_ignored`` are theirs;
  a second run changes nothing (§S1.4, §S4.1, AC4).
- ``MigrateOwnershipTest`` — a hand-modified managed file skipped with ``agents``' warning, then
  written under ``--force-managed``; an unmanaged file left and reported, flag or not (§S4.1).
- ``MigrateReleaseWorkflowTest`` — ``RELEASE_TARGETS`` recorded (a target, or empty) renders the
  three files and reports ``"rendered"``; absent, nothing is rendered or recorded, and the run
  reports ``"no RELEASE_TARGETS"`` with the exact warning (§S4.3, AC4).
- ``MigrateRefusalsTest`` — §S1.3's refusals 1–6 and 9, the agents and release-workflow part of
  10, and the pre-write ``OSError``: exit 2, ``modelb-axi: error: <message>`` on stderr, one
  ``ok: false`` envelope with ``warnings: [<message>]`` and ``project``, and nothing written (AC1).
- ``MigrateRefusalOrderTest`` — when two cases hold, the earlier one in §S1.3's order is the one
  refused (AC1).
- ``AgentsKeepsItsOwnMessagesTest`` — the shared helpers take the verb's name, so ``agents``'
  linked-worktree and harness messages are unchanged (§S1.3 items 1 and 6).
- ``MigrateWriteErrorTest`` — an ``OSError`` during the writes exits 3 with ``ok: false`` and the
  report so far (§S1.4).
- ``MigrateStaysOfflineTest`` — the recording stub client in the sandbox ``~/.crucible/`` is never
  invoked, and the recording ``git`` wrapper on ``PATH`` logs only ``rev-parse`` and ``ls-files``
  (§S1.5, §S8.1). MIGRATED at CR-MDB-115 (§S2): so while ``PROJECT_VISIBILITY`` is recorded or
  ``--visibility`` given; with neither, the one more command is ``git remote get-url origin``.
- ``WithVisibilityLineProofTest`` / ``MigrateVisibilityTest`` — CR-MDB-115 §S1/§S2 (AC3): a missing
  ``PROJECT_VISIBILITY`` settled (flag, ``gh``, default) and written to the root ``.env`` only,
  after ``RELEASE_TARGETS`` or appended; the envelope's ``visibility`` and ``registry`` entry; a
  recorded key kept and a differing flag refused; no ``gh`` and no ``git remote`` when recorded or
  flagged; ``--dry-run`` writes nothing. Runs with ``tests._helpers.gh_sandbox_bin``'s ``PATH``.
- ``MigrateHookAdoptionTest`` — every legacy-headed hook file is rewritten as ``init`` writes it
  and reported ``adopted``, never ``written``; a missing ``block-raw-git-flow`` is written; a
  second run reports each ``unchanged``; no hook file, stderr line or envelope string carries a
  CR id (§S3.1, §S3.3, §S8.1, AC3).
- ``MigrateHookOwnershipTest`` — an intact file ``unchanged``, a missing one ``written``, a
  hand-modified one ``skipped`` then ``written`` under ``--force-managed``, and an unmanaged one
  left and reported ``unmanaged`` (§S3.3, AC3).
- ``MigrateHookRemovalTest`` — after a mode switch and a stack drop the hooks no longer rendered
  are ``removed``; a legacy or intact candidate is removed, a hand-modified one skipped until
  ``--force-managed``, an unmanaged one left; a name outside Model B's command set and anything
  below a subdirectory are left and unreported (§S3.4, AC3).
- ``MigrateHookRefusalsTest`` — refusal 8 (the hook-script store, against the recorded mode) and
  the hook part of refusal 10, each exact and writing nothing, and 8 before 9 and 10 (§S1.3).
- ``MigratePromptSeamTest`` — ``cli._ask`` writes ``<prompt> ``, reads one line, returns it
  stripped (§S1.1).
- ``MigrateModeUnderYesTest`` — each row of the inference table under ``--yes``: ``solo`` written,
  a multi inference refused (R8), an unclear one or none refused, ``<signals>`` exact (§S6.3).
- ``MigrateModeInteractiveTest`` — each row in an interactive run: its prompt through ``_confirm``
  or ``_ask``, an answer written or refused; the hook states the hooks signal counts; ``--mode``
  never prompts; a run that prompts and is refused at 8 writes nothing (§S1.3, §S6.3).
- ``MigrateModeFlagTest`` — ``--mode`` wins over an inference; the rule's two refusals; a recorded
  mode never changed; 6 before 7 before 8 (§S1.3, §S6.3).
- ``MigrateModeCopyTest`` — the mode written to every sub-project ``.env`` that lacks it (§S6.3).
- ``MigrateOrchestratorKeyTest`` — the rename, the drop, ``board_followups`` and its notes, the
  neither-key warning, and §S8.1's aged project (§S6.1, §S6.2).
- ``MigrateSubProjectWalkTest`` — the bounded walk: a sub-project counted, nothing else (§S6.1).
- ``MigrateVersionKeyTest`` — ``MODELB_VERSION``, ``from_version`` and ``to_version`` (§S5.3).
- ``MigrateDryRunTest`` — ``--dry-run`` on a project aged to exercise every placer: the file and
  directory set, every byte and ``trust.json`` unchanged; the envelope equal to a real run's on a
  twin copy apart from ``dry_run``, ``project`` and the trust step (``trust_write: "planned"``,
  the current ``trust``, no ``/trust`` warning); the refusals still run; offline (§S2, AC2).
- ``MigrateDryRunNeverPromptsTest`` — a dry run with a TTY on stdin never prompts or reads it,
  and applies ``--yes``'s mode rule: a clear ``solo`` reported, a multi or unclear inference
  refused, ``--mode`` reported (§S2.4, §S6.3, AC2).

Isolation: the project is created by an in-process ``run_init`` (python, solo, no release target)
in the sandbox of ``tests.test_project_setup_section``; every verb runs as ``python -m modelb_axi``
in a subprocess with ``MODELB_HOME``, ``XDG_DATA_HOME``, ``HOME`` and ``PI_CODING_AGENT_DIR``
pinned under the sandbox, and a logging ``git`` first on ``PATH``. The §S1/§S4 classes compare
the file report with the hook wiring left out (:func:`without_hook_wiring`): the hook classes own
those paths. The projects record their mode (``ORCHESTRATION_MODE``) unless a test removes it. The
hook part of refusal 10 and the interactive runs call ``cli.main`` in process: the instance set
can be patched, and stdin is a scripted TTY (:class:`TtyInput`), never a real terminal.

Stdlib only.
"""

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import modelb_axi
from modelb_axi import cli, hooks, project_trust, scaffold
from tests import test_project_setup_section as _setup
from tests._helpers import (
    CR_ID_PATTERN,
    DEFAULT_PRODUCTION_BRANCH,
    GH_NOT_FOUND,
    GH_VISIBILITY_ARGV,
    GH_VISIBILITY_CALL,
    GIT_ISOLATION_ENV,
    HOOK_MARKER_TS,
    HOOKS_README_TRUST_NOTE,
    INIT_TOKEN,
    NO_BASH_EXTENSION_REL,
    PRODUCTION_BRANCH_KEY,
    VISIBILITY_DEFAULT_WARNING,
    VISIBILITY_ORIGIN,
    GhFixtureAnswers,
    InitProjectCase,
    client_source,
    declaration_schema_fixture,
    decode_axi,
    gh_sandbox_bin,
    gh_visibility_answer,
    git_repo,
    hook_marker_line,
    init_git_flow,
    logged_lines,
    logging_git,
    no_bash_extension_problems,
    on_production_branch,
    repo_git,
    write_declaration_manifest,
    write_executable,
)
from tests.pi_capability_sandbox import AGENT_DIR_ENV, CRUCIBLE_MANIFEST_RELPATH
from tests.test_workflow_render import RELEASE_YML, RENDERED_FILES, render_files

REPO_ROOT = Path(__file__).resolve().parent.parent
VERB = "migrate"
#: An agent definition ``agents`` renders for the python stack on Pi.
AGENT_FILE = ".pi/agents/python-red-agent.md"
#: §S4.3 — the warning of a project recording no ``RELEASE_TARGETS``.
NO_RELEASE_TARGETS_WARNING = (
    ".env records no RELEASE_TARGETS; the release workflow is not rendered: run "
    "`modelb-axi release-workflow --release-targets <csv>` (or \"\" for no target) to render "
    "and record it"
)
#: §S1.5 — the only git subcommands ``migrate`` runs.
READ_ONLY_GIT = {"rev-parse", "ls-files"}
#: ``git``'s global options that take the next argument as their value.
_GIT_VALUED_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def without_hook_wiring(paths) -> list[str]:
    """``paths`` without the hook wiring §S3 owns — ``hooks/…`` and the top-level
    ``.pi/extensions/<command>.ts`` files — in their order. MIGRATED at CR-MDB-121 (§S2): the
    no-bash extension is one of ``agents``' renders, not hook wiring, so it is kept."""
    kept = []
    for rel in paths:
        parts = rel.split("/")
        if parts[0] == "hooks":
            continue
        if (parts[:2] == [".pi", "extensions"] and len(parts) == 3 and rel.endswith(".ts")
                and rel != NO_BASH_EXTENSION_REL):
            continue
        kept.append(rel)
    return kept


class TtyInput(io.StringIO):
    """Standard input that is a TTY and holds scripted answers: the interactive run of §S1.1,
    driven without a real terminal."""

    def isatty(self) -> bool:
        return True


def git_subcommand(argv: list[str]) -> str | None:
    """The subcommand of a ``git`` argv: the first argument that is not a global option or the
    value of one; ``None`` when there is none."""
    args = iter(argv)
    for arg in args:
        if arg in _GIT_VALUED_OPTIONS:
            next(args, None)
            continue
        if arg.startswith("-"):
            continue
        return arg
    return None


class MigrateParserTest(unittest.TestCase):
    """§S1.1 — ``migrate``'s subparser."""

    def parse(self, *argv: str) -> argparse.Namespace:
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                return cli._build_parser().parse_args(list(argv))
        except SystemExit as exc:
            self.fail(f"§S1.1: modelb-axi's parser refused {list(argv)!r} (exit {exc.code}); "
                      f"stderr={err.getvalue()!r}")

    def test_target_and_the_global_flags_are_accepted_after_the_subcommand(self):
        args = self.parse(VERB, "--target", "/srv/proj", "--yes", "--force-managed",
                          "--modelb-home", "/srv/mdb-home")
        self.assertEqual(
            (args.command, args.target, args.yes, args.force_managed, args.modelb_home),
            (VERB, "/srv/proj", True, True, "/srv/mdb-home"))

    def test_the_global_flags_given_before_the_subcommand_are_kept(self):
        args = self.parse("--yes", "--force-managed", "--modelb-home", "/srv/mdb-home", VERB)
        self.assertEqual((args.command, args.yes, args.force_managed, args.modelb_home),
                         (VERB, True, True, "/srv/mdb-home"),
                         "§S1.1: the subparser's own copies default to argparse.SUPPRESS")

    def test_the_global_flags_default_to_off_when_given_nowhere(self):
        args = self.parse(VERB)
        self.assertEqual((args.command, args.yes, args.force_managed, args.modelb_home),
                         (VERB, False, False, None))

    def test_mode_is_an_option_of_migrate_given_after_the_subcommand(self):
        args = self.parse(VERB, "--mode", "multi:3")
        self.assertEqual((args.command, getattr(args, "mode", None), args.modelb_home),
                         (VERB, "multi:3", None),
                         "§S1.1: --mode is migrate's own flag, never an abbreviated --modelb-home")

    def test_dry_run_is_an_option_of_migrate_given_after_the_subcommand(self):
        args = self.parse(VERB, "--dry-run")
        self.assertEqual((args.command, getattr(args, "dry_run", None)), (VERB, True),
                         "§S1.1: --dry-run is migrate's own flag")

    def test_stacks_is_not_an_option_of_migrate(self):
        self.parse(VERB)  # the subcommand exists, so the refusal below is the flag's
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            cli._build_parser().parse_args([VERB, "--stacks", "python"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("unrecognized arguments: --stacks python", err.getvalue(),
                      "§S4.1: migrate reads PROJECT_STACKS and takes no --stacks")


# ------------------------------------------------------------------ the sandbox ----

class _MigrateCase(InitProjectCase):
    """A project created by ``init`` (python, solo, no release target) in the CR-MDB-045 sandbox,
    a logging ``git`` first on every verb's ``PATH``, and a recording stub Crucible client in the
    sandbox ``~/.crucible/``."""

    def setUp(self):
        super().setUp()
        self.xdg = self.root / "xdg"
        self.xdg.mkdir()
        self.init_ok()
        self.git_log = self.root / "git-calls.log"
        self.git_bin = self.root / "git-bin"
        self.git_bin.mkdir()
        real_git = shutil.which("git")
        if real_git is None:
            raise RuntimeError("fixture: git is not on the host PATH")
        write_executable(self.git_bin, "git", logging_git(str(Path(real_git).resolve()),
                                                          self.git_log))
        self.client_log = self.root / "client-calls.log"
        clients = self.home / ".crucible" / "clients"
        clients.mkdir(parents=True)
        self.client = write_executable(
            clients, "python-crucible.py",
            client_source("python", self.client_log, "axi:\n  ok: true"))
        # CR-MDB-112 §S3.4: a python project's migrate reads the declaration schema, so the
        # manifest names the fixture schema too, and no missing schema is warned.
        schema = declaration_schema_fixture()
        schema_path = write_declaration_manifest(self.home, schema)
        (self.home / CRUCIBLE_MANIFEST_RELPATH).write_text(json.dumps({
            "version": "0.0.0-sandbox", "config": str(self.home / ".crucible" / "crucible.toml"),
            "clients": {"python": str(self.client)},
            "declaration_schema": {"path": str(schema_path), "version": schema["version"]},
        }) + "\n", encoding="utf-8")

    # -- running a verb ----------------------------------------------------------------------

    def run_verb(self, verb: str, *args: str, cwd: Path | None = None, before=(),
                 modelb_home: Path | None = None) -> tuple[int, dict, str]:
        """``python -m modelb_axi <before> <verb> <args>`` from ``cwd`` (default: the project),
        ``MODELB_HOME`` being ``modelb_home`` (default: the sandbox's); ``(exit code, decoded axi,
        stderr)``."""
        env = dict(os.environ)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing if existing else "")
        env.update(GIT_ISOLATION_ENV)
        env.update({"HOME": str(self.home),
                    "MODELB_HOME": str(modelb_home or self.modelb_home),
                    "XDG_DATA_HOME": str(self.xdg), AGENT_DIR_ENV: str(self.agent_dir),
                    "PATH": f"{self.git_bin}{os.pathsep}{os.environ.get('PATH', '')}"})
        for name in ("HOME", "MODELB_HOME", "XDG_DATA_HOME", AGENT_DIR_ENV):
            self.assertTrue(env[name].startswith(str(self.root)), f"sandbox guard: {name}")
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", *before, verb, *args],
            cwd=str(cwd or self.target), env=env, capture_output=True, text=True, timeout=120,
            stdin=subprocess.DEVNULL)
        return result.returncode, decode_axi(result.stdout), result.stderr

    def migrate(self, *args: str, **kwargs) -> tuple[int, dict, str]:
        return self.run_verb(VERB, *args, **kwargs)

    def migrate_in_process(self, *args: str, stdin: str | None = None,
                           target: Path | None = None) -> tuple[int, dict, str]:
        """``cli.main(["migrate", "--target", <project>, *args])`` in this process, under the
        sandbox's environment; ``(exit code, decoded axi, stderr)``. ``stdin`` given, standard
        input is a TTY holding that text (the interactive run of §S1.1); otherwise it is an empty
        stream that is no TTY. The stream is kept as ``self.stdin``, so a test can read what
        the run left unread. A parser refusal is returned as its exit code."""
        env = dict(GIT_ISOLATION_ENV)
        env.update({"HOME": str(self.home), "MODELB_HOME": str(self.modelb_home),
                    "XDG_DATA_HOME": str(self.xdg), AGENT_DIR_ENV: str(self.agent_dir),
                    "PATH": f"{self.git_bin}{os.pathsep}{os.environ.get('PATH', '')}"})
        self.stdin = TtyInput(stdin) if stdin is not None else io.StringIO("")
        out, err = io.StringIO(), io.StringIO()
        with (mock.patch.dict(os.environ, env), mock.patch.object(sys, "stdin", self.stdin),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            try:
                rc = cli.main([VERB, "--target", str(target or self.target), *args])
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 2
        return rc, decode_axi(out.getvalue()), err.getvalue()

    def migrate_ok(self, *args: str, **kwargs) -> dict:
        rc, axi, err = self.migrate(*args, **kwargs)
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (0, VERB, True),
                         f"§S1.4: the run succeeds with one migrate envelope; stderr={err!r}")
        return axi

    def verb_ok(self, verb: str) -> dict:
        rc, axi, err = self.run_verb(verb)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"{verb} succeeds; stderr={err!r}")
        return axi

    # -- the project -------------------------------------------------------------------------

    def tree(self, root: Path | None = None) -> dict:
        """Every file (its bytes) and directory (``None``) under ``root``, ``.git`` left out."""
        root = root or self.target
        found = {}
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if ".git" in rel.parts:
                continue
            found[rel.as_posix() + ("/" if path.is_dir() else "")] = (
                path.read_bytes() if path.is_file() else None)
        return found

    def state(self, root: Path | None = None) -> dict:
        """The project's tree and Pi's ``trust.json``: what a refusal must leave as it was."""
        trust = self.agent_dir / "trust.json"
        return {"project": self.tree(root),
                "trust.json": trust.read_bytes() if trust.is_file() else None}

    def env_text(self) -> str:
        return (self.target / ".env").read_text(encoding="utf-8")

    def set_env_key(self, key: str, value: str | None) -> None:
        """Set ``key=value`` in the project's ``.env`` in place (``None`` removes the line)."""
        lines = self.env_text().splitlines(keepends=True)
        out, done = [], False
        for line in lines:
            if line.startswith(key + "="):
                if value is not None and not done:
                    out.append(f"{key}={value}\n")
                    done = True
                continue
            out.append(line)
        if value is not None and not done:
            out.append(f"{key}={value}\n")
        (self.target / ".env").write_text("".join(out), encoding="utf-8")

    def install_toml(self) -> Path:
        return self.modelb_home / "install.toml"

    def edit_install_toml(self, pattern: str, replacement: str) -> None:
        path = self.install_toml()
        text, count = re.subn(pattern, replacement, path.read_text(encoding="utf-8"),
                              flags=re.M)
        if count != 1:
            raise RuntimeError(f"fixture: {pattern!r} matched {count} lines of install.toml")
        path.write_text(text, encoding="utf-8")

    def point_asset_root_at(self, asset_root: Path) -> None:
        self.edit_install_toml(r"^asset_root = .*$", f'asset_root = "{asset_root}"')

    def delete(self, *rels: str) -> None:
        for rel in rels:
            (self.target / rel).unlink()

    def report(self, axi: dict, key: str) -> list:
        """The envelope's ``key`` file list without the hook wiring (§S3's)."""
        value = axi.get(key)
        self.assertIsInstance(value, list, f"§S1.4: the envelope carries a {key} list; {axi!r}")
        return without_hook_wiring(value)

    def assert_refused(self, rc: int, axi: dict, err: str, message: str,
                       root: Path | None = None) -> None:
        root = root or self.target
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (2, VERB, False),
                         f"§S1.3: a refusal exits 2 with one ok:false envelope; stderr={err!r}")
        self.assertEqual(axi.get("warnings"), [message], "§S1.3: warnings is [<message>]")
        self.assertEqual(axi.get("project"), str(root), "§S1.3: the envelope names the project")
        self.assertIn(f"modelb-axi: error: {message}\n", err, "§S1.3: the message on stderr")

    def assert_refused_writing_nothing(self, message: str, *args: str,
                                       root: Path | None = None) -> None:
        before = self.state(root)
        rc, axi, err = self.migrate(*args, cwd=root)
        self.assert_refused(rc, axi, err, message, root)
        self.assertEqual(self.state(root), before, "§S1.3: a refusal writes nothing")


# ------------------------------------------------------------------ the project root ----

class MigrateProjectRootTest(_MigrateCase):
    """§S1.1 — the current directory, ``--target``, and the global flags on either side."""

    def test_without_target_the_current_directory_is_the_project(self):
        self.delete(AGENT_FILE)
        axi = self.migrate_ok()
        self.assertEqual(axi.get("project"), str(self.target))
        self.assertEqual(self.report(axi, "written"), [AGENT_FILE])
        self.assertTrue((self.target / AGENT_FILE).is_file())

    def test_target_names_the_project_from_another_directory(self):
        self.delete(AGENT_FILE)
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        axi = self.migrate_ok("--target", str(self.target), cwd=elsewhere)
        self.assertEqual(axi.get("project"), str(self.target))
        self.assertEqual(self.report(axi, "written"), [AGENT_FILE])
        self.assertTrue((self.target / AGENT_FILE).is_file(), "§S1.1: --target is migrated")
        self.assertEqual(list(elsewhere.iterdir()), [], "the current directory is not touched")

    def test_the_global_flags_take_effect_after_the_subcommand(self):
        empty_home = self.root / "no-install-here"
        empty_home.mkdir()
        axi = self.migrate_ok("--yes", "--force-managed", "--modelb-home", str(self.modelb_home),
                              modelb_home=empty_home)
        self.assertEqual((axi.get("force_managed"), axi.get("harness_source")),
                         (True, "install.toml"),
                         "§S1.1: --force-managed and --modelb-home act after migrate")

    def test_the_global_flags_take_effect_before_the_subcommand(self):
        empty_home = self.root / "no-install-here"
        empty_home.mkdir()
        axi = self.migrate_ok(before=("--yes", "--force-managed", "--modelb-home",
                                      str(self.modelb_home)), modelb_home=empty_home)
        self.assertEqual((axi.get("force_managed"), axi.get("harness_source")),
                         (True, "install.toml"))

    def test_modelb_home_falls_back_to_the_environment(self):
        axi = self.migrate_ok()
        self.assertEqual((axi.get("force_managed"), axi.get("harnesses"),
                          axi.get("harness_source")), (False, ["pi"], "install.toml"))


# ------------------------------------------------------------------ the renders ----

class MigrateRendersWhatAgentsRendersTest(_MigrateCase):
    """§S4.1/AC4 — ``migrate`` writes what ``agents`` (and ``release-workflow``) write, and
    reports it with their report keys."""

    #: A file of each of ``agents``' renders, and one of the release workflow's.
    DELETED = (AGENT_FILE, ".agents/skills/crucible-report-python/SKILL.md",
               ".pi/extensions/pi-permission-system/config.json", ".lean-ctx.toml", RELEASE_YML)

    def test_the_files_migrate_writes_are_the_files_agents_and_release_workflow_write(self):
        self.delete(*self.DELETED)
        axi = self.migrate_ok()
        after_migrate = self.tree()
        agents_axi = self.verb_ok("agents")
        release_axi = self.verb_ok("release-workflow")
        self.assertEqual((agents_axi.get("written"), release_axi.get("written")), ([], []),
                         "AC4: after migrate, agents and release-workflow find nothing to write")
        self.assertEqual(self.tree(), after_migrate, "AC4: no byte differs from their renders")
        universe = set(agents_axi["unchanged"]) | set(release_axi["unchanged"])
        self.assertEqual(self.report(axi, "written"), sorted(self.DELETED),
                         "§S1.4: written is the sorted list of the files written")
        self.assertEqual(self.report(axi, "unchanged"), sorted(universe - set(self.DELETED)),
                         "§S1.4: unchanged is the sorted list of every other render")
        self.assertEqual((self.report(axi, "skipped"), self.report(axi, "unmanaged")), ([], []))

    def test_the_envelope_carries_agents_fields_with_agents_values(self):
        axi = self.migrate_ok()
        agents_axi = self.verb_ok("agents")
        self.assertEqual(axi.get("project"), str(self.target))
        self.assertEqual((axi.get("stacks"), axi.get("harnesses"), axi.get("harness_source")),
                         (["python"], ["pi"], "install.toml"),
                         "§S4.1: the stacks are PROJECT_STACKS; the harnesses install.toml's")
        self.assertIs(axi.get("force_managed"), False)
        self.assertIs(axi.get("dry_run"), False, "§S1.4: dry_run is false on a real run")
        self.assertEqual(axi.get("no_definitions"), agents_axi.get("no_definitions"))
        self.assertEqual(axi.get("no_definitions"), [])
        for field in ("trust", "trust_write", "gitignore", "tracked_ignored"):
            with self.subTest(field=field):
                self.assertEqual(axi.get(field), agents_axi.get(field),
                                 f"§S1.4: {field} as agents reports it")
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "unchanged"))
        self.assertEqual(axi.get("gitignore"), {"path": ".gitignore", "action": "unchanged"})
        self.assertEqual(axi.get("tracked_ignored"), [])
        self.assertEqual(axi.get("release_workflow"), "rendered")
        self.assertEqual(axi.get("warnings"), [], "an up-to-date project draws no warning")

    def test_a_second_run_writes_nothing(self):
        self.delete(*self.DELETED)
        first = self.migrate_ok()
        before = self.state()
        second = self.migrate_ok()
        self.assertEqual(self.report(second, "written"), [], "a second run has nothing to write")
        self.assertEqual(self.report(second, "unchanged"),
                         sorted(self.report(first, "written") + self.report(first, "unchanged")))
        self.assertEqual(self.state(), before, "a second run changes no byte")


class MigrateOwnershipTest(_MigrateCase):
    """§S4.1 — ``agents``' ownership rules and warnings."""

    def test_a_hand_modified_definition_is_skipped_then_written_under_force_managed(self):
        path = self.target / AGENT_FILE
        original = path.read_bytes()
        edited = original + b"\nA hand edit.\n"
        path.write_bytes(edited)
        axi = self.migrate_ok()
        self.assertEqual(self.report(axi, "skipped"), [AGENT_FILE])
        self.assertNotIn(AGENT_FILE, axi.get("written") or [])
        self.assertEqual(path.read_bytes(), edited, "a skipped file is left byte for byte")
        self.assertEqual(axi.get("warnings"), [
            f"skipping hand-modified managed file {AGENT_FILE} (marker hash mismatch; re-run "
            "with --force-managed to overwrite)"])
        forced = self.migrate_ok("--force-managed")
        self.assertEqual((self.report(forced, "written"), self.report(forced, "skipped")),
                         ([AGENT_FILE], []))
        self.assertIs(forced.get("force_managed"), True)
        self.assertEqual(path.read_bytes(), original, "--force-managed writes the render")
        self.assertEqual(forced.get("warnings"), [])

    def test_an_unmanaged_release_workflow_is_left_with_or_without_force_managed(self):
        path = self.target / RELEASE_YML
        own = b"name: the project's own release\n"
        path.write_bytes(own)
        message = (f"unmanaged: {RELEASE_YML} \u2014 no Model B marker; left untouched (no flag "
                   "overwrites it)")
        for args in ((), ("--force-managed",)):
            with self.subTest(args=args):
                axi = self.migrate_ok(*args)
                self.assertEqual(self.report(axi, "unmanaged"), [RELEASE_YML])
                self.assertNotIn(RELEASE_YML, axi.get("written") or [])
                self.assertEqual(axi.get("warnings"), [message])
                self.assertEqual(path.read_bytes(), own)


class MigrateReleaseWorkflowTest(_MigrateCase):
    """§S4.3/AC4 — the release workflow, by whether ``RELEASE_TARGETS`` is recorded."""

    def drop_github(self) -> None:
        shutil.rmtree(self.target / ".github")

    def expected(self, targets: list[str]) -> dict:
        return render_files(["python"], targets, scaffold._workflow_sources(self.modelb_home))

    def assert_rendered(self, targets: list[str]) -> None:
        env_before = self.env_text()
        axi = self.migrate_ok()
        self.assertEqual(axi.get("release_workflow"), "rendered")
        written = self.report(axi, "written")
        self.assertEqual([rel for rel in written if rel.startswith(".github/")],
                         sorted(RENDERED_FILES))
        for rel, text in self.expected(targets).items():
            with self.subTest(file=rel):
                self.assertEqual((self.target / rel).read_text(encoding="utf-8"), text,
                                 f"§S4.3: render(['python'], {targets!r}, <sources>)'s text")
        self.assertEqual(self.env_text(), env_before, "the recorded RELEASE_TARGETS is kept")
        self.assertEqual(axi.get("warnings"), [])

    def test_a_recorded_target_renders_the_three_files(self):
        self.set_env_key("RELEASE_TARGETS", "pypi")
        self.drop_github()
        self.assert_rendered(["pypi"])

    def test_a_recorded_empty_value_renders_the_three_files_with_no_target(self):
        self.assertEqual(self.env_text().count("\nRELEASE_TARGETS=\n"), 1,
                         "fixture: init records RELEASE_TARGETS empty")
        self.drop_github()
        self.assert_rendered([])

    def test_an_absent_key_renders_nothing_records_nothing_and_warns(self):
        self.set_env_key("RELEASE_TARGETS", None)
        self.drop_github()
        env_before = self.env_text()
        axi = self.migrate_ok()
        self.assertEqual(axi.get("release_workflow"), "no RELEASE_TARGETS")
        self.assertEqual(axi.get("warnings"), [NO_RELEASE_TARGETS_WARNING])
        self.assertFalse((self.target / ".github").exists(), "§S4.3: nothing is rendered")
        self.assertEqual([rel for rel in axi.get("written") or [] if rel.startswith(".github/")],
                         [])
        self.assertEqual(self.env_text(), env_before, "§S4.3: no key is written")


# ------------------------------------------------------------------ the refusals ----

class _RefusalCase(_MigrateCase):
    """The fixtures the refusal classes share: a linked worktree, a broken asset root, a
    malformed ``.gitignore``'s expected message and an unreadable file."""

    def linked_worktree(self) -> tuple[Path, Path]:
        main = git_repo(self.root / "main", {"README.md": "# main\n"})
        worktree = self.root / "wt"
        repo_git(main, "worktree", "add", "-q", "-b", "wt", str(worktree))
        return main, worktree

    def gitignore_refusal(self) -> str:
        with self.assertRaises(scaffold.ScaffoldError) as ctx:
            scaffold.read_gitignore_tracked(self.target)
        return str(ctx.exception)

    def broken_agent_sources(self) -> None:
        """An asset root whose ``generator/templates`` holds no template."""
        broken = self.root / "broken-assets"
        (broken / "generator" / "templates").mkdir(parents=True)
        shutil.copytree(REPO_ROOT / "generator" / "stacks", broken / "generator" / "stacks")
        self.point_asset_root_at(broken)

    def make_unreadable(self, rel: str) -> None:
        path = self.target / rel
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)
        self.assertFalse(os.access(path, os.R_OK), "fixture: the file is unreadable")


class MigrateRefusalsTest(_RefusalCase):
    """§S1.3/AC1 — each refusal's exact message, exit 2, and nothing written."""

    def test_1_a_linked_worktree(self):
        main, worktree = self.linked_worktree()
        (worktree / ".env").write_text("PROJECT_STACKS=python\n", encoding="utf-8")
        self.assert_refused_writing_nothing(
            f"{worktree} is a linked git worktree; run `modelb-axi migrate` from the main tree, "
            f"{main}, whose renders the worktree reaches through its links", root=worktree)

    def test_1_a_linked_worktree_named_by_target(self):
        main, worktree = self.linked_worktree()
        before = self.state(worktree)
        rc, axi, err = self.migrate("--target", str(worktree), cwd=self.root)
        self.assert_refused(
            rc, axi, err,
            f"{worktree} is a linked git worktree; run `modelb-axi migrate` from the main tree, "
            f"{main}, whose renders the worktree reaches through its links", worktree)
        self.assertEqual(self.state(worktree), before)

    def test_2_no_env(self):
        (self.target / ".env").unlink()
        self.assert_refused_writing_nothing(
            f"no .env in {self.target}; run `modelb-axi migrate` from the root of a project "
            "scaffolded by `modelb-axi init`; a fresh clone has no .env: recreate it by hand, "
            "with the original's keys, then run migrate")

    def test_3_no_project_stacks_absent_or_empty(self):
        message = (f"{self.target / '.env'} records no PROJECT_STACKS, so Model B does not "
                   "govern this project; migrate cannot bring an ungoverned project in until a "
                   "later Model B release")
        for value in (None, ""):
            with self.subTest(value=value):
                self.set_env_key("PROJECT_STACKS", value)
                self.assert_refused_writing_nothing(message)

    def test_4_an_invalid_project_stacks(self):
        self.set_env_key("PROJECT_STACKS", "python,cobol")
        with self.assertRaises(scaffold.ScaffoldError) as ctx:
            scaffold.parse_stacks("python,cobol")
        self.assert_refused_writing_nothing(str(ctx.exception))

    def test_5_an_invalid_recorded_release_targets(self):
        self.set_env_key("RELEASE_TARGETS", "pypi,floppy")
        with self.assertRaises(ValueError) as ctx:
            scaffold._check_release_targets_csv("pypi,floppy")
        self.assert_refused_writing_nothing(
            f"RELEASE_TARGETS (.env): value {'pypi,floppy'!r} {ctx.exception}")

    def test_6_no_install_toml(self):
        self.install_toml().unlink()
        self.assert_refused_writing_nothing(
            f"no install.toml under {self.modelb_home} records the installed harness set; "
            "migrate never guesses it \u2014 run the installer, which writes install.toml")

    def test_6_an_install_toml_recording_no_harnesses(self):
        self.edit_install_toml(r"^harnesses = .*\n", "")
        self.assert_refused_writing_nothing(
            f"no install.toml under {self.modelb_home} records the installed harness set; "
            "migrate never guesses it \u2014 run the installer, which writes install.toml")

    def test_6_a_recorded_harness_outside_the_roster(self):
        self.edit_install_toml(r"^harnesses = .*$", 'harnesses = ["pi", "atari"]')
        with self.assertRaises(scaffold.UnknownHarnessError) as ctx:
            scaffold.reject_recorded_harnesses(self.modelb_home)
        self.assert_refused_writing_nothing(str(ctx.exception))

    def test_9_a_malformed_gitignore_block(self):
        path = self.target / ".gitignore"
        path.write_text(path.read_text(encoding="utf-8") + scaffold.GITIGNORE_BLOCK_START + "\n",
                        encoding="utf-8")
        self.assert_refused_writing_nothing(self.gitignore_refusal())

    def test_9_an_unknown_tracked_name(self):
        path = self.target / ".gitignore"
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(scaffold.GITIGNORE_BLOCK_START + "\n"), 1, "fixture: a block")
        path.write_text(text.replace(scaffold.GITIGNORE_BLOCK_START + "\n",
                                     scaffold.GITIGNORE_BLOCK_START + "\n# tracked: .venv\n"),
                        encoding="utf-8")
        self.assert_refused_writing_nothing(self.gitignore_refusal())

    def test_10_the_agents_render_fails_with_agents_message(self):
        self.broken_agent_sources()
        rc, agents_axi, err = self.run_verb("agents")
        self.assertEqual((rc, agents_axi.get("ok")), (2, False), f"fixture: agents refuses; {err}")
        (message,) = agents_axi["warnings"]
        self.assertTrue(message.startswith("agent definitions cannot be rendered: "), message)
        self.assert_refused_writing_nothing(message)

    def test_10_the_release_workflow_render_fails_with_release_workflows_message(self):
        no_parts = self.root / "no-workflow-parts"
        (no_parts / "workflows-src").mkdir(parents=True)
        self.point_asset_root_at(no_parts)
        rc, release_axi, err = self.run_verb("release-workflow")
        self.assertEqual((rc, release_axi.get("ok")), (2, False),
                         f"fixture: release-workflow refuses; {err}")
        (message,) = release_axi["warnings"]
        self.assertTrue(message.startswith("the release workflow cannot be rendered: "), message)
        self.assert_refused_writing_nothing(message)

    def test_an_unreadable_env_is_refused_before_any_write(self):
        before = self.state()
        self.make_unreadable(".env")
        rc, axi, err = self.migrate()
        (self.target / ".env").chmod(0o644)
        self.assert_refused(rc, axi, err, f"cannot read {self.target / '.env'}: Permission denied")
        self.assertEqual(self.state(), before, "§S1.3: nothing is written")

    def test_an_env_that_is_not_utf8_is_refused_before_any_write(self):
        """§S1.3 — the root ``.env``, or one the sub-project walk reads, that does not decode:
        the ``cannot read`` refusal, while a deleted agent definition waits to be written."""
        self.delete(AGENT_FILE)
        for rel in (".env", "app/.env"):
            with self.subTest(env=rel):
                path = self.target / rel
                path.parent.mkdir(exist_ok=True)
                original = path.read_bytes() if path.is_file() else b""
                path.write_bytes(original + b"NOTE=caf\xe9\n")
                self.assert_refused_writing_nothing(f"cannot read {path}: not UTF-8")
                path.write_bytes(original)

    def test_an_unreadable_gitignore_is_refused_before_any_write(self):
        before = self.state()
        self.make_unreadable(".gitignore")
        rc, axi, err = self.migrate()
        (self.target / ".gitignore").chmod(0o644)
        self.assert_refused(rc, axi, err,
                            f"cannot read {self.target / '.gitignore'}: Permission denied")
        self.assertEqual(self.state(), before, "§S1.3: nothing is written")


class MigrateRefusalOrderTest(_RefusalCase):
    """§S1.3/AC1 — the earlier case wins when two hold."""

    def test_1_before_2_a_linked_worktree_with_no_env(self):
        main, worktree = self.linked_worktree()
        self.assertFalse((worktree / ".env").exists())
        self.assert_refused_writing_nothing(
            f"{worktree} is a linked git worktree; run `modelb-axi migrate` from the main tree, "
            f"{main}, whose renders the worktree reaches through its links", root=worktree)

    def test_3_before_6_no_project_stacks_and_no_install_toml(self):
        self.set_env_key("PROJECT_STACKS", None)
        self.install_toml().unlink()
        self.assert_refused_writing_nothing(
            f"{self.target / '.env'} records no PROJECT_STACKS, so Model B does not govern this "
            "project; migrate cannot bring an ungoverned project in until a later Model B "
            "release")

    def test_4_before_5_an_invalid_project_stacks_and_release_targets(self):
        self.set_env_key("PROJECT_STACKS", "cobol")
        self.set_env_key("RELEASE_TARGETS", "floppy")
        with self.assertRaises(scaffold.ScaffoldError) as ctx:
            scaffold.parse_stacks("cobol")
        self.assert_refused_writing_nothing(str(ctx.exception))

    def test_5_before_6_an_invalid_release_targets_and_no_install_toml(self):
        self.set_env_key("RELEASE_TARGETS", "floppy")
        self.install_toml().unlink()
        with self.assertRaises(ValueError) as ctx:
            scaffold._check_release_targets_csv("floppy")
        self.assert_refused_writing_nothing(
            f"RELEASE_TARGETS (.env): value {'floppy'!r} {ctx.exception}")

    def test_6_before_9_no_install_toml_and_a_malformed_gitignore(self):
        path = self.target / ".gitignore"
        path.write_text(path.read_text(encoding="utf-8") + scaffold.GITIGNORE_BLOCK_START + "\n",
                        encoding="utf-8")
        self.install_toml().unlink()
        self.assert_refused_writing_nothing(
            f"no install.toml under {self.modelb_home} records the installed harness set; "
            "migrate never guesses it \u2014 run the installer, which writes install.toml")

    def test_9_before_10_a_malformed_gitignore_and_a_failing_agents_render(self):
        path = self.target / ".gitignore"
        path.write_text(path.read_text(encoding="utf-8") + scaffold.GITIGNORE_BLOCK_START + "\n",
                        encoding="utf-8")
        expected = self.gitignore_refusal()
        self.broken_agent_sources()
        self.assert_refused_writing_nothing(expected)


class AgentsKeepsItsOwnMessagesTest(_RefusalCase):
    """§S1.3 items 1 and 6 — ``_refuse_linked_worktree`` and ``resolve_harnesses`` take the
    verb's name, so ``agents``' messages are unchanged."""

    def test_agents_names_itself_in_a_linked_worktree(self):
        main, worktree = self.linked_worktree()
        before = self.state(worktree)
        rc, axi, err = self.run_verb("agents", cwd=worktree)
        self.assertEqual((rc, axi.get("ok")), (2, False), err)
        self.assertEqual(axi.get("warnings"), [
            f"{worktree} is a linked git worktree; run `modelb-axi agents` from the main tree, "
            f"{main}, whose renders the worktree reaches through its links"])
        self.assertEqual(self.state(worktree), before)

    def test_agents_keeps_inits_install_toml_message(self):
        self.install_toml().unlink()
        rc, axi, err = self.run_verb("agents")
        self.assertEqual((rc, axi.get("ok")), (2, False), err)
        self.assertEqual(axi.get("warnings"), [
            f"no install.toml under {self.modelb_home} and no --harnesses given; init never "
            "guesses the installed harness set \u2014 run the installer (which writes "
            "install.toml) or pass the --harnesses dev override"])
        rc, migrate_axi, err = self.migrate()
        self.assertEqual(migrate_axi.get("warnings"), [
            f"no install.toml under {self.modelb_home} records the installed harness set; "
            "migrate never guesses it \u2014 run the installer, which writes install.toml"],
            "the shared helper names migrate for migrate")


# ------------------------------------------------------------------ the write error ----

class MigrateWriteErrorTest(_MigrateCase):
    """§S1.4 — an ``OSError`` during the writes exits 3 with ``ok: false`` and the report so far.
    The seam: a regular file at ``.github/workflows``, where the release workflow's directory
    must be made, after ``agents``' renders are written."""

    def test_an_io_error_during_the_writes_exits_3_with_the_report_so_far(self):
        self.delete(AGENT_FILE)
        shutil.rmtree(self.target / ".github" / "workflows")
        (self.target / ".github" / "workflows").write_text("not a directory\n", encoding="utf-8")
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (3, VERB, False),
                         f"§S1.4: an I/O error during the writes exits 3; stderr={err!r}")
        self.assertEqual(axi.get("project"), str(self.target))
        self.assertIn(AGENT_FILE, axi.get("written") or [],
                      "§S1.4: the report so far names what was written before the error")
        self.assertNotIn(RELEASE_YML, axi.get("written") or [])
        self.assertEqual(len(axi.get("warnings") or []), 1, f"one error; {axi!r}")


# ------------------------------------------------------------------ offline ----

class MigrateStaysOfflineTest(_MigrateCase):
    """§S1.5/§S8.1 — no Crucible client, and no git command that writes."""

    def git_subcommands(self) -> list[str | None]:
        if not self.git_log.is_file():
            return []
        return [git_subcommand(json.loads(line)["argv"])
                for line in self.git_log.read_text(encoding="utf-8").splitlines()]

    def test_the_recording_client_is_never_invoked(self):
        self.migrate_ok()
        self.assertFalse(self.client_log.exists(), "§S1.5: migrate runs no Crucible client")
        subprocess.run([str(self.client), "--version"], capture_output=True, timeout=30,
                       check=True)
        self.assertEqual([json.loads(line) for line in
                          self.client_log.read_text(encoding="utf-8").splitlines()],
                         [{"key": "python", "argv": ["--version"]}],
                         "fixture proof: the stub records a call when invoked")

    # MIGRATED at CR-MDB-115 (§S2): migrate is offline unless PROJECT_VISIBILITY is absent and
    # --visibility is not given; this run records the key first (was: whatever init recorded).
    def test_git_runs_only_rev_parse_and_ls_files(self):
        self.set_env_key(VISIBILITY_KEY, "private")
        self.delete(AGENT_FILE)
        self.migrate_ok()
        self.assertEqual(set(self.git_subcommands()), READ_ONLY_GIT,
                         "§S1.5: git rev-parse and git ls-files only, as agents runs them")
        self.assertEqual(repo_git(self.target, "rev-list", "--all", "--count"), "0",
                         "§S1.5: migrate never commits")

    def test_with_the_visibility_flag_an_absent_key_keeps_it_offline(self):
        """CR-MDB-115 §S2: the flag settles the key, so no origin is read."""
        self.set_env_key(VISIBILITY_KEY, None)
        self.migrate_ok("--visibility", "public")
        self.assertEqual(set(self.git_subcommands()), READ_ONLY_GIT,
                         "§S2: the flag given, git rev-parse and git ls-files only")

    def test_an_absent_key_without_the_flag_reads_the_origin_and_nothing_more(self):
        """CR-MDB-115 §S2: the one exception — the origin is read (``git remote get-url
        origin``), and still nothing is written by git or committed."""
        self.set_env_key(VISIBILITY_KEY, None)
        self.migrate_ok()
        self.assertEqual(set(self.git_subcommands()), READ_ONLY_GIT | {"remote"},
                         "§S2: the origin read beside agents' two read-only commands")
        remotes = [argv[argv.index("remote"):] for argv in
                   (json.loads(line)["argv"]
                    for line in self.git_log.read_text(encoding="utf-8").splitlines())
                   if git_subcommand(argv) == "remote"]
        self.assertEqual(remotes, [["remote", "get-url", "origin"]],
                         "§S2: one `git remote get-url origin`, a read")
        self.assertEqual(repo_git(self.target, "rev-list", "--all", "--count"), "0",
                         "§S1.5: migrate never commits")

    def test_the_git_subcommand_reader_skips_global_options(self):
        self.assertEqual(
            [git_subcommand(["-C", "/p", "rev-parse", "--git-dir"]),
             git_subcommand(["-c", "user.name=x", "-C", "/p", "commit", "-m", "m"]),
             git_subcommand(["--no-pager", "ls-files"]), git_subcommand(["-C", "/p"])],
            ["rev-parse", "commit", "ls-files", None])


# ------------------------------------------------------------------ the hook wiring ----

#: §S3.3 — the pre-marker headers, as Model B wrote them before the marker: the ``.ts`` first
#: line, the instance's two header lines and the README's opening down to its accounting.
LEGACY_TS_HEADER = ("// Generated by modelb_axi hooks compiler (CR-MDB-030 \u00a7S1\u2013\u00a7S5) \u2014 "
                    "do not edit.")
LEGACY_TOML_HEADER = ("# Generated by `modelb-axi init` (CR-MDB-015 \u00a7S5) \u2014 neutral hook\n"
                      "# schema v1 (see the installation's hooks-src/schema.md).\n")
LEGACY_README_HEAD = (
    "# hooks \u2014 compiler report\n\n"
    "Generated by `modelb-axi init` (CR-MDB-015 \u00a7S5): neutral-schema\n"
    "instances under `hooks/instances/*.toml`, compiled per installed\n"
    "harness by the \u00a7S4 compiler. Regenerate by re-running the compiler \u2014\n"
    "never hand-edit the compiled wiring.\n\n")
HOOKS_README = "hooks/README.md"
#: §S1.4 — the file report's keys.
FILE_REPORT_KEYS = ("written", "unchanged", "skipped", "unmanaged", "adopted", "removed")
#: Two commands in Model B's command set (§S3.4) that a solo python project does not render.
MULTI_ONLY = ("block-cr-completed-without-spec-update", "block-write-outside-worktree")
#: A name in no stack's or mode's hook set.
OWN_HOOK = "project-own-guard"
#: A hook file body, for the files a test plants.
PLANTED_BODY = "export default function (pi) {}\n"
#: §S1.3 refusal 10 — an instance whose command has a script in the store and whose event is
#: outside the universal set, so it passes refusal 8 and fails ``validate_schema``.
INVALID_INSTANCE = {"event": "bogus-event", "command": "block-write-outside-worktree",
                    "tier": "core", "fail_direction": "closed"}


def hook_files(commands) -> list[str]:
    """The sorted hook wiring of a Pi project wiring ``commands``: each command's extension and
    instance, and the README."""
    return sorted([f".pi/extensions/{c}.ts" for c in commands]
                  + [f"hooks/instances/{c}.toml" for c in commands] + [HOOKS_README])


def rendered_commands(stacks: list[str], mode: str) -> list[str]:
    """§S3.4 — the rendered set's commands, ``_hook_instances(PROJECT_STACKS, mode)``."""
    return [instance["command"] for instance in scaffold._hook_instances(stacks, mode)]


def aged(rel: str, text: str) -> str:
    """``text`` of the hook file ``rel`` as Model B wrote it before the marker (§S3.3's legacy
    kinds): the header line(s) of its kind over the same body."""
    if rel.endswith(".ts"):
        return LEGACY_TS_HEADER + "\n" + text.partition("\n")[2]
    if rel.endswith(".toml"):
        return LEGACY_TOML_HEADER + "".join(text.splitlines(keepends=True)[2:])
    accounting = text[text.index("## Neutral-schema instances"):]
    return LEGACY_README_HEAD + accounting.replace(
        f"- {HOOKS_README_TRUST_NOTE}\n", f"- {HOOKS_README_TRUST_NOTE} (CR-MDB-095 \u00a7S3.4)\n")


def marked(rel: str, body: str) -> str:
    """An intact hook file ``rel``: its kind's marker over ``body``, then ``body``."""
    return hook_marker_line(rel, "\n" + body) + "\n" + body


def envelope_strings(value):
    """Every string in a decoded envelope, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from envelope_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from envelope_strings(item)


def store_unusable_message(store: Path, *commands: str) -> str:
    """§S1.3 refusal 8 — the hook-script store ``store`` lacks a script for ``commands``."""
    return (f"the hook-script store {store} lacks an executable script for "
            f"{', '.join(commands)}, which migrate would wire; run `modelb-axi --reinstall` "
            "to redeploy the hook scripts, then re-run migrate")


def skip_warning(rel: str, action: str = "overwrite") -> str:
    return (f"skipping hand-modified managed file {rel} (marker hash mismatch; re-run with "
            f"--force-managed to {action})")


def unmanaged_warning(rel: str) -> str:
    return f"unmanaged: {rel} \u2014 no Model B marker; left untouched (no flag overwrites it)"


class _HookCase(_MigrateCase):
    """The migrate sandbox, with readers and writers for the hook wiring. The projects record
    their mode, so the mode is the recorded one (§S9 item 2)."""

    def init_project(self, name: str, **fields) -> None:
        """Point the case at a fresh project ``name`` that ``init`` creates with ``fields``."""
        self.target = self.root / name
        self.init_ok(**fields)

    def read(self, rel: str) -> str:
        return (self.target / rel).read_text(encoding="utf-8")

    def plant(self, rel: str, text: str) -> None:
        path = self.target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def snapshot(self, rels) -> dict:
        return {rel: (self.target / rel).read_bytes() for rel in rels}

    def age(self, rels) -> None:
        for rel in rels:
            self.plant(rel, aged(rel, self.read(rel)))

    def hook_report(self, axi: dict, key: str) -> list:
        """The hook wiring in the envelope's ``key`` file list."""
        value = axi.get(key)
        if not isinstance(value, list):
            self.fail(f"§S1.4: the envelope carries a {key} list; {axi!r}")
        return [rel for rel in value if not without_hook_wiring([rel])]

    def assert_unreported(self, axi: dict, rels) -> None:
        for rel in rels:
            for key in FILE_REPORT_KEYS:
                self.assertNotIn(rel, axi.get(key) or [], f"§S3.4: {rel} is not reported")
            self.assertEqual([w for w in axi.get("warnings") or [] if rel in w], [],
                             f"§S3.4: no warning names {rel}")


class MigrateHookAdoptionTest(_HookCase):
    """§S3.1/§S3.3/AC3 — a project aged to the pre-marker headers: each legacy file is Model B's,
    rewritten as ``init`` writes it and reported ``adopted``."""

    def setUp(self):
        super().setUp()
        self.files = hook_files(rendered_commands(["python"], "solo"))
        self.as_init_wrote = self.snapshot(self.files)
        self.age(self.files)

    def test_every_legacy_hook_file_is_adopted_and_rewritten_as_init_writes_it(self):
        axi = self.migrate_ok()
        self.assertEqual(axi.get("adopted"), self.files,
                         "§S3.3: every legacy file is reported adopted, sorted")
        self.assertEqual(self.hook_report(axi, "written"), [], "adopted, never also written")
        self.assertEqual(self.hook_report(axi, "unchanged"), [])
        self.assertEqual(axi.get("removed"), [])
        self.assertEqual(axi.get("warnings"), [], "adoption needs no --force-managed")
        for rel in self.files:
            with self.subTest(file=rel):
                text = self.read(rel)
                self.assertEqual(text.split("\n", 1)[0], hook_marker_line(rel, text))
                self.assertEqual(text.encode("utf-8"), self.as_init_wrote[rel],
                                 "§S3.2: migrate places the texts init writes")

    def test_a_second_run_after_adoption_reports_every_hook_file_unchanged(self):
        self.migrate_ok()
        before = self.state()
        second = self.migrate_ok()
        self.assertEqual(self.hook_report(second, "unchanged"), self.files)
        self.assertEqual((second.get("adopted"), second.get("removed"),
                          self.hook_report(second, "written")), ([], [], []))
        self.assertEqual(self.state(), before, "a second run changes no byte")

    def test_block_raw_git_flow_is_wired_in_a_project_aged_before_it(self):
        raw = [".pi/extensions/block-raw-git-flow.ts", "hooks/instances/block-raw-git-flow.toml"]
        self.delete(*raw)
        axi = self.migrate_ok()
        self.assertEqual(self.hook_report(axi, "written"), raw, "AC3: the guard is wired")
        self.assertEqual(axi.get("adopted"), [rel for rel in self.files if rel not in raw])
        self.assertEqual(self.snapshot(raw), {rel: self.as_init_wrote[rel] for rel in raw})

    def test_no_hook_file_stderr_line_or_envelope_string_names_a_cr_id(self):
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), err)
        for rel in self.files:
            with self.subTest(file=rel):
                self.assertEqual(CR_ID_PATTERN.findall(self.read(rel)), [], "§S8.1/AC3")
        self.assertEqual(CR_ID_PATTERN.findall(err), [], "§S8.1: no stderr line names one")
        self.assertEqual([s for s in envelope_strings(axi) if CR_ID_PATTERN.search(s)], [],
                         "§S8.1: no envelope string names one")


class MigrateHookOwnershipTest(_HookCase):
    """§S3.3/AC3 — intact, missing, hand-modified and unmanaged hook files."""

    def setUp(self):
        super().setUp()
        self.files = hook_files(rendered_commands(["python"], "solo"))
        self.as_init_wrote = self.snapshot(self.files)

    def test_an_intact_project_reports_every_hook_file_unchanged(self):
        before = self.state()
        axi = self.migrate_ok()
        self.assertEqual(self.hook_report(axi, "unchanged"), self.files)
        self.assertEqual((axi.get("adopted"), axi.get("removed"),
                          self.hook_report(axi, "written")), ([], [], []))
        self.assertEqual(self.state(), before)

    def test_a_missing_hook_file_is_written_as_init_writes_it(self):
        missing = [".pi/extensions/ambient-board-status.ts",
                   "hooks/instances/ambient-board-status.toml"]
        self.delete(*missing)
        axi = self.migrate_ok()
        self.assertEqual(self.hook_report(axi, "written"), missing)
        self.assertEqual(self.hook_report(axi, "unchanged"),
                         [rel for rel in self.files if rel not in missing])
        self.assertEqual(self.snapshot(self.files), self.as_init_wrote)

    def test_a_hand_modified_extension_is_skipped_then_written_under_force_managed(self):
        rel = ".pi/extensions/block-raw-git-flow.ts"
        edited = self.as_init_wrote[rel] + b"// a hand edit\n"
        (self.target / rel).write_bytes(edited)
        for run in (1, 2):
            with self.subTest(run=run):
                axi = self.migrate_ok()
                self.assertEqual(self.hook_report(axi, "skipped"), [rel])
                self.assertNotIn(rel, (axi.get("written") or []) + (axi.get("adopted") or []))
                self.assertEqual(axi.get("warnings"), [skip_warning(rel)])
                self.assertEqual((self.target / rel).read_bytes(), edited)
        forced = self.migrate_ok("--force-managed")
        self.assertEqual((self.hook_report(forced, "written"),
                          self.hook_report(forced, "skipped")), ([rel], []))
        self.assertEqual(forced.get("warnings"), [])
        self.assertEqual((self.target / rel).read_bytes(), self.as_init_wrote[rel])

    def test_a_hand_modified_readme_is_skipped(self):
        edited = self.as_init_wrote[HOOKS_README] + b"A hand edit.\n"
        (self.target / HOOKS_README).write_bytes(edited)
        axi = self.migrate_ok()
        self.assertEqual(self.hook_report(axi, "skipped"), [HOOKS_README])
        self.assertEqual(axi.get("warnings"), [skip_warning(HOOKS_README)])
        self.assertEqual((self.target / HOOKS_README).read_bytes(), edited)

    def test_an_unmanaged_file_at_a_rendered_path_is_left_and_reported_unmanaged(self):
        rel = ".pi/extensions/block-raw-git-flow.ts"
        own = "// the project's own git guard\n" + PLANTED_BODY
        self.plant(rel, own)
        for args in ((), ("--force-managed",)):
            with self.subTest(args=args):
                axi = self.migrate_ok(*args)
                self.assertEqual(self.hook_report(axi, "unmanaged"), [rel])
                self.assertNotIn(rel, (axi.get("written") or []) + (axi.get("adopted") or []))
                self.assertEqual(axi.get("warnings"), [unmanaged_warning(rel)])
                self.assertEqual(self.read(rel), own)


class MigrateHookRemovalTest(_HookCase):
    """§S3.4/AC3 — the Model B hook files the stacks and mode no longer select are removed;
    nothing else is."""

    def candidates(self, command: str) -> list[str]:
        return [f".pi/extensions/{command}.ts", f"hooks/instances/{command}.toml"]

    def assert_second_run_removes_nothing(self) -> None:
        before = self.state()
        second = self.migrate_ok()
        self.assertEqual(second.get("removed"), [])
        self.assertEqual(self.state(), before, "a second run changes no byte")

    def test_a_switch_from_multi_to_solo_removes_the_two_multi_guards(self):
        self.init_project("multi", mode="multi:2")
        gone = sorted(self.candidates(MULTI_ONLY[0]) + self.candidates(MULTI_ONLY[1]))
        self.assertTrue(all((self.target / rel).is_file() for rel in gone), "fixture: wired")
        self.set_env_key("ORCHESTRATION_MODE", "solo")
        axi = self.migrate_ok()
        self.assertEqual(axi.get("removed"), gone)
        self.assertEqual([rel for rel in gone if (self.target / rel).exists()], [])
        self.assertEqual(self.hook_report(axi, "written"), [HOOKS_README],
                         "the README's accounting no longer names the two guards")
        self.assert_second_run_removes_nothing()

    def test_dropping_a_stack_removes_its_runner_guard(self):
        self.init_project("pyrust", stacks="python,rust")
        gone = self.candidates("block-direct-cargo-test")
        self.assertTrue(all((self.target / rel).is_file() for rel in gone), "fixture: wired")
        self.set_env_key("PROJECT_STACKS", "python")
        axi = self.migrate_ok()
        self.assertEqual(axi.get("removed"), gone)
        self.assertEqual([rel for rel in gone if (self.target / rel).exists()], [])
        self.assert_second_run_removes_nothing()

    def test_an_intact_or_legacy_candidate_is_removed(self):
        legacy = self.candidates(MULTI_ONLY[1])
        intact = self.candidates(MULTI_ONLY[0])
        self.plant(legacy[0], LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        self.plant(legacy[1], LEGACY_TOML_HEADER + f'command = "{MULTI_ONLY[1]}"\n')
        self.plant(intact[0], marked(intact[0], PLANTED_BODY))
        self.plant(intact[1], marked(intact[1], f'command = "{MULTI_ONLY[0]}"\n'))
        axi = self.migrate_ok()
        self.assertEqual(axi.get("removed"), sorted(legacy + intact))
        self.assertEqual([rel for rel in legacy + intact if (self.target / rel).exists()], [])
        self.assertEqual(axi.get("adopted"), [], "a removed file is not also adopted")
        self.assert_second_run_removes_nothing()

    def test_a_hand_modified_candidate_is_skipped_then_removed_under_force_managed(self):
        rel = self.candidates(MULTI_ONLY[1])[0]
        hand = HOOK_MARKER_TS + "0" * 64 + "\n" + PLANTED_BODY
        self.plant(rel, hand)
        axi = self.migrate_ok()
        self.assertEqual(self.hook_report(axi, "skipped"), [rel])
        self.assertEqual(axi.get("removed"), [])
        self.assertEqual(axi.get("warnings"), [skip_warning(rel, "delete")])
        self.assertEqual(self.read(rel), hand)
        forced = self.migrate_ok("--force-managed")
        self.assertEqual((forced.get("removed"), self.hook_report(forced, "skipped")), ([rel], []))
        self.assertFalse((self.target / rel).exists())

    def test_an_unmanaged_candidate_is_left_and_unreported(self):
        own = self.candidates(MULTI_ONLY[1])[0]
        own_text = "// the project's own worktree guard\n" + PLANTED_BODY
        self.plant(own, own_text)
        legacy = self.candidates(MULTI_ONLY[0])[0]
        self.plant(legacy, LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        for args in ((), ("--force-managed",)):
            with self.subTest(args=args):
                axi = self.migrate_ok(*args)
                self.assertEqual(axi.get("removed"), [] if args else [legacy])
                self.assertEqual(self.read(own), own_text)
                self.assert_unreported(axi, [own])

    def test_a_legacy_headed_file_outside_the_command_set_is_left_and_unreported(self):
        own = [f".pi/extensions/{OWN_HOOK}.ts", f"hooks/instances/{OWN_HOOK}.toml"]
        self.plant(own[0], LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        self.plant(own[1], LEGACY_TOML_HEADER + f'command = "{OWN_HOOK}"\n')
        before = self.snapshot(own)
        legacy = self.candidates(MULTI_ONLY[0])[0]
        self.plant(legacy, LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        for run in (1, 2):
            with self.subTest(run=run):
                axi = self.migrate_ok()
                self.assertEqual(axi.get("removed"), [legacy] if run == 1 else [])
                self.assertEqual(self.snapshot(own), before)
                self.assert_unreported(axi, own)

    def test_nothing_below_a_subdirectory_is_entered(self):
        below = [f".pi/extensions/vendor/{MULTI_ONLY[1]}.ts",
                 f"hooks/instances/vendor/{MULTI_ONLY[1]}.toml"]
        self.plant(below[0], LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        self.plant(below[1], LEGACY_TOML_HEADER + f'command = "{MULTI_ONLY[1]}"\n')
        before = self.snapshot(below + [".pi/extensions/pi-permission-system/config.json"])
        legacy = self.candidates(MULTI_ONLY[0])[0]
        self.plant(legacy, LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        for run in (1, 2):
            with self.subTest(run=run):
                axi = self.migrate_ok()
                self.assertEqual(axi.get("removed"), [legacy] if run == 1 else [])
                self.assertEqual(self.snapshot(list(before)), before)
                self.assert_unreported(axi, below)


class MigrateHookRefusalsTest(_RefusalCase):
    """§S1.3 refusal 8 (the hook-script store, checked against the recorded mode's instances,
    with "migrate" in place of "init") and the hook part of refusal 10: exact, exit 2, nothing
    written; and 8 before 9 and 10."""

    def store(self) -> Path:
        return self.modelb_home / ".agents" / "hooks" / "scripts"

    def no_scripts_dir_message(self) -> str:
        return (f"{self.install_toml()} does not record [install].hooks_scripts_dir, so migrate "
                "cannot tell where the hook scripts were deployed; run `modelb-axi --reinstall` "
                "to record it, then re-run migrate")

    def unusable_message(self, *commands: str) -> str:
        return store_unusable_message(self.store(), *commands)

    def test_8_an_install_toml_recording_no_hooks_scripts_dir(self):
        self.edit_install_toml(r"^hooks_scripts_dir = .*\n", "")
        self.assert_refused_writing_nothing(self.no_scripts_dir_message())

    def test_8_a_script_missing_from_the_store(self):
        (self.store() / "block-raw-git-flow").unlink()
        self.assert_refused_writing_nothing(self.unusable_message("block-raw-git-flow"))

    def test_8_scripts_that_are_not_executable_are_named_in_instance_order(self):
        for command in ("block-raw-git-flow", "block-direct-python-test"):
            (self.store() / command).chmod(0o644)
        self.assert_refused_writing_nothing(
            self.unusable_message("block-direct-python-test", "block-raw-git-flow"))

    def test_8_the_store_is_checked_against_the_recorded_modes_instances(self):
        (self.store() / MULTI_ONLY[1]).unlink()
        self.migrate_ok()  # solo wires no worktree guard, so its script is not needed
        self.set_env_key("ORCHESTRATION_MODE", "multi:2")
        self.assert_refused_writing_nothing(self.unusable_message(MULTI_ONLY[1]))

    def test_8_before_9_no_hooks_scripts_dir_and_a_malformed_gitignore(self):
        path = self.target / ".gitignore"
        path.write_text(path.read_text(encoding="utf-8") + scaffold.GITIGNORE_BLOCK_START + "\n",
                        encoding="utf-8")
        self.edit_install_toml(r"^hooks_scripts_dir = .*\n", "")
        self.assert_refused_writing_nothing(self.no_scripts_dir_message())

    def test_8_before_10_a_missing_script_and_a_failing_agents_render(self):
        (self.store() / "ambient-board-status").unlink()
        self.broken_agent_sources()
        self.assert_refused_writing_nothing(self.unusable_message("ambient-board-status"))

    def test_10_a_hook_instance_failing_the_schema_is_refused_writing_nothing(self):
        real = scaffold._hook_instances

        def with_invalid(stacks, mode):
            return real(stacks, mode) + [dict(INVALID_INSTANCE)]

        message = (f"invalid schema instance (command={INVALID_INSTANCE['command']!r}): "
                   + "; ".join(hooks.validate_schema(INVALID_INSTANCE)))
        before = self.state()
        with mock.patch.object(scaffold, "_hook_instances", side_effect=with_invalid) as patched:
            rc, axi, err = self.migrate_in_process()
        self.assert_refused(rc, axi, err, message)
        self.assertEqual(self.state(), before, "§S1.3: a refusal writes nothing")
        patched.assert_any_call(["python"], "solo")


# ------------------------------------------------------- the version and the registry repairs ----

#: §S5 — the version ``migrate`` records: the installed package's, never a literal.
VERSION = modelb_axi.__version__
VERSION_KEY = "MODELB_VERSION"
MODE_KEY = "ORCHESTRATION_MODE"
ORCHESTRATOR_KEY = "WORKFLOW_ORCHESTRATOR"
RETIRED_KEY = "ORCHESTRATOR_LABEL"
SOLO_LABEL, MULTI_LABEL = _setup.SOLO_LABEL, _setup.MULTI_LABEL
#: A ``WORKFLOW_ORCHESTRATOR`` with neither prefix: the prefix signal gives none (§S6.3).
OTHER_LABEL = f"orchestrator-{INIT_TOKEN}"
MULTI, MONOREPO = _setup.MULTI, _setup.MONOREPO

#: §S6.3 — the four forms of a signal in ``<signals>``, and the form when neither gives one.
PREFIX_SOLO = "WORKFLOW_ORCHESTRATOR prefix vidushi- \u2192 solo"
PREFIX_MULTI = "WORKFLOW_ORCHESTRATOR prefix Mainline- \u2192 multi"
HOOKS_MULTI = "compiled hooks (block-write-outside-worktree.ts present) \u2192 multi"
HOOKS_SOLO = "compiled hooks (block-write-outside-worktree.ts absent) \u2192 solo"
NO_SIGNAL = "no signal"
#: §S6.3 — a declined confirmation, or an answer the rule refuses.
NOT_CONFIRMED = "ORCHESTRATION_MODE not confirmed; re-run with --mode solo|multi:<N>"
#: What marks each of the three prompts on stderr, to count the prompts a run shows.
PROMPT_MARKS = ("write it? [Y/n] ", "how many Tracks (N)? ", "solo or multi:<N>? ")


def confirm_prompt(signals: str) -> str:
    """§S6.3 — the ``solo`` inference's confirmation, as ``_confirm`` writes it."""
    return f"ORCHESTRATION_MODE inferred as solo from {signals}; write it? [Y/n] "


def count_prompt(signals: str) -> str:
    """§S6.3 — a multi inference's question for N, as ``_ask`` writes it."""
    return f"ORCHESTRATION_MODE inferred as multi from {signals}; how many Tracks (N)? "


def open_prompt(signals: str) -> str:
    """§S6.3 — an unclear inference's, or none's, open question, as ``_ask`` writes it."""
    return f"ORCHESTRATION_MODE is not recorded ({signals}); solo or multi:<N>? "


def multi_refusal(signals: str) -> str:
    """§S6.3/R8 — a multi inference under ``--yes`` with no ``--mode``."""
    return (f"ORCHESTRATION_MODE is not recorded and was inferred as multi from {signals}, "
            "which records no Track count; pass --mode multi:<N>")


def unclear_refusal(signals: str) -> str:
    """§S6.3 — an unclear inference, or none, under ``--yes`` with no ``--mode``."""
    return ("ORCHESTRATION_MODE is not recorded and cannot be inferred unambiguously "
            f"({signals}); pass --mode solo|multi:<N>")


def rule_refusal(source: str, value: str) -> str:
    """§S6.3 — the ``orchestration_mode`` rule's failure in ``_release_registry``'s form."""
    return f"ORCHESTRATION_MODE ({source}): value {value!r} must be solo or multi:<N>"


def recorded_refusal(value: str) -> str:
    """§S6.3 — a ``--mode`` that differs from the recorded mode."""
    return f".env records ORCHESTRATION_MODE={value}; migrate does not change a recorded mode"


def no_orchestrator_warning(rel: str) -> str:
    """§S6.1 — neither orchestrator key in ``rel``."""
    return (f"{rel} records no WORKFLOW_ORCHESTRATOR; add it by hand (vidushi-<token> solo, "
            "Mainline-<token> multi): bootstrap stops without it")


def both_keys_warning(rel: str, old: str, new: str) -> str:
    """§S6.1 — both keys in ``rel``, with different values."""
    return (f"{rel} carried ORCHESTRATOR_LABEL={old} beside WORKFLOW_ORCHESTRATOR={new}; "
            "kept WORKFLOW_ORCHESTRATOR")


def board_followups(value: str) -> list[str]:
    """§S6.2 — the two ``project-meta`` commands, in order."""
    return [f'project-meta --set WORKFLOW_ORCHESTRATOR={value} --agent "$WORKFLOW_ORCHESTRATOR"',
            'project-meta --unset ORCHESTRATOR_LABEL --agent "$WORKFLOW_ORCHESTRATOR"']


def followup_note(command: str) -> str:
    """§S6.2 — the stderr line of one follow-up command."""
    return ("modelb-axi: note: the board still mirrors the old orchestrator key; after bootstrap "
            f"registers, run with the project's Crucible client: {command}\n")


def renamed(rel: str) -> dict:
    return {"file": rel, "key": ORCHESTRATOR_KEY, "action": "renamed", "from": RETIRED_KEY,
            "to": None, "value": None}


def dropped(rel: str) -> dict:
    return {"file": rel, "key": ORCHESTRATOR_KEY, "action": "dropped", "from": RETIRED_KEY,
            "to": None, "value": None}


def mode_added(rel: str, value: str) -> dict:
    return {"file": rel, "key": MODE_KEY, "action": "added", "from": None, "to": None,
            "value": value}


def version_set(old: str) -> dict:
    return {"file": ".env", "key": VERSION_KEY, "action": "set", "from": old, "to": VERSION,
            "value": None}


def env_with(text: str, key: str, value: str | None) -> str:
    """``text`` with its ``key=`` line set to ``key=value`` in place, removed when ``value`` is
    ``None``, or appended when there is none."""
    out, done = [], False
    for line in text.splitlines(keepends=True):
        if line.startswith(key + "="):
            if value is not None and not done:
                out.append(f"{key}={value}\n")
                done = True
            continue
        out.append(line)
    if value is not None and not done:
        out.append(f"{key}={value}\n")
    return "".join(out)


def with_mode_line(text: str, value: str) -> str:
    """§S6.3 — ``text`` as ``migrate`` writes a mode into it: ``ORCHESTRATION_MODE=<value>``
    directly before the ``WORKFLOW_ORCHESTRATOR`` line, or appended when there is none."""
    lines = text.splitlines(keepends=True)
    at = next((i for i, line in enumerate(lines) if line.startswith(ORCHESTRATOR_KEY + "=")),
              len(lines))
    return "".join(lines[:at] + [f"{MODE_KEY}={value}\n"] + lines[at:])


class _RegistryCase(_HookCase):
    """The migrate sandbox with readers and writers for any ``.env`` of the project, and the
    aged projects of §S6.3's inference table. A project records a mode unless a test removes
    it."""

    def env_of(self, rel: str = ".env") -> str:
        return (self.target / rel).read_text(encoding="utf-8")

    def write_env(self, rel: str, text: str) -> None:
        (self.target / rel).write_text(text, encoding="utf-8")

    def set_key(self, rel: str, key: str, value: str | None) -> str:
        """Set ``key`` in ``rel`` as :func:`env_with` does; return the new text."""
        text = env_with(self.env_of(rel), key, value)
        self.write_env(rel, text)
        return text

    def swap_line(self, rel: str, key: str, new_line: str) -> str:
        """Replace ``rel``'s one ``key=`` line with ``new_line`` in place; return the new text."""
        lines = self.env_of(rel).splitlines(keepends=True)
        found = [i for i, line in enumerate(lines) if line.startswith(key + "=")]
        if len(found) != 1:
            raise RuntimeError(f"fixture: {rel} has {len(found)} {key} lines")
        lines[found[0]] = new_line
        self.write_env(rel, "".join(lines))
        return "".join(lines)

    def store(self) -> Path:
        return self.modelb_home / ".agents" / "hooks" / "scripts"

    def mode_project(self, prefix: str | None, hooks: str | None) -> str:
        """A project recording no mode whose signals are ``prefix`` and ``hooks`` (each
        ``"solo"``, ``"multi"`` or ``None``): ``init``'s output in the mode the hooks show, its
        ``ORCHESTRATION_MODE`` line removed, its ``WORKFLOW_ORCHESTRATOR`` set to the prefix's
        label, and, for no hooks signal, Model B's hook extensions deleted. Returns its
        ``.env``."""
        init_mode = MULTI if hooks == "multi" else "solo"
        if init_mode != "solo":
            self.init_project("multi-hooks", mode=init_mode)
        self.set_key(".env", MODE_KEY, None)
        label = {"solo": SOLO_LABEL, "multi": MULTI_LABEL, None: OTHER_LABEL}[prefix]
        text = self.set_key(".env", ORCHESTRATOR_KEY, label)
        if hooks is None:
            for command in rendered_commands(["python"], init_mode):
                (self.target / ".pi" / "extensions" / f"{command}.ts").unlink()
        return text

    def prompts_shown(self, err: str) -> int:
        return sum(err.count(mark) for mark in PROMPT_MARKS)

    def assert_no_prompt(self, err: str) -> None:
        self.assertEqual(self.prompts_shown(err), 0,
                         f"§S6.3: a run that is not interactive never prompts; stderr={err!r}")

    def assert_mode_written(self, axi: dict, before: str, value: str, source: str) -> None:
        self.assertEqual(axi.get("mode"), {"value": value, "source": source},
                         "§S1.4: the envelope's mode")
        self.assertEqual(axi.get("registry"), [mode_added(".env", value)],
                         "§S6.3: the one entry of the mode written")
        self.assertEqual(self.env_of(), with_mode_line(before, value),
                         "§S6.3: the line goes directly before WORKFLOW_ORCHESTRATOR, and "
                         "every other byte is kept")


class MigratePromptSeamTest(unittest.TestCase):
    """§S1.1 — ``cli._ask``, the new prompt seam: it writes ``<prompt> `` to stderr, reads one
    line of stdin and returns it stripped."""

    def test_ask_writes_the_prompt_reads_one_line_and_returns_it_stripped(self):
        ask = getattr(cli, "_ask", None)
        if ask is None:
            self.fail("§S1.1: cli carries the _ask prompt seam")
        stdin, err = TtyInput("  multi:2  \nunread\n"), io.StringIO()
        with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stderr(err):
            answer = ask("How many Tracks (N)?", True)
        self.assertEqual(answer, "multi:2")
        self.assertEqual(err.getvalue(), "How many Tracks (N)? ")
        self.assertEqual(stdin.read(), "unread\n", "exactly one line is read")


class MigrateModeUnderYesTest(_RegistryCase):
    """§S6.3/AC6 — each row of the inference table under ``--yes`` with no ``--mode``: the clear
    ``solo`` inference is written, source ``inferred``; a multi inference is refused (R8), and an
    unclear one or none is refused, each with its exact ``<signals>``. Nothing prompts."""

    def assert_written(self, prefix, hooks) -> None:
        before = self.mode_project(prefix, hooks)
        rc, axi, err = self.migrate("--yes")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assert_mode_written(axi, before, "solo", "inferred")
        self.assert_no_prompt(err)
        written = self.state()
        second = self.migrate_ok("--yes")
        self.assertEqual((second.get("mode"), second.get("registry")),
                         ({"value": "solo", "source": "recorded"}, []),
                         "a second run finds the mode recorded")
        self.assertEqual(self.state(), written, "a second run changes no byte")

    def assert_refused_under_yes(self, prefix, hooks, message: str) -> None:
        self.mode_project(prefix, hooks)
        before = self.state()
        rc, axi, err = self.migrate("--yes")
        self.assert_refused(rc, axi, err, message)
        self.assertEqual(self.state(), before, "§S1.3: a refusal writes nothing")
        self.assert_no_prompt(err)

    def test_prefix_solo_hooks_solo_writes_solo(self):
        self.assert_written("solo", "solo")

    def test_prefix_solo_no_hooks_writes_solo(self):
        self.assert_written("solo", None)

    def test_no_prefix_hooks_solo_writes_solo(self):
        self.assert_written(None, "solo")

    def test_prefix_multi_hooks_multi_is_refused_for_its_count(self):
        self.assert_refused_under_yes("multi", "multi",
                                      multi_refusal(f"{PREFIX_MULTI}; {HOOKS_MULTI}"))

    def test_prefix_multi_no_hooks_is_refused_for_its_count(self):
        self.assert_refused_under_yes("multi", None, multi_refusal(PREFIX_MULTI))

    def test_no_prefix_hooks_multi_is_refused_for_its_count(self):
        self.assert_refused_under_yes(None, "multi", multi_refusal(HOOKS_MULTI))

    def test_prefix_solo_hooks_multi_is_refused_as_unclear(self):
        self.assert_refused_under_yes("solo", "multi",
                                      unclear_refusal(f"{PREFIX_SOLO}; {HOOKS_MULTI}"))

    def test_prefix_multi_hooks_solo_is_refused_as_unclear(self):
        self.assert_refused_under_yes("multi", "solo",
                                      unclear_refusal(f"{PREFIX_MULTI}; {HOOKS_SOLO}"))

    def test_no_signal_is_refused(self):
        self.assert_refused_under_yes(None, None, unclear_refusal(NO_SIGNAL))

    def test_the_prefix_signal_reads_the_renamed_orchestrator_key(self):
        self.mode_project(None, None)
        self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={MULTI_LABEL}\n")
        self.assert_refused_writing_nothing(multi_refusal(PREFIX_MULTI), "--yes")


class MigrateModeInteractiveTest(_RegistryCase):
    """§S6.3/AC6 — each row of the inference table in an interactive run (stdin a TTY, no
    ``--yes``, no ``--mode``): its exact prompt through ``_confirm`` or ``_ask``, shown once and
    reading one line; an accepted answer written with source ``inferred``; a declined one, or an
    answer the rule refuses, refused writing nothing. A multi mode is written only with the
    count the user gave (R8)."""

    def answer(self, answer: str, *args: str) -> tuple[int, dict, str]:
        rc, axi, err = self.migrate_in_process(*args, stdin=answer + "\nunread\n")
        self.assertEqual(self.stdin.read(), "unread\n",
                         f"§S1.1: a prompt reads exactly one line; stderr={err!r}")
        return rc, axi, err

    def assert_prompted(self, err: str, prompt: str) -> None:
        self.assertEqual((err.count(prompt), self.prompts_shown(err)), (1, 1),
                         f"§S6.3: the one prompt is {prompt!r}; stderr={err!r}")

    def assert_answer_written(self, prefix, hooks, prompt: str, answer: str, value: str):
        before = self.mode_project(prefix, hooks)
        rc, axi, err = self.answer(answer)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assert_prompted(err, prompt)
        self.assert_mode_written(axi, before, value, "inferred")

    def assert_answer_refused(self, prefix, hooks, prompt: str, *answers: str) -> None:
        self.mode_project(prefix, hooks)
        before = self.state()
        for answer in answers:
            with self.subTest(answer=answer):
                rc, axi, err = self.answer(answer)
                self.assert_refused(rc, axi, err, NOT_CONFIRMED)
                self.assert_prompted(err, prompt)
                self.assertEqual(self.state(), before, "§S1.3: a refusal writes nothing")

    def test_prefix_solo_hooks_solo_is_confirmed_with_enter(self):
        self.assert_answer_written("solo", "solo", confirm_prompt(f"{PREFIX_SOLO}; {HOOKS_SOLO}"),
                                   "", "solo")

    def test_prefix_solo_no_hooks_declined_is_refused(self):
        self.assert_answer_refused("solo", None, confirm_prompt(PREFIX_SOLO), "n")

    def test_no_prefix_hooks_solo_is_confirmed_with_y(self):
        self.assert_answer_written(None, "solo", confirm_prompt(HOOKS_SOLO), "y", "solo")

    def test_prefix_multi_hooks_multi_asks_for_n_and_writes_the_count_given(self):
        self.assert_answer_written("multi", "multi",
                                   count_prompt(f"{PREFIX_MULTI}; {HOOKS_MULTI}"), "3", "multi:3")

    def test_prefix_multi_no_hooks_without_a_valid_count_is_refused(self):
        self.assert_answer_refused("multi", None, count_prompt(PREFIX_MULTI), "x", "")

    def test_no_prefix_hooks_multi_asks_for_n_and_writes_the_count_given(self):
        self.assert_answer_written(None, "multi", count_prompt(HOOKS_MULTI), "2", "multi:2")

    def test_prefix_solo_hooks_multi_asks_the_open_question(self):
        self.assert_answer_written("solo", "multi", open_prompt(f"{PREFIX_SOLO}; {HOOKS_MULTI}"),
                                   "multi:4", "multi:4")

    def test_prefix_multi_hooks_solo_with_an_answer_the_rule_refuses_is_refused(self):
        self.assert_answer_refused("multi", "solo", open_prompt(f"{PREFIX_MULTI}; {HOOKS_SOLO}"),
                                   "duo")

    def test_no_signal_asks_the_open_question(self):
        self.assert_answer_written(None, None, open_prompt(NO_SIGNAL), "solo", "solo")

    def test_legacy_hook_extensions_give_the_hooks_signal(self):
        self.mode_project(None, "solo")
        self.age(hook_files(rendered_commands(["python"], "solo")))
        rc, axi, err = self.answer("n")
        self.assert_refused(rc, axi, err, NOT_CONFIRMED)
        self.assert_prompted(err, confirm_prompt(HOOKS_SOLO))

    def test_an_unmanaged_worktree_guard_is_no_part_of_the_hooks_signal(self):
        self.mode_project(None, "multi")
        self.plant(f".pi/extensions/{MULTI_ONLY[1]}.ts", "// the project's own\n")
        rc, axi, err = self.answer("n")
        self.assert_refused(rc, axi, err, NOT_CONFIRMED)
        self.assert_prompted(err, confirm_prompt(HOOKS_SOLO))

    def test_a_hand_modified_worktree_guard_is_part_of_the_hooks_signal(self):
        self.mode_project(None, "multi")
        rel = f".pi/extensions/{MULTI_ONLY[1]}.ts"
        self.plant(rel, self.read(rel) + "// a hand edit\n")
        rc, axi, err = self.answer("x")
        self.assert_refused(rc, axi, err, NOT_CONFIRMED)
        self.assert_prompted(err, count_prompt(HOOKS_MULTI))

    def test_with_mode_nothing_prompts_and_the_flag_is_written(self):
        before = self.mode_project("multi", "multi")
        rc, axi, err = self.migrate_in_process("--mode", "multi:2", stdin="3\n")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(self.stdin.read(), "3\n", "§S6.3: --mode given, stdin is never read")
        self.assert_no_prompt(err)
        self.assert_mode_written(axi, before, "multi:2", "flag")

    def test_a_run_that_prompts_and_is_then_refused_at_8_writes_nothing(self):
        self.mode_project("solo", "solo")
        (self.store() / "block-raw-git-flow").unlink()
        before = self.state()
        rc, axi, err = self.answer("")
        self.assert_refused(rc, axi, err,
                            store_unusable_message(self.store(), "block-raw-git-flow"))
        self.assert_prompted(err, confirm_prompt(f"{PREFIX_SOLO}; {HOOKS_SOLO}"))
        self.assertEqual(self.state(), before, "§S1.3: a refusal writes nothing")


class MigrateModeFlagTest(_RegistryCase):
    """§S6.3/AC6 — ``--mode``: it wins over any inference (source ``flag``); an invalid value is
    refused by the rule first, whatever ``.env`` records; a recorded invalid value is refused by
    the rule; a recorded mode is never changed. And refusal 7's place in §S1.3's order."""

    def test_the_flag_gives_a_multi_inference_its_count(self):
        before = self.mode_project("multi", "multi")
        axi = self.migrate_ok("--yes", "--mode", "multi:3")
        self.assert_mode_written(axi, before, "multi:3", "flag")

    def test_the_flag_wins_over_a_clear_solo_inference(self):
        before = self.mode_project("solo", "solo")
        axi = self.migrate_ok("--yes", "--mode", "multi:2")
        self.assert_mode_written(axi, before, "multi:2", "flag")

    def test_an_invalid_flag_is_refused_first_whatever_env_records(self):
        for recorded in ("solo", "trio"):
            with self.subTest(recorded=recorded):
                self.set_key(".env", MODE_KEY, recorded)
                self.assert_refused_writing_nothing(rule_refusal("--mode", "duo"),
                                                    "--yes", "--mode", "duo")

    def test_an_invalid_recorded_mode_is_refused_by_the_rule(self):
        self.set_key(".env", MODE_KEY, "trio")
        self.assert_refused_writing_nothing(rule_refusal(".env", "trio"), "--yes")

    def test_a_flag_that_differs_from_the_recorded_mode_is_refused(self):
        self.assert_refused_writing_nothing(recorded_refusal("solo"), "--yes", "--mode", "multi:2")

    def test_a_flag_equal_to_the_recorded_mode_is_accepted(self):
        before = self.state()
        axi = self.migrate_ok("--yes", "--mode", "solo")
        self.assertEqual((axi.get("mode"), axi.get("registry")),
                         ({"value": "solo", "source": "recorded"}, []))
        self.assertEqual(self.state()["project"][".env"], before["project"][".env"])

    def test_6_before_7_no_install_toml_and_no_signal(self):
        self.mode_project(None, None)
        self.install_toml().unlink()
        self.assert_refused_writing_nothing(
            f"no install.toml under {self.modelb_home} records the installed harness set; "
            "migrate never guesses it \u2014 run the installer, which writes install.toml", "--yes")

    def test_7_before_8_an_unclear_inference_and_a_missing_script(self):
        self.mode_project("solo", "multi")
        (self.store() / "block-raw-git-flow").unlink()
        self.assert_refused_writing_nothing(unclear_refusal(f"{PREFIX_SOLO}; {HOOKS_MULTI}"),
                                            "--yes")


class MigrateModeCopyTest(_RegistryCase):
    """§S6.3/AC6 — the mode is written to every sub-project ``.env`` that lacks it: the recorded
    root value, or the root's written one; a sub-project's own value is neither validated nor
    changed."""

    def setUp(self):
        super().setUp()
        self.init_project("mono", repo_shape=MONOREPO)

    def test_a_recorded_root_mode_is_copied_to_a_sub_project_that_lacks_it(self):
        before_a = self.set_key("a/.env", MODE_KEY, None)
        before_b = self.set_key("b/.env", MODE_KEY, "trio")
        axi = self.migrate_ok()
        self.assertEqual(axi.get("mode"), {"value": "solo", "source": "recorded"})
        self.assertEqual(axi.get("registry"), [mode_added("a/.env", "solo")])
        self.assertEqual(self.env_of("a/.env"), with_mode_line(before_a, "solo"))
        self.assertEqual(self.env_of("b/.env"), before_b,
                         "§S6.3: a sub-project's own value is neither validated nor changed")
        written = self.state()
        self.assertEqual(self.migrate_ok().get("registry"), [], "a second run adds nothing")
        self.assertEqual(self.state(), written)

    def test_an_inferred_mode_is_written_to_the_root_and_every_sub_project(self):
        before = {rel: self.set_key(rel, MODE_KEY, None) for rel in (".env", "a/.env", "b/.env")}
        axi = self.migrate_ok("--yes")
        self.assertEqual(axi.get("mode"), {"value": "solo", "source": "inferred"})
        self.assertEqual(sorted(axi.get("registry") or [], key=lambda e: e.get("file")),
                         [mode_added(rel, "solo") for rel in sorted(before)])
        for rel, text in before.items():
            with self.subTest(env=rel):
                self.assertEqual(self.env_of(rel), with_mode_line(text, "solo"))


class MigrateOrchestratorKeyTest(_RegistryCase):
    """§S6.1/§S6.2/AC6 — ``ORCHESTRATOR_LABEL`` renamed in place, or dropped beside
    ``WORKFLOW_ORCHESTRATOR``; ``board_followups`` exact after a root rename or drop, with its
    stderr notes; the warning when neither key is recorded. Run twice: the second run changes
    nothing."""

    def assert_followups(self, axi: dict, err: str, value: str) -> None:
        commands = board_followups(value)
        self.assertEqual(axi.get("board_followups"), commands, "§S6.2: the two commands")
        for command in commands:
            self.assertEqual(err.count(followup_note(command)), 1,
                             f"§S6.2: one note per command; stderr={err!r}")

    def assert_second_run_changes_nothing(self) -> None:
        before = self.state()
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("registry"), axi.get("board_followups")), (0, [], []),
                         f"stderr={err!r}")
        self.assertNotIn("modelb-axi: note: the board still mirrors", err)
        self.assertEqual(self.state(), before, "a second run changes no byte")

    def test_the_root_key_is_renamed_in_place(self):
        original = self.env_of()
        self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"), [renamed(".env")])
        self.assertEqual(self.env_of(), original, "§S6.1: the value and every other byte kept")
        self.assert_followups(axi, err, SOLO_LABEL)
        self.assertEqual(axi.get("warnings"), [])
        self.assert_second_run_changes_nothing()

    def test_the_rename_keeps_the_value_text_and_every_other_byte(self):
        aged = self.swap_line(".env", ORCHESTRATOR_KEY,
                              f'{RETIRED_KEY}="{SOLO_LABEL}"\n')
        aged = "# hand note\n\n" + aged
        self.write_env(".env", aged)
        self.migrate_ok()
        self.assertEqual(self.env_of(),
                         aged.replace(f"{RETIRED_KEY}=", f"{ORCHESTRATOR_KEY}="))

    def test_both_keys_with_one_value_drop_the_old_line(self):
        original = self.env_of()
        self.set_key(".env", RETIRED_KEY, SOLO_LABEL)
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"), [dropped(".env")])
        self.assertEqual(self.env_of(), original)
        self.assertEqual(axi.get("warnings"), [], "equal values draw no warning")
        self.assert_followups(axi, err, SOLO_LABEL)
        self.assert_second_run_changes_nothing()

    def test_both_keys_with_different_values_drop_the_old_line_and_warn(self):
        original = self.env_of()
        self.set_key(".env", RETIRED_KEY, "vidushi-old")
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"), [dropped(".env")])
        self.assertEqual(self.env_of(), original)
        warning = both_keys_warning(".env", "vidushi-old", SOLO_LABEL)
        self.assertEqual(axi.get("warnings"), [warning])
        self.assertIn(f"modelb-axi: warning: {warning}\n", err)
        self.assert_followups(axi, err, SOLO_LABEL)

    def test_neither_key_warns_and_derives_nothing(self):
        aged = self.set_key(".env", ORCHESTRATOR_KEY, None)
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("warnings"), [no_orchestrator_warning(".env")])
        self.assertEqual((axi.get("registry"), axi.get("board_followups")), ([], []))
        self.assertEqual(self.env_of(), aged, "§S6.1/R4: nothing is derived")

    def test_an_aged_project_is_renamed_given_its_mode_and_its_version(self):
        """§S8.1's aged project: ``ORCHESTRATOR_LABEL``, no mode, no version. The entries
        come in the order they are made, the version last (§S1.6)."""
        original = self.env_of()
        self.set_key(".env", MODE_KEY, None)
        self.set_key(".env", VERSION_KEY, None)
        self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        rc, axi, err = self.migrate("--yes")
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"),
                         [renamed(".env"), mode_added(".env", "solo"), version_set("unknown")])
        self.assertEqual(axi.get("mode"), {"value": "solo", "source": "inferred"})
        self.assertEqual((axi.get("from_version"), axi.get("to_version")), ("unknown", VERSION))
        self.assertEqual(self.env_of(), original, "the project's .env is init's again")
        self.assert_followups(axi, err, SOLO_LABEL)
        self.assert_second_run_changes_nothing()


class MigrateSubProjectWalkTest(_RegistryCase):
    """§S6.1/AC6 — the sub-project walk: a sub-project's rename adds no follow-up; a nested
    repository's ``.env``, a nested governed project's, a ``.env`` below a sub-project's, one
    under a skipped directory, and one recording no ``PROJECT_TOKEN`` are each untouched and
    unreported."""

    #: A ``.env`` the walk must not count: it would be renamed, and given the mode, if it did.
    PLANTED = "PROJECT_TOKEN=planted\nORCHESTRATOR_LABEL=vidushi-planted\n"

    def setUp(self):
        super().setUp()
        self.init_project("mono", repo_shape=MONOREPO)

    def test_a_sub_projects_rename_adds_no_follow_up(self):
        original = self.env_of("a/.env")
        self.swap_line("a/.env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"), [renamed("a/.env")])
        self.assertEqual(axi.get("board_followups"), [], "§S6.2: a sub-project's adds none")
        self.assertNotIn("modelb-axi: note: the board still mirrors", err)
        self.assertEqual(self.env_of("a/.env"), original)

    def test_a_failed_write_reports_the_registry_repairs_already_made(self):
        """§S1.4 — the report so far: the root's rename and its follow-ups were written before
        the write of ``b/.env`` failed, so the exit-3 envelope carries them, and ``b``'s rename
        does not appear."""
        self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        before_b = self.swap_line("b/.env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        failing = self.target / "b" / ".env"
        real_write = scaffold.atomic_write

        def write_failing_at_b(path, data, mode=None):
            if Path(path) == failing:
                raise PermissionError(13, "Permission denied", str(path))
            return real_write(path, data, mode)

        with mock.patch.object(scaffold, "atomic_write", side_effect=write_failing_at_b):
            rc, axi, err = self.migrate_in_process()
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (3, VERB, False), f"stderr={err!r}")
        self.assertEqual((axi.get("registry"), axi.get("board_followups")),
                         ([renamed(".env")], board_followups(SOLO_LABEL)))
        self.assertEqual(self.env_of("b/.env"), before_b, "fixture: b's write failed")

    def test_the_walk_does_not_follow_a_symlinked_directory(self):
        """§S6.1 — a ``.env`` below the root only: one reached through a symlinked directory,
        outside the project, is neither read as a sub-project nor written."""
        outside = self.root / "outside"
        outside.mkdir()
        (outside / ".env").write_text(self.PLANTED, encoding="utf-8")
        (self.target / "sibling").symlink_to(outside, target_is_directory=True)
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"), [])
        self.assertEqual((outside / ".env").read_text(encoding="utf-8"), self.PLANTED)

    def test_envs_the_walk_does_not_count_are_untouched_and_unreported(self):
        nested_repo = self.target / "vendor" / "lib"
        repo_git(self.root, "init", "-q", "--separate-git-dir", str(self.root / "lib.git"),
                 str(nested_repo))
        self.assertTrue((nested_repo / ".git").is_file(), "fixture: a .git file")
        planted = {
            "vendor/lib/.env": self.PLANTED,
            "tools/inner/.env": "PROJECT_STACKS=python\n" + self.PLANTED,
            "a/deep/.env": self.PLANTED,
            "docs/.env": "OTHER=1\nORCHESTRATOR_LABEL=vidushi-planted\n",
            "node_modules/pkg/.env": self.PLANTED,
            "target/out/.env": self.PLANTED,
            ".cache/x/.env": self.PLANTED,
            ".worktrees/cr/.env": self.PLANTED,
        }
        for rel, text in planted.items():
            self.plant(rel, text)
        original_b = self.env_of("b/.env")
        self.swap_line("b/.env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assertEqual(axi.get("registry"), [renamed("b/.env")],
                         "the walk reaches a sub-project and nothing else")
        self.assertEqual(self.env_of("b/.env"), original_b)
        for rel, text in planted.items():
            with self.subTest(env=rel):
                self.assertEqual(self.env_of(rel), text, "§S6.1: never written")
                self.assertEqual([w for w in axi.get("warnings") or [] if rel in w], [],
                                 "§S6.1: never reported")


class MigrateVersionKeyTest(_RegistryCase):
    """§S5.3/AC5 — ``MODELB_VERSION`` written last, in place or appended; ``from_version``
    (``"unknown"`` when absent) and ``to_version``; equality, never an order; no entry, and no
    write, when it is already the installed version."""

    def test_an_up_to_date_project_reports_its_version_and_no_repair(self):
        axi = self.migrate_ok()
        self.assertEqual(
            {k: axi.get(k) for k in ("from_version", "to_version", "mode", "registry",
                                     "board_followups")},
            {"from_version": VERSION, "to_version": VERSION,
             "mode": {"value": "solo", "source": "recorded"}, "registry": [],
             "board_followups": []})

    def test_an_absent_version_is_appended_and_a_second_run_adds_nothing(self):
        aged = self.set_key(".env", VERSION_KEY, None)
        axi = self.migrate_ok()
        self.assertEqual((axi.get("from_version"), axi.get("to_version")), ("unknown", VERSION))
        self.assertEqual(axi.get("registry"), [version_set("unknown")])
        self.assertEqual(self.env_of(), aged + f"{VERSION_KEY}={VERSION}\n")
        written = self.state()
        second = self.migrate_ok()
        self.assertEqual((second.get("registry"), second.get("from_version")), ([], VERSION))
        self.assertEqual(self.state(), written, "a second run changes no byte")

    def test_a_recorded_version_that_differs_is_replaced_in_place_whatever_its_order(self):
        for old in ("0.0.1", "99.0.0"):
            with self.subTest(recorded=old):
                aged = self.set_key(".env", VERSION_KEY, old)
                axi = self.migrate_ok()
                self.assertEqual((axi.get("from_version"), axi.get("to_version")), (old, VERSION))
                self.assertEqual(axi.get("registry"), [version_set(old)])
                self.assertEqual(self.env_of(),
                                 aged.replace(f"{VERSION_KEY}={old}\n", f"{VERSION_KEY}={VERSION}\n"))

    def test_a_crlf_env_keeps_its_bytes_through_the_rename_the_mode_and_the_version(self):
        """§S5.3/§S6.1 — a ``\\r\\n`` root ``.env``: the rename and the version are replaced in
        place, the mode line takes the file's ending, and every other byte is kept."""
        self.set_key(".env", VERSION_KEY, "0.0.1")
        self.set_key(".env", MODE_KEY, None)
        aged = self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        (self.target / ".env").write_bytes(aged.replace("\n", "\r\n").encode("utf-8"))
        axi = self.migrate_ok("--yes", "--mode", "solo")
        self.assertEqual(axi.get("registry"),
                         [renamed(".env"), mode_added(".env", "solo"), version_set("0.0.1")])
        expected = with_mode_line(
            aged.replace(f"{RETIRED_KEY}={SOLO_LABEL}\n", f"{ORCHESTRATOR_KEY}={SOLO_LABEL}\n"),
            "solo").replace(f"{VERSION_KEY}=0.0.1\n", f"{VERSION_KEY}={VERSION}\n")
        self.assertEqual((self.target / ".env").read_bytes(),
                         expected.replace("\n", "\r\n").encode("utf-8"))

    def test_the_version_entry_comes_after_the_repairs(self):
        self.set_key(".env", VERSION_KEY, "0.0.1")
        self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        axi = self.migrate_ok()
        self.assertEqual(axi.get("registry"), [renamed(".env"), version_set("0.0.1")])

    def test_a_run_that_fails_during_the_writes_leaves_the_recorded_version(self):
        self.set_key(".env", VERSION_KEY, "0.0.1")
        shutil.rmtree(self.target / ".github" / "workflows")
        (self.target / ".github" / "workflows").write_text("not a directory\n", encoding="utf-8")
        rc, axi, err = self.migrate()
        self.assertEqual((rc, axi.get("ok")), (3, False), f"stderr={err!r}")
        self.assertEqual([ln for ln in self.env_of().splitlines() if ln.startswith(VERSION_KEY)],
                         [f"{VERSION_KEY}=0.0.1"], "§S1.6: the version is written last")


# ------------------------------------------------------------------ the dry run ----

#: The hook extension the aged project hand-modifies under a marker with the wrong digest.
SKIPPED_TS = ".pi/extensions/block-raw-git-flow.ts"
#: The legacy-headed extension of a guard the solo python project no longer renders: removed.
REMOVED_TS = f".pi/extensions/{MULTI_ONLY[0]}.ts"
#: The directories the aged project loses, so a real run makes each one again (§S2.1): the
#: agent definitions, a stack skill bundle, the permission policy, the hook instances and the
#: release workflow.
DRY_RUN_DIRS = (".pi/agents", ".agents/skills/crucible-report-python",
                ".pi/extensions/pi-permission-system", "hooks/instances", ".github")
#: The envelope fields a dry run reports differently from the real run (§S2.3), and ``project``,
#: which names the twin; ``warnings`` is compared apart, without the trust warning.
DRY_RUN_APART = ("project", "dry_run", "trust", "trust_write", "warnings")


class _DryRunCase(_RegistryCase):
    """The migrate sandbox with Pi's ``trust.json`` writer, the twin copy a real run is made on,
    and the project aged so that a real run has something to do in every placer (§S2.2)."""

    def write_trust(self, entries: dict) -> None:
        (self.agent_dir / "trust.json").write_text(json.dumps(entries) + "\n", encoding="utf-8")

    def twin(self) -> Path:
        """A byte-for-byte copy of the project, ``.git`` included, beside it."""
        twin = self.root / "twin"
        shutil.copytree(self.target, twin, symlinks=True)
        return twin

    def real_run_on(self, twin: Path) -> dict:
        rc, axi, err = self.run_verb(VERB, "--yes", cwd=twin)
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (0, VERB, True),
                         f"fixture: the real run on the twin succeeds; stderr={err!r}")
        self.assertIs(axi.get("dry_run"), False, "fixture: the twin's run is real")
        return axi

    def age_every_placer(self) -> dict:
        """§S8.1's aged project, every placer given work: the directories of
        :data:`DRY_RUN_DIRS`, ``.lean-ctx.toml`` and ``.gitignore`` deleted; the hook extensions
        and README under the legacy headers, one extension hand-modified and one legacy guard
        no longer rendered; ``ORCHESTRATOR_LABEL`` in place of ``WORKFLOW_ORCHESTRATOR``, no
        mode, no version; and the project absent from ``trust.json``. Returns the hook files
        a run adopts."""
        files = hook_files(rendered_commands(["python"], "solo"))
        adopted = [rel for rel in files
                   if not rel.startswith("hooks/instances/") and rel != SKIPPED_TS]
        self.age(adopted)
        self.plant(SKIPPED_TS, HOOK_MARKER_TS + "0" * 64 + "\n" + PLANTED_BODY)
        self.plant(REMOVED_TS, LEGACY_TS_HEADER + "\n" + PLANTED_BODY)
        for rel in DRY_RUN_DIRS:
            shutil.rmtree(self.target / rel)
        self.delete(".lean-ctx.toml", ".gitignore")
        self.set_key(".env", MODE_KEY, None)
        self.set_key(".env", VERSION_KEY, None)
        self.swap_line(".env", ORCHESTRATOR_KEY, f"{RETIRED_KEY}={SOLO_LABEL}\n")
        self.write_trust({})
        return {"adopted": adopted}

    @staticmethod
    def expected_plan(aged: dict) -> dict:
        """What a run of :meth:`age_every_placer`'s project does, beyond the written renders:
        each placer's report key, the ``.env`` repairs and ``MODELB_VERSION``, in order."""
        return {"adopted": aged["adopted"], "removed": [REMOVED_TS], "skipped": [SKIPPED_TS],
                "unmanaged": [], "gitignore": {"path": ".gitignore", "action": "created"},
                "release_workflow": "rendered",
                "registry": [renamed(".env"), mode_added(".env", "solo"),
                             version_set("unknown")],
                "board_followups": board_followups(SOLO_LABEL),
                "from_version": "unknown", "to_version": VERSION,
                "mode": {"value": "solo", "source": "inferred"},
                "warnings": [skip_warning(SKIPPED_TS)]}

    def dry_run(self) -> dict:
        """``migrate --dry-run`` on the project: it succeeds, and the project's file and
        directory set, every byte and ``trust.json`` are as they were (§S2.1, AC2)."""
        before = self.state()
        rc, axi, err = self.migrate("--dry-run")
        self.assertEqual(self.state(), before,
                         "§S2.1: a dry run writes no file, .env line, .gitignore change, "
                         "trust.json change or directory")
        self.dry_err = err
        return {"rc": rc, "axi": axi, "err": err}

    def assert_dry_ok(self, run: dict) -> dict:
        axi = run["axi"]
        self.assertEqual((run["rc"], axi.get("verb"), axi.get("ok")), (0, VERB, True),
                         f"§S2: the dry run succeeds with one migrate envelope; "
                         f"stderr={run['err']!r}")
        self.assertIs(axi.get("dry_run"), True, "§S2.3: dry_run is true")
        return axi

    def assert_envelope_is_the_real_runs(self, dry: dict, real: dict,
                                         trust_warning: str | None) -> None:
        """§S2.3/AC2 — every field equal apart from :data:`DRY_RUN_APART`; the warnings equal
        without the real run's one ``/trust`` warning, which the dry run never carries."""
        self.assertEqual({k: v for k, v in dry.items() if k not in DRY_RUN_APART},
                         {k: v for k, v in real.items() if k not in DRY_RUN_APART},
                         "§S2.3: the dry run's envelope is the one the real run prints")
        self.assertEqual(dry.get("warnings"),
                         [w for w in real.get("warnings") or [] if w != trust_warning],
                         "§S2.3: the warnings are the real run's, without the trust warning")
        if trust_warning is not None:
            self.assertNotIn(trust_warning, dry.get("warnings") or [])


class MigrateDryRunTest(_DryRunCase):
    """§S2/AC2 — ``--dry-run`` runs every check and render and writes nothing; its envelope is
    the real run's, made on a twin copy of the project, apart from ``dry_run: true`` and the
    trust step's honest difference."""

    def test_a_dry_run_of_an_aged_project_writes_nothing_and_reports_the_real_runs_envelope(self):
        aged = self.age_every_placer()
        self.assertEqual(project_trust.resolve_trust(self.target, self.agent_dir), "ask",
                         "fixture: the project is not trusted before the run")
        twin = self.twin()
        run = self.dry_run()
        real = self.real_run_on(twin)
        plan = self.expected_plan(aged)
        self.assertEqual({k: real.get(k) for k in plan}, plan,
                         "fixture: the real run has work in every placer")
        for rel in DRY_RUN_DIRS:
            with self.subTest(directory=rel):
                self.assertTrue((twin / rel).is_dir(),
                                f"fixture: the real run makes {rel} again, so the dry run "
                                "would have to make it")
                self.assertFalse((self.target / rel).exists(),
                                 "§S2.1: the dry run makes no directory")
        self.assertEqual((real.get("trust_write"), real.get("trust")), ("written", "trusted"),
                         "fixture: the real run's trust step writes")
        dry = self.assert_dry_ok(run)
        self.assertEqual(dry.get("project"), str(self.target))
        self.assertEqual((dry.get("trust_write"), dry.get("trust")), ("planned", "ask"),
                         "§S2.3: trust_write is planned, trust the state before the write")
        self.assert_envelope_is_the_real_runs(dry, real, trust_warning=None)

    def test_a_dry_run_reports_what_every_placer_would_do(self):
        aged = self.age_every_placer()
        dry = self.assert_dry_ok(self.dry_run())
        instances = [f"hooks/instances/{c}.toml" for c in rendered_commands(["python"], "solo")]
        written = dry.get("written") or []
        for rel in (AGENT_FILE, ".agents/skills/crucible-report-python/SKILL.md",
                    ".pi/extensions/pi-permission-system/config.json", ".lean-ctx.toml"):
            with self.subTest(render=rel):
                self.assertIn(rel, written, "§S2.2: agents' placers classify as a real run")
        self.assertEqual([rel for rel in written if rel.startswith("hooks/")], sorted(instances),
                         "§S2.2: the hook placer reports the missing instances written")
        self.assertEqual([rel for rel in written if rel.startswith(".github/")],
                         sorted(RENDERED_FILES), "§S2.2: _place_release_files' plan")
        plan = self.expected_plan(aged)
        self.assertEqual(
            {k: dry.get(k) for k in plan}, plan,
            "§S2.2/§S2.3: each placer, the .env repairs and MODELB_VERSION reported, unwritten")

    def test_a_dry_run_reports_the_trust_state_before_the_write_without_the_trust_warning(self):
        # The real run is made on the project itself, after the dry run, never on a twin: the
        # permission policy names the project's absolute root, so a twin's copy differs.
        self.write_trust({str(self.target): False})
        before = self.state()
        run = self.dry_run()
        self.assertEqual(self.state(), before,
                         "§S2.1: the dry run left the project and trust.json unchanged")
        real = self.real_run_on(self.target)
        self.assertEqual(
            (real.get("trust_write"), real.get("trust"), real.get("warnings")),
            ("left", "untrusted", [project_trust.LEFT_WARNING]),
            "fixture: the real run leaves the saved false and carries the /trust warning")
        dry = self.assert_dry_ok(run)
        self.assertEqual((dry.get("trust_write"), dry.get("trust"), dry.get("warnings")),
                         ("planned", "untrusted", []),
                         "§S2.3: planned, the current state, and no /trust warning")
        self.assertNotIn("/trust", self.dry_err, "§S2.3: no /trust warning on stderr")
        self.assert_envelope_is_the_real_runs(dry, real,
                                              trust_warning=project_trust.LEFT_WARNING)

    def test_a_dry_run_then_a_real_run_then_a_second_real_run(self):
        self.age_every_placer()
        dry = self.assert_dry_ok(self.dry_run())
        real = self.migrate_ok()
        self.assert_envelope_is_the_real_runs(dry, real, trust_warning=None)
        settled = self.state()
        again = self.assert_dry_ok(self.dry_run())
        self.assertEqual(
            {k: again.get(k) for k in ("written", "adopted", "removed", "skipped", "registry",
                                       "board_followups", "gitignore", "trust_write", "trust")},
            {"written": [], "adopted": [], "removed": [], "skipped": [SKIPPED_TS],
             "registry": [], "board_followups": [],
             "gitignore": {"path": ".gitignore", "action": "unchanged"},
             "trust_write": "planned", "trust": "trusted"},
            "§S2.3: a dry run of a migrated project plans nothing")
        second = self.migrate_ok()
        self.assert_envelope_is_the_real_runs(again, second, trust_warning=None)
        self.assertEqual(self.state(), settled, "a second real run changes no byte")

    def test_a_dry_run_still_refuses_before_writing(self):
        (self.store() / "block-raw-git-flow").unlink()
        self.assert_refused_writing_nothing(
            store_unusable_message(self.store(), "block-raw-git-flow"), "--dry-run")

    def test_a_dry_run_stays_offline(self):
        self.age_every_placer()
        self.assert_dry_ok(self.dry_run())
        self.assertFalse(self.client_log.exists(), "§S1.5: a dry run runs no Crucible client")
        commands = {git_subcommand(json.loads(line)["argv"])
                    for line in self.git_log.read_text(encoding="utf-8").splitlines()}
        self.assertEqual(commands, READ_ONLY_GIT,
                         "§S1.5: git rev-parse and git ls-files only")


class MigrateDryRunNeverPromptsTest(_DryRunCase):
    """§S2.4/§S6.3/AC2 — a dry run with a TTY on stdin never prompts and never reads stdin; it
    applies ``--yes``'s mode rule, and reports the mode it would write."""

    STDIN = "n\nunread\n"

    def dry_in_process(self, *args: str) -> tuple[int, dict, str]:
        before = self.state()
        rc, axi, err = self.migrate_in_process("--dry-run", *args, stdin=self.STDIN)
        self.assertEqual(self.state(), before, "§S2.1: a dry run writes nothing")
        self.assertEqual(self.stdin.read(), self.STDIN, "§S2.4: stdin is never read")
        self.assert_no_prompt(err)
        return rc, axi, err

    def assert_dry_mode(self, rc: int, axi: dict, err: str, value: str, source: str) -> None:
        self.assertEqual((rc, axi.get("ok"), axi.get("dry_run")), (0, True, True),
                         f"stderr={err!r}")
        self.assertEqual((axi.get("mode"), axi.get("registry")),
                         ({"value": value, "source": source}, [mode_added(".env", value)]),
                         "§S2.3: the mode entry is reported, not written")

    def test_a_clear_solo_inference_is_reported_without_a_prompt(self):
        self.mode_project("solo", "solo")
        self.assert_dry_mode(*self.dry_in_process(), "solo", "inferred")

    def test_a_multi_inference_is_refused_without_a_prompt(self):
        self.mode_project("multi", "multi")
        rc, axi, err = self.dry_in_process()
        self.assert_refused(rc, axi, err, multi_refusal(f"{PREFIX_MULTI}; {HOOKS_MULTI}"))

    def test_an_unclear_inference_is_refused_without_a_prompt(self):
        self.mode_project("solo", "multi")
        rc, axi, err = self.dry_in_process()
        self.assert_refused(rc, axi, err, unclear_refusal(f"{PREFIX_SOLO}; {HOOKS_MULTI}"))

    def test_a_mode_flag_is_reported_with_source_flag(self):
        self.mode_project("multi", "multi")
        self.assert_dry_mode(*self.dry_in_process("--mode", "multi:2"), "multi:2", "flag")


# ------------------------------------------------------------------ the visibility key ----

#: CR-MDB-115 §S1 — the registry key recording the project's visibility.
VISIBILITY_KEY = "PROJECT_VISIBILITY"


def visibility_added(value: str) -> dict:
    """CR-MDB-115 §S2 — the ``registry`` entry of a visibility written to the root ``.env``, in
    the shape of every other entry (``from`` and ``to`` null, as an added mode's)."""
    return {"file": ".env", "key": VISIBILITY_KEY, "action": "added", "from": None, "to": None,
            "value": value}


# MIGRATED at CR-MDB-115 (VERIFY N5): the refusal names the command that changes the value (was
# visibility_refusal(value), ending at "recorded visibility").
def visibility_refusal(value: str, requested: str) -> str:
    """CR-MDB-115 §S2 — a ``--visibility`` that differs from the recorded value, refused as a
    recorded mode is (:func:`recorded_refusal`), naming the command that changes it."""
    return (f".env records {VISIBILITY_KEY}={value}; migrate does not change a recorded "
            f"visibility: run `modelb-axi release-workflow --visibility {requested}`")


def with_visibility_line(text: str, value: str) -> str:
    """CR-MDB-115 §S2 — ``text`` as ``migrate`` writes a visibility into it: the line directly
    after the ``RELEASE_TARGETS`` line, or appended when there is none."""
    lines = text.splitlines(keepends=True)
    at = next((i + 1 for i, line in enumerate(lines) if line.startswith("RELEASE_TARGETS=")),
              len(lines))
    return "".join(lines[:at] + [f"{VISIBILITY_KEY}={value}\n"] + lines[at:])


class WithVisibilityLineProofTest(unittest.TestCase):
    """The expected-text helper, proved on samples: the line goes directly after
    ``RELEASE_TARGETS``, else at the end, and no other byte moves."""

    def test_the_line_goes_directly_after_release_targets(self):
        self.assertEqual(with_visibility_line("A=1\nRELEASE_TARGETS=\nB=2\n", "public"),
                         "A=1\nRELEASE_TARGETS=\nPROJECT_VISIBILITY=public\nB=2\n")

    def test_without_release_targets_the_line_is_appended(self):
        self.assertEqual(with_visibility_line("A=1\nB=2\n", "private"),
                         "A=1\nB=2\nPROJECT_VISIBILITY=private\n")


class MigrateVisibilityTest(GhFixtureAnswers, _RegistryCase):
    """CR-MDB-115 §S1/§S2 (AC3) — a missing ``PROJECT_VISIBILITY`` is settled (the flag, then
    ``gh``, then ``private``) and written to the root ``.env`` only, after ``RELEASE_TARGETS`` or
    appended; the envelope's ``visibility: {value, source}`` and ``registry`` entry; a recorded
    key never changed and a differing flag refused; no ``gh`` and no ``git remote`` when the key
    is recorded or the flag given; ``--dry-run`` writes nothing. Every run's ``PATH`` is the gh
    sandbox's one directory (a logging ``git``, ``python3``, the ``gh`` stub): the real ``gh`` is
    unreachable."""

    def setUp(self):
        super().setUp()
        self.stub = self.root / "gh-stub"
        self.stub.mkdir()
        self.gh_log = self.stub / "gh.log"
        self.gh_fixture = self.stub / "gh.json"
        self.sandbox_git_log = self.stub / "git.log"
        self.bin = gh_sandbox_bin(self.stub / "bin", gh_log=self.gh_log,
                                  gh_fixture=self.gh_fixture, git_log=self.sandbox_git_log)
        self.answer_with(gh_visibility_answer("PUBLIC"))

    def add_origin(self, url: str = VISIBILITY_ORIGIN) -> None:
        repo_git(self.target, "remote", "add", "origin", url)

    def migrate_sandboxed(self, *args: str) -> tuple[int, dict, str]:
        """``python -m modelb_axi migrate <args>`` from the project, ``PATH`` the sandbox's."""
        self.gh_log.unlink(missing_ok=True)
        self.sandbox_git_log.unlink(missing_ok=True)
        env = dict(os.environ)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing if existing else "")
        env.update(GIT_ISOLATION_ENV)
        env.update({"HOME": str(self.home), "MODELB_HOME": str(self.modelb_home),
                    "XDG_DATA_HOME": str(self.xdg), AGENT_DIR_ENV: str(self.agent_dir),
                    "PATH": str(self.bin)})
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", VERB, *args], cwd=str(self.target), env=env,
            capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        return result.returncode, decode_axi(result.stdout), result.stderr

    def migrated(self, *args: str) -> dict:
        rc, axi, err = self.migrate_sandboxed(*args)
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (0, VERB, True),
                         f"the run succeeds; stderr={err!r}")
        return axi

    def git_remote_calls(self) -> list:
        return [entry["argv"] for entry in logged_lines(self.sandbox_git_log)
                if git_subcommand(entry["argv"]) == "remote"]

    def absent(self) -> str:
        """The project with no ``PROJECT_VISIBILITY``; returns its root ``.env``."""
        return self.set_key(".env", VISIBILITY_KEY, None)

    def assert_written(self, axi: dict, before: str, value: str, source: str) -> None:
        self.assertEqual(axi.get("visibility"), {"value": value, "source": source},
                         "§S2: the envelope's visibility")
        self.assertEqual(axi.get("registry"), [visibility_added(value)],
                         "§S2: the one entry of the key written")
        self.assertEqual(self.env_of(), with_visibility_line(before, value),
                         "§S2: the line goes directly after RELEASE_TARGETS, every other byte kept")

    def test_a_missing_key_is_settled_through_gh_and_written_after_release_targets(self):
        self.add_origin()
        for answer, value in (("PUBLIC", "public"), ("PRIVATE", "private"),
                              ("INTERNAL", "private")):
            with self.subTest(gh=answer):
                before = self.absent()
                self.answer_with(gh_visibility_answer(answer))
                axi = self.migrated()
                self.assertEqual(logged_lines(self.gh_log), [GH_VISIBILITY_ARGV],
                                 "§S1: one `gh repo view <owner>/<repo> --json visibility`")
                self.assert_written(axi, before, value, "gh")
                self.assertEqual(self.git_remote_calls(), [["remote", "get-url", "origin"]])

    def test_a_gh_failure_writes_private_by_default_and_warns(self):
        self.add_origin()
        before = self.absent()
        self.answer_with(GH_NOT_FOUND)
        rc, axi, err = self.migrate_sandboxed()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err!r}")
        self.assert_written(axi, before, "private", "default")
        message = f"{VISIBILITY_DEFAULT_WARNING}{GH_VISIBILITY_CALL} exited 1"
        self.assertEqual([w for w in axi.get("warnings") or []
                          if w.startswith(VISIBILITY_DEFAULT_WARNING)], [message],
                         "§S1: one warning naming the reason")
        self.assertIn(f"modelb-axi: warning: {message}\n", err)

    def test_no_origin_writes_private_by_default_and_runs_no_gh(self):
        before = self.absent()
        axi = self.migrated()
        self.assertEqual(logged_lines(self.gh_log), [], "§S1: no GitHub origin, no gh")
        self.assert_written(axi, before, "private", "default")

    def test_without_release_targets_the_line_is_appended(self):
        self.add_origin()
        self.set_key(".env", "RELEASE_TARGETS", None)
        before = self.absent()
        axi = self.migrated()
        self.assert_written(axi, before, "public", "gh")
        self.assertTrue(self.env_of().endswith(f"{VISIBILITY_KEY}=public\n"),
                        "§S2: appended when there is no RELEASE_TARGETS line")

    def test_the_key_is_written_to_the_root_env_only(self):
        self.init_project("mono", repo_shape=MONOREPO)
        subs = {rel: self.env_of(rel) for rel in ("a/.env", "b/.env")}
        before = self.absent()
        axi = self.migrated()
        self.assert_written(axi, before, "private", "default")
        for rel, text in subs.items():
            with self.subTest(env=rel):
                self.assertEqual(self.env_of(rel), text, "§S2: a sub-project's .env is untouched")

    def test_the_flag_settles_a_missing_key_with_no_gh_and_no_git_remote(self):
        self.add_origin()
        before = self.absent()
        axi = self.migrated("--visibility", "public")
        self.assert_written(axi, before, "public", "flag")
        self.assertEqual((logged_lines(self.gh_log), self.git_remote_calls()), ([], []),
                         "§S2: the flag given, no gh and no git remote run")

    def test_a_recorded_key_is_kept_with_no_gh_and_no_git_remote(self):
        self.add_origin()
        for value in ("public", "private"):
            with self.subTest(recorded=value):
                self.set_key(".env", VISIBILITY_KEY, value)
                before = self.state()
                axi = self.migrated()
                self.assertEqual((axi.get("visibility"), axi.get("registry")),
                                 ({"value": value, "source": "recorded"}, []))
                self.assertEqual(self.state()["project"][".env"], before["project"][".env"],
                                 "§S2: a recorded key is never changed")
                self.assertEqual((logged_lines(self.gh_log), self.git_remote_calls()), ([], []),
                                 "§S2: the key recorded, no gh and no git remote run")

    def test_a_flag_equal_to_the_recorded_key_is_accepted(self):
        self.set_key(".env", VISIBILITY_KEY, "private")
        before = self.env_of()
        axi = self.migrated("--visibility", "private")
        self.assertEqual((axi.get("visibility"), axi.get("registry")),
                         ({"value": "private", "source": "recorded"}, []))
        self.assertEqual(self.env_of(), before)

    def test_a_flag_that_differs_from_the_recorded_key_is_refused(self):
        self.add_origin()
        self.set_key(".env", VISIBILITY_KEY, "private")
        before = self.state()
        rc, axi, err = self.migrate_sandboxed("--visibility", "public")
        self.assert_refused(rc, axi, err, visibility_refusal("private", "public"))
        self.assertEqual(self.state(), before, "§S2: a refusal writes nothing")
        self.assertEqual((logged_lines(self.gh_log), self.git_remote_calls()), ([], []))

    def test_an_invalid_flag_is_refused_writing_nothing(self):
        before_env = self.absent()
        before = self.state()
        rc, axi, err = self.migrate_sandboxed("--visibility", "internal")
        self.assertEqual((rc, axi.get("verb"), axi.get("ok")), (2, VERB, False),
                         f"§S1: only public or private; stderr={err!r}")
        warnings = axi.get("warnings") or []
        self.assertEqual(len(warnings), 1, f"one refusal; {warnings!r}")
        self.assertTrue(warnings[0].startswith(f"{VISIBILITY_KEY} (--visibility): value 'internal' "),
                        f"§S1: the visibility rule's refusal, named by key and flag; {warnings!r}")
        self.assertEqual(self.state(), before)
        self.assertEqual(self.env_of(), before_env)

    def test_an_invalid_recorded_key_is_refused_writing_nothing(self):
        # As a recorded mode is: the rule's refusal, named by the key and .env; no targets
        # recorded, so the render would not catch it.
        self.add_origin()
        self.set_key(".env", "RELEASE_TARGETS", None)
        for value in ("Public", "internal"):
            with self.subTest(recorded=value):
                self.set_key(".env", VISIBILITY_KEY, value)
                before = self.state()
                rc, axi, err = self.migrate_sandboxed()
                self.assert_refused(
                    rc, axi, err,
                    f"{VISIBILITY_KEY} (.env): value {value!r} must be public or private")
                self.assertEqual(self.state(), before, "§S2: a refusal writes nothing")
                self.assertEqual(logged_lines(self.gh_log), [], "a recorded key runs no gh")

    def test_a_dry_run_settles_and_reports_and_writes_nothing(self):
        self.add_origin()
        self.absent()
        before = self.state()
        axi = self.migrated("--dry-run")
        self.assertEqual((axi.get("dry_run"), axi.get("visibility"), axi.get("registry")),
                         (True, {"value": "public", "source": "gh"}, [visibility_added("public")]),
                         "§S2: the value settled and the entry reported, not written")
        self.assertEqual(self.state(), before, "§S2: --dry-run writes nothing")


# ------------------------------------------------------- the production branch ----

#: git's empty tree: a commit over it needs nothing staged.
_EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def production_branch_added(value: str) -> dict:
    """CR-MDB-123 §S3.3 -- the ``registry`` entry of a production branch written to the root
    ``.env``, in the shape of every other added key's (:func:`visibility_added`)."""
    return {"file": ".env", "key": PRODUCTION_BRANCH_KEY, "action": "added", "from": None,
            "to": None, "value": value}


def with_branches(repo: Path, *names: str) -> None:
    """Point each of ``names`` at one commit over the empty tree in ``repo``, leaving ``HEAD``,
    the index and the working tree as they are."""
    sha = repo_git(repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                   "commit-tree", _EMPTY_TREE, "-m", "fixture")
    for name in names:
        repo_git(repo, "update-ref", f"refs/heads/{name}", sha)


class MigrateProductionBranchTest(_RegistryCase):
    """CR-MDB-123 §S3.3 (AC3) -- a root ``.env`` without ``PRODUCTION_BRANCH`` gains the line,
    derived as ``init`` derives it (git flow's ``gitflow.branch.master``, else ``main`` when a
    ``main`` branch exists and ``master`` does not, else ``master``), and the envelope's
    ``registry`` names it; every other byte of ``.env`` is kept and the release workflow is
    rendered by the value; a recorded line is kept as it is."""

    def absent(self) -> str:
        """The project with no ``PRODUCTION_BRANCH``; returns its root ``.env``."""
        return self.set_key(".env", PRODUCTION_BRANCH_KEY, None)

    def branch_lines(self) -> list[str]:
        return [ln for ln in self.env_of().splitlines(keepends=True)
                if ln.startswith(PRODUCTION_BRANCH_KEY + "=")]

    def release_text(self) -> str:
        return (self.target / RELEASE_YML).read_text(encoding="utf-8")

    def todays_release(self) -> str:
        return render_files(["python"], [], scaffold._workflow_sources(self.modelb_home))[RELEASE_YML]

    def assert_added(self, value: str) -> None:
        before = self.absent()
        axi = self.migrate_ok()
        self.assertEqual(axi.get("registry"), [production_branch_added(value)],
                         "§S3.3: the one entry of the line added, reported")
        self.assertEqual(self.branch_lines(), [f"{PRODUCTION_BRANCH_KEY}={value}\n"],
                         f"§S3.3: the line records {value}")
        self.assertEqual("".join(ln for ln in self.env_of().splitlines(keepends=True)
                                 if not ln.startswith(PRODUCTION_BRANCH_KEY + "=")), before,
                         "§S3.3: every other byte of .env is kept")
        self.assertEqual(self.release_text(), on_production_branch(self.todays_release(), value),
                         f"§S3.2: the release workflow is rendered for {value}")

    def test_a_missing_line_takes_git_flows_production_branch_first(self):
        # master exists, so the branch rule alone would give master: git flow's value wins.
        with_branches(self.target, "master", "main")
        init_git_flow(self.target, master="main")
        self.assert_added("main")
        self.assertNotIn("master", self.release_text(), "AC3: no master in release.yml")

    def test_without_git_flow_a_main_branch_and_no_master_gives_main(self):
        with_branches(self.target, "main")
        self.assert_added("main")

    def test_otherwise_a_missing_line_gets_master(self):
        for label, branches in (("no branch", ()), ("master", ("master",)),
                                ("main and master", ("main", "master"))):
            with self.subTest(branches=label):
                with_branches(self.target, *branches)
                self.assert_added(DEFAULT_PRODUCTION_BRANCH)
                self.assertEqual(self.release_text(), self.todays_release(),
                                 "§S3.2: master renders today's workflow byte for byte")

    def test_a_recorded_line_is_kept_and_rendered_whatever_the_branches(self):
        with_branches(self.target, "master")
        text = self.set_key(".env", PRODUCTION_BRANCH_KEY, "main")
        axi = self.migrate_ok()
        self.assertEqual(axi.get("registry"), [], "§S3.3: a recorded line is not re-derived")
        self.assertEqual(self.env_of(), text, "§S3.3: .env is kept byte for byte")
        self.assertEqual(self.release_text(), on_production_branch(self.todays_release(), "main"),
                         "§S3.2: the release workflow is rendered by the recorded value")

    def test_a_dry_run_reports_the_line_and_writes_nothing(self):
        with_branches(self.target, "main")
        self.absent()
        before = self.state()
        axi = self.migrate_ok("--dry-run")
        self.assertEqual((axi.get("dry_run"), axi.get("registry")),
                         (True, [production_branch_added("main")]),
                         "§S3.3: the line derived and reported, not written")
        self.assertEqual(self.state(), before, "--dry-run writes nothing")


# ------------------------------------------------------- the no-bash extension ----

class MigrateNoBashExtensionTest(_MigrateCase):
    """CR-MDB-121 §S2 (AC2): ``migrate`` places the owned extension that removes Pi's ``bash``
    in a lean-ctx project and reports it; a re-run is unchanged; without lean-ctx it places none,
    removes an intact copy and reports the removal, and skips a hand-modified copy, leaving it,
    until ``--force-managed`` removes it."""

    def setUp(self):
        super().setUp()
        self.extension = self.target / NO_BASH_EXTENSION_REL

    def assert_reported_once(self, axi: dict, bucket: str | None) -> None:
        """The extension sits in ``bucket`` exactly once and in no other file list (``None``:
        in none of them)."""
        for key in FILE_REPORT_KEYS:
            listed = axi.get(key) or []
            with self.subTest(bucket=key):
                self.assertEqual(listed.count(NO_BASH_EXTENSION_REL), 1 if key == bucket else 0,
                                 f"§S2: {NO_BASH_EXTENSION_REL} is reported in `{bucket}` only; "
                                 f"{key}={listed!r}")

    def placed(self) -> str:
        """Run ``migrate`` with lean-ctx present and return the extension it leaves."""
        self.migrate_ok()
        self.assertTrue(self.extension.is_file(),
                        f"§S2: a lean-ctx project gets {NO_BASH_EXTENSION_REL}")
        return self.extension.read_text(encoding="utf-8")

    def lean_ctx_absent(self) -> None:
        self.install_with(**{"lean-ctx": "absent"})

    def test_a_lean_ctx_project_without_the_extension_gets_it_written(self):
        self.extension.unlink(missing_ok=True)
        axi = self.migrate_ok()
        self.assertTrue(self.extension.is_file(),
                        f"§S2: migrate places {NO_BASH_EXTENSION_REL} in a lean-ctx project")
        self.assertEqual(no_bash_extension_problems(self.extension.read_text(encoding="utf-8")),
                         [], "§S2: Model B's marker over a body that removes exactly bash")
        self.assert_reported_once(axi, "written")

    def test_a_rerun_reports_the_extension_unchanged_and_leaves_it_byte_identical(self):
        text = self.placed()
        again = self.migrate_ok()
        self.assertEqual(self.extension.read_text(encoding="utf-8"), text,
                         "AC2: a re-run is unchanged")
        self.assert_reported_once(again, "unchanged")

    def test_without_lean_ctx_migrate_removes_an_intact_copy_and_reports_it_removed(self):
        self.placed()
        self.lean_ctx_absent()
        axi = self.migrate_ok()
        self.assertFalse(self.extension.exists(),
                         "AC2: migrate removes an intact copy from a project without lean-ctx")
        self.assert_reported_once(axi, "removed")
        self.assertEqual(self.migrate_ok().get("removed"), [],
                         "a second run has nothing left to remove")

    def test_without_lean_ctx_migrate_places_no_extension(self):
        self.extension.unlink(missing_ok=True)
        self.lean_ctx_absent()
        axi = self.migrate_ok()
        self.assertFalse(self.extension.exists(),
                         "§S2: without lean-ctx migrate places no extension")
        self.assert_reported_once(axi, None)

    def test_a_hand_modified_copy_is_skipped_and_left_then_rewritten_when_forced(self):
        text = self.placed()
        edited = text + "// a hand edit\n"
        self.extension.write_text(edited, encoding="utf-8")
        axi = self.migrate_ok()
        self.assertEqual(self.extension.read_bytes(), edited.encode("utf-8"),
                         "§S2: a hand-modified copy is left byte-identical")
        self.assert_reported_once(axi, "skipped")
        forced = self.migrate_ok("--force-managed")
        self.assertEqual(self.extension.read_text(encoding="utf-8"), text,
                         "§S2: --force-managed rewrites it to the render")
        self.assert_reported_once(forced, "written")

    def test_without_lean_ctx_a_hand_modified_copy_is_skipped_until_forced_removes_it(self):
        edited = self.placed() + "// a hand edit\n"
        self.extension.write_text(edited, encoding="utf-8")
        self.lean_ctx_absent()
        axi = self.migrate_ok()
        self.assertEqual(self.extension.read_bytes(), edited.encode("utf-8"),
                         "§S2: a hand-modified copy is left, not removed")
        self.assert_reported_once(axi, "skipped")
        forced = self.migrate_ok("--force-managed")
        self.assertFalse(self.extension.exists(), "§S2: --force-managed removes it")
        self.assert_reported_once(forced, "removed")


if __name__ == "__main__":
    unittest.main()
