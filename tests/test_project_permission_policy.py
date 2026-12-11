"""The workflow permission policy, rendered per project (CR-MDB-037 §S3),
and the RETIRED installer report on the GLOBAL permission config
(CR-MDB-038 §S3).

``init`` renders ``<target>/.pi/extensions/pi-permission-system/config.json``
for every project with Pi among its harnesses: JSON carrying CR-MDB-025
§S6's ownership marker as a leading ``//`` comment, ``"*": "ask"`` as the
fallback, ``allow`` by exact tool name for the §S3 tool set (the
``dispatch`` and ``lean-ctx`` names READ FROM ``REQUIREMENTS``), ``skill:
allow`` and the §S3 external-directory rules. CR-MDB-038 §S3 (user ruling
2026-09-24) removes the installer's global-config report: no install
envelope carries ``global_permission_policy`` or
``global_permission_missing_tools``, and the installer never opens the
global config (observed with an audit hook, as CR-MDB-037's freshness test
does).

Orchestrator rulings (2026-09-24, cycle 95) these tests pin:
- P1 / P2: RETIRED by CR-MDB-038 §S3 (they classified the global config
  as ``absent | no-fallback | missing-tools | ok | unknown``).
- P3: ownership is driven through the real CLI into a pre-seeded target,
  ``modelb-axi --yes [--force-managed] init ... --no-commit``.
- P4: the marker is the FIRST line, starts ``//``, names ``modelb-axi`` and
  ends with the sha256 hex of the file minus that line.
- P5: built-in file tools = read, write, edit, grep, find, ls (no bash).
  ``~/.bun/install/*`` is asserted in-process only, by
  :class:`HarnessCodeReadsTest` (VERIFY finding 5), against a sandbox
  ``HOME`` holding a ``pi`` stand-in.

Isolation: every run pins ``HOME`` and ``PI_CODING_AGENT_DIR`` to a
throw-away sandbox; the real ``~/.pi`` is never read.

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
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import requirements as _requirements
from tests._helpers import (
    NO_MISTAKES_OUTPUT_REMEDIATION,
    NO_MISTAKES_OUTPUT_TOOL,
    PI_LENS_ALLOWED_TOOLS,
    PI_LENS_ASK_TOOLS,
    PI_LENS_TOOLS,
    SANDESH_ALLOWED_TOOLS,
    SANDESH_ASK_TOOLS,
    SANDESH_PI_TOOLS,
    WORKTREE_TOOLS,
    decode_axi,
    deploy_hook_scripts,
    permission_pattern_action,
    retired_trust_claims,
    sha256_text,
    write_interpreter_fixture,
)
from tests.pi_capability_sandbox import (
    AGENT_DIR_ENV,
    NM_HOME_ENV,
    make_home,
    make_provisioned_agent_dir,
    write_nm_config,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

POLICY_REL = str(Path(".pi") / "extensions" / "pi-permission-system" / "config.json")
GLOBAL_POLICY_RELPATH = Path("extensions") / "pi-permission-system" / "config.json"

#: Top-level keys ``@gotgenes/pi-permission-system``'s
#: ``schemas/permissions.schema.json`` declares (``additionalProperties:
#: false`` — any other key makes the file invalid and clamps the project to
#: ``ask``). Read from the installed package's schema on 2026-09-24.
SCHEMA_TOP_LEVEL_KEYS = frozenset({
    "$schema", "debugLog", "permissionReviewLog", "yoloMode",
    "doublePressToConfirm", "permissionDialogKeys", "forwardingTimeoutMs",
    "promptMaxRows", "promptFieldMaxWidth", "reviewLogFieldMaxWidth",
    "toolInputPreviewMaxLength", "toolTextSummaryMaxLength",
    "piInfrastructureReadPaths", "authorizerChain", "permission", "shellTools",
    # MIGRATED at CR-MDB-121 (§S1): the package's ``commandEffects`` setting, which the CR's
    # sandboxed probe proved loaded (Pi 1.9.1): with it ``python3 ~/.crucible/...`` passes under
    # the read folders, so the file is not clamped to ``ask``.
    "commandEffects",
})

#: §S3 / ruling P5 — the built-in file tools.
BUILTIN_FILE_TOOLS = ("read", "write", "edit", "grep", "find", "ls")
#: §S3 — the UI tools and the child-side tools.
FIXED_WORKFLOW_TOOLS = ("todo", "ask_user_question", "notify_parent", "ask_parent")

#: §S3 — the external-directory reads that must be allowed.
REQUIRED_EXTERNAL_READS = ("~/.agents/*", "~/.crucible/*", "~/.pi/agent/*", "/tmp/*")
#: Patterns no external-directory read allowance may be (they would allow
#: the whole home / the whole filesystem).
OVERBROAD_PATTERNS = frozenset({"*", "**", "~", "~/*", "~/**", "/", "/*", "/**", "$HOME/*"})

_SHA256_TAIL = re.compile(r"([0-9a-f]{64})\s*$")

#: CR-MDB-089 §S2 — the process tool and the read-only web tools, as the spec names them: the
#: ``processes`` row's ``process`` and the ``web-search`` row's ``web_fetch`` and ``web_search``.
PROCESS_AND_WEB_TOOLS = ("process", "web_fetch", "web_search")
#: CR-MDB-095 §S1.1, §S1.3, §S1.5 — the names the policy newly allows: the two worktree
#: tools, the ten read-only pi-lens tools and no-mistakes' output tool.
CR095_ALLOWED_TOOLS = (*WORKTREE_TOOLS, *PI_LENS_ALLOWED_TOOLS, NO_MISTAKES_OUTPUT_TOOL)
#: CR-MDB-121 §S1 (R5) — the lean-ctx tools that nest or wrap a command where ``shellTools``
#: cannot reach; they join the ask-set, so the policy never allows them.
SHELL_WRAPPING_TOOLS = ("ctx_call", "lean_ctx", "ctx_execute")


def lean_ctx_allowed_tools() -> set[str]:
    """The ``lean-ctx`` row's tools, read from ``REQUIREMENTS`` at call time, less the
    CR-MDB-121 §S1 wrapping tools the ask-set holds."""
    return set(_requirements.requirement("lean-ctx")["tools"]) - set(SHELL_WRAPPING_TOOLS)


def expected_allow_tools() -> set[str]:
    """The §S3 allow-set, with the dispatch, lean-ctx and sandesh-pi names read
    from ``REQUIREMENTS`` at call time (never restated), minus the ask-set."""
    tools = set(_requirements.requirement("dispatch")["tools"])
    # MIGRATED at CR-MDB-121 (§S1): ctx_call, lean_ctx and ctx_execute join the ask-set (R5).
    tools |= lean_ctx_allowed_tools()
    # MIGRATED at CR-MDB-077 (§S2): the sandesh-pi row's tools join the allow-set,
    # less the ask-set (sandesh_archive, sandesh_unarchive), which stays at ask.
    tools |= set(_requirements.requirement("sandesh-pi")["tools"])
    # MIGRATED at CR-MDB-089 (§S2): the process tool and the web tools join the allow-set,
    # named as the spec names them (§S1 pins the rows that carry them).
    tools |= set(PROCESS_AND_WEB_TOOLS)
    # MIGRATED at CR-MDB-095 (§S4.1): the worktree tools, the ten read-only pi-lens tools and
    # no_mistakes_output join it; the three write-capable pi-lens tools stay at ask.
    tools |= set(CR095_ALLOWED_TOOLS)
    tools -= set(SANDESH_ASK_TOOLS)
    return tools | set(BUILTIN_FILE_TOOLS) | set(FIXED_WORKFLOW_TOOLS)


def strip_line_comments(text: str) -> str:
    """Drop whole-line ``//`` comments, as the package's loader does."""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("//")
    )


def split_marker(text: str) -> tuple[str, str]:
    """``(first line, rest of the file)`` — ruling P4's marker layout."""
    first, sep, rest = text.partition("\n")
    return first, rest if sep else ""


def write_install_toml(modelb_home: Path, harnesses=("pi",), lean_ctx: str = "detected") -> None:
    """install.toml fixture the scaffold reads (mirrors test_scaffold's
    ``_write_install_toml``), its hooks_scripts_dir inside the sandbox.

    MIGRATED (CR-MDB-045 C5 FIX, finding a): records lean-ctx as
    ``detected`` in ``[capabilities]`` -- the policy these tests pin is the
    lean-ctx form, which ``init`` renders only when the installation recorded
    lean-ctx present (CR-MDB-045 \u00a7S8); the built-in form is pinned by
    tests.test_project_tools_setup.

    MIGRATED (CR-MDB-062 C4 RED, §S8): deploys every hook script into the store
    (``deploy_hook_scripts``), so init's script check finds each one it wires.

    CR-MDB-077 §S2: ``lean_ctx`` is the recorded lean-ctx verdict, ``detected``
    unless a test pins the lean-ctx-absent render."""
    hooks_scripts_dir = deploy_hook_scripts(modelb_home / ".agents" / "hooks" / "scripts")
    harnesses_toml = ", ".join(f'"{h}"' for h in harnesses)
    modelb_home.mkdir(parents=True, exist_ok=True)
    (modelb_home / "install.toml").write_text(
        "[install]\n"
        'version = "0.1.0"\n'
        f"harnesses = [{harnesses_toml}]\n"
        'asset_root = "/tmp/does-not-matter-for-this-test"\n'
        f'hooks_scripts_dir = "{hooks_scripts_dir}"\n'
        f"\n[deps]\nuv = \"present\"\n\n[capabilities]\n\"lean-ctx\" = \"{lean_ctx}\"\n\n[files]\n",
        encoding="utf-8",
    )


_INIT_FLAGS = (
    "--name", "X", "--token", "xproj", "--acronym", "XP",
    "--mode", "solo", "--repo-shape", "standalone",
    "--stacks", "python", "--owner", "tester",
)


class _InitSandbox(unittest.TestCase):
    """Per-test sandbox: HOME, PI_CODING_AGENT_DIR, MODELB_HOME, targets."""

    harnesses = ("pi",)
    #: The recorded lean-ctx verdict (CR-MDB-077 §S2 adds the ``absent`` render).
    lean_ctx = "detected"

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr037-policy-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = make_home(self.root / "home", crucible_manifest=False)
        self.agent_dir = make_provisioned_agent_dir(self.root / "agent")
        self.modelb_home = self.root / "modelb-home"
        write_install_toml(self.modelb_home, harnesses=self.harnesses, lean_ctx=self.lean_ctx)
        self.work = self.root / "work"
        self.work.mkdir()

    def env(self) -> dict:
        env = dict(os.environ)
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing_pp if existing_pp else "")
        env["HOME"] = str(self.home)
        env[AGENT_DIR_ENV] = str(self.agent_dir)
        return env

    def new_target(self, name: str) -> Path:
        target = self.work / name
        target.mkdir(parents=True)
        return target

    def run_init(self, target: Path, *, force_managed=False, dry_run=False):
        pre = ["--yes"] + (["--force-managed"] if force_managed else [])
        post = ["--no-commit"] + (["--dry-run"] if dry_run else [])
        return subprocess.run(
            [sys.executable, "-m", "modelb_axi", *pre, "init", *_INIT_FLAGS,
             "--target", str(target), "--modelb-home", str(self.modelb_home), *post],
            capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL, env=self.env(),
        )

    def assert_ok(self, result):
        self.assertEqual(
            result.returncode, 0,
            f"precondition: init must succeed; stdout={result.stdout!r} "
            f"stderr={result.stderr!r}",
        )

    def policy_for(self, target: Path) -> str:
        """``render_policy(target, ...)`` under the init subprocess's ``HOME``, for the recorded
        lean-ctx verdict. MIGRATED at CR-MDB-094 (§S5): the policy names the root it is written
        under, so each target is compared with its own render."""
        from modelb_axi import permission_policy
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            return permission_policy.render_policy(
                target, lean_ctx=self.lean_ctx in ("detected", "installed"))

    def render(self, name="render") -> tuple[str, dict]:
        """A fresh init into an empty target: (policy text, envelope)."""
        target = self.new_target(name)
        result = self.run_init(target)
        self.assert_ok(result)
        policy = target / POLICY_REL
        self.assertTrue(
            policy.is_file(),
            f"§S3: init with Pi among the harnesses must write {POLICY_REL}; "
            f"stderr={result.stderr!r}",
        )
        return policy.read_text(encoding="utf-8"), decode_axi(result.stdout)


def _parsed_policy(test: unittest.TestCase, text: str) -> dict:
    try:
        data = json.loads(strip_line_comments(text))
    except json.JSONDecodeError as exc:
        test.fail(f"§S3: the policy must parse as JSON after `//` comments are "
                  f"stripped; {exc}; text={text!r}")
    test.assertIsInstance(data, dict, f"§S3: top level must be an object; {text!r}")
    test.assertIsInstance(data.get("permission"), dict,
                          f"§S3: the policy must carry a `permission` object; {text!r}")
    return data


# ---------------------------------------------------------------------------
# §S3 AC1 — written with Pi, not without
# ---------------------------------------------------------------------------

class PermissionPolicyEmissionTest(_InitSandbox):
    """§S3 AC1 — ``init`` with Pi among the harnesses writes the policy (and
    lists it in the envelope's ``emitted``). The "without Pi" half is retired
    by CR-MDB-031 §S1: the roster is Pi alone, so no init runs without Pi."""

    def test_init_with_pi_writes_the_policy_and_without_pi_writes_none(self):
        text, axi = self.render("with-pi")
        self.assertTrue(text.strip(), "§S3: the policy file must not be empty")
        self.assertIn(
            POLICY_REL, axi.get("emitted") or [],
            f"§S3 / CR-MDB-033 §S4: the written policy must be listed in the "
            f"envelope's `emitted`; got axi={axi!r}",
        )


