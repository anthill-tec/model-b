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
list of bundles, never a sentence of the warning's prose. Where the
installer declares the per-project bundles is GREEN's choice; nothing here
reads that declaration.

Isolation (NON-NEGOTIABLE): the sandbox of ``tests.test_installer_prune``
pins ``HOME``, ``PATH``, ``MODELB_HOME``, ``XDG_DATA_HOME`` and
``PI_CODING_AGENT_DIR`` and deploys only under a temp target root.

Stdlib only.
"""

import unittest

from tests._helpers import is_per_project_bundle as _is_per_project_bundle
from tests.test_installer_prune import SKILLS_SRC, _PruneSandboxCase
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


class UserScopeSetDeployTest(_PruneSandboxCase):
    """AC1: for any stack selection the installer deploys, and records, each
    user-scope bundle and no per-project one."""

    def _store_bundles(self) -> set[str]:
        store = self.target_root / ".agents" / "skills"
        return {p.name for p in store.iterdir() if p.is_dir()} if store.is_dir() else set()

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


class _PriorManifestWithMovedBundlesCase(_PruneSandboxCase):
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


if __name__ == "__main__":
    unittest.main()
