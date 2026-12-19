"""The installer deploys only the user-scope set (CR-MDB-120 §S1, AC1).

Model B's per-project bundles -- each ``crucible-report-<stack>`` and
``code-health`` -- are rendered into the project, never deployed at user
scope. An installer run into a sandboxed target root, for any stack
selection:

- deploys each user-scope bundle (the user's ruling 1: ``model-b``,
  ``bootstrap``, ``shutdown``, ``crucible``, ``crucible-register``,
  ``cr-authoring``, ``gap-analysis``, ``git-workflow``, ``chrome-ui-relay``)
  into ``<target>/.agents/skills/`` and records it in ``install.toml``;
- deploys, and records, no ``crucible-report-*`` and no ``code-health``.

Over a prior manifest that recorded ``crucible-report-python`` and
``code-health`` (as an earlier installer deployed them):

- a plain run (scaffold mode, ``already_installed``) lists their files as
  ``retired``, with the ``--reinstall`` re-run;
- a ``--reinstall`` removes them when unchanged, through the existing prune,
  and keeps a hand-modified one with a warning naming it.

Test shape (PRD D6, 2026-12-06): presence and absence only -- never an exact
list of bundles, never a sentence of the warning's prose. A per-project
bundle is one ``generator/project-bundles.toml`` declares, read through
``tests._helpers.is_per_project_bundle``.

Isolation (NON-NEGOTIABLE): the sandbox of ``tests.test_installer_prune``
pins ``HOME``, ``PATH``, ``MODELB_HOME``, ``XDG_DATA_HOME`` and
``PI_CODING_AGENT_DIR`` and deploys only under a temp target root.

The installer removes the historical definitions (CR-MDB-120 §S3, AC4).
The frozen 1.0.0 set of ``<stack>-<role>-agent.md`` names is removed from
Pi's global agent directory -- ``$PI_CODING_AGENT_DIR/agents/``, else
``~/.pi/agent/agents/`` -- only when that variable is set explicitly or the
target root is the home directory (the user's ruling 5). Each file is first
copied into a new per-run backup directory under ``MODELB_HOME``, a symlink
as a link, then removed; a file that cannot be backed up is kept with a
warning. The installed envelope carries ``historical_removed``,
``historical_kept`` and ``historical_backup`` (a path, or null when nothing
was backed up). A plain run (scaffold mode) reports a historical definition
still present, with the ``--reinstall`` re-run, and removes nothing; the
interactive installer's plan, shown before the proceed prompt, names each
file it will remove. The frozen set is data these tests exercise -- a few of
its names -- never a list they pin.

Stdlib only.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import historical
from tests._helpers import SKILLS_SRC, PruneSandboxCase, store_bundles
from tests._helpers import decode_axi as _decode
from tests._helpers import is_per_project_bundle as _is_per_project_bundle
from tests.pi_capability_sandbox import AGENT_DIR_ENV, make_provisioned_agent_dir
from tests.scripted_terminal import (
    PROCEED_PROMPT,
    last_line,
    make_responder,
    run_installer_interactive,
)
from tests.test_installer_stack_selection import ALL_STACKS

#: The user-scope set (CR-MDB-120, the user's ruling 1), each checked for presence.
USER_SCOPE_BUNDLES = (
    "model-b", "bootstrap", "shutdown", "crucible", "crucible-register",
    "cr-authoring", "gap-analysis", "git-workflow", "chrome-ui-relay",
)
#: The per-project bundles a prior manifest records in the upgrade fixtures.
MOVED_BUNDLES = ("crucible-report-python", "code-health")
MOVED_REPORT_SKILL = ".agents/skills/crucible-report-python/SKILL.md"
CODE_HEALTH_SKILL = ".agents/skills/code-health/SKILL.md"


class UserScopeSetDeployTest(PruneSandboxCase):
    """AC1: for any stack selection the installer deploys, and records, each
    user-scope bundle and no per-project one."""

    def _store_bundles(self) -> set[str]:
        return store_bundles(self.target_root)

    def _recorded_bundles(self) -> set[str]:
        return {path.split("/")[2] for path in self.manifest_paths()
                if path.startswith(".agents/skills/") and path.count("/") >= 3}

    def _assert_user_scope_set_only(self, *stack_args):
        self.install(*stack_args)
        for bundle in USER_SCOPE_BUNDLES:
            with self.subTest(bundle=bundle):
                skill = self.target_root / ".agents" / "skills" / bundle / "SKILL.md"
                self.assertTrue(skill.is_file(), f"AC1: {bundle} is deployed for {stack_args}")
                self.assertEqual(skill.read_bytes(),
                                 (SKILLS_SRC / bundle / "SKILL.md").read_bytes(),
                                 f"AC1: the deployed {bundle} is its source")
                self.assertIn(f".agents/skills/{bundle}/SKILL.md", self.manifest_paths(),
                              f"AC1: install.toml records {bundle}")
        deployed = sorted(b for b in self._store_bundles() if _is_per_project_bundle(b))
        self.assertEqual(deployed, [], f"AC1: no per-project bundle is deployed for "
                                       f"{stack_args}; found {deployed}")
        recorded = sorted(b for b in self._recorded_bundles() if _is_per_project_bundle(b))
        self.assertEqual(recorded, [], f"AC1: install.toml records no per-project bundle for "
                                       f"{stack_args}; found {recorded}")

    def test_python_selection_deploys_the_user_scope_set_and_no_python_report_bundle(self):
        self._assert_user_scope_set_only("--stacks", "python")

    def test_rust_selection_deploys_the_user_scope_set_and_neither_rust_bundle(self):
        self._assert_user_scope_set_only("--stacks", "rust")

    def test_quarkus_selection_deploys_the_user_scope_set_and_no_java_report_bundle(self):
        self._assert_user_scope_set_only("--stacks", "quarkus")

    def test_every_stack_named_deploys_the_user_scope_set_and_no_per_project_bundle(self):
        self._assert_user_scope_set_only("--stacks", ",".join(ALL_STACKS))

    def test_omitted_stacks_deploys_the_user_scope_set_and_no_per_project_bundle(self):
        self._assert_user_scope_set_only()


class _PriorManifestWithMovedBundlesCase(PruneSandboxCase):
    """An install for python and rust whose manifest also records every file
    of ``crucible-report-python`` and ``code-health``, deployed unchanged, as
    the installer before CR-MDB-120 wrote them (seeded where this one did not)."""

    def setUp(self):
        super().setUp()
        self.install("--stacks", "python,rust")
        self.moved = self.seed_prior_bundles(MOVED_BUNDLES)
        for rel in (MOVED_REPORT_SKILL, CODE_HEALTH_SKILL):
            self.assertIn(rel, self.moved, f"fixture: {rel} is seeded")
            self.assertIn(rel, self.manifest_paths(), f"fixture: {rel} is recorded")


class MovedBundlesRetiredReportTest(_PriorManifestWithMovedBundlesCase):
    """AC1: a plain run after the upgrade (scaffold mode) lists the moved
    bundles' unchanged files as ``retired``, with the ``--reinstall`` re-run."""

    def test_plain_run_lists_every_moved_file_as_retired(self):
        result, axi = self.run_bare()
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        self.assertEqual(axi.get("outcome"), "already_installed", f"axi={axi!r}")
        retired = axi.get("retired")
        if not isinstance(retired, list):
            self.fail(f"AC1: the already_installed envelope carries a `retired` list; axi={axi!r}")
        missing = sorted(self.moved - set(retired))
        self.assertEqual(missing, [], f"AC1: every unchanged moved file is retired; "
                                      f"missing {missing}; axi={axi!r}")
        for state in ("stale", "hand_modified", "kept"):
            with self.subTest(state=state):
                listed = sorted(set(axi.get(state) or []) & self.moved)
                self.assertEqual(listed, [], f"AC1: a moved file is never {state}")
        self.assertEqual(axi.get("freshness"), "outdated", f"axi={axi!r}")

    def test_plain_run_names_the_reinstall_re_run_for_the_retired_files(self):
        result, axi = self.run_bare()
        self.assertEqual(axi.get("outcome"), "already_installed", f"axi={axi!r}")
        hints = [ln.strip() for ln in result.stderr.splitlines()
                 if ln.strip().startswith("retired:")]
        self.assertEqual(len(hints), 1, f"AC1: one `retired:` hint; stderr={result.stderr!r}")
        self.assertIn("--reinstall", hints[0])

    def test_plain_run_removes_nothing(self):
        before = self.snapshot(self.target_root)
        self.run_bare()
        self.assertEqual(self.snapshot(self.target_root), before,
                         "a plain run (scaffold mode) only reports")