# ---------------------------------------------------------------------------
# §S3 AC2 — the rendered file's contents
# ---------------------------------------------------------------------------

class PermissionPolicyContentTest(_InitSandbox):
    """§S3 AC2 — one real render, inspected: comment-stripped JSON, leading
    ``//`` ownership marker (P4), schema-declared top-level keys only,
    ``"*": "ask"``, no ``"*": "allow"``, exactly the §S3 tool allows, and
    the external-directory rules."""

    def setUp(self):
        super().setUp()
        self.text, _ = self.render()
        self.data = _parsed_policy(self, self.text)
        self.permission = self.data["permission"]

    def test_policy_carries_the_ownership_marker_as_its_leading_comment(self):
        first, rest = split_marker(self.text)
        self.assertTrue(
            first.startswith("//"),
            f"§S3/P4: the ownership marker is the FIRST line, a `//` comment; "
            f"got first line {first!r}",
        )
        self.assertIn("modelb-axi", first, f"P4: the marker names modelb-axi; {first!r}")
        match = _SHA256_TAIL.search(first)
        if match is None:
            self.fail(f"P4: the marker ends with a sha256 hex; {first!r}")
        self.assertEqual(
            match.group(1), sha256_text(rest),
            "P4 / CR-MDB-025 §S6: the marker's digest is the sha256 of the "
            "file minus the marker line",
        )
        # NEGATIVE — the marker is a comment, never a key (a marker key would
        # make the file invalid and clamp the project to `ask`).
        self.assertFalse(
            any("modelb" in key.lower() for key in self.data),
            f"§S3: no marker KEY in the JSON; keys={sorted(self.data)!r}",
        )

    def test_policy_has_only_schema_declared_top_level_keys(self):
        unknown = sorted(set(self.data) - SCHEMA_TOP_LEVEL_KEYS)
        self.assertEqual(
            unknown, [],
            f"§S3: only top-level keys the package's schema declares; got extra "
            f"keys {unknown!r} in {sorted(self.data)!r}",
        )

    def test_policy_fallback_is_ask_and_no_star_rule_allows(self):
        self.assertEqual(
            self.permission.get("*"), "ask",
            f"§S3: `\"*\": \"ask\"` is the explicit fallback; got "
            f"{self.permission.get('*')!r}",
        )
        allowing_stars = [
            surface for surface, rule in self.permission.items()
            if isinstance(rule, dict) and rule.get("*") == "allow"
        ]
        self.assertEqual(
            allowing_stars, [],
            f"§S3: no `\"*\": \"allow\"` anywhere in the policy; found under "
            f"{allowing_stars!r}",
        )

    def test_policy_allows_exactly_the_workflow_tools_and_skill(self):
        # MIGRATED at CR-MDB-105 (Test shape, PRD D6 2026-12-06): a presence check, never the
        # exact key set — the "nothing beyond" half is retired, so a newly allowed tool (§S1) does
        # not break it. The ask-set's absence is pinned by name in SolPiAndPiBuiltinToolsPolicyTest,
        # and bash's below.
        allowed = {
            surface for surface, rule in self.permission.items()
            if rule == "allow" and surface != "skill"
        }
        expected = expected_allow_tools()
        self.assertEqual(
            sorted(expected - allowed), [],
            "§S3: every §S3 tool (REQUIREMENTS dispatch + lean-ctx tools, the "
            "built-in file tools, todo, ask_user_question, notify_parent, "
            "ask_parent) is allowed by exact name",
        )
        self.assertEqual(self.permission.get("skill"), "allow", "§S3: `skill: allow`")
        # MIGRATED at CR-MDB-121 (§S1): the lean-ctx rendering allows `bash` (R3); the shell gate
        # (`shellTools`) makes the `bash` rules decide ctx_shell's commands.
        self.assertEqual(
            self.permission.get("bash"), "allow",
            "CR-MDB-121 §S1: the lean-ctx rendering allows bash",
        )

    def test_policy_external_directory_rules(self):
        reads = self.permission.get("external_directory_read")
        self.assertIsInstance(reads, dict, f"§S3: external_directory_read map; got {reads!r}")
        self.assertEqual(reads.get("*"), "ask", f"§S3: reads else `ask`; got {reads!r}")
        for pattern in REQUIRED_EXTERNAL_READS:
            with self.subTest(pattern=pattern):
                self.assertEqual(
                    reads.get(pattern), "allow",
                    f"§S3: external_directory_read allows {pattern!r}; got {reads!r}",
                )
        overbroad = sorted(
            p for p, action in reads.items()
            if action == "allow" and p in OVERBROAD_PATTERNS
        )
        self.assertEqual(overbroad, [], f"§S3: no over-broad read allowance; {reads!r}")

        writes = self.permission.get("external_directory_write")
        self.assertEqual(
            writes, {"*": "ask", "/tmp/*": "allow"},  # noqa: S108 -- the spec's pattern
            "§S3: external_directory_write allows /tmp/* only, else ask — no "
            "write allowance outside /tmp",
        )
        # NEGATIVE — the sugar keys must not widen either direction.
        for sugar in ("external_directory", "path", "path_write"):
            with self.subTest(sugar=sugar):
                self.assertNotEqual(self.permission.get(sugar), "allow")


# ---------------------------------------------------------------------------
# CR-MDB-077 §S2 — the Sandesh tools are allowed, except archive and unarchive
# ---------------------------------------------------------------------------

def _allowed_tools(permission: dict) -> set[str]:
    """The names the policy allows by exact name, ``skill`` aside."""
    return {s for s, r in permission.items() if r == "allow" and s != "skill"}


def _sandesh_names(permission: dict) -> list[str]:
    """Every ``sandesh_*`` key the ``permission`` map names, sorted."""
    return sorted(key for key in permission if key.startswith("sandesh_"))


class SandeshToolsPolicyTest(_InitSandbox):
    """CR-MDB-077 §S2 — the policy ``init`` renders for Pi (lean-ctx
    recorded ``detected``) allows the fourteen Sandesh tools by exact name and
    leaves ``sandesh_archive`` and ``sandesh_unarchive`` out of its
    ``permission`` map, so both resolve to ``"*": "ask"``."""

    def setUp(self):
        super().setUp()
        self.text, _ = self.render()
        self.permission = _parsed_policy(self, self.text)["permission"]

    def test_the_fourteen_sandesh_tools_are_allowed_by_exact_name(self):
        self.assertEqual(len(SANDESH_ALLOWED_TOOLS), 14, "precondition: sixteen less two")
        for tool in SANDESH_ALLOWED_TOOLS:
            with self.subTest(tool=tool):
                self.assertEqual(
                    self.permission.get(tool), "allow",
                    f"CR-MDB-077 §S2: {tool!r} is allowed by exact name; got "
                    f"{self.permission.get(tool)!r}",
                )

    def test_archive_and_unarchive_are_absent_from_the_permission_map_so_they_ask(self):
        self.assertEqual(
            _sandesh_names(self.permission), sorted(SANDESH_ALLOWED_TOOLS),
            "CR-MDB-077 §S2: the map names exactly the fourteen allowed Sandesh tools "
            "— the ask-set's two are absent from it",
        )
        for tool in SANDESH_ASK_TOOLS:
            with self.subTest(tool=tool):
                self.assertNotIn(
                    tool, self.permission,
                    f"CR-MDB-077 §S2: {tool!r} is not in the permission map, so it "
                    "resolves to the `*` fallback",
                )
        self.assertEqual(self.permission.get("*"), "ask", "the fallback both resolve to")


class SandeshToolsPolicyWithoutLeanCtxTest(_InitSandbox):
    """CR-MDB-077 §S2 — with lean-ctx recorded ``absent`` the policy still
    allows the fourteen Sandesh tools, alongside Pi's built-in ``bash``, names
    no lean-ctx tool, and leaves the ask-set out."""

    lean_ctx = "absent"

    def setUp(self):
        super().setUp()
        self.text, _ = self.render("no-lean-ctx")
        self.permission = _parsed_policy(self, self.text)["permission"]

    def test_the_sandesh_tools_are_allowed_alongside_bash(self):
        self.assertEqual(self.permission.get("bash"), "allow",
                         "CR-MDB-045 §S8 precondition: lean-ctx absent allows bash")
        for tool in SANDESH_ALLOWED_TOOLS:
            with self.subTest(tool=tool):
                self.assertEqual(
                    self.permission.get(tool), "allow",
                    f"CR-MDB-077 §S2: {tool!r} is allowed with lean-ctx absent; got "
                    f"{self.permission.get(tool)!r}",
                )

    def test_the_allow_set_is_the_lean_ctx_absent_set_with_the_fourteen(self):
        expected = (
            set(BUILTIN_FILE_TOOLS) | set(FIXED_WORKFLOW_TOOLS)
            | set(_requirements.requirement("dispatch")["tools"])
            | set(SANDESH_ALLOWED_TOOLS) | {"bash"}
            # MIGRATED at CR-MDB-089 (§S2): the process tool and the web tools, lean-ctx or not.
            | set(PROCESS_AND_WEB_TOOLS)
            # MIGRATED at CR-MDB-095 (§S4.1): the worktree tools, the ten read-only pi-lens tools and
            # no_mistakes_output.
            | set(CR095_ALLOWED_TOOLS)
        )
        # MIGRATED at CR-MDB-105 (Test shape, PRD D6 2026-12-06): a presence check, never the
        # exact key set; the ask-set and the lean-ctx names stay pinned absent below.
        self.assertEqual(
            sorted(expected - _allowed_tools(self.permission)), [],
            "CR-MDB-077 §S2: the file tools, the fixed workflow tools, the dispatch "
            "tools, the fourteen Sandesh tools and bash are each allowed",
        )
        self.assertEqual(_sandesh_names(self.permission), sorted(SANDESH_ALLOWED_TOOLS),
                         "CR-MDB-077 §S2: the ask-set stays out with lean-ctx absent too")
        self.assertEqual(
            [key for key in self.permission if key.startswith("ctx_") or key == "lean_ctx"],
            [], "CR-MDB-045 §S8: no lean-ctx tool with lean-ctx absent",
        )


# ---------------------------------------------------------------------------
# §S3 — the installed harness's own code (VERIFY finding 5)
# ---------------------------------------------------------------------------

class HarnessCodeReadsTest(unittest.TestCase):
    """§S3: ``external_directory_read`` allows ``~/.bun/install/*`` exactly
    when the ``pi`` on PATH is a bun-installed Pi — its resolved path lies
    under ``$HOME/.bun/install``. In-process ``render_policy`` with ``HOME``
    and ``PATH`` pinned to a sandbox; a ``pi`` stand-in shaped like bun's
    global install (``~/.bun/bin/pi`` -> ``~/.bun/install/global/...``)."""

    BUN_READ = "~/.bun/install/*"

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr037-bunread-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = self.root / "home"
        self.home.mkdir()

    @staticmethod
    def _exe(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def _reads(self, path_dir: Path) -> dict:
        from modelb_axi import permission_policy
        # MIGRATED at CR-MDB-094 (§S5): the render takes the project root.
        with mock.patch.dict(os.environ, {"HOME": str(self.home), "PATH": str(path_dir)}):
            text = permission_policy.render_policy(self.root / "proj")
        return _parsed_policy(self, text)["permission"]["external_directory_read"]

    def test_bun_installed_pi_allows_reading_bun_install(self):
        cli = self._exe(self.home / ".bun" / "install" / "global" / "node_modules"
                        / "pi-coding-agent" / "dist" / "cli.js")
        bin_dir = self.home / ".bun" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "pi").symlink_to(cli)
        reads = self._reads(bin_dir)
        self.assertEqual(reads.get(self.BUN_READ), "allow",
                         f"§S3: a bun-installed Pi's own code is readable; reads={reads!r}")

    def test_pi_resolving_elsewhere_adds_no_bun_read(self):
        bin_dir = self.root / "elsewhere" / "bin"
        self._exe(bin_dir / "pi")
        (self.home / ".bun" / "install").mkdir(parents=True)
        reads = self._reads(bin_dir)
        self.assertNotIn(self.BUN_READ, reads,
                         f"§S3: no bun read for a Pi installed elsewhere; reads={reads!r}")

    def test_no_pi_on_path_adds_no_bun_read(self):
        empty = self.root / "empty-bin"
        empty.mkdir()
        reads = self._reads(empty)
        self.assertNotIn(self.BUN_READ, reads, f"reads={reads!r}")


# ---------------------------------------------------------------------------
# §S3 AC2 — the dispatch / lean-ctx names are READ from REQUIREMENTS
# ---------------------------------------------------------------------------

