"""RED-phase tests for CR-MDB-013 cycle C1 (scaffold flow entry + flags +
dry-run, §S2): the `modelb-axi init` subcommand and its flags, the
scaffold-mode bare-invocation banner, the `--dry-run` empty-target +
TOON-envelope contract, the install.toml-vs-`--harnesses` seam, and a
stdlib-only import guard over the `modelb_axi` package.

Written before any of §S2's production code lands (`init` is not yet a
recognised subcommand on `cli.py`), so every behavioural test below is
expected to FAIL against the current tree -- either a clean argparse usage
error (`init` unrecognised) or, once flags partially exist, a missing
flag/behavior. `StdlibOnlyImportScanTest` is a structural forward-guard
(scans whatever `modelb_axi/*.py` modules currently exist); it may
legitimately PASS today since the package is already stdlib-only and no new
module exists yet to violate it -- see the RED-run report for why this one
is not a spec-behavior assertion.

All invocations are subprocess probes (`python -m modelb_axi ...`) against
tmp sandboxes (`$MODELB_HOME`, `--target`) -- per the CR's binding rule and
DN-scaffold-packaging.md §7, nothing here ever deploys into the real
`~/.claude` or `~/.agents`. (CR-MDB-032 §S2 dropped the module-level
real-home mtime guard: every run pins its own sandbox.)

Stdlib only: ast + unittest + subprocess + sys + os + shutil + tempfile +
pathlib.
"""

import argparse
import ast
import contextlib
import io
import os
import re
import shlex
import shutil
import site
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import modelb_axi
from modelb_axi import hooks as _hooks
from modelb_axi import lean_ctx_config as _lean_ctx_config
from modelb_axi import requirements as _requirements
from modelb_axi import scaffold as _scaffold
from tests import test_init_tool_verdicts as _verdicts
from tests._helpers import (
    ALL_STACK_TOKENS,
    CLEANUP_RULE,
    CR_ID_PATTERN,
    GITIGNORE_BLOCK_PATHS,
    HOOKS_README_OPENING,
    INIT_NAME,
    INIT_STACK,
    INIT_TOKEN,
    TOOL_LEARNING_RULE,
    InitSandboxCase,
    complete_verdicts,
    declaration_schema_fixture,
    decode_envelope,
    decode_envelope_or_fail,
    git_repo,
    gitignore_block,
    hook_instance_text,
    hook_marker_line,
    hooks_readme_accounting,
    one_spaced,
    repo_git,
    write_declaration_manifest,
)
from tests._helpers import md_section as _md_section
from tests._helpers import parse_env_file as _parse_env_file
from tests._helpers import run_module as _run_module
from tests._helpers import write_install_toml as _write_install_toml
from tests.pi_capability_sandbox import (
    AGENT_DIR_ENV,
    shared_home_without_crucible,
    shared_provisioned_agent_dir,
)

#: CR-MDB-099 §S9: a bun or rust ``init`` reads the declaration schema from ``$HOME``'s Crucible
#: manifest, so every such run here pins ``HOME`` to an empty home, never the installed schema.
_NO_SCHEMA_HOME = {"HOME": shared_home_without_crucible()}

REPO_ROOT = Path(__file__).resolve().parent.parent
MODULE_DIR = REPO_ROOT / "modelb_axi"

# CR-MDB-032 §S2: the real-home mtime guard over ~/.claude/skills and
# ~/.agents is dropped -- every deploy/init run here pins its own sandbox.


class InitHelpFlagsTest(unittest.TestCase):
    """§S2 AC -- `modelb-axi init --help` exits 0 and lists every flag the
    scaffold subcommand accepts."""

    def test_init_help_exits_zero_and_lists_all_flags(self):
        result = _run_module("init", "--help")
        self.assertEqual(
            result.returncode, 0,
            "S2: `modelb-axi init --help` must exit 0; got "
            f"exit={result.returncode} stdout={result.stdout!r} "
            f"stderr={result.stderr!r}",
        )
        required_flags = [
            "--name", "--token", "--acronym", "--mode", "--repo-shape",
            "--stacks", "--harnesses", "--owner", "--target", "--dry-run",
            "--no-commit", "--register",
        ]
        missing = [flag for flag in required_flags if flag not in result.stdout]
        self.assertEqual(
            missing, [],
            "S2: `init --help` must list every scaffold flag; missing "
            f"{missing} from stdout={result.stdout!r}",
        )

    def test_register_help_says_it_registers_the_project_on_the_crucible_board(self):
        """CR-MDB-106 §S3.3 (AC5): ``--register``'s help is exactly the spec's text — it no
        longer offers Sandesh registrations or manual-step notes (R1)."""
        from modelb_axi.cli import _build_parser
        sub = next(a for a in _build_parser()._actions  # stdlib argparse: the declared actions
                   if isinstance(a, argparse._SubParsersAction))
        register = [a for a in sub.choices["init"]._actions if "--register" in a.option_strings]
        self.assertEqual(len(register), 1, "init declares one --register option")
        self.assertEqual(
            register[0].help,
            "register the project on the Crucible board with its client's project-create "
            "(default: the Setup section lists the step)",
        )


class ScaffoldModeEntryTest(unittest.TestCase):
    """§S2 AC -- with a valid install.toml present under $MODELB_HOME, a
    bare non-interactive invocation (no subcommand) banners scaffold mode
    and proposes `init`, exiting 0."""

    def setUp(self):
        self._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-scaffold-home-")

    def tearDown(self):
        shutil.rmtree(self._tmp_home, ignore_errors=True)

    def test_bare_invocation_with_install_toml_banners_scaffold_and_proposes_init(self):
        _write_install_toml(self._tmp_home)
        result = _run_module("--yes", "--modelb-home", self._tmp_home)
        self.assertEqual(
            result.returncode, 0,
            "S2: bare non-interactive invocation with install.toml present "
            f"must exit 0; got exit={result.returncode} "
            f"stdout={result.stdout!r} stderr={result.stderr!r}",
        )
        # CR-MDB-033 \u00a7S6: stdout carries nothing but the AXI envelope
        # now (verb `install`); these are PROSE checks over the human
        # scaffold-mode banner, which moved to stderr.
        self.assertIn(
            "scaffold", result.stderr.lower(),
            "S2: with install.toml present, stderr must banner scaffold "
            f"mode; got stderr={result.stderr!r}",
        )
        self.assertIn(
            "init", result.stderr.lower(),
            "S2: the scaffold-mode banner must propose running `init`; got "
            f"stderr={result.stderr!r}",
        )
        # NEGATIVE -- must not re-enter the installer flow.
        self.assertNotIn(
            "installer flow", result.stderr.lower(),
            f"S2: must not re-enter the installer flow; got stderr={result.stderr!r}",
        )


class InitDryRunTest(unittest.TestCase):
    """§S2 AC -- `init --dry-run` with a full flag set writes NOTHING
    under --target and emits a TOON envelope on stdout naming
    `axi.verb == "init"` with a true `dry_run` field."""

    def setUp(self):
        self._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-init-home-")
        self._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-init-target-")
        # CR-MDB-112 §S3.4: a python init reads the declaration schema from $HOME's Crucible
        # manifest, so the run's HOME names the fixture schema -- never the installed one -- and
        # no missing schema is warned.
        self._user_home = tempfile.mkdtemp(prefix="modelb-axi-init-user-home-")
        write_declaration_manifest(self._user_home, declaration_schema_fixture())

    def tearDown(self):
        shutil.rmtree(self._tmp_home, ignore_errors=True)
        shutil.rmtree(self._tmp_target, ignore_errors=True)
        shutil.rmtree(self._user_home, ignore_errors=True)

    def _full_flags(self):
        return [
            "init",
            "--name", "X", "--token", "x", "--acronym", "XX",
            "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", "python", "--owner", "tester",
            "--target", self._tmp_target, "--dry-run",
        ]

    def test_dry_run_with_install_toml_writes_nothing_and_emits_toon_envelope(self):
        _write_install_toml(self._tmp_home)
        result = _run_module(
            "--yes", *self._full_flags(), "--modelb-home", self._tmp_home,
            env_overrides={"HOME": self._user_home},
        )
        self.assertEqual(
            result.returncode, 0,
            "S2: `init --dry-run` with a full flag set must exit 0; got "
            f"exit={result.returncode} stdout={result.stdout!r} "
            f"stderr={result.stderr!r}",
        )
        # NEGATIVE / bound -- --target must remain a genuinely empty dir.
        listing = sorted(os.listdir(self._tmp_target))
        self.assertEqual(
            listing, [],
            f"S2: `--dry-run` must write NOTHING under --target; found {listing!r}",
        )
        envelope = decode_envelope_or_fail(
            self, result.stdout, "S2: init --dry-run stdout must parse as a TOON envelope",
        )
        axi = envelope.get("axi", {})
        self.assertEqual(
            axi.get("verb"), "init",
            f"S2: envelope axi.verb must be 'init'; got envelope={envelope!r}",
        )
        self.assertIs(
            axi.get("dry_run"), True,
            f"S2: envelope axi.dry_run must be true; got envelope={envelope!r}",
        )

    def test_dry_run_envelope_reports_ok_true_with_no_warnings(self):
        _write_install_toml(self._tmp_home)
        result = _run_module(
            "--yes", *self._full_flags(), "--modelb-home", self._tmp_home,
            env_overrides={"HOME": self._user_home},
        )
        envelope = decode_envelope_or_fail(
            self, result.stdout, "S2: init --dry-run stdout must parse as a TOON envelope",
        )
        axi = envelope.get("axi", {})
        # POSITIVE -- a clean dry-run reports ok:true.
        self.assertIs(
            axi.get("ok"), True,
            f"S2: envelope axi.ok must be true for a clean dry-run; got envelope={envelope!r}",
        )
        # NEGATIVE / bound -- a clean run carries no warnings.
        self.assertEqual(
            axi.get("warnings", None), [],
            f"S2: envelope axi.warnings must be an empty list; got envelope={envelope!r}",
        )


class HarnessSeamTest(unittest.TestCase):
    """§S2 AC -- `--harnesses` is the DEV-ONLY override of the installed
    set when install.toml is absent; without install.toml AND without
    --harnesses, `init` refuses to guess and fails non-zero naming
    install.toml."""

    def setUp(self):
        self._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-devharness-home-")
        self._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-devharness-target-")

    def tearDown(self):
        shutil.rmtree(self._tmp_home, ignore_errors=True)
        shutil.rmtree(self._tmp_target, ignore_errors=True)

    def _full_flags(self, *, harnesses=None):
        flags = [
            "init",
            "--name", "X", "--token", "x", "--acronym", "XX",
            "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", "python", "--owner", "tester",
            "--target", self._tmp_target, "--dry-run",
        ]
        if harnesses is not None:
            flags += ["--harnesses", harnesses]
        return flags

    def test_dev_override_harnesses_without_install_toml_dry_run_succeeds(self):
        # No install.toml written under self._tmp_home -- installer-state.
        result = _run_module(
            "--yes", *self._full_flags(harnesses="pi"),
            "--modelb-home", self._tmp_home,
        )
        self.assertEqual(
            result.returncode, 0,
            "S2: `init --dry-run --harnesses pi` without "
            "install.toml (dev override) must still succeed; got "
            f"exit={result.returncode} stdout={result.stdout!r} "
            f"stderr={result.stderr!r}",
        )
        listing = sorted(os.listdir(self._tmp_target))
        self.assertEqual(
            listing, [],
            f"S2: dev-override dry-run must still write NOTHING under --target; found {listing!r}",
        )

    def test_missing_install_toml_and_missing_harnesses_fails_naming_install_toml(self):
        # Neither install.toml nor --harnesses -- the seam must refuse to
        # guess the installed harness set.
        result = _run_module(
            "--yes", *self._full_flags(harnesses=None),
            "--modelb-home", self._tmp_home,
        )
        self.assertNotEqual(
            result.returncode, 0,
            "S2: `init` without install.toml and without --harnesses must "
            f"fail non-zero (never guess harnesses); got exit="
            f"{result.returncode} stdout={result.stdout!r} "
            f"stderr={result.stderr!r}",
        )
        combined = (result.stdout + result.stderr).lower()
        self.assertIn(
            "install.toml", combined,
            "S2: the failure message must name install.toml as the missing "
            f"seam; got stdout={result.stdout!r} stderr={result.stderr!r}",
        )
        listing = sorted(os.listdir(self._tmp_target))
        self.assertEqual(
            listing, [],
            f"S2: a failed init must write NOTHING under --target; found {listing!r}",
        )


def _stale_install_toml(home: Path, *, allow_missing: bool) -> None:
    """An ``install.toml`` recording a retired harness id, a target root and stacks, and
    (when ``allow_missing``) ``allow_missing_capabilities = true``."""
    home.mkdir(parents=True, exist_ok=True)
    lines = ["[install]", 'version = "0.1.0"', 'harnesses = ["claude-code"]',
             'target_root = "/nonexistent/mdb recovery target"', 'stacks = ["bun", "python"]']
    if allow_missing:
        lines.append("allow_missing_capabilities = true")
    (home / "install.toml").write_text("\n".join(lines + ["", "[files]", ""]), encoding="utf-8")