class MovedBundlesReinstallPruneTest(_PriorManifestWithMovedBundlesCase):
    """AC1: a ``--reinstall`` removes the moved bundles when unchanged, and
    keeps a hand-modified one with a warning naming it."""

    def test_reinstall_removes_every_unchanged_moved_file_and_directory(self):
        result, axi = self.reinstall("--stacks", "python,rust")
        self.assert_installed(result, axi)
        left = sorted(rel for rel in self.moved if (self.target_root / rel).exists())
        self.assertEqual(left, [], "AC1: an unchanged moved file is removed")
        for bundle in MOVED_BUNDLES:
            with self.subTest(bundle=bundle):
                self.assertFalse((self.target_root / ".agents" / "skills" / bundle).exists(),
                                 f"AC1: the emptied {bundle}/ directory is removed")
        removed = sorted(self.moved - set(axi.get("removed") or []))
        self.assertEqual(removed, [], f"AC1: the envelope's `removed` lists every moved file; "
                                      f"missing {removed}")
        recorded = sorted(self.moved & set(self.manifest_paths()))
        self.assertEqual(recorded, [], "AC1: the new manifest records no moved file")
        self.assertTrue((self.target_root / ".agents/skills/model-b/SKILL.md").is_file(),
                        "a user-scope bundle is never pruned")

    def test_reinstall_keeps_a_hand_modified_moved_file_with_a_warning_naming_its_bundle(self):
        edited = self.target_root / MOVED_REPORT_SKILL
        edited.write_bytes(edited.read_bytes() + b"\n# my local notes\n")
        edited_bytes = edited.read_bytes()
        result, axi = self.reinstall("--stacks", "python,rust")
        self.assert_installed(result, axi)
        self.assertEqual(edited.read_bytes(), edited_bytes,
                         "AC1: a hand-modified moved file is kept byte for byte")
        self.assertIn(MOVED_REPORT_SKILL, axi.get("kept") or [],
                      f"AC1: the envelope's `kept` lists it; axi={axi!r}")
        self.assertNotIn(MOVED_REPORT_SKILL, axi.get("removed") or [])
        warnings = [w for w in axi.get("warnings", []) if "crucible-report-python" in w]
        self.assertTrue(warnings, f"AC1: a warning names the kept bundle; "
                                  f"warnings={axi.get('warnings')!r}")
        self.assertFalse((self.target_root / CODE_HEALTH_SKILL).exists(),
                         "AC1: the unchanged moved bundle beside it is still removed")