class PermissionPolicyReadsRequirementsDataTest(unittest.TestCase):
    """§S3 AC2 — mutating the ``dispatch`` and ``lean-ctx`` rows' ``tools``
    in-process changes the rendered allow-set, and the replaced names
    disappear. In-process ``scaffold.run_init`` (the only way to alter the
    data mid-run); rows are patched IN PLACE so the patch lands whatever
    import style the scaffold uses. CR-MDB-077 §S2 adds the ``sandesh-pi`` row,
    and the ask-set no row's names can bring into the allow-set."""

    _DISPATCH_SENTINEL = ("sentinel_dispatch_tool_037",)
    _LEAN_CTX_SENTINEL = ("sentinel_lean_ctx_tool_037", "ctx_sentinel_second_037")

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr037-policy-data-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = make_home(self.root / "home", crucible_manifest=False)
        self.agent_dir = make_provisioned_agent_dir(self.root / "agent")
        self.modelb_home = self.root / "modelb-home"
        write_install_toml(self.modelb_home, harnesses=("pi",))
        self.target = self.root / "target"
        self.target.mkdir()

    def _init_with(self, rows: dict[str, tuple[str, ...]]) -> dict:
        """In-process ``init`` into ``self.target`` with each named row's
        ``tools`` replaced IN PLACE; returns the rendered ``permission`` map."""
        from modelb_axi import scaffold

        args = argparse.Namespace(
            name="X", token="xproj", acronym="XP", mode="solo",  # noqa: S106 -- project token
            repo_shape="standalone", stacks="python", owner="tester",
            target=str(self.target), dry_run=False, no_commit=True,
            register=False, harnesses=None, force_managed=False,
        )
        with contextlib.ExitStack() as stack:
            for requirement_id, tools in rows.items():
                stack.enter_context(mock.patch.dict(
                    _requirements.requirement(requirement_id), {"tools": tools}))
            stack.enter_context(mock.patch.dict(
                os.environ, {"HOME": str(self.home), AGENT_DIR_ENV: str(self.agent_dir)}))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            err = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            exit_code = scaffold.run_init(args, self.modelb_home)
        self.assertEqual(exit_code, 0, f"precondition: init must succeed; {err.getvalue()!r}")
        policy = self.target / POLICY_REL
        self.assertTrue(policy.is_file(), f"§S3: {POLICY_REL} must be written")
        return _parsed_policy(self, policy.read_text(encoding="utf-8"))["permission"]

    @staticmethod
    def _allowed(permission: dict) -> set[str]:
        return {s for s, r in permission.items() if r == "allow" and s != "skill"}

    def test_allow_set_follows_the_requirements_rows_not_a_copy(self):
        original = (
            set(_requirements.requirement("dispatch")["tools"])
            | set(_requirements.requirement("lean-ctx")["tools"])
        )
        permission = self._init_with({
            "dispatch": self._DISPATCH_SENTINEL, "lean-ctx": self._LEAN_CTX_SENTINEL,
        })
        allowed = self._allowed(permission)
        # MIGRATED at CR-MDB-077 (§S2): the unpatched sandesh-pi row's tools are allowed
        # too, less the ask-set — the fourteen names CR-MDB-077's Context lists.
        expected = (
            set(self._DISPATCH_SENTINEL) | set(self._LEAN_CTX_SENTINEL)
            | set(BUILTIN_FILE_TOOLS) | set(FIXED_WORKFLOW_TOOLS)
            | set(SANDESH_ALLOWED_TOOLS)
            # MIGRATED at CR-MDB-089 (§S2): the unpatched processes and web-search rows' tools.
            | set(PROCESS_AND_WEB_TOOLS)
            # MIGRATED at CR-MDB-095 (§S4.1): the worktree tools, the ten read-only pi-lens tools and
            # no_mistakes_output.
            | set(CR095_ALLOWED_TOOLS)
        )
        # MIGRATED at CR-MDB-105 (§S1, PRD D6 2026-12-06): a presence check, never the exact set,
        # so a newly allowed fixed tool does not break it; the replaced names' absence is below.
        self.assertEqual(
            sorted(expected - allowed), [],
            "§S3: the dispatch and lean-ctx allows are derived from REQUIREMENTS "
            "at render time, never restated",
        )
        leaked = sorted((original - set(BUILTIN_FILE_TOOLS)) & set(permission))
        self.assertEqual(leaked, [], f"§S3: replaced tool names must be gone; found {leaked!r}")

    def test_sandesh_pi_sentinels_replace_its_allows_and_an_archive_sentinel_is_left_out(self):
        """CR-MDB-077 §S2, data-derived: replacing the ``sandesh-pi`` row's
        ``tools`` with sentinels changes the allow-set to match, the replaced
        names disappear, and a ``sandesh_archive`` among the sentinels is left
        out — the ask-set wins whichever row supplies the name."""
        sentinels = ("sentinel_sandesh_tool_077", "sentinel_sandesh_second_077",
                     "sandesh_archive")
        permission = self._init_with({"sandesh-pi": sentinels})
        expected = (
            set(_requirements.requirement("dispatch")["tools"])
            # MIGRATED at CR-MDB-121 (§S1): less the wrapping tools the ask-set holds.
            | lean_ctx_allowed_tools()
            | set(BUILTIN_FILE_TOOLS) | set(FIXED_WORKFLOW_TOOLS)
            | {"sentinel_sandesh_tool_077", "sentinel_sandesh_second_077"}
            # MIGRATED at CR-MDB-089 (§S2): the unpatched processes and web-search rows' tools.
            | set(PROCESS_AND_WEB_TOOLS)
            # MIGRATED at CR-MDB-095 (§S4.1): the worktree tools, the ten read-only pi-lens tools and
            # no_mistakes_output.
            | set(CR095_ALLOWED_TOOLS)
        )
        # MIGRATED at CR-MDB-105 (§S1, PRD D6 2026-12-06): a presence check, never the exact set;
        # the archive sentinel's and the replaced names' absence is pinned below.
        self.assertEqual(
            sorted(expected - self._allowed(permission)), [],
            "CR-MDB-077 §S2: the sandesh-pi allows are read from REQUIREMENTS at render "
            "time, less the ask-set",
        )
        self.assertNotIn("sandesh_archive", permission,
                         "CR-MDB-077 §S2: an ask-set name from the sandesh-pi row is left out")
        leaked = sorted(set(SANDESH_PI_TOOLS) & set(permission))
        self.assertEqual(leaked, [], f"CR-MDB-077 §S2: replaced names must be gone; {leaked!r}")

    def test_an_archive_sentinel_in_the_dispatch_row_is_left_out(self):
        """CR-MDB-077 §S2, data-derived: a ``sandesh_archive`` among the
        ``dispatch`` row's sentinels is left out too — the ask-set applies to
        every row's names, not only the sandesh-pi row's."""
        permission = self._init_with({
            "dispatch": ("sentinel_dispatch_tool_077", "sandesh_archive"),
            "sandesh-pi": ("sentinel_sandesh_tool_077",),
        })
        self.assertNotIn(
            "sandesh_archive", permission,
            "CR-MDB-077 §S2: an ask-set name from the dispatch row is left out, so it "
            f"resolves to the ask fallback; got {permission.get('sandesh_archive')!r}",
        )
        expected = (
            {"sentinel_dispatch_tool_077", "sentinel_sandesh_tool_077"}
            # MIGRATED at CR-MDB-121 (§S1): less the wrapping tools the ask-set holds.
            | lean_ctx_allowed_tools()
            | set(BUILTIN_FILE_TOOLS) | set(FIXED_WORKFLOW_TOOLS)
            # MIGRATED at CR-MDB-089 (§S2): the unpatched processes and web-search rows' tools.
            | set(PROCESS_AND_WEB_TOOLS)
            # MIGRATED at CR-MDB-095 (§S4.1): the worktree tools, the ten read-only pi-lens tools and
            # no_mistakes_output.
            | set(CR095_ALLOWED_TOOLS)
        )
        # MIGRATED at CR-MDB-105 (§S1, PRD D6 2026-12-06): a presence check, never the exact set;
        # the archive sentinel's absence is pinned above.
        self.assertEqual(
            sorted(expected - self._allowed(permission)), [],
            "CR-MDB-077 §S2: the dispatch sentinel stays allowed beside the sandesh-pi one",
        )
        self.assertEqual(permission.get("*"), "ask", "the fallback the ask-set resolves to")


    def test_processes_and_web_search_sentinels_replace_their_allows(self):
        """CR-MDB-089 §S2, data-derived: replacing either row's ``tools`` with sentinel names
        changes the rendered allow-set to match, and the replaced names disappear."""
        declared = [r["id"] for r in _requirements.REQUIREMENTS]
        self.assertTrue({"processes", "web-search"} <= set(declared),
                        f"CR-MDB-089 §S1: both rows are declared; ids={declared!r}")
        # MIGRATED at CR-MDB-095 (§S4.1): the declared rows include code-intelligence.
        self.assertIn("code-intelligence", declared, f"CR-MDB-095 §S1.2; ids={declared!r}")
        cases = {
            "processes": ({"processes": ("sentinel_process_tool_089",)},
                          {"sentinel_process_tool_089", "web_fetch", "web_search"}, {"process"}),
            "web-search": ({"web-search": ("sentinel_web_tool_089", "sentinel_web_second_089")},
                           {"process", "sentinel_web_tool_089", "sentinel_web_second_089"},
                           {"web_fetch", "web_search"}),
        }
        for label, (rows, expected_new, replaced) in cases.items():
            with self.subTest(row=label):
                shutil.rmtree(self.target, ignore_errors=True)
                self.target.mkdir()
                permission = self._init_with(rows)
                expected = (
                    set(_requirements.requirement("dispatch")["tools"])
                    # MIGRATED at CR-MDB-121 (§S1): less the wrapping tools the ask-set holds.
                    | lean_ctx_allowed_tools()
                    | set(BUILTIN_FILE_TOOLS) | set(FIXED_WORKFLOW_TOOLS)
                    | set(SANDESH_ALLOWED_TOOLS) | expected_new
                    # MIGRATED at CR-MDB-095 (§S4.1): the worktree tools, the ten read-only pi-lens tools and
                    # no_mistakes_output.
                    | set(CR095_ALLOWED_TOOLS)
                )
                # MIGRATED at CR-MDB-105 (§S1, PRD D6 2026-12-06): a presence check, never the
                # exact set; the replaced names' absence is pinned below.
                self.assertEqual(
                    sorted(expected - self._allowed(permission)), [],
                    f"CR-MDB-089 §S2: the {label} allows are read from REQUIREMENTS at render time")
                self.assertEqual(sorted(replaced & set(permission)), [],
                                 "CR-MDB-089 §S2: the replaced names are gone")


class ProcessAndWebToolsPolicyTest(_InitSandbox):
    """CR-MDB-089 §S2, the rendered policy: a project ``init`` renders for Pi allows
    ``process``, ``web_fetch`` and ``web_search`` by exact name, with lean-ctx present, beside
    ``bash`` (CR-MDB-121 §S1), and the ask-set is unchanged."""

    def setUp(self):
        super().setUp()
        self.permission = _parsed_policy(self, self.render()[0])["permission"]

    def test_the_process_and_web_tools_are_allowed_by_exact_name(self):
        self.assertEqual({t: self.permission.get(t) for t in PROCESS_AND_WEB_TOOLS},
                         dict.fromkeys(PROCESS_AND_WEB_TOOLS, "allow"),
                         "CR-MDB-089 §S2: the three tools are allowed with lean-ctx present")
        # MIGRATED at CR-MDB-121 (§S1): the lean-ctx rendering allows bash (R3).
        self.assertEqual(self.permission.get("bash"), "allow",
                         "CR-MDB-121 §S1: bash is allowed while lean-ctx is present")
        for tool in SANDESH_ASK_TOOLS:
            with self.subTest(ask=tool):
                self.assertNotIn(tool, self.permission, "the ask-set is unchanged")
        self.assertEqual(self.permission.get("*"), "ask")


class ProcessAndWebToolsPolicyWithoutLeanCtxTest(_InitSandbox):
    """CR-MDB-089 §S2, the rendered policy with lean-ctx recorded ``absent``: the three tools
    are allowed beside ``bash``, as today's lean-ctx-absent render allows ``bash``."""

    lean_ctx = "absent"

    def setUp(self):
        super().setUp()
        self.permission = _parsed_policy(self, self.render("no-lean-ctx")[0])["permission"]

    def test_the_process_and_web_tools_are_allowed_alongside_bash(self):
        self.assertEqual({t: self.permission.get(t) for t in PROCESS_AND_WEB_TOOLS},
                         dict.fromkeys(PROCESS_AND_WEB_TOOLS, "allow"),
                         "CR-MDB-089 §S2: the three tools are allowed with lean-ctx absent")
        self.assertEqual(self.permission.get("bash"), "allow", "lean-ctx absent allows bash")


# ---------------------------------------------------------------------------
# CR-MDB-095 §S1 (AC1, AC7) — every workflow tool, and only pi-lens's read-only ones
# ---------------------------------------------------------------------------

