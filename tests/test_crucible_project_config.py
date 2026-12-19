"""A Crucible client's connection and gate steps are project configuration (CR-MDB-057 §S1–§S3;
DN-multi-harness-deploy-model §D21).

A Crucible client takes the board from ``[client] url`` in the first ``crucible.toml`` declaring a
non-empty one — the project's, then the install's — and refuses when neither does: since Crucible
0.5.0 no shipped file declares a default board (CR-MDB-108 §S1, CR-MDB-117 §S2). It reads the gate
steps a project never runs from ``[gate] skip``. Contract:
``docs/changes/CR-MDB-057-crucible-0-3-0-doc-sync.md``.

- ``ScaffoldCrucibleTomlTest`` — ``init`` (standalone and monorepo, solo and multi) writes exactly
  one ``crucible.toml``, at the root, declaring ``[gate]`` ``skip = ["push", "pr", "ci"]`` and no
  ``[client]``; no sub-project gets one; ``plan_files`` and the envelope's ``planned`` list it,
  ``emitted`` names it, ``--dry-run`` writes nothing, and the scaffold commit carries it.

Isolation: every ``init`` runs in process in the sandbox of ``tests.test_init_tool_verdicts`` (via
``tests.test_project_setup_section``'s case). No test reads ``~/.crucible`` or runs a client.

Stdlib only.
"""

import subprocess
import tomllib
import unittest

from modelb_axi import scaffold
from tests import test_project_setup_section as _setup
from tests._helpers import InitProjectCase

CRUCIBLE_TOML = "crucible.toml"


# ------------------------------------------------------------------ §S2 scaffold ----

# MIGRATED at CR-MDB-104 (§S5.3, PRD D6 2026-12-06): ``gate_comment_findings``, the prose pin on
# the scaffolded comment's rationale, is removed, not rewritten; the comment is reviewed (AC2).

#: CR-MDB-104 §S2.1 — the gate steps a scaffolded project, and Model B, never runs.
GATE_SKIP = ["push", "pr", "ci"]


class ScaffoldCrucibleTomlTest(InitProjectCase):
    """§S2/AC — ``init`` writes exactly one ``crucible.toml``, at the root, with ``[gate]``
    ``skip = ["push", "pr", "ci"]`` (CR-MDB-104 §S2.1) and no ``[client]``; ``plan_files`` lists
    it and ``emitted`` matches the files on disk."""

    def test_every_shape_writes_one_root_crucible_toml_declaring_the_gate_skip(self):
        for mode, shape in _setup.SHAPES:
            with self.subTest(mode=mode, shape=shape):
                self.target = self.root / f"proj-{mode.replace(':', '')}-{shape.split(':')[0]}"
                axi, _err = self.init_ok(mode=mode, repo_shape=shape)
                found = sorted(p.relative_to(self.target).as_posix()
                               for p in self.target.rglob(CRUCIBLE_TOML))
                self.assertEqual(found, [CRUCIBLE_TOML], "exactly one, at the root")
                text = self.text(CRUCIBLE_TOML)
                data = tomllib.loads(text)
                # MIGRATED at CR-MDB-104 (§S2.1): was ["ci"].
                self.assertEqual(data.get("gate", {}).get("skip"), GATE_SKIP, text)
                self.assertNotIn("client", data,
                                 "no [client]: the install's [client] url is used; a client "
                                 "refuses when neither declares one")
                # MIGRATED at CR-MDB-104 (§S5.3): the gate_comment_findings call is removed.
                planned, emitted = axi.get("planned", []), axi.get("emitted", [])
                self.assertEqual((planned.count(CRUCIBLE_TOML), emitted.count(CRUCIBLE_TOML)),
                                 (1, 1), f"planned={planned!r} emitted={emitted!r}")
                self.assertEqual(set(emitted), self.on_disk(), "emitted is on disk")
        # Row (was test_plan_files_lists_crucible_toml_once_at_the_root)
        with self.subTest(row='plan_files lists it once at the root'):
            for subs in ([], [str(s) for s in _setup.SUBS]):
                with self.subTest(subs=subs):
                    plan = scaffold.plan_files(subs)
                    self.assertEqual(plan.count(CRUCIBLE_TOML), 1, plan)
                    self.assertEqual([p for p in plan if p.endswith("/" + CRUCIBLE_TOML)], [],
                                     "no sub-project gets one")

    def test_dry_run_plans_crucible_toml_and_writes_nothing(self):
        axi, _err = self.init_ok(mode=_setup.MULTI, repo_shape=_setup.MONOREPO, dry_run=True)
        planned = axi.get("planned", [])
        self.assertEqual(planned.count(CRUCIBLE_TOML), 1, planned)
        self.assertEqual([p for p in planned if p.endswith("/" + CRUCIBLE_TOML)], [], planned)
        self.assertFalse(self.target.exists(), "--dry-run writes nothing")

    def test_the_scaffold_commit_carries_crucible_toml(self):
        self.init_ok(no_commit=False)
        tracked = subprocess.run(["git", "-C", str(self.target), "ls-files"], capture_output=True,
                                 text=True, timeout=30, check=True).stdout.splitlines()
        self.assertIn(CRUCIBLE_TOML, tracked)

    # MIGRATED at CR-MDB-104 (§S5.3): test_the_comment_detector_both_ways, the proof of the
    # removed gate_comment_findings, is removed with it.


if __name__ == "__main__":
    unittest.main()