# ---------------------------------------------------------------------------
# §S3 AC4 — the historical definitions removed, backed up
# ---------------------------------------------------------------------------

#: Two names of the frozen historical set (§S3.1), as data.
HISTORICAL_FILE = "python-red-agent.md"
HISTORICAL_LINK = "rust-verify-agent.md"
#: A third name of the frozen set, for the per-file backup failure case.
HISTORICAL_OTHER = "rust-green-agent.md"
#: Names outside the frozen set: never read, moved or removed (§S3.5).
LEFT_ALONE = ("inbox-analyst.md", "my-own-agent.md", "eda-red-agent.md")


class _HistoricalDefinitionsCase(PruneSandboxCase):
    """Helpers over the shared installer sandbox for Pi's global agent
    directory and the per-run backup under ``MODELB_HOME``."""

    def agents_dir(self, agent_dir: Path | None = None) -> Path:
        return (agent_dir or self.agent_dir) / "agents"

    def write_definition(self, name: str, agent_dir: Path | None = None) -> Path:
        path = self.agents_dir(agent_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"---\nname: {name}\n---\n# hand-made {name}\n".encode())
        return path

    def tree_state(self, root: Path) -> dict:
        """Every entry under ``root``: a link by its target, a file by its
        bytes, a directory as such -- links never followed."""
        state = {}
        for dirpath, dirnames, filenames in os.walk(root):
            for name in dirnames + filenames:
                path = Path(dirpath) / name
                rel = str(path.relative_to(root))
                if path.is_symlink():
                    state[rel] = ("link", os.readlink(path))
                elif path.is_dir():
                    state[rel] = ("dir",)
                else:
                    state[rel] = ("file", path.read_bytes())
        return state

    def backup_entries(self, backup: Path) -> dict[str, Path]:
        """Each entry of ``backup`` (at any depth, links not followed) by name."""
        return {name: Path(dirpath) / name
                for dirpath, _dirs, files in os.walk(backup) for name in files}

    def historical(self, axi, key: str) -> list:
        return list(axi.get(key) or [])

    def assert_backup_under_modelb_home(self, axi) -> Path:
        backup = axi.get("historical_backup")
        if not isinstance(backup, str) or not backup:
            self.fail(f"§S3.4: the envelope's `historical_backup` names this run's backup "
                      f"directory; axi={axi!r}")
        path = Path(backup)
        self.assertTrue(path.is_dir(), f"§S3.3: the backup directory {backup} exists")
        self.assertTrue(path.resolve().is_relative_to(self.modelb_home.resolve()),
                        f"§S3.3: the backup directory {backup} is under MODELB_HOME")
        self.assertNotEqual(path.resolve(), self.modelb_home.resolve(),
                            "§S3.3: the backup is a directory of its own under MODELB_HOME")
        return path