class WorkflowToolsAllowSetTest(unittest.TestCase):
    """CR-MDB-095 §S1.1/§S1.3/§S1.5 (AC1), on ``permission_policy.workflow_tools`` and
    ``ASK_TOOLS`` directly: the worktree tools, the ten read-only pi-lens tools and
    ``no_mistakes_output`` are in the allow-set; the three write-capable pi-lens tools and the
    two Sandesh archive tools are not, and are the ask-set; ``bash`` is absent with lean-ctx."""

    def setUp(self):
        from modelb_axi import permission_policy
        self.policy = permission_policy
        self.tools = permission_policy.workflow_tools()

    def test_the_worktree_and_read_only_pi_lens_tools_are_allowed(self):
        for tool in (*WORKTREE_TOOLS, *PI_LENS_ALLOWED_TOOLS):
            with self.subTest(tool=tool):
                self.assertIn(tool, self.tools)
        self.assertEqual(len(PI_LENS_ALLOWED_TOOLS), 10, "precondition: thirteen less three")

    def test_no_mistakes_output_is_allowed(self):
        self.assertIn(NO_MISTAKES_OUTPUT_TOOL, self.tools, "§S1.5")

    def test_the_ask_set_is_the_two_archive_and_three_write_capable_tools(self):
        # MIGRATED at CR-MDB-121 (§S1): ctx_call, lean_ctx and ctx_execute join the ask-set (R5).
        self.assertEqual(sorted(self.policy.ASK_TOOLS),
                         sorted((*SANDESH_ASK_TOOLS, *PI_LENS_ASK_TOOLS, *SHELL_WRAPPING_TOOLS)),
                         "CR-MDB-095 §S1.3, CR-MDB-121 §S1")

    def test_the_pi_lens_names_in_the_allow_set_are_exactly_the_ten(self):
        """NEGATIVE / bound: of the 13 pi-lens names, exactly the ten read-only ones — none of
        ``ast_grep_replace``, ``lsp_navigation``, ``lens_diagnostic_mark`` — and neither archive
        tool nor ``bash`` (lean-ctx present)."""
        self.assertEqual(sorted(set(self.tools) & set(PI_LENS_TOOLS)), sorted(PI_LENS_ALLOWED_TOOLS))
        self.assertEqual(sorted(set(self.tools) & {*SANDESH_ASK_TOOLS, "bash"}), [])

    def test_lean_ctx_absent_keeps_the_new_names_and_adds_bash(self):
        tools = self.policy.workflow_tools(lean_ctx=False)
        self.assertEqual(sorted(set(CR095_ALLOWED_TOOLS) - set(tools)), [],
                         "§S1: the new names are allowed whether lean-ctx is present or not")
        self.assertIn("bash", tools)
        self.assertEqual(sorted(set(tools) & set(PI_LENS_ASK_TOOLS)), [])


class WorkflowToolsRenderedPolicyTest(_InitSandbox):
    """CR-MDB-095 §S1.4 (AC1, AC7's policy half): the policy ``init`` renders for Pi maps the
    two worktree tools, the ten read-only pi-lens tools and ``no_mistakes_output`` to
    ``allow``, and maps each of the three write-capable pi-lens tools to nothing, so they
    resolve to ``"*": "ask"``; ``bash`` is allowed (CR-MDB-121 §S1)."""

    def setUp(self):
        super().setUp()
        self.permission = _parsed_policy(self, self.render()[0])["permission"]

    def test_the_new_workflow_tools_are_allowed_by_exact_name(self):
        self.assertEqual({t: self.permission.get(t) for t in CR095_ALLOWED_TOOLS},
                         dict.fromkeys(CR095_ALLOWED_TOOLS, "allow"))

    def test_the_map_names_only_the_read_only_pi_lens_tools_so_the_other_three_ask(self):
        self.assertEqual(sorted(k for k in self.permission if k in PI_LENS_TOOLS),
                         sorted(PI_LENS_ALLOWED_TOOLS),
                         "the three write-capable tools are absent from the map")
        for tool in PI_LENS_ASK_TOOLS:
            with self.subTest(tool=tool):
                self.assertNotIn(tool, self.permission)
        self.assertEqual(self.permission.get("*"), "ask")
        # MIGRATED at CR-MDB-121 (§S1): the lean-ctx rendering allows bash (R3).
        self.assertEqual(self.permission.get("bash"), "allow")


# ---------------------------------------------------------------------------
# CR-MDB-105 §S1 (AC1, AC2) — SoL-Pi's tools, codemode and Pi's own MCP tools
# ---------------------------------------------------------------------------

#: CR-MDB-105 §S1.1 — SoL-Pi's two tools, a fixed tuple until a ``sol-pi`` row supplies them.
SOL_PI_TOOLS = ("update_plan", "obs_recall")
#: CR-MDB-105 §S1.2 — Pi's built-in codemode, tool search and MCP resource tools.
PI_BUILTIN_MCP_TOOLS = (
    "codemode", "tool_search", "list_mcp_resources", "list_mcp_resource_templates",
    "read_mcp_resource",
)
#: AC1's seven names.
CR105_ALLOWED_TOOLS = (*SOL_PI_TOOLS, *PI_BUILTIN_MCP_TOOLS)
#: AC2's ask-set, as the spec names it (§S1.5).
CR105_ASK_TOOLS = (
    "sandesh_archive", "sandesh_unarchive", "ast_grep_replace", "lsp_navigation",
    "lens_diagnostic_mark",
)
#: The two renderings AC1 and AC2 name: for lean-ctx, and without it (CR-MDB-045 §S8).
RENDERINGS = (("lean-ctx", True), ("no-lean-ctx", False))


def _mcp_keys(permission: dict) -> list[str]:
    """The permission map's ``mcp`` key and every key starting ``mcp__``, sorted."""
    return sorted(key for key in permission if key == "mcp" or key.startswith("mcp__"))


class SolPiAndPiBuiltinToolsPolicyTest(unittest.TestCase):
    """CR-MDB-105 §S1 (AC1, AC2), in-process through ``permission_policy.render_policy``,
    rendered for lean-ctx and without it. ``HOME`` and ``PATH`` are pinned to an empty sandbox
    (the render reads both, through ``_harness_code_reads``). Presence and absence of the
    named keys only — never the exact key set (the spec's Test shape, PRD D6)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr105-policy-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "home").mkdir()
        (self.root / "bin").mkdir()

    def _permission(self, lean_ctx: bool) -> dict:
        from modelb_axi import permission_policy
        env = {"HOME": str(self.root / "home"), "PATH": str(self.root / "bin")}
        # MIGRATED at CR-MDB-094 (§S5): the render takes the project root.
        with mock.patch.dict(os.environ, env):
            text = permission_policy.render_policy(self.root / "proj", lean_ctx=lean_ctx)
        return _parsed_policy(self, text)["permission"]

    def test_sol_pi_tools_are_allowed_by_exact_name_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                permission = self._permission(lean_ctx)
                self.assertEqual({t: permission.get(t) for t in SOL_PI_TOOLS},
                                 dict.fromkeys(SOL_PI_TOOLS, "allow"),
                                 "AC1 (§S1.1, §S1.3): update_plan and obs_recall are allowed")

    def test_codemode_tool_search_and_mcp_resource_tools_are_allowed_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                permission = self._permission(lean_ctx)
                self.assertEqual({t: permission.get(t) for t in PI_BUILTIN_MCP_TOOLS},
                                 dict.fromkeys(PI_BUILTIN_MCP_TOOLS, "allow"),
                                 "AC1 (§S1.2, §S1.3): Pi's built-in codemode, tool_search and "
                                 "MCP resource tools are allowed")

    def test_the_seven_hold_beside_the_shell_each_rendering_allows(self):
        """§S1.3: the tuples hold whichever shell the policy is rendered for — lean-ctx's tools
        with lean-ctx present, Pi's ``bash`` without it."""
        with_ctx = self._permission(True)
        self.assertEqual(with_ctx.get("ctx_shell"), "allow", "precondition: the lean-ctx render")
        # MIGRATED at CR-MDB-121 (§S1): the lean-ctx rendering allows bash too (R3).
        self.assertEqual(with_ctx.get("bash"), "allow")
        without_ctx = self._permission(False)
        self.assertEqual(without_ctx.get("bash"), "allow", "precondition: the lean-ctx-absent render")
        self.assertNotIn("ctx_shell", without_ctx)
        for label, permission in (("lean-ctx", with_ctx), ("no-lean-ctx", without_ctx)):
            with self.subTest(rendering=label):
                self.assertEqual(sorted(t for t in CR105_ALLOWED_TOOLS
                                        if permission.get(t) != "allow"), [],
                                 "AC1 (§S1.3): all seven are allowed in this rendering")

    def test_no_mcp_key_and_no_mcp_server_key_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                permission = self._permission(lean_ctx)
                self.assertEqual(_mcp_keys(permission), [],
                                 "AC2 (§S1.4): a server's own tools stay on ask")
                self.assertEqual(permission.get("*"), "ask")

    def test_the_ask_set_stays_absent_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            for tool in CR105_ASK_TOOLS:
                with self.subTest(rendering=label, tool=tool):
                    self.assertNotIn(tool, self._permission(lean_ctx),
                                     "AC2 (§S1.5): the ask-set stays out of the map, so it asks")

    def test_mcp_key_detector_both_ways(self):
        """The AC2 detector catches a bare ``mcp`` key and an ``mcp__<server>__<tool>`` key, and
        passes ``read_mcp_resource`` (a built-in AC1 allows, not on the ``mcp`` surface)."""
        self.assertEqual(_mcp_keys({"mcp": "allow", "mcp__srv__tool": "allow",
                                    "read_mcp_resource": "allow", "*": "ask"}),
                         ["mcp", "mcp__srv__tool"])


class SolPiAndPiBuiltinToolsRenderedPolicyTest(_InitSandbox):
    """CR-MDB-105 §S1 (AC1, AC2) in the policy ``init`` renders for Pi, lean-ctx recorded
    ``detected``."""

    def setUp(self):
        super().setUp()
        self.permission = _parsed_policy(self, self.render()[0])["permission"]

    def test_the_seven_tools_are_allowed_by_exact_name(self):
        self.assertEqual({t: self.permission.get(t) for t in CR105_ALLOWED_TOOLS},
                         dict.fromkeys(CR105_ALLOWED_TOOLS, "allow"), "AC1")

    def test_no_mcp_key_and_the_ask_set_stays_absent(self):
        self.assertEqual(_mcp_keys(self.permission), [], "AC2 (§S1.4)")
        self.assertEqual(sorted(t for t in CR105_ASK_TOOLS if t in self.permission), [],
                         "AC2 (§S1.5)")


class SolPiAndPiBuiltinToolsRenderedPolicyWithoutLeanCtxTest(_InitSandbox):
    """CR-MDB-105 §S1 (AC1, AC2) in the policy ``init`` renders for Pi, lean-ctx recorded
    ``absent``: the seven are allowed beside ``bash``."""

    lean_ctx = "absent"

    def setUp(self):
        super().setUp()
        self.permission = _parsed_policy(self, self.render("no-lean-ctx")[0])["permission"]

    def test_the_seven_tools_are_allowed_alongside_bash(self):
        self.assertEqual({t: self.permission.get(t) for t in CR105_ALLOWED_TOOLS},
                         dict.fromkeys(CR105_ALLOWED_TOOLS, "allow"), "AC1 (§S1.3)")
        self.assertEqual(self.permission.get("bash"), "allow", "precondition: lean-ctx absent")

    def test_no_mcp_key_and_the_ask_set_stays_absent(self):
        self.assertEqual(_mcp_keys(self.permission), [], "AC2 (§S1.4)")
        self.assertEqual(sorted(t for t in CR105_ASK_TOOLS if t in self.permission), [],
                         "AC2 (§S1.5)")


# ---------------------------------------------------------------------------
# CR-MDB-121 §S1 (AC1) — the policy gates every allowed shell
# ---------------------------------------------------------------------------

#: AC1 — the rendered policy's top-level keys, in both renderings.
GATED_POLICY_TOP_LEVEL_KEYS = ("permission", "shellTools", "commandEffects")
#: §S1 (R5) — the gated shells and the argument each one's command is in.
SHELL_TOOLS_WITH_LEAN_CTX = {
    "ctx_shell": {"commandArgument": "command"},
    "process": {"commandArgument": "command"},
}
SHELL_TOOLS_WITHOUT_LEAN_CTX = {"process": {"commandArgument": "command"}}
#: §S1 (R2) — ``python3`` declared a reader.
COMMAND_EFFECTS = {"python3": {"effects": "read"}}