class HarnessRecoveryCommandTest(unittest.TestCase):
    """CR-MDB-031 C5 F6 -- the recovery re-run printed for a stale recorded harness id keeps
    ``--allow-missing-capabilities`` when ``install.toml`` recorded it true (the re-run would
    otherwise fail the pre-flight the original install passed with the override)."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="modelb-axi-recovery-")

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _argv(self, *, allow_missing: bool) -> list:
        from modelb_axi import scaffold

        home = Path(self._tmp) / ("allow" if allow_missing else "strict")
        _stale_install_toml(home, allow_missing=allow_missing)
        argv = shlex.split(scaffold.harness_recovery_command(home))
        self.assertEqual(argv[:2], ["modelb-axi", "--reinstall"], f"argv={argv!r}")
        for flag, value in (("--modelb-home", str(home)),
                            ("--target-root", "/nonexistent/mdb recovery target"),
                            ("--stacks", "bun,python"), ("--harnesses", "pi")):
            self.assertEqual(argv[argv.index(flag) + 1], value, f"{flag}: argv={argv!r}")
        return argv

    def test_recorded_allow_missing_capabilities_is_carried_into_the_recovery(self):
        self.assertIn("--allow-missing-capabilities", self._argv(allow_missing=True))

    def test_recovery_omits_the_override_when_install_toml_did_not_record_it(self):
        self.assertNotIn("--allow-missing-capabilities", self._argv(allow_missing=False))

    def test_the_refusal_message_carries_the_same_recovery(self):
        from modelb_axi import scaffold
        from modelb_axi.harness import UnknownHarnessError

        home = Path(self._tmp) / "refusal"
        _stale_install_toml(home, allow_missing=True)
        with self.assertRaises(UnknownHarnessError) as raised:
            scaffold.reject_recorded_harnesses(home)
        self.assertIn(f"`{scaffold.harness_recovery_command(home)}`", str(raised.exception))
        self.assertIn("--allow-missing-capabilities", str(raised.exception))


class MemoryTemplateFamilyCoverageTest(unittest.TestCase):
    """CR-MDB-031 C5 F7 -- no stack's material ships to every project as if stack-neutral.

    MIGRATED (CR-MDB-060 §S1.1/§S3.1; were test_every_stack_prefixed_memory_template_has_a_family
    and test_detector_bites_on_an_unmapped_or_self_excluding_prefix): the memory templates and
    ``MEMORY_TEMPLATE_FAMILIES`` are gone; a stack's notes are its stack skill's reference, rendered
    only for the stacks the skill is declared for (``tests.test_agent_generator.StackSkillsRenderTest``)."""

    def test_no_memory_template_directory_and_no_families_table_remain(self):
        from modelb_axi import scaffold

        self.assertFalse((REPO_ROOT / "skills-src" / "memory-templates").exists(),
                         "CR-MDB-060 §S3.1: skills-src/memory-templates/ no longer exists")
        self.assertFalse(hasattr(scaffold, "MEMORY_TEMPLATE_FAMILIES"),
                         "CR-MDB-060 §S3.1: scaffold.MEMORY_TEMPLATE_FAMILIES is gone")


class StdlibOnlyImportScanTest(unittest.TestCase):
    """§S2 AC -- the scaffold flow lives in the stdlib-only `modelb_axi`
    package; scan every module's imports statically (AST, not execution)
    so a new module can never sneak in a third-party runtime dependency."""

    def test_all_modelb_axi_modules_import_only_stdlib_or_local(self):
        stdlib_names = set(sys.stdlib_module_names)
        offenders = {}
        for path in sorted(MODULE_DIR.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            bad = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        if top != "modelb_axi" and top not in stdlib_names:
                            bad.add(top)
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        continue  # relative import -- local, always fine
                    top = (node.module or "").split(".")[0]
                    if top and top != "modelb_axi" and top not in stdlib_names:
                        bad.add(top)
            if bad:
                offenders[path.name] = sorted(bad)
        self.assertEqual(
            offenders, {},
            "S2: every modelb_axi/*.py module must import only stdlib or "
            f"local (modelb_axi.*) modules; found third-party imports: {offenders!r}",
        )


class InitEmissionSoloRunTest(unittest.TestCase):
    """§S3 AC -- a solo, standalone, single-stack `init` run (installed
    harness set = pi per the test's install.toml fixture -- flipped from
    claude-code by CR-MDB-031 §S1) emits the full committed set: registry
    `.env`/`.env.local`, the docs model, `AGENTS.md`, in-repo memory, the git+commit
    state, and the hooks seam note. One subprocess run shared read-only
    across the test methods below (mirrors the class-level shared-fixture
    style already used for HarnessTargetingTest in test_installer.py)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-emit-home-")
        cls._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-emit-target-")
        _write_install_toml(cls._tmp_home, harnesses=("pi",))
        cls._result = _run_module(
            "--yes", "init",
            "--name", "X", "--token", "xproj", "--acronym", "XP",
            "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", "python", "--owner", "tester",
            "--target", cls._tmp_target,
            "--modelb-home", cls._tmp_home,
        )
        cls._target = Path(cls._tmp_target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp_home, ignore_errors=True)
        shutil.rmtree(cls._tmp_target, ignore_errors=True)

    def test_env_and_env_local_registry_and_gitignore_contract(self):
        env_path = self._target / ".env"
        self.assertTrue(
            env_path.is_file(),
            "S3.1: `.env` must be emitted at the project root; init "
            f"exit={self._result.returncode} stderr={self._result.stderr!r}",
        )
        env = _parse_env_file(env_path)
        # POSITIVE -- all five registry keys, mode-aware orchestrator label.
        self.assertEqual(env.get("PROJECT_NAME"), "X", f"S3.1: got env={env!r}")
        self.assertEqual(env.get("PROJECT_TOKEN"), "xproj", f"S3.1: got env={env!r}")
        self.assertEqual(env.get("PROJECT_ACRONYM"), "XP", f"S3.1: got env={env!r}")
        self.assertEqual(env.get("REPO_OWNER"), "tester", f"S3.1: got env={env!r}")
        # MIGRATED at CR-MDB-118 (§S1.2): the orchestrator key is WORKFLOW_ORCHESTRATOR (present,
        # vidushi-<token> solo); the retired ORCHESTRATOR_LABEL is absent.
        self.assertEqual(
            env.get("WORKFLOW_ORCHESTRATOR"), "vidushi-xproj",
            f"CR-MDB-118 §S1.2: WORKFLOW_ORCHESTRATOR must be vidushi-<token> in solo mode; "
            f"got env={env!r}",
        )
        self.assertNotIn("ORCHESTRATOR_LABEL", env,
                         f"CR-MDB-118 §S1.2: no .env carries ORCHESTRATOR_LABEL; got env={env!r}")
        # CR-MDB-100 §S4.1/§S4.4: `.env` records the mode from --mode, in the schema's order,
        # on the line directly before WORKFLOW_ORCHESTRATOR.
        self.assertEqual(env.get("ORCHESTRATION_MODE"), "solo", f"got env={env!r}")
        keys = [ln.split("=", 1)[0] for ln in env_path.read_text(encoding="utf-8").splitlines()
                if "=" in ln and not ln.startswith("#")]
        self.assertEqual(keys.index("ORCHESTRATION_MODE") + 1, keys.index("WORKFLOW_ORCHESTRATOR"),
                         f"CR-MDB-100 §S4.1: placed before WORKFLOW_ORCHESTRATOR; keys={keys!r}")
        # MIGRATED at CR-MDB-082 (§S5.2): the root .env ends with the installed version.
        self.assertEqual((env.get("MODELB_VERSION"), keys[-1]),
                         (modelb_axi.__version__, "MODELB_VERSION"), f"keys={keys!r}")
        env_local_path = self._target / ".env.local"
        self.assertTrue(
            env_local_path.is_file(),
            "S3.1: `.env.local` must be emitted; target listing="
            f"{list(self._target.iterdir()) if self._target.exists() else 'MISSING'}",
        )
        gitignore_text = (self._target / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(
            ".env.local", gitignore_text,
            f"S3.1/S4: `.gitignore` must ignore `.env.local`; got {gitignore_text!r}",
        )
        env_local = _parse_env_file(env_local_path)
        # Migrated (CR-MDB-043 \u00a7S1/\u00a7S2): CRUCIBLE_PROJECT_KEY moved to the
        # committed root `.env` (where Crucible's client reads it), seeded as an
        # empty placeholder; `.env.local` stays the overlay with no schema key.
        self.assertEqual(
            env.get("CRUCIBLE_PROJECT_KEY"), "",
            f"S3.1: `.env` must seed CRUCIBLE_PROJECT_KEY as an empty placeholder; got {env!r}",
        )
        self.assertNotIn(
            "CRUCIBLE_PROJECT_KEY", env_local,
            f"CR-MDB-043: `.env.local` must no longer carry CRUCIBLE_PROJECT_KEY; got {env_local!r}",
        )

    def test_docs_model_specs_dir_header_lines_and_research_dir(self):
        # MIGRATED at CR-MDB-048 C2 RED (§S2; was test_docs_model_queue_readme_and_research_dir):
        # init writes no queue README; docs/changes/ (the specs' home) exists through its
        # .gitkeep, and the README's header slots are lines of the root AGENTS.md — Design
        # contract, Evidence base and Ontology, and no target release or queue table.
        changes = self._target / "docs" / "changes"
        self.assertFalse(
            (changes / "README.md").exists(),
            f"CR-MDB-048 §S2: no `docs/changes/README.md` is emitted; init stderr={self._result.stderr!r}",
        )
        self.assertTrue(
            (changes / ".gitkeep").is_file(),
            f"CR-MDB-048 §S2: `docs/changes/.gitkeep` must be emitted; init stderr={self._result.stderr!r}",
        )
        agents_md = (self._target / "AGENTS.md").read_text(encoding="utf-8")
        for slot in ("Design contract", "Evidence base", "Ontology"):
            self.assertIn(
                slot, agents_md,
                f"CR-MDB-048 §S2: AGENTS.md must carry the header slot {slot!r}; got {agents_md!r}",
            )
        self.assertNotIn("Target release", agents_md, "CR-MDB-048 §S2: no target release")
        self.assertNotIn(
            "| CR | Title | Wave | Depends on |", agents_md,
            "CR-MDB-048 §S2: the queue table is on the Crucible board, not in a file",
        )
        self.assertTrue(
            (self._target / "docs" / "research").is_dir(),
            "S3.2: `docs/research/` must exist",
        )

    def test_agents_md_identity_freeze_and_claude_md_symlink(self):
        agents_path = self._target / "AGENTS.md"
        self.assertTrue(
            agents_path.is_file(),
            f"S3.3: `AGENTS.md` must be emitted; init stderr={self._result.stderr!r}",
        )
        content = agents_path.read_text(encoding="utf-8")
        self.assertIn("xproj", content, f"S3.3: AGENTS.md must carry the token; got content={content!r}")
        self.assertIn("XP", content, f"S3.3: AGENTS.md must carry the acronym; got content={content!r}")
        # CR-MDB-100 §S4.4: the identity section's orchestrator line, exactly.
        self.assertEqual(
            [ln for ln in content.splitlines() if ln.startswith("- Orchestrator")],
            ["- Orchestrator: `WORKFLOW_ORCHESTRATOR` in `.env` is `vidushi-xproj`; mode: "
             "`ORCHESTRATION_MODE` in `.env` is `solo` (mode-aware — solo `vidushi-<token>`, "
             "multi `Mainline-<token>`; a Track sets `track<N>-<token>` at launch)."],
            f"CR-MDB-100 §S4.4; got content={content!r}",
        )
        # Migrated (CR-MDB-036 \u00a7S6): the capability contract now names the
        # python toolchain (`python3`), so a whole-file "python" check would
        # pass with the skill freeze gone -- scope it to the freeze section.
        freeze = _md_section(content, "## Skill freeze")
        self.assertIn(
            "python", freeze.lower(),
            f"S3.3: AGENTS.md's skill-freeze section must carry the python stack; got section={freeze!r} content={content!r}",
        )
        self.assertIn(
            "grouping of CRs", content,
            f"S3.3: AGENTS.md must carry the wave definition phrase; got content={content!r}",
        )
        # NEGATIVE -- post-036 run-context note: zero WORKFLOW_CYCLE_ID occurrences.
        self.assertNotIn(
            "WORKFLOW_CYCLE_ID", content,
            f"S3.3: AGENTS.md must carry zero WORKFLOW_CYCLE_ID occurrences; got content={content!r}",
        )
        # CR-MDB-031 §S1: the CLAUDE.md symlink half is retired with the
        # claude-code anchor.

    def test_agents_md_workflow_rules_carry_the_tool_learning_rule(self):
        """CR-MDB-119 §S4/AC7: the project `AGENTS.md` init renders carries the rule for
        learning a tool by running it, exactly, as a top-level rule of its Workflow rules (its
        whitespace runs collapsed, since markdown may wrap it)."""
        content = (self._target / "AGENTS.md").read_text(encoding="utf-8")
        rules = _md_section(content, "## Workflow rules")
        self.assertIn(
            "grouping of CRs", rules,
            f"precondition: the Workflow rules section was read; got section={rules!r}",
        )
        self.assertIn(
            TOOL_LEARNING_RULE, one_spaced(rules),
            f"CR-MDB-119 §S4/AC7: the Workflow rules carry the sentence exactly; got section={rules!r}",
        )
        self.assertEqual(
            one_spaced(content).count(TOOL_LEARNING_RULE), 1,
            f"CR-MDB-119 §S4: AGENTS.md states the rule once, in its Workflow rules; got content={content!r}",
        )

    def test_agents_md_workflow_rules_carry_the_cleanup_rule_once(self):
        """CR-MDB-124 §S1/§S2/AC1: the project `AGENTS.md` init renders carries the rule for who
        removes a temporary file, exactly, as a top-level rule of its Workflow rules, and states it
        exactly once in the whole file (whitespace runs collapsed, since markdown may wrap it)."""
        content = (self._target / "AGENTS.md").read_text(encoding="utf-8")
        rules = _md_section(content, "## Workflow rules")
        self.assertIn(
            "grouping of CRs", rules,
            f"precondition: the Workflow rules section was read; got section={rules!r}",
        )
        self.assertIn(
            CLEANUP_RULE, one_spaced(rules),
            f"CR-MDB-124 §S2/AC1: the Workflow rules carry the sentence exactly; got section={rules!r}",
        )
        self.assertEqual(
            one_spaced(content).count(CLEANUP_RULE), 1,
            f"CR-MDB-124 AC1: AGENTS.md states the rule exactly once; got content={content!r}",
        )

    def test_no_docs_memory_and_no_stack_notes_for_python(self):
        # MIGRATED (CR-MDB-060 §S3.1; was test_memory_docs_index_and_stack_filtered_templates):
        # init writes no docs/memory/ — no INDEX.md, no template copy, stack-neutral or not — and a
        # `--stacks python` run renders no stack's orchestration notes.
        self.assertEqual(self._result.returncode, 0, f"init stderr={self._result.stderr!r}")
        self.assertFalse(
            (self._target / "docs" / "memory").exists(),
            f"CR-MDB-060 §S3.1: `docs/memory/` must not be emitted; init stderr={self._result.stderr!r}",
        )
        self.assertEqual(
            sorted(p.relative_to(self._target).as_posix()
                   for p in self._target.rglob("orchestration.md")),
            [],
            "S3.4: `--stacks python` emits no stack's orchestration notes",
        )

    def test_git_repo_on_develop_with_single_commit_and_clean_porcelain(self):
        git_dir = self._target / ".git"
        self.assertTrue(
            git_dir.is_dir(),
            f"S3.5: `init` must create a git repo under --target; init stderr={self._result.stderr!r}",
        )
        branch = subprocess.run(
            ["git", "-C", str(self._target), "branch", "--show-current"],
            capture_output=True, text=True,
        )
        self.assertEqual(
            branch.stdout.strip(), "develop",
            f"S3.5: repo must be checked out on develop; got stdout={branch.stdout!r} stderr={branch.stderr!r}",
        )
        master = subprocess.run(
            ["git", "-C", str(self._target), "rev-parse", "--verify", "master"],
            capture_output=True, text=True,
        )
        self.assertEqual(
            master.returncode, 0,
            f"S3.5: a `master` ref must exist; stdout={master.stdout!r} stderr={master.stderr!r}",
        )
        commit_count = subprocess.run(
            ["git", "-C", str(self._target), "rev-list", "--all", "--count"],
            capture_output=True, text=True,
        )
        self.assertEqual(
            commit_count.stdout.strip(), "1",
            f"S4: exactly one initial commit is expected; got count={commit_count.stdout!r}",
        )
        porcelain = subprocess.run(
            ["git", "-C", str(self._target), "status", "--porcelain"],
            capture_output=True, text=True,
        )
        # POSITIVE -- a genuinely gitignored file never shows up in plain
        # `git status --porcelain` output at all; a non-empty porcelain
        # here would mean either something is left uncommitted OR
        # `.env.local` is NOT actually ignored (both are failures).
        self.assertEqual(
            porcelain.stdout.strip(), "",
            f"S4: `git status --porcelain` must be EMPTY (committed set "
            f"clean, `.env.local` genuinely gitignored); got porcelain={porcelain.stdout!r}",
        )
        env_local_path = self._target / ".env.local"
        self.assertTrue(
            env_local_path.is_file(),
            "S3.1/S4: `.env.local` must exist on disk even though it is "
            f"gitignored; target listing={list(self._target.iterdir()) if self._target.exists() else 'MISSING'}",
        )
        check_ignore = subprocess.run(
            ["git", "-C", str(self._target), "check-ignore", ".env.local"],
            capture_output=True, text=True,
        )
        self.assertEqual(
            check_ignore.returncode, 0,
            "S4: `.env.local` must be genuinely gitignored (`git "
            f"check-ignore` must exit 0); got exit={check_ignore.returncode} "
            f"stdout={check_ignore.stdout!r} stderr={check_ignore.stderr!r}",
        )

    def test_hooks_readme_names_cr_mdb_015(self):
        """AMENDED (sanctioned CR-MDB-015 013-gate amendment, per the CR's
        Context section): this gate originally pinned the C1 seam-
        placeholder text ("pending the CR-MDB-015 compiler" + the inert
        `{"hooks": []}` JSON block). Now that §S5 fills the seam for real,
        the placeholder is retired -- the gate retargets to the REAL
        emission: `hooks/README.md` must carry the §S4 compiler's
        per-harness report, naming the installed harness ("pi" -- flipped
        from "claude-code" by CR-MDB-031 §S1)
        and the always-on `ambient-board-status` hook, rather than the
        old placeholder. The method name is kept unchanged (it is cited by
        name in the CR's Context section as "the sanctioned gate") -- only
        the body's assertions retarget.
        """
        hooks_readme = self._target / "hooks" / "README.md"
        self.assertTrue(
            hooks_readme.is_file(),
            f"S3.7/S5: `hooks/README.md` must be emitted; init stderr={self._result.stderr!r}",
        )
        content = hooks_readme.read_text(encoding="utf-8")
        # POSITIVE -- the real compiler report names the installed harness.
        self.assertIn(
            "### pi", content,
            "S5: hooks/README.md must carry the compiler report naming the "
            f"emitted harness 'pi'; got content={content!r}",
        )
        # POSITIVE -- and the always-on ambient-board-status hook.
        self.assertIn(
            "ambient-board-status", content,
            "S5: hooks/README.md must name the ambient-board-status hook "
            f"in the compiler report; got content={content!r}",
        )
        # NEGATIVE -- the C1 seam placeholder text is retired.
        self.assertNotIn(
            "pending the CR-MDB-015 compiler", content,
            "S5: the C1 placeholder text must be replaced by the real "
            f"compiler report; got content={content!r}",
        )

    def test_non_dry_init_success_envelope_reports_ok_true_with_files_emitted_count(self):
        self.assertEqual(
            self._result.returncode, 0,
            "S3/S6: a full non-dry init run must exit 0; got "
            f"exit={self._result.returncode} stdout={self._result.stdout!r} "
            f"stderr={self._result.stderr!r}",
        )
        envelope = decode_envelope_or_fail(
            self, self._result.stdout,
            "S6: a non-dry `init` success must still emit a parseable TOON envelope",
        )
        axi = envelope.get("axi", {})
        self.assertIs(
            axi.get("ok"), True,
            f"S6: a successful non-dry init must report axi.ok true; got envelope={envelope!r}",
        )
        count_field = next(
            (k for k in ("emitted", "files_emitted", "planned") if k in axi), None,
        )
        self.assertIsNotNone(
            count_field,
            "S6: the success envelope must carry a files-emitted count/list "
            f"field (emitted/files_emitted/planned); got envelope={envelope!r}",
        )
        value = axi[count_field]
        count = len(value) if isinstance(value, list) else value
        # NEGATIVE / bound -- at least the 8 base committed-set files, loosely pinned.
        self.assertGreaterEqual(
            count, 8,
            "S6: the files-emitted count/list must cover at least the base "
            f"committed set (>=8); got {count_field}={value!r}",
        )


class HooksSeamSoloRustEmissionTest(unittest.TestCase):
    """§S5 AC (CR-MDB-015) -- a solo, single-stack `rust` init (pi-only
    install.toml fixture -- flipped from claude-code by CR-MDB-031 §S1)
    fills the hooks seam: stack/mode-derived neutral-schema TOML instances
    land under `hooks/instances/<command>.toml` (one instance per hook --
    schema.md v1's "one instance per hook" line), and the §S4 compiler
    wires the emitted instances for the installed harness.

    Derived stack/mode selection table (documented per dispatch instruction,
    from §S5's "cargo guard only for rust stacks; worktree/CR guards only
    for multi mode; ambient-board-status always" rule plus each guard's own
    nature -- schema.md v1's security-class list and each script's own
    stdlib docstring). The CR text pins ONLY the rows this test and
    HooksSeamMultiPythonEmissionTest assert on (cargo/mvn stack-gating,
    worktree/CR mode-gating, ambient-status always-on); it is silent on
    `post-regression-disk-reminder`'s exact gating for THIS scenario, so
    neither its presence nor its absence is asserted below -- only the
    pinned rows:

        hook                                    | stack gate               | mode gate
        -----------------------------------------|--------------------------|----------
        ambient-board-status                      | none (always)            | none (always)
        block-direct-cargo-test                   | stacks ∩ {rust}          | none
        block-direct-mvn-test                     | stacks ∩ {java, quarkus} | none
        block-direct-python-test                  | stacks ∩ {python}        | none
        block-direct-bun-test                     | stacks ∩ {bun}           | none
        block-write-outside-worktree              | none (stack-neutral)     | multi only
        block-cr-completed-without-spec-update    | none (stack-neutral)     | multi only
        post-regression-disk-reminder             | none (stack-neutral per  | UNPINNED by
                                                   | dispatch note)           | this CR slice

    MIGRATED (CR-MDB-062 C4 RED, §S7): the python and bun runner hooks are
    the two rows CR-MDB-062 adds -- each `pre-tool-use`, `bash`, `core`,
    `closed`, emitted exactly for its stack. The table comment above
    `scaffold._hook_instances` carries both rows
    (HookInstancesRunnerRowsTest pins it).
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-hooks-rust-home-")
        cls._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-hooks-rust-target-")
        _write_install_toml(cls._tmp_home, harnesses=("pi",))
        cls._result = _run_module(
            "--yes", "init",
            "--name", "X", "--token", "xproj", "--acronym", "XP",
            "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", "rust", "--owner", "tester",
            "--target", cls._tmp_target,
            "--modelb-home", cls._tmp_home,
            env_overrides=_NO_SCHEMA_HOME,
        )
        cls._target = Path(cls._tmp_target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp_home, ignore_errors=True)
        shutil.rmtree(cls._tmp_target, ignore_errors=True)

    def _instance_path(self, command):
        return self._target / "hooks" / "instances" / f"{command}.toml"

    def test_cargo_guard_and_ambient_status_toml_instances_emitted_with_correct_fields(self):
        cargo_path = self._instance_path("block-direct-cargo-test")
        self.assertTrue(
            cargo_path.is_file(),
            "S5: a `--stacks rust` init must emit the cargo-guard neutral "
            f"schema instance at {cargo_path}; init exit={self._result.returncode} "
            f"stderr={self._result.stderr!r}",
        )
        with open(cargo_path, "rb") as fh:
            cargo_instance = tomllib.load(fh)
        self.assertEqual(
            cargo_instance.get("command"), "block-direct-cargo-test",
            f"S5: got instance={cargo_instance!r}",
        )
        self.assertEqual(
            cargo_instance.get("event"), "pre-tool-use",
            f"S5: cargo guard is a pre-tool-use hook; got instance={cargo_instance!r}",
        )
        # POSITIVE -- security-class (block-*) hooks MUST declare
        # fail_direction (schema.md v1).
        self.assertIn(
            cargo_instance.get("fail_direction"), ("open", "closed"),
            "S5: the cargo guard is security-class and must declare "
            f"fail_direction; got instance={cargo_instance!r}",
        )

        ambient_path = self._instance_path("ambient-board-status")
        instances_dir = self._target / "hooks" / "instances"
        self.assertTrue(
            ambient_path.is_file(),
            "S5: ambient-board-status must always be emitted; hooks/instances "
            f"listing={list(instances_dir.iterdir()) if instances_dir.is_dir() else 'MISSING'}",
        )
        with open(ambient_path, "rb") as fh:
            ambient_instance = tomllib.load(fh)
        self.assertEqual(
            ambient_instance.get("command"), "ambient-board-status",
            f"S5: got instance={ambient_instance!r}",
        )
        self.assertEqual(
            ambient_instance.get("event"), "session-start",
            f"S5: ambient-board-status is a session-start hook; got instance={ambient_instance!r}",
        )

    def test_mvn_and_worktree_and_cr_completed_guard_instances_not_emitted_for_solo_rust(self):
        # NEGATIVE -- no java/quarkus stack selected, so the mvn guard must
        # not appear.
        self.assertFalse(
            self._instance_path("block-direct-mvn-test").exists(),
            "S5: `--stacks rust` (no java/quarkus) must not emit the mvn-"
            "guard instance",
        )
        # NEGATIVE -- solo mode, so neither the worktree nor the CR-
        # completion guard may appear.
        self.assertFalse(
            self._instance_path("block-write-outside-worktree").exists(),
            "S5: solo mode must not emit the worktree guard instance",
        )
        self.assertFalse(
            self._instance_path("block-cr-completed-without-spec-update").exists(),
            "S5: solo mode must not emit the CR-completion guard instance",
        )

    def test_python_and_bun_runner_hooks_not_emitted_for_solo_rust(self):
        # Fixture precondition: the run emitted a tree at all, so an absence
        # below is the selection's, not a failed init's.
        self.assertEqual(
            self._result.returncode, 0,
            f"init must succeed; stdout={self._result.stdout!r} "
            f"stderr={self._result.stderr!r}",
        )
        # NEGATIVE -- CR-MDB-062 §S7: each runner hook only for its stack.
        for command in ("block-direct-python-test", "block-direct-bun-test"):
            self.assertFalse(
                self._instance_path(command).exists(),
                f"CR-MDB-062 §S7: `--stacks rust` must not emit {command!r}",
            )

    def test_hooks_instances_holds_exactly_the_solo_rust_files(self):
        # CR-MDB-100 §S2.1: the git flow hook joins every project's instances.
        instances_dir = self._target / "hooks" / "instances"
        self.assertEqual(
            sorted(p.name for p in instances_dir.iterdir()) if instances_dir.is_dir() else None,
            ["ambient-board-status.toml", "block-direct-cargo-test.toml",
             "block-raw-git-flow.toml", "post-regression-disk-reminder.toml"],
            f"init exit={self._result.returncode} stderr={self._result.stderr!r}",
        )

    def test_git_flow_hook_instance_emitted_and_wired_for_solo_rust(self):
        path = self._instance_path("block-raw-git-flow")
        self.assertTrue(path.is_file(), f"CR-MDB-100 §S2.1: expected {path}")
        with open(path, "rb") as fh:
            self.assertEqual(tomllib.load(fh), _GIT_FLOW_ROW)
        self.assertTrue(
            (self._target / ".pi" / "extensions" / "block-raw-git-flow.ts").is_file(),
            "CR-MDB-100 §S2: the instance is compiled for pi like every other",
        )


class HooksSeamMultiPythonEmissionTest(unittest.TestCase):
    """§S5 AC (CR-MDB-015) -- a `--mode multi:2 --stacks python` init emits
    the mode-gated worktree/CR-completion guard instances (multi only) and
    withholds the stack-gated cargo/mvn guards (python selects neither rust
    nor java/quarkus). See HooksSeamSoloRustEmissionTest's docstring for the
    full derived selection table this pair of test classes is pinned from.

    MIGRATED (CR-MDB-062 C4 RED, §S7): `--stacks python` now also emits
    `block-direct-python-test` (`pre-tool-use`, `bash`, `core`, `closed`) and
    still withholds the bun runner hook.
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-hooks-multi-home-")
        cls._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-hooks-multi-target-")
        _write_install_toml(cls._tmp_home, harnesses=("pi",))
        cls._result = _run_module(
            "--yes", "init",
            "--name", "X", "--token", "xproj", "--acronym", "XP",
            "--mode", "multi:2", "--repo-shape", "standalone",
            "--stacks", "python", "--owner", "tester",
            "--target", cls._tmp_target,
            "--modelb-home", cls._tmp_home,
        )
        cls._target = Path(cls._tmp_target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp_home, ignore_errors=True)
        shutil.rmtree(cls._tmp_target, ignore_errors=True)

    def _instance_path(self, command):
        return self._target / "hooks" / "instances" / f"{command}.toml"

    def test_env_records_the_multi_mode_and_the_mainline_orchestrator(self):
        """CR-MDB-100 §S4.3/§S4.4: `--mode multi:2` is written as ORCHESTRATION_MODE, and
        WORKFLOW_ORCHESTRATOR derives from it as before, `Mainline-<token>`."""
        env = _parse_env_file(self._target / ".env")
        self.assertEqual((env.get("ORCHESTRATION_MODE"), env.get("WORKFLOW_ORCHESTRATOR")),
                         ("multi:2", "Mainline-xproj"),
                         f"init stderr={self._result.stderr[-600:]!r}; env={env!r}")

    def test_worktree_and_cr_completed_guard_instances_emitted_for_multi_mode(self):
        for command in (
            "block-write-outside-worktree",
            "block-cr-completed-without-spec-update",
        ):
            path = self._instance_path(command)
            self.assertTrue(
                path.is_file(),
                f"S5: `--mode multi:2` must emit the {command!r} guard "
                f"instance; init exit={self._result.returncode} "
                f"stderr={self._result.stderr!r}",
            )
            with open(path, "rb") as fh:
                instance = tomllib.load(fh)
            self.assertEqual(
                instance.get("command"), command,
                f"S5: got instance={instance!r}",
            )
            # POSITIVE -- these are security-class (block-*) hooks too.
            self.assertIn(
                instance.get("fail_direction"), ("open", "closed"),
                f"S5: {command!r} is security-class and must declare "
                f"fail_direction; got instance={instance!r}",
            )

    def test_cargo_and_mvn_guard_instances_not_emitted_for_python_stack(self):
        # NEGATIVE / bound -- `--stacks python` selects neither rust nor
        # java/quarkus, so neither stack-gated guard may appear, even
        # though this run is multi-mode.
        self.assertFalse(
            self._instance_path("block-direct-cargo-test").exists(),
            "S5: `--stacks python` must not emit the cargo guard instance",
        )
        self.assertFalse(
            self._instance_path("block-direct-mvn-test").exists(),
            "S5: `--stacks python` (no java/quarkus) must not emit the mvn "
            "guard instance",
        )

    def test_python_runner_hook_instance_emitted_pre_tool_use_bash_core_closed(self):
        path = self._instance_path("block-direct-python-test")
        self.assertTrue(
            path.is_file(),
            "CR-MDB-062 §S7: a `--stacks python` init must emit the python "
            f"runner hook instance at {path}; init exit={self._result.returncode} "
            f"stderr={self._result.stderr!r}",
        )
        with open(path, "rb") as fh:
            instance = tomllib.load(fh)
        # POSITIVE/EXACT -- every field the instance carries, and no timeout.
        self.assertEqual(
            instance,
            {
                "event": "pre-tool-use",
                "matcher": "bash",
                "command": "block-direct-python-test",
                "tier": "core",
                "fail_direction": "closed",
            },
            f"CR-MDB-062 §S7: got instance={instance!r}",
        )

    def test_python_runner_hook_wired_for_pi(self):
        extension = self._target / ".pi" / "extensions" / "block-direct-python-test.ts"
        # POSITIVE -- the emitted instance is compiled for the installed
        # harness like every other (§S4 compiler).
        self.assertTrue(
            extension.is_file(),
            f"CR-MDB-062 §S7: pi wiring for the python runner hook at {extension}; "
            f"init exit={self._result.returncode} stderr={self._result.stderr!r}",
        )

    def test_bun_runner_hook_instance_not_emitted_for_python_stack(self):
        self.assertEqual(self._result.returncode, 0,
                         f"init must succeed; stderr={self._result.stderr!r}")
        # NEGATIVE -- the bun hook only for a bun stack.
        self.assertFalse(
            self._instance_path("block-direct-bun-test").exists(),
            "CR-MDB-062 §S7: `--stacks python` must not emit the bun runner hook",
        )

    def test_hooks_instances_holds_exactly_the_multi_python_files(self):
        # CR-MDB-100 §S2.1: the git flow hook joins every project's instances.
        instances_dir = self._target / "hooks" / "instances"
        self.assertEqual(
            sorted(p.name for p in instances_dir.iterdir()) if instances_dir.is_dir() else None,
            ["ambient-board-status.toml", "block-cr-completed-without-spec-update.toml",
             "block-direct-python-test.toml", "block-raw-git-flow.toml",
             "block-write-outside-worktree.toml", "post-regression-disk-reminder.toml"],
            f"init exit={self._result.returncode} stderr={self._result.stderr!r}",
        )

    def test_git_flow_hook_instance_emitted_and_wired_for_multi_python(self):
        path = self._instance_path("block-raw-git-flow")
        self.assertTrue(path.is_file(), f"CR-MDB-100 §S2.1: expected {path}")
        with open(path, "rb") as fh:
            self.assertEqual(tomllib.load(fh), _GIT_FLOW_ROW)
        self.assertTrue(
            (self._target / ".pi" / "extensions" / "block-raw-git-flow.ts").is_file(),
            "CR-MDB-100 §S2: the instance is compiled for pi like every other",
        )

    # -- CR-MDB-082 §S3.1/AC3: init writes every hook file under its ownership marker --------

    def _instances(self) -> list[dict]:
        from modelb_axi import scaffold

        return scaffold._hook_instances(["python"], "multi:2")

    def _hook_files(self) -> dict:
        """Every hook file init wrote, project-relative, with its text."""
        found = {}
        for pattern in (".pi/extensions/*.ts", "hooks/instances/*.toml", "hooks/README.md"):
            for path in sorted(self._target.glob(pattern)):
                found[path.relative_to(self._target).as_posix()] = path.read_text(
                    encoding="utf-8")
        return found

    def test_every_hook_file_init_writes_opens_with_its_ownership_marker(self):
        files = self._hook_files()
        commands = [instance["command"] for instance in self._instances()]
        self.assertEqual(
            sorted(files),
            sorted([f".pi/extensions/{c}.ts" for c in commands]
                   + [f"hooks/instances/{c}.toml" for c in commands] + ["hooks/README.md"]),
            f"init exit={self._result.returncode} stderr={self._result.stderr!r}")
        for rel, text in files.items():
            with self.subTest(file=rel):
                self.assertEqual(text.split("\n", 1)[0], hook_marker_line(rel, text),
                                 "CR-MDB-082 §S3.1: the first line is the marker over the rest")

    def test_each_hook_instance_is_its_marker_the_schema_line_and_its_fields(self):
        for instance in self._instances():
            rel = f"hooks/instances/{instance['command']}.toml"
            with self.subTest(file=rel):
                self.assertEqual(self._instance_path(instance["command"]).read_text(
                    encoding="utf-8"), hook_instance_text(instance),
                    "CR-MDB-082 §S3.1: the former two header lines are dropped")

    def test_hooks_readme_opens_with_the_rendered_by_lines_and_keeps_its_accounting(self):
        text = (self._target / "hooks" / "README.md").read_text(encoding="utf-8")
        self.assertEqual(text.split("\n")[1:7], list(HOOKS_README_OPENING),
                         "CR-MDB-082 §S3.1: the README's opening lines, exactly")
        self.assertIn("## Neutral-schema instances", text)
        self.assertEqual(text[text.index("## Neutral-schema instances"):],
                         hooks_readme_accounting(self._instances()),
                         "CR-MDB-082 §S3.1: the accounting is unchanged but for the trust note")

    def test_no_hook_file_names_a_cr_id(self):
        for rel, text in self._hook_files().items():
            with self.subTest(file=rel):
                self.assertEqual(CR_ID_PATTERN.findall(text), [],
                                 "CR-MDB-082 §S8.1/AC3: a hook file carries no CR id")


class PiWorktreeCarryAndClosedGuardsTest(unittest.TestCase):
    """§S6 AC (CR-MDB-030) -- the scaffold's `.gitignore` stops ignoring
    `.pi/` wholesale so a fresh `git worktree add` carries the project's
    `.pi/extensions/` (compiled pi hook shims) and `.pi/agents/` (subagent
    defs); every scaffold `block-*` guard instance is emitted
    `fail_direction: closed` (the pre-CR-030 value was `open`); and the old
    Claude-refusal rationale comment that justified `open` is gone from
    `scaffold.py`'s source.

    RUN CONTEXT -- one `--mode multi:2 --stacks rust,java,python,bun` init
    fixture for a pi install (flipped from claude-code,pi by CR-MDB-031 §S1),
    shared by every test method below: multi mode + rust + java + python +
    bun together select ALL SEVEN block-* instances (see
    HooksSeamSoloRustEmissionTest's derived selection table; MIGRATED at
    CR-MDB-062 C4 RED, §S7/§S8: python and bun added to the stacks, the
    python and bun runner hooks to the `closed` list; MIGRATED at
    CR-MDB-100 §S2: `block-raw-git-flow`, emitted for every stack and mode,
    joins the `closed` list), and `pi` in
    the installed harness roster makes the §S4 compiler
    (`hooks.compile_wiring` -> `_emit_pi`) emit one `.pi/extensions/
    <command>.ts` per instance.

    MIGRATED at CR-MDB-094 (§S1.1, §S1.4): CR-MDB-094 reverses the
    `.gitignore` half of §S6 -- the block ignores `/.pi`, so `init`'s
    commit and a fresh `git worktree add` carry no `.pi/` (worktrees get it
    through `worktree-flow.py start`'s links, CR-MDB-094 §S4). The two
    `.gitignore` tests below assert the new rule; the guard tests stand.
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-pi-worktree-home-")
        cls._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-pi-worktree-target-")
        _write_install_toml(cls._tmp_home, harnesses=("pi",))
        cls._result = _run_module(
            "--yes", "init",
            "--name", "X", "--token", "xproj", "--acronym", "XP",
            "--mode", "multi:2", "--repo-shape", "standalone",
            "--stacks", "rust,java,python,bun", "--owner", "tester",
            "--target", cls._tmp_target,
            "--modelb-home", cls._tmp_home,
            timeout=60,
            env_overrides=_NO_SCHEMA_HOME,
        )
        cls._target = Path(cls._tmp_target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp_home, ignore_errors=True)
        shutil.rmtree(cls._tmp_target, ignore_errors=True)

    def _instance_path(self, command):
        return self._target / "hooks" / "instances" / f"{command}.toml"

    def test_init_succeeded_precondition(self):
        # Fixture precondition, not an S6 assertion itself -- every other
        # method in this class depends on this run having actually emitted
        # a project tree.
        self.assertEqual(
            self._result.returncode, 0,
            f"S6 fixture precondition: init must succeed; "
            f"stdout={self._result.stdout!r} stderr={self._result.stderr!r}",
        )

    def test_gitignore_ignores_the_pi_directory_through_the_block_line_only(self):
        # MIGRATED at CR-MDB-094 (§S1.1): was
        # test_gitignore_has_no_line_ignoring_pi_directory_wholesale (no line
        # may ignore `.pi`); the block's `/.pi` is now the one such line.
        gitignore_path = self._target / ".gitignore"
        self.assertTrue(gitignore_path.is_file(), f"expected {gitignore_path}")
        lines = [
            ln.strip()
            for ln in gitignore_path.read_text(encoding="utf-8").splitlines()
        ]
        pi_lines = [ln for ln in lines if ln in (".pi/", ".pi", "/.pi/", "/.pi")]
        self.assertEqual(
            pi_lines, ["/.pi"],
            f"CR-MDB-094 §S1.1: `.gitignore` ignores `.pi` once, with the "
            f"block's `/.pi` (no trailing slash); got lines={lines!r}",
        )

    def test_every_scaffold_block_guard_instance_is_fail_closed(self):
        for command in (
            "block-direct-cargo-test",
            "block-direct-mvn-test",
            "block-direct-python-test",
            "block-direct-bun-test",
            "block-raw-git-flow",
            "block-write-outside-worktree",
            "block-cr-completed-without-spec-update",
        ):
            path = self._instance_path(command)
            self.assertTrue(
                path.is_file(),
                f"S6 fixture precondition: {command!r} instance must be "
                f"emitted by this run (rust+java+python+bun stacks, multi mode); init "
                f"stderr={self._result.stderr!r}",
            )
            with open(path, "rb") as fh:
                instance = tomllib.load(fh)
            # POSITIVE/EXACT -- CR-MDB-030 \u00a7S6 flips every scaffold
            # block-* guard from "open" to "closed"; the pre-CR-030 value
            # ("open") must NOT survive.
            self.assertEqual(
                instance.get("fail_direction"), "closed",
                f"S6: {command!r} must be emitted fail_direction=closed "
                f"(not the pre-CR-030 'open'); got instance={instance!r}",
            )

    def test_claude_refusal_rationale_comment_removed_from_scaffold_source(self):
        source = (REPO_ROOT / "modelb_axi" / "scaffold.py").read_text(encoding="utf-8")
        # NEGATIVE -- the pre-CR-030 rationale sentence that justified
        # emitting `fail_direction: "open"` because `closed` would make the
        # \u00a7S4 compiler refuse the guard on Claude Code (a fail-open
        # harness) must be gone now that guards ARE closed.
        self.assertNotIn(
            "REFUSE the guard on the fail-open harnesses",
            source,
            "S6: the Claude-refusal rationale comment that justified "
            "fail_direction='open' must be deleted from scaffold.py now "
            "that block-* guards are closed",
        )
        self.assertNotIn(
            'fail_direction = "open"',
            source,
            "S6: scaffold.py's block-* comment/prose must not still "
            "prescribe fail_direction='open'",
        )

    def test_fresh_worktree_checkout_carries_no_pi_directory(self):
        # MIGRATED at CR-MDB-094 (§S1.1, §S1.4): was
        # test_fresh_worktree_checkout_carries_pi_extensions_and_pi_agents.
        # The block ignores `/.pi`: a user-authored `.pi/agents/*` file and
        # the emitted `.pi/extensions/*.ts` are ignored, nothing under `.pi`
        # is tracked, and a fresh `git worktree add` checks out no `.pi`.
        agents_dir = self._target / ".pi" / "agents"
        agents_dir.mkdir(parents=True, exist_ok=True)
        agent_file = agents_dir / "sample-subagent.md"
        agent_file.write_text("# sample subagent\n", encoding="utf-8")
        self.assertTrue(
            list((self._target / ".pi" / "extensions").glob("*.ts")),
            "fixture precondition: init emitted .pi/extensions/*.ts (pi harness)",
        )

        # POSITIVE -- `git check-ignore` exits 0 when a path IS ignored.
        for rel in (".pi/agents/sample-subagent.md", ".pi/extensions"):
            check_ignore = subprocess.run(
                ["git", "check-ignore", rel], cwd=self._target,
                capture_output=True, text=True,
            )
            self.assertEqual(
                check_ignore.returncode, 0,
                f"CR-MDB-094 §S1.1: {rel!r} must be git-ignored; `git check-ignore` "
                f"exit={check_ignore.returncode} stdout={check_ignore.stdout!r}",
            )

        add = subprocess.run(
            ["git", "add", "-A"], cwd=self._target,
            capture_output=True, text=True,
        )
        self.assertEqual(add.returncode, 0, f"git add failed: {add.stderr!r}")

        ls_files = subprocess.run(
            ["git", "ls-files", ".pi"], cwd=self._target,
            capture_output=True, text=True,
        )
        self.assertEqual(ls_files.returncode, 0, f"git ls-files failed: {ls_files.stderr!r}")
        # NEGATIVE/EXACT -- nothing under `.pi` is tracked or staged.
        self.assertEqual(
            ls_files.stdout.split(), [],
            "CR-MDB-094 §S1.4: nothing under `.pi` is tracked or staged",
        )

        worktree_root = tempfile.mkdtemp(prefix="modelb-axi-pi-worktree-checkout-")
        self.addCleanup(shutil.rmtree, worktree_root, ignore_errors=True)
        checkout_path = Path(worktree_root) / "wt"
        worktree_add = subprocess.run(
            [
                "git", "worktree", "add", "-b", "s6-worktree-check",
                str(checkout_path), "develop",
            ],
            cwd=self._target, capture_output=True, text=True,
        )
        self.addCleanup(
            lambda: subprocess.run(
                ["git", "worktree", "remove", "--force", str(checkout_path)],
                cwd=self._target, capture_output=True, text=True,
            )
        )
        self.assertEqual(
            worktree_add.returncode, 0,
            f"git worktree add failed: {worktree_add.stderr!r}",
        )
        # NEGATIVE -- the fresh worktree checkout carries no `.pi` (a plain
        # `git worktree add` makes no links; CR-MDB-094 §S4 is the carry).
        self.assertTrue(checkout_path.is_dir(), f"expected the checkout at {checkout_path}")
        self.assertFalse(
            (checkout_path / ".pi").exists() or (checkout_path / ".pi").is_symlink(),
            "CR-MDB-094 §S1.4: a fresh worktree checkout carries no .pi",
        )


#: Today's rows of ``scaffold._hook_instances``, each exactly as emitted before
#: CR-MDB-062 — §S7 adds two rows and leaves these unchanged.
_UNCHANGED_HOOK_ROWS = {
    "ambient-board-status": {
        "event": "session-start", "command": "ambient-board-status",
        "tier": "core", "timeout": 10,
    },
    "post-regression-disk-reminder": {
        "event": "post-tool-use", "matcher": "bash",
        "command": "post-regression-disk-reminder", "tier": "core",
    },
    "block-direct-cargo-test": {
        "event": "pre-tool-use", "matcher": "bash", "command": "block-direct-cargo-test",
        "tier": "core", "fail_direction": "closed",
    },
    "block-direct-mvn-test": {
        "event": "pre-tool-use", "matcher": "bash", "command": "block-direct-mvn-test",
        "tier": "core", "fail_direction": "closed",
    },
    "block-write-outside-worktree": {
        "event": "pre-tool-use", "matcher": "write|edit",
        "command": "block-write-outside-worktree", "tier": "core", "fail_direction": "closed",
    },
    "block-cr-completed-without-spec-update": {
        "event": "pre-tool-use", "matcher": "bash",
        "command": "block-cr-completed-without-spec-update", "tier": "core",
        "fail_direction": "closed",
    },
}


def _runner_row(command: str) -> dict:
    """A CR-MDB-062 §S7 runner-hook row: ``pre-tool-use``, ``bash``, ``core``, ``closed``."""
    return {"event": "pre-tool-use", "matcher": "bash", "command": command,
            "tier": "core", "fail_direction": "closed"}


def _comment_above(source: str, def_line: str) -> str:
    """The comment block directly above ``def_line`` in ``source``: the run of ``#``
    and blank lines immediately preceding it, joined (``""`` when none)."""
    lines = source.splitlines()
    index = next((i for i, line in enumerate(lines) if line.startswith(def_line)), None)
    if index is None:
        return ""
    block: list[str] = []
    for line in reversed(lines[:index]):
        if line.strip() and not line.lstrip().startswith("#"):
            break
        block.append(line)
    return "\n".join(reversed(block))


class HookInstancesRunnerRowsTest(unittest.TestCase):
    """CR-MDB-062 §S7 — ``scaffold._hook_instances`` emits
    ``block-direct-python-test`` iff ``python`` is in the stacks and
    ``block-direct-bun-test`` iff ``bun`` is, each exactly once as a
    ``pre-tool-use`` / ``bash`` / ``core`` / ``closed`` row; every other row is
    unchanged; the table comment above ``_hook_instances`` lists both rows (the
    rows HooksSeamSoloRustEmissionTest's docstring table carries)."""

    def _rows(self, stacks, mode="solo") -> dict:
        from modelb_axi import scaffold

        instances = scaffold._hook_instances(list(stacks), mode)
        commands = [i["command"] for i in instances]
        self.assertEqual(len(commands), len(set(commands)),
                         f"one instance per hook; got {commands!r}")
        return {i["command"]: i for i in instances}

    def test_python_stack_emits_the_python_runner_row_and_not_the_bun_one(self):
        rows = self._rows(["python"])
        self.assertEqual(rows.get("block-direct-python-test"),
                         _runner_row("block-direct-python-test"),
                         f"§S7: the python row; got rows={rows!r}")
        self.assertNotIn("block-direct-bun-test", rows, "§S7: no bun row without bun")

    def test_bun_stack_emits_the_bun_runner_row_and_not_the_python_one(self):
        rows = self._rows(["bun"])
        self.assertEqual(rows.get("block-direct-bun-test"),
                         _runner_row("block-direct-bun-test"),
                         f"§S7: the bun row; got rows={rows!r}")
        self.assertNotIn("block-direct-python-test", rows,
                         "§S7: no python row without python")

    def test_python_and_bun_stacks_emit_both_runner_rows_in_either_mode(self):
        for mode in ("solo", "multi:2"):
            with self.subTest(mode=mode):
                rows = self._rows(["python", "bun"], mode)
                for command in ("block-direct-python-test", "block-direct-bun-test"):
                    self.assertEqual(rows.get(command), _runner_row(command),
                                     f"§S7: {command} in {mode}; got rows={rows!r}")

    def test_stacks_without_python_or_bun_emit_neither_runner_row(self):
        for stacks in (["rust"], ["java"], ["quarkus"], ["arduino"], ["rust", "java"]):
            with self.subTest(stacks=stacks):
                rows = self._rows(stacks, "multi:2")
                self.assertEqual(
                    {"block-direct-python-test", "block-direct-bun-test"} & set(rows), set(),
                    f"§S7: no runner row for {stacks}; got {sorted(rows)}",
                )

    def test_every_stack_in_multi_mode_emits_exactly_the_nine_rows(self):
        # MIGRATED at CR-MDB-100 §S2: the git flow hook's row joins the eight.
        rows = self._rows(["arduino", "bun", "python", "quarkus", "rust", "java"], "multi:2")
        self.assertEqual(
            sorted(rows),
            sorted([*_UNCHANGED_HOOK_ROWS, "block-direct-python-test", "block-direct-bun-test",
                    "block-raw-git-flow"]),
            "§S7: the six rows of today plus the two runner rows and the git flow row, "
            "nothing else",
        )

    def test_the_other_rows_are_unchanged(self):
        rows = self._rows(["bun", "python", "rust", "java"], "multi:2")
        for command, expected in _UNCHANGED_HOOK_ROWS.items():
            with self.subTest(command=command):
                self.assertEqual(rows.get(command), expected,
                                 f"§S7: {command}'s row is unchanged")

    def test_table_comment_above_hook_instances_lists_both_runner_rows(self):
        source = (REPO_ROOT / "modelb_axi" / "scaffold.py").read_text(encoding="utf-8")
        comment = _comment_above(source, "def _hook_instances(")
        self.assertIn("CR-MDB-015 §S5 hook-selection table", comment,
                      "precondition: the table comment sits directly above _hook_instances")
        for command in ("block-direct-python-test", "block-direct-bun-test"):
            self.assertIn(command, comment,
                          f"§S7: the table comment above _hook_instances lists {command}")


#: CR-MDB-100 §S2.1 -- the git flow hook's one instance, for every stack and both modes.
_GIT_FLOW_ROW = {
    "event": "pre-tool-use", "matcher": "bash", "command": "block-raw-git-flow",
    "tier": "core", "fail_direction": "closed",
}


class HookInstancesGitFlowRowTest(unittest.TestCase):
    """CR-MDB-100 §S2.1 -- ``scaffold._hook_instances`` emits the ``block-raw-git-flow``
    instance exactly once for every stack and both modes, after the stack guards and before
    the multi-mode guards."""

    def _commands(self, stacks, mode) -> list[str]:
        from modelb_axi import scaffold

        return [i["command"] for i in scaffold._hook_instances(list(stacks), mode)]

    def test_every_stack_and_both_modes_emit_the_git_flow_row_exactly_once(self):
        from modelb_axi import scaffold

        for stacks in (["arduino"], ["bun"], ["java"], ["python"], ["quarkus"], ["rust"],
                       ["arduino", "bun", "python", "quarkus", "rust", "java"]):
            for mode in ("solo", "multi:2"):
                with self.subTest(stacks=stacks, mode=mode):
                    rows = [i for i in scaffold._hook_instances(list(stacks), mode)
                            if i["command"] == "block-raw-git-flow"]
                    self.assertEqual(rows, [_GIT_FLOW_ROW],
                                     f"§S2.1: one git flow row for {stacks} in {mode}")

    def test_the_git_flow_row_follows_the_stack_guards_and_precedes_the_multi_guards(self):
        self.assertEqual(
            self._commands(["arduino", "bun", "python", "quarkus", "rust", "java"], "multi:2"),
            ["ambient-board-status", "post-regression-disk-reminder",
             "block-direct-cargo-test", "block-direct-mvn-test",
             "block-direct-python-test", "block-direct-bun-test",
             "block-raw-git-flow",
             "block-write-outside-worktree", "block-cr-completed-without-spec-update"],
            "§S2.1: after the stack guards, before the multi-mode guards",
        )

    def test_a_stack_with_no_guard_in_solo_mode_emits_the_git_flow_row_after_the_always_rows(self):
        self.assertEqual(
            self._commands(["arduino"], "solo"),
            ["ambient-board-status", "post-regression-disk-reminder", "block-raw-git-flow"],
            "§S2.1: a solo arduino project gets the git flow row and no other guard",
        )


class MonorepoEmissionTest(unittest.TestCase):
    """§S3 AC -- `--repo-shape monorepo:a,b` emits per-sub-project `.env`
    + `AGENTS.md` under each sub-project dir (`a/`, `b/`)."""

    def setUp(self):
        self._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-mono-home-")
        self._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-mono-target-")
        _write_install_toml(self._tmp_home, harnesses=("pi",))

    def tearDown(self):
        shutil.rmtree(self._tmp_home, ignore_errors=True)
        shutil.rmtree(self._tmp_target, ignore_errors=True)

    def test_monorepo_repo_shape_emits_per_subproject_env_and_agents_md(self):
        result = _run_module(
            "--yes", "init",
            "--name", "X", "--token", "xproj", "--acronym", "XP",
            "--mode", "solo", "--repo-shape", "monorepo:a,b",
            "--stacks", "python", "--owner", "tester",
            "--target", self._tmp_target,
            "--modelb-home", self._tmp_home,
        )
        target = Path(self._tmp_target)
        for sub in ("a", "b"):
            sub_env = target / sub / ".env"
            sub_agents = target / sub / "AGENTS.md"
            self.assertTrue(
                sub_env.is_file(),
                f"S3: monorepo sub-project {sub!r} must get its own `.env`; "
                f"init exit={result.returncode} stderr={result.stderr!r}",
            )
            self.assertTrue(
                sub_agents.is_file(),
                f"S3: monorepo sub-project {sub!r} must get its own `AGENTS.md`",
            )
            sub_env_content = _parse_env_file(sub_env)
            self.assertEqual(
                sub_env_content.get("PROJECT_TOKEN"), "xproj",
                f"S3: sub-project .env must carry the project registry too; got {sub_env_content!r}",
            )
            # CR-MDB-100 §S4.1: ORCHESTRATION_MODE is a root+sub key.
            self.assertEqual(sub_env_content.get("ORCHESTRATION_MODE"), "solo",
                             f"got {sub_env_content!r}")
            # MIGRATED at CR-MDB-082 (§S5.2): MODELB_VERSION is root-scoped.
            self.assertNotIn("MODELB_VERSION", sub_env_content)


class NoCommitPolicyTest(unittest.TestCase):
    """§S4 AC -- `--no-commit` leaves zero commits with no partial
    commit, while the emission itself still happens."""

    def setUp(self):
        self._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-nocommit-home-")
        self._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-nocommit-target-")
        _write_install_toml(self._tmp_home, harnesses=("pi",))

    def tearDown(self):
        shutil.rmtree(self._tmp_home, ignore_errors=True)
        shutil.rmtree(self._tmp_target, ignore_errors=True)

    def test_no_commit_flag_leaves_zero_commits_and_still_emits_files(self):
        result = _run_module(
            "--yes", "init",
            "--name", "X", "--token", "xproj", "--acronym", "XP",
            "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", "python", "--owner", "tester",
            "--target", self._tmp_target,
            "--modelb-home", self._tmp_home,
            "--no-commit",
        )
        target = Path(self._tmp_target)
        # POSITIVE -- emission still happens under --no-commit.
        self.assertTrue(
            (target / "AGENTS.md").is_file(),
            f"S4: --no-commit must still emit files; init exit={result.returncode} "
            f"stderr={result.stderr!r}",
        )
        git_dir = target / ".git"
        if git_dir.is_dir():
            commit_count = subprocess.run(
                ["git", "-C", str(target), "rev-list", "--all", "--count"],
                capture_output=True, text=True,
            )
            self.assertEqual(
                commit_count.stdout.strip(), "0",
                f"S4: --no-commit must leave zero commits; got count={commit_count.stdout!r}",
            )
            # NEGATIVE -- no partial commit: nothing may be staged either.
            staged = subprocess.run(
                ["git", "-C", str(target), "diff", "--cached", "--name-only"],
                capture_output=True, text=True,
            )
            self.assertEqual(
                staged.stdout.strip(), "",
                f"S4: --no-commit must leave nothing staged (no partial commit); got staged={staged.stdout!r}",
            )


# ---------------------------------------------------------------------------
# CR-MDB-123 §S2 (R1, R2) -- no silent overwrite, and an existing repository's HEAD unmoved
# ---------------------------------------------------------------------------

#: A git identity for the commit `init` makes in a repository it creates, so the run never
#: depends on the host's git configuration.
_INIT_GIT_IDENTITY_ENV = {
    "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}

#: An unmarked `AGENTS.md` -- a project's own, which `init` would replace.
_OWN_AGENTS_MD = "# Our project\n\nOur own agent rules, written by hand.\n"

#: A key outside the three `init` carries over (CR-MDB-106/110/111), so `init` would drop it.
_OWN_ENV_KEY_LINE = "MY_OWN_SETTING=keep-me\n"

#: The monorepo sub-project of the sub-project cases.
_SUB_PROJECT = "svc"

#: A Crucible project key in the form the board issues.
_CARRIED_PROJECT_KEY = "019f0000-0000-7000-8000-000000000123"


def _target_state(target: Path) -> dict:
    """Everything under ``target`` a refused ``init`` must leave as it was: each file outside
    ``.git`` and its bytes and, in a repository, ``HEAD``, every ref, the commit count and the
    working-tree status."""
    files = {p.relative_to(target).as_posix(): p.read_bytes() for p in sorted(target.rglob("*"))
             if p.is_file() and ".git" not in p.relative_to(target).parts}
    state: dict = {"files": files}
    if (target / ".git").exists():
        state["head"] = repo_git(target, "symbolic-ref", "HEAD")
        state["refs"] = repo_git(target, "for-each-ref", "--format=%(refname) %(objectname)")
        state["commits"] = repo_git(target, "rev-list", "--all", "--count")
        state["status"] = repo_git(target, "status", "--porcelain", "--untracked-files=all")
    return state


def _envelope_strings(value) -> list[str]:
    """Every string an envelope holds, at any depth -- its warnings, notes and fields."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for item in value.values() for s in _envelope_strings(item)]
    if isinstance(value, list):
        return [s for item in value for s in _envelope_strings(item)]
    return []


class _ExistingTargetCase(InitSandboxCase):
    """The CR-MDB-045 in-process init sandbox, every tool recorded present, with a git identity
    on every run."""

    def setUp(self):
        super().setUp()
        self.write_install(complete_verdicts("detected"))

    def init(self, target: Path, **fields):
        return self.run_init(target, env=_INIT_GIT_IDENTITY_ENV, **fields)

    def seeded(self, label: str, files: dict) -> Path:
        """A plain directory (no repository) holding ``files``."""
        target = self.root / label
        target.mkdir()
        for rel, text in files.items():
            path = target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return target

    def assert_refused(self, target: Path, rc: int, axi: dict, err: str, before: dict,
                       names: tuple) -> str:
        """A refusal before any write: a non-zero exit, an ``ok: false`` envelope naming each
        of ``names``, and ``target`` exactly as it was. Returns the refusal text."""
        self.assertNotEqual(rc, 0, f"§S2.1: init refuses; axi={axi!r} stderr={err[-800:]!r}")
        self.assertIs(axi.get("ok"), False, f"§S2.1: an error envelope; axi={axi!r}")
        text = " ".join(str(w) for w in axi.get("warnings", []))
        for rel in names:
            self.assertIn(rel, text, f"§S2.1: the refusal names {rel}; warnings={text!r}")
        self.assertEqual(_target_state(target), before,
                         "§S2.1: refused before the first write -- nothing written, HEAD unmoved, "
                         "no commit")
        self.assertEqual(axi.get("emitted") or [], [], f"nothing emitted; axi={axi!r}")
        return text


class InitRefusesToOverwriteTest(_ExistingTargetCase):
    """CR-MDB-123 §S2.1/§S2.3/§S2.4 (AC2; R1) -- before its first write, `init` refuses a
    target holding a file it would overwrite, names every such file, and points a governed
    project to `modelb-axi migrate` and any other to moving the files aside; the dry-run
    refuses the same way."""

    def own_repository(self, label: str, env_text: str | None = None) -> Path:
        """A git repository on ``main`` whose commit holds an unmarked ``AGENTS.md``; with
        ``env_text``, an (untracked) root ``.env`` holding it."""
        target = git_repo(self.root / label, {"AGENTS.md": _OWN_AGENTS_MD,
                                              "README.md": "# Ours\n"})
        if env_text is not None:
            (target / ".env").write_text(env_text, encoding="utf-8")
        return target

    def test_a_repository_with_its_own_agents_md_and_no_env_is_told_to_move_it_aside(self):
        target = self.own_repository("own-agents")
        before = _target_state(target)
        for no_commit in (False, True):
            with self.subTest(no_commit=no_commit):
                rc, axi, err = self.init(target, no_commit=no_commit)
                text = self.assert_refused(target, rc, axi, err, before, ("AGENTS.md",))
                self.assertRegex(text, r"(?i)\bmove\b",
                                 f"§S2.3: an ungoverned repository is told to move the file "
                                 f"aside; warnings={text!r}")
                self.assertEqual(
                    (target / "AGENTS.md").read_text(encoding="utf-8"), _OWN_AGENTS_MD)

    def test_a_governed_project_is_refused_and_pointed_to_migrate(self):
        target = self.own_repository("governed", env_text="PROJECT_STACKS=python\n")
        before = _target_state(target)
        rc, axi, err = self.init(target, no_commit=False)
        text = self.assert_refused(target, rc, axi, err, before, ("AGENTS.md", ".env"))
        self.assertIn("modelb-axi migrate", text,
                      f"§S2.3: a root .env recording PROJECT_STACKS points to migrate; "
                      f"warnings={text!r}")

    def test_the_dry_run_refuses_exactly_as_the_real_run_does(self):
        for label, env_text in (("dry-own", None), ("dry-governed", "PROJECT_STACKS=python\n")):
            with self.subTest(target=label):
                target = self.own_repository(label, env_text=env_text)
                before = _target_state(target)
                dry_rc, dry, dry_err = self.init(target, dry_run=True, no_commit=False)
                self.assert_refused(target, dry_rc, dry, dry_err, before, ("AGENTS.md",))
                rc, real, err = self.init(target, no_commit=False)
                self.assert_refused(target, rc, real, err, before, ("AGENTS.md",))
                self.assertEqual((dry_rc, dry.get("warnings")), (rc, real.get("warnings")),
                                 "§S2.4: the dry-run reports the same refusal and exits the same "
                                 "way")

    def test_each_file_init_would_overwrite_is_refused(self):
        command = _scaffold._hook_instances([INIT_STACK], "solo")[0]["command"]
        cases = {
            ".env.local": "MY_SECRET=local-only\n",
            "hooks/README.md": "# Our hooks\n\nWritten by hand.\n",
            f"hooks/instances/{command}.toml": 'event = "ours"\n',
            f".pi/extensions/{command}.ts": "// our own Pi extension\n",
            ".env": f"{_OWN_ENV_KEY_LINE}CRUCIBLE_PROJECT_KEY={_CARRIED_PROJECT_KEY}\n",
        }
        # A monorepo sub-project's AGENTS.md and .env are replaced by a plain write as the
        # root's are, so they are refused too (user ruling on §S2.1, R1).
        sub_cases = {
            f"{_SUB_PROJECT}/AGENTS.md": _OWN_AGENTS_MD,
            f"{_SUB_PROJECT}/.env": _OWN_ENV_KEY_LINE,
        }
        for shape, files in (("standalone", cases), (f"monorepo:{_SUB_PROJECT}", sub_cases)):
            for rel, text in files.items():
                with self.subTest(file=rel):
                    target = self.seeded(f"overwrite-{len(os.listdir(self.root))}", {rel: text})
                    before = _target_state(target)
                    rc, axi, err = self.init(target, repo_shape=shape)
                    self.assert_refused(target, rc, axi, err, before, (rel,))

    def test_the_refusal_names_every_file_init_would_overwrite(self):
        files = {"AGENTS.md": _OWN_AGENTS_MD, ".env.local": "MY_SECRET=local-only\n",
                 "hooks/README.md": "# Our hooks\n"}
        target = self.seeded("several", files)
        before = _target_state(target)
        rc, axi, err = self.init(target)
        self.assert_refused(target, rc, axi, err, before, tuple(files))


class InitKeepsWhatItMergesTest(_ExistingTargetCase):
    """CR-MDB-123 §S2.2 (AC2; R1) -- a file `init` keeps, merges or owns by its marker draws no
    refusal and is handled as before. A regression pin: each case passes today."""

    def kept(self, rel: str, text: str, **fields) -> tuple[Path, dict]:
        target = self.seeded(f"kept-{len(os.listdir(self.root))}", {rel: text})
        rc, axi, err = self.init(target, **fields)
        self.assertEqual((rc, axi.get("ok")), (0, True),
                         f"§S2.2: an existing {rel} is no reason to refuse; axi={axi!r} "
                         f"stderr={err[-800:]!r}")
        self.assertTrue((target / "AGENTS.md").is_file(), "the scaffold is written")
        return target, axi

    def test_each_kept_file_draws_no_refusal_and_is_handled_as_before(self):
        own_lean_ctx = "# my own lean-ctx settings\n[memory.knowledge]\nmax_facts = 300\n"
        byte_kept = {
            ".envrc": "source_env_if_exists .envrc.private\n",
            "CHANGELOG.md": "# Changelog\n\nOur own history.\n",
            "package.json": '{"name": "ours", "private": true}\n',
            ".lean-ctx.toml": own_lean_ctx,
        }
        for rel, text in byte_kept.items():
            with self.subTest(file=rel):
                target, _axi = self.kept(rel, text)
                self.assertEqual((target / rel).read_text(encoding="utf-8"), text,
                                 f"§S2.2: {rel} is kept byte for byte")

        with self.subTest(file=".gitignore"):
            target, _axi = self.kept(".gitignore", "node_modules/\n")
            self.assertTrue((target / ".gitignore").read_text(encoding="utf-8").startswith(
                "node_modules/\n"), "§S2.2: .gitignore keeps its lines and is appended to")

        with self.subTest(file="crucible.toml"):
            own = '[gate]\nskip = ["push", "pr", "ci"]\n'
            target, _axi = self.kept("crucible.toml", own)
            data = tomllib.loads((target / "crucible.toml").read_text(encoding="utf-8"))
            self.assertEqual(data.get("gate"), {"skip": ["push", "pr", "ci"]},
                             "§S2.2: crucible.toml keeps its tables")

        with self.subTest(file=".env holding only carried keys"):
            carried = (f"CRUCIBLE_PROJECT_KEY={_CARRIED_PROJECT_KEY}\n"
                       "ARDUINO_CRUCIBLE_PROJECT_DIR=fw\nCRUCIBLE_MAVEN_DIR=svc\n")
            target, _axi = self.kept(".env", carried)
            env = _parse_env_file(target / ".env")
            self.assertEqual(
                (env.get("CRUCIBLE_PROJECT_KEY"), env.get("ARDUINO_CRUCIBLE_PROJECT_DIR"),
                 env.get("CRUCIBLE_MAVEN_DIR"), env.get("PROJECT_TOKEN")),
                (_CARRIED_PROJECT_KEY, "fw", "svc", INIT_TOKEN),
                "§S2.2: the carried keys are carried into the registry init writes")

        with self.subTest(file="a sub-project .env holding only carried keys"):
            rel = f"{_SUB_PROJECT}/.env"
            target, _axi = self.kept(rel, f"CRUCIBLE_PROJECT_KEY={_CARRIED_PROJECT_KEY}\n",
                                     repo_shape=f"monorepo:{_SUB_PROJECT}")
            env = _parse_env_file(target / rel)
            self.assertEqual(env.get("PROJECT_TOKEN"),
                             INIT_TOKEN, "the sub-project registry is written")
            # Strengthened at CR-MDB-123 FIX 451 (approved): the carried key survives.
            self.assertEqual(env.get("CRUCIBLE_PROJECT_KEY"), _CARRIED_PROJECT_KEY,
                             "§S2.2: the sub-project's carried key is carried into its registry")

        with self.subTest(file="an arduino firmware sub-project's fw/.env holding the key"):
            target = self.seeded(f"kept-{len(os.listdir(self.root))}", {
                ".env": "ARDUINO_CRUCIBLE_PROJECT_DIR=fw\n",
                "fw/.env": f"CRUCIBLE_PROJECT_KEY={_CARRIED_PROJECT_KEY}\n",
            })
            rc, axi, err = self.init(target, stacks="arduino", repo_shape="monorepo:fw")
            self.assertEqual((rc, axi.get("ok")), (0, True),
                             f"§S2.2: axi={axi!r} stderr={err[-800:]!r}")
            self.assertEqual(
                (_parse_env_file(target / "fw" / ".env").get("CRUCIBLE_PROJECT_KEY"),
                 _parse_env_file(target / ".env").get("ARDUINO_CRUCIBLE_PROJECT_DIR")),
                (_CARRIED_PROJECT_KEY, "fw"),
                "§S2.2: fw/.env keeps its project key, the root its firmware directory")

        with self.subTest(file=".lean-ctx.toml with Model B's marker"):
            target, _axi = self.kept(".lean-ctx.toml", _lean_ctx_config.render_config())
            self.assertEqual((target / ".lean-ctx.toml").read_text(encoding="utf-8"),
                             _lean_ctx_config.render_config())

        with self.subTest(file="hooks/README.md with Model B's marker"):
            marked = _hooks.marked("hooks/README.md", "# An older hooks report\n")
            target, _axi = self.kept("hooks/README.md", marked)
            self.assertNotEqual((target / "hooks" / "README.md").read_text(encoding="utf-8"),
                                marked, "a marked hook file is rendered again, as before")

        command = _scaffold._hook_instances([INIT_STACK], "solo")[0]["command"]
        with self.subTest(file=f".pi/extensions/{command}.ts with Model B's marker"):
            rel = f".pi/extensions/{command}.ts"
            marked = _hooks.marked(rel, "// an older Pi extension\n")
            target, _axi = self.kept(rel, marked)
            self.assertNotEqual((target / rel).read_text(encoding="utf-8"), marked,
                                "a marked Pi wiring file is rendered again, as before")


class InitInAnExistingRepositoryTest(_ExistingTargetCase):
    """CR-MDB-123 §S2.5 (AC2; R2) -- in a repository it did not create, `init` writes the
    scaffold, commits nothing and leaves `HEAD` where it was; its envelope says so and gives
    the commands that commit the scaffold on a new `develop` branch."""

    def setUp(self):
        super().setUp()
        self.target = git_repo(self.root / "existing", {"README.md": "# Ours\n"})
        self.head_sha = repo_git(self.target, "rev-parse", "HEAD")

    def assert_head_unmoved(self) -> None:
        self.assertEqual(repo_git(self.target, "symbolic-ref", "HEAD"), "refs/heads/main",
                         "§S2.5: HEAD stays on main")
        self.assertEqual(repo_git(self.target, "rev-parse", "HEAD"), self.head_sha,
                         "§S2.5: main gains no commit")
        self.assertEqual(repo_git(self.target, "rev-list", "--all", "--count"), "1",
                         "§S2.5: init makes no commit on any branch")
        self.assertEqual(repo_git(self.target, "branch", "--list", "develop"), "",
                         "§S2.5: develop is left for the user's commands to create")

    def test_init_commits_nothing_and_leaves_head_on_main(self):
        rc, axi, err = self.init(self.target, no_commit=False)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-800:]!r}")
        self.assertIn("AGENTS.md", axi.get("emitted") or [], "R2: init reports what it wrote")
        self.assertTrue((self.target / "AGENTS.md").is_file())
        self.assert_head_unmoved()
        strings = _envelope_strings(axi)
        self.assertTrue(
            any(re.search(r"(?i)\b(no|not|nothing|without)\b[^.]*\bcommit", s) for s in strings),
            f"§S2.5: the envelope says init made no commit; envelope={axi!r}")
        self.assertTrue(
            # Re-seeded at CR-MDB-123 FIX 451 (approved): `checkout -B` also takes a develop
            # that `git flow init -d` already made.
            any(re.search(r"git checkout -B develop", s) for s in strings),
            f"§S2.5: the envelope gives the command that commits on a new develop branch; "
            f"envelope={axi!r}")
        self.assertTrue(any(re.search(r"\bgit commit\b", s) for s in strings),
                        f"§S2.5: and the commit command; envelope={axi!r}")

    def test_no_commit_leaves_head_where_it_was(self):
        rc, axi, err = self.init(self.target, no_commit=True)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-800:]!r}")
        self.assertTrue((self.target / "AGENTS.md").is_file())
        self.assert_head_unmoved()

    def test_the_commit_commands_commit_on_develop_whether_or_not_it_exists(self):
        # CR-MDB-123 FIX 451 (S3): AGENTS.md's git-flow task may have run `git flow init -d`,
        # which makes develop, before the user runs the envelope's commands.
        for develop_exists in (False, True):
            with self.subTest(develop_exists=develop_exists):
                target = git_repo(self.root / f"cmds-{develop_exists}", {"README.md": "# Ours\n"})
                rc, axi, err = self.init(target, no_commit=False)
                self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-800:]!r}")
                if develop_exists:
                    repo_git(target, "branch", "develop")
                for command in axi.get("commit_commands") or []:
                    result = subprocess.run(
                        shlex.split(command), cwd=target, capture_output=True, text=True,
                        env={**os.environ, **_INIT_GIT_IDENTITY_ENV}, timeout=60,
                        stdin=subprocess.DEVNULL)
                    self.assertEqual(result.returncode, 0, f"{command!r}: {result.stderr!r}")
                self.assertEqual(repo_git(target, "symbolic-ref", "HEAD"), "refs/heads/develop")
                self.assertEqual(repo_git(target, "rev-list", "--count", "HEAD"), "2",
                                 "the scaffold commit on top of main's history")
                self.assertEqual(repo_git(target, "status", "--porcelain"), "",
                                 "the scaffold is committed")


class InitInANewRepositoryTest(_ExistingTargetCase):
    """CR-MDB-123 §S2.5 (AC2; R2) -- a repository `init` creates still gets the scaffold commit,
    on `develop`. A regression pin: it passes today."""

    def test_a_new_directory_gets_the_scaffold_commit_on_develop(self):
        for label, make in (("absent", False), ("empty", True)):
            with self.subTest(target=label):
                target = self.root / f"new-{label}"
                if make:
                    target.mkdir()
                rc, axi, err = self.init(target, no_commit=False)
                self.assertEqual((rc, axi.get("ok")), (0, True), f"stderr={err[-800:]!r}")
                self.assertEqual(repo_git(target, "symbolic-ref", "HEAD"), "refs/heads/develop")
                self.assertEqual(repo_git(target, "rev-list", "--count", "HEAD"), "1")
                self.assertEqual(repo_git(target, "log", "-1", "--format=%s"),
                                 f"chore: scaffold {INIT_NAME} via modelb-axi init")


# ---------------------------------------------------------------------------
# CR-MDB-094 §S1–§S3 -- the managed `.gitignore` block, `init` and the opt-out
# ---------------------------------------------------------------------------

#: CR-MDB-094 §S7: the header line every rendered `.env` (root and sub-project) opens with.
GITIGNORED_ENV_HEADER = "# Project naming registry (gitignored; machine-local)."

#: `_render_gitignore`'s own lines (CR-MDB-094 §S1.4), in its order.
SCAFFOLD_GITIGNORE_OWN_LINES = (".env.local", ".worktrees/", "__pycache__/", "test-reports/")


def _gitignore_result(action: str) -> dict:
    return {"path": ".gitignore", "action": action}


def _pattern_lines(text: str) -> list[str]:
    """The lines of a `.gitignore` text that are neither blank nor comments."""
    return [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]


def _files_on_disk(root: Path) -> set:
    """Every file under ``root``, posix-relative, the `.git` directory excluded."""
    return {
        p.relative_to(root).as_posix() for p in root.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


def _ignored_by_the_block(rel: str) -> bool:
    """CR-MDB-094 §S1.1: a path the block (no opt-out) or `.env.local` keeps out of git."""
    name = rel.rsplit("/", 1)[-1]
    return (rel in (".env.local", ".lean-ctx.toml") or rel.startswith((".pi/", ".lean-ctx/"))
            or name == ".env")


def _init_into(target, home, *extra, repo_shape="standalone"):
    return _run_module(
        "--yes", "init",
        "--name", "X", "--token", "xproj", "--acronym", "XP",
        "--mode", "solo", "--repo-shape", repo_shape,
        "--stacks", "python", "--owner", "tester",
        "--target", str(target),
        "--modelb-home", str(home),
        *extra,
        timeout=120,
    )


class ApplyGitignoreBlockTest(unittest.TestCase):
    """CR-MDB-094 §S1.2/§S1.3 (AC1) -- ``scaffold.apply_gitignore_block(root, tracked)``
    brings a project's `.gitignore` to the block: the four actions, the project's own lines kept
    byte for byte, a second run writing nothing, and an unclosed or doubled block refused with
    ``ScaffoldError`` before any write. Driven in process on temporary projects."""

    def setUp(self):
        from modelb_axi import scaffold
        self.scaffold = scaffold
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr094-block-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.path = self.root / ".gitignore"

    def apply(self, tracked=()):
        return self.scaffold.apply_gitignore_block(self.root, list(tracked))

    def seed(self, text: str) -> None:
        self.path.write_bytes(text.encode("utf-8"))

    def text(self) -> str:
        return self.path.read_bytes().decode("utf-8")

    def assert_refused_untouched(self, seeded: str) -> None:
        with self.assertRaises(self.scaffold.ScaffoldError):
            self.apply()
        self.assertEqual(self.text(), seeded, "§S1.3: a refused run writes nothing")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), [".gitignore"],
                         "§S1.3: no temporary file is left beside it")

    def test_no_file_creates_one_holding_exactly_the_block(self):
        self.assertEqual(self.apply(), _gitignore_result("created"))
        self.assertEqual(self.text(), gitignore_block())
        self.assertEqual(
            self.text(),
            "# >>> modelb-axi: generated files, kept out of git\n"
            "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
            "# <<< modelb-axi\n",
            "§S1.1/§S1.2: the four lines, in order, between the markers",
        )

    def test_a_file_ending_in_a_non_blank_line_gets_one_blank_line_then_the_block(self):
        seeded = "# mine\nnode_modules/\n"
        self.seed(seeded)
        self.assertEqual(self.apply(), _gitignore_result("added"))
        self.assertEqual(self.text(), seeded + "\n" + gitignore_block())

    def test_a_file_ending_in_a_blank_line_gets_the_block_with_no_second_blank_line(self):
        seeded = "node_modules/\n\n"
        self.seed(seeded)
        self.assertEqual(self.apply(), _gitignore_result("added"))
        self.assertEqual(self.text(), seeded + gitignore_block())

    def test_a_file_with_an_older_block_has_only_the_lines_between_the_markers_replaced(self):
        before = "# mine\nnode_modules/\n\n"
        older = ("# >>> modelb-axi: generated files, kept out of git\n"
                 "/.pi\n.env\n# <<< modelb-axi\n")
        after = "\n# more of mine\ndist/\n"
        self.seed(before + older + after)
        self.assertEqual(self.apply(), _gitignore_result("updated"))
        self.assertEqual(self.text(), before + gitignore_block() + after,
                         "§S1.3: the project's lines before and after are kept byte for byte")

    def test_a_second_run_with_the_same_input_writes_nothing(self):
        seeded = "node_modules/\n"
        self.seed(seeded)
        self.apply()
        first = self.text()
        os.utime(self.path, ns=(1_000_000_000, 1_000_000_000))
        inode = self.path.stat().st_ino
        self.assertEqual(self.apply(), _gitignore_result("unchanged"))
        self.assertEqual(self.text(), first)
        stat = self.path.stat()
        self.assertEqual((stat.st_ino, stat.st_mtime_ns), (inode, 1_000_000_000),
                         "§S1.3: a second run with the same input writes nothing")

    def test_a_project_line_equal_to_a_block_line_stays_and_the_block_leaves_it_out(self):
        # CR-MDB-139 item 3 (overriding CR-MDB-094 §S1): the block carries only the lines
        # the file does not already hold.
        seeded = ".env\n/.pi\n"
        self.seed(seeded)
        self.assertEqual(self.apply(), _gitignore_result("added"))
        text = self.text()
        self.assertEqual(text, seeded + "\n" + "\n".join([
            self.scaffold.GITIGNORE_BLOCK_START, "/.lean-ctx.toml", "/.lean-ctx/",
            self.scaffold.GITIGNORE_BLOCK_END]) + "\n")
        self.assertEqual((text.splitlines().count(".env"), text.splitlines().count("/.pi")),
                         (1, 1), "CR-MDB-139: the project's line stays, the block omits it")

    def test_a_tracked_path_is_named_on_the_marker_line_and_left_out_of_the_block(self):
        self.assertEqual(self.apply([".env"]), _gitignore_result("created"))
        self.assertEqual(
            self.text(),
            "# >>> modelb-axi: generated files, kept out of git\n"
            "# tracked: .env\n"
            "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n"
            "# <<< modelb-axi\n",
        )

    def test_every_path_tracked_leaves_only_the_marker_line_in_the_block(self):
        self.apply(GITIGNORE_BLOCK_PATHS)
        self.assertEqual(
            self.text(),
            "# >>> modelb-axi: generated files, kept out of git\n"
            "# tracked: .pi, .lean-ctx.toml, .lean-ctx, .env\n"
            "# <<< modelb-axi\n",
        )

    def test_a_new_opt_out_updates_the_block_and_keeps_the_project_lines(self):
        before = "node_modules/\n\n"
        self.seed(before + gitignore_block())
        self.assertEqual(self.apply([".pi"]), _gitignore_result("updated"))
        self.assertEqual(self.text(), before + gitignore_block([".pi"]))
        self.assertNotIn("/.pi", self.text().splitlines())

    def test_an_unclosed_block_is_refused_before_any_write(self):
        seeded = ("node_modules/\n"
                  "# >>> modelb-axi: generated files, kept out of git\n"
                  "/.pi\n.env\n")
        self.seed(seeded)
        self.assert_refused_untouched(seeded)

    def test_a_second_block_is_refused_before_any_write(self):
        seeded = "node_modules/\n" + gitignore_block() + "\ndist/\n" + gitignore_block()
        self.seed(seeded)
        self.assert_refused_untouched(seeded)

    def test_a_crlf_file_keeps_its_bytes_and_gains_the_block_in_its_line_ending(self):
        seeded = "# mine\r\nnode_modules/\r\n"
        self.seed(seeded)
        self.assertEqual(self.apply([".env"]), _gitignore_result("added"))
        crlf_block = gitignore_block([".env"]).replace("\n", "\r\n")
        self.assertEqual(self.path.read_bytes(), (seeded + "\r\n" + crlf_block).encode("utf-8"),
                         "§S1.3: the project's bytes are kept; the block takes the file's ending")
        self.assertEqual(self.scaffold.read_gitignore_tracked(self.root), [".env"])
        written = self.path.read_bytes()
        self.assertEqual(self.apply([".env"]), _gitignore_result("unchanged"))
        self.assertEqual(self.path.read_bytes(), written, "a second run writes nothing")

    def test_a_file_mixing_line_endings_keeps_its_bytes_and_gains_an_lf_block(self):
        seeded = "# mine\r\nnode_modules/\n"
        self.seed(seeded)
        self.assertEqual(self.apply(), _gitignore_result("added"))
        self.assertEqual(self.path.read_bytes(),
                         (seeded + "\n" + gitignore_block()).encode("utf-8"))


class InitGitignoreBlockTest(unittest.TestCase):
    """CR-MDB-094 §S1.4/§S7 (AC1) -- a monorepo `init` (sub-projects `a`, `b`) ends its
    `.gitignore` with the block; git ignores `.pi`, `.lean-ctx.toml`, `.lean-ctx/`, `.env` and
    each sub-project's `.env`; the first commit holds every other file `init` wrote; and every
    rendered `.env` header says gitignored."""

    @classmethod
    def setUpClass(cls):
        cls._tmp_home = tempfile.mkdtemp(prefix="modelb-cr094-init-home-")
        cls._tmp_target = tempfile.mkdtemp(prefix="modelb-cr094-init-target-")
        _write_install_toml(cls._tmp_home, harnesses=("pi",))
        cls._result = _init_into(cls._tmp_target, cls._tmp_home, repo_shape="monorepo:a,b")
        cls._target = Path(cls._tmp_target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp_home, ignore_errors=True)
        shutil.rmtree(cls._tmp_target, ignore_errors=True)

    def setUp(self):
        self.assertEqual(self._result.returncode, 0,
                         f"fixture: init succeeds; stderr={self._result.stderr!r}")

    def test_the_scaffolded_gitignore_ends_with_the_block(self):
        text = (self._target / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(text.endswith(gitignore_block()), f"§S1.4: .gitignore={text!r}")
        self.assertEqual(text.count("# >>> modelb-axi"), 1, "one block")
        self.assertEqual(_pattern_lines(text[: -len(gitignore_block())]),
                         list(SCAFFOLD_GITIGNORE_OWN_LINES),
                         "§S1.4: init's own lines stay, outside the block")

    def test_git_ignores_every_machine_specific_render(self):
        for rel in (".pi", ".lean-ctx.toml", ".lean-ctx/", ".env", "a/.env", "b/.env"):
            with self.subTest(path=rel):
                result = subprocess.run(
                    ["git", "-C", str(self._target), "check-ignore", "-q", rel],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, f"AC1: `git check-ignore` ignores {rel}")

    def test_the_first_commit_holds_every_written_file_but_the_ignored_ones(self):
        on_disk = _files_on_disk(self._target)
        ignored = {rel for rel in on_disk if _ignored_by_the_block(rel)}
        self.assertTrue({".env", "a/.env", "b/.env", ".lean-ctx.toml"} <= ignored,
                        f"fixture: init wrote the renders; on disk={sorted(on_disk)!r}")
        self.assertTrue(any(rel.startswith(".pi/") for rel in ignored),
                        f"fixture: init wrote .pi; on disk={sorted(on_disk)!r}")
        tracked = set(repo_git(self._target, "ls-files").splitlines())
        self.assertEqual(tracked, on_disk - ignored,
                         "AC1: the first commit holds none of the renders and all else")
        self.assertEqual(repo_git(self._target, "rev-list", "--all", "--count"), "1")

    def test_every_rendered_env_header_says_gitignored(self):
        for rel in (".env", "a/.env", "b/.env"):
            with self.subTest(env=rel):
                first = (self._target / rel).read_text(encoding="utf-8").splitlines()[0]
                self.assertEqual(first, GITIGNORED_ENV_HEADER, "§S7: the rendered header")


class InitGitignoreBlockNoCommitTest(unittest.TestCase):
    """CR-MDB-094 §S1.4 -- with `--no-commit`, `init` still ends `.gitignore` with the block
    and stages nothing."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="modelb-cr094-nocommit-home-")
        self.target = Path(tempfile.mkdtemp(prefix="modelb-cr094-nocommit-target-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.target, ignore_errors=True)
        _write_install_toml(self.home, harnesses=("pi",))

    def test_no_commit_writes_the_block_and_stages_nothing(self):
        result = _init_into(self.target, self.home, "--no-commit")
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        text = (self.target / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(text.endswith(gitignore_block()), f"§S1.4: .gitignore={text!r}")
        self.assertEqual(repo_git(self.target, "ls-files"), "", "§S1.4: nothing is staged")
        self.assertEqual(repo_git(self.target, "rev-list", "--all", "--count"), "0")


class InitIntoAnExistingGitignoreTest(unittest.TestCase):
    """CR-MDB-094 §S1.4 (AC1) -- `init` into a target already holding a `.gitignore` keeps its
    lines byte for byte, appends each of its own lines the file lacks once, outside the block,
    and then the block."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="modelb-cr094-existing-home-")
        self.target = Path(tempfile.mkdtemp(prefix="modelb-cr094-existing-target-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.target, ignore_errors=True)
        _write_install_toml(self.home, harnesses=("pi",))

    def test_the_projects_lines_stay_and_init_adds_its_own_and_the_block(self):
        original = "# the project's own\nnode_modules/\n.env.local\n"
        (self.target / ".gitignore").write_text(original, encoding="utf-8")
        result = _init_into(self.target, self.home)
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        text = (self.target / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(original), f"§S1.4: kept byte for byte; {text!r}")
        self.assertTrue(text.endswith(gitignore_block()), f"§S1.4: ends with the block; {text!r}")
        added = text[len(original): -len(gitignore_block())]
        self.assertEqual(_pattern_lines(added), [".worktrees/", "__pycache__/", "test-reports/"],
                         "§S1.4: each own line the file lacks, once, outside the block")
        self.assertEqual(text.splitlines().count(".env.local"), 1, "a line it has is not added")

    def test_a_crlf_file_keeps_its_bytes_and_every_line_init_adds_ends_crlf(self):
        original = b"# the project's own\r\nnode_modules/\r\n"
        (self.target / ".gitignore").write_bytes(original)
        result = _init_into(self.target, self.home)
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        data = (self.target / ".gitignore").read_bytes()
        self.assertTrue(data.startswith(original), f"§S1.3: kept byte for byte; {data!r}")
        added = data[len(original):].decode("utf-8").splitlines(keepends=True)
        self.assertTrue(added, "init adds its own lines and the block")
        self.assertEqual([ln for ln in added if not ln.endswith("\r\n")], [],
                         f"every line init adds takes the file's \\r\\n ending; {data!r}")
        self.assertTrue(data.endswith(gitignore_block().replace("\n", "\r\n").encode()),
                        f"the file ends with the block; {data!r}")

    def test_a_file_already_holding_the_block_gains_its_own_lines_before_the_block(self):
        head = "# the project's own\nnode_modules/\n\n"
        (self.target / ".gitignore").write_text(head + gitignore_block(), encoding="utf-8")
        result = _init_into(self.target, self.home)
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        text = (self.target / ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(
            text, head + ".env.local\n.worktrees/\n__pycache__/\ntest-reports/\n\n"
            + gitignore_block(),
            "§S1.4: the own lines it lacks go before the block, so the file ends with it")


class InitTrackedRendersTest(unittest.TestCase):
    """CR-MDB-094 §S3 (AC3) -- `init --tracked-renders <csv>` seeds the block's
    `# tracked:` marker; a named path leaves the block and is committed; an unknown name is
    refused with exit 2, naming the four, before any write."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="modelb-cr094-tracked-home-")
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr094-tracked-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        _write_install_toml(self.home, harnesses=("pi",))
        self.target = self.root / "proj"

    def test_tracking_env_names_it_on_the_marker_drops_it_from_the_block_and_commits_it(self):
        result = _init_into(self.target, self.home, "--tracked-renders", ".env")
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        text = (self.target / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(text.endswith(gitignore_block([".env"])), f"§S3: .gitignore={text!r}")
        self.assertIn("# tracked: .env", text.splitlines())
        self.assertNotIn(".env", text.splitlines(), "§S3: the block omits .env")
        tracked = repo_git(self.target, "ls-files").splitlines()
        self.assertIn(".env", tracked, "AC3: the first commit includes .env")
        self.assertNotIn(".lean-ctx.toml", tracked, "the other renders stay ignored")

    def test_the_marker_lists_the_paths_in_block_order_with_a_trailing_slash_dropped(self):
        result = _init_into(self.target, self.home, "--no-commit",
                            "--tracked-renders", ".env,.pi/")
        self.assertEqual(result.returncode, 0, f"stderr={result.stderr!r}")
        text = (self.target / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(text.endswith(gitignore_block([".pi", ".env"])), f".gitignore={text!r}")
        self.assertIn("# tracked: .pi, .env", text.splitlines())

    def test_an_unknown_name_exits_2_naming_the_four_and_writes_nothing(self):
        result = _init_into(self.target, self.home, "--tracked-renders", ".env,src")
        self.assertEqual(result.returncode, 2, f"stderr={result.stderr!r}")
        axi = decode_envelope(result.stdout).get("axi", {})
        self.assertIs(axi.get("ok"), False, f"stdout={result.stdout!r}")
        warning = " ".join(axi.get("warnings") or [])
        self.assertIn("src", warning, "§S3.1: the refusal names the unknown name")
        for name in GITIGNORE_BLOCK_PATHS:
            with self.subTest(name=name):
                self.assertRegex(warning, rf"(?<![\w.-]){re.escape(name)}(?![\w.-])",
                                 "§S3.1: the refusal names the four")
        self.assertFalse(self.target.exists(), "§S3.1: refused before any write")


# MIGRATED at CR-MDB-106 (replaced by AC1–AC4): RegisterHonestNoOpTest, which pinned the old
# `--register` refusal, is deleted; tests/test_init_register.py covers the call and its outcome.


def _names(text: str, token: str) -> bool:
    """True when ``token`` occurs in ``text`` as a whole name -- not as part
    of a longer identifier (``lean-ctx`` inside ``pi-lean-ctx`` is not a
    mention of ``lean-ctx``; ``cargo`` inside ``cargo-nextest`` is not a
    mention of ``cargo``)."""
    return re.search(
        rf"(?<![\w-]){re.escape(token)}(?![\w-])", text,
    ) is not None


def _tier1_rows() -> list[dict]:
    return [row for row in _requirements.REQUIREMENTS if row["tier"] == 1]


#: CR-MDB-063 §S3: the merged ``python3`` contract line's remediation when a
#: selected stack's ``python3`` is non-present and at least as bad as the row's.
_PYTHON3_DEFAULT_REMEDIATION = "uv python install --default 3.14"
#: CR-MDB-063 §S3: the ``python3`` row's own remediation, named otherwise.
_PYTHON3_ROW_REMEDIATION = "uv python install 3.14"


def _contract_remediation(probe: dict) -> str:
    """The remediation the capability contract writes beside a toolchain probe.

    MIGRATED at CR-MDB-064 C2 RED (§S2): a probe named like an always-scoped
    requirement row (``python3``) is merged into that row's line, which names the
    ROW's remediation (``_render_capability_contract``) — the two were the same
    string until the ``python3`` row's became ``uv python install 3.14``.

    MIGRATED at CR-MDB-063 C1 RED (§S3): the merged ``python3`` line names
    ``uv python install --default 3.14`` when a selected stack's ``<stack>.python3``
    state is non-present and ranks at least as bad as the row's own, ties included.
    Every fixture this helper serves records no ``[capabilities]``: the row and each
    stack's ``python3`` are both ``unknown`` — a tie — so the line names it."""
    if probe["name"] == "python3":
        return _PYTHON3_DEFAULT_REMEDIATION
    rows = {r["id"]: r for r in _requirements.REQUIREMENTS if r["scope"] == "always"}
    row = rows.get(probe["name"])
    return row["remediation"] if row is not None else probe["remediation"]


def _line_pairing(content: str, name: str, remediation: str) -> list[str]:
    """Lines of ``content`` naming ``name`` AND carrying ``remediation``
    verbatim -- the \u00a7S6 "each with its remediation" pairing."""
    return [
        line for line in content.splitlines()
        if _names(line, name) and remediation in line
    ]


def _run_init_subprocess(stacks: str, harnesses=("pi",)):
    """A real `modelb-axi --yes init` (production entry) into a fresh
    sandbox; returns ``(result, AGENTS.md text or "", dirs to clean)``."""
    tmp_home = tempfile.mkdtemp(prefix="modelb-axi-contract-home-")
    tmp_target = tempfile.mkdtemp(prefix="modelb-axi-contract-target-")
    _write_install_toml(tmp_home, harnesses=harnesses)
    result = _run_module(
        "--yes", "init",
        "--name", "X", "--token", "xproj", "--acronym", "XP",
        "--mode", "solo", "--repo-shape", "standalone",
        "--stacks", stacks, "--owner", "tester",
        "--target", tmp_target,
        "--modelb-home", tmp_home,
        timeout=60,
        env_overrides=_NO_SCHEMA_HOME,
    )
    agents_path = Path(tmp_target) / "AGENTS.md"
    text = agents_path.read_text(encoding="utf-8") if agents_path.is_file() else ""
    return result, text, (tmp_home, tmp_target)


class ScaffoldCapabilityContractTest(unittest.TestCase):
    """CR-MDB-036 \u00a7S6 AC -- `init` writes the tier-1 capabilities and the
    selected stacks' toolchains, with remediations, into the scaffolded
    `AGENTS.md`; a python-only project names no other stack's toolchain.

    Every expected value is read from ``modelb_axi.requirements``
    (``REQUIREMENTS`` tier-1 rows, ``STACK_TOOLCHAINS``) -- never a hand-
    copied string -- and driven through the real `init` entry point.
    Pairing is asserted per line: a capability/probe name and its own
    remediation on one line, so a list of names followed by an unrelated
    list of remediations does not pass."""

    @classmethod
    def setUpClass(cls):
        cls._result, cls._content, cls._dirs = _run_init_subprocess("python")

    @classmethod
    def tearDownClass(cls):
        for d in cls._dirs:
            shutil.rmtree(d, ignore_errors=True)

    def _precondition(self):
        self.assertEqual(
            self._result.returncode, 0,
            f"precondition: init must succeed; stdout={self._result.stdout!r} "
            f"stderr={self._result.stderr!r}",
        )
        self.assertTrue(self._content, "precondition: AGENTS.md must be emitted")

    def test_every_tier1_capability_is_named_with_its_remediation(self):
        self._precondition()
        rows = _tier1_rows()
        # Bound on the data itself: §S1 declares three tier-1 rows,
        # CR-MDB-029 §S3 adds the fourth, ``watcher``, and CR-MDB-045 §S1
        # the fifth, ``sandesh-pi`` (MIGRATED at CR-MDB-045 C1 RED); CR-MDB-047
        # §S1 renames ``watcher`` to ``worktree`` (MIGRATED at CR-MDB-047 C1 RED).
        # MIGRATED at CR-MDB-089 (§S1): the processes and web-search rows join them.
        # MIGRATED at CR-MDB-095 (§S1.2): the code-intelligence row (pi-lens) joins them.
        self.assertEqual(
            sorted(r["id"] for r in rows),
            ["code-intelligence", "dispatch", "lean-ctx", "permissions", "processes",
             "sandesh-pi", "web-search", "worktree"],
            f"requirements data drifted from \u00a7S1's tier-1 table: {rows!r}",
        )
        for row in rows:
            with self.subTest(capability=row["id"]):
                self.assertTrue(
                    _line_pairing(self._content, row["id"], row["remediation"]),
                    f"\u00a7S6: AGENTS.md must name tier-1 capability {row['id']!r} "
                    f"with its remediation {row['remediation']!r} on one line; "
                    f"got content={self._content!r}",
                )

    def test_python_only_project_names_python_toolchain_and_no_other_stacks(self):
        self._precondition()
        python_probes = _requirements.STACK_TOOLCHAINS["python"]
        for probe in python_probes:
            remediation = _contract_remediation(probe)
            with self.subTest(probe=probe["name"]):
                self.assertTrue(
                    _line_pairing(self._content, probe["name"], remediation),
                    f"\u00a7S6: a python project's AGENTS.md must name toolchain probe "
                    f"{probe['name']!r} with its remediation "
                    f"{remediation!r} on one line; got content={self._content!r}",
                )
        # NEGATIVE -- no other stack's toolchain: neither a probe name nor
        # a remediation from any unselected stack's STACK_TOOLCHAINS row.
        python_names = {p["name"] for p in python_probes}
        python_remediations = {p["remediation"] for p in python_probes}
        for stack, probes in _requirements.STACK_TOOLCHAINS.items():
            if stack == "python":
                continue
            for probe in probes:
                if probe["name"] not in python_names:
                    self.assertFalse(
                        _names(self._content, probe["name"]),
                        f"\u00a7S6: a python-only AGENTS.md must not name {stack}'s "
                        f"toolchain probe {probe['name']!r}; got content={self._content!r}",
                    )
                if probe["remediation"] not in python_remediations:
                    self.assertNotIn(
                        probe["remediation"], self._content,
                        f"\u00a7S6: a python-only AGENTS.md must not carry {stack}'s "
                        f"remediation {probe['remediation']!r}",
                    )


class ScaffoldCapabilityContractMultiStackTest(unittest.TestCase):
    """CR-MDB-036 \u00a7S6 AC, edge -- with `--stacks python,rust` BOTH selected
    stacks' toolchains are written with remediations, and no unselected
    stack's (arduino, bun, quarkus/java) toolchain appears."""

    @classmethod
    def setUpClass(cls):
        cls._result, cls._content, cls._dirs = _run_init_subprocess("python,rust")

    @classmethod
    def tearDownClass(cls):
        for d in cls._dirs:
            shutil.rmtree(d, ignore_errors=True)

    def test_each_selected_stack_toolchain_named_and_unselected_absent(self):
        self.assertEqual(
            self._result.returncode, 0,
            f"precondition: init must succeed; stderr={self._result.stderr!r}",
        )
        selected = ("python", "rust")
        for stack in selected:
            for probe in _requirements.STACK_TOOLCHAINS[stack]:
                remediation = _contract_remediation(probe)
                with self.subTest(stack=stack, probe=probe["name"]):
                    self.assertTrue(
                        _line_pairing(self._content, probe["name"], remediation),
                        f"\u00a7S6: AGENTS.md for --stacks python,rust must name {stack}'s "
                        f"toolchain probe {probe['name']!r} with its remediation "
                        f"{remediation!r}; got content={self._content!r}",
                    )
        selected_names = {
            p["name"] for s in selected for p in _requirements.STACK_TOOLCHAINS[s]
        }
        for stack, probes in _requirements.STACK_TOOLCHAINS.items():
            if stack in selected:
                continue
            for probe in probes:
                if probe["name"] in selected_names:
                    continue
                self.assertFalse(
                    _names(self._content, probe["name"]),
                    f"\u00a7S6: unselected stack {stack!r}'s toolchain probe "
                    f"{probe['name']!r} must not be named; got content={self._content!r}",
                )
                self.assertNotIn(probe["remediation"], self._content)


class ScaffoldCapabilityContractRemediationOnlyTest(unittest.TestCase):
    """CR-MDB-036 cycle-91 finding 11 -- the scaffolded AGENTS.md states the
    remediation only: no installer-only wording (e.g. "named, never run by
    modelb-axi") in its capability contract, for every stack.

    MIGRATED (CR-MDB-095 \u00a7S3.2, orchestrator ruling): the bare string
    ``modelb-axi`` is no longer forbidden -- a project verb such as
    ``modelb-axi agents`` may be named (the "project trust (Pi)" line names
    it). What stays forbidden is the installer-only phrasing: "by
    modelb-axi", "never run", "named,"."""

    @classmethod
    def setUpClass(cls):
        cls._result, cls._content, cls._dirs = _run_init_subprocess(
            "arduino,bun,python,quarkus,rust,java",
        )

    @classmethod
    def tearDownClass(cls):
        for d in cls._dirs:
            shutil.rmtree(d, ignore_errors=True)

    def test_contract_carries_no_installer_only_wording(self):
        self.assertEqual(self._result.returncode, 0, self._result.stderr)
        start = self._content.find("## Harness capability contract")
        self.assertNotEqual(start, -1, f"precondition: contract present; {self._content!r}")
        end = self._content.find("\n## ", start + 1)
        section = self._content[start:end if end != -1 else None]
        for phrase in ("by modelb-axi", "never run", "named,"):
            with self.subTest(phrase=phrase):
                self.assertNotIn(
                    phrase, section,
                    f"finding 11: installer-only wording in AGENTS.md; section={section!r}",
                )


class ScaffoldCapabilityContractReadsRequirementsDataTest(unittest.TestCase):
    """CR-MDB-036 \u00a7S1/\u00a7S6 -- the contract is DATA read by the scaffold
    ("adding a requirement touches only that structure"): changing a row in
    ``modelb_axi.requirements`` changes the scaffolded AGENTS.md, and the
    replaced text disappears. In-process ``scaffold.run_init`` (the only way
    to alter the data mid-run; same idiom as test_installer_correctness's
    ``_render_agents_md`` injection). The rows and the toolchain dict are
    mutated IN PLACE (``mock.patch.dict``), so the patch lands whatever
    import style the scaffold uses."""

    # MIGRATED at CR-MDB-117 (VERIFY F2): the probe shape carries no `kind`.
    _SENTINEL_PROBE = {
        "name": "sentinel-probe-036",
        "remediation": "run sentinel-installer-036 --for-s6",
        "install": None,
    }
    _SENTINEL_TIER1_REMEDIATION = "pi install npm:sentinel-dispatch-036"

    def setUp(self):
        self._tmp_home = tempfile.mkdtemp(prefix="modelb-axi-contract-data-home-")
        self._tmp_target = tempfile.mkdtemp(prefix="modelb-axi-contract-data-target-")
        self.addCleanup(shutil.rmtree, self._tmp_home, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self._tmp_target, ignore_errors=True)
        install_toml = _write_install_toml(self._tmp_home, harnesses=("pi",))
        # MIGRATED PIN (CR-MDB-045 C2 GREEN, orchestrator ruling): the contract
        # now lists the tier-2 `python3` row too (CR-MDB-045 \u00a7S5), whose
        # remediation is byte-identical to the python toolchain probe's; the
        # fixture records that row detected, so a present row names no
        # remediation and the negative check below keeps its full strength.
        with open(install_toml, "a", encoding="utf-8") as fh:
            fh.write('\n[capabilities]\npython3 = "detected"\n')

    #: CR-MDB-063 §S2/§S4: a stand-in for the python ``.venv`` route data.
    _SENTINEL_ROUTE = ("sentinel-venv-063 --python 9.99", "sentinel-pip-063 install sentinel-mods")

    def test_agents_md_follows_the_requirements_data_not_a_copy(self):
        # MIGRATED at CR-MDB-063 C2 RED (§S4): the Setup section's python task is built from
        # §S2's route data, so the route data is the requirements data, never a copy:
        # replacing ``requirements.PYTHON_VENV_ROUTE`` (a tuple, so it is rebound rather than
        # mutated — along with any name the scaffold binds to the same object, so the
        # patch lands whatever import style it uses) changes the task, and the replaced
        # commands disappear from AGENTS.md.
        from modelb_axi import scaffold

        original_dispatch = _requirements.requirement("dispatch")["remediation"]
        original_python = [p["remediation"] for p in _requirements.STACK_TOOLCHAINS["python"]]
        original_route = _requirements.PYTHON_VENV_ROUTE
        route_patches = [mock.patch.object(_requirements, "PYTHON_VENV_ROUTE",
                                           self._SENTINEL_ROUTE)]
        route_patches += [mock.patch.object(scaffold, name, self._SENTINEL_ROUTE)
                          for name, value in vars(scaffold).items() if value is original_route]
        args = argparse.Namespace(
            name="X", token="xproj", acronym="XP", mode="solo",
            repo_shape="standalone", stacks="python", owner="tester",
            target=self._tmp_target, dry_run=False, no_commit=True,
            register=False, harnesses=None,
        )
        with mock.patch.dict(
            _requirements.STACK_TOOLCHAINS, {"python": (dict(self._SENTINEL_PROBE),)},
        ), mock.patch.dict(
            _requirements.requirement("dispatch"),
            {"remediation": self._SENTINEL_TIER1_REMEDIATION},
        ), mock.patch.dict(
            # CR-MDB-037 migration: init reads Pi's agent dir (§S4 trust).
            os.environ, {AGENT_DIR_ENV: shared_provisioned_agent_dir()},
        ), contextlib.ExitStack() as patches, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            for patch in route_patches:
                patches.enter_context(patch)
            exit_code = scaffold.run_init(args, Path(self._tmp_home))
        self.assertEqual(exit_code, 0, f"precondition: init must succeed; stderr={err.getvalue()!r}")
        content = (Path(self._tmp_target) / "AGENTS.md").read_text(encoding="utf-8")
        # POSITIVE (CR-MDB-063 §S4) -- the Setup task names the patched route, in order.
        sentinel_run = ", then ".join(f"`{command}`" for command in self._SENTINEL_ROUTE)
        tasks = [ln for ln in content.splitlines()
                 if ln.startswith("- [ ] Create the python test interpreter")]
        self.assertEqual(len(tasks), 1,
                         f"§S4: one python Setup task; got content={content!r}")
        self.assertIn(f"from the project root, run {sentinel_run} — ", tasks[0],
                      f"§S4: the task's commands are the route data; task={tasks[0]!r}")
        # NEGATIVE (CR-MDB-063 §S4) -- the replaced route commands are gone.
        for command in original_route:
            self.assertNotIn(command, content,
                             f"§S4: a copied route command {command!r} is written")
        # POSITIVE -- the patched data is what is written, paired per line.
        self.assertTrue(
            _line_pairing(content, "dispatch", self._SENTINEL_TIER1_REMEDIATION),
            f"\u00a7S6: AGENTS.md must render the dispatch row's remediation from "
            f"the requirements data; got content={content!r}",
        )
        self.assertTrue(
            _line_pairing(content, self._SENTINEL_PROBE["name"], self._SENTINEL_PROBE["remediation"]),
            f"\u00a7S6: AGENTS.md must render the python toolchain from "
            f"STACK_TOOLCHAINS; got content={content!r}",
        )
        # NEGATIVE -- the replaced values are gone (no hand-copied strings).
        self.assertNotIn(original_dispatch, content)
        for remediation in original_python:
            self.assertNotIn(remediation, content)


class CapabilityContractPython3LineTest(unittest.TestCase):
    """CR-MDB-063 §S3 AC, through the real ``_render_capability_contract``: one
    ``python3`` line for every stack selection — the §D22 row merged with every
    selected stack's ``python3`` probe at the worse state — labelled
    ``required; <stacks> toolchain`` with the selected stacks in selection order.
    It names ``uv python install --default 3.14`` when a selected stack's
    ``<stack>.python3`` state is non-present and ranks at least as bad as the
    row's (ties included), else the row's ``uv python install 3.14``. States are
    the tool states ``_tool_key_states`` reads (present / unknown / absent)."""

    _STACKS = ("arduino", "bun", "python", "quarkus", "rust", "java")

    def _python3_lines(self, stacks: list[str], states: dict) -> list[str]:
        from modelb_axi import scaffold
        content = scaffold._render_capability_contract(stacks, (), states)
        return [ln for ln in content.splitlines() if ln.startswith("- `python3` ")]

    def _line(self, stacks: list[str], states: dict) -> str:
        lines = self._python3_lines(stacks, states)
        self.assertEqual(len(lines), 1, f"exactly one python3 line for {stacks}; {lines!r}")
        return lines[0]

    def _assert_line(self, line: str, label: str, state: str, remediation: str | None):
        self.assertTrue(line.startswith(f"- `python3` ({label}): {state}"),
                        f"§S3: label {label!r}, state {state!r}; line={line!r}")
        if remediation == _PYTHON3_DEFAULT_REMEDIATION:
            self.assertIn(_PYTHON3_DEFAULT_REMEDIATION, line)
        elif remediation == _PYTHON3_ROW_REMEDIATION:
            self.assertIn(_PYTHON3_ROW_REMEDIATION, line)
            self.assertNotIn("--default", line, f"the row's remediation only; line={line!r}")
        else:
            self.assertEqual(line, f"- `python3` ({label}): {state}", "no remediation")

    def test_exactly_one_python3_line_for_every_stack_selection(self):
        selections = [[s] for s in self._STACKS] + [list(self._STACKS), ["rust", "python"],
                                                    ["quarkus", "java"]]
        for stacks in selections:
            with self.subTest(stacks=stacks):
                line = self._line(stacks, {})
                self.assertIn(f"(required; {', '.join(stacks)} toolchain)", line)

    def test_python_only_selection_names_default_when_its_probe_is_as_bad_as_the_row(self):
        line = self._line(["python"], {"python3": "present", "python.python3": "absent"})
        self._assert_line(line, "required; python toolchain", "absent",
                          _PYTHON3_DEFAULT_REMEDIATION)

    def test_rust_only_selection_merges_rusts_python3_probe(self):
        line = self._line(["rust"], {"python3": "unknown", "rust.python3": "absent"})
        self._assert_line(line, "required; rust toolchain", "absent",
                          _PYTHON3_DEFAULT_REMEDIATION)

    def test_mixed_selection_lists_the_stacks_in_selection_order_and_ties_name_default(self):
        states = {"python3": "absent", "python.python3": "present", "rust.python3": "absent"}
        self._assert_line(self._line(["python", "rust"], states),
                          "required; python, rust toolchain", "absent",
                          _PYTHON3_DEFAULT_REMEDIATION)
        self._assert_line(self._line(["rust", "python"], states),
                          "required; rust, python toolchain", "absent",
                          _PYTHON3_DEFAULT_REMEDIATION)

    def test_mixed_selection_with_no_probe_as_bad_as_the_row_names_the_rows_command(self):
        states = {"python3": "absent", "python.python3": "unknown", "rust.python3": "present"}
        self._assert_line(self._line(["python", "rust"], states),
                          "required; python, rust toolchain", "absent", _PYTHON3_ROW_REMEDIATION)

    def test_a_tie_of_two_unknown_states_names_default(self):
        line = self._line(["bun"], {})
        self._assert_line(line, "required; bun toolchain", "unknown",
                          _PYTHON3_DEFAULT_REMEDIATION)

    def test_an_absent_row_with_present_probes_names_the_rows_command(self):
        states = {"python3": "absent", "python.python3": "present", "rust.python3": "present"}
        self._assert_line(self._line(["python", "rust"], states),
                          "required; python, rust toolchain", "absent", _PYTHON3_ROW_REMEDIATION)

    def test_everything_present_names_no_remediation(self):
        states = {"python3": "present", "java.python3": "present", "arduino.python3": "present"}
        self._assert_line(self._line(["java", "arduino"], states),
                          "required; java, arduino toolchain", "present", None)


#: The ``crucible-client`` row's remediation, read from the requirements data.
_CLIENT_REMEDIATION = next(r["remediation"] for r in _requirements.REQUIREMENTS
                           if r["id"] == "crucible-client")
#: A ``crucible-client`` line's label: the stacks' clients and the row's policy.
_CLIENT_LABEL_RE = re.compile(r"^- `crucible-client` \([^)]*\bclients?\b[^)]*\brecommended\): ")


def _bullets(section: str) -> list[str]:
    """The bullets of ``section``: each line opening ``- ``, with every following line that is
    neither blank, a heading nor another bullet joined to it by a space."""
    bullets: list[str] = []
    open_bullet = False
    for line in section.splitlines():
        if line.startswith("- "):
            bullets.append(line)
            open_bullet = True
        elif open_bullet and line.strip() and not line.startswith("#"):
            bullets[-1] += " " + line.strip()
        else:
            open_bullet = False
    return bullets


def _plain(text: str) -> str:
    """``text`` as content words: lower-cased, backticks and ``**`` dropped, whitespace
    collapsed -- so a fact is matched whatever its formatting."""
    return re.sub(r"\s+", " ", text.replace("**", "").replace("`", "")).strip().lower()


def _client_lines(contract: str) -> list[str]:
    """The capability contract's ``crucible-client`` lines."""
    return [ln for ln in contract.splitlines() if ln.startswith("- `crucible-client` ")]


def _stacks_named(line: str) -> list[str]:
    """The stack tokens ``line`` names, as whole words, in :data:`ALL_STACK_TOKENS` order."""
    return [s for s in ALL_STACK_TOKENS if re.search(rf"(?<![\w-]){s}(?![\w-])", line)]


class ScaffoldedAgentsMdMergedBulletsTest(InitSandboxCase):
    """CR-MDB-125 §S1 / AC2, through the real in-process ``init``: the render that fits the
    100-line budget merges the run-context rule into the board bullet before it, writes the
    Sandesh project and address as one identity bullet, and writes one ``crucible-client``
    capability line for every group of stacks whose clients share a verdict and remediation --
    and every fact the old lines held is still rendered. Verdicts are seeded the way
    ``tests.test_init_tool_verdicts`` seeds them, through ``install.toml``'s ``[capabilities]``."""

    def _capabilities(self, clients: dict) -> dict:
        verdicts = complete_verdicts("detected")
        for stack, verdict in clients.items():
            verdicts[f"{stack}.client"] = verdict
        return verdicts

    def _agents_md(self, name: str, clients: dict | None = None,
                   stacks=ALL_STACK_TOKENS, mode: str = "multi:3") -> str:
        if clients is None:
            clients = dict.fromkeys(stacks, "detected")
        self.write_install(self._capabilities(clients))
        target = self.root / name
        rc, axi, err = self.run_init(target, stacks=",".join(stacks), mode=mode)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"init must succeed; stderr={err!r}")
        return (target / "AGENTS.md").read_text(encoding="utf-8")

    # -- the board bullet carries the run context ------------------------------------------

    def test_the_run_context_rule_sits_in_the_board_bullet_and_no_bullet_of_its_own(self):
        for mode in ("solo", "multi:3"):
            with self.subTest(mode=mode):
                rules = _bullets(_md_section(self._agents_md(f"rules-{mode[:5]}", mode=mode),
                                             "## Workflow rules"))
                self.assertEqual([b for b in rules if b.startswith("- Run context")], [],
                                 f"§S1.1: no separate Run context bullet; rules={rules!r}")
                board = [b for b in rules if "crucible board" in _plain(b)
                         and "execution state" in _plain(b)]
                self.assertEqual(len(board), 1, f"one board bullet; rules={rules!r}")
                carrying = [b for b in rules if "cycle context" in _plain(b)]
                self.assertEqual(carrying, board,
                                 f"§S1.1: the run context is in the board bullet, and only "
                                 f"there; rules={rules!r}")

    def test_the_merged_board_bullet_keeps_every_fact_of_both_old_bullets(self):
        rules = _bullets(_md_section(self._agents_md("board-facts"), "## Workflow rules"))
        board = [b for b in rules if "crucible board" in _plain(b)
                 and "execution state" in _plain(b)]
        self.assertEqual(len(board), 1, f"one board bullet; rules={rules!r}")
        text = _plain(board[0])
        # The old board bullet: the board holds the queue and the execution state (plans,
        # cycles, milestones); docs/changes/ holds the specs. The old Run context bullet:
        # workflow cycle context is attached by the tooling at ingest time; cycle identifiers
        # are never hand-exported into the environment or into this file.
        for fact in ("crucible board", "queue", "execution state", "plans", "cycles",
                     "milestones", "docs/changes/", "specs",
                     "workflow cycle context", "tooling", "ingest time",
                     "never hand-export cycle identifiers", "environment", "this file"):
            with self.subTest(fact=fact):
                self.assertIn(fact, text, f"§S1: the board bullet keeps {fact!r}; {board[0]!r}")

    # -- one Sandesh identity bullet ---------------------------------------------------------

    def test_the_sandesh_project_and_address_are_one_bullet_with_every_fact(self):
        derived, token = _verdicts.DERIVED_CHANNEL, INIT_TOKEN
        for mode in ("solo", "multi:3"):
            with self.subTest(mode=mode):
                identity = _bullets(_md_section(
                    self._agents_md(f"sandesh-{mode[:5]}", mode=mode), "## Identity & naming"))
                sandesh = [b for b in identity if "sandesh" in _plain(b)]
                self.assertEqual(len(sandesh), 1,
                                 f"§S1.2: one Sandesh bullet; identity={identity!r}")
                bullet = sandesh[0]
                # The old Sandesh project bullet: the id, SANDESH_PROJECT, and the Mainline and
                # Track addresses. The old Sandesh address bullet: SANDESH_ADDRESS in .env is
                # the Mainline address, loaded by direnv through .envrc, and a Track's launch
                # overrides it.
                for fact in (f"`{derived}`", "SANDESH_PROJECT", "SANDESH_ADDRESS", ".env",
                             f"Mainline - {derived}", f"Track <N> - {derived}", "direnv",
                             ".envrc", f"WORKFLOW_ORCHESTRATOR=track<N>-{token}",
                             f'SANDESH_ADDRESS="Track <N> - {derived}"'):
                    with self.subTest(mode=mode, fact=fact):
                        self.assertIn(fact, bullet,
                                      f"§S1.2: the Sandesh bullet keeps {fact!r}; {bullet!r}")

    # -- the crucible-client lines, one per verdict group ------------------------------------

    def test_clients_that_agree_are_one_crucible_client_line_naming_every_stack(self):
        for verdict, state in (("detected", "present"), ("absent", "absent")):
            with self.subTest(verdict=verdict):
                contract = _md_section(
                    self._agents_md(f"agree-{verdict}", dict.fromkeys(ALL_STACK_TOKENS, verdict)),
                    "## Harness capability contract")
                lines = _client_lines(contract)
                self.assertEqual(len(lines), 1,
                                 f"§S1.3: one crucible-client line; contract={contract!r}")
                line = lines[0]
                self.assertEqual(_stacks_named(line), list(ALL_STACK_TOKENS),
                                 f"§S1.3: the line names every stack; {line!r}")
                self.assertRegex(line, _CLIENT_LABEL_RE)
                self.assertRegex(line, rf"\): {state}\b", f"the shared state; {line!r}")
                if state == "present":
                    self.assertNotIn(_CLIENT_REMEDIATION, line, "no remediation when present")
                else:
                    self.assertEqual(line.count(_CLIENT_REMEDIATION), 1,
                                     f"the remediation, once; {line!r}")

    def test_two_verdicts_split_the_clients_into_one_line_per_group(self):
        clients = dict.fromkeys(ALL_STACK_TOKENS, "absent")
        clients["python"] = clients["rust"] = "detected"
        contract = _md_section(self._agents_md("split-two", clients),
                               "## Harness capability contract")
        lines = _client_lines(contract)
        self.assertEqual(len(lines), 2, f"§S1.3: one line per group; contract={contract!r}")
        present = [ln for ln in lines if re.search(r"\): present\b", ln)]
        absent = [ln for ln in lines if re.search(r"\): absent\b", ln)]
        self.assertEqual((len(present), len(absent)), (1, 1), lines)
        self.assertEqual(_stacks_named(present[0]), ["python", "rust"], present[0])
        self.assertNotIn(_CLIENT_REMEDIATION, present[0], "no remediation when present")
        self.assertEqual(_stacks_named(absent[0]), ["arduino", "bun", "quarkus", "java"],
                         absent[0])
        self.assertEqual(absent[0].count(_CLIENT_REMEDIATION), 1, absent[0])
        for line in lines:
            self.assertRegex(line, _CLIENT_LABEL_RE)

    def test_three_verdicts_give_three_lines_and_every_stack_once(self):
        clients = {"arduino": "detected", "bun": "absent", "python": "unknown",
                   "quarkus": "absent", "rust": "detected", "java": "unknown"}
        contract = _md_section(self._agents_md("split-three", clients),
                               "## Harness capability contract")
        lines = _client_lines(contract)
        self.assertEqual(len(lines), 3, f"§S1.3: one line per group; contract={contract!r}")
        groups = {}
        for line in lines:
            state = re.search(r"\): (present|absent|unknown)\b", line)
            if state is None:
                self.fail(f"a crucible-client line names its state; {line!r}")
            groups[state.group(1)] = _stacks_named(line)
        self.assertEqual(groups, {"present": ["arduino", "rust"], "absent": ["bun", "quarkus"],
                                  "unknown": ["python", "java"]}, lines)

    def test_unselected_stacks_are_not_named_on_the_client_line(self):
        contract = _md_section(self._agents_md("two-stacks", stacks=("python", "rust")),
                               "## Harness capability contract")
        lines = _client_lines(contract)
        self.assertEqual(len(lines), 1, f"one crucible-client line; contract={contract!r}")
        self.assertEqual(_stacks_named(lines[0]), ["python", "rust"], lines[0])


class RegistryKeyDocPropagationTest(unittest.TestCase):
    """§S5 AC -- the repo-local `skills-src/model-b/SKILL.md` documents
    the full `.env` registry key set incl. REPO_OWNER and the scaffold
    as its instantiation path. This is a direct repo-file read (no
    subprocess) -- it is EXPECTED to fail until GREEN edits that
    repo-local file."""

    SKILL_MD_PATH = REPO_ROOT / "skills-src" / "model-b" / "SKILL.md"

    def test_skill_md_names_repo_owner_and_scaffold_instantiation_path(self):
        content = self.SKILL_MD_PATH.read_text(encoding="utf-8")
        self.assertIn(
            "REPO_OWNER", content,
            "S5: SKILL.md must name REPO_OWNER among the registry keys; "
            f"got content head={content[:2000]!r}",
        )
        self.assertIn(
            "scaffold", content.lower(),
            "S5: SKILL.md must document the scaffold flow as the "
            f"registry's instantiation path; got content head={content[:2000]!r}",
        )


# ---- the scaffolded AGENTS.md's line budget (PRD §4 criterion 1; moved here 2026-12-19 from
# test_prd_criteria, a module deleted that day) ----

# MIGRATED at CR-MDB-125 (§S2): every stack token ``init`` accepts — the five generated stacks
# and ``java`` (``_helpers.ALL_STACK_TOKENS``) — so the measured input is the largest; was the
# five generated stacks only.
#: The largest ``--mode`` and ``--repo-shape`` the budget test renders (CR-MDB-125 §S2).
LARGEST_MODE = "multi:3"
LARGEST_REPO_SHAPE = "monorepo:fw,web"
AGENTS_MD_LINE_LIMIT = 100


class ScaffoldedAgentsMdLineBudgetTest(unittest.TestCase):
    """PRD §4 criterion 1 — the project ``AGENTS.md`` that ``init`` scaffolds for the largest
    input it accepts is at most 100 lines. Real ``init`` entry, fully sandboxed.

    MIGRATED at CR-MDB-125 (§S2): the input is the largest ``init`` accepts — all six stack
    tokens (``arduino,bun,python,quarkus,rust,java``), ``--mode multi:3`` and
    ``--repo-shape monorepo:fw,web`` — where it was the five generated stacks in a standalone
    ``multi:3`` project. Each stack token adds a Setup line, a skill-freeze line and
    capability-contract lines; ``multi`` adds a line over ``solo``; a monorepo adds nothing to
    the root file. Measured 2026-12-13 (CR-MDB-125's gap analysis, develop ``eb4e96d``): 102
    lines for this input, over the budget, before CR-MDB-125 §S1 shortened the render; 95
    lines after it (measured 2026-12-13, CR-MDB-125 GREEN ``e9cbc09``)."""

    @classmethod
    def setUpClass(cls):
        user_base = os.environ.get("PYTHONUSERBASE") or site.getuserbase()
        cls._sandbox = Path(tempfile.mkdtemp(prefix="mdb-prd-agents-md-"))
        for sub in ("home", "modelb-home", "xdg", "target"):
            (cls._sandbox / sub).mkdir()
        modelb_home = cls._sandbox / "modelb-home"
        _write_install_toml(str(modelb_home), harnesses=("pi",))
        cls.target = cls._sandbox / "target"
        cls.result = _run_module(
            "--yes", "init",
            "--name", "Budget", "--token", "budget", "--acronym", "BDG",
            "--mode", LARGEST_MODE, "--repo-shape", LARGEST_REPO_SHAPE,
            "--stacks", ",".join(ALL_STACK_TOKENS), "--owner", "tester",
            "--target", str(cls.target), "--modelb-home", str(modelb_home), "--no-commit",
            env_overrides={
                "HOME": str(cls._sandbox / "home"),
                "MODELB_HOME": str(modelb_home),
                "XDG_DATA_HOME": str(cls._sandbox / "xdg"),
                "PYTHONUSERBASE": user_base,
            },
            timeout=120,
        )
        agents = cls.target / "AGENTS.md"
        cls.text = agents.read_text(encoding="utf-8") if agents.is_file() else ""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._sandbox, ignore_errors=True)

    # MIGRATED at CR-MDB-125 (§S2): was
    # test_init_for_all_five_stacks_in_multi_mode_succeeds_and_writes_agents_md; the input is now
    # all six stack tokens, multi:3, as a monorepo.
    def test_init_for_the_largest_input_succeeds_and_writes_agents_md(self):
        self.assertEqual(self.result.returncode, 0,
                         f"precondition: init must succeed; stderr={self.result.stderr[-2000:]!r}")
        self.assertTrue(self.text.strip(), "init must write a non-empty AGENTS.md")
        missing = [s for s in ALL_STACK_TOKENS if s not in self.text]
        self.assertEqual(missing, [],
                             "the measured AGENTS.md must be the all-stacks one (each stack named)")
        for sub in ("fw", "web"):
            self.assertTrue((self.target / sub / "AGENTS.md").is_file(),
                            f"the measured project must be the monorepo: {sub}/AGENTS.md")

    def test_scaffolded_agents_md_is_at_most_100_lines(self):
        lines = len(self.text.splitlines())
        self.assertGreater(lines, 0, "no AGENTS.md was scaffolded — nothing was measured")
        self.assertLessEqual(lines, AGENTS_MD_LINE_LIMIT,
                             f"criterion 1: the scaffolded AGENTS.md is {lines} lines "
                             f"(all six stack tokens, {LARGEST_MODE}, {LARGEST_REPO_SHAPE}); "
                             f"the budget is {AGENTS_MD_LINE_LIMIT}")


if __name__ == "__main__":
    unittest.main()