class HistoricalDefinitionsRemovedTest(_HistoricalDefinitionsCase):
    """AC4: with ``PI_CODING_AGENT_DIR`` set explicitly, an installer run
    removes the historical names with a backup -- the symlink as a link, never
    its target -- leaves every other name byte-identical and reports both."""

    def setUp(self):
        super().setUp()
        self.historical_file = self.write_definition(HISTORICAL_FILE)
        self.historical_bytes = self.historical_file.read_bytes()
        self.link_target = self._root / "elsewhere" / HISTORICAL_LINK
        self.link_target.parent.mkdir(parents=True)
        self.link_target.write_bytes(b"# the symlink's target, outside the agent directory\n")
        self.link_target_bytes = self.link_target.read_bytes()
        self.link = self.agents_dir() / HISTORICAL_LINK
        self.link.symlink_to(self.link_target)
        self.left_alone = {name: self.write_definition(name).read_bytes()
                           for name in LEFT_ALONE}

    def run_install(self):
        result, axi = self.run_installer("--stacks", "python")
        self.assert_installed(result, axi)
        return result, axi

    def test_installer_run_removes_both_historical_names_and_the_symlink_not_its_target(self):
        self.run_install()
        self.assertFalse(os.path.lexists(self.historical_file),
                         f"§S3.3: {HISTORICAL_FILE} is removed")
        self.assertFalse(os.path.lexists(self.link), f"§S3.3: the symlink {HISTORICAL_LINK} "
                                                     "is removed as a link")
        self.assertTrue(self.link_target.is_file(), "§S3.3: the symlink's target is never removed")
        self.assertEqual(self.link_target.read_bytes(), self.link_target_bytes,
                         "§S3.3: the symlink's target is unchanged")
        self.assertTrue(self.agents_dir().is_dir(), "§S3.5: the directory itself is never removed")

    def test_installer_run_leaves_every_other_definition_byte_identical(self):
        _result, axi = self.run_install()
        for name, content in self.left_alone.items():
            with self.subTest(name=name):
                path = self.agents_dir() / name
                self.assertTrue(path.is_file(), f"§S3.5: {name} is left in place")
                self.assertEqual(path.read_bytes(), content, f"§S3.5: {name} is byte-identical")
                self.assertNotIn(name, self.historical(axi, "historical_removed"))
        # The run did act on the directory: what is left alone is a choice.
        self.assertFalse(os.path.lexists(self.historical_file),
                         f"§S3.3: {HISTORICAL_FILE} beside them is removed")

    def test_installer_run_backs_up_both_names_in_a_new_directory_under_modelb_home(self):
        _result, axi = self.run_install()
        backup = self.assert_backup_under_modelb_home(axi)
        entries = self.backup_entries(backup)
        for name in (HISTORICAL_FILE, HISTORICAL_LINK):
            with self.subTest(name=name):
                self.assertIn(name, entries, f"§S3.3: {name} is in the backup; found "
                                             f"{sorted(entries)}")
        self.assertEqual(entries[HISTORICAL_FILE].read_bytes(), self.historical_bytes,
                         "§S3.3: the backed-up file is the removed one")
        saved_link = entries[HISTORICAL_LINK]
        self.assertTrue(saved_link.is_symlink(), "§S3.3: a symlink is backed up as a link")
        self.assertEqual(os.readlink(saved_link), str(self.link_target),
                         "§S3.3: the backed-up link points where the removed one did")
        for name in LEFT_ALONE:
            with self.subTest(left_alone=name):
                self.assertNotIn(name, entries, f"§S3.5: {name} is never backed up")

    def test_installer_run_reports_the_removed_names_and_the_backup_directory(self):
        _result, axi = self.run_install()
        removed = self.historical(axi, "historical_removed")
        for name in (HISTORICAL_FILE, HISTORICAL_LINK):
            with self.subTest(name=name):
                self.assertIn(name, removed, f"§S3.4: `historical_removed` names {name}; "
                                             f"axi={axi!r}")
                self.assertNotIn(name, self.historical(axi, "historical_kept"))
        self.assertEqual(len(removed), len(set(removed)), "a removed name is listed once")
        self.assert_backup_under_modelb_home(axi)

    def test_second_run_removes_and_reports_nothing_and_leaves_the_first_backup_unchanged(self):
        _result, first = self.run_install()
        backup = self.assert_backup_under_modelb_home(first)
        backup_state = self.tree_state(backup)
        left_state = self.tree_state(self.agents_dir())
        result, second = self.reinstall("--stacks", "python")
        self.assert_installed(result, second)
        self.assertEqual(self.historical(second, "historical_removed"), [],
                         f"§S3.6: a second run removes nothing; axi={second!r}")
        self.assertEqual(self.historical(second, "historical_kept"), [],
                         f"§S3.6: a second run keeps nothing; axi={second!r}")
        self.assertIsNone(second.get("historical_backup"),
                          f"§S3.6: a second run backs nothing up; axi={second!r}")
        self.assertEqual(self.tree_state(backup), backup_state,
                         "§S3.3: no run overwrites an earlier run's backup")
        self.assertEqual(self.tree_state(self.agents_dir()), left_state,
                         "§S3.6: the second run leaves the agent directory as it was")