class ShellGatePolicyTest(unittest.TestCase):
    """CR-MDB-121 §S1 (AC1), in-process through ``permission_policy.render_policy``, rendered
    for lean-ctx and without it, asserted on the JSON body after the marker line: the top-level
    keys are ``permission``, ``shellTools`` and ``commandEffects``; ``shellTools`` names
    ``ctx_shell`` (lean-ctx only) and ``process``; ``commandEffects`` declares ``python3`` a
    reader; ``bash`` is allowed in both; ``ctx_call``, ``lean_ctx`` and ``ctx_execute`` are in
    ``ASK_TOOLS`` and out of ``permission``. ``HOME`` and ``PATH`` are pinned to an empty
    sandbox, as the render reads both (``_harness_code_reads``)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-shell-gate-policy-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "home").mkdir()
        (self.root / "bin").mkdir()

    def _data(self, lean_ctx: bool) -> dict:
        """The rendered JSON body for ``lean_ctx``, parsed from after the marker line."""
        from modelb_axi import permission_policy
        env = {"HOME": str(self.root / "home"), "PATH": str(self.root / "bin")}
        with mock.patch.dict(os.environ, env):
            text = permission_policy.render_policy(self.root / "proj", lean_ctx=lean_ctx)
        first, body = split_marker(text)
        self.assertTrue(first.startswith(permission_policy.MARKER_PREFIX),
                        f"precondition: the marker is the first line; {first!r}")
        data = json.loads(body)
        self.assertIsInstance(data, dict, f"the body is a JSON object; {body!r}")
        return data

    def test_the_top_level_keys_are_exactly_permission_shell_tools_and_command_effects(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                data = self._data(lean_ctx)
                self.assertEqual(sorted(data), sorted(GATED_POLICY_TOP_LEVEL_KEYS),
                                 "AC1: exactly permission, shellTools and commandEffects")

    def test_shell_tools_gate_ctx_shell_and_process_in_the_lean_ctx_rendering(self):
        self.assertEqual(self._data(True).get("shellTools"), SHELL_TOOLS_WITH_LEAN_CTX,
                         "AC1 (§S1, R5): ctx_shell and process are checked as shells, each by "
                         "its `command` argument")

    def test_shell_tools_gate_process_alone_without_lean_ctx(self):
        self.assertEqual(self._data(False).get("shellTools"), SHELL_TOOLS_WITHOUT_LEAN_CTX,
                         "AC1 (§S1, R5): without lean-ctx only process is named, never ctx_shell")

    def test_command_effects_declare_python3_a_reader_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                self.assertEqual(self._data(lean_ctx).get("commandEffects"), COMMAND_EFFECTS,
                                 "AC1 (§S1, R2): python3 is declared a reader, and nothing else")

    def test_bash_is_allowed_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                permission = self._data(lean_ctx)["permission"]
                self.assertEqual(permission.get("bash"), "allow",
                                 "AC1 (§S1, R3): permission holds `\"bash\": \"allow\"`")
                self.assertEqual(permission.get("*"), "ask", "the fallback is unchanged")

    def test_the_wrapping_tools_are_absent_from_permission_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            permission = self._data(lean_ctx)["permission"]
            for tool in SHELL_WRAPPING_TOOLS:
                with self.subTest(rendering=label, tool=tool):
                    self.assertNotIn(tool, permission,
                                     "AC1 (§S1, R5): the tool resolves to the `*` ask fallback")

    def test_the_wrapping_tools_join_ask_tools_beside_the_existing_five(self):
        from modelb_axi import permission_policy
        for tool in (*SHELL_WRAPPING_TOOLS, *SANDESH_ASK_TOOLS, *PI_LENS_ASK_TOOLS):
            with self.subTest(tool=tool):
                self.assertIn(tool, permission_policy.ASK_TOOLS, "§S1 (R5)")

    def test_every_other_allowed_name_is_unchanged(self):
        """The allow-set is today's, less the three wrapping tools, plus ``bash``: every other
        name is still allowed, and nothing beyond ``workflow_tools`` and ``bash`` is."""
        from modelb_axi import permission_policy
        cases = (
            ("lean-ctx", True, expected_allow_tools() | set(CR105_ALLOWED_TOOLS)),
            ("no-lean-ctx", False,
             (expected_allow_tools() - lean_ctx_allowed_tools()) | set(CR105_ALLOWED_TOOLS)),
        )
        for label, lean_ctx, others in cases:
            with self.subTest(rendering=label):
                permission = self._data(lean_ctx)["permission"]
                allowed = {k for k, v in permission.items() if v == "allow" and k != "skill"}
                self.assertEqual(sorted(others - allowed), [],
                                 "§S1: every name allowed before is still allowed")
                self.assertEqual(
                    sorted(allowed),
                    sorted(set(permission_policy.workflow_tools(lean_ctx=lean_ctx)) | {"bash"}),
                    "§S1: the allow-set is workflow_tools plus bash, nothing else")
                self.assertEqual(sorted(allowed & set(SHELL_WRAPPING_TOOLS)), [])

    def test_workflow_tools_with_lean_ctx_leaves_bash_to_render_policy(self):
        """§S1: ``bash`` is added in ``render_policy``, not in ``workflow_tools``, whose
        lean-ctx allow-set stays without it."""
        from modelb_axi import permission_policy
        self.assertNotIn("bash", permission_policy.workflow_tools(lean_ctx=True))
        self.assertEqual(self._data(True)["permission"].get("bash"), "allow",
                         "render_policy adds bash to the lean-ctx rendering")


class ShellGateRenderedPolicyTest(_InitSandbox):
    """CR-MDB-121 §S1 (AC1) on the wired path: the policy ``init`` writes for Pi, lean-ctx
    recorded ``detected``, carries the shell gate."""

    def test_init_writes_the_shell_gate_and_allows_bash(self):
        text, _ = self.render()
        data = _parsed_policy(self, text)
        self.assertEqual(sorted(data), sorted(GATED_POLICY_TOP_LEVEL_KEYS), "AC1")
        self.assertEqual(data.get("shellTools"), SHELL_TOOLS_WITH_LEAN_CTX, "AC1 (R5)")
        self.assertEqual(data.get("commandEffects"), COMMAND_EFFECTS, "AC1 (R2)")
        self.assertEqual(data["permission"].get("bash"), "allow", "AC1 (R3)")
        self.assertEqual(sorted(t for t in SHELL_WRAPPING_TOOLS if t in data["permission"]), [],
                         "AC1 (R5)")


class ShellGateRenderedPolicyWithoutLeanCtxTest(_InitSandbox):
    """CR-MDB-121 §S1 (AC1) on the wired path, lean-ctx recorded ``absent``: ``process`` alone
    is gated."""

    lean_ctx = "absent"

    def test_init_writes_the_process_gate_and_allows_bash(self):
        text, _ = self.render("no-lean-ctx")
        data = _parsed_policy(self, text)
        self.assertEqual(sorted(data), sorted(GATED_POLICY_TOP_LEVEL_KEYS), "AC1")
        self.assertEqual(data.get("shellTools"), SHELL_TOOLS_WITHOUT_LEAN_CTX, "AC1 (R5)")
        self.assertEqual(data.get("commandEffects"), COMMAND_EFFECTS, "AC1 (R2)")
        self.assertEqual(data["permission"].get("bash"), "allow", "AC1")


# ---------------------------------------------------------------------------
# CR-MDB-105 §S2 (AC3, AC4) — the reads outside the project
# ---------------------------------------------------------------------------

#: CR-MDB-105 §S2.1 — the folders Model B's tools read, as the spec names them.
CR105_READ_FOLDERS = (
    "~/.agents", "~/.crucible", "~/.pi/agent", "~/.pi-lens", "~/.local/share/lean-ctx/archives",
    "/tmp",
)
#: CR-MDB-105 §S2.1 — the bun-installed Pi's own folder, allowed only for a bun-installed Pi.
CR105_BUN_FOLDER = "~/.bun/install"
#: CR-MDB-105 §S2.2 — the keys that would widen the write direction.
CR105_SUGAR_KEYS = ("external_directory", "path", "path_write")


def _folder_patterns(folder: str) -> tuple[str, str]:
    """AC3's two patterns for one folder: the folder itself and ``<folder>/*``."""
    return folder, f"{folder}/*"


def _unallowed_folder_patterns(reads: dict, folders=CR105_READ_FOLDERS) -> list[str]:
    """Every AC3 pattern of ``folders`` the read map does not allow, sorted."""
    return sorted(p for folder in folders for p in _folder_patterns(folder)
                  if reads.get(p) != "allow")


def _overbroad_allowances(reads: dict) -> list[str]:
    """Every pattern the read map allows that :data:`OVERBROAD_PATTERNS` names, sorted."""
    return sorted(p for p, action in reads.items() if action == "allow" and p in OVERBROAD_PATTERNS)


