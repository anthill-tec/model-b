"""``modelb-axi migrate`` brings a governed project up to the installed Model B.

Contract: ``docs/changes/CR-MDB-082-migrate-updates-a-governed-project.md`` — §S1 (the verb, its
refusals, its envelope, offline and no commit) and §S4 (the renders it shares with ``agents`` and
``release-workflow``); AC1 and AC4. The hook wiring (§S3), the version key and the registry repairs
(§S5, §S6) and ``--dry-run`` (§S2) are not asserted here.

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
  (§S1.5, §S8.1).

Isolation: the project is created by an in-process ``run_init`` (python, solo, no release target)
in the sandbox of ``tests.test_project_setup_section``; every verb runs as ``python -m modelb_axi``
in a subprocess with ``MODELB_HOME``, ``XDG_DATA_HOME``, ``HOME`` and ``PI_CODING_AGENT_DIR``
pinned under the sandbox, and a logging ``git`` first on ``PATH``. Cycle 1 of the CR leaves the
hook wiring alone, so the file report is compared with the hook wiring left out
(:func:`without_hook_wiring`): §S3's own tests own those paths.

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

from modelb_axi import cli, scaffold
from tests import test_project_setup_section as _setup
from tests._helpers import (
    GIT_ISOLATION_ENV,
    client_source,
    decode_axi,
    git_repo,
    logging_git,
    repo_git,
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
    ``.pi/extensions/<command>.ts`` files — in their order."""
    kept = []
    for rel in paths:
        parts = rel.split("/")
        if parts[0] == "hooks":
            continue
        if parts[:2] == [".pi", "extensions"] and len(parts) == 3 and rel.endswith(".ts"):
            continue
        kept.append(rel)
    return kept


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

    def test_stacks_is_not_an_option_of_migrate(self):
        self.parse(VERB)  # the subcommand exists, so the refusal below is the flag's
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            cli._build_parser().parse_args([VERB, "--stacks", "python"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("unrecognized arguments: --stacks python", err.getvalue(),
                      "§S4.1: migrate reads PROJECT_STACKS and takes no --stacks")


# ------------------------------------------------------------------ the sandbox ----

class _MigrateCase(_setup._Case):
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
        (self.home / CRUCIBLE_MANIFEST_RELPATH).write_text(json.dumps({
            "version": "0.0.0-sandbox", "config": str(self.home / ".crucible" / "crucible.toml"),
            "clients": {"python": str(self.client)},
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

    def test_git_runs_only_rev_parse_and_ls_files(self):
        self.delete(AGENT_FILE)
        self.migrate_ok()
        self.assertEqual(set(self.git_subcommands()), READ_ONLY_GIT,
                         "§S1.5: git rev-parse and git ls-files only, as agents runs them")
        self.assertEqual(repo_git(self.target, "rev-list", "--all", "--count"), "0",
                         "§S1.5: migrate never commits")

    def test_the_git_subcommand_reader_skips_global_options(self):
        self.assertEqual(
            [git_subcommand(["-C", "/p", "rev-parse", "--git-dir"]),
             git_subcommand(["-c", "user.name=x", "-C", "/p", "commit", "-m", "m"]),
             git_subcommand(["--no-pager", "ls-files"]), git_subcommand(["-C", "/p"])],
            ["rev-parse", "commit", "ls-files", None])


if __name__ == "__main__":
    unittest.main()