class HistoricalDefinitionsAloneInTheDirectoryTest(_HistoricalDefinitionsCase):
    """§S3.5: the directory itself is never removed, even once emptied."""

    def test_emptied_agent_directory_is_kept(self):
        definition = self.write_definition(HISTORICAL_FILE)
        result, axi = self.run_installer("--stacks", "python")
        self.assert_installed(result, axi)
        self.assertFalse(os.path.lexists(definition), f"§S3.3: {HISTORICAL_FILE} is removed")
        self.assertTrue(self.agents_dir().is_dir(), "§S3.5: the emptied directory is kept")


class HistoricalDefinitionsHomeRuleTest(_HistoricalDefinitionsCase):
    """AC4 and the user's ruling 5: with ``PI_CODING_AGENT_DIR`` unset the
    step acts on ``~/.pi/agent/agents/`` only when the target root is the home
    directory."""

    def setUp(self):
        super().setUp()
        self.home_agent_dir = make_provisioned_agent_dir(self.home / ".pi" / "agent")
        self.definition = self.write_definition(HISTORICAL_FILE, self.home_agent_dir)
        self.definition_bytes = self.definition.read_bytes()

    def run_with_agent_dir_unset(self, target_root: Path):
        env = self.env()
        env.pop(AGENT_DIR_ENV, None)
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--yes", "--harnesses", "pi",
             "--modelb-home", str(self.modelb_home), "--target-root", str(target_root),
             "--stacks", "python"],
            capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
            env=env, cwd=str(self.cwd),
        )
        axi = _decode(result.stdout)
        self.assert_installed(result, axi)
        return result, axi

    def test_other_target_root_with_agent_dir_unset_touches_no_agent_directory(self):
        _result, axi = self.run_with_agent_dir_unset(self.target_root)
        self.assertTrue(self.definition.is_file(),
                        "ruling 5: a non-home target root never reaches ~/.pi/agent/agents/")
        self.assertEqual(self.definition.read_bytes(), self.definition_bytes)
        self.assertEqual(self.historical(axi, "historical_removed"), [], f"axi={axi!r}")
        self.assertEqual(self.historical(axi, "historical_kept"), [], f"axi={axi!r}")
        self.assertIsNone(axi.get("historical_backup"), f"axi={axi!r}")

    def test_home_target_root_with_agent_dir_unset_removes_and_backs_up_the_definition(self):
        _result, axi = self.run_with_agent_dir_unset(self.home)
        self.assertFalse(os.path.lexists(self.definition),
                         "ruling 5: the home target root removes from ~/.pi/agent/agents/")
        self.assertIn(HISTORICAL_FILE, self.historical(axi, "historical_removed"),
                      f"§S3.4: axi={axi!r}")
        backup = self.assert_backup_under_modelb_home(axi)
        entries = self.backup_entries(backup)
        self.assertIn(HISTORICAL_FILE, entries, "§S3.3: the removed file is backed up")
        self.assertEqual(entries[HISTORICAL_FILE].read_bytes(), self.definition_bytes)


class HistoricalDefinitionsMissingAgentDirectoryTest(_HistoricalDefinitionsCase):
    """AC4: a missing agent directory means nothing to remove -- the run
    succeeds, creates no ``agents/`` and warns nothing about it."""

    def test_missing_agent_directory_is_neither_created_nor_warned_about(self):
        self.assertFalse(self.agents_dir().exists(), "fixture: no agents/ directory")
        result, axi = self.run_installer("--stacks", "python")
        self.assert_installed(result, axi)
        self.assertFalse(os.path.lexists(self.agents_dir()),
                         "§S3.2: the agent directory is never created")
        self.assertEqual(self.warnings_naming(axi, str(self.agent_dir)), [],
                         "§S3.2: a missing agent directory is not warned about")
        self.assertEqual(self.historical(axi, "historical_removed"), [], f"axi={axi!r}")
        self.assertIsNone(axi.get("historical_backup"), f"axi={axi!r}")


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                 "root reads a mode-000 file, so its backup cannot be made to fail")
class HistoricalDefinitionBackupFailureTest(_HistoricalDefinitionsCase):
    """AC4: a file that cannot be backed up (unreadable, mode 000) is kept,
    with a warning naming it; ``ok`` and the exit code are unchanged."""

    def setUp(self):
        super().setUp()
        self.unreadable = self.write_definition(HISTORICAL_FILE)
        self.unreadable.chmod(0)
        self.addCleanup(self.unreadable.chmod, 0o644)
        self.other = self.write_definition(HISTORICAL_OTHER)

    def test_unbackupable_file_is_kept_with_a_warning_and_the_run_succeeds(self):
        result, axi = self.run_installer("--stacks", "python")
        self.assert_installed(result, axi)
        self.assertIs(axi.get("ok"), True, f"§S3.3: ok is unchanged; axi={axi!r}")
        self.assertTrue(os.path.lexists(self.unreadable),
                        f"§S3.3: {HISTORICAL_FILE}, which cannot be backed up, is kept")
        self.assertIn(HISTORICAL_FILE, self.historical(axi, "historical_kept"),
                      f"§S3.4: `historical_kept` names it; axi={axi!r}")
        self.assertNotIn(HISTORICAL_FILE, self.historical(axi, "historical_removed"))
        self.assertTrue(self.warnings_naming(axi, HISTORICAL_FILE),
                        f"§S3.3: a warning names the kept file; "
                        f"warnings={axi.get('warnings')!r}")

    def test_unbackupable_file_does_not_stop_the_next_name_being_removed(self):
        result, axi = self.run_installer("--stacks", "python")
        self.assert_installed(result, axi)
        self.assertFalse(os.path.lexists(self.other),
                         f"§S3.3: {HISTORICAL_OTHER}, which can be backed up, is removed")
        self.assertIn(HISTORICAL_OTHER, self.historical(axi, "historical_removed"),
                      f"axi={axi!r}")
        entries = self.backup_entries(self.assert_backup_under_modelb_home(axi))
        self.assertIn(HISTORICAL_OTHER, entries)