class ExternalReadFoldersPolicyTest(unittest.TestCase):
    """CR-MDB-105 §S2 (AC3, AC4), in-process through ``permission_policy.render_policy``,
    rendered for lean-ctx and without it. ``HOME`` and ``PATH`` are pinned to a sandbox (the
    render reads both, through ``_harness_code_reads``), shaped as :class:`HarnessCodeReadsTest`
    shapes them. Presence and absence of the named patterns and keys only — never the exact read
    map (the spec's Test shape, PRD D6)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr105-reads-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = self.root / "home"
        self.home.mkdir()
        self.empty_bin = self.root / "empty-bin"
        self.empty_bin.mkdir()

    @staticmethod
    def _exe(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def _permission(self, lean_ctx: bool = True, path_dir: Path | None = None) -> dict:
        from modelb_axi import permission_policy
        env = {"HOME": str(self.home), "PATH": str(path_dir or self.empty_bin)}
        # MIGRATED at CR-MDB-094 (§S5): the render takes the project root.
        with mock.patch.dict(os.environ, env):
            text = permission_policy.render_policy(self.root / "proj", lean_ctx=lean_ctx)
        return _parsed_policy(self, text)["permission"]

    def _bun_installed_pi_bin(self) -> Path:
        """A ``pi`` on PATH shaped like bun's global install: ``~/.bun/bin/pi`` ->
        ``~/.bun/install/global/...``."""
        cli = self._exe(self.home / ".bun" / "install" / "global" / "node_modules"
                        / "pi-coding-agent" / "dist" / "cli.js")
        bin_dir = self.home / ".bun" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "pi").symlink_to(cli)
        return bin_dir

    def test_each_workflow_folder_and_its_contents_are_readable_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            reads = self._permission(lean_ctx)["external_directory_read"]
            for folder in CR105_READ_FOLDERS:
                for pattern in _folder_patterns(folder):
                    with self.subTest(rendering=label, pattern=pattern):
                        self.assertEqual(
                            reads.get(pattern), "allow",
                            f"AC3 (§S2.1): external_directory_read allows {pattern!r}; "
                            f"got {reads.get(pattern)!r}",
                        )

    def test_reads_fall_back_to_ask_and_allow_no_overbroad_pattern_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                reads = self._permission(lean_ctx)["external_directory_read"]
                self.assertEqual(reads.get("*"), "ask", "AC3 (§S2.1): the read fallback is ask")
                self.assertEqual(_overbroad_allowances(reads), [],
                                 "AC3 (§S2.1): no over-broad read allowance")

    def test_a_bun_installed_pi_allows_the_bun_install_folder_and_its_contents(self):
        reads = self._permission(path_dir=self._bun_installed_pi_bin())["external_directory_read"]
        for pattern in _folder_patterns(CR105_BUN_FOLDER):
            with self.subTest(pattern=pattern):
                self.assertEqual(reads.get(pattern), "allow",
                                 f"AC3 (§S2.1): a bun-installed Pi allows {pattern!r}")
        self.assertEqual(_unallowed_folder_patterns(reads), [],
                         "AC3 (§S2.1): the bun folder joins the six, never replaces them")

    def test_a_pi_resolving_elsewhere_allows_neither_bun_install_pattern(self):
        bin_dir = self.root / "elsewhere" / "bin"
        self._exe(bin_dir / "pi")
        (self.home / ".bun" / "install").mkdir(parents=True)
        reads = self._permission(path_dir=bin_dir)["external_directory_read"]
        for pattern in _folder_patterns(CR105_BUN_FOLDER):
            with self.subTest(pattern=pattern):
                self.assertNotIn(pattern, reads,
                                 "AC3 (§S2.1): no bun read for a Pi installed elsewhere")

    def test_no_pi_on_path_allows_neither_bun_install_pattern(self):
        reads = self._permission()["external_directory_read"]
        for pattern in _folder_patterns(CR105_BUN_FOLDER):
            with self.subTest(pattern=pattern):
                self.assertNotIn(pattern, reads, "AC3 (§S2.1): no bun read without a pi")

    def test_writes_ask_and_allow_only_the_contents_of_tmp_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                writes = self._permission(lean_ctx)["external_directory_write"]
                self.assertEqual(writes.get("*"), "ask", "AC4 (§S2.2): the write fallback is ask")
                self.assertEqual(sorted(p for p, a in writes.items() if a == "allow"), ["/tmp/*"],
                                 "AC4 (§S2.2): writing outside the project allows /tmp/* alone")

    def test_writes_stay_ask_and_tmp_only_for_a_bun_installed_pi(self):
        """The bun folder is a read allowance only: it never reaches the write map."""
        writes = self._permission(path_dir=self._bun_installed_pi_bin())["external_directory_write"]
        self.assertEqual(sorted(p for p, a in writes.items() if a == "allow"), ["/tmp/*"],
                         "AC4 (§S2.2)")

    def test_no_bare_external_directory_path_or_path_write_key_in_both_renderings(self):
        for label, lean_ctx in RENDERINGS:
            permission = self._permission(lean_ctx)
            for key in CR105_SUGAR_KEYS:
                with self.subTest(rendering=label, key=key):
                    self.assertNotIn(key, permission,
                                     "AC4 (§S2.2): a bare key would widen the write direction")

    def test_the_detectors_both_ways(self):
        """The AC3 detectors catch a missing bare folder, a missing ``<folder>/*`` and an
        over-broad allowance, and the over-broad set names none of the §S2.1 patterns — so a
        bare folder such as ``/tmp`` is never itself counted over-broad."""
        complete = dict.fromkeys(
            (p for folder in CR105_READ_FOLDERS for p in _folder_patterns(folder)), "allow")
        self.assertEqual(_unallowed_folder_patterns({"*": "ask", **complete}), [])
        partial = {**complete, "/tmp": "ask"}
        del partial["~/.pi-lens/*"]
        self.assertEqual(_unallowed_folder_patterns(partial), ["/tmp", "~/.pi-lens/*"])
        self.assertEqual(_overbroad_allowances({"*": "ask", "~/*": "allow", "/": "allow",
                                                **complete}), ["/", "~/*"])
        self.assertEqual(_overbroad_allowances({"*": "allow"}), ["*"])
        self.assertEqual(
            sorted(OVERBROAD_PATTERNS & {p for folder in (*CR105_READ_FOLDERS, CR105_BUN_FOLDER)
                                         for p in _folder_patterns(folder)}), [],
            "no §S2.1 pattern is itself over-broad",
        )


class ExternalReadFoldersRenderedPolicyTest(_InitSandbox):
    """CR-MDB-105 §S2 (AC3, AC4) in the policy ``init`` renders for Pi, lean-ctx recorded
    ``detected``."""

    def setUp(self):
        super().setUp()
        self.permission = _parsed_policy(self, self.render()[0])["permission"]

    def test_each_workflow_folder_and_its_contents_are_readable(self):
        reads = self.permission["external_directory_read"]
        self.assertEqual(_unallowed_folder_patterns(reads), [], "AC3 (§S2.1)")
        self.assertEqual(reads.get("*"), "ask", "AC3 (§S2.1): the read fallback is ask")
        self.assertEqual(_overbroad_allowances(reads), [], "AC3 (§S2.1)")

    def test_writes_stay_tmp_only_and_no_bare_key_widens_them(self):
        writes = self.permission["external_directory_write"]
        self.assertEqual(writes.get("*"), "ask", "AC4 (§S2.2)")
        self.assertEqual(sorted(p for p, a in writes.items() if a == "allow"), ["/tmp/*"],
                         "AC4 (§S2.2)")
        self.assertEqual(sorted(k for k in CR105_SUGAR_KEYS if k in self.permission), [],
                         "AC4 (§S2.2)")


class ExternalReadFoldersRenderedPolicyWithoutLeanCtxTest(ExternalReadFoldersRenderedPolicyTest):
    """CR-MDB-105 §S2 (AC3, AC4) in the policy ``init`` renders for Pi, lean-ctx recorded
    ``absent``."""

    lean_ctx = "absent"

    def setUp(self):
        _InitSandbox.setUp(self)
        self.permission = _parsed_policy(self, self.render("no-lean-ctx")[0])["permission"]
        self.assertEqual(self.permission.get("bash"), "allow", "precondition: lean-ctx absent")


# ---------------------------------------------------------------------------
# CR-MDB-094 §S5 (AC5) — the policy allows reads of the root's linked files
# ---------------------------------------------------------------------------

#: The paths under a root whose reads the policy allows (§S5): its ``.pi`` folder and everything
#: in it, its ``.lean-ctx.toml`` and every ``.env`` under it.
ROOT_READS_ALLOWED = (
    ".pi", ".pi/agents/python-red-agent.md", ".pi/extensions/pi-permission-system/config.json",
    ".lean-ctx.toml", ".env", "sub/.env", "apps/web/.env",
)
#: Paths under the same root that stay at the ``ask`` fallback: the project's own files, the
#: lean-ctx cache (never linked, §S4.1) and a name that merely starts like ``.pi``.
ROOT_READS_ASKED = ("README.md", "src/main.py", ".lean-ctx/cache.db", ".pi-old/x.md")


class ProjectRootReadsPolicyTest(unittest.TestCase):
    """CR-MDB-094 §S5 (AC5), in-process through ``permission_policy.render_policy(<root>, ...)``
    and ``place_project_policy``, rendered for lean-ctx and without it, ``HOME`` and ``PATH``
    pinned to an empty sandbox. The ``.pi`` folder is allowed in the folder form (the folder and
    ``<folder>/*``); what the read map allows is judged as the package's matcher judges it
    (:func:`tests._helpers.permission_pattern_action`, last match wins)."""

    def setUp(self):
        # MIGRATED at CR-MDB-094 (§S5): the root lives outside `/tmp` and `$TMPDIR`; the policy
        # allows `/tmp/*`, which would allow every path under a root there.
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr094-reads-",
                                          dir="/var/tmp")).resolve()  # noqa: S108 -- not /tmp
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        for scratch in ("/tmp", tempfile.gettempdir()):  # noqa: S108 -- the allowed roots
            self.assertFalse(f"{self.root}/".startswith(f"{os.path.realpath(scratch)}/"),
                             f"fixture precondition: the root is outside {scratch}")
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "empty-bin"
        self.bin.mkdir()
        self.project = self.root / "proj"
        self.project.mkdir()

    def _env(self) -> dict:
        return {"HOME": str(self.home), "PATH": str(self.bin)}

    def _text(self, project: Path, lean_ctx: bool = True) -> str:
        from modelb_axi import permission_policy
        with mock.patch.dict(os.environ, self._env()):
            return permission_policy.render_policy(project, lean_ctx=lean_ctx)

    def _permission(self, project: Path, lean_ctx: bool = True) -> dict:
        return _parsed_policy(self, self._text(project, lean_ctx))["permission"]

    def _action(self, reads: dict, path: Path) -> str | None:
        return permission_pattern_action(reads, str(path), home=str(self.home))

    def test_the_roots_pi_folder_and_its_contents_are_allowed_in_the_folder_form(self):
        for label, lean_ctx in RENDERINGS:
            reads = self._permission(self.project, lean_ctx)["external_directory_read"]
            for pattern in _folder_patterns(f"{self.project}/.pi"):
                with self.subTest(rendering=label, pattern=pattern):
                    self.assertEqual(reads.get(pattern), "allow",
                                     f"§S5: the root's .pi in the folder form; reads={reads!r}")

    def test_the_roots_lean_ctx_toml_is_allowed(self):
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                reads = self._permission(self.project, lean_ctx)["external_directory_read"]
                self.assertEqual(reads.get(f"{self.project}/.lean-ctx.toml"), "allow",
                                 f"§S5: the root's .lean-ctx.toml; reads={reads!r}")

    def test_every_linked_file_under_the_root_reads_allow_and_nothing_else_of_it_does(self):
        for label, lean_ctx in RENDERINGS:
            reads = self._permission(self.project, lean_ctx)["external_directory_read"]
            for rel in ROOT_READS_ALLOWED:
                with self.subTest(rendering=label, allowed=rel):
                    self.assertEqual(self._action(reads, self.project / rel), "allow",
                                     f"§S5: reading {rel} under the root; reads={reads!r}")
            for rel in ROOT_READS_ASKED:
                with self.subTest(rendering=label, asked=rel):
                    self.assertEqual(self._action(reads, self.project / rel), "ask",
                                     f"§S5: {rel} stays at the fallback; reads={reads!r}")
            with self.subTest(rendering=label, other_root=".env"):
                self.assertEqual(self._action(reads, self.root / "other" / ".env"), "ask",
                                 "§S5: another root's .env is not this root's")

    def test_the_other_entries_are_unchanged(self):
        prefix = f"{self.project}/"
        for label, lean_ctx in RENDERINGS:
            with self.subTest(rendering=label):
                permission = self._permission(self.project, lean_ctx)
                reads = permission["external_directory_read"]
                self.assertEqual(next(iter(reads)), "*", "the fallback stays first")
                root_entries = {p: a for p, a in reads.items() if p.startswith(prefix)}
                self.assertEqual(sorted(set(root_entries.values())), ["allow"],
                                 f"§S5: the root's entries allow; reads={reads!r}")
                others = {p: a for p, a in reads.items() if not p.startswith(prefix)}
                self.assertEqual(others, {"*": "ask", **dict.fromkeys(
                    (p for folder in CR105_READ_FOLDERS for p in _folder_patterns(folder)),
                    "allow")}, "§S5: every other read entry is unchanged")
                other_root = self._permission(self.root / "other", lean_ctx)
                self.assertEqual({k: v for k, v in permission.items()
                                  if k != "external_directory_read"},
                                 {k: v for k, v in other_root.items()
                                  if k != "external_directory_read"},
                                 "§S5: the root changes nothing outside the read map")
                self.assertEqual(
                    [p for p in other_root["external_directory_read"] if str(self.project) in p],
                    [], "a render for another root names none of this root's paths")

    def test_place_project_policy_writes_the_policy_rendered_for_its_root(self):
        from modelb_axi import permission_policy
        with mock.patch.dict(os.environ, self._env()):
            report = permission_policy.place_project_policy(self.project, lean_ctx=True)
        self.assertEqual(report["written"], [POLICY_REL])
        text = (self.project / POLICY_REL).read_text(encoding="utf-8")
        reads = _parsed_policy(self, text)["permission"]["external_directory_read"]
        self.assertEqual(reads.get(f"{self.project}/.pi"), "allow",
                         f"§S5: place_project_policy passes the root it writes under; "
                         f"reads={reads!r}")
        self.assertEqual(text, self._text(self.project, True))


class ProjectRootReadsInitPolicyTest(_InitSandbox):
    """CR-MDB-094 §S5 (AC5) — the policy ``init`` places is rendered for the target it
    scaffolds."""

    def test_init_renders_the_policy_for_its_target(self):
        text, _axi = self.render("proj")
        reads = _parsed_policy(self, text)["permission"]["external_directory_read"]
        target = self.work / "proj"
        for pattern in (*_folder_patterns(f"{target}/.pi"), f"{target}/.lean-ctx.toml"):
            with self.subTest(pattern=pattern):
                self.assertEqual(reads.get(pattern), "allow", f"§S5: reads={reads!r}")

    def test_a_relative_target_renders_the_resolved_absolute_root(self):
        """A relative ``--target``, run from the sandbox's working directory, renders the
        root's read entries as the resolved absolute path — the matcher compares absolute
        paths, so a relative entry would never match."""
        target = self.new_target("rel")
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--yes", "init", *_INIT_FLAGS,
             "--target", "rel", "--modelb-home", str(self.modelb_home), "--no-commit"],
            capture_output=True, text=True, timeout=90, cwd=self.work,
            stdin=subprocess.DEVNULL, env=self.env(),
        )
        self.assert_ok(result)
        reads = _parsed_policy(self, (target / POLICY_REL).read_text(encoding="utf-8"))[
            "permission"]["external_directory_read"]
        root = target.resolve()
        expected = [*_folder_patterns(f"{root}/.pi"), f"{root}/.lean-ctx.toml",
                    f"{root}/.env", f"{root}/*/.env"]
        for pattern in expected:
            with self.subTest(pattern=pattern):
                self.assertEqual(reads.get(pattern), "allow", f"§S5: reads={reads!r}")
        self.assertEqual([p for p in reads if p.startswith("rel/")], [],
                         f"no read entry names the relative target; reads={reads!r}")


# ---------------------------------------------------------------------------
# §S3 AC3 — ownership, one subtest per rule (ruling P3)
# ---------------------------------------------------------------------------

class PermissionPolicyOwnershipTest(_InitSandbox):
    """§S3 AC3 — CR-MDB-025 §S6's rules for the policy file: missing ->
    written; intact marker -> rewritten; hand-edited -> skipped, then
    rewritten with ``--force-managed``; unmarked -> never written (not even
    with ``--force-managed``). Each rule gets its own pre-seeded target."""

    def setUp(self):
        super().setUp()
        self.fresh, _ = self.render("reference")

    def _seed(self, name: str, text: str) -> Path:
        target = self.new_target(name)
        path = target / POLICY_REL
        path.parent.mkdir(parents=True)
        path.write_text(text, encoding="utf-8")
        return target

    def _marker_prefix(self) -> str:
        first, _ = split_marker(self.fresh)
        match = _SHA256_TAIL.search(first)
        if match is None:
            self.fail(f"P4 precondition: marker ends in sha256; {first!r}")
        return first[:match.start(1)]

    def test_ownership_rules(self):
        with self.subTest(rule="missing -> written"):
            target = self.new_target("missing")
            result = self.run_init(target)
            self.assert_ok(result)
            # MIGRATED at CR-MDB-094 (§S5): compared with the render for this target.
            self.assertEqual(
                (target / POLICY_REL).read_text(encoding="utf-8"), self.policy_for(target),
                "§S3 ownership: a missing policy is written",
            )

        with self.subTest(rule="intact -> rewritten"):
            body = '{\n  "permission": {\n    "*": "deny"\n  }\n}\n'
            intact = f"{self._marker_prefix()}{sha256_text(body)}\n{body}"
            target = self._seed("intact", intact)
            result = self.run_init(target)
            self.assert_ok(result)
            # MIGRATED at CR-MDB-094 (§S5): compared with the render for this target.
            self.assertEqual(
                (target / POLICY_REL).read_text(encoding="utf-8"), self.policy_for(target),
                "§S3 ownership: a policy whose marker is intact is rewritten",
            )

        with self.subTest(rule="hand-edited -> skipped, then --force-managed rewrites"):
            first, rest = split_marker(self.fresh)
            edited_data = json.loads(strip_line_comments(rest))
            # MIGRATED at CR-MDB-121 (§S1): the render allows bash itself now, so the hand edit
            # changes the fallback instead.
            edited_data["permission"]["*"] = "deny"
            edited = f"{first}\n{json.dumps(edited_data, indent=2)}\n"
            self.assertNotEqual(edited, self.fresh, "fixture precondition")
            target = self._seed("hand-edited", edited)
            result = self.run_init(target)
            self.assert_ok(result)
            self.assertEqual(
                (target / POLICY_REL).read_text(encoding="utf-8"), edited,
                "§S3 ownership: a hand-edited policy is skipped (byte-identical) "
                "without --force-managed",
            )
            self.assertNotIn(
                POLICY_REL, decode_axi(result.stdout).get("emitted") or [],
                "CR-MDB-033 §S4: a skipped file is not listed as emitted",
            )
            forced = self.run_init(target, force_managed=True)
            self.assert_ok(forced)
            # MIGRATED at CR-MDB-094 (§S5): compared with the render for this target.
            self.assertEqual(
                (target / POLICY_REL).read_text(encoding="utf-8"), self.policy_for(target),
                "§S3 ownership: --force-managed rewrites a hand-edited policy",
            )

        with self.subTest(rule="unmarked -> never written"):
            unmarked = '{\n  "permission": {\n    "*": "ask"\n  }\n}\n'
            target = self._seed("unmarked", unmarked)
            for force in (False, True):
                result = self.run_init(target, force_managed=force)
                self.assert_ok(result)
                self.assertEqual(
                    (target / POLICY_REL).read_text(encoding="utf-8"), unmarked,
                    f"§S3 ownership: an unmarked policy is never written "
                    f"(force_managed={force})",
                )


# ---------------------------------------------------------------------------
# §S3 AC3 — init's surface for the ownership rules (VERIFY finding 6)
# ---------------------------------------------------------------------------

class InitPolicyOwnershipSurfaceTest(_InitSandbox):
    """``init`` accepts ``--force-managed`` after the subcommand too (as
    ``agents`` does), and its envelope reports a hand-edited policy it
    skipped — in ``skipped`` and as a warning naming ``--force-managed``."""

    def setUp(self):
        super().setUp()
        self.fresh, _ = self.render("reference")
        first, rest = split_marker(self.fresh)
        data = json.loads(strip_line_comments(rest))
        # MIGRATED at CR-MDB-121 (§S1): the render allows bash itself now, so the hand edit
        # changes the fallback instead.
        data["permission"]["*"] = "deny"
        self.edited = f"{first}\n{json.dumps(data, indent=2)}\n"
        self.assertNotEqual(self.edited, self.fresh, "fixture precondition")

    def _seed_hand_edited(self, name: str) -> Path:
        target = self.new_target(name)
        path = target / POLICY_REL
        path.parent.mkdir(parents=True)
        path.write_text(self.edited, encoding="utf-8")
        return target

    def test_force_managed_after_the_subcommand_rewrites_a_hand_edited_policy(self):
        target = self._seed_hand_edited("post-flag")
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--yes", "init", *_INIT_FLAGS,
             "--target", str(target), "--modelb-home", str(self.modelb_home),
             "--no-commit", "--force-managed"],
            capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL, env=self.env(),
        )
        self.assert_ok(result)
        # MIGRATED at CR-MDB-094 (§S5): compared with the render for this target.
        self.assertEqual(
            (target / POLICY_REL).read_text(encoding="utf-8"), self.policy_for(target),
            "`init ... --force-managed` (flag after the subcommand) rewrites a "
            "hand-edited policy, as the flag before it does",
        )

    def test_skipped_hand_edited_policy_is_reported_in_the_envelope(self):
        target = self._seed_hand_edited("skipped")
        result = self.run_init(target)
        self.assert_ok(result)
        self.assertEqual((target / POLICY_REL).read_text(encoding="utf-8"), self.edited,
                         "precondition: the hand-edited policy is left alone")
        axi = decode_axi(result.stdout)
        self.assertEqual(axi.get("skipped"), [POLICY_REL],
                         f"init's envelope lists the skipped policy; axi={axi!r}")
        hits = [w for w in axi.get("warnings", [])
                if POLICY_REL in w and "--force-managed" in w]
        self.assertEqual(len(hits), 1,
                         f"one warning naming the file and --force-managed; "
                         f"warnings={axi.get('warnings')!r}")
        self.assertIn(POLICY_REL, result.stderr, "the summary on stderr names it too")

    def test_unmarked_policy_is_reported_unmanaged_in_the_envelope(self):
        """VERIFY (cycle 100) finding 4: the ``unmanaged`` branch \u2014
        an unmarked policy is left alone and reported in ``unmanaged`` (not
        ``skipped``) with one warning naming the file and no flag."""
        unmarked = '{\n  "permission": {\n    "*": "ask"\n  }\n}\n'
        target = self.new_target("unmarked-surface")
        path = target / POLICY_REL
        path.parent.mkdir(parents=True)
        path.write_text(unmarked, encoding="utf-8")
        result = self.run_init(target, force_managed=True)
        self.assert_ok(result)
        self.assertEqual(path.read_text(encoding="utf-8"), unmarked,
                         "precondition: an unmarked policy is never written")
        axi = decode_axi(result.stdout)
        self.assertEqual(axi.get("unmanaged"), [POLICY_REL],
                         f"init's envelope lists the unmanaged policy; axi={axi!r}")
        self.assertNotIn(POLICY_REL, axi.get("skipped") or [],
                         f"unmanaged is not skipped; axi={axi!r}")
        self.assertNotIn(POLICY_REL, axi.get("emitted") or [],
                         f"an unmanaged file is not emitted; axi={axi!r}")
        hits = [w for w in axi.get("warnings", [])
                if POLICY_REL in w and w.startswith("unmanaged:")]
        self.assertEqual(len(hits), 1,
                         f"one `unmanaged:` warning naming the file; "
                         f"warnings={axi.get('warnings')!r}")
        self.assertNotIn("--force-managed", hits[0],
                         "no flag overwrites an unmanaged file, so none is named")
        self.assertIn(f"unmanaged: {POLICY_REL}", result.stderr,
                      "the warning reaches stderr too")


# ---------------------------------------------------------------------------
# CR-MDB-038 §S3 — the global permission report is REMOVED (user ruling
# 2026-09-24): no install envelope carries it; the global config is unread.
# ---------------------------------------------------------------------------

_FAKE_UV = (
    "#!/bin/sh\n"
    'if [ "$1" = "tool" ] && [ "$2" = "install" ]; then exit 0; fi\n'
    'echo "uv 0.0.0-fake"\n'
    "exit 0\n"
)
# MIGRATED at CR-MDB-047 C1 RED (§S1 version floor): a fake standing for a
# present Sandesh answers `--version` like the real CLI, at the 0.4.0 floor.
_FAKE_SANDESH = "#!/bin/sh\necho 'sandesh 0.4.0'\nexit 0\n"

#: The two envelope fields CR-MDB-038 §S3 removes.
RETIRED_GLOBAL_FIELDS = ("global_permission_policy", "global_permission_missing_tools")
#: The stderr line the retired report printed (``  global permission policy: <state>``).
RETIRED_GLOBAL_STDERR = "global permission policy"

#: Runs ``modelb_axi.cli.main`` with an audit hook logging every path
#: OPENED (builtins/io/os.open all raise the ``open`` audit event) — the
#: technique of CR-MDB-037's freshness test
#: (``tests/test_deployed_asset_freshness.py``).
_OPEN_LOGGING_WRAPPER = r"""
import json, os, sys
_log_path = os.environ["MODELB_TEST_OPEN_LOG"]
_opened = []
def _hook(event, args):
    if event == "open" and args:
        target = args[0]
        if isinstance(target, (str, bytes, os.PathLike)):
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else None
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            _opened.append([os.fsdecode(target), mode, flags])
sys.addaudithook(_hook)
import atexit
def _dump():
    snapshot = list(_opened)
    with open(_log_path, "w", encoding="utf-8") as fh:
        json.dump(snapshot, fh)
atexit.register(_dump)
from modelb_axi.cli import main
sys.exit(main(sys.argv[1:]))
"""


def _policy_text(permission: dict, comment: str | None = None) -> str:
    text = json.dumps({"permission": permission}, indent=2) + "\n"
    return f"// {comment}\n{text}" if comment else text


def _global_config_shapes() -> dict[str, str | None]:
    """Every shape the retired report used to classify, keyed by the state
    it reported (``None`` = no global config at all)."""
    everything = {"*": "ask"}
    everything.update(dict.fromkeys(sorted(expected_allow_tools()), "allow"))
    lacking = dict(everything)
    lacking[_requirements.requirement("dispatch")["tools"][0]] = "ask"
    del lacking["ask_parent"]
    return {
        "absent": None,
        "no-fallback": _policy_text(dict.fromkeys(sorted(expected_allow_tools()), "allow")),
        "missing-tools": _policy_text(lacking),
        "ok": _policy_text(everything, comment="user's own policy"),
        "unknown": '{ "permission": { "*": "ask", \n',
    }


def _opened_entries(log_path: Path) -> list[tuple[str, str | None, int]]:
    """The wrapper's log: ``(path, mode, flags)`` per ``open`` audit event."""
    return [(p, m, f) for p, m, f in json.loads(log_path.read_text(encoding="utf-8"))]


def _opened_for_writing(mode: str | None, flags: int) -> bool:
    """An ``open`` that can write: a writing ``mode`` (builtins/io) or writing ``flags``
    (``os.open``)."""
    if mode is not None and any(c in mode for c in "wax+"):
        return True
    return bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))