class HistoricalDefinitionsEdgeCasesTest(unittest.TestCase):
    """§S3.3/§S3.4, in-process through ``historical.remove_definitions`` (CR-MDB-120 VERIFY
    F2, F3): a backup directory that cannot be removed never fails the run, and a name
    removed meanwhile by another run is neither removed nor kept here, and not warned about."""

    def setUp(self):
        root = Path(tempfile.mkdtemp(prefix="modelb-cr120-historical-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.agents_dir = root / "agents"
        self.agents_dir.mkdir()
        self.modelb_home = root / "modelb-home"
        self.warnings: list[str] = []

    def write_definition(self, name: str) -> Path:
        path = self.agents_dir / name
        path.write_text(f"# {name}\n", encoding="utf-8")
        return path

    def remove(self) -> dict:
        return historical.remove_definitions(self.agents_dir, self.modelb_home,
                                             self.warnings.append)

    def test_a_backup_directory_that_cannot_be_removed_does_not_fail_the_run(self):
        definition = self.write_definition(HISTORICAL_FILE)
        with mock.patch.object(historical, "_back_up", side_effect=OSError("no backup")), \
                mock.patch.object(Path, "rmdir", side_effect=OSError("busy")) as rmdir:
            result = self.remove()
        self.assertTrue(rmdir.called, "fixture: the empty backup directory's rmdir is tried")
        self.assertIn(HISTORICAL_FILE, result["historical_kept"], f"result={result!r}")
        self.assertIsNone(result["historical_backup"], f"result={result!r}")
        self.assertTrue(definition.is_file(), "§S3.3: a name not backed up is kept")

    def test_a_name_removed_meanwhile_is_neither_removed_nor_kept_nor_warned_about(self):
        self.write_definition(HISTORICAL_FILE)
        other = self.write_definition(HISTORICAL_OTHER)
        real_present = historical.present_definitions

        def present_then_removed_elsewhere(agents_dir):
            names = real_present(agents_dir)
            (agents_dir / HISTORICAL_FILE).unlink()
            return names

        with mock.patch.object(historical, "present_definitions",
                               side_effect=present_then_removed_elsewhere):
            result = self.remove()
        self.assertNotIn(HISTORICAL_FILE, result["historical_removed"], f"result={result!r}")
        self.assertNotIn(HISTORICAL_FILE, result["historical_kept"], f"result={result!r}")
        self.assertEqual([w for w in self.warnings if HISTORICAL_FILE in w], [],
                         f"no warning names it; warnings={self.warnings!r}")
        self.assertIn(HISTORICAL_OTHER, result["historical_removed"], f"result={result!r}")
        self.assertFalse(os.path.lexists(other), "the other name is still removed")


class HistoricalDefinitionsScaffoldModeTest(_HistoricalDefinitionsCase):
    """AC4 and §S3.7: a plain run over an existing ``install.toml`` (scaffold
    mode) reports a historical definition still present, with the
    ``--reinstall`` re-run, and removes nothing."""

    def setUp(self):
        super().setUp()
        self.install("--stacks", "python")
        self.definition = self.write_definition(HISTORICAL_FILE)
        self.definition_bytes = self.definition.read_bytes()

    def test_plain_run_reports_the_historical_definition_with_the_reinstall_re_run(self):
        result, axi = self.run_bare()
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        self.assertEqual(axi.get("outcome"), "already_installed", f"axi={axi!r}")
        self.assertIn(HISTORICAL_FILE, json.dumps(axi),
                      f"§S3.7: the envelope reports the definition still present; axi={axi!r}")
        reported = [ln for ln in [*result.stderr.splitlines(), *axi.get("warnings", [])]
                    if "--reinstall" in ln]
        self.assertTrue(reported, f"§S3.7: the report names the `--reinstall` re-run; "
                                  f"stderr={result.stderr!r}")

    def test_plain_run_removes_nothing_and_backs_nothing_up(self):
        before = self.tree_state(self.modelb_home)
        self.run_bare()
        self.assertTrue(self.definition.is_file(), "§S3.7: a plain run only reports")
        self.assertEqual(self.definition.read_bytes(), self.definition_bytes)
        self.assertEqual(self.tree_state(self.modelb_home), before,
                         "§S3.7: a plain run writes no backup under MODELB_HOME")


class HistoricalDefinitionsInteractivePlanTest(_HistoricalDefinitionsCase):
    """§S3.4: the interactive installer's plan, shown before the proceed
    prompt, names the file it will remove."""

    def test_plan_before_the_proceed_prompt_names_the_file_it_will_remove(self):
        self.write_definition(HISTORICAL_FILE)
        env = {
            "HOME": str(self.home),
            "PATH": str(self.bin_dir),
            AGENT_DIR_ENV: str(self.agent_dir),
            "MODELB_HOME": str(self.modelb_home),
            "XDG_DATA_HOME": str(self.xdg_data_home),
        }
        argv = ["--harnesses", "pi", "--modelb-home", str(self.modelb_home),
                "--target-root", str(self.target_root), "--stacks", "python"]
        result = run_installer_interactive(argv, env, make_responder([]))
        prompts = [chunk for chunk, _answer in result.reads
                   if PROCEED_PROMPT in last_line(chunk)]
        self.assertEqual(len(prompts), 1, f"the proceed prompt is shown once; "
                                          f"reads={result.reads!r}")
        self.assertIn(HISTORICAL_FILE, prompts[0],
                      f"§S3.4: the plan shown before the prompt names the file; "
                      f"shown={prompts[0]!r}")


# ---------------------------------------------------------------------------
# §S3.3 -- a definition is kept whenever its backup, or its removal, fails
# ---------------------------------------------------------------------------


class HistoricalDefinitionsNoBackupDirectoryTest(_HistoricalDefinitionsCase):
    """§S3.3, through the installer: when no backup directory can be made under
    ``MODELB_HOME`` -- a regular FILE sits where ``backups/`` must go (the real filesystem
    refuses the ``mkdir``) -- every present definition is kept byte for byte, nothing is
    removed, one warning names each kept file, ``historical_backup`` is null and the run still
    succeeds."""

    def test_every_definition_is_kept_when_the_backup_directory_cannot_be_made(self):
        first = self.write_definition(HISTORICAL_FILE)
        second = self.write_definition(HISTORICAL_OTHER)
        before = self.tree_state(self.agents_dir())
        blocker = self.modelb_home / historical.BACKUPS_DIRNAME
        blocker.write_text("not a directory\n", encoding="utf-8")

        result, axi = self.run_installer("--stacks", "python")

        self.assert_installed(result, axi)
        self.assertEqual(self.tree_state(self.agents_dir()), before,
                         "§S3.3: nothing in the agent directory is removed or changed")
        self.assertEqual(sorted(self.historical(axi, "historical_kept")),
                         sorted([HISTORICAL_FILE, HISTORICAL_OTHER]), f"axi={axi!r}")
        self.assertEqual(self.historical(axi, "historical_removed"), [], f"axi={axi!r}")
        self.assertIsNone(axi.get("historical_backup"), f"axi={axi!r}")
        for path in (first, second):
            with self.subTest(kept=path.name):
                self.assertEqual(len(self.warnings_naming(axi, str(path))), 1,
                                 f"one warning names {path}; warnings={axi.get('warnings')!r}")
        self.assertTrue(blocker.is_file(), "the file in the way is left as it was")


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                 "root unlinks from a read-only directory, so the removal cannot be made to fail")
class HistoricalDefinitionRemovalFailureTest(_HistoricalDefinitionsCase):
    """§S3.3, through the installer: a definition that is backed up but cannot be removed --
    its directory is read-only (mode 0555, the real filesystem refuses the ``unlink``) -- is
    kept, its backup copy stays and is reported, and a warning names both."""

    def test_a_definition_that_cannot_be_removed_is_kept_and_its_backup_reported(self):
        definition = self.write_definition(HISTORICAL_FILE)
        original = definition.read_bytes()
        self.agents_dir().chmod(0o555)
        self.addCleanup(self.agents_dir().chmod, 0o755)

        result, axi = self.run_installer("--stacks", "python")

        self.assert_installed(result, axi)
        self.assertEqual(definition.read_bytes(), original, "§S3.3: the definition is kept")
        self.assertEqual(self.historical(axi, "historical_kept"), [HISTORICAL_FILE],
                         f"axi={axi!r}")
        self.assertEqual(self.historical(axi, "historical_removed"), [], f"axi={axi!r}")
        backup = self.assert_backup_under_modelb_home(axi)
        entries = self.backup_entries(backup)
        self.assertEqual(list(entries), [HISTORICAL_FILE])
        self.assertEqual(entries[HISTORICAL_FILE].read_bytes(), original)
        warnings = self.warnings_naming(axi, str(definition))
        self.assertEqual(len(warnings), 1, f"warnings={axi.get('warnings')!r}")
        self.assertIn(str(backup / HISTORICAL_FILE), warnings[0])


class HistoricalDefinitionsBackupRaceTest(unittest.TestCase):
    """§S3.3, in process through ``historical.remove_definitions``: the two backup failures the
    real filesystem cannot produce on demand. A copy that fails part-way leaves no partial file
    in the backup directory and keeps the definition; a backup that fails because another run
    removed the name meanwhile is neither removed nor kept here, and not warned about. Both
    are caused by patching ``shutil.copy2`` as ``historical`` sees it (a partial ``dest``
    written, then ``OSError``)."""

    def setUp(self):
        root = Path(tempfile.mkdtemp(prefix="modelb-historical-race-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.agents_dir = root / "agents"
        self.agents_dir.mkdir()
        self.modelb_home = root / "modelb-home"
        self.warnings: list[str] = []

    def _write(self, name: str) -> Path:
        path = self.agents_dir / name
        path.write_text(f"# {name}\n", encoding="utf-8")
        return path

    def _failing_copy(self, *, remove_source: bool):
        def copy2(source, dest, follow_symlinks=True):
            Path(dest).write_bytes(Path(source).read_bytes()[:3])
            if remove_source:
                os.unlink(source)
            raise OSError(28, "No space left on device")
        return copy2

    def _remove(self, *, remove_source: bool) -> dict:
        with mock.patch.object(historical.shutil, "copy2",
                               side_effect=self._failing_copy(remove_source=remove_source)):
            return historical.remove_definitions(self.agents_dir, self.modelb_home,
                                                 self.warnings.append)

    def _backup_files(self) -> list[Path]:
        backups = self.modelb_home / historical.BACKUPS_DIRNAME
        return sorted(p for p in backups.rglob("*") if not p.is_dir())

    def test_a_partial_copy_is_removed_and_the_definition_kept(self):
        definition = self._write(HISTORICAL_FILE)
        result = self._remove(remove_source=False)
        self.assertEqual(result, {"historical_removed": [],
                                  "historical_kept": [HISTORICAL_FILE],
                                  "historical_backup": None})
        self.assertEqual(definition.read_text(encoding="utf-8"), f"# {HISTORICAL_FILE}\n")
        self.assertEqual(self._backup_files(), [], "no partial copy is left behind")
        self.assertEqual(len([w for w in self.warnings if str(definition) in w]), 1,
                         f"warnings={self.warnings!r}")

    def test_a_name_gone_when_its_backup_fails_is_neither_kept_nor_warned_about(self):
        self._write(HISTORICAL_FILE)
        result = self._remove(remove_source=True)
        self.assertEqual(result, {"historical_removed": [], "historical_kept": [],
                                  "historical_backup": None})
        self.assertEqual(self.warnings, [])
        self.assertEqual(self._backup_files(), [], "no partial copy is left behind")


class HistoricalAgentsDirTest(unittest.TestCase):
    """§S3.2: the directory the removal acts on -- ``$PI_CODING_AGENT_DIR/agents`` when that
    variable is set; else ``~/.pi/agent/agents`` only when the target root is the home
    directory; else none, so nothing is removed."""

    def test_the_directory_acted_on_for_each_environment_and_target_root(self):
        root = Path(tempfile.mkdtemp(prefix="modelb-historical-dir-")).resolve()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        home, other, agent_dir = root / "home", root / "other", root / "agent"
        for path in (home, other):
            path.mkdir()
        rows = [
            ("no variable, no target root", None, None, None),
            ("no variable, a target root that is not home", None, other, None),
            ("no variable, the home directory", None, home,
             home / ".pi" / "agent" / "agents"),
            ("the variable set, no target root", str(agent_dir), None, agent_dir / "agents"),
            ("the variable set, a target root that is not home", str(agent_dir), other,
             agent_dir / "agents"),
            ("the variable blank", "  ", home, home / ".pi" / "agent" / "agents"),
        ]
        for label, variable, target_root, expected in rows:
            with self.subTest(row=label):
                env = {"HOME": str(home)}
                if variable is not None:
                    env[AGENT_DIR_ENV] = variable
                with mock.patch.dict(os.environ, env):
                    if variable is None:
                        os.environ.pop(AGENT_DIR_ENV, None)
                    self.assertEqual(historical.historical_agents_dir(target_root), expected)

    def test_no_directory_means_nothing_is_removed_or_backed_up(self):
        root = Path(tempfile.mkdtemp(prefix="modelb-historical-none-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        warnings: list[str] = []
        result = historical.remove_definitions(None, root, warnings.append)
        self.assertEqual(result, {"historical_removed": [], "historical_kept": [],
                                  "historical_backup": None})
        self.assertEqual((warnings, list(root.iterdir())), ([], []))


if __name__ == "__main__":
    unittest.main()