class _InstallerSandbox(unittest.TestCase):
    """A sandboxed installer run: ``HOME``, ``PATH``, ``XDG_DATA_HOME``, ``MODELB_HOME``,
    ``PI_CODING_AGENT_DIR`` and (CR-MDB-095 §S1.6) ``NM_HOME`` — an empty one, no-mistakes
    absent, unless a test writes its ``config.yaml``."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr038-global-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = make_home(self.root / "home", crucible_manifest=False)
        self.agent_dir = make_provisioned_agent_dir(self.root / "agent")
        self.bin_dir = self.root / "bin"
        self.xdg = self.root / "xdg"
        for d in (self.bin_dir, self.xdg):
            d.mkdir(parents=True)
        # MIGRATED at CR-MDB-064 C2 RED (§S7): the shared installer fixture — a `python3`
        # at the 3.14 floor (the interpreter is required, CR-MDB-064 §S2) and a `uv`
        # answering `uv python find --system '>=3.14'`, otherwise this module's fake.
        write_interpreter_fixture(self.bin_dir, uv_body=_FAKE_UV)
        exe = self.bin_dir / "sandesh"
        exe.write_text(_FAKE_SANDESH, encoding="utf-8")
        exe.chmod(0o755)
        self.global_policy = self.agent_dir / GLOBAL_POLICY_RELPATH
        self.nm_home = self.root / "nm-home"
        self.nm_home.mkdir(parents=True)

    def _seed_global(self, text: str | None) -> bytes | None:
        if self.global_policy.exists():
            self.global_policy.unlink()
        if text is None:
            return None
        self.global_policy.parent.mkdir(parents=True, exist_ok=True)
        self.global_policy.write_text(text, encoding="utf-8")
        return self.global_policy.read_bytes()

    def _sandbox(self, label: str) -> tuple[Path, Path]:
        """A fresh (modelb home, target root) pair — a fresh home means the
        run reaches ``installed``, not ``already_installed``."""
        modelb_home = self.root / label / "modelb-home"
        target_root = self.root / label / "target"
        for d in (modelb_home, target_root):
            d.mkdir(parents=True)
        return modelb_home, target_root

    def _env(self, modelb_home: Path, extra: dict | None = None) -> dict:
        env = dict(os.environ)
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing_pp if existing_pp else "")
        env["PATH"] = str(self.bin_dir)
        env["HOME"] = str(self.home)
        env["XDG_DATA_HOME"] = str(self.xdg)
        env["MODELB_HOME"] = str(modelb_home)
        env[AGENT_DIR_ENV] = str(self.agent_dir)
        env[NM_HOME_ENV] = str(self.nm_home)
        env.pop("MODELB_TARGET_ROOT", None)
        env.update(extra or {})
        return env

    @staticmethod
    def _argv(modelb_home: Path, target_root: Path) -> list[str]:
        return ["--yes", "--harnesses", "pi", "--stacks", "python",
                "--modelb-home", str(modelb_home), "--target-root", str(target_root)]

    def _install(self, modelb_home: Path, target_root: Path,
                 want: str = "installed") -> tuple[dict, subprocess.CompletedProcess]:
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", *self._argv(modelb_home, target_root)],
            capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL, env=self._env(modelb_home),
        )
        axi = decode_axi(result.stdout)
        self.assertEqual(
            axi.get("outcome"), want,
            f"precondition: the run must reach `{want}`; exit="
            f"{result.returncode} stdout={result.stdout!r} stderr={result.stderr!r}",
        )
        return axi, result

    def _audited_install(self, label: str) -> tuple[Path, dict, list, subprocess.CompletedProcess]:
        """An install through :data:`_OPEN_LOGGING_WRAPPER`: (target root, envelope, the
        ``(path, mode, flags)`` of every ``open``, the run)."""
        modelb_home, target_root = self._sandbox(label)
        log_path = self.root / f"open-log-{label}.json"
        result = subprocess.run(
            [sys.executable, "-c", _OPEN_LOGGING_WRAPPER, *self._argv(modelb_home, target_root)],
            capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL,
            env=self._env(modelb_home, {"MODELB_TEST_OPEN_LOG": str(log_path)}),
        )
        if not log_path.is_file():
            self.fail(f"open log not written; exit={result.returncode} stderr={result.stderr!r}")
        axi = decode_axi(result.stdout)
        self.assertEqual(axi.get("outcome"), "installed",
                         f"precondition: the install reaches `installed`; stderr={result.stderr!r}")
        entries = _opened_entries(log_path)
        self.assertTrue(
            any(target_root in Path(p).resolve().parents for p, _m, _f in entries),
            f"audit hook live: the deployed files must be seen opened; opened={entries!r}",
        )
        return target_root, axi, entries, result

    def _global_opens(self, entries: list) -> list:
        return [(p, m, f) for p, m, f in entries
                if Path(p).resolve() == self.global_policy.resolve()]


class InstallerGlobalPolicyRetiredTest(_InstallerSandbox):
    """CR-MDB-038 §S3 — against a sandboxed ``PI_CODING_AGENT_DIR``, no
    install outcome's envelope carries ``global_permission_policy`` or
    ``global_permission_missing_tools``, the installer prints no global-policy
    line, and a present global config is never written.

    MIGRATED at CR-MDB-095 (§S4.9, narrowing CR-MDB-038 §S3): the installer reads the
    global config for the ``no-mistakes-output`` verdict only — so with no-mistakes absent
    (the sandbox's empty ``NM_HOME``) it is never opened, and with no-mistakes running with
    agent ``pi`` it is opened for reading only, never for writing."""

    def _assert_no_global_report(self, axi: dict, stderr: str) -> None:
        for field in RETIRED_GLOBAL_FIELDS:
            self.assertNotIn(field, axi,
                             f"CR-MDB-038 \u00a7S3: the envelope must not carry {field!r}; "
                             f"axi={axi!r}")
        self.assertNotIn(RETIRED_GLOBAL_STDERR, stderr.lower(),
                         "CR-MDB-038 \u00a7S3: no global-policy report line on stderr")

    def test_installed_envelope_carries_no_global_report_for_any_global_config(self):
        """Replaces the seven CR-MDB-037 value tests: whatever the global
        config's shape, ``installed`` reports nothing about it and the file
        is byte-identical (never created when absent)."""
        for state, text in _global_config_shapes().items():
            with self.subTest(retired_state=state):
                before = self._seed_global(text)
                modelb_home, target_root = self._sandbox(f"installed-{state}")
                axi, result = self._install(modelb_home, target_root)
                self._assert_no_global_report(axi, result.stderr)
                self.assertTrue(axi.get("ok"), f"the install still succeeds; axi={axi!r}")
                if before is None:
                    self.assertFalse(self.global_policy.exists(),
                                     "the installer never creates the global config")
                else:
                    self.assertEqual(self.global_policy.read_bytes(), before,
                                     "the installer never writes the global config")

    def test_already_installed_envelope_carries_no_global_report(self):
        """A re-run on an installed machine (``already_installed``) carries
        no global report either — \u00a7S3 covers every install outcome."""
        self._seed_global(_global_config_shapes()["missing-tools"])
        modelb_home, target_root = self._sandbox("rerun")
        self._install(modelb_home, target_root)
        axi, result = self._install(modelb_home, target_root, want="already_installed")
        self._assert_no_global_report(axi, result.stderr)

    def test_installer_never_opens_a_present_global_config(self):
        """CR-MDB-038 \u00a7S3: with a global config present, an install that
        reaches ``installed`` leaves it UNREAD \u2014 no ``open`` audit event
        names it. The hook is proved live by the files the install writes
        under the target root.

        MIGRATED at CR-MDB-095 (§S4.9): this holds while no-mistakes is absent (the
        sandbox's empty ``NM_HOME``) — the one verdict that reads the file is skipped."""
        before = self._seed_global(_global_config_shapes()["ok"])
        _target, _axi, entries, _result = self._audited_install("audit")
        self.assertEqual(
            self._global_opens(entries), [],
            "CR-MDB-038 \u00a7S3: the installer must not read the global permission config",
        )
        self.assertEqual(self.global_policy.read_bytes(), before, "global config untouched")

    def test_installer_reads_the_global_config_for_the_verdict_and_never_writes_it(self):
        """CR-MDB-095 §S1.6 / §S4.9: with no-mistakes running with agent ``pi``, the
        installer opens the global config to judge ``no-mistakes-output`` — for reading
        only — records the verdict, and leaves the file byte-identical."""
        write_nm_config(self.nm_home, "agent: pi")
        before = self._seed_global(_policy_text(
            {"*": "ask", NO_MISTAKES_OUTPUT_TOOL: "allow"}, comment="user's own policy"))
        _target, _axi, entries, result = self._audited_install("audit-verdict")
        opens = self._global_opens(entries)
        self.assertGreaterEqual(len(opens), 1,
                                f"§S1.6: the probe reads the global policy; stderr={result.stderr!r}")
        self.assertEqual([o for o in opens if _opened_for_writing(o[1], o[2])], [],
                         "§S1.6: Model B never writes the global policy")
        self.assertEqual(self.global_policy.read_bytes(), before, "global config byte-identical")
        toml_text = (self.root / "audit-verdict" / "modelb-home" / "install.toml").read_text(
            encoding="utf-8")
        self.assertEqual(tomllib.loads(toml_text).get("capabilities", {}).get(NO_MISTAKES_ROW),
                         "detected")


class PermissionPolicyDocstringTest(unittest.TestCase):
    """CR-MDB-095 §S3.1 (AC5) — ``permission_policy``'s module docstring says the installer
    reads the global policy only for the ``no_mistakes_output`` verdict, where no-mistakes runs
    with agent ``pi``, and never writes it; it no longer says the installer does not read or
    report it. ("read-only" is not retired here: the docstring may describe pi-lens's read-only
    tools, §S1.)"""

    @staticmethod
    def global_policy_findings(doc: str) -> list[str]:
        """The retired global-policy claim, if made, then a fault when no paragraph states the
        one read; on the docstring lower-cased, backticks dropped, whitespace collapsed."""
        out = [c for c in retired_trust_claims(doc) if c != "read-only"]
        paragraphs = [re.sub(r"\s+", " ", p.replace("`", "")).lower()
                      for p in re.split(r"\n\s*\n", doc)]
        if not any(re.search(r"\bglobal\b", p) and re.search(r"\binstaller\b", p)
                   and re.search(r"\breads?\b", p) and re.search(r"\bonly\b", p)
                   and NO_MISTAKES_OUTPUT_TOOL in p and re.search(r"\bagent pi\b", p)
                   and re.search(r"\bnever writes?\b", p) for p in paragraphs):
            out.append("no paragraph states the one read")
        return out

    def test_the_module_docstring_states_the_global_policys_one_read(self):
        from modelb_axi import permission_policy
        self.assertEqual(self.global_policy_findings(permission_policy.__doc__ or ""), [])

    def test_the_detector_both_ways(self):
        good = ("Renders the policy.\n\nThe installer reads the user's GLOBAL config only for "
                "the ``no_mistakes_output`` verdict, where no-mistakes runs with agent ``pi``\n"
                "(CR-MDB-095 §S1.6), and never writes it.\n\nStdlib only.\n")
        self.assertEqual(self.global_policy_findings(good), [])
        self.assertEqual(self.global_policy_findings(good + "The ten read-only pi-lens tools.\n"),
                         [], "read-only is not a retired claim in this docstring")
        old = ("Renders the policy.\n\nThe installer no longer reads or reports the user's GLOBAL "
               "config\n(CR-MDB-038 §S3); Model B never writes it.\n\nStdlib only.\n")
        self.assertEqual(self.global_policy_findings(old),
                         ["does not read or report your global policy",
                          "no paragraph states the one read"])
        for cut, new in (("only ", ""), ("agent ``pi``", "agent ``codex``"),
                         ("never writes", "writes"), ("``no_mistakes_output`` ", "")):
            with self.subTest(cut=cut):
                self.assertEqual(self.global_policy_findings(good.replace(cut, new, 1)),
                                 ["no paragraph states the one read"])


#: CR-MDB-095 §S1.6 — the requirement row the global-policy verdict is recorded under.
NO_MISTAKES_ROW = "no-mistakes-output"


class NoMistakesOutputVerdictTest(_InstallerSandbox):
    """CR-MDB-095 §S1.6 (AC7): with no-mistakes running with agent ``pi`` (a sandboxed
    ``NM_HOME`` whose ``config.yaml`` says so), the installer judges the global policy at
    ``<PI_CODING_AGENT_DIR>/extensions/pi-permission-system/config.json`` and records
    ``[capabilities] "no-mistakes-output"``: ``detected`` for an ``allow`` entry, or no entry
    and ``"*": "allow"``; ``absent`` otherwise (an ``ask`` or ``deny`` entry included, a
    wildcard other than ``"*"`` not interpreted), WARNing with the row's remediation;
    ``unknown`` for a missing or non-JSON file. Every global file is byte-identical
    afterwards."""

    def _verdict_run(self, label: str, global_text: str | None) -> tuple[dict, dict, str]:
        """Seed the global policy, install, assert it byte-identical (never created when
        absent); return (the ``[capabilities]`` table, the envelope, stderr)."""
        before = self._seed_global(global_text)
        modelb_home, target_root = self._sandbox(label)
        axi, result = self._install(modelb_home, target_root)
        if before is None:
            self.assertFalse(self.global_policy.exists(), "never creates the global policy")
        else:
            self.assertEqual(self.global_policy.read_bytes(), before,
                             "§S1.6: the global policy is byte-identical afterwards")
        with open(modelb_home / "install.toml", "rb") as fh:
            capabilities = tomllib.load(fh).get("capabilities", {})
        return capabilities, axi, result.stderr

    def _row_warnings(self, axi: dict) -> list[str]:
        return [w for w in axi.get("warnings", []) if NO_MISTAKES_ROW in w]

    def test_absent_cases_record_absent_and_warn_with_the_remediation(self):
        write_nm_config(self.nm_home, "agent: pi")
        cases = {
            "star-ask-no-entry": {"*": "ask"},
            "entry-ask": {"*": "ask", NO_MISTAKES_OUTPUT_TOOL: "ask"},
            "entry-deny": {"*": "ask", NO_MISTAKES_OUTPUT_TOOL: "deny"},
            "entry-ask-beats-star-allow": {"*": "allow", NO_MISTAKES_OUTPUT_TOOL: "ask"},
            "other-wildcard-not-interpreted": {"*": "ask", "no_mistakes_*": "allow"},
        }
        for label, permission in cases.items():
            with self.subTest(case=label):
                caps, axi, stderr = self._verdict_run(label, _policy_text(permission))
                self.assertEqual(caps.get(NO_MISTAKES_ROW), "absent", f"stderr={stderr!r}")
                hits = self._row_warnings(axi)
                self.assertEqual(len(hits), 1, f"exactly one warning names the row; {axi!r}")
                self.assertIn(NO_MISTAKES_OUTPUT_REMEDIATION, hits[0])
                self.assertTrue(axi.get("ok"), "recommended: the install still succeeds")

    def test_detected_cases_record_detected_and_draw_no_warning(self):
        write_nm_config(self.nm_home, "agent: pi")
        cases = {
            "entry-allow": _policy_text({"*": "ask", NO_MISTAKES_OUTPUT_TOOL: "allow"}),
            "star-allow-no-entry": _policy_text({"*": "allow"}),
            "comment-line-stripped": _policy_text(
                {"*": "ask", NO_MISTAKES_OUTPUT_TOOL: "allow"}, comment="user's own policy"),
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                caps, axi, stderr = self._verdict_run(label, text)
                self.assertEqual(caps.get(NO_MISTAKES_ROW), "detected", f"stderr={stderr!r}")
                self.assertEqual(self._row_warnings(axi), [], "a detected verdict draws no warning")

    def test_a_global_policy_with_a_leading_byte_order_mark_allowing_the_tool_is_detected(self):
        """CR-MDB-095 §S1.6: the global policy is read as the trust reader reads it, a leading
        UTF-8 byte-order mark stripped, so a policy that allows ``no_mistakes_output`` behind
        one records ``detected`` — never ``unknown`` for the mark alone."""
        write_nm_config(self.nm_home, "agent: pi")
        text = "\ufeff" + _policy_text({"*": "ask", NO_MISTAKES_OUTPUT_TOOL: "allow"})
        caps, axi, stderr = self._verdict_run("byte-order-mark", text)
        self.assertTrue(self.global_policy.read_bytes().startswith(b"\xef\xbb\xbf"),
                        "precondition: the seeded policy opens with the byte-order mark")
        self.assertEqual(caps.get(NO_MISTAKES_ROW), "detected", f"stderr={stderr!r}")
        self.assertEqual(self._row_warnings(axi), [], "a detected verdict draws no warning")
        self.assertTrue(axi.get("ok"), f"stderr={stderr!r}")

    def test_missing_or_non_json_global_policy_records_unknown(self):
        write_nm_config(self.nm_home, "agent: pi")
        for label, text in (("missing", None), ("non-json", '{ "permission": { "*": "ask", \n')):
            with self.subTest(case=label):
                caps, axi, stderr = self._verdict_run(label, text)
                self.assertEqual(caps.get(NO_MISTAKES_ROW), "unknown", f"stderr={stderr!r}")
                self.assertTrue(axi.get("ok"), f"never fatal; stderr={stderr!r}")
                self.assertNotIn("Traceback", stderr)

    def test_the_agent_key_decides_whether_the_row_is_probed(self):
        """§S1.6 "no-mistakes runs with agent ``pi``": the top-level ``agent:`` key names
        ``pi``, lists it, or is ``auto`` with ``pi`` on ``PATH``; never ``agent_config:``.
        Probed or not, a global policy lacking the entry would be ``absent``."""
        pi_shim = self.bin_dir / "pi"
        cases = (
            ("names-pi", "agent: pi", False, "absent"),
            ("lists-pi", "agent: [codex, pi]", False, "absent"),
            ("auto-with-pi-on-path", "agent: auto", True, "absent"),
            ("auto-without-pi", "agent: auto", False, None),
            ("codex", "agent: codex", False, None),
            ("agent-config-only", "agent: codex\nagent_config:\n  pi:\n    model: x", False, None),
            ("no-config", None, False, None),
        )
        for label, agent_text, pi_on_path, expected in cases:
            with self.subTest(case=label):
                config = self.nm_home / "config.yaml"
                if config.exists():
                    config.unlink()
                write_nm_config(self.nm_home, agent_text)
                if pi_on_path:
                    pi_shim.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                    pi_shim.chmod(0o755)
                elif pi_shim.exists():
                    pi_shim.unlink()
                caps, axi, stderr = self._verdict_run(label, _policy_text({"*": "ask"}))
                self.assertEqual(caps.get(NO_MISTAKES_ROW), expected, f"stderr={stderr!r}")
                if expected is None:
                    self.assertNotIn(NO_MISTAKES_ROW, caps,
                                     "§S1.6: skipped entirely — no verdict recorded")
                    self.assertEqual(self._row_warnings(axi), [],
                                     "§S1.6: skipped entirely — nothing said about it")


if __name__ == "__main__":
    unittest.main()
